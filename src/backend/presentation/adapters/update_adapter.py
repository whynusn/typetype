"""OTA 更新适配层（ADR-014 决策 5/6）。

职责：
- 手动/自动更新检查（后台 Worker，节流由 UpdateWorker 负责）
- 匹配当前平台的下载资产，经直链 + 配置镜像逐个尝试下载
- sha256 校验由 UpdateChecker.download 保证；校验失败立即丢弃换下一个源
- 下载解压到临时目录后调用平台 updater 脚本替换安装目录并重启
- 暴露给 Bridge 的信号：checkFinished / downloadProgress / statusChanged

与 Lane E（update_checker.py）的接口约定（已对齐）：
- ``UpdateChecker.check_for_update() -> UpdateInfo | None``，UpdateInfo 含
  ``version`` 与 ``assets``（每条含 name/url/sha256）
- ``UpdateChecker.download(url, sha256, dest: Path) -> bool``
- ``UpdateChecker.build_download_candidates(release_tag, asset_name, mirrors=None)
   -> list[str]``（直链 + 镜像 URL 列表；sha256 需从 UpdateInfo.assets 取）
- ``UpdateChecker(download_mirrors=[...])`` 构造注入镜像列表
- 已知限制：Lane E 的 ``download`` 暂不支持进度回调，进度信号恒为 0
  （QML 侧显示 indeterminate）。若后续新增 ``on_progress`` 参数，
  UpdateAdapter 已探测签名并自动透传。
"""

from __future__ import annotations

import inspect
import os
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QThreadPool, Signal

from ...utils.logger import log_warning
from ...utils.packaging import is_compiled, resource_path
from ...workers.base_worker import BaseWorker, start_worker
from ...workers.update_worker import UpdateWorker

if TYPE_CHECKING:
    from ...config.runtime_config import RuntimeConfig

# 各平台资产文件名（build-release.yml 产出）
_PLATFORM_ASSETS: dict[str, str] = {
    "linux": "typetype-linux-amd64.tar.gz",
    "win32": "typetype-windows-amd64.zip",
    "darwin": "typetype-macos.zip",
}

# 状态词汇表（statusChanged 载荷；QML 侧据此驱动状态机）
STATUS_DOWNLOADING = "downloading"
STATUS_EXTRACTING = "extracting"
STATUS_INSTALLING = "installing"
STATUS_DONE = "done"

# Windows 保留设备名（ADR-654）：归档成员段的词干命中即拒——在
# Windows 上解压会写到设备/直接失败，在 POSIX 上解出后 updater
# 搬过去同样落不了地；三平台同一口径提前拒。
_WINDOWS_RESERVED_STEMS = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)
# Windows 文件名非法字符（冒号另含 NTFS ADS 分隔语义）。
_WINDOWS_ILLEGAL_CHARS = frozenset('<>:"|?*')

# 归档资源上限（ADR-668）：下载包已有 1 GiB 上限（ADR-663），
# 但解压后总量此前无界——64 MiB 全零 zip 只有 65,344 字节
# （约 1000:1），1 GiB 下载包理论可解出约 1 TB 填盘；成员数
# 同样无界（50,000 成员 zip 仅 5.1 MB），且碰撞校验是
# O(n²)（16,000 成员实测 27.2s，50,000 成员约 4 分钟纯
# 校验）。上限按合法 Nuitka/Qt 发布包规模留足余量（数千
# 文件、解压后数百 MiB 量级），只截断无界膨胀：成员数、
# 单成员与总量（声明大小即解压上界——zip 读取器在
# file_size 处停读、tar 以 size 分帧，造假声明只会 CRC
# 失败或截断，不会多写）、路径深度/段长/总长（超限此前
# 通过校验、解压中途才被文件系统拒绝，留下半解压 stage）。
_ARCHIVE_MAX_MEMBERS = 32768
_ARCHIVE_MAX_MEMBER_BYTES = 2 * 1024**3
_ARCHIVE_MAX_TOTAL_BYTES = 4 * 1024**3
_ARCHIVE_MAX_DEPTH = 64
_ARCHIVE_MAX_SEGMENT_BYTES = 255
_ARCHIVE_MAX_PATH_CHARS = 1024


def _resolve_app_version() -> str:
    """运行时版本解析：src.backend.version.APP_VERSION → 包元数据 → 兜底。"""
    try:
        from src.backend.version import APP_VERSION

        if APP_VERSION:
            return str(APP_VERSION)
    except ImportError:
        pass
    try:
        from importlib.metadata import version as _pkg_version

        return _pkg_version("typetype")
    except Exception:
        pass
    return "0.1.0"


class UpdateAdapter(QObject):
    """OTA 更新检查与下载安装适配层。"""

    checkFinished = Signal(bool, str, str)  # (available, version, error_message)
    downloadProgress = Signal(int)  # 0-100 百分比
    statusChanged = Signal(str)  # 状态文本（见 STATUS_* 词汇表）

    def __init__(
        self,
        update_checker,
        runtime_config: "RuntimeConfig | None" = None,
    ) -> None:
        super().__init__()
        self._update_checker = update_checker
        self._runtime_config = runtime_config
        self._thread_pool = QThreadPool.globalInstance()
        self._checking = False
        self._downloading = False
        self._manual = False
        # ADR-632：自动检查在飞时用户点「检查更新」——手动请求排队，
        # 自动回包不冒充手动结果，落定后立即补一轮强制检查。
        self._pending_manual_recheck = False
        self._available_version = ""
        self._available_info = None
        self._current_version = _resolve_app_version()
        # Lane E 的 download 是否支持 on_progress 回调（探测一次，避免每次抛 TypeError）
        self._download_supports_progress = self._probe_progress_support()

    def _probe_progress_support(self) -> bool:
        try:
            sig = inspect.signature(self._update_checker.download)
            return "on_progress" in sig.parameters
        except (TypeError, ValueError):
            return False

    # ------------------------------------------------------------------
    # 属性
    # ------------------------------------------------------------------

    @property
    def current_version(self) -> str:
        return self._current_version

    @property
    def available_version(self) -> str:
        return self._available_version

    # ------------------------------------------------------------------
    # 检查
    # ------------------------------------------------------------------

    def check_now(self) -> None:
        """手动触发检查（强制，绕过节流）。

        ADR-632：自动检查在飞时不再静默丢弃手动请求——此前 QML 已置
        检查中标志，自动回包（失败被静默/节流跳过均与“无新版”同形）
        会被当成手动结果，误显「已是最新版本」。现排队补一轮强制
        检查，自动回包不向 UI 发射；手动检查在飞时重复点击仍忽略
        （按钮本就禁用）。
        """
        if self._checking:
            if not self._manual:
                self._pending_manual_recheck = True
            return
        self._manual = True
        self._start_check(force=True)

    def start_auto_check(self) -> None:
        """启动时后台自动检查（失败静默）。"""
        if self._checking:
            return
        self._manual = False
        self._start_check(force=False)

    def _start_check(self, force: bool) -> None:
        interval = (
            self._runtime_config.update.check_interval_hours
            if self._runtime_config
            else 24
        )
        worker = UpdateWorker(
            update_checker=self._update_checker,
            check_interval_hours=interval,
            force=force,
        )
        worker.signals.checkFinished.connect(self._on_check_finished)
        worker.signals.infoReady.connect(self._on_info_ready)
        worker.signals.finished.connect(self._on_check_worker_finished)
        self._checking = True
        # 清掉上一次的状态文本（检查期间 UI 显示按钮禁用态）
        self.statusChanged.emit("")
        start_worker(self._thread_pool, worker)

    def _on_check_finished(self, available: bool, version: str, error: str) -> None:
        # ADR-715：worker 回包形状收口——available 只认 bool，
        # version/error 非 str 或超长回空，不把容器/十万字发给 QML。
        available = available is True
        version = version if isinstance(version, str) and len(version) <= 128 else ""
        error = error if isinstance(error, str) else ""
        error = error[:512]
        # ADR-632：手动复查已排队时，自动回包不向 UI 发射——它不是
        # 用户这次点击的结果（失败已静默、节流跳过与无新版同形）；
        # 强制复查的回包才是。可用版本信息保留，复查会重新确认。
        if self._pending_manual_recheck:
            return
        # 自动检查失败静默：不向 UI 抛错误（worker 已 log_warning）
        if error and not self._manual:
            self.checkFinished.emit(False, "", "")
            return
        if not available:
            self._available_info = None
        self._available_version = version if available else ""
        self.checkFinished.emit(available, version, error)

    def _on_info_ready(self, info) -> None:
        """保留本次检查的完整清单，下载时绑定到用户确认的版本。"""
        self._available_info = info

    def _on_check_worker_finished(self) -> None:
        self._checking = False
        # ADR-632：排队的手动请求在自动检查落定后立即补跑（强制，
        # 绕过节流、失败向 UI 抛错）。
        if self._pending_manual_recheck:
            self._pending_manual_recheck = False
            self._manual = True
            self._start_check(force=True)

    # ------------------------------------------------------------------
    # 下载与安装
    # ------------------------------------------------------------------

    def download_and_install(self, version: str) -> None:
        """下载并安装指定版本（后台）。"""
        # ADR-715：版本是身份，非法/超长整串拒绝并回失败状态，
        # 不截断冒充、不起 worker 空转联网。
        if not isinstance(version, str) or not version.strip() or len(version) > 128:
            self.statusChanged.emit("error:更新版本无效")
            return
        if self._downloading:
            return
        self._downloading = True
        self.statusChanged.emit(STATUS_DOWNLOADING)

        def _task() -> bool:
            self._do_download_and_install(version)
            return True

        worker = BaseWorker(task=_task, error_prefix="下载更新失败")
        worker.signals.failed.connect(self._on_download_error)
        worker.signals.finished.connect(self._on_download_worker_finished)
        start_worker(self._thread_pool, worker)

    def _on_download_error(self, message: str) -> None:
        self.statusChanged.emit(f"error:{message}")

    def _on_download_worker_finished(self) -> None:
        self._downloading = False

    def _do_download_and_install(self, version: str) -> None:
        """同步核心：下载 → 解压 → 调用 updater。测试可直接调用。"""
        asset_name = self._platform_asset_name()
        sha256 = self._asset_sha256(version, asset_name)
        if not sha256:
            raise RuntimeError(f"目标版本 {version} 没有可验证的资产 sha256")
        urls = self._build_candidates(version, asset_name)
        if not urls:
            raise RuntimeError("无可用的下载源")

        download_dir = Path(tempfile.mkdtemp(prefix="typetype-download-"))
        stage_dir = Path(tempfile.mkdtemp(prefix="typetype-stage-"))
        dest = download_dir / asset_name

        try:
            archive_path = self._download_with_fallback(urls, sha256, dest)
            self.statusChanged.emit(STATUS_EXTRACTING)
            self._extract_archive(archive_path, stage_dir)
            # 解压完成下载包即无用（可达 1 GiB）：此前从不清理，
            # 每次更新在临时目录永久留一份。stage 交给 updater
            # 搬走，不在此删。
            shutil.rmtree(download_dir, ignore_errors=True)

            install_dir = self._install_dir()
            self.statusChanged.emit(STATUS_INSTALLING)
            self._run_updater(install_dir, stage_dir)
        except BaseException:
            # 失败不留半成品：下载包与半解压 stage 一并回收，
            # 否则每次失败重试都再漏一份（ADR-668）。
            shutil.rmtree(download_dir, ignore_errors=True)
            shutil.rmtree(stage_dir, ignore_errors=True)
            raise
        self.statusChanged.emit(STATUS_DONE)

    def _platform_asset_name(self) -> str:
        """返回当前平台资产文件名；平台无产物时抛错。"""
        for prefix, asset in _PLATFORM_ASSETS.items():
            if sys.platform.startswith(prefix) or sys.platform == prefix:
                return asset
        raise RuntimeError("当前平台暂无可更新产物")

    def _asset_sha256(self, version: str, asset_name: str) -> str:
        """从最新 UpdateInfo.assets 取目标资产的 sha256。

        重新执行一次 check_for_update()（走 GitHub API → 已验签 manifest
        降级链），取匹配资产的 sha256。API 不返回 sha256 时会尝试 manifest
        补全（Lane E 行为）；仍为空则 download() 会拒绝（返回 False），
        走 fallback 链直至报错。
        """
        info = self._info_for_version(version)
        if info is None:
            return ""
        for asset in info.assets or []:
            if isinstance(asset, dict) and asset.get("name") == asset_name:
                return str(asset.get("sha256") or "")
        return ""

    @staticmethod
    def _version_key(value: str) -> str:
        # ADR-715：非 str 不 str() 垃圾化成版本身份，超长回空。
        if not isinstance(value, str) or len(value) > 128:
            return ""
        return value.strip().lstrip("vV")

    def _info_for_version(self, version: str):
        """返回与目标版本严格匹配的清单，拒绝 latest 竞态覆盖。"""
        requested = self._version_key(version)
        if not requested:
            return None
        info = self._available_info
        if (
            info is not None
            and self._version_key(getattr(info, "version", "")) == requested
        ):
            return info
        try:
            info = self._update_checker.check_for_update()
        except Exception as e:  # noqa: BLE001 - 取不到 sha256 按空处理
            log_warning(f"[UpdateAdapter] 获取更新清单失败: {e}")
            return None
        if info is None or self._version_key(getattr(info, "version", "")) != requested:
            log_warning(
                f"[UpdateAdapter] 更新清单版本不匹配，拒绝下载: requested={requested}"
            )
            return None
        self._available_info = info
        return info

    def _mirrors(self) -> list[str]:
        if self._runtime_config:
            return list(self._runtime_config.update.mirrors or [])
        return []

    def _build_candidates(self, version: str, asset_name: str) -> list[str]:
        """调用 Lane E 的 build_download_candidates。

        配置镜像列表为空时传 None → Lane E 使用其内置默认镜像
        （DEFAULT_DOWNLOAD_MIRRORS，ghproxy 系），保证开箱可用。
        """
        mirrors = self._mirrors() or None
        raw = self._update_checker.build_download_candidates(
            version, asset_name, mirrors
        )
        return [str(url) for url in raw or [] if url]

    def _download_with_fallback(self, urls: list[str], sha256: str, dest: Path) -> Path:
        """按序尝试直链 + 镜像；校验失败/异常则换下一个源。"""
        for url in urls:
            try:
                ok = self._download(url, sha256, dest)
            except Exception as e:  # noqa: BLE001 - 换下一个源
                log_warning(f"[UpdateAdapter] 下载失败 {url}: {e}")
                continue
            if ok:
                return dest
            log_warning(f"[UpdateAdapter] sha256 校验失败，丢弃: {url}")
        raise RuntimeError("所有下载源均失败")

    def _download(self, url: str, sha256: str, dest: Path) -> bool:
        """调用 UpdateChecker.download；若支持进度回调则透传。"""
        if self._download_supports_progress:
            return self._update_checker.download(
                url, sha256, dest, on_progress=self._on_progress
            )
        return self._update_checker.download(url, sha256, dest)

    def _on_progress(self, *args) -> None:
        """UpdateChecker 进度回调 → downloadProgress(percent)。

        兼容两种回调形态：on_progress(percent) 或 on_progress(downloaded, total)。
        """
        try:
            if len(args) >= 2 and args[1]:
                percent = int(int(args[0]) * 100 // int(args[1]))
            elif args:
                percent = int(args[0])
            else:
                percent = 0
        except (TypeError, ValueError, OverflowError):
            percent = 0
        self.downloadProgress.emit(max(0, min(100, percent)))

    def _extract_archive(self, archive_path: Path, stage_dir: Path) -> None:
        """安全解压归档到 stage 目录（tar.gz / zip 两态，ADR-654）。

        先全量校验全部成员（路径、类型、重复/大小写碰撞、资源
        上限 ADR-668）再解压任何一个——非法归档不留下半解压的
        stage。zip 先读 EOCD 预检成员数再开中央目录（成员数
        造假到百万级时 infolist 本身先爆内存）；tar 流式枚举
        逐个校验、超限即停（getmembers 会先把整个 gzip 炸弹
        解压一遍才返回）。zip 恢复成员的 Unix 权限位
        （zipfile.extract 不恢复，macOS ditto zip 里的 .app
        主程序会丢 +x、updater 重启判定恒假）；tar 显式
        filter="data"（剥 setuid/setgid 与组/其他写位，口径不随
        Python 版本漂移：3.12 警告、3.14 改默认）。
        """
        stage_root = stage_dir.resolve()
        stage_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if archive_path.name.endswith(".zip"):
            self._reject_zip_member_overflow(archive_path)
            with zipfile.ZipFile(archive_path) as zf:
                members = zf.infolist()
                plan = [self._plan_zip_member(m, stage_root) for m in members]
                self._check_archive_limits(plan)
                self._reject_archive_collisions(plan)
                dir_modes: list[tuple[Path, int]] = []
                for member, (parts, is_dir, _size) in zip(members, plan, strict=True):
                    zf.extract(member, stage_root)
                    mode = self._zip_member_mode(member, is_dir)
                    if mode is not None and parts:
                        target = stage_root.joinpath(*parts)
                        if is_dir:
                            dir_modes.append((target, mode))
                        else:
                            os.chmod(target, mode)
                # 目录权限最后套（逆序）：先套只读目录会挡住子项写入。
                for target, mode in reversed(dir_modes):
                    os.chmod(target, mode)
        else:
            with tarfile.open(archive_path, "r:gz") as tf:
                members = []
                plan = []
                total = 0
                while True:
                    member = tf.next()
                    if member is None:
                        break
                    entry = self._plan_tar_member(member, stage_root)
                    total = self._check_archive_entry(len(plan) + 1, entry[2], total)
                    members.append(member)
                    plan.append(entry)
                self._reject_archive_collisions(plan)
                for member in members:
                    tf.extract(member, stage_root, filter="data")

    @staticmethod
    def _reject_zip_member_overflow(archive_path: Path) -> None:
        """开中央目录前先从 EOCD 预检成员数（ADR-668）。

        ZipFile 构造即全量读中央目录：成员数造假到百万级时
        infolist 本身先占数百 MiB，事后计数来不及。EOCD 在
        文件尾（22 字节 + 最长 64 KiB 注释），总条目数是
        uint16，饱和值 0xFFFF 表示 ZIP64（条目数 ≥65535，
        已超上限直接拒；合法发布包成员数远低于此且归档
        <1 GiB，不需要 ZIP64 中央目录）。找不到合法 EOCD
        时不预判，交 ZipFile 按既有口径报错。
        """
        try:
            size = archive_path.stat().st_size
            tail_len = min(size, 22 + 0xFFFF)
            with archive_path.open("rb") as fh:
                fh.seek(size - tail_len)
                tail = fh.read(tail_len)
        except OSError:
            return
        pos = len(tail)
        while True:
            pos = tail.rfind(b"PK\x05\x06", 0, pos)
            if pos < 0:
                return
            if pos + 22 <= len(tail):
                comment_len = struct.unpack_from("<H", tail, pos + 20)[0]
                if pos + 22 + comment_len == len(tail):
                    break
            # 注释里混入的伪签名：继续向前找真正的 EOCD。
        entries = struct.unpack_from("<H", tail, pos + 10)[0]
        if entries > _ARCHIVE_MAX_MEMBERS:
            raise RuntimeError(f"归档成员数超限: {entries} > {_ARCHIVE_MAX_MEMBERS}")

    @staticmethod
    def _check_archive_limits(
        plan: list[tuple[tuple[str, ...], bool, int]],
    ) -> None:
        """全量 plan 的成员数/单成员/总量上限（ADR-668，zip 路径）。"""
        total = 0
        for index, (_parts, _is_dir, size) in enumerate(plan, start=1):
            total = UpdateAdapter._check_archive_entry(index, size, total)

    @staticmethod
    def _check_archive_entry(count: int, size: int, total: int) -> int:
        """单个成员入账校验（ADR-668），返回新累计总量。

        tar 流式枚举逐个调用、超限即停，不必先把整个 gzip
        解压完才知道总量爆了。
        """
        if count > _ARCHIVE_MAX_MEMBERS:
            raise RuntimeError(f"归档成员数超限: {count} > {_ARCHIVE_MAX_MEMBERS}")
        if size < 0 or size > _ARCHIVE_MAX_MEMBER_BYTES:
            raise RuntimeError(f"归档成员大小超限: {size}")
        total += size
        if total > _ARCHIVE_MAX_TOTAL_BYTES:
            raise RuntimeError(f"归档解压总量超限: > {_ARCHIVE_MAX_TOTAL_BYTES}")
        return total

    def _plan_zip_member(
        self, member: zipfile.ZipInfo, stage_root: Path
    ) -> tuple[tuple[str, ...], bool, int]:
        parts = self._validate_archive_member(member.filename, stage_root)
        is_dir = member.is_dir()
        mode = (member.external_attr >> 16) & 0xFFFF
        kind = stat.S_IFMT(mode)
        if kind == stat.S_IFLNK:
            raise RuntimeError(f"归档包含不允许的符号链接: {member.filename}")
        if kind and kind not in (stat.S_IFREG, stat.S_IFDIR):
            raise RuntimeError(f"归档包含不允许的特殊文件: {member.filename}")
        # 目录成员带数据也计入总量（extract 忽略其数据，
        # 但声明大小仍是解压上界口径的一部分）。
        return parts, is_dir, int(member.file_size)

    def _plan_tar_member(
        self, member: tarfile.TarInfo, stage_root: Path
    ) -> tuple[tuple[str, ...], bool, int]:
        parts = self._validate_archive_member(member.name, stage_root)
        if member.issym() or member.islnk() or member.isdev():
            raise RuntimeError(f"归档包含不允许的特殊文件: {member.name}")
        if not (member.isfile() or member.isdir()):
            raise RuntimeError(f"归档包含不允许的特殊文件: {member.name}")
        return parts, member.isdir(), int(member.size)

    @staticmethod
    def _zip_member_mode(member: zipfile.ZipInfo, is_dir: bool) -> int | None:
        """zip 成员应恢复的 POSIX 权限位；无 Unix 来源/Windows 上为 None。

        只认 create_system=3（Unix）成员的 external_attr 高位；
        剥 setuid/setgid/sticky 与组/其他写位（与 tar data filter
        同口径），并保证属主可读写（目录可穿越），否则 updater
        搬运/清理 stage 会被自己解出的只读权限挡住。
        """
        if os.name != "posix" or member.create_system != 3:
            return None
        perm = ((member.external_attr >> 16) & 0o777) & ~0o022
        if not perm:
            return None
        return perm | (0o700 if is_dir else 0o600)

    @staticmethod
    def _reject_archive_collisions(
        plan: list[tuple[tuple[str, ...], bool, int]],
    ) -> None:
        """拒重复成员与大小写碰撞（ADR-654，线性化 ADR-668）。

        同一路径出现两次、或仅大小写不同（Windows/macOS 默认
        大小写不敏感文件系统上后者静默覆盖前者）、或文件与
        目录同名/文件充当父目录，解压结果都取决于成员顺序——
        一律在解压前拒掉。根目录成员（tar 的 ``./``）跳过。
        「文件是已见路径的祖先」此前逐成员扫全部已见键
        （O(n²)，16,000 成员 27.2s）；现维护已见路径的祖先
        集合，文件键命中祖先集即碰撞，深度有上限（64），
        全程 O(n·depth)。
        """
        seen: set[str] = set()
        seen_files: set[str] = set()
        seen_ancestors: set[str] = set()
        for parts, is_dir, _size in plan:
            if not parts:
                continue
            key = "/".join(parts).casefold()
            ancestors = ["/".join(parts[:i]).casefold() for i in range(1, len(parts))]
            if (
                key in seen
                or any(a in seen_files for a in ancestors)
                or (not is_dir and key in seen_ancestors)
            ):
                raise RuntimeError(f"归档包含重复或碰撞的路径: {'/'.join(parts)}")
            seen.add(key)
            seen_ancestors.update(ancestors)
            if not is_dir:
                seen_files.add(key)

    @staticmethod
    def _validate_archive_member(name: str, stage_root: Path) -> tuple[str, ...]:
        """校验归档成员名，返回规范化相对路径段（ADR-654）。

        拒绝绝对路径、父目录跳出、NUL、反斜杠（校验按 ``/``
        切段、POSIX 解压却把 ``a\\b`` 落成单个怪名文件，口径
        分裂）、Windows 非法字符/保留设备名/段尾点或空格
        （Windows 落地时静默改名或写 ADS，与校验所见不是同一
        文件）。``.`` 段与空段规范化掉（tar ``./`` 前缀合法）。
        """
        if not isinstance(name, str) or "\x00" in name:
            raise RuntimeError("归档包含非法路径")
        if "\\" in name:
            raise RuntimeError(f"归档路径越界: {name}")
        relative = PurePosixPath(name)
        is_drive_path = len(name) >= 2 and name[1] == ":"
        raw_parts = [part for part in relative.parts if part not in ("", ".")]
        if (
            relative.is_absolute()
            or is_drive_path
            or any(part == ".." for part in raw_parts)
        ):
            raise RuntimeError(f"归档路径越界: {name}")
        # 资源上限（ADR-668）：深度/段长/总长超限此前通过校验、
        # 解压中途才被文件系统拒绝（段长 >255 字节三平台均
        # 落不了地），留下半解压 stage；提前在校验期拒掉。
        if len(raw_parts) > _ARCHIVE_MAX_DEPTH or len(name) > _ARCHIVE_MAX_PATH_CHARS:
            raise RuntimeError(f"归档路径超限: {name[:64]}")
        for part in raw_parts:
            if len(part.encode("utf-8", "surrogatepass")) > _ARCHIVE_MAX_SEGMENT_BYTES:
                raise RuntimeError(f"归档路径超限: {name[:64]}")
            stem = part.split(".", 1)[0].casefold()
            if (
                stem in _WINDOWS_RESERVED_STEMS
                or part != part.rstrip(". ")
                or any(ch in _WINDOWS_ILLEGAL_CHARS or ord(ch) < 0x20 for ch in part)
            ):
                raise RuntimeError(f"归档包含非法路径: {name}")
        parts = tuple(raw_parts)
        target = stage_root.joinpath(*parts).resolve()
        try:
            target.relative_to(stage_root)
        except ValueError as exc:
            raise RuntimeError(f"归档路径越界: {name}") from exc
        return parts

    def _install_dir(self) -> Path:
        """安装目录 = 当前运行可执行文件所在目录。"""
        if is_compiled():
            executable = Path(sys.executable).resolve()
            if sys.platform == "darwin":
                for parent in (executable, *executable.parents):
                    if parent.name.endswith(".app"):
                        return parent
            return executable.parent
        return Path(sys.argv[0]).resolve().parent

    def _run_updater(self, install_dir: Path, stage_dir: Path) -> None:
        """后台 detach 调用平台 updater 脚本（返回后由 updater 自行替换并重启）。"""
        script = self._updater_script_path()
        if not script.is_file():
            raise FileNotFoundError(f"更新器脚本不存在: {script}")
        # updater 通常位于当前安装目录。Windows 无法在脚本仍被 cmd 使用时
        # 移动该目录，因此先复制一份到独立临时目录再启动。
        updater_dir = Path(tempfile.mkdtemp(prefix="typetype-updater-"))
        runtime_script = updater_dir / script.name
        try:
            shutil.copy2(script, runtime_script)
        except OSError as exc:
            shutil.rmtree(updater_dir, ignore_errors=True)
            raise RuntimeError(f"复制更新器失败: {script}") from exc
        args = [str(runtime_script), str(install_dir), str(stage_dir)]
        kwargs: dict = {}
        if sys.platform == "win32":
            command = "call " + " ".join(f'"{value}"' for value in args)
            args = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", command]
            creationflags = 0
            if hasattr(subprocess, "DETACHED_PROCESS"):
                creationflags = (
                    subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
                )
            kwargs["creationflags"] = creationflags
            kwargs["stdin"] = kwargs["stdout"] = kwargs["stderr"] = subprocess.DEVNULL
        else:
            args = ["/bin/bash", *args]
            kwargs["start_new_session"] = True
            kwargs["stdout"] = subprocess.DEVNULL
            kwargs["stderr"] = subprocess.DEVNULL
        subprocess.Popen(args, **kwargs)

    def _updater_script_path(self) -> Path:
        # 资源根候选与其它打包资源共用单点（ADR-655），不再自维护
        # exe 目录 / Resources / .app 三处探查清单。
        filename = "updater.bat" if sys.platform == "win32" else "updater.sh"
        return resource_path("resources", "updater", filename)

    def dismiss(self) -> None:
        """清除更新提示状态。"""
        self._available_version = ""
        self._available_info = None
        self.statusChanged.emit("")
