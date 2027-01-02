"""个人中心活动期快照（ADR-146 子部分 3，fork 29a8274 重实现）。

页面持有快照、活动期同步、离开后门控；四个区块只消费快照，
不再直绑桥接历史属性（动作类调用如复制、范围切换除外）。
仅做 QML 文本断言；不启动 Qt 渲染。
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = PROJECT_ROOT / "src/qml/profile"
PAGE = PROJECT_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_page_holds_snapshot_and_active_gate():
    code = _read(SNAPSHOT)
    assert "id: root" in code
    assert "property var typingHistoryRecords: []" in code
    assert "property var typingHistoryDailyTrend: []" in code
    assert "property int typingHistoryCount: 0" in code
    assert "function refreshHistoryRecords()" in code
    assert "function refreshHistorySummary()" in code
    assert "if (!active || !appBridge) return;" in code
    assert "enabled: root.active && appBridge !== null" in code
    assert "function onTypingHistoryChanged()" in code
    assert "function onTypingHistorySummaryChanged()" in code
    assert "function onTypingTotalsChanged()" in code
    assert "typingHistoryCount = appBridge.typingHistoryCount;" in code
    assert "typingHistoryRecords = appBridge.typingHistoryRecords;" in code
    assert "typingHistoryDailyTrend = appBridge.typingHistoryDailyTrend;" in code
    # 进入时直接读快照，不再只发 load 信号等组件各自重读
    assert "appBridge.loadTypingHistory()" not in code
    page = _read(PAGE)
    assert "ProfileSnapshot {" in page
    assert "active: root.active" in page
    assert "typingHistoryCount: profileSnapshot.typingHistoryCount" in page
    assert "typingHistoryDailyTrend: profileSnapshot.typingHistoryDailyTrend" in page
    assert "typingHistoryRecords: profileSnapshot.typingHistoryRecords" in page


def test_components_consume_snapshot_not_bridge_history():
    header = _read(PROFILE_DIR / "ProfileLocalStatsHeader.qml")
    assert "property int typingHistoryCount: 0" in header
    assert "appBridge.typingHistoryCount" not in header
    cards = _read(PROFILE_DIR / "ProfileStatsCards.qml")
    assert "property int todayTypedChars: 0" in cards
    assert "appBridge.todayTypedChars" not in cards
    assert "appBridge.typingHistoryAverageSpeed" not in cards
    trend = _read(PROFILE_DIR / "ProfileTrendChart.qml")
    assert "property var typingHistoryDailyTrend: []" in trend
    assert "property var trendData: typingHistoryDailyTrend" in trend
    assert "appBridge.typingHistoryDailyTrend" not in trend
    recent = _read(PROFILE_DIR / "ProfileRecentResults.qml")
    assert "property var typingHistoryRecords: []" in recent
    assert "model: typingHistoryRecords" in recent
    assert "appBridge.typingHistoryRecords" not in recent
