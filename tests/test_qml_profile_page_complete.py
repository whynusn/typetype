"""个人中心页整页组件化接口测试（Phase 4-part36）。

无需 Qt 的静态接口交叉检查：ProfilePage 剩余三区块（本地统计信息 /
统计卡片 / 最近成绩）必须整体位于 profile/ 新组件内，页面只做
四区块编排；此前 part35 已抽成的打字趋势区块保持不变。

关键语义（逐字保留原页面实现，仅一处等价改动）：
- 本地统计信息：Logo + “本地打字统计” + “%1 场”计数
  （appBridge.typingHistoryCount，>0 才可见）；头区块副标题
  “打字历史与统计保存在本地”已由 ADR-474（R4 第二遍）删去，存储位置
  信息由标题里的“本地”承接；
- 统计卡片：七卡片模型与取值公式不变（今日字数 / 总字数 /
  平均速度 toFixed(0) / 最高速度 toFixed(0) / 平均键准 toFixed(1) /
  总场次 / 总耗时分档显示，见 ADR-247），列数判定由原页面根宽
  改为组件自身宽（布局分配宽等价）；
- 最近成绩：表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时）+ historyList
  （行高 36、上限 240、斑马纹、键准 >=98 成功色 / >=95 注意色、
  右键复制 scoreText）+ 无记录 EmptyState 只剩“暂无历史记录”
  （ADR-474 第二遍删后半句“，打完一局后会自动记录”）；耗时列分档
  显示单场 time（<60 秒按秒、<3600 秒按分钟、其余按小时，见 ADR-249）；
- 间距常量：原页面根属性 __xs=4、__sm=8、__md=16 在各组件内自给，
  页面只留编排用 __lg=24；桥接经上下文 appBridge 直引。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
HEADER = PROFILE_DIR / "ProfileLocalStatsHeader.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
QMLDIR = PROFILE_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_components_and_qmldir_registration_exist():
    for component in (HEADER, CARDS, RECENT):
        assert component.is_file(), f"missing {component.name}"
    qmldir = _read(QMLDIR)
    assert "module profile" in qmldir
    for name in (
        "ProfileLocalStatsHeader",
        "ProfileRecentResults",
        "ProfileStatsCards",
        "ProfileTrendChart",
    ):
        assert re.search(
            rf"^{name} 254\.0 {name}\.qml$",
            qmldir,
            re.MULTILINE,
        ), f"missing qmldir registration for {name}"


def test_header_holds_local_stats():
    code = _code(_read(HEADER))
    assert "Frame {" in code
    assert "radius: 12" in code
    assert 'text: qsTr("本地打字统计")' in code
    # ADR-474（R4 第二遍）：头区块副标题整句删，标题里的“本地”承接信息。
    assert 'text: qsTr("打字历史与统计保存在本地")' not in code
    assert 'text: qsTr("%1 场")' in code
    # ADR-146 子部分 3：场次改走页面下发的快照，不再直绑桥接
    assert "property int typingHistoryCount: 0" in code
    assert "appBridge.typingHistoryCount" not in code
    assert "images/TypeTypeLogo.png" in code
    assert "readonly property int __xs: 4" in code
    assert "readonly property int __md: 16" in code
    for forbidden in (
        "typingHistoryRecords",
        "historyList",
        "todayTypedChars",
        "totalTypedChars",
        "typingHistoryDailyTrend",
        "setTrendRange",
    ):
        assert forbidden not in code, f"header must not reference {forbidden}"


def test_cards_hold_twelve_stat_cards():
    code = _code(_read(CARDS))
    assert "GridLayout {" in code
    assert "columns: width >= 760 ? 3 : 2" in code
    for label, prop in (
        ("今日字数", "todayTypedChars"),
        ("总字数", "totalTypedChars"),
        ("平均速度", "typingHistoryAverageSpeed"),
        ("最高速度", "typingHistoryMaxSpeed"),
        ("平均键准", "typingHistoryAverageKeyAccuracy"),
        ("总场次", "typingHistoryCount"),
        ("总耗时", "typingHistoryTotalTimeSeconds"),
        # Phase 57-part1 演进：卡片随总错误字数下发而扩为八张（见 ADR-261）。
        ("总错误字数", "typingHistoryTotalErrorChars"),
        # Phase 59-part1 演进：卡片随总正确字数下发而扩为九张（见 ADR-265）。
        ("总正确字数", "typingHistoryTotalCorrectChars"),
        # Phase 66-part1 演进：卡片随最高峰值速度下发而扩为十张（见 ADR-279）。
        ("最高峰值速度", "typingHistoryMaxPeakSpeed"),
        # Phase 67-part1 演进：卡片随平均正确率下发而扩为十一张（见 ADR-281）。
        ("平均正确率", "typingHistoryAverageAccuracy"),
        # Phase 70-part1 演进：卡片随平均峰值速度下发而扩为十二张（见 ADR-287）。
        ("平均峰值速度", "typingHistoryAveragePeakSpeed"),
    ):
        assert f'qsTr("{label}")' in code
        assert prop in code
    assert "toFixed(0)" in code
    assert "toFixed(1)" in code
    assert "Layout.leftMargin: 22" in code
    assert "readonly property int __xs: 4" in code
    assert "readonly property int __sm: 8" in code
    assert "readonly property int __md: 16" in code
    for forbidden in (
        "typingHistoryRecords",
        "historyList",
        "typingHistoryDailyTrend",
        "setTrendRange",
        "本地打字统计",
    ):
        assert forbidden not in code, f"cards must not reference {forbidden}"


def test_recent_holds_history_list():
    code = _code(_read(RECENT))
    assert "Frame {" in code
    assert 'text: qsTr("最近成绩")' in code
    assert "id: historyList" in code
    # ADR-146 子部分 3：记录改走页面下发的快照
    assert "property var typingHistoryRecords: []" in code
    assert "model: typingHistoryRecords" in code
    assert "appBridge.typingHistoryRecords" not in code
    assert "Math.min(count * 36, 240)" in code
    assert "copyToClipboard(data.scoreText)" in code
    assert "已复制到剪贴板" in code
    # ADR-474（R4 第二遍）：空态只剩前半句“暂无历史记录”，后半句已删。
    assert 'text: qsTr("暂无历史记录")' in code
    assert "暂无历史记录，打完一局后会自动记录" not in code
    assert "ka >= 98" in code
    assert "ka >= 95" in code
    for header_id in (
        "hDate",
        "hSeg",
        "hSpeed",
        "hAcc",
        "hChars",
        "hTime",
        "hErr",
        "hCorrect",
        "hPeak",
        "hAccuracy",
    ):
        assert f"id: {header_id}" in code
    assert 'text: qsTr("耗时")' in code
    assert 'text: qsTr("错字")' in code
    assert 'text: qsTr("正确字")' in code
    assert 'text: qsTr("峰值速度")' in code
    assert 'text: qsTr("正确率")' in code
    assert "readonly property int __xs: 4" in code
    assert "readonly property int __sm: 8" in code
    assert "readonly property int __md: 16" in code
    for forbidden in (
        "todayTypedChars",
        "totalTypedChars",
        "typingHistoryDailyTrend",
        "setTrendRange",
        "本地打字统计",
    ):
        assert forbidden not in code, f"recent must not reference {forbidden}"


def test_page_only_orchestrates_four_blocks():
    code = _code(_read(PAGE))
    for component in (
        "ProfileLocalStatsHeader",
        "ProfileStatsCards",
        "ProfileTrendChart",
        "ProfileRecentResults",
    ):
        assert f"{component} {{" in code
    # ADR-146 子部分 3：快照本体在 ProfileSnapshot 组件（页面根级
    # 具名函数须清零），页面只做实例化、active 供给与快照下发。
    assert "ProfileSnapshot {" in code
    assert "active: root.active" in code
    assert "appBridge.loadTypingHistory()" not in code
    assert "readonly property int __lg: 24" in code
    for residue in (
        "本地打字统计",
        "今日字数",
        "最近成绩",
        "historyList",
        "setTrendRange",
        "ChartView",
        "GridLayout",
        "ListView",
        "Repeater",
    ):
        assert residue not in code, f"page must not hold {residue}"
    assert "import QtCharts" not in code
