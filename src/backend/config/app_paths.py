"""Platform-specific writable application paths."""

from __future__ import annotations

import os
import platform
from pathlib import Path

from ..utils.atomic_write import atomic_copy_file
from ..utils.file_read import read_text_limited
from ..utils.file_scan import paths_with_suffixes, stem_identity_key
from ..utils.packaging import resource_path
from ..utils.text_normalize import normalize_text

APP_NAME = "TypeType"
LINUX_DIR_NAME = "typetype"


def _home_dir() -> Path:
    """家目录（ADR-745）：相对 HOME 钉成绝对路径再用。

    Path.home() 原样采信 $HOME：HOME=relative/home 时返回相对
    路径，config/数据随启动 cwd 分裂（换个目录启动像配置被
    重置）。相对 home 按当前 cwd 钉绝对——位置与旧行为一致，
    但进程内不再漂移。home 不可解析（HOME 未设且 uid 不在
    passwd）时 Path.home() 抛 RuntimeError，原样上抛：没有
    家目录又没给 XDG/APPDATA 时无处可写，静默降级只会把
    数据写进没人找得到的地方。
    """
    home = Path.home()
    return home if home.is_absolute() else home.absolute()


def _xdg_dir(env_name: str, default_parts: tuple[str, ...]) -> Path:
    """Linux XDG 基础目录（ADR-651）：尊重 XDG_CONFIG_HOME /
    XDG_DATA_HOME，与 Qt（QStandardPaths）/ platformdirs 口径一致。

    此前 Linux 分支硬编码 ~/.config 与 ~/.local/share，完全不读
    XDG_*——桌面会话或 Flatpak 沙箱把 XDG 指向别处时，Qt 侧
    （RinUI ui 配置、QML 缓存）跟 XDG 走、后端 config/数据却写
    回真实 HOME，同一应用两套目录分裂；沙箱里 HOME 不可写时
    后端直接写失败。XDG 规范要求相对路径视为无效并忽略，空值
    同样回退默认。

    ADR-745：默认路径惰性求值——此前调用方把
    ``Path.home() / ...`` 作为实参先算好再传进来，XDG 明明
    已给出、home 不可解析（任意 uid 容器/sandbox）时仍在
    求值实参处抛 RuntimeError，XDG 这条逃生通道被堵死。
    """
    value = os.environ.get(env_name)
    if value and Path(value).is_absolute():
        return Path(value) / LINUX_DIR_NAME
    return _home_dir().joinpath(*default_parts)


def _user_root_dir() -> Path:
    system = platform.system()
    if system == "Darwin":
        return _home_dir() / "Library" / "Application Support" / APP_NAME
    if system == "Windows":
        appdata = os.environ.get("APPDATA")
        # ADR-745：与 XDG 同口径，相对 APPDATA 视为无效忽略——
        # 此前原样采信，损坏的环境变量让 config/数据落进启动
        # cwd 的相对子目录，随启动目录分裂。
        if appdata and Path(appdata).is_absolute():
            return Path(appdata) / APP_NAME
        return _home_dir() / "AppData" / "Roaming" / APP_NAME
    return _xdg_dir("XDG_CONFIG_HOME", (".config", LINUX_DIR_NAME))


def user_config_dir() -> Path:
    return _user_root_dir()


def user_data_dir() -> Path:
    system = platform.system()
    if system in {"Darwin", "Windows"}:
        return _user_root_dir()
    return _xdg_dir("XDG_DATA_HOME", (".local", "share", LINUX_DIR_NAME))


def user_config_path() -> Path:
    return user_config_dir() / "config.json"


def log_file_path() -> Path:
    """应用日志文件（ADR-653）：与数据同根，不再硬编码 ~/.typetype。

    此前 logger 自行拼 Path.home() / ".typetype" / "app.log"，与
    config/数据目录分裂（XDG / Flatpak 沙箱 / APPDATA /
    Application Support 全不跟），排障时找不到、沙箱里写回真实 HOME。
    """
    return user_data_dir() / "logs" / "app.log"


def user_texts_dir() -> Path:
    return user_data_dir() / "texts"


def user_ziti_dir() -> Path:
    return user_data_dir() / "ziti"


def user_trainer_dir() -> Path:
    return user_data_dir() / "trainer"


def user_fonts_dir() -> Path:
    return user_data_dir() / "fonts"


def _seed_dir(source_dir: Path, target_dir: Path, suffixes: set[str]) -> int:
    """把内置文件播种到用户目录，永不覆盖已有文件（ADR-686）。

    扫描大小写不敏感（内置 .TXT / .TTF 同样播种）；身份键是
    主干，目标目录已有同主干文件（任意扩展名大小写变体）或
    本轮已播种同主干时跳过，不制造同名双份。
    """
    if not source_dir.exists():
        return 0
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    # ADR-695：已占身份按主干身份键（大小写/NFC-NFD 变体
    # 同身份），不向已有变体旁再播一份视觉同名文件。
    taken_stems = {
        stem_identity_key(p.stem)
        for p in paths_with_suffixes(target_dir, suffixes)
        if p.is_file()
    }
    copied = 0
    for source_file in sorted(
        paths_with_suffixes(source_dir, suffixes), key=lambda p: p.name
    ):
        if (
            not source_file.is_file()
            or stem_identity_key(source_file.stem) in taken_stems
        ):
            continue
        atomic_copy_file(
            source_file, target_dir / normalize_text(source_file.name), mode=0o600
        )
        taken_stems.add(stem_identity_key(source_file.stem))
        copied += 1
    return copied


def ensure_user_texts_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled text files into the writable user texts directory.

    Existing user files are never overwritten. Returns the number of copied files.
    """
    if source_dir is None:
        source_dir = resource_path("resources", "texts")
    return _seed_dir(source_dir, user_texts_dir(), {".txt"})


def ensure_user_ziti_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled ZiTi scheme files into the writable user ZiTi directory."""
    if source_dir is None:
        source_dir = resource_path("resources", "ziti")
    return _seed_dir(source_dir, user_ziti_dir(), {".txt"})


def ensure_user_trainer_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled trainer lexicons into the writable user trainer directory."""
    if source_dir is None:
        source_dir = resource_path("resources", "trainer")
    return _seed_dir(source_dir, user_trainer_dir(), {".txt"})


def ensure_user_fonts_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled font files into the writable user fonts directory.

    Existing user files are never overwritten. Returns the number of copied files.
    """
    if source_dir is None:
        source_dir = resource_path("resources", "fonts")
    return _seed_dir(source_dir, user_fonts_dir(), {".ttf", ".otf", ".ttc"})


def char_stats_db_path() -> Path:
    return user_data_dir() / "char_stats.db"


def typing_totals_path() -> Path:
    return user_data_dir() / "typing_totals.json"


def typing_history_path() -> Path:
    return user_data_dir() / "typing_history.json"


def slice_metrics_prefs_path() -> Path:
    return user_data_dir() / "slice_metrics_prefs.json"


def open_library_view_state_path() -> Path:
    return user_data_dir() / "open_library_view_state.json"


def text_slice_progress_path() -> Path:
    return user_data_dir() / "text_slice_progress.json"


def user_indexes_dir() -> Path:
    return user_data_dir() / "indexes"


def registry_cache_dir() -> Path:
    return user_data_dir() / "registry_cache"


def builtin_ott_repo_dir() -> Path:
    """内置默认 OTT Repo 目录（打包在应用资源中，离线 fallback 用）。"""
    return resource_path("resources", "ott-repo")


def builtin_ott_repo_url() -> str:
    """内置默认 OTT Repo manifest 的 file:// URL。"""
    return (builtin_ott_repo_dir() / "ott-repo.json").as_uri()


def default_ott_hub_url() -> str:
    """默认 OTT 源仓库（hub）manifest URL。

    使用 jsDelivr CDN 而非 raw.githubusercontent.com——raw 直连在国内网络
    常超时（2026-08-13 实测 HTTP 000）。旧 raw URL 订阅由
    ``RepoManifestCache`` 的 jsDelivr 降级兜底（_fetch_manifest_with_mirrors）。
    全新安装首次启动自动订阅；已存在用户配置不自动添加（尊重既有选择）。
    """
    return "https://cdn.jsdelivr.net/gh/whynusn/ott-source-hub@main/ott-repo.json"


def load_common_chars() -> list[str]:
    """加载高频五百中文汉字，用于启动时预热 char_stats 缓存。"""
    try:
        path = resource_path("resources", "texts", "前五百.txt")
        # ADR-664：内置资源亦有界读（正常仅数 KB）。
        text = read_text_limited(path, 1024 * 1024, encoding="gbk")
        return list(dict.fromkeys(c for c in text if "一" <= c <= "鿿"))
    except Exception:
        return []
