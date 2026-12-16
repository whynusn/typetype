"""ADR-468：个人中心趋势图指标条按统计口径分组。

静态契约测试（不启动 Qt）：49 项指标条不再是扁平一条到底——按指标名
自带的前缀分 5 组（总量 10 / 速率 3 / 平均 16 / 峰值 17 / 平均峰值 3），
组内顺序与旧扁平条一致；扁平下标（0..48）仍为图表唯一键。

契约：
- 分组模型 `metricGroupFlatIndices` 的五组下标合起来恰好是 0..48 的
  一个划分（无遗漏、无重复），每组内下标升序；
- 分组切换 Segmented（trendMetricGroupSelector）5 项，顺序为
  总量 / 速率 / 平均 / 峰值 / 平均峰值；
- 五组条各有 id/objectName，只在当前组可见（visible 绑
  metricGroupIndex），条内文案与扁平下标一一对应（以改前扁平顺序
  为准绳）；
- 扁平下标的唯一持有者是 `trendMetricSelector`（非可视 Item，选型
  模型）：`property int metricIndex: trendMetricSelector.currentIndex`
  绑定行保持原样（121 个 Phase 静态测试按字面钉死该行）；
- 切组时把该组记住的位置写回对应条并同步扁平下标；组内选中变化
  时记位置、同步扁平下标、调 ensureMetricVisible；
- Flickable 的尺寸跟当前组条走；ensureMetricVisible 取当前组条的项。
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/profile/ProfileTrendChart.qml"

sys.path.insert(0, str(REPO_ROOT / "tools"))

# 改前扁平条顺序（0..48），为准绳：分组后的条按此顺序重组，文案与下标
# 的对应关系不得变（图表的 axisMax / chartValues / 轴文案全按扁平下标取）。
FLAT_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "正确率",
    "速度",
    "场次",
    "最高速度",
    "键准",
    "峰值速度",
    "平均峰值速度",
    "平均正确率",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "平均码长",
    "平均打词率",
    "峰值码长",
    "平均峰值码长",
    "峰值击键",
    "平均峰值击键",
    "平均击键",
    "平均有效速度",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "平均错字",
    "峰值错字",
    "平均修正",
    "峰值修正",
    "平均退格",
    "峰值退格",
    "平均标顶",
    "峰值标顶",
    "平均耗时",
    "峰值耗时",
    "平均字数",
    "峰值字数",
    "平均正确字数",
    "峰值正确字数",
    "平均击键总数",
    "峰值击键总数",
    "总击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "峰值最长连对",
]

# (组名, 条 id, 组下标, 扁平下标)
GROUPS = [
    ("总量", "trendMetricSelectorTotals", 0, [0, 1, 2, 3, 6, 12, 13, 14, 15, 44]),
    ("速率", "trendMetricSelectorRates", 1, [4, 5, 8]),
    (
        "平均",
        "trendMetricSelectorAverages",
        2,
        [11, 16, 17, 22, 23, 28, 30, 32, 34, 36, 38, 40, 42, 45, 46, 47],
    ),
    (
        "峰值",
        "trendMetricSelectorPeaks",
        3,
        [7, 9, 18, 20, 24, 25, 26, 27, 29, 31, 33, 35, 37, 39, 41, 43, 48],
    ),
    ("平均峰值", "trendMetricSelectorAvgPeaks", 4, [10, 19, 21]),
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _segmented_block(code: str, item_id: str) -> str:
    """按 id 取出某 Segmented 的完整块（花括号配对）。"""
    start = code.index(f"id: {item_id}")
    brace = code.index("{", code.rindex("Segmented", 0, start))
    depth = 0
    for i in range(brace, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                return code[brace : i + 1]
    raise AssertionError(f"unbalanced braces after {item_id}")


def _labels(block: str) -> list:
    # ADR-469：分组切换的 SegmentedItem 是多行写法（text 行 +
    # KeyNavigation.tab 行），组条仍是单行；两种都匹配。
    return re.findall(r'SegmentedItem \{\s+text: qsTr\("([^"]+)"\)', block)


def test_group_model_partitions_flat_indices():
    code = _code(_read(COMPONENT))
    m = re.search(
        r"readonly property var metricGroupFlatIndices: \[(.*?)\n    \]",
        code,
        re.DOTALL,
    )
    assert m, "missing metricGroupFlatIndices"
    groups = [
        [int(n) for n in row.split(",") if n.strip()]
        for row in re.findall(r"\[([0-9,\s]+)\]", m.group(1))
    ]
    assert len(groups) == 5, f"expected 5 groups, got {len(groups)}"
    assert [len(g) for g in groups] == [10, 3, 16, 17, 3]
    flat = [i for g in groups for i in g]
    assert sorted(flat) == list(range(49)), "groups must partition 0..48"
    assert len(set(flat)) == 49, "duplicate flat index across groups"
    for g in groups:
        assert g == sorted(g), "indices within a group must be ascending"
    assert groups == [g[3] for g in GROUPS], "model differs from contract table"
    assert "property var metricGroupPositions: [0, 0, 0, 0, 0]" in code
    assert "property int metricGroupIndex: 0" in code


def test_group_selector_has_five_groups_in_order():
    code = _code(_read(COMPONENT))
    block = _segmented_block(code, "trendMetricGroupSelector")
    assert 'objectName: "trendMetricGroupSelector"' in block
    assert _labels(block) == ["总量", "速率", "平均", "峰值", "平均峰值"]
    assert "currentIndex: 0" in block


def test_each_group_strip_matches_flat_labels():
    code = _code(_read(COMPONENT))
    assert len(FLAT_LABELS) == 49
    for name, strip_id, gidx, flats in GROUPS:
        block = _segmented_block(code, strip_id)
        assert f'objectName: "{strip_id}"' in block
        assert f"visible: metricGroupIndex === {gidx}" in block
        assert _labels(block) == [FLAT_LABELS[i] for i in flats], (
            f"{name}组文案与扁平下标对不上"
        )
        assert "currentIndex: 0" in block


def test_flat_index_holder_and_metric_binding_unchanged():
    code = _code(_read(COMPONENT))
    # 扁平下标持有者：非可视 Item（选型模型），不是 Segmented。
    holder = re.search(
        r"Item \{\n\s+id: trendMetricSelector\n\s+objectName: \"trendMetricSelector\"\n"
        r"\s+visible: false\n\s+property int currentIndex: 0",
        code,
    )
    assert holder, "missing flat-index holder Item trendMetricSelector"
    # 持有者必须在 ColumnLayout 内（布局忽略不可见项，不占高度）——它曾是
    # Frame 的直接子项，把 Frame implicitHeight 从 252 塌到 32（只剩 padding），
    # Frame 的 clip: true 裁掉了标题行下半与整张趋势图（ADR-468 截图复核抓到）。
    col = code.index("ColumnLayout {")
    assert col < code.index("id: trendMetricSelector") < code.index("RowLayout {")
    # 图表唯一键仍读持有者的 currentIndex（121 个 Phase 测试钉死此行）。
    assert "property int metricIndex: trendMetricSelector.currentIndex" in code
    # 五组条 + 分组切换 + 范围切换之外，全文件不得再有别的 Segmented。
    assert code.count("Segmented {") == 7, "5 group strips + group + range"


def test_group_switch_restores_position_and_syncs_flat_index():
    code = _code(_read(COMPONENT))
    block = _segmented_block(code, "trendMetricGroupSelector")
    handler = re.search(
        r"onCurrentIndexChanged: \{(.*?)\n                \}", block, re.DOTALL
    )
    assert handler, "missing group-switch handler"
    body = handler.group(1)
    assert "metricGroupIndex = currentIndex" in body
    assert "var pos = metricGroupPositions[currentIndex]" in body
    assert "var sel = metricGroupSelectors[currentIndex]" in body
    assert "sel.currentIndex = pos" in body
    assert "trendMetricSelector.currentIndex" in body
    assert "metricGroupFlatIndices[currentIndex][pos]" in body
    assert "trendMetricFlickable.ensureMetricVisible(pos)" in body


def test_group_strip_selection_syncs_flat_index():
    code = _code(_read(COMPONENT))
    for name, strip_id, gidx, flats in GROUPS:
        block = _segmented_block(code, strip_id)
        handler = re.search(
            r"onCurrentIndexChanged: \{(.*?)\n                    \}",
            block,
            re.DOTALL,
        )
        assert handler, f"missing onCurrentIndexChanged on {strip_id}"
        body = handler.group(1)
        # 非当前组时不动（切组写回对应条时，旧组条不误写）。
        assert f"if (metricGroupIndex !== {gidx})" in body
        assert f"metricGroupPositions[{gidx}] = currentIndex" in body
        assert (
            "trendMetricSelector.currentIndex = "
            f"metricGroupFlatIndices[{gidx}][currentIndex]"
        ) in body
        assert "trendMetricFlickable.ensureMetricVisible(currentIndex)" in body
        # Tab 进入组条时也把当前项滚回视口（ADR-467 同款）。
        focus = re.search(
            r"onActiveFocusChanged: \{(.*?)\n                    \}",
            block,
            re.DOTALL,
        )
        assert focus, f"missing onActiveFocusChanged on {strip_id}"
        assert "if (activeFocus)" in focus.group(1)
        assert "trendMetricFlickable.ensureMetricVisible(currentIndex)" in focus.group(
            1
        )


def test_flickable_follows_active_group_strip():
    code = _code(_read(COMPONENT))
    assert (
        "readonly property var activeMetricSelector: "
        "metricGroupSelectors[metricGroupIndex]"
    ) in code
    assert (
        "contentWidth: activeMetricSelector ? activeMetricSelector.implicitWidth : 0"
    ) in code
    assert (
        "contentHeight: activeMetricSelector ? activeMetricSelector.implicitHeight : 0"
    ) in code
    m = re.search(
        r"function ensureMetricVisible\(index\) \{(.*?)\n                \}",
        code,
        re.DOTALL,
    )
    assert m, "missing ensureMetricVisible(index)"
    body = m.group(1)
    assert "var sel = activeMetricSelector" in body
    assert "if (!sel)" in body
    assert "var item = sel.itemAt(index)" in body
    assert "trendMetricSelector.itemAt(index)" not in body


def test_new_handlers_pass_undeclared_signal_param_gate():
    from ui_probe.lint import _parse_signal_defs, scan_undeclared_signal_params  # noqa: PLC0415

    qml_files = sorted((REPO_ROOT / "src").glob("**/*.qml"))
    type_signals = {p.stem: _parse_signal_defs(p) for p in qml_files}
    findings = scan_undeclared_signal_params(COMPONENT, type_signals)
    assert findings == [], f"undeclared signal params in {COMPONENT}: {findings}"
