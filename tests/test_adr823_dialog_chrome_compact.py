"""ADR-823：弹窗 chrome 紧凑化（窗高 ≤640）+ 空页脚收起。

盘点实证（真实 app 离屏探针，九弹窗 200%×560×520）：chrome
（上下 padding 48 + 页脚 101 + 标题 58 + 间距 12）共 219px，
占弹窗高 496 的 44%，源详情滚动视口只剩 102px；晴发文登录
无标准按钮，页脚是 48px 纯 padding 空条。

决策：窗高 ≤640 时 Dialog 上下 padding 24→16、标题间距
12→8，DialogButtonBox 上下 padding 24→12（RinUI 本地修改
34）；无按钮时页脚 padding 归零、背景不画。窗高 >640
（含 100%×1024×700 基线）几何不变，空页脚除外。文字不删。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_dialog_compact_chrome_under_short_window():
    dialog = _read("RinUI/components/DialogsAndFlyouts/Dialog.qml")
    assert "Overlay.overlay.height <= 640" in dialog
    assert "topPadding: _compactChrome ? 16 : 24" in dialog
    assert "bottomPadding: _compactChrome ? 16 : 24" in dialog
    assert "spacing: root._compactChrome ? 8 : 12" in dialog
    mods = _read("RinUI/LOCAL_MODIFICATIONS.md")
    assert "## 34. Dialog chrome 紧凑化 + 空页脚收起" in mods


def test_button_box_compact_and_empty_collapses():
    box = _read("RinUI/components/DialogsAndFlyouts/DialogButtonBox.qml")
    assert "Overlay.overlay.height <= 640" in box
    assert "topPadding: count > 0 ? (_compactChrome ? 12 : 24) : 0" in box
    assert "bottomPadding: count > 0 ? (_compactChrome ? 12 : 24) : 0" in box
    assert "visible: buttonBox.count > 0" in box
