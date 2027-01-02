"""ADR-821：文字放大 × 窄窗叠加收口（弹窗族）。

盘点实证（真实 app 离屏探针，八弹窗 200%×560）：字体管理弹窗
宽固定 420、内容隐式宽 580 溢出 184px 且行高 40 致文字重叠；
发现 Hub 因 RinUI Dialog 隐式宽上限固定 600 被钳成满窗，
筛选行两下拉固定宽互相遮挡；删除确认整句不换行隐式宽 672
满窗仍溢 136px。其余五弹窗干净。

决策：Dialog 隐式宽上限 600×倍率且不超 overlay-24（RinUI
本地修改 32）；字体/发现/添加订阅/进度恢复宽随倍率封顶
overlay（100% 几何不变）；字体名省略、行高随倍率、列表高
封顶 overlay 45%；发现筛选行窄/大字换列；删除句换行。
文字一字不删。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_dialog_implicit_width_scales_and_clamps_to_overlay():
    dialog = _read("RinUI/components/DialogsAndFlyouts/Dialog.qml")
    assert "Utils.dialogMaximumWidth * Utils.textScale" in dialog
    assert "Overlay.overlay ? Overlay.overlay.width - 24" in dialog
    mods = _read("RinUI/LOCAL_MODIFICATIONS.md")
    assert "## 32. Dialog 隐式宽上限随文字倍率" in mods


def test_font_manager_dialog_scales():
    font = _read("src/qml/settings/FontManagerDialog.qml")
    assert "width: Math.min(420 * Utils.textScale," in font
    assert "height: 40 * Utils.textScale" in font
    assert "height: 14 * Utils.textScale" in font
    assert font.count("wrapMode: Text.NoWrap") == 2
    assert "QQC.Overlay.overlay.height * 0.45" in font
    assert "width: Math.min(360 * Utils.textScale," in font


def test_discovery_dialog_column_and_filter_wrap():
    disc = _read("src/qml/hub/HubRegistryDiscoveryDialog.qml")
    assert "width: Math.min(460 * Utils.textScale," in disc
    assert "readonly property bool _filterStacked:" in disc
    assert "columns: discoveryColumn._filterStacked ? 2 : 3" in disc
    assert "Layout.preferredWidth: 150 * Utils.textScale" in disc
    assert "Layout.preferredWidth: 120 * Utils.textScale" in disc
    assert "Layout.columnSpan: discoveryColumn._filterStacked ? 2 : 1" in disc


def test_delete_confirm_wraps_and_fixed_width_dialogs_scale():
    delete = _read("src/qml/hub/HubDeleteArticleDialog.qml")
    assert "wrapMode: Text.Wrap" in delete
    assert "Layout.minimumWidth: 0" in delete
    add = _read("src/qml/hub/HubAddRepoDialog.qml")
    assert "width: Math.min(420 * Utils.textScale," in add
    slice_dlg = _read("src/qml/typing/SliceProgressRestoreDialog.qml")
    assert "width: Math.min(380 * Utils.textScale," in slice_dlg
