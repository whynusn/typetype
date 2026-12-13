"""Logging configuration for Typetype.

Supports:
- Environment variable TYPETYPE_DEBUG=1 enables debug output
- Environment variable TYPETYPE_LOG_LEVEL overrides log level
- Environment variable TYPETYPE_LOG_FILE overrides the log file path
  (default: app_paths.log_file_path(), ADR-653)
- Simultaneous output to console and rotating log file
- Automatic log rotation (10MB per file, keep 5 backups)
- Backward compatible with existing log_* API
"""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from PySide6.QtCore import QtMsgType, qInstallMessageHandler

from .file_read import ensure_regular_file

# ANSI color codes for console output
COLORS = {
    "DEBUG": "\033[36m",  # Cyan
    "INFO": "\033[32m",  # Green
    "WARNING": "\033[33m",  # Yellow
    "ERROR": "\033[31m",  # Red
    "RESET": "\033[0m",
}

_MAX_SIZE = 10 * 1024 * 1024  # 10 MB
_BACKUP_COUNT = 5  # Keep 5 rotated files
_qt_message_handler_installed = False


class ColoredFormatter(logging.Formatter):
    """Console formatter with ANSI color by log level.

    ADR-653: never mutate the record permanently — the same record is
    formatted by every handler in order, so a colored levelname used to
    leak ANSI escapes into the file log (and break its %-8s padding).
    ``use_color=False`` (non-tty console: CI, redirected stderr) keeps
    the output plain.
    """

    def __init__(self, *args: Any, use_color: bool = True, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # ADR-723：只认真 bool，"false" 字符串不再为真。
        self._use_color = use_color is True

    def format(self, record: logging.LogRecord) -> str:
        levelname = record.levelname
        if (
            not self._use_color
            or not isinstance(levelname, str)
            or levelname not in COLORS
        ):
            return super().format(record)
        record.levelname = f"{COLORS[levelname]}{levelname}{COLORS['RESET']}"
        try:
            return super().format(record)
        finally:
            record.levelname = levelname


def _get_log_level() -> int:
    """Get log level from environment variables."""
    debug_flag = os.getenv("TYPETYPE_DEBUG", "").strip().lower()
    if debug_flag in {"1", "true", "yes", "on"}:
        return logging.DEBUG

    level_name = os.getenv("TYPETYPE_LOG_LEVEL", "warning").strip().lower()
    level_map = {
        "debug": logging.DEBUG,
        "info": logging.INFO,
        "warning": logging.WARNING,
        "error": logging.ERROR,
    }
    return level_map.get(level_name, logging.WARNING)


_OWNED_MARK = "_typetype_owned_handler"


class _PrivateRotatingFileHandler(RotatingFileHandler):
    """新建与轮转出的日志文件一律 0o600（ADR-748）。

    RotatingFileHandler 不收 FileHandler 的 opener 参数，
    重写 _open 以 os.open 钉创建权限，不吃 umask 022 的
    全员可读；存量文件打开不改权限（默认路径存量由
    _setup_logging 收紧，用户显式路径不收紧）。
    """

    def _open(self):  # noqa: ANN202 - 与 logging 内部口径一致
        fd = os.open(self.baseFilename, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        return os.fdopen(fd, self.mode, encoding=self.encoding, errors=self.errors)


def _resolve_log_file() -> Path:
    override = os.getenv("TYPETYPE_LOG_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    # 惰性导入：config/__init__ 经 runtime_config 反向导入本模块，
    # 顶层导入 app_paths 会在 logger 先被导入时循环（ADR-653）。
    # app_paths 是叶子模块（ARCHITECTURE 分层例外），此处只取路径。
    from ..config.app_paths import log_file_path

    return log_file_path()


def _setup_logging() -> None:
    """Setup root logger with console and rotating file handlers.

    ADR-653: only replace handlers this module installed (marked
    ``_OWNED_MARK``) and close them — previously every root handler was
    dropped (embedders'/pytest's included) and replaced file handlers
    were never closed (fd leak; on Windows the open log stays locked).
    File setup must never break import: an unresolvable home raises
    RuntimeError from Path.home(), not OSError, and used to propagate
    out of the import-time call below.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(_get_log_level())

    for handler in list(root_logger.handlers):
        if getattr(handler, _OWNED_MARK, False):
            root_logger.removeHandler(handler)
            handler.close()

    # Console handler; color only on a real terminal.
    console_handler = logging.StreamHandler()
    setattr(console_handler, _OWNED_MARK, True)
    stream = console_handler.stream or sys.stderr
    console_handler.setFormatter(
        ColoredFormatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            "%H:%M:%S",
            use_color=bool(getattr(stream, "isatty", lambda: False)()),
        )
    )
    root_logger.addHandler(console_handler)

    # Rotating file handler (only if the log directory is usable)
    try:
        log_file = _resolve_log_file()
        log_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # ADR-747：日志路径是 FIFO 时 RotatingFileHandler 打开
        # 即阻塞、import 期挂死；已存在且非普通文件则抛 OSError
        # 走下方降级（关文件日志，控制台照常）。
        if log_file.exists():
            ensure_regular_file(log_file)
            # ADR-748：默认日志路径的存量文件收紧到 0o600
            # （日志含本机路径与错误细节，旧口径 umask 022
            # 下全员可读）；用户显式 TYPETYPE_LOG_FILE 指向的
            # 文件不收紧（可能是共享收集路径），只管新建。
            # 符号链接不跟随收紧，免得改到链接目标的权限。
            if not os.getenv("TYPETYPE_LOG_FILE", "").strip() and (
                not log_file.is_symlink()
            ):
                try:
                    os.chmod(log_file, 0o600)
                except OSError:
                    pass
        file_handler = _PrivateRotatingFileHandler(
            log_file,
            maxBytes=_MAX_SIZE,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
        )
    except (OSError, RuntimeError) as exc:
        root_logger.warning("File logging disabled: %s", exc)
        return

    setattr(file_handler, _OWNED_MARK, True)
    file_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)-8s] %(message)s", "%Y-%m-%d %H:%M:%S"
        )
    )
    root_logger.addHandler(file_handler)


def _qt_log_level(msg_type: QtMsgType) -> int:
    if msg_type == QtMsgType.QtDebugMsg:
        return logging.DEBUG
    if msg_type == QtMsgType.QtInfoMsg:
        return logging.INFO
    if msg_type == QtMsgType.QtWarningMsg:
        return logging.WARNING
    return logging.ERROR


def _clean_category(context: Any) -> str:
    category = getattr(context, "category", "")
    if not isinstance(category, str) or not category:
        return "default"
    return category[:128]


def _format_qt_message(context: Any, message: str) -> str:
    return f"[Qt:{_clean_category(context)}] {_clean_log_message(message)}"


def _should_suppress_qt_message(context: Any, message: str) -> bool:
    if not isinstance(message, str):
        return False
    category = _clean_category(context)
    if category == "qt.qpa.keymapper" and message.startswith("Mismatch between Cocoa "):
        return True
    # Qt QQuickText.color 只允许一个动画拦截器，
    # RinUI Icon.qml 的 Behavior on color 触发此警告，
    # 详见 docs/history/fix-icon-behavior-on-color.md
    if "Attempting to set another interceptor on" in message:
        return True
    return False


def _qt_message_handler(msg_type: QtMsgType, context: Any, message: str) -> None:
    if _should_suppress_qt_message(context, message):
        return
    _logger.log(_qt_log_level(msg_type), _format_qt_message(context, message))


def install_qt_message_handler() -> bool:
    """Install a Qt message handler so QML/Qt logs are routed through Python logging."""
    global _qt_message_handler_installed

    if _qt_message_handler_installed:
        return False

    qInstallMessageHandler(_qt_message_handler)
    _qt_message_handler_installed = True
    return True


# Initialize logging on module import
_setup_logging()

# Get the module-level logger for our functions
_logger = logging.getLogger(__name__)


# ADR-723：单条日志消息上限，毒化巨串不无界驻留/回显。
_MAX_LOG_MESSAGE_CHARS = 16_384


def _clean_log_message(message: Any) -> str:
    """日志消息清洗（ADR-723）。

    非 str 只记类型名（容器 repr 不回显驻留、毒化 __str__
    不触发）；超长截断；孤立代理换 U+FFFD（文件 handler
    UTF-8 编码不崩）。合法消息逐字不变。
    """
    if not isinstance(message, str):
        return f"<{type(message).__name__}>"
    if len(message) > _MAX_LOG_MESSAGE_CHARS:
        message = message[:_MAX_LOG_MESSAGE_CHARS] + "…[truncated]"
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in message):
        message = "".join(
            "\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in message
        )
    return message


def _log(level: int, message: Any) -> None:
    # 无 args 传参：消息里的 % 占位符只作字面文本，
    # 不被 logging 当格式串消费。
    _logger.log(level, _clean_log_message(message))


# Backward compatible API - preserve all existing function signatures
def log_debug(message: str) -> None:
    _log(logging.DEBUG, message)


def log_debug_enabled() -> bool:
    """热路径惰性日志守卫：debug 未开启时应跳过昂贵的消息构造（f-string/排序等）。"""
    return _logger.isEnabledFor(logging.DEBUG)


def log_info(message: str) -> None:
    _log(logging.INFO, message)


def log_warning(message: str) -> None:
    _log(logging.WARNING, message)


def log_error(message: str) -> None:
    _log(logging.ERROR, message)


def get_log_level() -> str:
    """Get current log level name for backward compatibility."""
    level = _logger.getEffectiveLevel()
    name_map = {
        logging.DEBUG: "debug",
        logging.INFO: "info",
        logging.WARNING: "warning",
        logging.ERROR: "error",
    }
    return name_map.get(level, "warning")


def is_debug_enabled() -> bool:
    """Check if debug logging is enabled."""
    return _logger.isEnabledFor(logging.DEBUG)
