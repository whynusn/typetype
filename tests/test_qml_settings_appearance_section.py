"""设置页外观子系统组件化接口测试（Phase 4-part32）。

无需 Qt 的静态接口交叉检查：SettingsPage 的外观区块
（主题模式卡片 + 阅读字体卡片 + 字体模型 / 选中索引 /
字体信号处理 + 字体管理对话框接线）必须整体位于
settings/AppearanceSection 内，页面只做实例化，
组件不直写页面其他区块的状态与控件。

关键语义（逐字保留原页面实现）：
- 主题卡片：亮色 / 暗色 / 跟随系统三档，currentIndex 按
  Theme.getTheme() 映射，切换时等值守卫后调 Theme.setTheme()；
- 阅读字体卡片：当前字体标签按选中索引取模型 label，
  否则「未选择」；「管理」按钮打开字体管理对话框；
- onFontsLoaded：清模型后逐条追加（内置字体缀「 (内置)」），
  按 readerFontPath 定位选中索引；无当前路径且模型非空时
  默认选中首项并回写 setReaderFontPath；
- onFontAdded / onFontRemoved：空实现（FontAdapter 成功时
  已触发 loadFonts()，注释逐字保留）；
- onFontSelected：回写选中索引并调 setReaderFontPath；
- 字体加载由组件 Component.onCompleted 触发（子组件先于
  页面完成，时序等价，均为页面创建时一次性加载），
  页面 onCompleted 只剩 loadZitiSchemes。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
COMPONENT = SETTINGS_DIR / "AppearanceSection.qml"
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
    assert COMPONENT.is_file(), "missing AppearanceSection.qml"
    qmldir = _read(QMLDIR)
    assert "module settings" in qmldir
    assert re.search(
        r"^AppearanceSection 254\.0 AppearanceSection\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for AppearanceSection"


def test_component_holds_appearance_state_and_cards():
    code = _code(_read(COMPONENT))
    assert "ColumnLayout {" in code
    assert 'text: qsTr("外观")' in code
    # 主题卡片
    assert 'title: qsTr("主题模式")' in code
    assert "id: themeComboBox" in code
    assert 'model: [qsTr("亮色"), qsTr("暗色"), qsTr("跟随系统")]' in code
    assert "Theme.setTheme(selected)" in code
    # 阅读字体卡片
    assert 'title: qsTr("阅读字体")' in code
    assert "id: readerFontModel" in code
    assert "property int _selectedFontIndex: -1" in code
    assert "id: currentFontLabel" in code
    assert "id: fontManagerDialog" in code
    assert "fontManagerDialog.open()" in code
    assert "appBridge.loadFonts()" in code
    assert "appBridge.setReaderFontPath" in code


def test_component_font_signal_handlers():
    code = _code(_read(COMPONENT))
    assert "function onFontsLoaded(fonts)" in code
    assert "readerFontModel.clear()" in code
    assert 'qsTr(" (内置)")' in code
    assert "appBridge.readerFontPath" in code
    assert "_selectedFontIndex = idx" in code
    assert "readerFontModel.get(0).filePath" in code
    assert "function onFontAdded(success, message)" in code
    assert "function onFontRemoved(success, message)" in code
    assert "onFontSelected: function(index, filePath)" in code
    for forbidden in (
        "zitiSchemeModel",
        "zitiEnabledSwitch",
        "historyMaxSpinBox",
        "ottScriptsSwitch",
        "WenlaiSection",
        "AiSection",
        "KeyboardDevicesSection",
        "UpdateSection",
        "updateChecking",
        "checkForUpdate()",
    ):
        assert forbidden not in code, f"component must not reference {forbidden}"


def test_page_only_instantiates_appearance_section():
    code = _code(_read(PAGE))
    assert "AppearanceSection {" in code
    assert "Layout.fillWidth: true" in code
    for residue in (
        "readerFontModel",
        "_selectedFontIndex",
        "themeComboBox",
        "currentFontLabel",
        "fontManagerDialog",
        "onFontsLoaded",
        "onFontAdded",
        "onFontRemoved",
        "loadFonts()",
        'title: qsTr("主题模式")',
        'title: qsTr("阅读字体")',
    ):
        assert residue not in code, f"page must not hold {residue}"
    # 字提示区块已于 part34 迁入 ZitiSection：页面不再有
    # onCompleted（加载由组件触发），字提示接线与卡片均不在页面，
    # 页面只做 ZitiSection 实例化（网络卡片已于 part33 迁入
    # NetworkSection，同样不再作为页面残留守卫）。
    assert "ZitiSection {" in code
    assert "appBridge.loadZitiSchemes()" not in code
    assert "function onZitiSchemesLoaded(items)" not in code
    assert "function onZitiStateChanged()" not in code
    assert 'title: qsTr("字提示方案")' not in code
