"""ADR-609: logger.py 剩余单点盲区目标测试收口。

缺口来源：ADR-608 轮全量覆盖报告（coverage --branch --source=src）：
src/backend/utils/logger.py 86%（88 句 / 9 缺失 / 6 未走完弧）：
  38->40 ColoredFormatter.format 未着色弧；47 _get_log_level 调试开关；
  101 _qt_log_level QtInfoMsg；104 _qt_log_level 兜底 ERROR；
  120 拦截器警告压制；135 install 已安装早退；
  173-180 get_log_level() 整方法；185 is_debug_enabled()。
生产代码零改动；QML 一字未动。
"""

import logging

import pytest

import src.backend.utils.logger as logger_module
from PySide6.QtCore import QtMsgType


# ---------------------------------------------------------------- A: 着色格式器
def _record(level: int, message: str) -> logging.LogRecord:
    return logging.LogRecord("adr609", level, __file__, 1, message, (), None)


def _formatter() -> logger_module.ColoredFormatter:
    return logger_module.ColoredFormatter(
        "%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S"
    )


def test_a1_format_leaves_unknown_levelname_uncolored() -> None:
    record = _record(5, "hello custom")
    assert record.levelname == "Level 5"
    out = _formatter().format(record)
    assert "Level 5" in out
    assert "hello custom" in out
    assert record.levelname == "Level 5"


def test_a2_format_wraps_known_levelname_with_color() -> None:
    record = _record(logging.WARNING, "hello warning")
    out = _formatter().format(record)
    # ADR-653: colored output, but the record itself is restored so
    # later handlers (file) do not inherit ANSI escapes.
    assert "\033[33mWARNING\033[0m" in out
    assert record.levelname == "WARNING"
    assert "hello warning" in out


# ------------------------------------------------------------ B: _get_log_level
@pytest.mark.parametrize("flag", ["1", "true", "yes", "on", "TRUE", " 1 "])
def test_b1_debug_flag_values_enable_debug(monkeypatch, flag: str) -> None:
    monkeypatch.setenv("TYPETYPE_DEBUG", flag)
    monkeypatch.setenv("TYPETYPE_LOG_LEVEL", "error")
    assert logger_module._get_log_level() == logging.DEBUG


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("debug", logging.DEBUG),
        ("info", logging.INFO),
        ("warning", logging.WARNING),
        ("error", logging.ERROR),
        ("INFO", logging.INFO),
    ],
)
def test_b2_named_levels_map(monkeypatch, name: str, expected: int) -> None:
    monkeypatch.delenv("TYPETYPE_DEBUG", raising=False)
    monkeypatch.setenv("TYPETYPE_LOG_LEVEL", name)
    assert logger_module._get_log_level() == expected


def test_b3_unknown_level_name_falls_back_to_warning(monkeypatch) -> None:
    monkeypatch.delenv("TYPETYPE_DEBUG", raising=False)
    monkeypatch.setenv("TYPETYPE_LOG_LEVEL", "verbose")
    assert logger_module._get_log_level() == logging.WARNING


def test_b4_debug_flag_beats_level_name(monkeypatch) -> None:
    monkeypatch.setenv("TYPETYPE_DEBUG", "on")
    monkeypatch.setenv("TYPETYPE_LOG_LEVEL", "error")
    assert logger_module._get_log_level() == logging.DEBUG


def test_b5_no_env_vars_default_to_warning(monkeypatch) -> None:
    monkeypatch.delenv("TYPETYPE_DEBUG", raising=False)
    monkeypatch.delenv("TYPETYPE_LOG_LEVEL", raising=False)
    assert logger_module._get_log_level() == logging.WARNING


# ------------------------------------------------------- C: Qt 消息级别映射
@pytest.mark.parametrize(
    ("msg_type", "expected"),
    [
        (QtMsgType.QtDebugMsg, logging.DEBUG),
        (QtMsgType.QtInfoMsg, logging.INFO),
        (QtMsgType.QtWarningMsg, logging.WARNING),
        (QtMsgType.QtCriticalMsg, logging.ERROR),
        (QtMsgType.QtFatalMsg, logging.ERROR),
    ],
)
def test_c1_qt_log_level_maps_each_message_type(
    msg_type: QtMsgType, expected: int
) -> None:
    assert logger_module._qt_log_level(msg_type) == expected


class _DummyLogger:
    def __init__(self) -> None:
        self.messages: list[tuple[int, str]] = []

    def log(self, level: int, message: str) -> None:
        self.messages.append((level, message))


def test_c2_handler_routes_info_message_with_default_category(monkeypatch) -> None:
    dummy = _DummyLogger()
    monkeypatch.setattr(logger_module, "_logger", dummy)
    logger_module._qt_message_handler(QtMsgType.QtInfoMsg, object(), "info message")
    assert dummy.messages == [(logging.INFO, "[Qt:default] info message")]


def test_c3_handler_routes_critical_message_as_error(monkeypatch) -> None:
    dummy = _DummyLogger()
    monkeypatch.setattr(logger_module, "_logger", dummy)
    logger_module._qt_message_handler(
        QtMsgType.QtCriticalMsg, object(), "critical message"
    )
    assert dummy.messages == [(logging.ERROR, "[Qt:default] critical message")]


# ------------------------------------------------------------- D: 消息压制
def test_d1_handler_suppresses_interceptor_warning(monkeypatch) -> None:
    dummy = _DummyLogger()
    monkeypatch.setattr(logger_module, "_logger", dummy)
    logger_module._qt_message_handler(
        QtMsgType.QtWarningMsg,
        object(),
        "Attempting to set another interceptor on QQuickText.color",
    )
    assert dummy.messages == []


def test_d2_should_suppress_interceptor_message() -> None:
    assert logger_module._should_suppress_qt_message(
        object(), "Attempting to set another interceptor on X"
    )
    assert not logger_module._should_suppress_qt_message(
        object(), "some ordinary warning"
    )


def test_d3_handler_suppresses_macos_keymapper_mismatch(monkeypatch) -> None:
    dummy = _DummyLogger()
    monkeypatch.setattr(logger_module, "_logger", dummy)

    class Context:
        category = "qt.qpa.keymapper"

    logger_module._qt_message_handler(
        QtMsgType.QtWarningMsg,
        Context(),
        "Mismatch between Cocoa 'r' and Carbon '\\x0' for virtual key 15",
    )
    assert dummy.messages == []


# ------------------------------------------------- E: install 已安装早退
def test_e1_install_returns_false_when_already_installed(monkeypatch) -> None:
    calls: list = []
    previous_installed = logger_module._qt_message_handler_installed
    monkeypatch.setattr(
        logger_module, "qInstallMessageHandler", lambda handler: calls.append(handler)
    )
    try:
        logger_module._qt_message_handler_installed = True
        assert logger_module.install_qt_message_handler() is False
        assert calls == []
        assert logger_module._qt_message_handler_installed is True
    finally:
        logger_module._qt_message_handler_installed = previous_installed


# ---------------------------------------------------------- F: get_log_level
@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (logging.DEBUG, "debug"),
        (logging.INFO, "info"),
        (logging.WARNING, "warning"),
        (logging.ERROR, "error"),
        (logging.CRITICAL, "warning"),
    ],
)
def test_f1_get_log_level_maps_effective_level(
    monkeypatch, level: int, expected: str
) -> None:
    probe = logging.getLogger(f"adr609-probe-{level}")
    probe.setLevel(level)
    monkeypatch.setattr(logger_module, "_logger", probe)
    assert logger_module.get_log_level() == expected


# -------------------------------------------------------- G: is_debug_enabled
def test_g1_is_debug_enabled_true_when_debug_level(monkeypatch) -> None:
    probe = logging.getLogger("adr609-probe-debug")
    probe.setLevel(logging.DEBUG)
    monkeypatch.setattr(logger_module, "_logger", probe)
    assert logger_module.is_debug_enabled() is True


def test_g2_is_debug_enabled_false_when_warning_level(monkeypatch) -> None:
    probe = logging.getLogger("adr609-probe-warning")
    probe.setLevel(logging.WARNING)
    monkeypatch.setattr(logger_module, "_logger", probe)
    assert logger_module.is_debug_enabled() is False


# ------------------------------------------- H: 向后兼容 log_* 直通 API
class _RecordingLogger:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def debug(self, message: str) -> None:
        self.calls.append(("debug", message))

    def info(self, message: str) -> None:
        self.calls.append(("info", message))

    def warning(self, message: str) -> None:
        self.calls.append(("warning", message))

    def error(self, message: str) -> None:
        self.calls.append(("error", message))

    def log(self, level: int, message: str) -> None:
        # ADR-723: log_* 统一走 _logger.log(level, 清洗后消息)
        import logging

        self.calls.append((logging.getLevelName(level).lower(), message))


def test_h1_log_debug_forwards_message(monkeypatch) -> None:
    recorder = _RecordingLogger()
    monkeypatch.setattr(logger_module, "_logger", recorder)
    logger_module.log_debug("debug text")
    assert recorder.calls == [("debug", "debug text")]


def test_h2_log_info_forwards_message(monkeypatch) -> None:
    recorder = _RecordingLogger()
    monkeypatch.setattr(logger_module, "_logger", recorder)
    logger_module.log_info("info text")
    assert recorder.calls == [("info", "info text")]


def test_h3_log_error_forwards_message(monkeypatch) -> None:
    recorder = _RecordingLogger()
    monkeypatch.setattr(logger_module, "_logger", recorder)
    logger_module.log_error("error text")
    assert recorder.calls == [("error", "error text")]


@pytest.mark.parametrize(
    ("level", "expected"),
    [(logging.DEBUG, True), (logging.WARNING, False)],
)
def test_h4_log_debug_enabled_mirrors_logger_level(
    monkeypatch, level: int, expected: bool
) -> None:
    probe = logging.getLogger(f"adr609-probe-guard-{level}")
    probe.setLevel(level)
    monkeypatch.setattr(logger_module, "_logger", probe)
    assert logger_module.log_debug_enabled() is expected
