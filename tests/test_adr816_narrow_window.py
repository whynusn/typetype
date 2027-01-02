"""ADR-816：窄窗重排（WCAG 1.4.10 残差收窄）。

盘点实证（真实 app 离屏探针，五页 × 800/640/560）：导航栏在
窗宽 <900 时已自动折叠为 40px 图标栏（RinUI NavigationView），
窄窗瓶颈在页面本身——载文页六来源切换条隐式宽约 589px，裸放
把整页内容撑宽到视口外（640 时面板右缘 659、末项「自定义」
被裁且够不着）；设置页 14 个日期框固定 160px，单字历史轨迹
行在 640 时结束日期框溢出 57px。跟打/薄弱字/个人中心 640
无横向溢出（个人中心指标条是 ADR-466 设计内横向 Flickable）。

决策：最小窗宽 800→640（半屏分屏可用）；来源切换条包横向
Flickable + 当前项跟随滚动（ADR-466/467 同款）；SettingCard
新增 opt-in contentFillWidth，含日期框的 7 张卡开启，日期框
可收缩（102–160，宽窗逐像素不变）。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_minimum_window_width_640():
    # ADR-817 已把最小窗宽再降到 560，本则只锁最小高不变
    main = _read("src/qml/Main.qml")
    assert "minimumWidth: 560" in main
    assert "minimumHeight: 440" in main  # ADR-825 短窗重排


def test_hub_source_switcher_horizontal_flickable():
    layout = _read("src/qml/hub/HubMainLayout.qml")
    assert 'objectName: "hubSourceSwitcherFlickable"' in layout
    assert "flickableDirection: Flickable.HorizontalFlick" in layout
    assert "contentWidth: sourceSwitcher.implicitWidth" in layout
    # 当前项跟随滚动：切项（含键盘方向键/Home/End）时滚回视口
    assert "function ensureCurrentVisible()" in layout
    assert (
        "onCurrentIndexChanged: sourceSwitcherFlickable.ensureCurrentVisible()"
        in layout
    )
    # 切换条本体仍在 Flickable 内、绑定与信号不变
    assert "currentIndex: hubLayout.currentSourceIndex" in layout
    assert "onSourceSelected: function(key) { hubLayout.sourceSelected(key) }" in layout


def test_setting_card_content_fill_width_opt_in():
    card = _read("RinUI/components/ListAndCollections/SettingCard.qml")
    assert "property bool contentFillWidth: false" in card
    assert (
        "Layout.fillWidth: settingCard.contentFillWidth || settingCard.stacked" in card
    )
    assert (
        "settingCard.contentFillWidth || settingCard.stacked) ? 0 : implicitWidth"
        in card
    )


def test_date_fields_shrinkable_in_fill_cards():
    section = _read("src/qml/settings/CharStatsSyncSection.qml")
    # 14 个日期框全部可收缩：上限随文字倍率（ADR-818，100% 时
    # 仍为 160 宽窗不变），下限 102 容 YYYY-MM-DD
    assert section.count("implicitWidth: 160 * Utils.textScale") == 14
    assert section.count("Layout.minimumWidth: 102") == 14
    assert section.count("Layout.maximumWidth: 160 * Utils.textScale") == 14
    # 含日期框的 7 张卡 + 学习分析报告卡（ADR-818）开启
    # contentFillWidth，内容列与日期行 fillWidth
    assert section.count("contentFillWidth: true") == 8
    # 单字框收窄给日期框让空间
    assert "implicitWidth: 60" in section
    # 日期框 objectName 一个不少（接线/探针锚点不丢）
    names = re.findall(r'objectName: "(\w*DayTextField)"', section)
    assert len(names) == 14, names
