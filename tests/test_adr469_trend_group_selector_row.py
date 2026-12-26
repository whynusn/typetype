"""ADR-469：个人中心趋势图分组切换移出标题行，单独成行。

静态契约测试（不启动 Qt）：收口 ADR-468 已知局限——分组切换占标题
行约 294px，指标条视口被压到约 276px（1024px 下一次只见约 3 项）。
本轮把它移出标题行、单独成行，指标条独占标题行整宽。

契约：
- 分组切换 Segmented（trendMetricGroupSelector）不再在标题行
  RowLayout 内；标题行只剩标题文本 + 指标条 Flickable + 范围切换；
- 分组切换在自己的 RowLayout 里（分组行），是 ColumnLayout 的直接
  子项，位于标题行之后、趋势图之前；五组仍全可见（不是下拉）；
- 每颗分组按钮挂 KeyNavigation.tab 直跳当前组条（TabBar 本体不接
  焦点，挂根上无效），保住 ADR-468 的键盘短路（点分组 → Tab 进条）；
  Tab 链按树顺序走（指标条 → 范围切换 → 分组切换 → 图表）；
- Segmented 总数仍为 7（5 组条 + 分组切换 + 范围切换），分组模型
  与切组/组内同步逻辑不动（仍由 test_adr468 锁死）；
- 新增的接线不引用未声明的信号参数（ADR-466 门禁规则 3）。
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/profile/ProfileTrendChart.qml"

sys.path.insert(0, str(REPO_ROOT / "tools"))

GROUP_LABELS = ["总量", "速率", "平均", "峰值", "平均峰值"]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _braced_block(code: str, open_brace: int) -> str:
    """从 open_brace 处的 `{` 起取配对花括号块。"""
    assert code[open_brace] == "{"
    depth = 0
    for i in range(open_brace, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                return code[open_brace : i + 1]
    raise AssertionError("unbalanced braces")


def _layout_block(code: str, keyword: str, start: int = 0) -> str:
    """取从 start 起第一个 `keyword {` 的完整块。"""
    idx = code.index(keyword, start)
    brace = code.index("{", idx)
    return code[brace : brace + len(_braced_block(code, brace))]


def test_group_selector_not_in_title_row():
    code = _code(_read(COMPONENT))
    col = code.index("ColumnLayout {")
    # 标题行：ColumnLayout 内第一个 GridLayout（ADR-820 改）。
    title_row = _layout_block(code, "GridLayout {", col)
    assert 'text: qsTr("打字趋势")' in title_row
    assert "id: trendMetricFlickable" in title_row
    assert "id: trendRangeSelector" in title_row
    assert "id: trendMetricGroupSelector" not in title_row, (
        "分组切换仍在标题行内，指标条视口未释放"
    )


def test_group_selector_has_own_row_between_title_and_chart():
    code = _code(_read(COMPONENT))
    col = code.index("ColumnLayout {")
    title_row_start = code.index("GridLayout {", col)
    title_row = _layout_block(code, "GridLayout {", col)
    title_row_end = title_row_start + len(title_row)
    # 分组行：标题行之后、趋势图之前，ColumnLayout 的直接子 RowLayout。
    group_row_start = code.index("RowLayout {", title_row_end)
    group_row = _layout_block(code, "RowLayout {", title_row_end)
    assert "id: trendMetricGroupSelector" in group_row
    assert 'objectName: "trendMetricGroupSelector"' in group_row
    chart = code.index("id: trendChart")
    assert title_row_end < group_row_start < chart, "分组行须在标题行之后、趋势图之前"
    # 分组行只装分组切换（不另塞标题/范围等控件）。
    assert group_row.count("Segmented {") == 1
    # 五组仍全可见：分组切换 5 项、顺序不变（不是下拉）。
    # SegmentedItem 是多行写法（text 行 + KeyNavigation 行）。
    labels = re.findall(r'SegmentedItem \{\s+text: qsTr\("([^"]+)"\)', group_row)
    assert labels == GROUP_LABELS, f"group labels changed: {labels}"
    assert "currentIndex: 0" in group_row


def test_group_buttons_keynav_tab_jumps_to_active_strip():
    code = _code(_read(COMPONENT))
    # ADR-820：标题行改 GridLayout 后第一个 RowLayout 即分组行。
    group_row_start = code.index("RowLayout {")
    # 取分组切换 Segmented 的完整块（分组行内唯一的 Segmented）。
    seg_start = code.index("Segmented {", group_row_start)
    brace = code.index("{", seg_start)
    block = _braced_block(code, brace)
    # 每颗分组按钮都挂 KeyNavigation.tab 直跳当前组条的当前按钮：
    # TabBar 本体不接焦点，挂根上无效；目标若是 TabBar 根，Tab 后焦点
    # 落在根上、方向键不走（ADR-469 探针实测）；目标须是 currentItem。
    assert (
        block.count(
            "KeyNavigation.tab: metricGroupSelectors[metricGroupIndex].currentItem"
        )
        == 5
    ), "5 颗分组按钮须各挂一条 KeyNavigation.tab"
    assert "KeyNavigation.tab:" in block
    # 不得挂在 Segmented 根上（焦点落在按钮上，根的接线不起作用）。
    head = block[: block.index("SegmentedItem")]
    assert "KeyNavigation" not in head


def test_segmented_count_unchanged():
    code = _code(_read(COMPONENT))
    # 5 组条 + 分组切换 + 范围切换，不得多出别的 Segmented。
    assert code.count("Segmented {") == 7


def test_new_wiring_passes_undeclared_signal_param_gate():
    from ui_probe.lint import _parse_signal_defs, scan_undeclared_signal_params  # noqa: PLC0415

    qml_files = sorted((REPO_ROOT / "src").glob("**/*.qml"))
    type_signals = {p.stem: _parse_signal_defs(p) for p in qml_files}
    findings = scan_undeclared_signal_params(COMPONENT, type_signals)
    assert findings == [], f"undeclared signal params in {COMPONENT}: {findings}"
