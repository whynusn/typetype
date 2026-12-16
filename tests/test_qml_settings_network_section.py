"""设置页网络子系统组件化接口测试（Phase 4-part33）。

无需 Qt 的静态接口交叉检查：SettingsPage 的网络区块
（打字历史卡片 + 开源文库卡片）必须整体位于
settings/NetworkSection 内，页面只做实例化，
组件不直写页面其他区块的状态与控件。

关键语义（逐字保留原页面实现）：
- 打字历史卡片：SpinBox 范围 100–100000、步长 1000，
  初值取 typingHistoryMaxRecords（缺省 2000），改值调
  setTypingHistoryMaxRecords；当前条数取 typingHistoryCount；
- 开源文库卡片：远程脚本 Switch 初值取 scriptsEnabled，
  等值守卫后调 setScriptsEnabled（防绑定回写反馈环）；
  Windows 默认关闭的沙箱说明与中立工具免责说明逐字保留；
- 网络区块无信号处理、无对话框、无模型、无页面共享状态，
  整体平移后解析不变。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
COMPONENT = SETTINGS_DIR / "NetworkSection.qml"
QMLDIR = SETTINGS_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing NetworkSection.qml"
    qmldir = _read(QMLDIR)
    assert "module settings" in qmldir
    assert re.search(
        r"^NetworkSection 254\.0 NetworkSection\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for NetworkSection"


def test_component_holds_network_cards_and_guards():
    code = _code(_read(COMPONENT))
    assert "ColumnLayout {" in code
    assert 'text: qsTr("网络")' in code
    # 打字历史卡片
    assert 'title: qsTr("打字历史")' in code
    assert "id: historyMaxSpinBox" in code
    assert "from: 100" in code
    assert "to: 100000" in code
    assert "stepSize: 1000" in code
    assert "appBridge.typingHistoryMaxRecords" in code
    assert "appBridge.setTypingHistoryMaxRecords(value)" in code
    assert "appBridge.typingHistoryCount" in code
    # 开源文库卡片
    assert 'title: qsTr("开源文库")' in code
    assert "id: registryUrlCard" in code
    assert "id: ottScriptsSwitch" in code
    assert "appBridge.scriptsEnabled" in code
    assert "appBridge.setScriptsEnabled(checked)" in code
    # ADR-725：scriptsEnabled 只认真 bool 再与 checked 比对。
    assert "checked !== (appBridge.scriptsEnabled === true)" in code
    assert "Windows 默认关闭" in code
    assert "中立打字工具" in code
    for forbidden in (
        "zitiSchemeModel",
        "zitiEnabledSwitch",
        "readerFontModel",
        "themeComboBox",
        "fontManagerDialog",
        "WenlaiSection",
        "AiSection",
        "KeyboardDevicesSection",
        "UpdateSection",
        "AppearanceSection",
        "updateChecking",
        "checkForUpdate()",
    ):
        assert forbidden not in code, f"component must not reference {forbidden}"


def test_page_only_instantiates_network_section():
    code = _code(_read(PAGE))
    assert "NetworkSection {" in code
    assert "Layout.fillWidth: true" in code
    for residue in (
        "historyMaxSpinBox",
        "registryUrlCard",
        "ottScriptsSwitch",
        "setTypingHistoryMaxRecords",
        "setScriptsEnabled",
        'title: qsTr("打字历史")',
        'title: qsTr("开源文库")',
    ):
        assert residue not in code, f"page must not hold {residue}"
    # 字提示区块已于 part34 迁入 ZitiSection，页面只做实例化，
    # 不再持有字提示加载与接线（不再作为页面残留守卫）。
    assert "ZitiSection {" in code
    assert "appBridge.loadZitiSchemes()" not in code
    assert "function onZitiSchemesLoaded(items)" not in code
    assert "function onZitiStateChanged()" not in code
    assert 'title: qsTr("字提示方案")' not in code
