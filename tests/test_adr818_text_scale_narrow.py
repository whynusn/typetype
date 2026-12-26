"""ADR-818：文字放大 × 窄窗叠加盘点（设置页多控件行换列）。

盘点实证（真实 app 离屏探针，设置页四档文字 × 560/800/1024
及五页 200%×560）：200%×560 字符统计区日期结束框溢窗
45px、计数框 57–89px，按钮行最小宽约 536px 撑列出卡；
晴发文/字提示/AI 配置行同样溢出；200%×1024 阅读字体、
开源文库（内容列 2235px）、和弦说明文字溢出。100% 亦有
卡外溢出（560 报告行、800 AI 行溢窗 45px），此前窗口级
扫描漏检。

决策：SettingCard 堆叠阈值随文字倍率（520×textScale）；
多控件行改 GridLayout 窄/大字时换列（wrapRows 按内容宽
与需求宽比较）；日期框宽随倍率；开源文库免责句整行。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_setting_card_stacked_threshold_scales():
    card = _read("RinUI/components/ListAndCollections/SettingCard.qml")
    assert "width < 520 * Utils.textScale" in card
    # 标题/说明可省略/换行，不得以隐式宽撑宽卡片
    assert card.count("Layout.minimumWidth: 0  // ADR-818") == 2


def test_char_stats_rows_wrap_to_grid():
    section = _read("src/qml/settings/CharStatsSyncSection.qml")
    assert "readonly property bool wrapRows" in section
    # 日期/计数/报告/单字历史 10 行 + 按钮行 14 行转 GridLayout
    assert section.count("GridLayout {  // ADR-818") == 24
    assert section.count("columns: root.wrapRows ? 2 : 4") == 8
    assert section.count("columns: root.wrapRows ? 1 : 3") == 9
    # 日期框宽随倍率，200% 换列后 YYYY-MM-DD 完整可见
    assert section.count("implicitWidth: 160 * Utils.textScale") == 14
    assert section.count("Layout.maximumWidth: 160 * Utils.textScale") == 14


def test_other_sections_rows_wrap():
    wenlai = _read("src/qml/settings/WenlaiSection.qml")
    assert "readonly property bool wrapRows" in wenlai
    assert "520 * Utils.textScale)  // ADR-818：载文参数行更宽" in wenlai
    assert wenlai.count("GridLayout {  // ADR-818") == 2
    ziti = _read("src/qml/settings/ZitiSection.qml")
    assert "columns: root.wrapRows ? 2 : 5" in ziti
    ai = _read("src/qml/settings/AiSection.qml")
    assert "560 + 40 * Utils.textScale)  // ADR-818：AI 配置行更宽" in ai
    assert "columns: root.wrapRows ? 2 : 4" in ai


def test_long_texts_wrap_not_stretch():
    network = _read("src/qml/settings/NetworkSection.qml")
    # 免责句整行（法律信息不删，R2 例外），卡片内容列拿满宽
    assert "contentFillWidth: true  // ADR-818" in network
    assert "免责句整行排在开关行下" in network
    assert "Layout.preferredWidth: 48 * Utils.textScale" in network
    appearance = _read("src/qml/settings/AppearanceSection.qml")
    assert "Layout.minimumWidth: 0  // ADR-818：长字体名省略而非撑宽" in appearance
