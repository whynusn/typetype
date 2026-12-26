"""UpperPane 长文滚动（ADR-146 子部分）：当前行位于可视区第 3 行。

仅做 QML 文本断言（与仓库既有 QML 断言测试同款）；不启动 Qt 渲染。
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
QML_DIR = PROJECT_ROOT / "src/qml"


def test_upper_pane_keeps_typing_line_on_third_visible_line():
    upper_pane = QML_DIR / "typing/UpperPane.qml"
    source = upper_pane.read_text(encoding="utf-8")

    assert "property int typingLineOffset: 2" in source
    assert "property int backwardScrollThreshold: 2" in source
    assert "property real previousTargetY: -1" in source
    assert 'deletedText.replace(/[\\r\\n]/g, "").length' in source
    assert "var targetY = rect.y - lineHeight * root.typingLineOffset;" in source
    assert (
        "scrollView.contentItem.contentHeight - scrollView.contentItem.height" in source
    )
    assert "scrollAnimation.start();" in source
    # ADR-803：滚动动画时长经 animationDuration 路由（减少动态效果时归零）
    assert "duration: Rin.Utils.animationDuration(180)" in source
    assert "Easing.OutCubic" in source
    assert "root.backwardScrollPending < root.backwardScrollThreshold" in source
    assert "enteredPreviousLine" in source
    assert "targetY = Math.max(0, Math.min(targetY, maxY));" in source
    assert "var centerY = scrollView.height * 0.48;" not in source
