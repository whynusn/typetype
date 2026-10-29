"""跟打页光标/字帖同步组件化接口测试（Phase 4-part15）。

无需 Qt 的静态接口交叉检查：TypingCursorSync 的光标位置变化与
字帖状态变化两路信号，必须合并为一路刷新信号并与 TypingPage.qml
的实例接线一一对应；组件不得直引 appBridge / upperPane /
typingPage / typingZitiHint（接口契约：同步源由调用方以属性
供给，刷新动作由信号接线执行，见 ADR-072 至 085 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingCursorSync.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingCursorSync.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingCursorSync 254\.0 TypingCursorSync\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_cursor_sync_merges_both_signals_into_one_and_keeps_guard():
    source = _read(COMPONENT)
    assert "property var bridge: null" in source
    assert "property bool active: false" in source
    assert "signal zitiRefreshRequested" in source
    # 内部 Connections 以 bridge 为 target、active 为开关（原守卫）
    assert "target: root.bridge" in source
    assert "enabled: root.active" in source
    # 两路原体逐字相同，故合并为一路信号：两路处理体均只发同一信号
    assert "function onCursorPosChanged(newPos)" in source
    assert "function onZitiStateChanged()" in source
    assert source.count("root.zitiRefreshRequested();") == 2
    # 组件不持有刷新输入、不直写刷新：刷新由接线方现取现调
    code = "\n".join(_code_lines(source))
    assert "typingZitiHint" not in code
    assert "refresh(" not in code
    assert "getCursorPos" not in code
    assert "getZitiHint" not in code
    for forbidden in ("appBridge", "typingPage", "upperPane"):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_instances_and_no_residual_cursor_connections():
    page = _read(PAGE)
    assert "TypingCursorSync {" in page
    assert "id: typingCursorSync" in page
    assert "bridge: appBridge" in page
    assert "active: typingPage.active" in page
    # 页面只写一次刷新接线：输入从 appBridge / upperPane 现取，
    # 与原两路调用点在信号到达时现取的时序一致
    assert "onZitiRefreshRequested:" in page
    assert "appBridge ? appBridge.zitiEnabled : false" in page
    assert "appBridge ? appBridge.getCursorPos() : -1" in page
    # 刷新调用点总数由 3 减为 2：载文成功 1 + 本组件接线 1
    assert page.count("typingZitiHint.refresh(") == 2
    assert (
        page.count(
            'function(ch) { return appBridge ? appBridge.getZitiHint(ch) : ""; }'
        )
        == 2
    )
    # 页面不再有光标/字帖两路 Connections 残留
    assert "function onCursorPosChanged(newPos)" not in page
    assert "function onZitiStateChanged()" not in page
