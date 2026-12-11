"""OTA 更新检查与镜像下载（ADR-014 决策 2/3/4）。

职责：
- ``check_for_update()``：GitHub Releases API 权威 + ``version.json`` CDN
  降级链，返回 ``UpdateInfo | None``（无新版返回 None；全部失败静默，不抛异常）。
- ``download()``：流式下载 + sha256 强制校验；校验失败/网络错误删除临时文件
  并返回 False（调用方换下一个镜像）。
- ``build_download_candidates()``：直链 + 各镜像前缀拼接（去重）。

安全不变式（ADR-014 决策 4）：
- ``version.json`` 清单必须 Ed25519 验签（``UPDATE_PUBKEY``），验签失败拒绝；
- 每个下载必须 sha256 校验（来源：已验签 manifest 或 API 返回）；
- 更新器只是文件替换，不执行任何随包脚本。

明确不做：
- 不产生任何 UI / 线程（线程由调用方 worker 负责）；
- 不做平台替换/重启（属 updater 脚本职责）。
"""

from __future__ import annotations

import hashlib
import json
import time
from urllib.parse import quote
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from ..models.dto.update_info import UpdateInfo
from ..utils.atomic_write import commit_staged, make_staged_path
from ..utils.http_body import (
    MAX_REDIRECTS,
    FetchDeadline,
    iter_response_bytes,
    REDIRECT_STATUS_CODES,
    RedirectPolicyError,
    fetch_limited,
    resolve_redirect,
)
from ..utils.safe_json import bounded_json_loads
from ..utils.logger import log_info, log_warning
from ..version import APP_VERSION
from .ott_normalization import redact_url

if TYPE_CHECKING:
    from .smart_router import SmartRouteSelector

# GitHub Releases API（主路径，ADR-014 决策 2）。未认证限流 60 req/h/IP，
# 手动检查 + 自动检查（默认 24h）远在额度内。
GITHUB_API_URL = "https://api.github.com/repos/whynusn/typetype/releases/latest"

# GitHub API 前置镜像。该地址已在当前网络环境实测可返回 API JSON；有路由器时
# 作为 SmartRouteSelector 的显式候选（仍按实时探测结果排序），无路由器时按
# 声明顺序固定启用（ADR-528：与 manifest 链 / 下载候选的无路由器回退口径一致）。
GITHUB_API_MIRRORS = [
    (
        "https://gh-proxy.com/https://api.github.com/"
        "repos/whynusn/typetype/releases/latest"
    ),
]

# version.json 降级链：raw.githubusercontent.com → jsDelivr → ghproxy 系。
# 前缀代理形态，可注入/可配置（ADR-014 决策 2、决策 6 update.mirrors）。
VERSION_MANIFEST_PATHS = [
    "https://raw.githubusercontent.com/whynusn/typetype/main/version.json",
    "https://cdn.jsdelivr.net/gh/whynusn/typetype@main/version.json",
    (
        "https://ghproxy.net/https://raw.githubusercontent.com/"
        "whynusn/typetype/main/version.json"
    ),
    (
        "https://gh-proxy.com/https://raw.githubusercontent.com/"
        "whynusn/typetype/main/version.json"
    ),
    (
        "https://gh.ddlc.top/https://raw.githubusercontent.com/"
        "whynusn/typetype/main/version.json"
    ),
]

# 下载镜像前缀（前缀代理），直链优先、镜像按序 fallback。
# 2026-08-13 实测（curl，12s 超时）：ghproxy.net/gh-proxy.com/gh.ddlc.top/
# ghproxy.link/gh.996650.xyz 可达；ghproxy.com/mirror.ghproxy.com 等已失效。
DEFAULT_DOWNLOAD_MIRRORS = [
    "https://ghproxy.net/",
    "https://gh-proxy.com/",
    "https://gh.ddlc.top/",
    "https://ghproxy.link/",
    "https://gh.996650.xyz/",
]

# 版本清单签名公钥（Ed25519，裸 hex 或 ``ed25519:`` 前缀）。
# ⚠️ 占位：当前为测试密钥，正式发布时替换为独立生成的发布 key
# （与 ADR-011 L3 适配器 key 隔离，信任域分离，ADR-014 决策 4）。
UPDATE_PUBKEY = "6ec026104d99919fdb050537d69ea4a6b71993ce124906437aeb4abc1335d16d"

# 单次下载默认 chunk 大小（流式写盘 + 增量 sha256）。

# ADR-663：更新包下载总量上限（防镜像无限流填满磁盘；正常包
# 在百 MB 量级，1 GiB 留足余量）。超限按写失败吸收并删临时文件。
_DOWNLOAD_MAX_BYTES = 1024 * 1024 * 1024
# ADR-666：更新包总时长上限（1 GiB 上限下约 0.5 MiB/s 地板）；
# 此前只有 15s 空闲超时，滴流可无限占用下载线程与 .part 文件。
_DOWNLOAD_DEADLINE_S = 1800.0

# ADR-702：远端版本/资产字段有界口径。合法 semver tag、资产名、
# 下载 URL、发布说明都远小于这些上限；超限视为不可信形状，
# 按无可用版本/跳过该资产处理，不把巨型字符串带进 QML 与路径。
_MAX_VERSION_LEN = 128
_MAX_ASSET_NAME_LEN = 512
_MAX_ASSET_URL_LEN = 4096
_MAX_ASSETS = 64
_MAX_RELEASE_NOTES_LEN = 128 * 1024
# 单个版本数字段的钳制上限：超过 9 位的段一律按此值比较
# （远大于任何真实版本，且避免 int() 的 4300 位转换上限抛错）。
_VERSION_SEGMENT_CAP = 1_000_000_000
_MAX_PRERELEASE_IDS = 32


def _parse_version(value: str) -> tuple[tuple[int, int, int], list[str] | None]:
    """解析 ``major.minor.patch[-prerelease]`` 版本。

    容忍 ``v`` 前缀与多余数字段。返回
    ``((major, minor, patch), prerelease_identifiers | None)``；
    无法解析的段按 0 处理（比较趋同，不崩溃）。
    """
    # ADR-702：只认 ASCII 数字（上标/阿拉伯数字等 isdigit 为真
    # 但 int() 抛错或语义含糊）；超长段钳制、段数与 prerelease
    # 标识符数有界，远端毒化 tag 不得让版本比较抛错或空转。
    text = str(value).strip()[: _MAX_VERSION_LEN * 4].lstrip("vV")
    main, sep, pre = text.partition("-")
    if not sep:
        pre = ""
    nums: list[int] = []
    for part in main.split(".", 3)[:3]:
        digits = "".join(ch for ch in part if "0" <= ch <= "9").lstrip("0")
        if not digits:
            nums.append(0)
        elif len(digits) > 9:
            nums.append(_VERSION_SEGMENT_CAP)
        else:
            nums.append(int(digits))
    while len(nums) < 3:
        nums.append(0)
    pre_ids: list[str] | None = None
    if pre:
        pre_ids = [ident for ident in pre.split(".") if ident][:_MAX_PRERELEASE_IDS]
    return (nums[0], nums[1], nums[2]), pre_ids


def _compare_prerelease(a: list[str], b: list[str]) -> int:
    """semver prerelease 标识符比较：数值标识符 < 字母数字标识符，较短者小。"""
    for x, y in zip(a, b):
        # ADR-702：数值标识符只认 ASCII 数字，且按去前导零后的
        # 长度+字典序比较，不做 int() 转换（超长段不抛错）。
        x_num = x.isascii() and x.isdigit()
        y_num = y.isascii() and y.isdigit()
        if x_num and y_num:
            x_norm = x.lstrip("0") or "0"
            y_norm = y.lstrip("0") or "0"
            if (len(x_norm), x_norm) != (len(y_norm), y_norm):
                return -1 if (len(x_norm), x_norm) < (len(y_norm), y_norm) else 1
            continue
        if x_num != y_num:
            return -1 if x_num else 1
        if x != y:
            return -1 if x < y else 1
    if len(a) != len(b):
        return -1 if len(a) < len(b) else 1
    return 0


def _version_gt(a: str, b: str) -> bool:
    """semver 比较：``a > b``。

    规则：core (major.minor.patch) 大者新；core 相同则 release（无
    prerelease）恒大于带 prerelease 的版本；两者都是 prerelease 时按
    semver 规则比较标识符。
    """
    a_core, a_pre = _parse_version(a)
    b_core, b_pre = _parse_version(b)
    if a_core != b_core:
        return a_core > b_core
    if a_pre is None and b_pre is not None:
        return True
    if a_pre is not None and b_pre is None:
        return False
    if a_pre is None and b_pre is None:
        return False
    return _compare_prerelease(a_pre, b_pre) > 0


def _strip_key_prefix(value: str) -> str:
    """剥离 ``ed25519:`` 前缀（裸 hex 则原样返回）。"""
    return value.split(":", 1)[1] if ":" in value else value


def _normalize_sha256(value: Any) -> str:
    """返回小写裸 SHA-256 hex；接受常见的 ``sha256:`` 前缀。"""
    if not isinstance(value, str):
        return ""
    digest = value.strip().lower()
    if digest.startswith("sha256:"):
        digest = digest[len("sha256:") :].strip()
    if len(digest) != 64:
        return ""
    try:
        bytes.fromhex(digest)
    except ValueError:
        return ""
    return digest


def _valid_version_text(version: str) -> bool:
    """远端版本字符串形状门（ADR-702）：有界、无空白/控制/路径字符。"""
    if not version or len(version) > _MAX_VERSION_LEN:
        return False
    return all(
        ch.isprintable() and not ch.isspace() and ch not in "/\\" for ch in version
    )


def _direct_download_url(release_tag: str, asset_name: str) -> str:
    """GitHub Releases 直链。tag 缺 ``v`` 前缀时自动补上（Release tag 均为 ``v*``）。

    ADR-702：tag 与资产名各作单个 URL 路径段引用，空格/?/# 等
    字符不再改写直链结构（合法名逐字不变）。
    """
    tag = str(release_tag).strip()
    if tag and not tag.startswith("v"):
        tag = "v" + tag
    return (
        "https://github.com/whynusn/typetype/releases/download/"
        f"{quote(tag, safe='')}/{quote(str(asset_name).strip(), safe='')}"
    )


class UpdateChecker:
    """OTA 更新检查器（纯逻辑，无 UI / 无线程）。

    网络通过注入的 ``httpx.Client`` 或可 mock 的 fetch 函数完成；所有
    方法失败均静默（返回 None / False），由调用方决定 UI 表现。
    """

    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        fetch_json: Callable[[str], dict | None] | None = None,
        fetch_bytes: Callable[[str], bytes | None] | None = None,
        current_version: str = APP_VERSION,
        manifest_urls: list[str] | None = None,
        download_mirrors: list[str] | None = None,
        update_pubkey: str = UPDATE_PUBKEY,
        router: "SmartRouteSelector | None" = None,
    ) -> None:
        """构造检查器。

        Args:
            client: 复用的 httpx.Client（未传则内部自建，带 User-Agent——
                GitHub API 强制要求）。与 fetch_* 二选一即可。
            fetch_json: 注入的 JSON 拉取函数（测试用）；未传则走 client。
            fetch_bytes: 注入的字节拉取函数（测试用）；未传则走 client 流式。
            current_version: 当前运行版本（默认 APP_VERSION）。
            manifest_urls: version.json 降级链 URL（默认 VERSION_MANIFEST_PATHS；
                显式空列表表示禁用 manifest 链）。
            download_mirrors: 下载镜像前缀列表（默认 DEFAULT_DOWNLOAD_MIRRORS，
                可注入/可配置，见 ADR-014 决策 6 ``update.mirrors``）。
            update_pubkey: 清单验签公钥（默认 UPDATE_PUBKEY）。
            router: 共享智能路由器；传入后 API、version.json 和二进制下载
                候选均按实时连通性/延迟排序，并回写真实请求结果。
        """
        if client is None:
            timeout = httpx.Timeout(15.0, connect=5.0)
            # trust_env=False：与全仓其他生产 Client 一致，不读环境代理。
            # httpx 0.28.1 在构造期解析 no_proxy，方括号 IPv6 条目（如 [::1]）
            # 即抛 InvalidURL；容器 build_adapters 只捕获 ImportError，构造
            # 失败会直接炸掉应用启动（ADR-457 实测，ADR-460）。
            client = httpx.Client(
                timeout=timeout,
                trust_env=False,
                follow_redirects=False,  # ADR-665：重定向由 fetch_limited/_stream_download 受控跟随
                headers={"User-Agent": f"typetype-update-checker/{APP_VERSION}"},
            )
        self._client = client
        self._fetch_json = fetch_json
        self._fetch_bytes = fetch_bytes
        self._current_version = str(current_version)
        self._manifest_urls = (
            list(manifest_urls)
            if manifest_urls is not None
            else list(VERSION_MANIFEST_PATHS)
        )
        self._download_mirrors = list(download_mirrors or DEFAULT_DOWNLOAD_MIRRORS)
        self._update_pubkey = str(update_pubkey or "")
        self._router = router

    # ---- 更新检查 ----

    def check_for_update(self) -> UpdateInfo | None:
        """检查更新：GitHub API 权威 → version.json 降级链。

        API 失败/非 2xx/解析失败/无新版 → 降级 manifest 链；全部失败返回
        None（静默，UI 不阻塞）。
        """
        info = self._check_github_api()
        if info is not None:
            # GitHub API 在部分响应中只有 asset URL，没有 digest。用同版本
            # 已验签 manifest 补齐 hash，但保留 API 的 release notes/URL。
            if any(not _normalize_sha256(asset.get("sha256")) for asset in info.assets):
                manifest_info = self._check_version_manifest()
                if manifest_info is not None and manifest_info.version == info.version:
                    hashes = {
                        asset.get("name"): asset.get("sha256")
                        for asset in manifest_info.assets
                        if _normalize_sha256(asset.get("sha256"))
                    }
                    for asset in info.assets:
                        if not _normalize_sha256(asset.get("sha256")):
                            asset["sha256"] = hashes.get(asset.get("name"), "")
            return info
        return self._check_version_manifest()

    def _check_github_api(self) -> UpdateInfo | None:
        # ADR-528：无路由器时 API 镜像同样按声明顺序启用（固定顺序），不再只留主站。
        # 与 _check_version_manifest / build_download_candidates 的无路由器回退口径一致；
        # 镜像只在主站无响应或 tag 不可用时才被试，主站成功时零额外请求。
        candidates = self._ordered_candidates(
            GITHUB_API_URL,
            GITHUB_API_MIRRORS,
        )
        for url in candidates:
            data = self._get_json_routed(url)
            if data is None:
                continue
            tag = data.get("tag_name")
            if not isinstance(tag, str) or not tag.strip():
                continue
            version = tag.strip().lstrip("vV")
            if not _valid_version_text(version):
                continue
            if not _version_gt(version, self._current_version):
                return None
            assets = self._parse_api_assets(data.get("assets"))
            body = data.get("body")
            release_notes = (
                body[:_MAX_RELEASE_NOTES_LEN] if isinstance(body, str) else ""
            )
            log_info(f"[UpdateChecker] GitHub API 发现新版本 {version}")
            return UpdateInfo(
                version=version,
                assets=assets,
                source="github_api",
                release_notes=release_notes,
            )
        return None

    @staticmethod
    def _parse_assets(raw_assets: Any, url_keys: tuple[str, ...]) -> list[dict]:
        """远端资产列表清洗单点（ADR-702，API 与 manifest 共用）。

        名称只认有界 str；URL 只认有界 str（容器/数字不再
        str() 成垃圾 URL）；条数有界；sha256 走既有归一。
        合法资产逐字不变。
        """
        assets: list[dict] = []
        if not isinstance(raw_assets, list):
            return assets
        for item in raw_assets[:_MAX_ASSETS]:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if (
                not isinstance(name, str)
                or not name.strip()
                or len(name) > _MAX_ASSET_NAME_LEN
            ):
                continue
            url = ""
            for key in url_keys:
                candidate = item.get(key)
                if isinstance(candidate, str) and candidate:
                    url = candidate if len(candidate) <= _MAX_ASSET_URL_LEN else ""
                    break
            digest = item.get("sha256") or item.get("digest")
            assets.append(
                {"name": name, "url": url, "sha256": _normalize_sha256(digest)}
            )
        return assets

    @staticmethod
    def _parse_api_assets(raw_assets: Any) -> list[dict]:
        return UpdateChecker._parse_assets(raw_assets, ("browser_download_url", "url"))

    def _check_version_manifest(self) -> UpdateInfo | None:
        if not self._manifest_urls:
            return None
        primary, *mirrors = self._manifest_urls
        for url in self._ordered_candidates(primary, mirrors):
            data = self._get_json_routed(url)
            if data is None:
                continue
            info = self._build_manifest_info(data, url)
            if info is not None:
                return info
            # 验签失败/结构非法 → 尝试下一个镜像
        return None

    def _ordered_candidates(self, primary: str, mirrors: list[str]) -> list[str]:
        """返回网络候选；无路由器时保留旧的固定 fallback 顺序。"""
        if self._router is None:
            return [primary, *mirrors]
        try:
            return self._router.ordered_candidates(primary, mirrors=mirrors or None)
        except Exception:  # noqa: BLE001 - 路由异常不得阻断 OTA 检查
            return [primary, *mirrors]

    def _get_json_routed(self, url: str) -> dict | None:
        """拉取单个候选并把真实请求结果回写智能路由器。"""
        started_at = time.monotonic()
        data = self._get_json(url)
        if self._router is not None:
            try:
                self._router.record(
                    url,
                    ok=data is not None,
                    latency=time.monotonic() - started_at,
                )
            except Exception:  # noqa: BLE001 - 统计失败不影响更新检查
                pass
        return data

    def _build_manifest_info(self, data: dict, url: str) -> UpdateInfo | None:
        signature = data.get("signature")
        if not isinstance(signature, str) or not signature.strip():
            log_warning(f"[UpdateChecker] 清单无签名，拒绝: {redact_url(url)}")
            return None
        version = data.get("version")
        if not isinstance(version, str) or not version.strip():
            return None
        version = version.strip().lstrip("vV")
        if not _valid_version_text(version):
            return None
        if not self._verify_manifest_signature(data, signature):
            log_warning(f"[UpdateChecker] 清单验签失败，拒绝: {redact_url(url)}")
            return None
        if not _version_gt(version, self._current_version):
            return None
        assets = self._parse_assets(data.get("assets"), ("url",))
        log_info(f"[UpdateChecker] version.json 发现新版本 {version}")
        return UpdateInfo(version=version, assets=assets, source="manifest")

    def _verify_manifest_signature(self, data: dict, signature: str) -> bool:
        """Ed25519 验签（ADR-014 决策 4 / ADR-011 决策 12 规范）。

        canonical JSON = 剔除 ``signature`` 键 + ``sort_keys`` +
        ``ensure_ascii=False`` + 紧凑分隔符；signature 与公钥均为裸 hex
        （容忍 ``ed25519:`` 前缀）。验签失败返回 False（拒绝该清单）。
        """
        if not self._update_pubkey:
            return False
        try:
            pubkey_bytes = bytes.fromhex(_strip_key_prefix(self._update_pubkey))
            sig_bytes = bytes.fromhex(_strip_key_prefix(signature))
            if len(pubkey_bytes) != 32 or not sig_bytes:
                return False
            canonical = {k: v for k, v in data.items() if k != "signature"}
            canonical_bytes = json.dumps(
                canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            key = Ed25519PublicKey.from_public_bytes(pubkey_bytes)
            key.verify(sig_bytes, canonical_bytes)
            return True
        except (ValueError, TypeError, InvalidSignature):
            return False

    # ---- 下载 ----

    def download(self, url: str, sha256: str, dest: Path) -> bool:
        """流式下载到 dest，sha256 强制校验。

        先写入同目录唯一名 staged 临时文件（ADR-656，固定 ".part"
        名会让并发下载同一 dest 互踩），校验通过后 fsync + 原子替换
        （失败回滚删除临时文件；旧版残留的 ".part" 顺手清理）。
        校验失败 / 网络错误 /
        超时 → 删除临时文件并返回 False（调用方换下一个镜像）。dest 父
        目录不存在时自动创建。
        """
        expected = _normalize_sha256(sha256)
        if not expected:
            log_warning("[UpdateChecker] 缺少预期 sha256，拒绝下载")
            return False
        dest_path = Path(dest)
        try:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        self._remove_file(dest_path.with_name(dest_path.name + ".part"))
        try:
            tmp_path = make_staged_path(dest_path)
        except OSError as e:
            log_warning(f"[UpdateChecker] 创建临时文件失败: {dest_path} — {e}")
            return False
        started_at = time.monotonic()
        route_ok = False
        try:
            try:
                if self._fetch_bytes is not None:
                    data = self._fetch_bytes(url)
                    if data is None:
                        log_warning(f"[UpdateChecker] 下载失败: {redact_url(url)}")
                        self._remove_file(tmp_path)
                        return False
                    digest = hashlib.sha256(data).hexdigest()
                    with tmp_path.open("wb") as fh:
                        fh.write(data)
                else:
                    digest = self._stream_download(url, tmp_path)
            except (httpx.HTTPError, ValueError) as e:
                # ValueError 含 RedirectPolicyError（ADR-665）。
                log_warning(f"[UpdateChecker] 下载失败: {redact_url(url)} — {e}")
                self._remove_file(tmp_path)
                return False
            except OSError as e:
                log_warning(f"[UpdateChecker] 写文件失败: {dest_path} — {e}")
                self._remove_file(tmp_path)
                return False
            if digest != expected:
                log_warning(f"[UpdateChecker] sha256 不匹配，丢弃: {redact_url(url)}")
                self._remove_file(tmp_path)
                return False
            try:
                commit_staged(tmp_path, dest_path)
            except OSError as e:
                log_warning(f"[UpdateChecker] 移动临时文件失败: {dest_path} — {e}")
                self._remove_file(tmp_path)
                return False
            route_ok = True
            return True
        finally:
            self._record_route(url, route_ok, started_at)

    def _stream_download(self, url: str, tmp_path: Path) -> str:
        """经 httpx 流式下载到 tmp_path，返回内容 sha256。失败抛 httpx/OSError。"""
        # ADR-665：受控跟随重定向（GitHub 资产 302 到签名 S3
        # 是正常形态，此前靠 Client 级 follow_redirects=True
        # 无条件跟随，可降级/跳内网）；sha256 校验在下载后不变。
        deadline = FetchDeadline(_DOWNLOAD_DEADLINE_S)
        current_url = url
        visited = {url}
        for hop in range(MAX_REDIRECTS + 1):
            stream_kwargs: dict[str, Any] = {}
            if type(self._client) is httpx.Client:
                stream_kwargs["follow_redirects"] = False
                # 每跳空闲超时收紧到总时长剩余内（原 Client
                # 15s 空闲口径保留为上限）。
                stream_kwargs["timeout"] = deadline.capped_timeout(self._client.timeout)
            with self._client.stream("GET", current_url, **stream_kwargs) as response:
                location = ""
                headers = getattr(response, "headers", None)
                if headers is not None:
                    try:
                        location = str(headers.get("location", "") or "")
                    except AttributeError:
                        location = ""
                status = int(getattr(response, "status_code", 200))
                if status in REDIRECT_STATUS_CODES and location:
                    if hop >= MAX_REDIRECTS:
                        raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")
                    target = resolve_redirect(current_url, location, url)
                    if target in visited:
                        raise RedirectPolicyError("重定向环路被拒绝")
                    visited.add(target)
                    current_url = target
                    continue
                response.raise_for_status()
                hasher = hashlib.sha256()
                total = 0
                with tmp_path.open("wb") as fh:
                    # ADR-666：iter_raw 逐块检查（iter_bytes
                    # 攒满块才 yield，滴流下 deadline 跑不到）。
                    for chunk in iter_response_bytes(response, deadline):
                        total += len(chunk)
                        if total > _DOWNLOAD_MAX_BYTES:
                            raise OSError(
                                f"更新包超限: {total} > {_DOWNLOAD_MAX_BYTES}"
                            )
                        hasher.update(chunk)
                        fh.write(chunk)
                return hasher.hexdigest()
        raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")

    @staticmethod
    def _remove_file(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    # ---- 下载候选 ----

    def build_download_candidates(
        self, release_tag: str, asset_name: str, mirrors: list[str] | None = None
    ) -> list[str]:
        """构造下载候选：直链 + 各镜像前缀拼接（去重，保持顺序）。

        ``mirrors`` 为 None 时使用实例默认镜像列表（可注入/可配置）。
        """
        direct = _direct_download_url(release_tag, asset_name)
        candidates: list[str] = [direct]
        seen = {direct}
        for mirror in mirrors if mirrors is not None else self._download_mirrors:
            prefix = str(mirror).strip()
            if not prefix:
                continue
            if not prefix.endswith("/"):
                prefix += "/"
            candidate = prefix + direct
            if candidate not in seen:
                seen.add(candidate)
                candidates.append(candidate)
        if self._router is None:
            return candidates
        try:
            return self._router.ordered_candidates(
                direct, mirrors=candidates[1:] or None
            )
        except Exception:  # noqa: BLE001 - 选路失败退回固定候选顺序
            return candidates

    # ---- 网络原语 ----

    def _get_json(self, url: str) -> dict | None:
        if self._fetch_json is not None:
            try:
                data = self._fetch_json(url)
            except Exception as e:  # noqa: BLE001 - 注入函数失败按不可达处理
                log_warning(f"[UpdateChecker] 拉取失败: {redact_url(url)} — {e}")
                return None
            return data if isinstance(data, dict) else None
        try:
            # ADR-663：version.json / Release API 流式上限 4 MiB。
            response = fetch_limited(self._client, "GET", url, 4 * 1024 * 1024)
            response.raise_for_status()
            data = bounded_json_loads(response.content)
        except httpx.HTTPError as e:
            log_warning(f"[UpdateChecker] HTTP 请求失败: {redact_url(url)} — {e}")
            return None
        except (ValueError, TypeError, OSError) as e:
            log_warning(f"[UpdateChecker] 响应解析失败: {redact_url(url)} — {e}")
            return None
        return data if isinstance(data, dict) else None

    def _record_route(self, url: str, ok: bool, started_at: float) -> None:
        if self._router is None:
            return
        try:
            self._router.record(
                url, ok=ok, latency=max(0.0, time.monotonic() - started_at)
            )
        except Exception:  # noqa: BLE001 - 统计失败不影响更新流程
            pass
