"""设置页字提示子系统组件化接口测试（Phase 4-part34）。

无需 Qt 的静态接口交叉检查：SettingsPage 的字提示区块
（字提示方案卡片 + 方案模型与同步函数 + 两路字提示信号处理）
必须整体位于 settings/ZitiSection 内，页面只做实例化，
组件不直写页面其他区块的状态与控件。本轮迁完后设置页七个
区块全部组件化，页面不再持有任何区块状态、模型与信号处理。

关键语义（逐字保留原页面实现）：
- 方案卡片：启用开关初值取 zitiEnabled，同步锁守卫后调
  setZitiEnabled；方案下拉模型为 zitiSchemeModel、textRole 为
  label、宽 180，选值变化时同步锁守卫后调 loadZitiScheme；
  「刷新」按钮调 loadZitiSchemes；描述按 zitiLoadedCount /
  zitiCurrentScheme 拼接，否则为跟打页编码提示文案；
- 同步函数 syncZitiSchemeModel：清模型后逐条追加（条数大于 0
  时缀「 (N 字)」），按 zitiCurrentScheme 定位选中索引；
- 信号处理：onZitiSchemesLoaded 调同步函数；onZitiStateChanged
  以同步锁包裹重设开关 checked；
- 字提示加载由组件 Component.onCompleted 触发（子组件先于
  页面完成，时序等价，均为页面创建时一次性加载）；
- 启用开关的 objectName 必须保留：ui_probe 设置场景按名查找
  该开关（见 tools/ui_probe/scenarios/app_settings_interactions.yaml）。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
COMPONENT = SETTINGS_DIR / "ZitiSection.qml"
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
    assert COMPONENT.is_file(), "missing ZitiSection.qml"
    qmldir = _read(QMLDIR)
    assert "module settings" in qmldir
    assert re.search(
        r"^ZitiSection 254\.0 ZitiSection\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for ZitiSection"


def test_component_holds_ziti_card_model_and_sync():
    code = _code(_read(COMPONENT))
    assert "ColumnLayout {" in code
    assert 'text: qsTr("字提示")' in code
    # 方案卡片与描述
    assert 'title: qsTr("字提示方案")' in code
    assert "ic_fluent_text_grammar_wand_20_regular" in code
    assert "appBridge.zitiLoadedCount" in code
    assert "appBridge.zitiCurrentScheme" in code
    # S41（ADR-447）：未加载句已删——description 未加载时为空，已加载句
    # 仍是数据（方案名 + 字数）。
    assert "在跟打页显示当前字的编码提示" not in code
    # 启用开关（objectName 必须保留，供 ui_probe 场景按名查找）
    assert "id: zitiEnabledSwitch" in code
    assert 'objectName: "zitiEnabledSwitch"' in code
    assert "appBridge.zitiEnabled" in code
    assert "appBridge.setZitiEnabled(checked)" in code
    assert "!syncingZitiControls" in code
    # 方案下拉与刷新按钮
    assert "id: zitiSchemeCombo" in code
    assert "implicitWidth: 180" in code
    assert "model: zitiSchemeModel" in code
    assert 'textRole: "label"' in code
    assert (
        "appBridge.loadZitiScheme(zitiSchemeModel.get(currentIndex).nameValue)" in code
    )
    assert 'text: qsTr("刷新")' in code
    assert "appBridge.loadZitiSchemes()" in code
    # 模型、同步锁与同步函数
    assert "property bool syncingZitiControls: false" in code
    assert "id: zitiSchemeModel" in code
    assert "function syncZitiSchemeModel(items)" in code
    assert "zitiSchemeModel.clear()" in code
    assert "nameValue" in code
    assert 'qsTr("字")' in code
    assert "zitiSchemeCombo.currentIndex = selectedIndex" in code
    # 组件级一次性加载
    assert "Component.onCompleted" in code
    for forbidden in (
        "historyMaxSpinBox",
        "ottScriptsSwitch",
        "readerFontModel",
        "themeComboBox",
        "fontManagerDialog",
        "updateCheckButton",
        "checkForUpdate()",
        "loadFonts()",
        "WenlaiSection",
        "AiSection",
        "KeyboardDevicesSection",
        "UpdateSection",
        "AppearanceSection",
        "NetworkSection",
    ):
        assert forbidden not in code, f"component must not reference {forbidden}"


def test_component_ziti_signal_handlers():
    code = _code(_read(COMPONENT))
    assert "function onZitiSchemesLoaded(items)" in code
    assert "syncZitiSchemeModel(items)" in code
    assert "function onZitiStateChanged()" in code
    assert "zitiEnabledSwitch.checked = appBridge.zitiEnabled" in code
    assert "target: appBridge" in code


def test_page_only_instantiates_ziti_section():
    code = _code(_read(PAGE))
    assert "ZitiSection {" in code
    assert "Layout.fillWidth: true" in code
    for residue in (
        "zitiSchemeModel",
        "zitiEnabledSwitch",
        "zitiSchemeCombo",
        "syncZitiSchemeModel",
        "syncingZitiControls",
        "onZitiSchemesLoaded",
        "onZitiStateChanged",
        "loadZitiSchemes",
        "loadZitiScheme",
        "setZitiEnabled",
        'title: qsTr("字提示方案")',
    ):
        assert residue not in code, f"page must not hold {residue}"
    # 设置页七区块全部组件化后，页面不再有 onCompleted 与 Connections。
    assert "Component.onCompleted" not in code
    assert "Connections" not in code
