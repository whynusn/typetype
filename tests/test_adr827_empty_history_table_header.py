"""ADR-827：空历史表表头右段列名可达（ADR-826 残差收口）。

盘点实证（真实 app 离屏探针，560×440）：空表时
TableView contentWidth=0、列宽全 -1，columnWidthProvider
也不救；表头 11 列总宽 842 > 视口 505，右段列名
（键准/字数/用时/日期）被裁，键盘横滚与滚动条都无从
到达（contentX 恒 0）。有行后横滚全通（ADR-826）。

决策：空表时把 contentWidth 托到列宽总和（拖宽过的列
以最近一次非零 contentWidth 为准），表头经 syncView
同步；onCompleted 与 onRowsChanged（清行回空表）两处
托底。文字不删。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = (ROOT / "src/qml/typing/HistoryArea.qml").read_text(encoding="utf-8")


def test_default_column_widths_total_842():
    match = re.search(r"defaultColumnWidths: \[([\d, ]+)\]", CODE)
    assert match is not None
    widths = [int(part) for part in match.group(1).split(",")]
    assert len(widths) == 11
    assert sum(widths) == 842


def test_empty_table_content_width_floor_wired():
    assert "function _ensureEmptyTableContentWidth()" in CODE
    # 只在空表托底，有行后 TableView 自行接管
    assert "if (tableView.model.rows.length > 0)" in CODE
    # 托底目标 = 默认列宽总和与最近非零 contentWidth 的较大者
    assert "Math.max(total, root._lastContentWidth)" in CODE
    assert "tableView.contentWidth = target" in CODE
    # 两处调用：初次加载（空表起步）+ 行集变化（清行回空表）
    assert CODE.count("root._ensureEmptyTableContentWidth()") == 2
    assert "onContentWidthChanged" in CODE
    assert "root._lastContentWidth = contentWidth" in CODE


def test_horizontal_keyboard_path_unchanged():
    # ADR-826 横滚接线不回归：托底后空表走同一条路径
    assert CODE.count("FocusScroll.keyScrollX(") == 3
    assert "Keys.onLeftPressed" in CODE
    assert "Keys.onRightPressed" in CODE
