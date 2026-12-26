"""ADR-635：设置页字提示/字体无适配器失败信号收口。

ADR-630 已让六路失败进卡下错误行，但容器未就绪（适配器为 None）时
桥接静默返回：字提示刷新标志永久停留（按钮禁用+转圈）、下拉显示
未生效方案、开关翻转后停在假状态、导入像没点过；字体加载失败与
「暂无字体」同貌、增删静默、删除进行中标志永久停留。
断言状态不断言文案（R5），失败文案只断言非空。
"""

from pathlib import Path
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge


def _bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._ziti_adapter = None
    bridge._font_adapter = None
    return bridge


def test_ziti_without_adapter_reports_failures():
    bridge = _bridge()
    lists, loads, imports = [], [], []
    bridge.zitiSchemesLoadFailed.connect(lists.append)
    bridge.zitiSchemeLoadFailed.connect(loads.append)
    bridge.zitiSchemeImportFailed.connect(imports.append)
    bridge.loadZitiSchemes()
    bridge.loadZitiScheme("五笔")
    bridge.importZitiScheme("/tmp/scheme.txt")
    assert len(lists) == len(loads) == len(imports) == 1
    assert all(m != "" for m in lists + loads + imports)


def test_ziti_import_dialog_without_adapter_fails_before_dialog():
    bridge = _bridge()
    imports = []
    bridge.zitiSchemeImportFailed.connect(imports.append)
    bridge.openZitiFileDialog()  # 无适配器不打开对话框，直接报失败
    assert len(imports) == 1 and imports[0] != ""


def test_ziti_set_enabled_without_adapter_reverts_and_reports():
    bridge = _bridge()
    states, failures = [], []
    bridge.zitiStateChanged.connect(lambda: states.append(True))
    bridge.zitiEnabledChangeFailed.connect(failures.append)
    bridge.setZitiEnabled(True)
    # 状态变更先发（QML 据此把开关回滚到实际值），失败随后进错误行
    assert states == [True]
    assert len(failures) == 1 and failures[0] != ""
    assert bridge.zitiEnabled is False


def test_font_without_adapter_reports_failures():
    bridge = _bridge()
    loads, added, removed = [], [], []
    bridge.fontsLoadFailed.connect(loads.append)
    bridge.fontAdded.connect(lambda ok, m: added.append((ok, m)))
    bridge.fontRemoved.connect(lambda ok, m: removed.append((ok, m)))
    bridge.loadFonts()
    bridge.addFont("/tmp/font.ttf")
    bridge.removeFont("某字体")
    assert len(loads) == 1 and loads[0] != ""
    assert added[0][0] is False and added[0][1] != ""
    assert removed[0][0] is False and removed[0][1] != ""


def test_font_dialog_without_adapter_fails_before_dialog():
    bridge = _bridge()
    added = []
    bridge.fontAdded.connect(lambda ok, m: added.append((ok, m)))
    bridge.openFontFileDialog()  # 无适配器不打开对话框，直接报失败
    assert added[0][0] is False and added[0][1] != ""


def test_with_adapter_still_delegates():
    bridge = _bridge()
    ziti, font = MagicMock(), MagicMock()
    bridge._ziti_adapter = ziti
    bridge._font_adapter = font
    failures = []
    bridge.zitiSchemesLoadFailed.connect(failures.append)
    bridge.fontsLoadFailed.connect(failures.append)
    bridge.loadZitiSchemes()
    bridge.loadZitiScheme("五笔")
    bridge.importZitiScheme("/tmp/scheme.txt")
    bridge.setZitiEnabled(True)
    bridge.loadFonts()
    bridge.addFont("/tmp/font.ttf")
    ziti.loadSchemes.assert_called_once_with()
    ziti.loadScheme.assert_called_once_with("五笔")
    ziti.importScheme.assert_called_once_with("/tmp/scheme.txt")
    ziti.setEnabled.assert_called_once_with(True)
    font.loadFonts.assert_called_once_with()
    font.addFont.assert_called_once_with("/tmp/font.ttf")
    assert failures == []


def test_qml_ziti_enabled_failure_wiring():
    root = Path(__file__).resolve().parents[1] / "src" / "qml"
    section = (root / "settings" / "ZitiSection.qml").read_text(encoding="utf-8")
    assert "function onZitiEnabledChangeFailed(message)" in section
    assert "root._setZitiError(message" in section
    # 开关回滚仍走既有状态变更同步
    assert "zitiEnabledSwitch.checked = appBridge.zitiEnabled" in section
