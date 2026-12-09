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
        self._use_color = use_color

    def format(self, record: logging.LogRecord) -> str:
        levelname = record.levelname
        if not self._use_color or levelname not in COLORS:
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
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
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


def _format_qt_message(context: Any, message: str) -> str:
    category = getattr(context, "category", "") or "default"
    return f"[Qt:{category}] {message}"


def _should_suppress_qt_message(context: Any, message: str) -> bool:
    category = getattr(context, "category", "") or "default"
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


# Backward compatible API - preserve all existing function signatures
def log_debug(message: str) -> None:
    _logger.debug(message)


def log_debug_enabled() -> bool:
    """热路径惰性日志守卫：debug 未开启时应跳过昂贵的消息构造（f-string/排序等）。"""
    return _logger.isEnabledFor(logging.DEBUG)


def log_info(message: str) -> None:
    _logger.info(message)


def log_warning(message: str) -> None:
    _logger.warning(message)


def log_error(message: str) -> None:
    _logger.error(message)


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
