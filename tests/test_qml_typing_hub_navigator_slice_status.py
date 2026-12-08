"""跟打页分片配置跳转与分片状态同步组件化接口测试（Phase 4-part12）。

无需 Qt 的静态接口交叉检查：TypingHubNavigator 的 openSliceConfig
与 TypingSliceStatus 的状态属性/派生属性/sync，必须与 TypingPage.qml
的实例与全部调用点一一对应；两组件不得直引 appBridge / typingPage
（接口契约：同步输入由调用方传入，导航在 Item 作用域内解析
Window.window，见 ADR-072 至 082 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
HUB = TYPING_DIR / "TypingHubNavigator.qml"
STATUS = TYPING_DIR / "TypingSliceStatus.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def _function_body(source: str, signature: str) -> str:
    match = re.search(
        rf"function {re.escape(signature)} \{{(.*?)\n    \}}", source, re.DOTALL
    )
    assert match, f"component has no function {signature}"
    return match.group(1)


def test_components_and_qmldir_registration_exist():
    assert HUB.is_file(), "missing TypingHubNavigator.qml"
    assert STATUS.is_file(), "missing TypingSliceStatus.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingHubNavigator 254\.0 TypingHubNavigator\.qml$",
        qmldir,
        re.MULTILINE,
    )
    assert re.search(
        r"^TypingSliceStatus 254\.0 TypingSliceStatus\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_hub_navigator_keeps_two_step_navigation_in_order():
    source = _read(HUB)
    assert "function openSliceConfig()" in source
    body = _function_body(source, "openSliceConfig()")
    # 两步顺序不可调换：先写回缓存实例 initialSource，再 push
    assert 'instance.initialSource = "custom"' in body
    assert 'nav.push(Qt.resolvedUrl("../pages/TextLoadHubPage.qml")' in body
    assert body.index('instance.initialSource = "custom"') < body.index("nav.push("), (
        "hub navigation order changed"
    )
    # 缓存实例判定：按 objectName 找 TextLoadHubPage，找到即停
    assert 'instance.objectName === "TextLoadHubPage"' in body
    assert body.count("break") == 1
    # 导航守卫：无 Window 或无 navigationView 时不做任何事
    assert "Window.window && Window.window.navigationView" in body
    # 导航组件不碰业务对象（Window.window 在 Item 作用域内解析，
    # 与 TypingNotifier 惯例一致，不属违规引用）
    code = "\n".join(_code_lines(source))
    for forbidden in ("appBridge", "typingPage", "upperPane", "lowerPane"):
        assert forbidden not in code, f"component references {forbidden}"


def test_slice_status_holds_state_and_derives_split_texts():
    source = _read(STATUS)
    assert 'property string sliceStatusText: ""' in source
    assert 'property string sliceCriteriaText: ""' in source
    assert "readonly property string primaryText:" in source
    assert "readonly property string secondaryText:" in source
    # 主/副文本都按 "  |  " 切分，副文本无分隔符时为空串
    assert source.count('split("  |  ")') == 2
    assert "parts.length > 1" in source
    # 成对同步：状态在前、条件在后，一次调用写两侧
    assert "function sync(status, criteria)" in source
    body = _function_body(source, "sync(status, criteria)")
    assert "root.sliceStatusText = status;" in body
    assert "root.sliceCriteriaText = criteria;" in body
    assert body.index("root.sliceStatusText = status;") < body.index(
        "root.sliceCriteriaText = criteria;"
    )
    code = "\n".join(_code_lines(source))
    for forbidden in ("appBridge", "typingPage", "getSliceStatus", "getSliceCriteria"):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_instances_call_sites_and_no_residual_functions():
    page = _read(PAGE)
    assert "TypingHubNavigator {" in page
    assert "id: typingHubNavigator" in page
    assert "TypingSliceStatus {" in page
    assert "id: typingSliceStatus" in page
    # 分片配置跳转调用点：只剩快捷键请求 1（工具栏一路从未发射，ADR-645 移除）
    assert page.count("typingHubNavigator.openSliceConfig()") == 1
    # 成对同步调用点：分片模式变化 1、页面激活恢复 1；两处均从
    # appBridge 取值后传入，状态信号到达时只改状态文本
    assert page.count("typingSliceStatus.sync(") == 2
    assert page.count("typingSliceStatus.sliceStatusText = status;") == 1
    assert "appBridge.getSliceStatus()" in page
    assert "appBridge.getSliceCriteria()" in page
    # 状态条绑定改走组件派生属性；Phase 4-part41 起分片状态条
    # 迁入主布局：页面以布局输入供给派生文本，布局内再以原属性名
    # 转给 SliceStatusBar。
    assert "slicePrimaryText: typingSliceStatus.primaryText" in page
    assert "sliceSecondaryText: typingSliceStatus.secondaryText" in page
    assert "sliceCriteriaText: typingSliceStatus.sliceCriteriaText" in page
    layout = (REPO_ROOT / "src/qml/typing/TypingMainLayout.qml").read_text(
        encoding="utf-8"
    )
    assert "primaryText: root.slicePrimaryText" in layout
    assert "secondaryText: root.sliceSecondaryText" in layout
    assert "criteriaText: root.sliceCriteriaText" in layout
    # 页面不再定义五个旧函数与两个旧属性
    for signature in (
        "function syncSliceStatus(",
        "function syncSliceCriteria(",
        "function openSliceConfig(",
        "function sliceStatusPrimaryText(",
        "function sliceStatusSecondaryText(",
    ):
        assert signature not in page, f"page still defines {signature}"
    assert "property string sliceStatusText" not in page
    assert "property string sliceCriteriaText" not in page
