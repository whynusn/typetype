"""ADR-637：剩余无适配器静默写路径收口。

ADR-636 已知局限点名：晴发文带分载文把无适配器与在飞合并静默、
AI 配置写四路、源刷新覆盖写、键盘设备两路无适配器静默且无专用
失败信号；同簇复扫另发现晴发文退出/配置写。口径与 ADR-632–636
一致：无适配器（或写不进配置）必回失败信号，先发状态变更让控件
回滚到实际值、再进错误行；断言状态不断言文案（R5），失败文案
只断言非空。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge

QML = Path(__file__).resolve().parents[1] / "src" / "qml"


def _bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._wenlai_adapter = None
    bridge._ai_text_adapter = None
    bridge._registry_adapter = None
    bridge._key_listener = None
    bridge._coordinator = SimpleNamespace(pending_wenlai_score_text="旧成绩")
    return bridge


def test_wenlai_with_score_without_adapter_reports_load_failure():
    bridge = _bridge()
    failures = []
    bridge.wenlaiLoadFailed.connect(failures.append)
    bridge.loadNextWenlaiSegmentWithScore()
    assert len(failures) == 1 and failures[0] != ""
    # 失败清 pending，不留假成绩等下一次载文
    assert bridge._coordinator.pending_wenlai_score_text == ""


def test_wenlai_with_score_in_flight_stays_silent():
    bridge = _bridge()
    bridge._wenlai_adapter = SimpleNamespace(text_loading=True)
    failures = []
    bridge.wenlaiLoadFailed.connect(failures.append)
    bridge.loadNextWenlaiSegmentWithScore()
    # 在飞必有回包，不算无回包（ADR-636 同款）
    assert failures == []
    assert bridge._coordinator.pending_wenlai_score_text == "旧成绩"


def test_wenlai_settings_writes_without_adapter_rollback_then_fail():
    bridge = _bridge()
    events = []
    bridge.wenlaiConfigChanged.connect(lambda: events.append("config"))
    bridge.wenlaiLoginStateChanged.connect(lambda: events.append("login"))
    bridge.wenlaiSettingsChangeFailed.connect(lambda m: events.append(("failed", m)))
    bridge.updateWenlaiConfig("https://x", 100, 1, "", "auto", False)
    bridge.logoutWenlai()
    assert events[0] == "config"
    assert events[1][0] == "failed" and events[1][1] != ""
    assert events[2] == "login"
    assert events[3][0] == "failed" and events[3][1] != ""


def test_ai_config_writes_without_adapter_rollback_then_fail():
    bridge = _bridge()
    events = []
    bridge.aiConfigChanged.connect(lambda: events.append("config"))
    bridge.aiConfigChangeFailed.connect(lambda m: events.append(("failed", m)))
    bridge.updateAiBaseUrl("https://x")
    bridge.updateAiModel("m")
    bridge.updateAiApiFormat("anthropic")
    bridge.updateAiMaxChars(500)
    assert events == [
        "config",
        ("failed", events[1][1]),
        "config",
        ("failed", events[3][1]),
        "config",
        ("failed", events[5][1]),
        "config",
        ("failed", events[7][1]),
    ]
    assert all(events[i][1] != "" for i in (1, 3, 5, 7))


def test_source_override_writes_without_config_report_failures():
    bridge = _bridge()
    failures = []
    bridge.sourceRefreshOverrideChangeFailed.connect(failures.append)
    # 无适配器
    bridge.setSourceRefreshOverride("auth", "interval", 3600)
    bridge.clearSourceRefreshOverride("auth")
    # 有适配器但无 catalog
    bridge._registry_adapter = SimpleNamespace(
        catalog=None, _runtime_config=MagicMock()
    )
    bridge.setSourceRefreshOverride("auth", "interval", 3600)
    # 有 catalog 但无配置
    bridge._registry_adapter = SimpleNamespace(catalog=object(), _runtime_config=None)
    bridge.clearSourceRefreshOverride("auth")
    assert len(failures) == 4
    assert all(m != "" for m in failures)


def test_keyboard_writes_without_listener_rollback_then_fail():
    bridge = _bridge()
    events = []
    bridge.keyboardDevicesChanged.connect(lambda: events.append("changed"))
    bridge.keyboardDevicesChangeFailed.connect(lambda m: events.append(("failed", m)))
    bridge.setKeyboardDevices(["/dev/input/event0"])
    bridge.resetKeyboardAutoDetect()
    assert events[0] == "changed"
    assert events[1][0] == "failed" and events[1][1] != ""
    assert events[2] == "changed"
    assert events[3][0] == "failed" and events[3][1] != ""


def test_writes_with_adapters_still_delegate_without_failure():
    bridge = _bridge()
    bridge._wenlai_adapter = MagicMock()
    bridge._ai_text_adapter = MagicMock()
    rc = MagicMock()
    bridge._registry_adapter = SimpleNamespace(catalog=object(), _runtime_config=rc)
    bridge._key_listener = MagicMock()
    failures = []
    for signal in (
        bridge.wenlaiSettingsChangeFailed,
        bridge.aiConfigChangeFailed,
        bridge.sourceRefreshOverrideChangeFailed,
        bridge.keyboardDevicesChangeFailed,
    ):
        signal.connect(failures.append)
    bridge.updateWenlaiConfig("https://x", 100, 1, "", "auto", False)
    bridge.logoutWenlai()
    bridge.updateAiBaseUrl("https://x")
    bridge.updateAiModel("m")
    bridge.updateAiApiFormat("anthropic")
    bridge.updateAiMaxChars(500)
    bridge.setSourceRefreshOverride("auth", "interval", 3600)
    bridge.clearSourceRefreshOverride("auth")
    bridge.setKeyboardDevices(["/dev/input/event0"])
    bridge.resetKeyboardAutoDetect()
    assert failures == []
    bridge._wenlai_adapter.updateConfig.assert_called_once()
    bridge._wenlai_adapter.logout.assert_called_once()
    bridge._ai_text_adapter.updateBaseUrl.assert_called_once()
    bridge._ai_text_adapter.updateMaxChars.assert_called_once()
    rc.set_source_refresh_override.assert_called_once_with("auth", "interval", 3600)
    rc.clear_source_refresh_override.assert_called_once_with("auth")
    bridge._key_listener.restart_with_selection.assert_called_once()
    bridge._key_listener.restart_auto_detect.assert_called_once()


def test_qml_failure_wiring_anchors():
    ai = (QML / "settings" / "AiSection.qml").read_text(encoding="utf-8")
    assert "onAiConfigChangeFailed" in ai
    assert 'objectName: "aiConfigErrorText"' in ai
    wenlai = (QML / "settings" / "WenlaiSection.qml").read_text(encoding="utf-8")
    assert "onWenlaiSettingsChangeFailed" in wenlai
    assert 'objectName: "wenlaiSettingsErrorText"' in wenlai
    keyboard = (QML / "settings" / "KeyboardDevicesSection.qml").read_text(
        encoding="utf-8"
    )
    assert "onKeyboardDevicesChangeFailed" in keyboard
    source_info = (QML / "components" / "SourceInfoDialog.qml").read_text(
        encoding="utf-8"
    )
    assert "onSourceRefreshOverrideChangeFailed" in source_info
    assert 'objectName: "sourceInfoOverrideErrorText"' in source_info
    # 写失败只承接弹窗打开时自己发起的写，下拉回滚走共用同步函数
    assert "if (!root.opened) return" in source_info
    assert "function _syncOverrideCombo()" in source_info
