"""载文中心顶部来源切换子系统组件化接口测试（Phase 4-part30）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的顶部 RinUI
Segmented（六来源定义 + 六 SegmentedItem + 切源处理）必须整体
位于 HubSourceSwitcher 内，页面只做实例化、输入供给与信号接线，
组件不直写页面属性、不直引桥接与各面板 / 对话框。

关键语义（逐字保留原页面实现）：
- 六来源键顺序 local / repos / trainer / wenlai / ai / custom
  与原页面 sourceKeys 一一对应（HubSourceStack 的 StackLayout
  顺序与此一致）；
- 六 SegmentedItem 文案与图标与原内联一一对应；
- 切源守卫与原内联 onCurrentIndexChanged 一致（越界不发），
  信号携带来源键，页面接线写 root.currentSource；
- 页面 currentSourceIndex 仍由组件的 sourceKeys 派生（HubSourceStack
  的输入），来源定义只此一份。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubSourceSwitcher.qml"
QMLDIR = HUB_DIR / "qmldir"

SOURCE_ITEMS = [
    ("本地文库", "ic_fluent_library_20_regular"),
    ("开源文库", "ic_fluent_cloud_arrow_down_20_regular"),
    ("练单器", "ic_fluent_apps_list_detail_20_regular"),
    ("晴发文", "ic_fluent_book_20_regular"),
    ("AI 推荐", "ic_fluent_sparkle_20_regular"),
    ("自定义", "ic_fluent_edit_20_regular"),
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing HubSourceSwitcher.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubSourceSwitcher 254\.0 HubSourceSwitcher\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubSourceSwitcher"


def test_component_source_definition_and_items():
    code = _code(_read(COMPONENT))
    assert (
        'readonly property var sourceKeys: ["local", "repos", "trainer", '
        '"wenlai", "ai", "custom"]'
    ) in code, "sourceKeys order/content changed"
    assert "signal sourceSelected(string key)" in code
    for label, icon in SOURCE_ITEMS:
        assert re.search(
            rf'SegmentedItem \{{ (?:objectName: "hubSourceTab-[a-z]+"; )?text: '
            rf'qsTr\("{label}"\); icon\.name: "{re.escape(icon)}" \}}',
            code,
        ), f"missing SegmentedItem {label}"


def test_component_switch_body_and_no_page_references():
    code = _code(_read(COMPONENT))
    assert "onCurrentIndexChanged: {" in code
    assert "if (currentIndex >= 0 && currentIndex < root.sourceKeys.length)" in code
    assert "root.sourceSelected(root.sourceKeys[currentIndex])" in code
    for forbidden in (
        "appBridge",
        "root.currentSource =",
        "hubSourceStack",
        "hubRightPanel",
        "hubLaunchHandler",
    ):
        assert forbidden not in code, f"component must not reference {forbidden}"


def test_page_only_instantiates_and_wires():
    # Phase 4-part42 起顶部切换已随主布局整体迁入 HubMainLayout：
    # 页面只实例化 HubMainLayout 并供给切换输入、转发切源信号；
    # HubSourceSwitcher 的唯一实例在 HubMainLayout 内。
    code = _code(_read(PAGE))
    layout = _code(_read(HUB_DIR / "HubMainLayout.qml"))
    assert "HubMainLayout {" in code
    assert "id: hubMainLayout" in code
    assert "currentSourceIndex: root.currentSourceIndex" in code
    assert "onSourceSelected: function(key) {" in code
    # ADR-725：来源键白名单外不写 currentSource。
    assert "if (root._shape.isSourceKey(key)) root.currentSource = key" in code
    assert (
        "readonly property int currentSourceIndex: "
        "hubMainLayout.sourceKeys.indexOf(currentSource)"
    ) in code
    assert layout.count("HubSourceSwitcher {") == 1
    assert "id: sourceSwitcher" in layout
    assert "currentIndex: hubLayout.currentSourceIndex" in layout
    assert "onSourceSelected: function(key) { hubLayout.sourceSelected(key) }" in layout
    assert "id: sourceSegmented" not in code
    assert "readonly property var sourceKeys" not in code
    assert "readonly property var sourceLabels" not in code
    assert "readonly property var sourceIcons" not in code
    assert "Segmented {" not in code
