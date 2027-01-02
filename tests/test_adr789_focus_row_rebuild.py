"""ADR-789：键盘焦点行在模型晚到/重建后不得缺席。

keyboard-nav 场景间歇抖动根因：TextSourceListPanel 的
onSourceItemsChanged 经 Qt.callLater 异步 rebuild，获焦在前、
重建在后时 rebuild 无条件把 currentIndex 打回 -1，焦点环消失、
Down 只落首行。同款隐患在全部「获焦补首行」的列表上：模型在
获焦后才到（count 为 0 时获焦）同样错过补行时机。

守卫口径：获焦且有行且无焦点行 → 补首行；未获焦不自动选行
（高亮必须等于真实用户选择，ADR-449 口径不变）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_text_source_panel_rebuild_preserves_focus_row():
    src = _read("src/qml/typing/TextSourceListPanel.qml")
    assert "var prevIndex = listView.currentIndex" in src
    assert "if (listView.activeFocus && listModel.count > 0)" in src
    assert "Math.min(prevIndex, listModel.count - 1)" in src
    # 未获焦仍不自动选中
    assert "else\n            listView.currentIndex = -1" in src


def test_listviews_focus_row_on_count_changed():
    cases = {
        "src/qml/components/SubscriptionsDialog.qml": "repoList",
        "src/qml/components/RepoEntriesPanel.qml": None,
        "src/qml/settings/FontManagerDialog.qml": "fontListView",
        "src/qml/hub/HubRegistryDiscoveryDialog.qml": None,
    }
    for rel, prefix in cases.items():
        src = _read(rel)
        assert "onCountChanged" in src, rel
        if prefix:
            focus_guard = f"if ({prefix}.currentIndex < 0 && {prefix}.count > 0)"
            count_guard = (
                f"if (activeFocus && {prefix}.currentIndex < 0 && {prefix}.count > 0)"
            )
        else:
            focus_guard = "if (currentIndex < 0 && count > 0)"
            count_guard = "if (activeFocus && currentIndex < 0 && count > 0)"
        # ADR-797：获焦处理先 `if (!activeFocus) return`（还要播报
        # 已有焦点行），补行 guard 不再重复 activeFocus；count 变化
        # 处口径不变。两处补行语义与 ADR-789 一致。
        assert src.count(focus_guard) == 1, (rel, src.count(focus_guard))
        assert src.count(count_guard) == 1, (rel, src.count(count_guard))


def test_history_area_rows_changed_guard():
    src = _read("src/qml/typing/HistoryArea.qml")
    assert "onRowsChanged" in src
    assert "if (!activeFocus) return" in src
    assert "root._currentRow = model.rows.length - 1" in src
