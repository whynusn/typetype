"""ADR-836：死/冗余 Tab 停点收口（滚动箭头、表头、指标钮）。

整页走 Tab 链实证：RinUI ScrollBar 两端 15px 箭头钮无名进
链（每条可滚滚动条 2 个）、历史表 HorizontalHeaderView
获焦后方向键/Space 全无反应、一个 SpinBox 占 3 个停点
（内层文本+增加+减少）。activeFocusOnTab: false 只去 Tab
停靠，点击步进与读屏名不变。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_scrollbar_arrows_not_tabbable_but_named():
    bar = _read("RinUI/components/ScrollBar.qml")
    assert bar.count("activeFocusOnTab: false") == 2
    for name in ("向上滚动", "向下滚动", "向左滚动", "向右滚动"):
        assert name in bar
    # 点击步进不变
    assert "onClicked: scrollBar.decrease()" in bar
    assert "onClicked: scrollBar.increase()" in bar


def test_history_header_not_tabbable():
    area = _read("src/qml/typing/HistoryArea.qml")
    header = area.split("QQC.HorizontalHeaderView {", 1)[1].split("delegate:", 1)[0]
    assert "activeFocusOnTab: false" in header
    # 鼠标拖列宽与列名无障碍不变
    assert "resizableColumns: true" in header
    assert "Accessible.role: Accessible.ColumnHeader" in area


def test_spinbox_indicators_not_tabbable():
    spin = _read("RinUI/components/Text/SpinBox.qml")
    assert spin.count("activeFocusOnTab: false") == 2
    # 点击步进与读屏名不变
    assert 'Accessible.name: qsTr("增加")' in spin
    assert 'Accessible.name: qsTr("减少")' in spin
    assert "increase()" in spin and "decrease()" in spin


def test_combobox_indicator_and_clear_not_tabbable():
    combo = _read("RinUI/components/BasicInput/ComboBox.qml")
    assert combo.count("activeFocusOnTab: false") == 2
    assert 'Accessible.name: qsTr("展开选项")' in combo
    assert 'Accessible.name: qsTr("清除")' in combo
    assert "onClicked: menu.open()" in combo
