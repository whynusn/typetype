"""Phase 84 完成宣告收口门禁（见 ADR-316）。

审计 Phase 84 的既定范围是否全部落地：part1（ADR-315：个人中心趋势图
平均有效速度系列——网关趋势四粒度逐周期新增 avgEffectiveSpeed：周期内
各场有效速度派生值（单场 speed × 单场正确率 / 100，正确率同 Phase 71
派生口径：单场正确字数 / 单场字数 × 100，正确字数即已归一的单场字数减
错误字数、下限钳制为 0；见 SessionStat.effectiveSpeed：speed *
(accuracy / 100)）的均值，取整 1 位小数；无有效场的周期 0.0；不由字数、
总耗时或平均速度反推，不是逐周期速度 speed、平均正确率 avgAccuracy 或
周期速度 × 周期正确率 / 100；历史记录不落库 effectiveSpeed（注册表
history_key 为 None），网关内由 speed 与 charNum / wrongNum 派生；speed
缺失 / 非法 / 负值不计入，与速度同款守卫；字数为 0 的场不计入，与平均
正确率同款守卫；0.0 计入均值；新增各粒度 effective_speeds 列表收集，不
复用速度或正确率的收集列表；趋势项键集恰二十六项；ProfileTrendChart
指标切换补第二十四项“平均有效速度”（轴上限 max(10, ceil(max × 1.15))、
刻度一位小数、柱色主色）；范围切换与横轴标签与无数据占位均不动；
Bridge / 快照 / 页面零改动；get_trend docstring 顺手补全平均击键与
平均有效速度两项。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 84 完成：门禁覆盖 ADR-315/316 各一篇、网关四粒度
五十一键与平均有效速度均值口径与峰值有效速度最大值口径（含鉴别例 36.7 vs 23.3、非周期乘积、
守卫与 0.0 计入）、有效速度不落库历史记录、单场 effectiveSpeed 公式、
趋势图四十九指标顺序与峰值有效速度轴上限 / 刻度 / 柱标签 / 绘图值、
其余四十八指标原样不动、快照下发链路与统计卡片十二卡与最近成绩表
十列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 84 的 ADR 是连续的——315（part1），本收口为 316。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.domain.metrics import METRICS, MetricContext, build_history_record
from src.backend.models.entity.session_stat import SessionStat

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
DAILY_REPORT = REPO_ROOT / "src/backend/domain/services/char_daily_report.py"
METRICS_PY = REPO_ROOT / "src/backend/domain/metrics.py"
SCORE_DTO = REPO_ROOT / "src/backend/models/dto/score_dto.py"
PART1_TEST = REPO_ROOT / "tests/test_phase84_part1_profile_trend_avg_effective_speed.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

METRIC_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "正确率",
    "速度",
    "场次",
    "最高速度",
    "键准",
    "峰值速度",
    "平均峰值速度",
    "平均正确率",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "平均码长",
    "平均打词率",
    "峰值码长",
    "平均峰值码长",
    "峰值击键",
    "平均峰值击键",
    "平均击键",
    "平均有效速度",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "平均错字",
    "峰值错字",
    "平均修正",
    "峰值修正",
    "平均退格",
    "峰值退格",
    "平均标顶",
    "峰值标顶",
    "平均耗时",
    "峰值耗时",
    "平均字数",
    "峰值字数",
    "平均正确字数",
    "峰值正确字数",
    "平均击键总数",
    "峰值击键总数",
    "总击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "峰值最长连对",
]

# ADR-468：指标条已按统计口径分组（总量 / 速率 / 平均 / 峰值 / 平均峰值）；
# 文件内文案顺序是组顺序，扁平顺序由 metricGroupFlatIndices 还原——
# 顺序断言用此表，集合与缺省仍以 METRIC_LABELS 为准。
GROUP_ORDER_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "场次",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "总击键总数",
    "正确率",
    "速度",
    "键准",
    "平均正确率",
    "平均码长",
    "平均打词率",
    "平均击键",
    "平均有效速度",
    "平均错字",
    "平均修正",
    "平均退格",
    "平均标顶",
    "平均耗时",
    "平均字数",
    "平均正确字数",
    "平均击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "最高速度",
    "峰值速度",
    "峰值码长",
    "峰值击键",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "峰值错字",
    "峰值修正",
    "峰值退格",
    "峰值标顶",
    "峰值耗时",
    "峰值字数",
    "峰值正确字数",
    "峰值击键总数",
    "峰值最长连对",
    "平均峰值速度",
    "平均峰值码长",
    "平均峰值击键",
]

CARD_LABELS = [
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
]

HEADER_LABELS = [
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
]

TREND_KEY_SET = {
    "date",
    "period",
    "chars",
    "timeSeconds",
    "errorChars",
    "correctChars",
    "accuracy",
    "speed",
    "maxSpeed",
    "sessions",
    "keyAccuracy",
    "peakSpeed",
    "avgPeakSpeed",
    "avgAccuracy",
    "keyStrokes",
    "corrections",
    "backspaces",
    "avgBackspaces",
    "peakBackspaces",
    "biaoDings",
    "avgBiaoDings",
    "peakBiaoDings",
    "avgTime",
    "peakTime",
    "avgChars",
    "peakChars",
    "avgCorrectChars",
    "peakCorrectChars",
    "avgKeyStrokeCount",
    "peakKeyStrokeCount",
    "totalKeyStrokeCount",
    "avgSlowestCharTime",
    "avgLongestCorrectStreak",
    "avgLongestWrongStreak",
    "peakLongestCorrectStreak",
    "avgCodeLength",
    "avgWordTypingRate",
    "peakCodeLength",
    "avgPeakCodeLength",
    "peakKeyStroke",
    "avgPeakKeyStroke",
    "avgKeyStroke",
    "avgEffectiveSpeed",
    "peakEffectiveSpeed",
    "peakAccuracy",
    "peakWordTypingRate",
    "peakKeyAccuracy",
    "avgErrorChars",
    "peakErrorChars",
    "avgCorrections",
    "peakCorrections",
}

# Phase 84-part1 鉴别例（见 ADR-315）：两天字数同为 300、周期正确率同为
# 50.0、周期速度同为 73.3、总击键同为 30、总修正同为 21、总退格同为 15、
# 总标顶同为 36、平均码长同为 2.00、平均打词率同为 50.0、峰值码长（最小值）
# 同为 1.50、平均峰值码长同为 1.67、峰值速度同为 120.0、峰值击键同为 12.0、
# 平均峰值击键同为 12.0、平均击键同为 10.0、平均正确率同为 50.0，
# 一天三场单场有效速度为 100.0、0.0、10.0 字/分、一天三场单场有效速度为
# 20.0、0.0、50.0 字/分，十七柱同高，avgEffectiveSpeed 36.7 与 23.3 不再同高。
DISCRIMINATION_RECORDS = [
    {
        "date": "2026-07-08 10:00:00",
        "charNum": 100,
        "time": 100.0,
        "wrongNum": 0,
        "speed": 100.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 5,
        "biaoDingCount": 12,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 1.5,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-08 11:00:00",
        "charNum": 100,
        "time": 100.0,
        "wrongNum": 100,
        "speed": 100.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 5,
        "biaoDingCount": 12,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 2.0,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-08 12:00:00",
        "charNum": 100,
        "time": 100.0,
        "wrongNum": 50,
        "speed": 20.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 5,
        "biaoDingCount": 12,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 1.5,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-09 10:00:00",
        "charNum": 100,
        "time": 100.0,
        "wrongNum": 0,
        "speed": 20.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 5,
        "biaoDingCount": 12,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 1.5,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-09 11:00:00",
        "charNum": 100,
        "time": 100.0,
        "wrongNum": 100,
        "speed": 100.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 5,
        "biaoDingCount": 12,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 2.0,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-09 12:00:00",
        "charNum": 100,
        "time": 100.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 5,
        "biaoDingCount": 12,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 1.5,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class InMemoryTypingHistoryStore:
    def __init__(self, records=None):
        self.data = {"version": 1, "records": records or []}

    def load(self):
        return {
            "version": self.data.get("version", 1),
            "records": list(self.data.get("records", [])),
        }

    def save(self, data):
        self.data = data


def _gateway(records):
    return TypingHistoryGateway(
        InMemoryTypingHistoryStore(records),
        today_provider=lambda: date(2026, 7, 9),
    )


class TestPhase84Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(315)
        assert "平均有效速度" in part1
        assert "avgEffectiveSpeed" in part1
        assert "Phase 84-part1" in part1
        closure = _read_adr(316)
        assert "完成" in closure
        assert "平均有效速度" in closure
        assert "avgEffectiveSpeed" in closure
        assert "Phase 84" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "二十四指标" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 84-part1 测试文件必须仍在"

    def test_architecture_declares_phase84_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 84 已收口完成" in arch
        assert "ADR-316" in arch


class TestAvgEffectiveSpeedMeanSemantics:
    def test_four_granularities_carry_26_key_set(self) -> None:
        gateway = _gateway(DISCRIMINATION_RECORDS)
        for period, expected_len in (
            ("hour", 24),
            ("day", 30),
            ("week", 12),
            ("month", 12),
        ):
            trend = gateway.get_trend(period)
            assert len(trend) == expected_len
            assert all(set(item) == TREND_KEY_SET for item in trend)

    def test_discrimination_two_days_36_7_vs_23_3(self) -> None:
        trend = _gateway(DISCRIMINATION_RECORDS).get_trend("day")
        assert trend[-2]["chars"] == trend[-1]["chars"] == 300
        assert trend[-2]["accuracy"] == trend[-1]["accuracy"] == 50.0
        assert trend[-2]["speed"] == trend[-1]["speed"] == 73.3
        assert trend[-2]["maxSpeed"] == trend[-1]["maxSpeed"] == 100.0
        assert trend[-2]["keyStrokes"] == trend[-1]["keyStrokes"] == 30
        assert trend[-2]["corrections"] == trend[-1]["corrections"] == 21
        assert trend[-2]["backspaces"] == trend[-1]["backspaces"] == 15
        assert trend[-2]["biaoDings"] == trend[-1]["biaoDings"] == 36
        assert trend[-2]["avgCodeLength"] == trend[-1]["avgCodeLength"] == 2.0
        assert trend[-2]["avgWordTypingRate"] == trend[-1]["avgWordTypingRate"] == 50.0
        assert trend[-2]["peakCodeLength"] == trend[-1]["peakCodeLength"] == 1.5
        assert trend[-2]["avgPeakCodeLength"] == trend[-1]["avgPeakCodeLength"] == 1.67
        assert trend[-2]["peakSpeed"] == trend[-1]["peakSpeed"] == 120.0
        assert trend[-2]["peakKeyStroke"] == trend[-1]["peakKeyStroke"] == 12.0
        assert trend[-2]["avgPeakKeyStroke"] == trend[-1]["avgPeakKeyStroke"] == 12.0
        assert trend[-2]["avgKeyStroke"] == trend[-1]["avgKeyStroke"] == 10.0
        assert trend[-2]["avgAccuracy"] == trend[-1]["avgAccuracy"] == 50.0
        assert trend[-2]["sessions"] == trend[-1]["sessions"] == 3
        assert trend[-2]["avgEffectiveSpeed"] == 36.7
        assert trend[-1]["avgEffectiveSpeed"] == 23.3
        assert isinstance(trend[-1]["avgEffectiveSpeed"], float)

    def test_not_period_speed_times_period_accuracy(self) -> None:
        trend = _gateway(DISCRIMINATION_RECORDS).get_trend("day")
        # 第二天周期速度 × 周期正确率 / 100 = 73.3 × 50.0 / 100 = 36.65，
        # 是均值的乘积，不是各场乘积的均值 23.3。
        assert trend[-1]["speed"] * trend[-1]["accuracy"] / 100 == 36.65
        assert trend[-1]["avgEffectiveSpeed"] != (
            trend[-1]["speed"] * trend[-1]["accuracy"] / 100
        )
        assert trend[-2]["avgEffectiveSpeed"] != (
            trend[-2]["speed"] * trend[-2]["accuracy"] / 100
        )

    def test_zero_when_no_records(self) -> None:
        trend = _gateway([]).get_trend("day")
        assert all(item["avgEffectiveSpeed"] == 0.0 for item in trend)
        assert all(item["chars"] == 0 for item in trend)

    def test_guards_missing_illegal_negative_zero_char_and_dirty(self) -> None:
        # speed 缺失 / 非法 / 负值不计入（与速度同款守卫）；
        # 字数为 0 的场不计入（无字场正确率无定义，与平均正确率同款守卫）；
        # 均值取整 1 位小数；0.0 计入均值——speed 为 0 的场有效速度记 0.0
        # 是派生值本身（与速度同款，见 ADR-259）；脏数据 wrongNum 大于
        # charNum 时正确字数钳制为 0，有效速度为 0.0 且计入均值。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-07 10:00:00",
                    "charNum": 10,
                    "wrongNum": 0,
                    "speed": -1.0,
                },
                {
                    "date": "2026-07-07 11:00:00",
                    "charNum": 10,
                    "wrongNum": 0,
                    "speed": "bad",
                },
                {
                    "date": "2026-07-07 12:00:00",
                    "charNum": 10,
                    "wrongNum": 0,
                    "speed": 0.0,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "wrongNum": 0,
                    "speed": 8.04,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 10,
                    "wrongNum": 0,
                    "speed": 8.06,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 10,
                    "wrongNum": 20,
                    "speed": 10.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "wrongNum": 0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-3]["avgEffectiveSpeed"] == 0.0
        assert trend[-2]["avgEffectiveSpeed"] == 5.4
        assert trend[-1]["avgEffectiveSpeed"] == 0.0

    def test_avg_effective_speed_never_exceeds_speed(self) -> None:
        gateway = _gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 0,
                    "keyStroke": 10.0,
                    "codeLength": 2.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 100,
                    "keyStroke": 10.0,
                    "codeLength": 2.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyStroke": 10.0,
                    "codeLength": 2.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyStroke": 10.0,
                    "codeLength": 2.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["speed"] == trend[-1]["speed"] == 60.0
        assert trend[-2]["avgAccuracy"] == trend[-1]["avgAccuracy"] == 50.0
        assert trend[-2]["avgEffectiveSpeed"] == 30.0
        assert trend[-1]["avgEffectiveSpeed"] == 30.0
        assert trend[-2]["avgEffectiveSpeed"] <= trend[-2]["speed"]
        assert trend[-1]["avgEffectiveSpeed"] <= trend[-1]["speed"]

    def test_mean_helper_empty_is_zero_and_rounds_to_one_decimal(self) -> None:
        assert TypingHistoryGateway._mean_effective_speed([]) == 0.0
        assert TypingHistoryGateway._mean_effective_speed([100.0, 0.0, 10.0]) == 36.7
        assert TypingHistoryGateway._mean_effective_speed([20.0, 0.0, 50.0]) == 23.3

    def test_effective_speed_persisted_to_history_since_phase115(self) -> None:
        # Phase 115-part1 演进：历史记录自本轮起落库 effectiveSpeed
        # （注册表 history_key 由 None 改为 "effectiveSpeed"，见
        # ADR-377）；趋势平均 / 峰值有效速度仍由 speed 与 charNum /
        # wrongNum 派生、不读落库值（旧记录兼容），本断言只锁落库事实。
        metric = next(m for m in METRICS if m.slice_key == "effectiveSpeed")
        assert metric.history_key == "effectiveSpeed"
        assert metric.label == "有效速度"
        assert metric.unit == "字/分"
        record = build_history_record(
            MetricContext(
                stat=SessionStat(time=60.0, char_count=100, wrong_char_count=50),
            ),
            date="2026-07-09 10:00:00",
        )
        assert record["effectiveSpeed"] == 50.0
        assert record["speed"] == 100.0

    def test_session_stat_effective_speed_formula(self) -> None:
        # 单场有效速度 = speed × (accuracy / 100)：100 字 / 60 秒、错 50 字
        # → 速度 100.0、正确率 50.0、有效速度 50.0。
        stat = SessionStat(time=60.0, char_count=100, wrong_char_count=50)
        assert stat.speed == 100.0
        assert stat.accuracy == 50.0
        assert stat.effectiveSpeed == 50.0
        full = SessionStat(time=60.0, char_count=100, wrong_char_count=0)
        assert full.effectiveSpeed == 100.0
        assert full.effectiveSpeed == full.speed
        all_wrong = SessionStat(time=60.0, char_count=100, wrong_char_count=100)
        assert all_wrong.effectiveSpeed == 0.0


class TestTrendChartAvgEffectiveSpeedMetricGate:
    def test_metric_selector_has_forty_nine_items_in_order(self) -> None:
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        assert "currentIndex: 0" in code
        positions = [
            code.index(f'SegmentedItem {{ text: qsTr("{label}") }}')
            for label in GROUP_ORDER_LABELS
        ]
        assert positions == sorted(positions), (
            "ADR-468：指标条已按统计口径分组，文件内文案顺序须为组顺序"
            "（总量 / 速率 / 平均 / 峰值 / 平均峰值）；扁平顺序由 "
            "metricGroupFlatIndices 还原，见 test_adr468_trend_metric_grouping.py"
        )
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code

    def test_avg_effective_speed_axis_max_and_label_format(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxAvgEffectiveSpeed" in code
        assert "Number(displayData[i].avgEffectiveSpeed)" in code
        # 平均有效速度轴上限走自己的 max(10, ceil(max × 1.15))，
        # 与速度同款轴底 10、速率量纲无 100 上限；为末位 else 分支，
        # 不另设 metricIndex === 23 显式分支。
        assert "Math.max(10, Math.ceil(maxAvgEffectiveSpeed * 1.15))" in code
        assert (
            "                : metricIndex === 22\n"
            "                ? Math.max(10, Math.ceil(maxAvgKeyStroke * 1.15))\n"
            "                : metricIndex === 23\n"
            "                ? Math.max(10, Math.ceil(maxAvgEffectiveSpeed * 1.15))\n"
            "                : metricIndex === 24\n"
            "                ? Math.max(10, Math.ceil(maxPeakEffectiveSpeed * 1.15))\n"
            "                : metricIndex === 25\n"
            "                ? Math.min(100, Math.max(5, Math.ceil(maxPeakAccuracy * 1.15)))\n"
            "                : metricIndex === 26\n"
            "                ? Math.min(100, Math.max(5, Math.ceil(maxPeakWordTypingRate * 1.15)))\n"
            "                : metricIndex === 27\n"
            "                ? Math.min(100, Math.max(5, Math.ceil(maxPeakKeyAccuracy * 1.15)))\n"
            "                : metricIndex === 28\n"
            "                ? Math.max(5, Math.ceil(maxAvgErrorChars * 1.15))\n"
            "                : metricIndex === 29\n"
            "                ? Math.max(5, Math.ceil(maxPeakErrorChars * 1.15))\n"
            "                : metricIndex === 30\n"
            "                ? Math.max(5, Math.ceil(maxAvgCorrections * 1.15))\n"
            "                : metricIndex === 31\n"
            "                ? Math.max(5, Math.ceil(maxPeakCorrections * 1.15))\n"
            "                : metricIndex === 32\n"
            "                ? Math.max(5, Math.ceil(maxAvgBackspaces * 1.15))\n"
            "                : metricIndex === 33\n"
            "                ? Math.max(5, Math.ceil(maxPeakBackspaces * 1.15))\n"
            "                : metricIndex === 34\n"
            "                ? Math.max(5, Math.ceil(maxAvgBiaoDings * 1.15))\n"
            "                : metricIndex === 35\n"
            "                ? Math.max(5, Math.ceil(maxPeakBiaoDings * 1.15))\n"
            "                : metricIndex === 36\n"
            "                ? Math.max(5, Math.ceil(maxAvgTime * 1.15))\n"
            "                : metricIndex === 37\n"
            "                ? Math.max(5, Math.ceil(maxPeakTime * 1.15))\n"
            "                : metricIndex === 38\n"
            "                ? Math.max(5, Math.ceil(maxAvgChars * 1.15))\n"
            "                : metricIndex === 39\n"
            "                ? Math.max(5, Math.ceil(maxPeakChars * 1.15))\n"
            "                : metricIndex === 40\n"
            "                ? Math.max(5, Math.ceil(maxAvgCorrectChars * 1.15))\n"
            "                : metricIndex === 41\n"
            "                ? Math.max(5, Math.ceil(maxPeakCorrectChars * 1.15))\n"
            "                : metricIndex === 42\n"
            "                ? Math.max(5, Math.ceil(maxAvgKeyStrokeCount * 1.15))\n"
            "                : metricIndex === 43\n"
            "                ? Math.max(5, Math.ceil(maxPeakKeyStrokeCount * 1.15))\n"
            "                : metricIndex === 44\n"
            "                ? Math.max(5, Math.ceil(maxTotalKeyStrokeCount * 1.15))\n"
            "                : metricIndex === 45\n"
            "                ? Math.max(5, Math.ceil(maxAvgSlowestCharTime * 1.15))\n"
            "                : metricIndex === 46\n"
            "                ? Math.max(5, Math.ceil(maxAvgLongestCorrectStreak * 1.15))\n"
            "                : metricIndex === 47\n"
            "                ? Math.max(5, Math.ceil(maxAvgLongestWrongStreak * 1.15))\n"
            "                : Math.max(5, Math.ceil(maxPeakLongestCorrectStreak * 1.15))"
            in code
        )
        # 平均有效速度刻度为一位小数 "%.1f"：metricIndex === 23 走 "%.1f" 分支；峰值有效速度刻度为一位小数 "%.1f"：metricIndex === 24 走 "%.1f" 分支；
        # 平均击键仍为 metricIndex === 22、平均峰值击键仍为 21、峰值击键仍为
        # 20、平均打词率仍为 17 走一位小数；平均峰值码长仍为 19、峰值码长仍为
        # 18、平均码长仍为 16 走两位小数 "%.2f"；计数指标仍为整数 "%d"。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code

    def test_avg_effective_speed_bar_label_and_values(self) -> None:
        code = _code(_read(TREND))
        # 柱标签：平均击键为 metricIndex === 22 显式分支、末位 else 为
        # 平均有效速度。
        assert (
            "                            : trendChart.metricIndex === 22\n"
            '                            ? qsTr("平均击键")\n'
            "                            : trendChart.metricIndex === 23\n"
            '                            ? qsTr("平均有效速度")\n'
            "                            : trendChart.metricIndex === 24\n"
            '                            ? qsTr("峰值有效速度")\n'
            "                            : trendChart.metricIndex === 25\n"
            '                            ? qsTr("峰值正确率")\n'
            "                            : trendChart.metricIndex === 26\n"
            '                            ? qsTr("峰值打词率")\n'
            "                            : trendChart.metricIndex === 27\n"
            '                            ? qsTr("峰值键准")\n'
            "                            : trendChart.metricIndex === 28\n"
            '                            ? qsTr("平均错字")\n'
            "                            : trendChart.metricIndex === 29\n"
            '                            ? qsTr("峰值错字")\n'
            "                            : trendChart.metricIndex === 30\n"
            '                            ? qsTr("平均修正")\n'
            "                            : trendChart.metricIndex === 31\n"
            '                            ? qsTr("峰值修正")\n'
            "                            : trendChart.metricIndex === 32\n"
            '                            ? qsTr("平均退格")\n'
            "                            : trendChart.metricIndex === 33\n"
            '                            ? qsTr("峰值退格")\n'
            "                            : trendChart.metricIndex === 34\n"
            '                            ? qsTr("平均标顶")\n'
            "                            : trendChart.metricIndex === 35\n"
            '                            ? qsTr("峰值标顶")\n'
            "                            : trendChart.metricIndex === 36\n"
            '                            ? qsTr("平均耗时")\n'
            "                            : trendChart.metricIndex === 37\n"
            '                            ? qsTr("峰值耗时")\n'
            "                            : trendChart.metricIndex === 38\n"
            '                            ? qsTr("平均字数")\n'
            "                            : trendChart.metricIndex === 39\n"
            '                            ? qsTr("峰值字数")\n'
            "                            : trendChart.metricIndex === 40\n"
            '                            ? qsTr("平均正确字数")\n'
            "                            : trendChart.metricIndex === 41\n"
            '                            ? qsTr("峰值正确字数")\n'
            "                            : trendChart.metricIndex === 42\n"
            '                            ? qsTr("平均击键总数")\n'
            "                            : trendChart.metricIndex === 43\n"
            '                            ? qsTr("峰值击键总数")\n'
            "                            : trendChart.metricIndex === 44\n"
            '                            ? qsTr("总击键总数")\n'
            "                            : trendChart.metricIndex === 45\n"
            '                            ? qsTr("平均最慢字耗时")\n'
            "                            : trendChart.metricIndex === 46\n"
            '                            ? qsTr("平均最长连对")\n'
            "                            : trendChart.metricIndex === 47\n"
            '                            ? qsTr("平均最长连错")\n'
            '                            : qsTr("峰值最长连对")' in code
        )
        # 绘图值：平均有效速度读逐周期 avgEffectiveSpeed 原值，缺失以 0 兜底，
        # 且在平均击键绘图值之后。
        assert (
            "values.push(item && item.avgEffectiveSpeed ? Number(item.avgEffectiveSpeed) : 0)"
            in code
        )
        assert code.index(
            "values.push(item && item.avgKeyStroke ? Number(item.avgKeyStroke) : 0)"
        ) < code.index(
            "values.push(item && item.avgEffectiveSpeed ? Number(item.avgEffectiveSpeed) : 0)"
        )
        # 平均有效速度系列用主色（速率量纲，不另设专色），错误字仍用警示色，
        # 正确字仍用成功色。
        assert "systemSuccessColor" in code
        assert "systemCriticalColor" in code

    def test_other_forty_eight_branches_unchanged(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxChars" in code
        assert "Math.ceil(maxChars * 1.15)" in code
        assert "property real maxTimeSeconds" in code
        assert "Math.ceil(maxTimeSeconds * 1.15)" in code
        assert "property real maxErrorChars" in code
        assert "Math.max(5, Math.ceil(maxErrorChars * 1.15))" in code
        assert "property real maxCorrectChars" in code
        assert "Math.max(5, Math.ceil(maxCorrectChars * 1.15))" in code
        assert "property real maxAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxAccuracy * 1.15)))" in code
        assert "property real maxSpeed" in code
        assert "Math.max(10, Math.ceil(maxSpeed * 1.15))" in code
        assert "property real maxSessions" in code
        assert "Math.max(5, Math.ceil(maxSessions * 1.15))" in code
        assert "property real maxMaxSpeed" in code
        assert "Math.max(10, Math.ceil(maxMaxSpeed * 1.15))" in code
        assert "property real maxKeyAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxKeyAccuracy * 1.15)))" in code
        assert "property real maxPeakSpeed" in code
        assert "Math.max(10, Math.ceil(maxPeakSpeed * 1.15))" in code
        assert "property real maxAvgPeakSpeed" in code
        assert "Math.max(10, Math.ceil(maxAvgPeakSpeed * 1.15))" in code
        assert "property real maxAvgAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxAvgAccuracy * 1.15)))" in code
        assert "property real maxKeyStrokes" in code
        assert "Math.max(5, Math.ceil(maxKeyStrokes * 1.15))" in code
        assert "property real maxCorrections" in code
        assert "Math.max(5, Math.ceil(maxCorrections * 1.15))" in code
        assert "property real maxBackspaces" in code
        assert "Math.max(5, Math.ceil(maxBackspaces * 1.15))" in code
        assert "property real maxBiaoDings" in code
        assert "Math.max(5, Math.ceil(maxBiaoDings * 1.15))" in code
        assert "property real maxAvgCodeLength" in code
        assert "Math.max(5, Math.ceil(maxAvgCodeLength * 1.15))" in code
        assert "property real maxAvgWordTypingRate" in code
        assert (
            "Math.min(100, Math.max(5, Math.ceil(maxAvgWordTypingRate * 1.15)))" in code
        )
        assert "property real maxPeakCodeLength" in code
        assert "Math.max(5, Math.ceil(maxPeakCodeLength * 1.15))" in code
        assert "property real maxAvgPeakCodeLength" in code
        assert "Math.max(5, Math.ceil(maxAvgPeakCodeLength * 1.15))" in code
        assert "property real maxPeakKeyStroke" in code
        assert "Math.max(10, Math.ceil(maxPeakKeyStroke * 1.15))" in code
        assert "property real maxAvgPeakKeyStroke" in code
        assert "Math.max(10, Math.ceil(maxAvgPeakKeyStroke * 1.15))" in code
        assert "property real maxAvgKeyStroke" in code
        assert "Math.max(10, Math.ceil(maxAvgKeyStroke * 1.15))" in code
        assert "property real maxAvgEffectiveSpeed" in code
        assert "Math.max(10, Math.ceil(maxAvgEffectiveSpeed * 1.15))" in code
        assert "property real maxPeakEffectiveSpeed" in code
        assert "Math.max(10, Math.ceil(maxPeakEffectiveSpeed * 1.15))" in code
        assert "property real maxPeakAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxPeakAccuracy * 1.15)))" in code
        assert "property real maxPeakWordTypingRate" in code
        assert (
            "Math.min(100, Math.max(5, Math.ceil(maxPeakWordTypingRate * 1.15)))"
            in code
        )
        assert "id: trendRangeSelector" in code
        assert "currentIndex: 1" in code
        assert '["hour", "day", "week", "month"][currentIndex]' in code
        assert "appBridge.setTrendRange(range)" in code
        assert "function formatAxisLabel(item, index)" in code
        assert "displayData.length > 30 ? 0.45 : 0.72" in code
        assert "暂无趋势数据" in code

    def test_get_trend_docstring_lists_avg_effective_speed(self) -> None:
        gateway_source = _read(GATEWAY)
        assert "平均有效速度" in gateway_source
        assert "平均击键" in gateway_source
        # 网关各粒度 effective_speeds 列表收集，不复用速度或正确率的收集列表。
        assert "effective_speeds" in gateway_source
        assert "daily_effective_speeds" in gateway_source
        assert "hourly_effective_speeds" in gateway_source
        assert "weekly_effective_speeds" in gateway_source
        assert "monthly_effective_speeds" in gateway_source


class TestTrendSnapshotChain:
    def test_trend_still_fed_from_snapshot_not_bridge(self) -> None:
        code = _code(_read(TREND))
        assert "property var typingHistoryDailyTrend: []" in code
        assert "appBridge.typingHistoryDailyTrend" not in code
        assert (
            "typingHistoryDailyTrend: profileSnapshot.typingHistoryDailyTrend"
            in _code(_read(PAGE))
        )
        bridge = _read(BRIDGE)
        assert "def typingHistoryDailyTrend" in bridge
        assert "period = self._trend_period" in bridge
        assert "get_trend(period)" in bridge


class TestNeighbouringSurfacesUntouched:
    def test_score_text_peak_combo_unchanged(self) -> None:
        # 成绩文本不走趋势指标：ScoreDTO 的峰值组合项仍为硬编码
        # “峰值 speed/keyStroke/codeLength”，本轮不给成绩文本加
        # 平均有效速度项。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("peak", "峰值")' in code
        assert "平均有效速度" not in code

    def test_stats_cards_twelve_cards_unchanged(self) -> None:
        code = _code(_read(CARDS))
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为今日字数 / 总字数 / 平均速度 / 最高速度 / "
            "平均键准 / 总场次 / 总耗时 / 总错误字数 / 总正确字数 / "
            "最高峰值速度 / 平均正确率 / 平均峰值速度，平均峰值速度末位"
        )
        assert "columns: width >= 760 ? 3 : 2" in code
        assert "typingHistoryMaxPeakSpeed.toFixed(1)" in code
        assert "typingHistoryAverageAccuracy.toFixed(1)" in code
        assert "typingHistoryAveragePeakSpeed.toFixed(1)" in code

    def test_recent_results_ten_columns_unchanged(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        assert (
            code.index("id: hDate")
            < code.index("id: hSeg")
            < code.index("id: hSpeed")
            < code.index("id: hAcc")
            < code.index("id: hChars")
            < code.index("id: hTime")
            < code.index("id: hErr")
            < code.index("id: hCorrect")
            < code.index("id: hPeak")
            < code.index("id: hAccuracy")
        )
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code

    def test_settings_daily_trend_untouched(self) -> None:
        # 设置页按日趋势只走 build_daily_totals 各分图：本轮只补个人中心
        # 趋势图，设置页按日趋势一行不动，avgEffectiveSpeed 不进该载体。
        assert "avgEffectiveSpeed" not in _read(DAILY_REPORT)

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code
