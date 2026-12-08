"""跟打页桥接同步接线组件化接口测试（Phase 4-part14）。

无需 Qt 的静态接口交叉检查：TypingBridgeSync 的两处同步型
Connections，必须与 TypingPage.qml 的实例接线一一对应；组件不得
直引 appBridge / upperPane / typingPage（接口契约：同步源由调用方
以属性供给，动作由信号接线执行，见 ADR-072 至 084 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingBridgeSync.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingBridgeSync.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingBridgeSync 254\.0 TypingBridgeSync\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_bridge_sync_keeps_both_guards_and_signal_mapping():
    source = _read(COMPONENT)
    assert "property var bridge: null" in source
    assert "property Item lowerPane: null" in source
    assert "property bool active: false" in source
    for signal in (
        "lowerPaneFocusRequested(bool hasFocus)",
        "sliceStatusRequested(string status)",
        "sliceModeRequested",
    ):
        assert f"signal {signal}" in source
    # 两处 Connections 守卫各不相同，不可合并：焦点同步守卫 active，
    # 分片状态同步只守卫 bridge 非空。
    assert "target: root.lowerPane" in source
    assert "enabled: root.active" in source
    assert "target: root.bridge" in source
    assert "enabled: root.bridge !== null" in source
    assert "function onLowerPaneFocusChanged(hasFocus)" in source
    assert "root.lowerPaneFocusRequested(hasFocus);" in source
    assert "function onSliceStatusChanged(status)" in source
    assert "root.sliceStatusRequested(status);" in source
    assert "function onSliceModeChanged()" in source
    assert "root.sliceModeRequested();" in source
    # 状态信号只发转发信号，不直写 sliceStatus（写入由接线方执行）
    code = "\n".join(_code_lines(source))
    assert "sliceStatusText" not in code
    assert "typingSliceStatus" not in code
    for forbidden in ("appBridge", "typingPage", "upperPane", "setLowerPaneFocused"):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_instances_and_no_residual_sync_connections():
    page = _read(PAGE)
    assert "TypingBridgeSync {" in page
    assert "id: typingBridgeSync" in page
    assert "bridge: appBridge" in page
    # Phase 4-part41 起 lowerPane 来自主布局别名：与别名同名的实例属性
    # 绑定须显写布局实例，否则 Qt 报自命名绑定环（见 ADR-112）。
    assert "lowerPane: typingMainLayout.lowerPane" in page
    assert "active: typingPage.active" in page
    # 三路动作接线与原内联体逐一对应：焦点同步原体、状态信号只改
    # 状态文本、模式变化成对同步（状态在前、条件在后）。
    assert (
        "onLowerPaneFocusRequested: function(hasFocus) { appBridge.setLowerPaneFocused(hasFocus) }"
        in page
    )
    assert "onSliceStatusRequested:" in page
    assert "onSliceModeRequested:" in page
    assert page.count("typingSliceStatus.sliceStatusText = status;") == 1
    assert page.count("typingSliceStatus.sync(") == 2
    # 页面不再有以 lowerPane 为 target 的 Connections，也不再有
    # 以 appBridge 为 target 且守卫 bridge 非空的分片状态 Connections
    assert "target: lowerPane" not in page
    assert "enabled: appBridge !== null" not in page
    assert "function onLowerPaneFocusChanged(hasFocus)" not in page
    assert "function onSliceStatusChanged(status)" not in page
    assert "function onSliceModeChanged()" not in page
