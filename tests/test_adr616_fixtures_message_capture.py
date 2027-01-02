"""ADR-616：tools/ui_probe fixtures.py + message_capture.py 目标测试收口。

范围：fixtures.py（52 句）+ message_capture.py（97 句），合计 149 句；
全量 --source=tools,scripts 实测两者合计 95 缺失 + 2 未走完弧（ADR-615
时点快照；本轮先重测新鲜基线确认）。

生产代码一字未动：只加测试锁定 fixture 值解析（$listmodel / $qml /
未知形式）与 Qt 消息捕获（退出期解析 / 采集 / 安装转发 / 日志 sink）。
"""

from __future__ import annotations

import json
import logging
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QtMsgType, QUrl, qInstallMessageHandler, qWarning
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.fixtures as fixtures_mod  # noqa: E402
from ui_probe.fixtures import (  # noqa: E402
    _create_list_model,
    _error_text,
    _evaluate_expression,
    fixtures_for_target,
    load_fixtures,
    resolve_fixture_value,
    unused_fixture_keys,
)
from ui_probe.message_capture import (  # noqa: E402
    CapturedMessage,
    MessageCollector,
    _QT_BRIDGE_LOGGER,
    parse_exit_messages,
)


def _ensure_app() -> QGuiApplication:
    # ADR-459/461 同款：QQmlEngine 需要 QGuiApplication（纯 QCoreApplication
    # 下 QML 引擎不可用）；已有实例时沿用，不重复创建。
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(["test"])
    return app


@pytest.fixture()
def engine() -> QQmlEngine:
    _ensure_app()
    return QQmlEngine()


def _inject_fixture_model(engine: QQmlEngine, model: object):
    """按 loader.py 的用法把 fixture 值注进 QML 对象并读回。

    ``_create_list_model`` 的局部 QQmlComponent 在返回后即析构，裸返回
    的 Python 包装随之失效（loader.py 同款注释：组件销毁会连带删除它
    创建的对象）；只有注进 QML 对象属性后，C++ 对象才由 QML 侧持有、
    可经该属性读回。断言一律走读回的对象，不碰裸包装。
    """
    component = QQmlComponent(engine)
    component.setData(b"import QtQuick 2.15\nQtObject { property var m }\n", QUrl())
    instance = component.createObject(None, {"m": model})
    assert instance is not None
    QQmlEngine.setObjectOwnership(instance, QQmlEngine.CppOwnership)
    return component, instance


@contextmanager
def _preserved_qt_handler():
    """保存当前 Qt 消息 handler，退出时原样装回。

    pytest（经 pytest-qt）在捕获开启时预装自己的 handler；测试不得假设
    “安装时无前任 handler”，也不得用 ``qInstallMessageHandler(None)``
    把它清掉。快照用一次安装取回前任、再立即装回的方式，不干扰在途消息。
    """
    probe = lambda *args: None  # noqa: E731
    previous = qInstallMessageHandler(probe)
    qInstallMessageHandler(previous)
    try:
        yield previous
    finally:
        qInstallMessageHandler(previous)


# ------------------------------------------------------------------
# fixtures.py：load_fixtures
# ------------------------------------------------------------------


def test_load_fixtures_missing_file_returns_empty(tmp_path: Path) -> None:
    assert load_fixtures(tmp_path / "no-such.json") == {}


def test_load_fixtures_valid_file(tmp_path: Path) -> None:
    path = tmp_path / "fixtures.json"
    path.write_text(
        json.dumps({"src/qml/A.qml": {"fontModel": {"$listmodel": True}}}),
        encoding="utf-8",
    )
    assert load_fixtures(path) == {"src/qml/A.qml": {"fontModel": {"$listmodel": True}}}


def test_load_fixtures_non_dict_top_level_rejected(tmp_path: Path) -> None:
    path = tmp_path / "fixtures.json"
    path.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ValueError, match="顶层应为对象"):
        load_fixtures(path)


def test_load_fixtures_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "fixtures.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_fixtures(path)


def test_load_fixtures_real_repo_file() -> None:
    data = load_fixtures(TOOLS_DIR / "ui_probe" / "fixtures.json")
    assert isinstance(data, dict) and data
    assert all(isinstance(v, dict) for v in data.values())


# ------------------------------------------------------------------
# fixtures.py：fixtures_for_target / unused_fixture_keys
# ------------------------------------------------------------------


def test_fixtures_for_target_hit_and_miss() -> None:
    fixtures = {"a.qml": {"x": 1}, "b.qml": {"y": 2}}
    assert fixtures_for_target(fixtures, "a.qml") == {"x": 1}
    assert fixtures_for_target(fixtures, "missing.qml") == {}


def test_unused_fixture_keys_sorted() -> None:
    fixtures = {"z.qml": {}, "a.qml": {}, "kept.qml": {}}
    assert unused_fixture_keys(fixtures, {"kept.qml"}) == ["a.qml", "z.qml"]
    assert unused_fixture_keys(fixtures, {"kept.qml", "a.qml", "z.qml"}) == []


# ------------------------------------------------------------------
# fixtures.py：resolve_fixture_value
# ------------------------------------------------------------------


def test_resolve_primitive_passthrough(engine: QQmlEngine) -> None:
    assert resolve_fixture_value(engine, "text") == "text"
    assert resolve_fixture_value(engine, 42) == 42
    assert resolve_fixture_value(engine, None) is None
    assert resolve_fixture_value(engine, True) is True
    values = [1, 2]
    assert resolve_fixture_value(engine, values) is values


def test_resolve_listmodel(engine: QQmlEngine) -> None:
    model = resolve_fixture_value(engine, {"$listmodel": True})
    assert model is not None
    _, instance = _inject_fixture_model(engine, model)
    assert instance.property("m").property("count") == 0


def test_resolve_qml_arithmetic(engine: QQmlEngine) -> None:
    assert resolve_fixture_value(engine, {"$qml": "1 + 2"}) == 3


def test_resolve_qml_object_literal_becomes_dict(engine: QQmlEngine) -> None:
    assert resolve_fixture_value(engine, {"$qml": "({a: 1})"}) == {"a": 1}


def test_resolve_qml_array_literal_becomes_list(engine: QQmlEngine) -> None:
    assert resolve_fixture_value(engine, {"$qml": "[1, 2]"}) == [1, 2]


def test_resolve_qml_non_string_coerced(engine: QQmlEngine) -> None:
    assert resolve_fixture_value(engine, {"$qml": 42}) == 42


def test_resolve_listmodel_wins_over_qml(engine: QQmlEngine) -> None:
    model = resolve_fixture_value(engine, {"$listmodel": True, "$qml": "1 + 2"})
    assert model is not None
    _, instance = _inject_fixture_model(engine, model)
    assert instance.property("m").property("count") == 0


def test_resolve_unknown_form_rejected(engine: QQmlEngine) -> None:
    with pytest.raises(ValueError, match="未知 fixture 形式"):
        resolve_fixture_value(engine, {"$foo": 1})


# ------------------------------------------------------------------
# fixtures.py：_create_list_model / _evaluate_expression / _error_text
# ------------------------------------------------------------------


class _FakeQmlError:
    def __init__(self, text: str) -> None:
        self._text = text

    def description(self) -> str:
        return self._text


class _FailingComponent:
    """create() 恒返回 None 的 QQmlComponent 替身。"""

    def __init__(self, engine: QQmlEngine) -> None:
        self._engine = engine

    def setData(self, data: bytes, url) -> None:  # noqa: ANN001
        pass

    def create(self):
        return None

    def errors(self):
        return [_FakeQmlError("boom")]


def test_create_list_model_failure_raises(
    engine: QQmlEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fixtures_mod, "QQmlComponent", _FailingComponent)
    with pytest.raises(RuntimeError, match=r"ListModel 创建失败: boom"):
        _create_list_model(engine)


def test_evaluate_expression_error_raises(engine: QQmlEngine) -> None:
    with pytest.raises(RuntimeError, match="fixture 表达式求值失败"):
        _evaluate_expression(engine, "1 +")


def test_evaluate_expression_error_text_contains_syntax_error(
    engine: QQmlEngine,
) -> None:
    with pytest.raises(RuntimeError, match="SyntaxError"):
        _evaluate_expression(engine, "1 +")


class _BareValueExpression:
    """evaluate() 返回裸值而非 (value, ok) 二元组的 QQmlExpression 替身。

    本机 PySide6 恒返回二元组，``isinstance(value, tuple)`` 的 False 弧
    只有替身才走得到（对应源码注释里的“未来版本若返回裸值”形态）。
    """

    def __init__(self, context, parent, expression: str) -> None:  # noqa: ANN001
        self._expression = expression

    def evaluate(self):
        return 7

    def hasError(self) -> bool:
        return False


def test_evaluate_expression_bare_value_passthrough(
    engine: QQmlEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fixtures_mod, "QQmlExpression", _BareValueExpression)
    assert _evaluate_expression(engine, "7") == 7


def test_error_text_prefers_to_string() -> None:
    expr = SimpleNamespace(error=lambda: SimpleNamespace(toString=lambda: "E: bad"))
    assert _error_text(expr) == "E: bad"


def test_error_text_falls_back_to_description() -> None:
    expr = SimpleNamespace(
        error=lambda: SimpleNamespace(description=lambda: "desc text")
    )
    assert _error_text(expr) == "desc text"


class _PlainError:
    def __str__(self) -> str:
        return "plain-error"


def test_error_text_falls_back_to_str() -> None:
    expr = SimpleNamespace(error=lambda: _PlainError())
    assert _error_text(expr) == "plain-error"


# ------------------------------------------------------------------
# message_capture.py：parse_exit_messages
# ------------------------------------------------------------------


def test_parse_exit_messages_empty_and_none() -> None:
    assert parse_exit_messages("") == []
    assert parse_exit_messages(None) == []  # type: ignore[arg-type]


def test_parse_exit_messages_console_levels() -> None:
    stderr = "\n".join(
        [
            "12:34:56 [DEBUG] [Qt:qml] debug note",
            "12:34:56 [INFO] [Qt:qqml] info note",
            '12:34:56 [WARNING] [Qt:qml] Binding loop detected for property "x"',
            "12:34:56 [ERROR] [Qt:qt] error note",
            "12:34:56 [CRITICAL] [Qt:] critical note",
        ]
    )
    found = parse_exit_messages(stderr)
    assert [m.severity for m in found] == [
        "debug",
        "info",
        "warning",
        "critical",
        "critical",
    ]
    assert [m.category for m in found] == ["qml", "qqml", "qml", "qt", ""]
    assert found[2].message == 'Binding loop detected for property "x"'
    assert all(m.file == "<exit>" and m.line == 0 for m in found)


def test_parse_exit_messages_raw_fatal_lines() -> None:
    stderr = "\n".join(
        [
            "QThread: Destroyed while thread 0x123 still running",
            "QObject: Cannot create children for a parent that is in a different thread",
        ]
    )
    found = parse_exit_messages(stderr)
    assert len(found) == 2
    assert all(m.severity == "critical" and m.category == "qt" for m in found)
    assert found[0].message.startswith("QThread: Destroyed while thread")
    assert found[1].message.startswith("QObject: Cannot create children")


def test_parse_exit_messages_skips_unrelated_lines() -> None:
    stderr = "\n".join(
        [
            "hello world",
            "12:34:56 [TRACE] [Qt:qml] unknown level never matches the regex",
            "12:34:56 [WARNING] [Qt:qml] real warning",
        ]
    )
    found = parse_exit_messages(stderr)
    assert len(found) == 1
    assert found[0].message == "real warning"


def test_parse_exit_messages_console_wins_over_raw_fatal() -> None:
    line = "12:34:56 [WARNING] [Qt:qml] QThread: Destroyed while thread"
    found = parse_exit_messages(line)
    assert len(found) == 1
    assert found[0].severity == "warning"
    assert found[0].category == "qml"


# ------------------------------------------------------------------
# message_capture.py：MessageCollector 采集
# ------------------------------------------------------------------


def test_record_appends_message() -> None:
    collector = MessageCollector()
    collector._record("warning", "qml", "boom", "/a.qml", 3)
    assert collector.messages == [
        CapturedMessage(
            severity="warning", category="qml", message="boom", file="/a.qml", line=3
        )
    ]


def test_record_filters_benign_prefixes() -> None:
    collector = MessageCollector()
    collector._record(
        "warning", "qml", "Populating font family aliases took 123ms", "", 0
    )
    collector._record(
        "warning", "qml", "QFontDatabase: Cannot find font directory", "", 0
    )
    assert collector.messages == []


def test_record_keeps_benign_text_mid_message() -> None:
    collector = MessageCollector()
    collector._record(
        "warning",
        "qml",
        "note: Populating font family aliases took 123ms",
        "",
        0,
    )
    assert len(collector.messages) == 1


def test_handler_maps_severity_and_defaults() -> None:
    collector = MessageCollector()
    collector._handler(QtMsgType.QtCriticalMsg, SimpleNamespace(), "fatal-ish")
    assert collector.messages == [
        CapturedMessage(
            severity="critical", category="", message="fatal-ish", file="", line=0
        )
    ]


def test_handler_unknown_mode_falls_back_to_str() -> None:
    collector = MessageCollector()
    collector._handler(999, SimpleNamespace(), "weird")
    assert collector.messages[0].severity == "999"


def test_handler_reads_context_location() -> None:
    collector = MessageCollector()
    context = SimpleNamespace(category="qml", file="/a.qml", line=42)
    collector._handler(QtMsgType.QtWarningMsg, context, "warn")
    message = collector.messages[0]
    assert (message.category, message.file, message.line) == ("qml", "/a.qml", 42)


def test_handler_forwards_to_previous_when_enabled() -> None:
    collector = MessageCollector()
    calls: list = []

    def previous(mode, context, message) -> None:
        calls.append((mode, message))

    collector._previous = previous
    collector._forward = True
    collector._handler(QtMsgType.QtWarningMsg, SimpleNamespace(), "hi")
    assert calls == [(QtMsgType.QtWarningMsg, "hi")]
    assert len(collector.messages) == 1


def test_handler_skips_forward_when_disabled() -> None:
    collector = MessageCollector()
    calls: list = []
    collector._previous = lambda mode, context, message: calls.append(message)
    collector._forward = False
    collector._handler(QtMsgType.QtWarningMsg, SimpleNamespace(), "hi")
    assert calls == []
    assert len(collector.messages) == 1


def test_handler_skips_non_callable_previous() -> None:
    collector = MessageCollector()
    collector._previous = "not-a-handler"
    collector._forward = True
    collector._handler(QtMsgType.QtWarningMsg, SimpleNamespace(), "hi")
    assert len(collector.messages) == 1


def test_from_log_record_parses_qt_prefix_and_location() -> None:
    collector = MessageCollector()
    record = logging.makeLogRecord(
        {
            "msg": "[Qt:qml] file:///a/b.qml:375:5: QML Connections: boom",
            "levelname": "WARNING",
        }
    )
    collector._from_log_record(record)
    assert collector.messages == [
        CapturedMessage(
            severity="warning",
            category="qml",
            message="file:///a/b.qml:375:5: QML Connections: boom",
            file="/a/b.qml",
            line=375,
        )
    ]


def test_from_log_record_plain_message_and_error_level() -> None:
    collector = MessageCollector()
    record = logging.makeLogRecord({"msg": "plain app log", "levelname": "ERROR"})
    collector._from_log_record(record)
    assert collector.messages[0].severity == "critical"
    assert collector.messages[0].category == ""
    assert collector.messages[0].message == "plain app log"


def test_from_log_record_unknown_level_lowercased() -> None:
    collector = MessageCollector()
    record = logging.makeLogRecord({"msg": "odd", "levelname": "TRACE"})
    collector._from_log_record(record)
    assert collector.messages[0].severity == "trace"


def test_from_log_record_get_message_failure_is_silent() -> None:
    collector = MessageCollector()
    record = SimpleNamespace(
        getMessage=lambda: (_ for _ in ()).throw(RuntimeError("boom")),
        levelname="WARNING",
    )
    collector._from_log_record(record)  # 不抛
    assert collector.messages == []


# ------------------------------------------------------------------
# message_capture.py：MessageCollector 安装 / 转发 / sink / 卸载
# ------------------------------------------------------------------


def test_install_uninstall_restores_previous_handler() -> None:
    calls: list = []

    def dummy(mode, context, message) -> None:
        calls.append(message)

    with _preserved_qt_handler():
        qInstallMessageHandler(dummy)
        collector = MessageCollector()
        collector.install()
        assert collector._installed is True
        assert collector._forward is True
        assert collector._previous is dummy
        collector._handler(QtMsgType.QtWarningMsg, SimpleNamespace(), "via-collector")
        assert calls == ["via-collector"]
        collector.uninstall()
        assert collector._installed is False
        assert collector._forward is False
        assert collector._previous is None
        # uninstall 已把 dummy 装回：消息不再进 collector
        qWarning("after-uninstall")
        assert calls[-1] == "after-uninstall"
        assert all(m.message != "after-uninstall" for m in collector.messages)


def test_install_forward_false_keeps_forward_off() -> None:
    def dummy(mode, context, message) -> None:
        pass

    with _preserved_qt_handler():
        qInstallMessageHandler(dummy)
        collector = MessageCollector()
        collector.install(forward=False)
        assert collector._forward is False
        assert collector._previous is dummy
        collector.uninstall()


def test_reinstall_reclaims_handler_after_app_takeover() -> None:
    calls: list = []

    def app_handler(mode, context, message) -> None:
        calls.append(message)

    with _preserved_qt_handler():
        collector = MessageCollector()
        collector.install()
        # 安装时前任可能是 pytest-qt 预装的 handler：不断言 _forward，只断言已安装
        assert collector._installed is True
        qInstallMessageHandler(app_handler)  # app 顶掉我们
        collector.reinstall()
        assert collector._installed is True
        assert collector._forward is True
        assert collector._previous is app_handler
        collector._handler(QtMsgType.QtWarningMsg, SimpleNamespace(), "reclaimed")
        assert calls == ["reclaimed"]
        collector.uninstall()


def test_reinstall_forward_false_keeps_previous() -> None:
    def app_handler(mode, context, message) -> None:
        pass

    with _preserved_qt_handler():
        collector = MessageCollector()
        collector.install()
        before = collector._previous
        qInstallMessageHandler(app_handler)
        collector.reinstall(forward=False)
        assert collector._previous is before
        assert collector._forward == callable(before)
        collector.uninstall()


def test_qwarning_end_to_end_through_installed_handler() -> None:
    collector = MessageCollector()
    try:
        collector.install()
        qWarning("adr616 probe message")
        assert any(
            m.message == "adr616 probe message" and m.severity == "warning"
            for m in collector.messages
        )
    finally:
        collector.uninstall()


def test_attach_log_sink_captures_and_detach_stops() -> None:
    collector = MessageCollector()
    logger = logging.getLogger(_QT_BRIDGE_LOGGER)
    try:
        collector.attach_log_sink()
        first_sink = collector._sink
        collector.attach_log_sink()  # 第二次是提前返回，不换 sink
        assert collector._sink is first_sink
        logger.warning("[Qt:qml] file:///a.qml:7:1: QML Foo: bar")
        assert len(collector.messages) == 1
        assert collector.messages[0].category == "qml"
        assert collector.messages[0].file == "/a.qml"
        assert collector.messages[0].line == 7
        collector.detach_log_sink()
        assert collector._sink is None
        logger.warning("[Qt:qml] after detach")
        assert len(collector.messages) == 1
        collector.detach_log_sink()  # 已无 sink，不抛
    finally:
        collector.detach_log_sink()


def test_uninstall_without_install_is_noop() -> None:
    collector = MessageCollector()
    collector.uninstall()  # 不抛、不改状态
    assert collector._installed is False


def test_context_manager_installs_and_uninstalls() -> None:
    with MessageCollector() as collector:
        assert collector._installed is True
        qWarning("inside context")
        assert any(m.message == "inside context" for m in collector.messages)
    assert collector._installed is False


def test_parse_exit_messages_strips_ansi_color() -> None:
    # ADR-653: app 控制台日志曾无条件上色，ANSI 转义让退出期警告
    # 永远匹配不上解析正则、被整段掩盖；解析前必须剥转义。
    stderr = "12:34:56 [\x1b[33mWARNING\x1b[0m] [Qt:qml] exit warning"
    found = parse_exit_messages(stderr)
    assert len(found) == 1
    assert found[0].severity == "warning"
    assert found[0].message == "exit warning"
