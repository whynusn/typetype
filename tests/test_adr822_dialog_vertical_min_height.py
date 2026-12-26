"""ADR-822：弹窗纵向 × 最小窗高收口。

盘点实证（真实 app 离屏探针，九弹窗 200%×560×520）：源配置
正文无滚动区、内容隐式高 551 > 弹窗 496，删除按钮半截压在
footer 下不可达；源详情滚动区内列被视口压缩、信息行重叠；
发现 Hub / 字体管理隐式高 527/584 超窗高、满高无边距；
源配置/源详情/订阅宽高与行高/徽章高固定不随倍率。

决策：Dialog 隐式高钳 overlay-24（RinUI 本地修改 33）；
源配置正文进滚动区 + 焦点跟随（FocusScroll）；源详情内列
availableWidth/max 高；三弹窗宽高、订阅行高、徽章高随
倍率（100% 几何不变）。文字一字不删。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_dialog_implicit_height_clamps_to_overlay():
    dialog = _read("RinUI/components/DialogsAndFlyouts/Dialog.qml")
    assert "implicitHeight: Math.min(" in dialog
    assert "Overlay.overlay ? Overlay.overlay.height - 24" in dialog
    mods = _read("RinUI/LOCAL_MODIFICATIONS.md")
    assert "## 33. Dialog 隐式高钳 overlay 留边" in mods


def test_repo_config_body_scrolls_with_focus_follow():
    repo = _read("src/qml/components/RepoConfigDialog.qml")
    assert "width: Math.min(420 * Utils.textScale," in repo
    assert "height: Math.min(540 * Utils.textScale," in repo
    assert 'objectName: "repoConfigBodyScrollView"' in repo
    assert "width: bodyScrollView.availableWidth" in repo
    assert "height: Math.max(implicitHeight, bodyScrollView.availableHeight)" in repo
    assert "FocusScroll.isDescendantOf(_focusItem, this)" in repo
    assert "width: Math.min(360 * Utils.textScale," in repo


def test_source_info_inner_column_not_compressed():
    info = _read("src/qml/components/SourceInfoDialog.qml")
    assert "width: Math.min(440 * Utils.textScale," in info
    assert "height: Math.min(460 * Utils.textScale," in info
    assert "width: bodyScrollView.availableWidth" in info
    assert "height: Math.max(implicitHeight, bodyScrollView.availableHeight)" in info
    assert info.count("Layout.preferredHeight: 20 * Utils.textScale") == 2


def test_subscriptions_scale_and_row_height():
    subs = _read("src/qml/components/SubscriptionsDialog.qml")
    assert "width: Math.min(520 * Utils.textScale," in subs
    assert "height: Math.min(480 * Utils.textScale," in subs
    assert "height: 56 * Utils.textScale" in subs
