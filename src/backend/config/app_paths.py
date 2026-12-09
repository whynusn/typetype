"""Platform-specific writable application paths."""

from __future__ import annotations

import os
import platform
from pathlib import Path

from ..utils.atomic_write import atomic_copy_file
from ..utils.file_read import read_text_limited
from ..utils.packaging import resource_path

APP_NAME = "TypeType"
LINUX_DIR_NAME = "typetype"


def _xdg_dir(env_name: str, default: Path) -> Path:
    """Linux XDG 基础目录（ADR-651）：尊重 XDG_CONFIG_HOME /
    XDG_DATA_HOME，与 Qt（QStandardPaths）/ platformdirs 口径一致。

    此前 Linux 分支硬编码 ~/.config 与 ~/.local/share，完全不读
    XDG_*——桌面会话或 Flatpak 沙箱把 XDG 指向别处时，Qt 侧
    （RinUI ui 配置、QML 缓存）跟 XDG 走、后端 config/数据却写
    回真实 HOME，同一应用两套目录分裂；沙箱里 HOME 不可写时
    后端直接写失败。XDG 规范要求相对路径视为无效并忽略，空值
    同样回退默认。
    """
    value = os.environ.get(env_name)
    if value and Path(value).is_absolute():
        return Path(value) / LINUX_DIR_NAME
    return default


def _user_root_dir() -> Path:
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    if system == "Windows":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / APP_NAME
        return Path.home() / "AppData" / "Roaming" / APP_NAME
    return _xdg_dir("XDG_CONFIG_HOME", Path.home() / ".config" / LINUX_DIR_NAME)


def user_config_dir() -> Path:
    return _user_root_dir()


def user_data_dir() -> Path:
    system = platform.system()
    if system in {"Darwin", "Windows"}:
        return _user_root_dir()
    return _xdg_dir("XDG_DATA_HOME", Path.home() / ".local" / "share" / LINUX_DIR_NAME)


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


def ensure_user_texts_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled text files into the writable user texts directory.

    Existing user files are never overwritten. Returns the number of copied files.
    """
    if source_dir is None:
        source_dir = resource_path("resources", "texts")
    if not source_dir.exists():
        return 0

    target_dir = user_texts_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for source_file in sorted(source_dir.glob("*.txt")):
        target_file = target_dir / source_file.name
        if target_file.exists():
            continue
        atomic_copy_file(source_file, target_file)
        copied += 1
    return copied


def ensure_user_ziti_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled ZiTi scheme files into the writable user ZiTi directory."""
    if source_dir is None:
        source_dir = resource_path("resources", "ziti")
    if not source_dir.exists():
        return 0

    target_dir = user_ziti_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for source_file in sorted(source_dir.glob("*.txt")):
        target_file = target_dir / source_file.name
        if target_file.exists():
            continue
        atomic_copy_file(source_file, target_file)
        copied += 1
    return copied


def ensure_user_trainer_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled trainer lexicons into the writable user trainer directory."""
    if source_dir is None:
        source_dir = resource_path("resources", "trainer")
    if not source_dir.exists():
        return 0

    target_dir = user_trainer_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for source_file in sorted(source_dir.glob("*.txt")):
        target_file = target_dir / source_file.name
        if target_file.exists():
            continue
        atomic_copy_file(source_file, target_file)
        copied += 1
    return copied


def ensure_user_fonts_seeded(source_dir: Path | None = None) -> int:
    """Copy bundled font files into the writable user fonts directory.

    Existing user files are never overwritten. Returns the number of copied files.
    """
    if source_dir is None:
        source_dir = resource_path("resources", "fonts")
    if not source_dir.exists():
        return 0

    target_dir = user_fonts_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for source_file in sorted(source_dir.glob("*.ttf")):
        target_file = target_dir / source_file.name
        if target_file.exists():
            continue
        atomic_copy_file(source_file, target_file)
        copied += 1
    for source_file in sorted(source_dir.glob("*.otf")):
        target_file = target_dir / source_file.name
        if target_file.exists():
            continue
        atomic_copy_file(source_file, target_file)
        copied += 1
    return copied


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
