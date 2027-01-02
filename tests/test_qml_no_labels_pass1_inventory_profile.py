"""“布局自己会说话”新主线 R4 第一遍（功能确认，ADR-473）+ 第二遍（删文字，
ADR-474）：个人中心页盘点。

无需 Qt 的静态契约测试，分两组断言：

1. 状态机不断言文案：个人中心页（ProfilePage + profile/ 除趋势图外
   全部组件）的快照门控与空 / 有数据两种状态仍由状态属性驱动——
   第二遍删文字时这些条件必须原样保留。趋势图（ProfileTrendChart.qml）
   已由 ADR-466–469 收口，不在本轮范围内。
2. 盘点 pin：盘点表中 verdict 为“删”的原文——头区块副标题 1 条、
   空态后半句 1 条，共 2 条；ADR-474（R4 第二遍）已删，pin 从“在位”
   翻成“已删”，不许静默漏删或误删。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES_DIR = REPO_ROOT / "src/qml/pages"
PROFILE_DIR = REPO_ROOT / "src/qml/profile"

PAGE = PAGES_DIR / "ProfilePage.qml"
HEADER = PROFILE_DIR / "ProfileLocalStatsHeader.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"

# 盘点 pin（verdict 为“删”的原文，ADR-474 第二遍已删；断言“已删”，
# 即原文不得再出现在代码里）。
INVENTORY_PINS = (
    # P2：头区块副标题「打字历史与统计保存在本地」（整句删）。
    (HEADER, 'text: qsTr("打字历史与统计保存在本地")'),
    # P20：空态后半句「，打完一局后会自动记录」（只删后半句，
    # 前半句「暂无历史记录」是空态本身，保留）。
    (RECENT, 'text: qsTr("暂无历史记录，打完一局后会自动记录")'),
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# 1. 页面编排与快照门控（断言状态，不断言文案）
# ---------------------------------------------------------------------------


def test_page_composes_four_blocks():
    code = _code(_read(PAGE))
    assert 'title: qsTr("个人中心")' in code
    assert "ProfileSnapshot" in code
    for component in (
        "ProfileLocalStatsHeader",
        "ProfileStatsCards",
        "ProfileTrendChart",
        "ProfileRecentResults",
    ):
        assert component in code, f"missing {component}"
    # 页面只做编排：快照实例化 + active 供给，四区块只消费快照。
    assert "profileSnapshot.typingHistoryCount" in code
    assert "profileSnapshot.typingHistoryRecords" in code
    assert "profileSnapshot.typingHistoryDailyTrend" in code
    assert "spacing: __lg" in code


def test_snapshot_active_gate_and_refresh():
    code = _code(_read(SNAPSHOT))
    # 进入时主动同步一次，离开后不再响应（ADR-146 子部分 3）。
    assert "onActiveChanged: {" in code
    assert "refreshHistoryRecords();" in code
    assert "refreshHistorySummary();" in code
    # 两路刷新均先判 active 门：非活动期不读桥接属性。
    assert "if (!active || !appBridge) return;" in code
    assert code.count("if (!active || !appBridge) return;") == 2
    # Connections 由 active 门控，离开后不随历史信号重算。
    assert "target: appBridge" in code
    assert "enabled: root.active && appBridge !== null" in code


def test_snapshot_signals_refresh():
    code = _code(_read(SNAPSHOT))
    # 三路桥接信号各有归属：总量变 → 摘要，历史变 → 记录，摘要变 → 摘要。
    assert "function onTypingTotalsChanged() {" in code
    assert "function onTypingHistoryChanged() {" in code
    assert "function onTypingHistorySummaryChanged() {" in code
    totals_pos = code.index("onTypingTotalsChanged")
    history_pos = code.index("onTypingHistoryChanged")
    summary_pos = code.index("onTypingHistorySummaryChanged")
    assert totals_pos < history_pos < summary_pos
    assert code.count("refreshHistorySummary();") == 3
    assert code.count("refreshHistoryRecords();") == 2


def test_snapshot_holds_all_fields():
    code = _code(_read(SNAPSHOT))
    # 快照持有全部 15 个下发字段，四区块只消费快照、不直绑桥接历史属性。
    for field in (
        "property int typingHistoryCount: 0",
        "property int todayTypedChars: 0",
        "property int totalTypedChars: 0",
        "property real typingHistoryAverageSpeed: 0",
        "property real typingHistoryMaxSpeed: 0",
        "property real typingHistoryAverageKeyAccuracy: 0",
        "property real typingHistoryTotalTimeSeconds: 0",
        "property int typingHistoryTotalErrorChars: 0",
        "property int typingHistoryTotalCorrectChars: 0",
        "property real typingHistoryMaxPeakSpeed: 0",
        "property real typingHistoryAverageAccuracy: 0",
        "property real typingHistoryAveragePeakSpeed: 0",
        "property var typingHistoryRecords: []",
        "property var typingHistoryDailyTrend: []",
    ):
        assert field in code, f"missing {field}"


# ---------------------------------------------------------------------------
# 2. 头区块与统计卡片
# ---------------------------------------------------------------------------


def test_header_layout_and_count():
    code = _code(_read(HEADER))
    # Logo + 标题行 + 场次计数三段式；标题在左、计数在右。
    assert 'source: resourceBaseUrl + "images/TypeTypeLogo.png"' in code
    assert "Layout.preferredWidth: 56" in code
    assert 'text: qsTr("本地打字统计")' in code
    assert 'text: qsTr("%1 场").arg(typingHistoryCount)' in code
    # 计数只在有场次时出现，0 场不占位。
    assert "visible: typingHistoryCount > 0" in code
    # 副标题已删（P2，ADR-474 第二遍删整句）；「本地」仍在标题里。
    assert 'text: qsTr("打字历史与统计保存在本地")' not in code


def test_cards_twelve_model_and_units():
    code = _code(_read(CARDS))
    # 12 张卡片模型：label / value / unit 三元组，图标与标签行对齐。
    for label in (
        "今日字数",
        "总字数",
        "平均速度",
        "最高速度",
        "平均键准",
        "总场次",
        "总耗时",
        "总错误字数",
        "总正确字数",
        "最高峰值速度",
        "平均正确率",
        "平均峰值速度",
    ):
        assert f'label: qsTr("{label}")' in code, f"missing card {label}"
    assert code.count("{ label: qsTr(") == 12
    # 单位是内容本身：字 / 字/分 / % / 场 + 总耗时分档单位。
    assert 'unit: qsTr("字")' in code
    assert 'unit: qsTr("字/分")' in code
    assert 'unit: qsTr("%")' in code
    assert 'unit: qsTr("场")' in code


def test_cards_value_formulas_and_columns():
    code = _code(_read(CARDS))
    # 取值公式：速度取整、键准与峰值取 1 位小数（Phase 50/57/59/66/67/70）。
    assert "typingHistoryAverageSpeed.toFixed(0)" in code
    assert "typingHistoryMaxSpeed.toFixed(0)" in code
    assert "typingHistoryAverageKeyAccuracy.toFixed(1)" in code
    assert "typingHistoryMaxPeakSpeed.toFixed(1)" in code
    assert "typingHistoryAverageAccuracy.toFixed(1)" in code
    assert "typingHistoryAveragePeakSpeed.toFixed(1)" in code
    # 总耗时分档：<60 秒按秒、<3600 秒按分钟、其余按小时。
    assert "if (s < 60) return s.toFixed(1);" in code
    assert "if (s < 3600) return (s / 60).toFixed(1);" in code
    assert "return (s / 3600).toFixed(1);" in code
    # 列数判定：宽 ≥760 时 3 列否则 2 列。
    assert "columns: width >= 760 ? 3 : 2" in code


# ---------------------------------------------------------------------------
# 3. 最近成绩：表头、空态、行格式、右键复制
# ---------------------------------------------------------------------------

RECENT_HEADERS = (
    "日期",
    "段",
    "速度",
    "键准",
    "字数",
    "耗时",
    "错字",
    "正确字",
    "峰值速度",
    "正确率",
    "击键总数",
    "回改",
    "退格",
    "打词率",
    "标顶",
    "峰值击键",
    "最短码长",
    "平均码长",
    "击键",
    "有效速度",
    "字准",
    "有效字数",
    "回改率",
    "退格率",
    "标顶率",
    "最慢字耗时",
    "慢字个数",
    "慢字总耗时",
    "首字耗时",
    "最快字耗时",
    "最长连对",
    "最长连错",
    "平均连对",
    "平均连错",
)


def test_recent_header_thirty_four_columns():
    code = _code(_read(RECENT))
    assert 'text: qsTr("最近成绩")' in code
    for header in RECENT_HEADERS:
        assert f'text: qsTr("{header}")' in code, f"missing header {header}"
    assert len(RECENT_HEADERS) == 34


def test_recent_table_and_empty_state_visibility():
    code = _code(_read(RECENT))
    # 有记录时表格出现、无记录时空态出现，两路条件互斥、只认同一长度。
    assert "visible: typingHistoryRecords.length > 0" in code
    assert "visible: typingHistoryRecords.length === 0" in code
    assert "model: typingHistoryRecords" in code
    # 行高 36、上限 240、最小 60；斑马纹隔行着色。
    assert "Layout.preferredHeight: Math.min(count * 36, 240)" in code
    assert "Layout.minimumHeight: 60" in code
    assert "height: 36" in code
    assert "color: index % 2 === 0" in code
    # 空态只剩前半句（P20，ADR-474 第二遍只删后半句）；后半句不得残留。
    assert 'text: qsTr("暂无历史记录")' in code
    assert 'text: qsTr("暂无历史记录，打完一局后会自动记录")' not in code


def test_recent_key_accuracy_threshold_colors():
    code = _code(_read(RECENT))
    # 键准与正确率同款阈值着色：≥98 成功色、≥95 提示色。
    assert (
        code.count("if (ka >= 98) return Theme.currentTheme.colors.systemSuccessColor;")
        == 1
    )
    assert (
        code.count(
            "if (ka >= 95) return Theme.currentTheme.colors.systemAttentionColor;"
        )
        == 1
    )
    assert (
        code.count(
            "if (acc >= 98) return Theme.currentTheme.colors.systemSuccessColor;"
        )
        == 1
    )
    assert (
        code.count(
            "if (acc >= 95) return Theme.currentTheme.colors.systemAttentionColor;"
        )
        == 1
    )


def test_recent_missing_value_fallback_dash():
    code = _code(_read(RECENT))
    # 缺失 / 非法 / 负值以 "-" 兜底，不留空单元格。
    assert 'Number(rowData.speed).toFixed(1) : "-"' in code
    assert 'Number(rowData.keyAccuracy).toFixed(1) + "%" : "-"' in code
    assert code.count(': "-"') >= 30
    # 单场耗时分档与统计卡片总耗时同款（<60 秒、<3600 秒、其余小时）。
    assert "if (s < 60) return s.toFixed(1) + qsTr" in code
    assert "if (s < 3600) return (s / 60).toFixed(1) + qsTr" in code


def test_recent_right_click_copy():
    code = _code(_read(RECENT))
    # 右键行复制成绩文本：无桥接或无成绩文本时不复制不通知。
    # ADR-790：左键点行同步键盘焦点行，右键同步后复制该行，
    # 复制口径与键盘路径共用 _copyRowData。
    assert "acceptedButtons: Qt.LeftButton | Qt.RightButton" in code
    assert "if (mouse.button === Qt.RightButton)" in code
    assert "historyList._copyRowData(modelData)" in code
    assert 'if (data && typeof data.scoreText === "string"' in code
    # ADR-639：成功反馈只认复制真落地，失败报「复制失败」。
    assert "var copied = appBridge.copyToClipboard(data.scoreText);" in code
    assert 'copied === true ? qsTr("已复制到剪贴板") : qsTr("复制失败"), 1600' in code


# ---------------------------------------------------------------------------
# 4. 键盘可达性与加载态现状（附带确认）
# ---------------------------------------------------------------------------


def test_profile_pages_have_no_nofocus():
    # 个人中心页是纯展示页：头区块 / 卡片 / 表格 / 空态均无可聚焦控件，
    # 故无 focusPolicy: NoFocus；键盘导航只在趋势图（ADR-467/469 已收口）。
    for path in (PAGE, HEADER, CARDS, RECENT, SNAPSHOT):
        assert "focusPolicy" not in _code(_read(path)), f"{path.name} has focusPolicy"


def test_profile_pages_have_no_loading_state():
    # 快照同步读桥接属性、页面激活即取数：本页无显式加载态
    # （无 BusyIndicator / ProgressBar / 加载标志），空态与有数据态
    # 只由 typingHistoryRecords.length 切换。
    for path in (PAGE, HEADER, CARDS, RECENT, SNAPSHOT):
        code = _code(_read(path))
        assert "BusyIndicator" not in code, f"{path.name} has BusyIndicator"
        assert "ProgressBar" not in code, f"{path.name} has ProgressBar"
        assert "isLoading" not in code, f"{path.name} has isLoading"


# ---------------------------------------------------------------------------
# 5. 盘点 pin
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path,pin", INVENTORY_PINS)
def test_inventory_pin_removed(path, pin):
    assert pin not in _code(_read(path)), f"pin still present in {path.name}: {pin}"


def test_inventory_pin_count():
    assert len(INVENTORY_PINS) == 2
