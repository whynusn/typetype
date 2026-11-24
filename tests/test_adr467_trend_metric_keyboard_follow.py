"""ADR-467：个人中心趋势图指标条键盘跟随滚动。

静态契约测试（不启动 Qt）：ProfileTrendChart.qml 的 49 项指标条
（约 4400px，包在横向 Flickable 里）必须在键盘导航时把当前项滚回
视口内——ADR-466 只修了“范围切换可达”，键盘 Tab/方向键走到视口外
的指标项时 Flickable 不跟随（已知局限，本轮收口）。

契约：
- 指标 Flickable 有 id/objectName（trendMetricFlickable），供场景
  断言 contentX；
- 指标 Segmented 有 id/objectName（trendMetricSelector），供场景
  断言 currentIndex 与送焦点；
- ensureMetricVisible(index)：已在视口内不动；左侧出界贴左沿，
  右侧出界贴右沿；两端钳制；布局未就绪（width<=0 / 条未超宽 /
  项未取到）时直接返回，不改 contentX；
- 选中项变化（方向键/鼠标点击）与 Tab 进入指标条时都调
  ensureMetricVisible(currentIndex)；
- 新增的两个处理函数不引用未声明的信号参数（ADR-466 门禁规则 3）。

键盘行为本身由场景 app-profile-stats（方向键右移两段并断言
currentIndex 与 contentX）覆盖；本文件只锁静态接线。
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "src/qml/profile/ProfileTrendChart.qml"

sys.path.insert(0, str(REPO_ROOT / "tools"))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_metric_flickable_has_id_and_object_name():
    code = _code(_read(COMPONENT))
    assert "id: trendMetricFlickable" in code
    assert 'objectName: "trendMetricFlickable"' in code
    assert "id: trendMetricSelector" in code
    assert 'objectName: "trendMetricSelector"' in code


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
    assert "if (index < 0 || width <= 0 || contentWidth <= width)" in body
    # 经 Container.itemAt 取当前项，取不到或无宽时返回
    assert "trendMetricSelector.itemAt(index)" in body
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
    # 选中项变化（方向键/鼠标点击）即跟随
    assert (
        "onCurrentIndexChanged: trendMetricFlickable.ensureMetricVisible(currentIndex)"
        in code
    )
    # Tab 进入指标条时也把当前项滚回视口（鼠标滚轮移走视口后 Tab 回来仍可见）
    m = re.search(
        r"onActiveFocusChanged: \{(.*?)\n                    \}", code, re.DOTALL
    )
    assert m, "missing onActiveFocusChanged handler on trendMetricSelector"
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
