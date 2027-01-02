"""ADR-810：点按目标尺寸收口（WCAG 2.5.8 下限 24x24）。

盘点实证（离屏探针实测 implicit/实际尺寸）：
- RinUI 控件普遍 >=32 高（Button/CheckBox/RadioButton/PillButton/
  Slider/ComboBox/TextField/SegmentedItem/ToolButton），唯独
  Switch implicitHeight 20——设置页 12 处开关点按高只有 20。
- TextField 内置清除钮 26x22、SpinBox 增减钮锚定后实际 32x22
  （implicitHeight 写 24 被 anchors.margins 覆盖，假达标）、
  RepoEntriesPanel 搜索清除钮 22x22，均低于 24 下限。

决策：只扩命中区不改视觉——Switch 命中高 32（轨道仍 40x20
居中）、清除钮提到 26/28、SpinBox 边距收 2/4 后实际高 26。
例外（不改，理由记 ADR-810）：ScrollBar 箭头 15/滑块宽 6 有
滚轮/键盘/轨道点击等价路径且扩大会抢内容区点击；ColorPicker/
Calendar 未被 src 使用（vendored 未用面）；Hyperlink 行内链接
属 WCAG 行内例外。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_switch_hit_height_at_least_24_track_unchanged():
    qml = _read("RinUI/components/BasicInput/Switch.qml")
    m = re.search(r"implicitHeight: (\d+)", qml)
    assert m and int(m.group(1)) >= 24
    # 轨道视觉不变且居中，标签行居中
    assert "width: 40\n        height: 20\n        anchors.verticalCenter" in qml
    assert "anchors.verticalCenter: parent.verticalCenter" in qml


def test_textfield_clear_button_at_least_24():
    qml = _read("RinUI/components/Text/TextField.qml")
    m = re.search(
        r"id: clearBtn.*?implicitWidth: (\d+)\n.*?implicitHeight: (\d+)", qml, re.S
    )
    assert m, "clearBtn"
    assert int(m.group(1)) >= 24 and int(m.group(2)) >= 24


def test_spinbox_step_buttons_actual_height_at_least_24():
    qml = _read("RinUI/components/Text/SpinBox.qml")
    # 锚定 top/bottom 时实际高 = 框高 32 - margins - bottomMargin，
    # implicitHeight 被覆盖不算数（盘点时假达标的根因）。
    pairs = re.findall(r"anchors\.margins: (\d+)\n\s+anchors\.bottomMargin: (\d+)", qml)
    assert len(pairs) == 2, pairs
    for margins, bottom in pairs:
        assert 32 - int(margins) - int(bottom) >= 24


def test_repo_search_clear_button_at_least_24():
    qml = _read("src/qml/components/RepoEntriesPanel.qml")
    m = re.search(
        r'objectName: "repoSearchClearButton".*?width: (\d+)\n\s+height: (\d+)',
        qml,
        re.S,
    )
    if m is None:
        m = re.search(
            r"width: (\d+)\n\s+height: (\d+)[^}]*repoSearchClearButton", qml, re.S
        )
    assert m, "repoSearchClearButton size"
    assert int(m.group(1)) >= 24 and int(m.group(2)) >= 24


def test_no_other_explicit_sub24_button_sizes_in_src():
    """src 内显式 width/height 双 <24 的只许非交互装饰（图例点/
    BusyIndicator/指示条）；交互钮新写小尺寸会被这条抓住需人工
    核对。当前已知装饰：图表图例 10x10、BusyIndicator 16x16。"""
    offenders = []
    for path in (ROOT / "src/qml").rglob("*.qml"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"width: (\d+)\n\s+height: (\d+)", text):
            w, h = int(m.group(1)), int(m.group(2))
            if w < 24 and h < 24:
                ctx = text[max(0, m.start() - 400) : m.start()]
                if "BusyIndicator" in ctx or "Rectangle" in ctx:
                    continue
                offenders.append(f"{path.relative_to(ROOT)} {w}x{h}")
    assert offenders == [], offenders
