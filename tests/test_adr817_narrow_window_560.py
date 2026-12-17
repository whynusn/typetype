"""ADR-817：窄窗重排二档（最小窗宽 640→560）。

盘点实证（真实 app 离屏探针，五页 × 640/560/480）：560 时跟打/
载文/薄弱字/个人中心无横向溢出（只剩设计内横向滚动内容），
瓶颈只在设置页——SettingCard 左右并排时标题列吃掉内容宽度，
日期/计数行溢出（157 个溢出项，结束日期框最多溢出 66px）；
480 时设置页仍多行溢出，560 是本轮可干净收口的下限。

决策：SettingCard 卡宽 <520 时标题与内容上下堆叠（GridLayout
单列，内容拿满卡宽），非堆叠时标题列最小宽 110 防长内容挤没
标题；最小窗宽 640→560。1024 窗卡宽约 660 不堆叠。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_minimum_window_width_560():
    main = _read("src/qml/Main.qml")
    assert "minimumWidth: 560" in main
    assert "minimumHeight: 440" in main  # ADR-825 短窗重排


def test_setting_card_stacked_below_520():
    card = _read("RinUI/components/ListAndCollections/SettingCard.qml")
    assert "readonly property bool stacked: width > 0 && width < 520" in card
    assert "columns: settingCard.stacked ? 1 : 2" in card
    # 堆叠时内容拿满卡宽、左对齐；标题列不再受 60% 上限
    assert (
        "Layout.fillWidth: settingCard.contentFillWidth || settingCard.stacked" in card
    )
    assert (
        "Layout.alignment: settingCard.stacked ? Qt.AlignLeft : Qt.AlignRight" in card
    )
    assert "parent.width * (settingCard.stacked ? 1 : 0.6)" in card


def test_setting_card_title_column_minimum():
    card = _read("RinUI/components/ListAndCollections/SettingCard.qml")
    # 非堆叠时长内容（远程脚本说明）不得把标题列挤没
    assert "Layout.minimumWidth: settingCard.stacked ? 0 : 110" in card
    # ADR-816 的 contentFillWidth opt-in 保持
    assert "property bool contentFillWidth: false" in card
