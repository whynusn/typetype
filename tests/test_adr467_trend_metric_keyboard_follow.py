"""ADR-467：个人中心趋势图指标条键盘跟随滚动（ADR-468 改写：分组后）。

静态契约测试（不启动 Qt）：指标条按 ADR-468 分组后（五组分条，一次
只显示当前组的一条），键盘导航仍须把当前项滚回视口内——ADR-466 只
修了“范围切换可达”，键盘 Tab/方向键走到视口外的指标项时 Flickable
不跟随（已知局限，本轮收口；分组后按组内位置跟随）。

契约：
- 指标 Flickable 有 id/objectName（trendMetricFlickable），供场景
  断言 contentX；
- 扁平下标持有者有 id/objectName（trendMetricSelector），供场景断言
  扁平下标（图表唯一键）；
- 每组条有 id/objectName（trendMetricSelectorTotals/Rates/Averages/
  Peaks/AvgPeaks），供场景断言组内 currentIndex 与送焦点；
- ensureMetricVisible(index)：index 是当前组内的位置；已在视口内
  不动；左侧出界贴左沿，右侧出界贴右沿；两端钳制；布局未就绪
  （width<=0 / 条未超宽 / 项未取到）时直接返回，不改 contentX；
- 每组条的选中项变化（方向键/鼠标点击）与 Tab 进入指标条时都调
  ensureMetricVisible(currentIndex)；
- 新增的两个处理函数不引用未声明的信号参数（ADR-466 门禁规则 3）。

键盘行为本身由场景 app-profile-stats（峰值组内方向键右移 16 次，
断言组内 currentIndex、扁平下标与 contentX）覆盖；本文件只锁静态接线。
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/profile/ProfileTrendChart.qml"

sys.path.insert(0, str(REPO_ROOT / "tools"))

GROUP_STRIPS = [
    "trendMetricSelectorTotals",
    "trendMetricSelectorRates",
    "trendMetricSelectorAverages",
    "trendMetricSelectorPeaks",
    "trendMetricSelectorAvgPeaks",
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


def test_metric_flickable_has_id_and_object_name():
    code = _code(_read(COMPONENT))
    assert "id: trendMetricFlickable" in code
    assert 'objectName: "trendMetricFlickable"' in code
    # 扁平下标持有者（ADR-468 选型模型）仍叫 trendMetricSelector。
    assert "id: trendMetricSelector" in code
    assert 'objectName: "trendMetricSelector"' in code
    for strip_id in GROUP_STRIPS:
        assert f"id: {strip_id}" in code
        assert f'objectName: "{strip_id}"' in code


def test_ensure_metric_visible_function():
    code = _code(_read(COMPONENT))
    m = re.search(
        r"function ensureMetricVisible\(index\) \{(.*?)\n                \}",
        code,
        re.DOTALL,
    )
    assert m, "missing ensureMetricVisible(index)"
    body = m.group(1)
    # 布局未就绪 / 条未超宽时直接返回，不碰 contentX
    # ADR-725：守卫展开为形状收口——非 number/非有限/非整数 index
    # 与非有限尺寸同样直接返回，合法 index 的原判据逐项保留。
    assert 'if (typeof index !== "number"' in body
    assert "|| !Number.isFinite(index)" in body
    assert "|| Math.trunc(index) !== index" in body
    assert "|| index < 0 || !Number.isFinite(width)" in body
    assert "|| !Number.isFinite(contentWidth)" in body
    assert "|| width <= 0 || contentWidth <= width)" in body
    # ADR-468：项取自当前组条（不再是扁平一条到底的 trendMetricSelector）。
    assert "var sel = activeMetricSelector" in body
    assert "if (!sel)" in body
    assert "var item = sel.itemAt(index)" in body
    assert "trendMetricSelector.itemAt(index)" not in body
    assert "if (!item || item.width <= 0)" in body
    # 坐标换算到 Flickable 内容系（穿过 TabBar 内部 ListView）
    assert "item.mapToItem(contentItem, 0, 0)" in body
    # 左出界贴左沿、右出界贴右沿，两端钳制
    assert "if (p.x < contentX)" in body
    assert "contentX = Math.max(0, p.x)" in body
    assert "else if (p.x + item.width > contentX + width)" in body
    assert "contentX = Math.min(maxX, p.x + item.width - width)" in body
    assert "var maxX = Math.max(0, contentWidth - width)" in body


def test_selection_and_focus_drive_follow_scroll():
    code = _code(_read(COMPONENT))
    for strip_id in GROUP_STRIPS:
        block = _segmented_block(code, strip_id)
        # 选中项变化（方向键/鼠标点击）即跟随
        assert "trendMetricFlickable.ensureMetricVisible(currentIndex)" in block, (
            f"{strip_id} must call ensureMetricVisible on selection change"
        )
        # Tab 进入指标条时也把当前项滚回视口（鼠标滚轮移走视口后 Tab 回来仍可见）
        m = re.search(
            r"onActiveFocusChanged: \{(.*?)\n                    \}",
            block,
            re.DOTALL,
        )
        assert m, f"missing onActiveFocusChanged handler on {strip_id}"
        assert "if (activeFocus)" in m.group(1)
        assert "trendMetricFlickable.ensureMetricVisible(currentIndex)" in m.group(1)


def test_new_handlers_pass_undeclared_signal_param_gate():
    from ui_probe.lint import scan_undeclared_signal_params  # noqa: PLC0415

    qml_files = sorted((REPO_ROOT / "src").glob("**/*.qml"))
    type_signals = {}
    from ui_probe.lint import _parse_signal_defs  # noqa: PLC0415

    type_signals = {p.stem: _parse_signal_defs(p) for p in qml_files}
    findings = scan_undeclared_signal_params(COMPONENT, type_signals)
    assert findings == [], f"undeclared signal params in {COMPONENT}: {findings}"
