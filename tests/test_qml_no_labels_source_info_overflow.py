"""“布局自己会说话”新主线——源详情弹窗溢出布局修复（ADR-443）静态契约测试。

ADR-442 几何探针核实：SourceInfoDialog 高度硬上限 460 px 时，内容列
隐含高 390 px、实得 331 px，溢出 59 px；末行刷新按钮行被推到内容区
之外、落在页脚区之后（按钮底边 − 页脚顶边 = 31 px），像素上不可见——
键盘用户能 Tab 到一个看不见的按钮，鼠标用户根本看不到刷新入口。

本轮只改布局（R4 第二遍的形态：结构重组，不改功能逻辑、不改文案、
不改交互接线）：标题区固定在顶，中间信息区（权利 / 健康 / 刷新频率 /
所属订阅源）进 QQC.ScrollView（内容超高时可滚），操作行（转圈 +
「立即刷新这个源」+「管理所属订阅」）钉在底部、永远可见；460 px
高度上限不动（小窗下滚动兜底，不是抬高上限）。

几何本身由真机离屏探针 capture_adr443.py 核实（before/after 对照），
本文件锁死结构契约：
1. 滚动区在位、吃满剩余高度、裁剪开。
2. 四个信息区都在滚动区内、操作行在滚动区外（钉底）。
3. 顶走填充 spacer（滚动区接管剩余高度）。
4. 文案零改动（qsTr 数量与关键文案与改前一致）。
5. 高度上限 460 不动；Tab 顺序（下拉框 → 刷新按钮）不变；
   Esc 关窗处理器仍在外层内容列上。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_INFO = REPO_ROOT / "src/qml/components/SourceInfoDialog.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _block(code: str, start_marker: str) -> str:
    """取从 start_marker 起、与第一个 `{` 配对的闭合块（含起止花括号）。

    本文件滚动区内无含花括号的字符串与注释，花括号计数即配对。
    """
    start = code.index(start_marker)
    open_idx = code.index("{", start)
    depth = 0
    for i in range(open_idx, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                return code[start : i + 1]
    raise AssertionError(f"找不到 {start_marker!r} 的配对闭合括号")


# ---------------------------------------------------------------------------
# 1. 滚动区在位、吃满剩余高度、裁剪开
# ---------------------------------------------------------------------------


def test_scroll_view_present_and_fills_remaining_height():
    """信息区包进 QQC.ScrollView：填满剩余高度（Layout.fillWidth +
    Layout.fillHeight），clip 裁剪——内容超高时在区内滚，不再顶出操作行。"""
    code = _read(SOURCE_INFO)
    assert 'objectName: "sourceInfoBodyScrollView"' in code
    scroll = _block(code, "QQC.ScrollView {")
    assert "Layout.fillWidth: true" in scroll
    assert "Layout.fillHeight: true" in scroll
    assert "clip: true" in scroll


# ---------------------------------------------------------------------------
# 2. 四个信息区在滚动区内、操作行在滚动区外（钉底）
# ---------------------------------------------------------------------------


def test_body_sections_inside_scroll_view_action_row_outside():
    """权利 / 健康 / 刷新频率 / 所属订阅源四区在滚动区内；
    操作行（转圈 + 刷新按钮 + 管理按钮）在滚动区外、钉在外层列底部。"""
    code = _read(SOURCE_INFO)
    scroll = _block(code, "QQC.ScrollView {")
    for marker in (
        'text: qsTr("内容许可")',
        'text: qsTr("最近检查")',
        'objectName: "sourceInfoRefreshModeCombo"',
        'text: qsTr("所属订阅源")',
    ):
        assert marker in scroll, f"信息区缺失于滚动区内：{marker}"
    for marker in (
        'objectName: "sourceInfoRefreshSpinner"',
        'objectName: "sourceInfoRefreshButton"',
        'objectName: "sourceInfoManageRepoButton"',
    ):
        assert marker not in scroll, f"操作行控件不应在滚动区内：{marker}"
    # 操作行在滚动区之后（文档顺序 = 布局顺序：滚动区在上、操作行在下）。
    scroll_end = code.index("QQC.ScrollView {") + len(scroll)
    for marker in (
        'objectName: "sourceInfoRefreshSpinner"',
        'objectName: "sourceInfoRefreshButton"',
    ):
        assert code.index(marker) > scroll_end


def test_inner_column_width_bound_to_scroll_view():
    """滚动区内的内容列宽度绑视口可用宽（ADR-822：parent 是
    Flickable contentItem、宽随内容隐式宽循环会压窄行），
    内容换行宽度与视口一致，不横向溢出。"""
    code = _read(SOURCE_INFO)
    scroll = _block(code, "QQC.ScrollView {")
    inner = _block(scroll, "ColumnLayout {")
    assert "width: bodyScrollView.availableWidth" in inner


# ---------------------------------------------------------------------------
# 3. 顶走填充 spacer
# ---------------------------------------------------------------------------


def test_fill_height_spacer_removed():
    """原来把操作行顶到底部的 `Item { Layout.fillHeight: true }` spacer
     已删——剩余高度由滚动区接管；全文件只剩两处 Layout.fillHeight: true
    （外层内容列 + 滚动区）。"""
    code = _read(SOURCE_INFO)
    assert "Item { Layout.fillHeight: true }" not in code
    assert code.count("Layout.fillHeight: true") == 2  # 外层列 + 滚动区


# ---------------------------------------------------------------------------
# 4. 文案零改动
# ---------------------------------------------------------------------------


def test_no_text_changes():
    """本轮零文案改动：qsTr 数量与改前一致（25 处），关键文案原样在位。

    ADR-637 新增刷新覆盖写失败空文案兜底 1 处（错误行动项，R2 例外）。
    ADR-794 新增刷新频率 ComboBox 的 Accessible.name 1 处
    （读屏名、不可见，可见文案零改动）。
    ADR-795 新增刷新转圈的 Accessible.name 1 处（同上）。
    """
    code = _read(SOURCE_INFO)
    assert code.count("qsTr(") == 27
    for text in (
        "立即刷新这个源",
        "管理所属订阅",
        "刷新频率",
        "所属订阅源",
        "内容许可",
        "最近检查",
        "最近成功",
        "最近错误",
        "尚未检查",
        "无记录",
    ):
        assert text in code


# ---------------------------------------------------------------------------
# 5. 高度上限、Tab 顺序、Esc 处理器不动
# ---------------------------------------------------------------------------


def test_dialog_height_cap_unchanged():
    """460 上限随文字倍率（ADR-822，100% 仍 460）且封顶 overlay
    ——小窗下的兜底仍是滚动，不是无上限抬高。"""
    code = _read(SOURCE_INFO)
    assert "height: Math.min(460 * Utils.textScale, Math.max(240," in code


def test_tab_order_combo_before_refresh_button():
    """Tab 顺序不变：刷新频率下拉框仍在刷新按钮之前（文档顺序即 Tab 顺序，
    滚动区不打断 Tab 链）。"""
    code = _read(SOURCE_INFO)
    assert code.index('objectName: "sourceInfoRefreshModeCombo"') < code.index(
        'objectName: "sourceInfoRefreshButton"'
    )


def test_escape_handler_still_on_outer_column():
    """Esc 关窗兜底仍在外层内容列上（ADR-442 J7，H9 同款）；滚动区
    不接管 Esc。"""
    code = _read(SOURCE_INFO)
    outer = _block(code, "ColumnLayout {")
    assert "Keys.onEscapePressed" in outer
    scroll = _block(code, "QQC.ScrollView {")
    assert "Keys.onEscapePressed" not in scroll
