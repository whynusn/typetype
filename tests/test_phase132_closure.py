"""Phase 132 完成宣告收口门禁（见 ADR-412）。

审计 Phase 132 的既定范围是否全部落地：part1（ADR-411：个人中心趋势图
平均最长连错系列——网关趋势四粒度逐周期新增 avgLongestWrongStreak：周期内
各场 longestWrongStreak 原值的均值，取整 1 位小数；无有效场的周期 0.0；
不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
timeSeconds——timeSeconds 是各场 time 原值的和（见 ADR-251），
平均最长连错是周期内各场最长连错的平均水平；与平均耗时同款均值口径，见 ADR-341；
与平均击键总数同款均值口径，见 ADR-353；与平均最长连对同款均值口径，见 ADR-409；
也不是总量——总量是各场最长连错原值的和（本轮鉴别例锁定：
一天三场 longestWrongStreak 36、0、0，均值 12.0、不等于总量 36.0；一天三场 6、6、6，均值 6.0、不等于总量 18.0）；
也不是平均最长连对本身——平均最长连对是周期内各场 longestCorrectStreak 原值的均值（字，见 ADR-409），
平均最长连错是周期内各场 longestWrongStreak 原值的均值（字）；缺失 / 非法 / 负值由 _safe_int 钳制为 0
计入均值，与平均正确字数的守卫同款（见 ADR-257）；
0 计入均值——longestWrongStreak 记 0 是落库值本身（全对场）与旧记录缺失的归一值，与 _mean_time 同款，见 ADR-341；
旧记录（Phase 128 前落库）无此键，归一为 0 计入均值，会拉低新旧记录混合周期的均值，见 ADR-411；
新增各粒度 longest_wrong_streaks 收集与 _mean_longest_wrong_streak 辅助函数（置于 _mean_longest_correct_streak 之后，与 _mean_time 同口径，仅字段不同）；
均值 × 场次 = 单场最长连错之和（50.0 与 40.0）；
单场最长连错由历史记录直接落库的 longestWrongStreak 原值直读——Phase 128 已补数据缺口：
注册表“最长连错”指标 history_key 为 "longestWrongStreak"（slice_key 仍为 longest_wrong_streak），
_normalize_record 以 _safe_int 归一，见 ADR-403；
趋势项键集恰五十一项；
ProfileTrendChart 指标切换补第四十八项“平均最长连错”（轴上限
max(5, ceil(max × 1.15))、刻度一位小数、柱色主色）；范围切换与横轴标签
与无数据占位均不动；Bridge / 快照 / 页面零改动；get_trend docstring
顺手补全平均最长连错一项。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 132 完成：门禁覆盖 ADR-411/412 各一篇、网关四粒度
五十一键与平均最长连错均值口径（含鉴别例 25.0 vs 20.0、非总耗时、
非平均耗时、非平均击键、非平均修正次数、非平均最慢字耗时、非平均最长连对、非总量、守卫与 0 场拉低均值、
均值 = 单场最长连错之和 / 场次、单场钳制均值 20.0（≠ 未钳制均值 17.5）的区分、
新增 _mean_longest_wrong_streak 调用点为五处、新增 longest_wrong_streaks 收集与 _safe_int longestWrongStreak 守卫四处、_safe_time_seconds slowestCharTime 调用点仍为四处、_safe_int keyStrokeCount 调用点仍为四处、_safe_int charNum 调用点仍为十七处、
wrongNum 守卫仍为十七处、backspaceCount 与 correctionCount 守卫仍为四处、
Phase 128 两处“趋势不读最长连错”断言已翻转为读均值断言（1/2 字，均值 1.5））、
单场最长连错落库历史记录与分片快照（注册表 history_key 为 longestWrongStreak、slice_key 为
longest_wrong_streak，build_history_record 含 longestWrongStreak、build_slice_stats 含
longest_wrong_streak——逐周期 avgLongestWrongStreak 只进趋势图，不进快照与明细载体，单场最长连错本身进分片快照与历史记录）、趋势图四十九指标顺序与平均最长连错轴上限 /
刻度 / 柱标签 / 绘图值、其余四十八指标原样不动、快照下发链路与
统计卡片十二卡与最近成绩表三十四列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 127 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：metrics.py 注册表“最长连错”指标的 history_key 在 Phase 128 已由 None 改为 longestWrongStreak、slice_key
仍为 longest_wrong_streak，注册表 label
“最长连错”不动——单场最长连错不是新口径，Phase 128 只补落库缺口，本收口只断言落库口径不变；注册项 unit
为 "字"、history_precision 为 None（计数原样输出，见 ADR-403）。

编号说明：Phase 132 的 ADR 是连续的——411（part1），本收口为 412。
"""

import re
from datetime import date
from pathlib import Path

import pytest

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.domain.metrics import (
    METRICS,
    MetricContext,
    PeakValues,
    build_history_record,
    build_slice_stats,
)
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
PART1_TEST = (
    REPO_ROOT / "tests/test_phase132_part1_profile_trend_avg_longest_wrong_streak.py"
)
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
    "avgCorrections",
    "peakCorrections",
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
}

# Phase 132-part1 鉴别例（见 ADR-411）：两天字数同为 200、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、
# 最高速度同为 100.0、总错误字数同为 100、平均码长同为 2.00、平均打词率同为 50.0、峰值码长（最小值）同为 1.50、平均峰值码长同为
# 1.50、峰值速度同为 120.0、平均峰值速度同为 120.0、峰值击键同为 12.0、平均峰值击键同为 12.0、平均击键同为
# 10.0、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为 50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0、平均击键总数同为 150.0、峰值击键总数同为 200.0、总击键总数同为 300、平均最慢字耗时同为 1.2、平均最长连对同为 1.0，一天两场单场最长连错为
# 38 与 12 字、一天两场单场最长连错均为 20 字——chars、avgCorrectChars、peakCorrectChars、avgTime、peakTime、accuracy、speed、maxSpeed、errorChars、correctChars、
# avgCodeLength、avgWordTypingRate、peakCodeLength、avgPeakCodeLength、peakSpeed、avgPeakSpeed、peakKeyStroke、avgPeakKeyStroke、avgKeyStroke、avgAccuracy、avgEffectiveSpeed、peakEffectiveSpeed、peakWordTypingRate、keyAccuracy、avgCorrections、peakCorrections、avgBackspaces、peakBackspaces、avgBiaoDings、peakBiaoDings、avgErrorChars、peakErrorChars、avgChars、peakChars、peakAccuracy、peakKeyAccuracy、avgKeyStrokeCount、peakKeyStrokeCount、totalKeyStrokeCount、avgSlowestCharTime、avgLongestCorrectStreak
# 四十七柱同高，avgLongestWrongStreak 25.0 与 20.0 不再同高；
# 周期取各场 longestWrongStreak 原值的均值（不是总耗时——两天总耗时同为 160.0，平均最长连错 25.0 与 20.0 不同；不是平均耗时——两天平均耗时同为 80.0；不是平均击键——两天平均击键同为 10.0；不是总击键总数——两天总击键总数同为 300；不是平均最慢字耗时——两天平均最慢字耗时同为 1.2；不是平均最长连对——两天平均最长连对同为 1.0）。
# 注：两天场次相同（2 与 2），故总击键数（20 与 20）、总修正次数（14 与 14）、
# 总退格次数（14 与 14）、总标顶次数（14 与 14）与总耗时（160.0 与 160.0）随之相同。
DISCRIMINATION_RECORDS = [
    {
        "date": "2026-07-08 10:00:00",
        "charNum": 100,
        "time": 80.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 80.0,
        "keyStroke": 10.0,
        "keyStrokeCount": 200,
        "slowestCharTime": 1.2,
        "longestCorrectStreak": 1,
        "longestWrongStreak": 38,
        "correctionCount": 7,
        "backspaceCount": 7,
        "biaoDingCount": 7,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 1.5,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-08 11:00:00",
        "charNum": 100,
        "time": 80.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 80.0,
        "keyStroke": 10.0,
        "keyStrokeCount": 100,
        "slowestCharTime": 1.2,
        "longestCorrectStreak": 1,
        "longestWrongStreak": 12,
        "correctionCount": 7,
        "backspaceCount": 7,
        "biaoDingCount": 7,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 1.5,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-09 10:00:00",
        "charNum": 100,
        "time": 80.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 80.0,
        "keyStroke": 10.0,
        "keyStrokeCount": 200,
        "slowestCharTime": 1.2,
        "longestCorrectStreak": 1,
        "longestWrongStreak": 20,
        "correctionCount": 7,
        "backspaceCount": 7,
        "biaoDingCount": 7,
        "codeLength": 2.0,
        "wordTypingRate": 50.0,
        "peakCodeLength": 1.5,
        "peakSpeed": 120.0,
        "peakKeyStroke": 12.0,
    },
    {
        "date": "2026-07-09 11:00:00",
        "charNum": 100,
        "time": 80.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 80.0,
        "keyStroke": 10.0,
        "keyStrokeCount": 100,
        "slowestCharTime": 1.2,
        "longestCorrectStreak": 1,
        "longestWrongStreak": 20,
        "correctionCount": 7,
        "backspaceCount": 7,
        "biaoDingCount": 7,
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


class TestPhase132Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(411)
        assert "平均最长连错" in part1
        assert "avgLongestWrongStreak" in part1
        assert "Phase 132-part1" in part1
        closure = _read_adr(412)
        assert "完成" in closure
        assert "平均最长连错" in closure
        assert "avgLongestWrongStreak" in closure
        assert "Phase 132" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "四十八指标" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 132-part1 测试文件必须仍在"

    def test_architecture_declares_phase132_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 132 已收口完成" in arch
        assert "ADR-412" in arch


class TestAvgLongestWrongStreakMeanSemantics:
    def test_four_granularities_carry_51_key_set(self) -> None:
        assert len(TREND_KEY_SET) == 51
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

    def test_discrimination_two_days_25_0_vs_20_0(self) -> None:
        trend = _gateway(DISCRIMINATION_RECORDS).get_trend("day")
        assert trend[-2]["chars"] == trend[-1]["chars"] == 200
        assert trend[-2]["accuracy"] == trend[-1]["accuracy"] == 50.0
        assert trend[-2]["speed"] == trend[-1]["speed"] == 100.0
        assert trend[-2]["maxSpeed"] == trend[-1]["maxSpeed"] == 100.0
        assert trend[-2]["errorChars"] == trend[-1]["errorChars"] == 100
        assert trend[-2]["correctChars"] == trend[-1]["correctChars"] == 100
        assert trend[-2]["avgCodeLength"] == trend[-1]["avgCodeLength"] == 2.0
        assert trend[-2]["avgWordTypingRate"] == trend[-1]["avgWordTypingRate"] == 50.0
        assert trend[-2]["peakCodeLength"] == trend[-1]["peakCodeLength"] == 1.5
        assert trend[-2]["avgPeakCodeLength"] == trend[-1]["avgPeakCodeLength"] == 1.5
        assert trend[-2]["peakSpeed"] == trend[-1]["peakSpeed"] == 120.0
        assert trend[-2]["avgPeakSpeed"] == trend[-1]["avgPeakSpeed"] == 120.0
        assert trend[-2]["peakKeyStroke"] == trend[-1]["peakKeyStroke"] == 12.0
        assert trend[-2]["avgPeakKeyStroke"] == trend[-1]["avgPeakKeyStroke"] == 12.0
        assert trend[-2]["avgKeyStroke"] == trend[-1]["avgKeyStroke"] == 10.0
        assert trend[-2]["avgAccuracy"] == trend[-1]["avgAccuracy"] == 50.0
        assert trend[-2]["avgEffectiveSpeed"] == trend[-1]["avgEffectiveSpeed"] == 50.0
        assert (
            trend[-2]["peakWordTypingRate"] == trend[-1]["peakWordTypingRate"] == 50.0
        )
        assert trend[-2]["keyAccuracy"] == trend[-1]["keyAccuracy"] == 80.0
        assert trend[-2]["avgCorrections"] == trend[-1]["avgCorrections"] == 7.0
        assert trend[-2]["peakCorrections"] == trend[-1]["peakCorrections"] == 7.0
        assert trend[-2]["avgBackspaces"] == trend[-1]["avgBackspaces"] == 7.0
        assert trend[-2]["peakBackspaces"] == trend[-1]["peakBackspaces"] == 7.0
        assert trend[-2]["avgBiaoDings"] == trend[-1]["avgBiaoDings"] == 7.0
        assert trend[-2]["peakBiaoDings"] == trend[-1]["peakBiaoDings"] == 7.0
        assert trend[-2]["avgTime"] == trend[-1]["avgTime"] == 80.0
        assert trend[-2]["peakTime"] == trend[-1]["peakTime"] == 80.0
        assert trend[-2]["sessions"] == 2
        assert trend[-1]["sessions"] == 2
        assert trend[-2]["keyStrokes"] == 20
        assert trend[-1]["keyStrokes"] == 20
        assert trend[-2]["corrections"] == 14
        assert trend[-1]["corrections"] == 14
        assert trend[-2]["backspaces"] == 14
        assert trend[-1]["backspaces"] == 14
        assert trend[-2]["biaoDings"] == 14
        assert trend[-1]["biaoDings"] == 14
        assert trend[-2]["avgErrorChars"] == 50.0
        assert trend[-1]["avgErrorChars"] == 50.0
        assert trend[-2]["peakErrorChars"] == 50.0
        assert trend[-1]["peakErrorChars"] == 50.0
        assert trend[-2]["timeSeconds"] == 160.0
        assert trend[-1]["timeSeconds"] == 160.0
        assert trend[-2]["avgChars"] == 100.0
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-2]["peakChars"] == 100.0
        assert trend[-1]["peakChars"] == 100.0
        assert trend[-2]["avgCorrectChars"] == 50.0
        assert trend[-1]["avgCorrectChars"] == 50.0
        assert trend[-2]["peakCorrectChars"] == 50.0
        assert trend[-1]["peakCorrectChars"] == 50.0
        assert trend[-2]["peakAccuracy"] == 50.0
        assert trend[-1]["peakAccuracy"] == 50.0
        assert trend[-2]["peakKeyAccuracy"] == 80.0
        assert trend[-1]["peakKeyAccuracy"] == 80.0
        assert trend[-2]["peakEffectiveSpeed"] == 50.0
        assert trend[-1]["peakEffectiveSpeed"] == 50.0
        assert trend[-2]["avgKeyStrokeCount"] == 150.0
        assert trend[-1]["avgKeyStrokeCount"] == 150.0
        assert trend[-2]["peakKeyStrokeCount"] == 200.0
        assert trend[-1]["peakKeyStrokeCount"] == 200.0
        assert trend[-2]["totalKeyStrokeCount"] == 300.0
        assert trend[-1]["totalKeyStrokeCount"] == 300.0
        assert trend[-2]["avgSlowestCharTime"] == 1.2
        assert trend[-1]["avgSlowestCharTime"] == 1.2
        assert trend[-2]["avgLongestCorrectStreak"] == 1.0
        assert trend[-1]["avgLongestCorrectStreak"] == 1.0
        assert trend[-2]["avgLongestWrongStreak"] == 25.0
        assert trend[-1]["avgLongestWrongStreak"] == 20.0
        assert isinstance(trend[-1]["avgLongestWrongStreak"], float)
        # 不是总耗时：两天总耗时同为 160.0，平均最长连错 25.0 与 20.0 不同。
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["timeSeconds"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["timeSeconds"]
        # 不是平均耗时：两天平均耗时同为 80.0，平均最长连错 25.0 与 20.0 不同。
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgTime"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgTime"]
        # 不是平均击键：两天平均击键同为 10.0，平均最长连错 25.0 与 20.0 不同。
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgKeyStroke"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgKeyStroke"]
        # 不是平均修正次数：两天平均修正次数同为 7.0，平均最长连错 25.0 与 20.0 不同。
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgCorrections"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgCorrections"]
        # 不是平均最慢字耗时：两天平均最慢字耗时同为 1.2，平均最长连错 25.0 与 20.0 不同。
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgSlowestCharTime"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgSlowestCharTime"]
        # 不是平均最长连对：两天平均最长连对同为 1.0，平均最长连错 25.0 与 20.0 不同。
        assert (
            trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgLongestCorrectStreak"]
        )
        assert (
            trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgLongestCorrectStreak"]
        )
        # 均值 × 场次恒等于单场最长连错之和（38 + 12 = 50.0；20 + 20 = 40.0）。
        assert trend[-2]["avgLongestWrongStreak"] * trend[-2]["sessions"] == 50.0
        assert trend[-1]["avgLongestWrongStreak"] * trend[-1]["sessions"] == 40.0

    def test_avg_longest_wrong_streak_is_not_total(self) -> None:
        # 平均最长连错是各场 longestWrongStreak 原值的均值，不是单场最长连错之和，
        # 也不是总击键数、不是平均耗时、不是平均击键、不是平均修正次数：
        # 两天周期速度同为 60.0、总耗时同为 180.0、平均耗时同为 60.0，一天三场单场最长连错为 36、0、0、一天三场
        # 单场最长连错为 6、6、6，speed 与 timeSeconds 与 avgTime
        # 同高，avgLongestWrongStreak 12.0 与 6.0 不同——
        # 0 场拉低均值（第一天若无 36 场均值为 0.0，计入 36 场后为 12.0）；
        # 均值只取单场原值的平均。
        # 注：两天场次相同（3 与 3），总耗时与平均耗时随之相同（180.0 与 180.0、
        # 60.0 与 60.0），那是另一组总量与均值指标；本测试只断言平均最长连错
        # 与总量 / 总击键数 / 平均耗时 / 平均击键 / 平均修正次数的区分。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 300,
                    "longestWrongStreak": 36,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 3,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 0,
                    "longestWrongStreak": 0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 9,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 0,
                    "longestWrongStreak": 0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 0,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 50,
                    "longestWrongStreak": 6,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 3,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 50,
                    "longestWrongStreak": 6,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 9,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 100,
                    "time": 60,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "keyStrokeCount": 50,
                    "longestWrongStreak": 6,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 0,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakCodeLength": 1.5,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["speed"] == trend[-1]["speed"] == 60.0
        assert trend[-2]["timeSeconds"] == trend[-1]["timeSeconds"] == 180.0
        assert trend[-2]["biaoDings"] == trend[-1]["biaoDings"] == 12
        assert trend[-2]["avgBiaoDings"] == trend[-1]["avgBiaoDings"] == 4.0
        assert trend[-2]["peakBiaoDings"] == trend[-1]["peakBiaoDings"] == 9.0
        assert trend[-2]["avgTime"] == trend[-1]["avgTime"] == 60.0
        assert trend[-2]["chars"] == 300
        assert trend[-1]["chars"] == 300
        assert trend[-2]["correctChars"] == 150
        assert trend[-1]["correctChars"] == 150
        assert trend[-2]["avgErrorChars"] == 50.0
        assert trend[-1]["avgErrorChars"] == 50.0
        assert trend[-2]["avgChars"] == 100.0
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-2]["avgCorrectChars"] == 50.0
        assert trend[-1]["avgCorrectChars"] == 50.0
        assert trend[-2]["avgAccuracy"] == 50.0
        assert trend[-1]["avgAccuracy"] == 50.0
        assert trend[-2]["avgEffectiveSpeed"] == 30.0
        assert trend[-1]["avgEffectiveSpeed"] == 30.0
        assert trend[-2]["peakEffectiveSpeed"] == 30.0
        assert trend[-1]["peakEffectiveSpeed"] == 30.0
        assert trend[-2]["keyStrokes"] == 30
        assert trend[-1]["keyStrokes"] == 30
        assert trend[-2]["avgKeyStrokeCount"] == 100.0
        assert trend[-1]["avgKeyStrokeCount"] == 50.0
        assert trend[-2]["avgLongestWrongStreak"] == 12.0
        assert trend[-1]["avgLongestWrongStreak"] == 6.0
        assert trend[-2]["avgLongestCorrectStreak"] == 0.0
        assert trend[-1]["avgLongestCorrectStreak"] == 0.0
        assert trend[-2]["avgCorrections"] == trend[-1]["avgCorrections"] == 5.0
        assert trend[-2]["peakCorrections"] == trend[-1]["peakCorrections"] == 5.0
        # 不是单场最长连错之和（第一天均值 12.0、和 36.0；第二天均值 6.0、和 18.0）、不是总击键数
        # （两天总击键数同为 30，平均最长连错 12.0 与 6.0）、不是平均耗时
        # （两天平均最长连错 12.0 与 6.0、平均耗时 60.0）、不是平均击键
        # （两天平均最长连错 12.0 与 6.0、平均击键 10.0）、不是平均修正次数
        # （两天平均最长连错 12.0 与 6.0、平均修正次数 5.0）。
        assert trend[-2]["avgLongestWrongStreak"] != 36.0
        assert trend[-1]["avgLongestWrongStreak"] != 18.0
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["keyStrokes"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["keyStrokes"]
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgTime"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgTime"]
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgKeyStroke"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgKeyStroke"]
        assert trend[-2]["avgLongestWrongStreak"] != trend[-2]["avgCorrections"]
        assert trend[-1]["avgLongestWrongStreak"] != trend[-1]["avgCorrections"]
        # 均值 × 场次恒等于单场最长连错之和（36.0 与 18.0）。
        assert trend[-2]["avgLongestWrongStreak"] * trend[-2]["sessions"] == 36.0
        assert trend[-1]["avgLongestWrongStreak"] * trend[-1]["sessions"] == 18.0

    def test_zero_when_no_records(self) -> None:
        trend = _gateway([]).get_trend("day")
        assert all(item["avgLongestWrongStreak"] == 0.0 for item in trend)
        assert all(item["correctChars"] == 0 for item in trend)

    def test_guards_invalid_sessions_and_zero_lowers_mean(self) -> None:
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均
        # 正确字数的守卫同款，见 ADR-257；
        # 非法场对总量与均值均贡献 0；均值取整 1 位小数；无有效场的周期为 0.0；字数为 0 的场仍计入收集——
        # 0 场拉低均值（2026-07-07 两场 38 与 0，均值 19.0 而非 38.0），
        # 本测试锁定该差异（与峰值不同，峰值 0 场不影响最大值，见 ADR-351）。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-06 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": -1,
                },
                {
                    "date": "2026-07-06 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": "bad",
                },
                {
                    "date": "2026-07-06 12:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-07 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": 38,
                },
                {
                    "date": "2026-07-07 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": 0,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": 40,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": 40,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 11,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": 41,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 8,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": 8,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-4]["avgLongestWrongStreak"] == 0.0
        assert trend[-3]["avgLongestWrongStreak"] == 19.0
        assert trend[-2]["avgLongestWrongStreak"] == 40.3
        assert trend[-1]["avgLongestWrongStreak"] == 8.0
        # 对照：同一批记录的总字数为 30 / 20 / 31 / 8——
        # 非法场贡献 0、合法场相加（2026-07-06 全非法 longestWrongStreak 故均值 0.0，但字数仍为 30）；
        # 同一批记录的平均正确字数为 10.0 / 10.0 / 10.3 / 8.0——
        # 0 场拉低均值（19.0），与平均最长连错同款均值口径。
        assert trend[-4]["chars"] == 30
        assert trend[-4]["correctChars"] == 30
        assert trend[-3]["correctChars"] == 20
        assert trend[-2]["correctChars"] == 31
        assert trend[-1]["correctChars"] == 8
        assert trend[-3]["chars"] == 20
        assert trend[-2]["chars"] == 31
        assert trend[-1]["chars"] == 8
        assert trend[-4]["avgCorrectChars"] == 10.0
        assert trend[-3]["avgCorrectChars"] == 10.0
        assert trend[-2]["avgCorrectChars"] == 10.3
        assert trend[-1]["avgCorrectChars"] == 8.0
        # 均值 × 场次恒等于单场最长连错之和（0.0 / 38.0 / 121.0 / 8.0，取整后至多差 0.05 × 场次）。
        assert abs(trend[-3]["avgLongestWrongStreak"] * 2 - 38.0) < 0.2
        assert abs(trend[-2]["avgLongestWrongStreak"] * 3 - 121.0) < 0.2

    def test_avg_longest_wrong_streak_clamps_negative_to_zero(self) -> None:
        # 单场 longestWrongStreak 为负值时钳制为 0 计入均值（与平均正确字数
        # 同款守卫，见 ADR-257），不是负值：2026-07-09 两场 longestWrongStreak -5
        # 与 40，计入均值的两场为 0 与 40，均值 20.0；未钳制的原值均值
        # 为 17.5，本测试锁定钳制后的 20.0（与未钳制区分）。
        # 缺失 longestWrongStreak 视为 0（见非法场测试）。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": -5,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "longestWrongStreak": 40,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["avgLongestWrongStreak"] == 20.0
        assert isinstance(trend[-1]["avgLongestWrongStreak"], float)
        assert trend[-1]["chars"] == 20
        assert trend[-1]["correctChars"] == 20
        # 均值是钳制后原值的均值（(0 + 40) / 2 = 20.0），与未钳制均值 17.5 不同。
        assert trend[-1]["avgLongestWrongStreak"] != 17.5
        # 均值 × 场次恒等于钳制后单场最长连错之和（0 + 40 = 40.0）。
        assert trend[-1]["avgLongestWrongStreak"] * trend[-1]["sessions"] == 40.0

    def test_avg_bounds_mean_times_sessions_eq_sum(self) -> None:
        # 均值 × 场次 = 单场最长连错之和：单场周期里均值即该场原值，
        # 也等于总量；三场最长连错分别为 36、0、0，均值 12.0、总量 36.0；
        # 均值与总量不同（12.0 ≠ 36.0），单场周期均值与总量取等。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 60.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "longestWrongStreak": 36,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "time": 60.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "longestWrongStreak": 36,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 100,
                    "time": 60.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "longestWrongStreak": 0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 100,
                    "time": 60.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "longestWrongStreak": 0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["avgLongestWrongStreak"] == 36.0
        assert trend[-2]["sessions"] == 1
        assert trend[-2]["avgLongestWrongStreak"] * trend[-2]["sessions"] == 36.0
        assert trend[-1]["avgLongestWrongStreak"] == 12.0
        assert trend[-1]["sessions"] == 3
        assert trend[-1]["avgLongestWrongStreak"] * trend[-1]["sessions"] == 36.0
        # 均值与总量不同：三场周期均值 12.0、总量 36.0；单场周期均值与总量取等。
        assert trend[-1]["avgLongestWrongStreak"] != 36.0
        assert trend[-2]["avgLongestWrongStreak"] == 36.0

    def test_mean_helper_empty_is_zero_and_rounds_to_one_decimal(self) -> None:
        assert TypingHistoryGateway._mean_longest_wrong_streak([]) == 0.0
        assert TypingHistoryGateway._mean_longest_wrong_streak([38, 12]) == 25.0
        assert TypingHistoryGateway._mean_longest_wrong_streak([20, 20]) == 20.0
        assert TypingHistoryGateway._mean_longest_wrong_streak([36, 0, 0]) == 12.0
        assert TypingHistoryGateway._mean_longest_wrong_streak([6, 6, 6]) == 6.0
        assert TypingHistoryGateway._mean_longest_wrong_streak([40, 40, 41]) == 40.3

    def test_avg_longest_wrong_streak_uses_longest_wrong_streaks_and_safe_int_sites(
        self,
    ) -> None:
        # 平均最长连错新增各粒度 longest_wrong_streaks 收集列表（Phase 132 新增，
        # 各粒度一处收集），单场最长连错由历史记录 longestWrongStreak 原值直读，
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0；
        # _safe_int(r.get("longestWrongStreak")) 四处——四粒度各一处（收集）；
        # 新增 _mean_longest_wrong_streak 辅助函数（定义一处加四粒度调用四处，共五处，置于 _mean_longest_correct_streak 之后；
        # 四粒度出项均读 longest_wrong_streaks），_mean_longest_correct_streak 仍为
        # 五处（定义一处加四粒度调用四处），_mean_slowest_char_time 仍为
        # 五处（定义一处加四粒度调用四处），_total_key_stroke_count 仍为
        # 五处（定义一处加四粒度调用四处），_mean_key_stroke_count 仍为
        # 五处（定义一处加四粒度调用四处），_max_key_stroke_count 仍为
        # 五处（定义一处加四粒度调用四处），平均正确字数仍由 _mean_correct_chars 算出
        # （五处），峰值正确字数仍由 _max_correct_chars 算出
        # （五处），峰值字数仍由 _max_chars 算出
        # （五处），平均字数仍由 _mean_chars 算出
        # （五处），峰值耗时仍由 _max_time 算出
        # （五处），平均耗时仍由 _mean_time 算出（五处），峰值标顶次数仍由 _max_biao_dings 算出（五处），
        # 平均标顶次数仍由 _mean_biao_dings 算出（五处），_safe_time_seconds(r.get("time")) 守卫仍为八处，
        # backspaceCount 守卫仍为四处，correctionCount 守卫仍为四处，
        # 与 ADR-411 记述一致——平均最长连错不新增 backspaceCount /
        # correctionCount 收集，不新增 charNum / wrongNum 守卫调用点。
        gateway_source = _read(GATEWAY)
        assert gateway_source.count('self._safe_int(r.get("longestWrongStreak"))') == 4
        assert gateway_source.count("_mean_longest_wrong_streak(") == 5
        assert (
            gateway_source.count(
                '"avgLongestWrongStreak": self._mean_longest_wrong_streak('
            )
            == 4
        )
        assert (
            gateway_source.count('self._safe_int(r.get("longestCorrectStreak"))') == 4
        )
        assert gateway_source.count("_mean_longest_correct_streak(") == 5
        assert (
            gateway_source.count(
                '"avgLongestCorrectStreak": self._mean_longest_correct_streak('
            )
            == 4
        )
        assert gateway_source.count("_mean_slowest_char_time(") == 5
        assert (
            gateway_source.count('"avgSlowestCharTime": self._mean_slowest_char_time(')
            == 4
        )
        assert (
            gateway_source.count('self._safe_time_seconds(r.get("slowestCharTime"))')
            == 4
        )
        assert gateway_source.count("_total_key_stroke_count(") == 5
        assert (
            gateway_source.count('"totalKeyStrokeCount": self._total_key_stroke_count(')
            == 4
        )
        assert gateway_source.count("_mean_key_stroke_count(") == 5
        assert (
            gateway_source.count('"avgKeyStrokeCount": self._mean_key_stroke_count(')
            == 4
        )
        assert gateway_source.count("_max_key_stroke_count(") == 5
        assert (
            gateway_source.count('"peakKeyStrokeCount": self._max_key_stroke_count(')
            == 4
        )
        assert gateway_source.count('self._safe_int(r.get("keyStrokeCount"))') == 4
        assert gateway_source.count('self._safe_int(r.get("charNum"))') == 17
        assert gateway_source.count('self._safe_int(r.get("wrongNum"))') == 17
        assert gateway_source.count('self._safe_int(r.get("backspaceCount"))') == 4
        assert gateway_source.count('self._safe_int(r.get("correctionCount"))') == 4
        assert gateway_source.count('self._safe_time_seconds(r.get("time"))') == 8
        assert gateway_source.count("_max_time(") == 5
        assert gateway_source.count("_mean_time(") == 5
        assert gateway_source.count("_max_biao_dings(") == 5
        assert gateway_source.count("_mean_biao_dings(") == 5
        assert gateway_source.count("_max_backspaces(") == 5
        assert gateway_source.count("_mean_backspaces(") == 5
        assert gateway_source.count("_max_correct_chars(") == 5
        assert gateway_source.count('"peakCorrectChars": self._max_correct_chars(') == 4
        assert gateway_source.count("_mean_correct_chars(") == 5
        assert gateway_source.count('"avgCorrectChars": self._mean_correct_chars(') == 4
        assert gateway_source.count("_max_chars(") == 5
        assert gateway_source.count('"peakChars": self._max_chars(') == 4
        assert gateway_source.count("_mean_chars(") == 5
        assert gateway_source.count('"avgChars": self._mean_chars(') == 4
        assert "daily_longest_wrong_streaks" in gateway_source
        assert "hourly_longest_wrong_streaks" in gateway_source
        assert "weekly_longest_wrong_streaks" in gateway_source
        assert "monthly_longest_wrong_streaks" in gateway_source
        assert "daily_longest_correct_streaks" in gateway_source
        assert "hourly_longest_correct_streaks" in gateway_source
        assert "weekly_longest_correct_streaks" in gateway_source
        assert "monthly_longest_correct_streaks" in gateway_source
        assert "daily_slowest_char_times" in gateway_source
        assert "hourly_slowest_char_times" in gateway_source
        assert "weekly_slowest_char_times" in gateway_source
        assert "monthly_slowest_char_times" in gateway_source
        assert "daily_key_stroke_counts" in gateway_source
        assert "hourly_key_stroke_counts" in gateway_source
        assert "weekly_key_stroke_counts" in gateway_source
        assert "monthly_key_stroke_counts" in gateway_source
        assert "_mean_longest_wrong_streak" in gateway_source
        assert "_mean_longest_correct_streak" in gateway_source
        assert "_mean_slowest_char_time" in gateway_source
        assert "_total_key_stroke_count" in gateway_source
        assert "_mean_key_stroke_count" in gateway_source
        assert "_max_key_stroke_count" in gateway_source
        assert "_max_correct_chars" in gateway_source
        assert "_mean_correct_chars" in gateway_source
        assert "_max_chars" in gateway_source
        assert "_mean_chars" in gateway_source
        assert "_mean_time" in gateway_source
        assert "_max_time" in gateway_source
        assert "_max_biao_dings" in gateway_source
        assert "_mean_biao_dings" in gateway_source
        assert "_max_backspaces" in gateway_source
        assert "_mean_backspaces" in gateway_source
        assert gateway_source.index("def _mean_chars") < gateway_source.index(
            "def _max_chars"
        )
        assert gateway_source.index("def _max_chars") < gateway_source.index(
            "def _mean_correct_chars"
        )
        assert gateway_source.index("def _mean_correct_chars") < gateway_source.index(
            "def _max_correct_chars"
        )
        assert gateway_source.index("def _max_correct_chars") < gateway_source.index(
            "def _mean_key_stroke_count"
        )
        assert gateway_source.index(
            "def _mean_key_stroke_count"
        ) < gateway_source.index("def _max_key_stroke_count")
        assert gateway_source.index("def _max_key_stroke_count") < gateway_source.index(
            "def _total_key_stroke_count"
        )
        assert gateway_source.index(
            "def _total_key_stroke_count"
        ) < gateway_source.index("def _mean_slowest_char_time")
        assert gateway_source.index(
            "def _mean_slowest_char_time"
        ) < gateway_source.index("def _mean_longest_correct_streak")
        assert gateway_source.index(
            "def _mean_longest_correct_streak"
        ) < gateway_source.index("def _mean_longest_wrong_streak")

    def test_longest_wrong_streak_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场最长连错由历史记录直接落库的 longestWrongStreak 原值直读：
        # 注册表 history_key 为 longestWrongStreak，build_history_record 的
        # 键集里有 longestWrongStreak（注册表末位为 avgWrongStreak，
        # longestWrongStreak 为倒数第三键）；单场最长连错的 slice_key 为
        # longest_wrong_streak（与打词率列的 slice_key 为 None 不同，见 ADR-403），
        # 故 build_slice_stats 同样含 longest_wrong_streak（在 slowChars 之前）。
        # 注：最长连错注册项 label 为“最长连错”、unit 为 "字"、
        # history_precision 为 None（计数原样输出，见 ADR-403）；无逐周期平均 /
        # 峰值最长连错指标——逐周期 avgLongestWrongStreak 只进趋势图，不进
        # 快照与明细载体，单场最长连错本身进历史记录与分片快照；历史记录
        # 的 slowChars 明细由调用方随构建传入（默认 []），不由
        # stat.slow_chars 派生，最长连错单值才由 stat.longest_wrong_streak
        # 取值（见 metrics.py）。
        metric = next(m for m in METRICS if m.history_key == "longestWrongStreak")
        assert metric.slice_key == "longest_wrong_streak"
        assert metric.label == "最长连错"
        assert metric.unit == "字"
        assert metric.history_precision is None
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                key_stroke_count=300,
                backspace_count=7,
                correction_count=5,
                biao_ding_count=3,
                slow_chars=[("测", 1.5), ("试", 3.5)],
                longest_correct_streak=19,
                longest_wrong_streak=38,
            ),
            peaks=PeakValues(speed=70.0, key_stroke=6.2, code_length=1.8),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
        assert record["longestWrongStreak"] == 38
        assert record["longestCorrectStreak"] == 19
        assert record["slowestCharTime"] == 3.5
        assert record["biaoDingRate"] == 3.0
        assert record["backspaceRate"] == 7.0
        assert record["correctionRate"] == 5.0
        assert record["effectiveSpeed"] == 95.0
        assert record["speed"] == 100.0
        assert record["peakKeyStroke"] == 6.2
        assert record["keyStrokeCount"] == 300
        assert record["codeLength"] == 3.0
        assert record["peakCodeLength"] == 1.8
        assert record["peakSpeed"] == 70.0
        assert record["charNum"] == 100
        assert record["wrongNum"] == 5
        assert "avgLongestWrongStreak" not in record
        assert "peakLongestWrongStreak" not in record
        # 注册表末位为 avgWrongStreak，历史记录末键为 avgWrongStreak，
        # avgCorrectStreak 为其前一位、longestWrongStreak 为其前两位、
        # longestCorrectStreak 为其前三位、fastestCharTime 为倒数第五键、
        # firstCharTime 为倒数第六键、slowCharTotalTime 为倒数第七键、
        # slowCharCount 为倒数第八键、slowestCharTime 为倒数第九键。
        assert list(record.keys())[-1] == "avgWrongStreak"
        assert list(record.keys())[-2] == "avgCorrectStreak"
        assert list(record.keys())[-3] == "longestWrongStreak"
        assert list(record.keys())[-4] == "longestCorrectStreak"
        assert list(record.keys())[-5] == "fastestCharTime"
        assert list(record.keys())[-6] == "firstCharTime"
        assert list(record.keys())[-7] == "slowCharTotalTime"
        assert list(record.keys())[-8] == "slowCharCount"
        assert list(record.keys())[-9] == "slowestCharTime"
        slice_stats = build_slice_stats(ctx)
        # 分片快照取未取整原值：单场最长连错 38 恰为 38；longest_wrong_streak
        # 在 slowChars 之前（见 ADR-403 键顺序）；单场最长连对 19 恰为 19。
        assert slice_stats["longest_wrong_streak"] == 38
        assert list(slice_stats.keys()).index("longest_wrong_streak") < list(
            slice_stats.keys()
        ).index("slowChars")
        assert slice_stats["longest_correct_streak"] == 19
        assert slice_stats["slowest_char_time"] == 3.5
        # 标顶次数本身不进分片快照（biaoDingCount 的 slice_key 为 None，
        # 见 ADR-367），只有标顶率进分片快照。
        assert "biao_ding_count" not in slice_stats
        # 7 / 100 × 100 的浮点结果为 7.000000000000001（见 ADR-386 同款
        # 写法），分片快照取未取整原值，故此处用 approx 断言。
        assert slice_stats["backspace_rate"] == pytest.approx(7.0)
        assert slice_stats["correction_rate"] == 5.0
        assert slice_stats["peakKeyStroke"] == 6.2
        assert slice_stats["peakCodeLength"] == 1.8
        assert slice_stats["peakSpeed"] == 70.0
        assert "avgLongestWrongStreak" not in slice_stats
        assert "peakLongestWrongStreak" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 5
        assert slice_stats["backspace_count"] == 7

    def test_phase128_trend_assertions_flipped_to_read_avg(self) -> None:
        # Phase 132-part1 已把 Phase 128 两处“趋势不读最长连错”断言翻转为读均值断言
        # （见 ADR-411；两场 1 与 2 字，均值 1.5），本收口锁定该翻转仍在：
        # 旧名只应残留在演进说明注释里，不应再是方法名。
        part1 = (
            REPO_ROOT
            / "tests/test_phase128_part1_recent_results_longest_wrong_streak.py"
        )
        closure128 = REPO_ROOT / "tests/test_phase128_closure.py"
        for path in (part1, closure128):
            text = _read(path)
            assert "def test_trend_reads_longest_wrong_streak_as_avg" in text
            assert "1.5" in text
            assert "def test_trend_does_not_read_longest_wrong_streak" not in text


class TestTrendChartAvgLongestWrongStreakMetricGate:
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

    def test_avg_longest_wrong_streak_axis_max_and_label_format(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxAvgBackspaces" in code
        assert "Number(displayData[i].avgBackspaces)" in code
        assert "property real maxPeakBackspaces" in code
        assert "Number(displayData[i].peakBackspaces)" in code
        assert "property real maxAvgBiaoDings" in code
        assert "Number(displayData[i].avgBiaoDings)" in code
        assert "property real maxPeakBiaoDings" in code
        assert "Number(displayData[i].peakBiaoDings)" in code
        assert "property real maxAvgTime" in code
        assert "Number(displayData[i].avgTime)" in code
        assert "property real maxPeakTime" in code
        assert "Number(displayData[i].peakTime)" in code
        assert "property real maxAvgChars" in code
        assert "Number(displayData[i].avgChars)" in code
        assert "property real maxPeakChars" in code
        assert "Number(displayData[i].peakChars)" in code
        assert "property real maxAvgCorrectChars" in code
        assert "Number(displayData[i].avgCorrectChars)" in code
        assert "property real maxPeakCorrectChars" in code
        assert "Number(displayData[i].peakCorrectChars)" in code
        assert "property real maxAvgKeyStrokeCount" in code
        assert "Number(displayData[i].avgKeyStrokeCount)" in code
        assert "property real maxPeakKeyStrokeCount" in code
        assert "Number(displayData[i].peakKeyStrokeCount)" in code
        assert "property real maxTotalKeyStrokeCount" in code
        assert "Number(displayData[i].totalKeyStrokeCount)" in code
        assert "property real maxAvgLongestCorrectStreak" in code
        assert "Number(displayData[i].avgLongestCorrectStreak)" in code
        assert "property real maxAvgLongestWrongStreak" in code
        assert "Number(displayData[i].avgLongestWrongStreak)" in code
        assert "property real maxAvgSlowestCharTime" in code
        assert "Number(displayData[i].avgSlowestCharTime)" in code
        # 平均最长连错轴上限走自己的 max(5, ceil(max × 1.15))，
        # 与平均最慢字耗时同款轴底 5、均值量纲，无 100 封顶；平均最长连错为
        # 末位 else 分支，不另设 metricIndex === 47，平均最长连对仍为 metricIndex === 46 显式分支，平均最慢字耗时仍为 metricIndex === 45 显式分支，总击键总数仍为 metricIndex === 44 显式分支，峰值击键总数仍为 metricIndex === 43 显式分支，平均击键总数仍为 metricIndex === 42 显式分支，峰值正确字数仍为 metricIndex === 41 显式分支，平均正确字数仍为 metricIndex === 40 显式分支，峰值字数仍为 metricIndex === 39
        # 显式分支，平均字数仍为 metricIndex === 38 显式分支；峰值键准仍为 metricIndex === 27 显式分支。
        assert "Math.max(5, Math.ceil(maxPeakTime * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxAvgCorrectChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakCorrectChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxAvgKeyStrokeCount * 1.15))" in code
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
        # 峰值最长连对刻度为一位小数 "%.1f"：metricIndex === 48 走 "%.1f" 分支；
        # 平均最长连错仍为 metricIndex === 47、平均最长连对仍为 metricIndex === 46、平均最慢字耗时仍为 metricIndex === 45 走一位小数 "%.1f"；
        # 峰值耗时仍为 metricIndex === 37、平均耗时仍为 metricIndex === 36、峰值标顶仍为 metricIndex === 35、平均标顶仍为 metricIndex === 34、峰值退格仍为 metricIndex === 33、平均退格仍为 metricIndex === 32、峰值修正仍为 metricIndex === 31、平均修正仍为 metricIndex === 30、峰值错字仍为 metricIndex === 29、平均错字仍为 metricIndex === 28、峰值键准仍为 metricIndex === 27、
        # 峰值打词率仍为 metricIndex === 26、峰值正确率仍为 metricIndex === 25、
        # 峰值有效速度仍为 metricIndex === 24、平均有效速度仍为 23、
        # 平均击键仍为 22、平均峰值击键仍为 21、峰值击键仍为 20、
        # 平均打词率仍为 17 走一位小数；平均峰值码长仍为 19、
        # 峰值码长仍为 18、平均码长仍为 16 走两位小数 "%.2f"；
        # 计数指标仍为整数 "%d"。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code

    def test_avg_longest_wrong_streak_bar_label_and_values(self) -> None:
        code = _code(_read(TREND))
        # 柱标签：平均击键为 metricIndex === 22 显式分支、平均有效速度为
        # metricIndex === 23 显式分支、峰值有效速度为 metricIndex === 24
        # 显式分支、峰值正确率为 metricIndex === 25 显式分支、峰值打词率为
        # metricIndex === 26 显式分支、峰值键准为 metricIndex === 27
        # 显式分支、平均错字为 metricIndex === 28 显式分支、峰值错字为
        # metricIndex === 29 显式分支、平均修正为 metricIndex === 30 显式分支、峰值修正为 metricIndex === 31 显式分支、平均退格为 metricIndex === 32 显式分支、峰值退格为 metricIndex === 33 显式分支、平均标顶为 metricIndex === 34 显式分支、峰值标顶为 metricIndex === 35 显式分支、平均耗时为 metricIndex === 36 显式分支、峰值耗时为 metricIndex === 37 显式分支、平均字数为 metricIndex === 38 显式分支、峰值字数为 metricIndex === 39 显式分支、平均正确字数为 metricIndex === 40 显式分支、峰值正确字数为 metricIndex === 41 显式分支、平均击键总数为 metricIndex === 42 显式分支、峰值击键总数为 metricIndex === 43 显式分支、总击键总数为 metricIndex === 44 显式分支、平均最慢字耗时为 metricIndex === 45 显式分支、末位 else 为平均最长连错，平均最长连对仍为 metricIndex === 46 显式分支。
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
        # 绘图值：峰值最长连对读逐周期 peakLongestCorrectStreak 原值，缺失以 0 兜底，
        # 末位 else 分支、无 metricIndex === 48 显式分支；平均最长连错仍为 metricIndex === 47 显式分支，平均最长连对仍为 metricIndex === 46 显式分支，平均最慢字耗时仍为
        # metricIndex === 45 显式分支，总击键总数仍为 metricIndex === 44 显式分支，峰值击键总数仍为 metricIndex === 43 显式分支，平均击键总数仍为 metricIndex === 42 显式分支，峰值正确字数仍为 metricIndex === 41 显式分支，平均正确字数仍为 metricIndex === 40 显式分支，峰值字数仍为 metricIndex === 39 显式分支，平均字数仍为 metricIndex === 38 显式分支，峰值耗时仍为 metricIndex === 37
        # 显式分支，平均耗时仍为 metricIndex === 36 显式分支，
        # 峰值最长连对绘图值在平均最长连错绘图值之后。
        assert "else if (metricIndex === 27)" in code
        assert "else if (metricIndex === 28)" in code
        assert "else if (metricIndex === 29)" in code
        assert "else if (metricIndex === 30)" in code
        assert "else if (metricIndex === 31)" in code
        assert "else if (metricIndex === 32)" in code
        assert "else if (metricIndex === 33)" in code
        assert "else if (metricIndex === 34)" in code
        assert "else if (metricIndex === 35)" in code
        assert "else if (metricIndex === 36)" in code
        assert "else if (metricIndex === 37)" in code
        assert "else if (metricIndex === 38)" in code
        assert "else if (metricIndex === 39)" in code
        assert "else if (metricIndex === 40)" in code
        assert "else if (metricIndex === 41)" in code
        assert "else if (metricIndex === 42)" in code
        assert "else if (metricIndex === 43)" in code
        assert "else if (metricIndex === 44)" in code
        assert "else if (metricIndex === 45)" in code
        assert "else if (metricIndex === 46)" in code
        assert "else if (metricIndex === 47)" in code
        assert "else if (metricIndex === 48)" not in code
        assert (
            "values.push(item && item.avgErrorChars ? Number(item.avgErrorChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakErrorChars ? Number(item.peakErrorChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgCorrections ? Number(item.avgCorrections) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakCorrections ? Number(item.peakCorrections) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgBackspaces ? Number(item.avgBackspaces) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakBackspaces ? Number(item.peakBackspaces) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgBiaoDings ? Number(item.avgBiaoDings) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakBiaoDings ? Number(item.peakBiaoDings) : 0)"
            in code
        )
        assert "values.push(item && item.avgTime ? Number(item.avgTime) : 0)" in code
        assert "values.push(item && item.peakTime ? Number(item.peakTime) : 0)" in code
        assert "values.push(item && item.avgChars ? Number(item.avgChars) : 0)" in code
        assert (
            "values.push(item && item.peakChars ? Number(item.peakChars) : 0)" in code
        )
        assert (
            "values.push(item && item.avgCorrectChars ? Number(item.avgCorrectChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakCorrectChars ? Number(item.peakCorrectChars) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgKeyStrokeCount ? Number(item.avgKeyStrokeCount) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakKeyStrokeCount ? Number(item.peakKeyStrokeCount) : 0)"
            in code
        )
        assert (
            "values.push(item && item.totalKeyStrokeCount ? Number(item.totalKeyStrokeCount) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgSlowestCharTime ? Number(item.avgSlowestCharTime) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgLongestCorrectStreak ? Number(item.avgLongestCorrectStreak) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgLongestWrongStreak ? Number(item.avgLongestWrongStreak) : 0)"
            in code
        )
        assert (
            "values.push(item && item.peakLongestCorrectStreak ? Number(item.peakLongestCorrectStreak) : 0)"
            in code
        )
        assert code.index(
            "values.push(item && item.peakTime ? Number(item.peakTime) : 0)"
        ) < code.index("values.push(item && item.avgChars ? Number(item.avgChars) : 0)")
        assert code.index(
            "values.push(item && item.avgTime ? Number(item.avgTime) : 0)"
        ) < code.index("values.push(item && item.peakTime ? Number(item.peakTime) : 0)")
        assert code.index(
            "values.push(item && item.avgChars ? Number(item.avgChars) : 0)"
        ) < code.index(
            "values.push(item && item.peakChars ? Number(item.peakChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakChars ? Number(item.peakChars) : 0)"
        ) < code.index(
            "values.push(item && item.avgCorrectChars ? Number(item.avgCorrectChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgCorrectChars ? Number(item.avgCorrectChars) : 0)"
        ) < code.index(
            "values.push(item && item.peakCorrectChars ? Number(item.peakCorrectChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakCorrectChars ? Number(item.peakCorrectChars) : 0)"
        ) < code.index(
            "values.push(item && item.avgKeyStrokeCount ? Number(item.avgKeyStrokeCount) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgKeyStrokeCount ? Number(item.avgKeyStrokeCount) : 0)"
        ) < code.index(
            "values.push(item && item.peakKeyStrokeCount ? Number(item.peakKeyStrokeCount) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakKeyStrokeCount ? Number(item.peakKeyStrokeCount) : 0)"
        ) < code.index(
            "values.push(item && item.totalKeyStrokeCount ? Number(item.totalKeyStrokeCount) : 0)"
        )
        assert code.index(
            "values.push(item && item.totalKeyStrokeCount ? Number(item.totalKeyStrokeCount) : 0)"
        ) < code.index(
            "values.push(item && item.avgSlowestCharTime ? Number(item.avgSlowestCharTime) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgSlowestCharTime ? Number(item.avgSlowestCharTime) : 0)"
        ) < code.index(
            "values.push(item && item.avgLongestCorrectStreak ? Number(item.avgLongestCorrectStreak) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgLongestCorrectStreak ? Number(item.avgLongestCorrectStreak) : 0)"
        ) < code.index(
            "values.push(item && item.avgLongestWrongStreak ? Number(item.avgLongestWrongStreak) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgLongestWrongStreak ? Number(item.avgLongestWrongStreak) : 0)"
        ) < code.index(
            "values.push(item && item.peakLongestCorrectStreak ? Number(item.peakLongestCorrectStreak) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakEffectiveSpeed ? Number(item.peakEffectiveSpeed) : 0)"
        ) < code.index(
            "values.push(item && item.peakAccuracy ? Number(item.peakAccuracy) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakAccuracy ? Number(item.peakAccuracy) : 0)"
        ) < code.index(
            "values.push(item && item.peakWordTypingRate ? Number(item.peakWordTypingRate) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakWordTypingRate ? Number(item.peakWordTypingRate) : 0)"
        ) < code.index(
            "values.push(item && item.peakKeyAccuracy ? Number(item.peakKeyAccuracy) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakKeyAccuracy ? Number(item.peakKeyAccuracy) : 0)"
        ) < code.index(
            "values.push(item && item.avgErrorChars ? Number(item.avgErrorChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgErrorChars ? Number(item.avgErrorChars) : 0)"
        ) < code.index(
            "values.push(item && item.peakErrorChars ? Number(item.peakErrorChars) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakErrorChars ? Number(item.peakErrorChars) : 0)"
        ) < code.index(
            "values.push(item && item.avgCorrections ? Number(item.avgCorrections) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgCorrections ? Number(item.avgCorrections) : 0)"
        ) < code.index(
            "values.push(item && item.peakCorrections ? Number(item.peakCorrections) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakCorrections ? Number(item.peakCorrections) : 0)"
        ) < code.index(
            "values.push(item && item.avgBackspaces ? Number(item.avgBackspaces) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgBackspaces ? Number(item.avgBackspaces) : 0)"
        ) < code.index(
            "values.push(item && item.peakBackspaces ? Number(item.peakBackspaces) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakBackspaces ? Number(item.peakBackspaces) : 0)"
        ) < code.index(
            "values.push(item && item.avgBiaoDings ? Number(item.avgBiaoDings) : 0)"
        )
        assert code.index(
            "values.push(item && item.avgBiaoDings ? Number(item.avgBiaoDings) : 0)"
        ) < code.index(
            "values.push(item && item.peakBiaoDings ? Number(item.peakBiaoDings) : 0)"
        )
        assert code.index(
            "values.push(item && item.peakBiaoDings ? Number(item.peakBiaoDings) : 0)"
        ) < code.index("values.push(item && item.avgTime ? Number(item.avgTime) : 0)")
        # 平均最长连错系列用主色（均值量纲，不另设专色），错误字仍用警示色，
        # 正确字仍用成功色。
        assert "systemSuccessColor" in code
        assert "systemCriticalColor" in code

    def test_other_forty_eight_metric_branches_unchanged(self) -> None:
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
        assert "property real maxPeakKeyAccuracy" in code
        assert (
            "Math.min(100, Math.max(5, Math.ceil(maxPeakKeyAccuracy * 1.15)))" in code
        )
        assert "property real maxAvgErrorChars" in code
        assert "Math.max(5, Math.ceil(maxAvgErrorChars * 1.15))" in code
        assert "property real maxPeakErrorChars" in code
        assert "Math.max(5, Math.ceil(maxPeakErrorChars * 1.15))" in code
        assert "property real maxAvgCorrections" in code
        assert "Math.max(5, Math.ceil(maxAvgCorrections * 1.15))" in code
        assert "property real maxPeakCorrections" in code
        assert "Math.max(5, Math.ceil(maxPeakCorrections * 1.15))" in code
        assert "property real maxAvgBackspaces" in code
        assert "Math.max(5, Math.ceil(maxAvgBackspaces * 1.15))" in code
        assert "property real maxPeakBackspaces" in code
        assert "Math.max(5, Math.ceil(maxPeakBackspaces * 1.15))" in code
        assert "property real maxAvgBiaoDings" in code
        assert "Math.max(5, Math.ceil(maxAvgBiaoDings * 1.15))" in code
        assert "property real maxPeakBiaoDings" in code
        assert "Math.max(5, Math.ceil(maxPeakBiaoDings * 1.15))" in code
        assert "property real maxAvgTime" in code
        assert "Math.max(5, Math.ceil(maxAvgTime * 1.15))" in code
        assert "property real maxPeakTime" in code
        assert "Math.max(5, Math.ceil(maxPeakTime * 1.15))" in code
        assert "property real maxAvgChars" in code
        assert "property real maxPeakChars" in code
        assert "property real maxAvgCorrectChars" in code
        assert "property real maxPeakCorrectChars" in code
        assert "property real maxAvgKeyStrokeCount" in code
        assert "property real maxPeakKeyStrokeCount" in code
        assert "property real maxTotalKeyStrokeCount" in code
        assert "Math.max(5, Math.ceil(maxAvgChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxAvgCorrectChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakCorrectChars * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxAvgKeyStrokeCount * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxPeakKeyStrokeCount * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxTotalKeyStrokeCount * 1.15))" in code
        assert "property real maxAvgSlowestCharTime" in code
        assert "Math.max(5, Math.ceil(maxAvgSlowestCharTime * 1.15))" in code
        assert "property real maxAvgLongestCorrectStreak" in code
        assert "Math.max(5, Math.ceil(maxAvgLongestCorrectStreak * 1.15))" in code
        assert "id: trendRangeSelector" in code
        assert "currentIndex: 1" in code
        assert '["hour", "day", "week", "month"][currentIndex]' in code
        assert "appBridge.setTrendRange(range)" in code
        assert "function formatAxisLabel(item, index)" in code
        assert "displayData.length > 30 ? 0.45 : 0.72" in code
        assert "暂无趋势数据" in code

    def test_get_trend_docstring_lists_avg_longest_wrong_streak(self) -> None:
        gateway_source = _read(GATEWAY)
        assert "平均最长连对" in gateway_source
        assert "平均最长连错" in gateway_source
        assert "最长连对" in gateway_source
        assert "最长连错" in gateway_source
        assert "平均最慢字耗时" in gateway_source
        assert "最慢字耗时" in gateway_source
        assert "总击键总数" in gateway_source
        assert "峰值击键总数" in gateway_source
        assert "平均击键总数" in gateway_source
        assert "峰值正确字数" in gateway_source
        assert "平均正确字数" in gateway_source
        assert "峰值字数" in gateway_source
        assert "平均字数" in gateway_source
        assert "峰值耗时" in gateway_source
        assert "峰值标顶次数" in gateway_source
        assert "平均标顶次数" in gateway_source
        assert "平均退格次数" in gateway_source
        assert "峰值退格次数" in gateway_source
        assert "平均修正次数" in gateway_source
        assert "峰值修正次数" in gateway_source
        assert "峰值错误字数" in gateway_source
        assert "平均错误字数" in gateway_source
        assert "峰值键准" in gateway_source
        assert "峰值打词率" in gateway_source
        assert "峰值正确率" in gateway_source
        assert "峰值有效速度" in gateway_source
        assert "平均有效速度" in gateway_source
        # 网关各粒度新增 longest_wrong_streaks 收集列表；
        # 平均最长连错由 _mean_longest_wrong_streak 算出，平均最长连对仍由 _mean_longest_correct_streak 算出，平均最慢字耗时仍由 _mean_slowest_char_time 算出，总击键总数仍由 _total_key_stroke_count 算出，峰值击键总数仍由 _max_key_stroke_count 算出，平均击键总数仍由 _mean_key_stroke_count 算出，峰值正确字数仍由 _max_correct_chars 算出，平均正确字数仍由 _mean_correct_chars 算出，峰值字数仍由 _max_chars 算出，平均字数仍由 _mean_chars 算出，峰值耗时仍由 _max_time 算出，平均耗时仍由 _mean_time 算出，
        # 峰值标顶次数仍由 _max_biao_dings 算出，平均标顶次数仍由 _mean_biao_dings 算出。
        assert "slowest_char_times" in gateway_source
        assert "daily_slowest_char_times" in gateway_source
        assert "hourly_slowest_char_times" in gateway_source
        assert "weekly_slowest_char_times" in gateway_source
        assert "monthly_slowest_char_times" in gateway_source
        assert "key_stroke_counts" in gateway_source
        assert "daily_key_stroke_counts" in gateway_source
        assert "hourly_key_stroke_counts" in gateway_source
        assert "weekly_key_stroke_counts" in gateway_source
        assert "monthly_key_stroke_counts" in gateway_source
        assert "correct_char_counts" in gateway_source
        assert "daily_correct_char_counts" in gateway_source
        assert "hourly_correct_char_counts" in gateway_source
        assert "weekly_correct_char_counts" in gateway_source
        assert "monthly_correct_char_counts" in gateway_source
        assert "char_counts" in gateway_source
        assert "daily_char_counts" in gateway_source
        assert "hourly_char_counts" in gateway_source
        assert "weekly_char_counts" in gateway_source
        assert "monthly_char_counts" in gateway_source
        assert "_mean_slowest_char_time" in gateway_source
        assert "longest_correct_streaks" in gateway_source
        assert "longest_wrong_streaks" in gateway_source
        assert "daily_longest_correct_streaks" in gateway_source
        assert "hourly_longest_correct_streaks" in gateway_source
        assert "weekly_longest_correct_streaks" in gateway_source
        assert "monthly_longest_correct_streaks" in gateway_source
        assert "daily_longest_wrong_streaks" in gateway_source
        assert "hourly_longest_wrong_streaks" in gateway_source
        assert "weekly_longest_wrong_streaks" in gateway_source
        assert "monthly_longest_wrong_streaks" in gateway_source
        assert "_mean_longest_correct_streak" in gateway_source
        assert "_mean_longest_wrong_streak" in gateway_source
        assert "_total_key_stroke_count" in gateway_source
        assert "_max_key_stroke_count" in gateway_source
        assert "_mean_key_stroke_count" in gateway_source
        assert "_max_correct_chars" in gateway_source
        assert "_mean_correct_chars" in gateway_source
        assert "_max_chars" in gateway_source
        assert "_mean_chars" in gateway_source
        assert "_mean_time" in gateway_source
        assert "_max_time" in gateway_source
        assert "_max_biao_dings" in gateway_source
        assert "_mean_biao_dings" in gateway_source
        assert "_max_backspaces" in gateway_source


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
        # 平均最长连错项。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("peak", "峰值")' in code
        assert "平均字数" not in code
        assert "峰值字数" not in code
        assert "平均正确字数" not in code
        assert "峰值正确字数" not in code
        assert "平均击键总数" not in code
        assert "峰值击键总数" not in code
        assert "总击键总数" not in code
        assert "avgChars" not in code
        assert "peakChars" not in code
        assert "avgCorrectChars" not in code
        assert "peakCorrectChars" not in code
        assert "avgKeyStrokeCount" not in code
        assert "peakKeyStrokeCount" not in code
        assert "totalKeyStrokeCount" not in code
        assert "avgSlowestCharTime" not in code
        assert "slowestCharTime" not in code
        assert "slowest_char_time" not in code
        assert "最慢字耗时" not in code
        assert "peakSlowestCharTime" not in code
        assert "avgLongestCorrectStreak" not in code
        assert "longestCorrectStreak" not in code
        assert "longest_correct_streak" not in code
        assert "最长连对" not in code
        assert "peakLongestCorrectStreak" not in code
        assert "avgLongestWrongStreak" not in code
        assert "longestWrongStreak" not in code
        assert "longest_wrong_streak" not in code
        assert "最长连错" not in code
        assert "peakLongestWrongStreak" not in code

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

    def test_recent_results_thirty_one_columns_unchanged(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        # 既有三十一列顺序不动；注意 "id: hKeyStroke" 是 "id: hKeyStrokeCount" 的前缀，表头 id
        # 须以换行锚定，否则 index 会命中第十一列击键总数。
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
            < code.index("id: hKeyStrokeCount")
            < code.index("id: hCorrectionCount")
            < code.index("id: hBackspaceCount")
            < code.index("id: hWordTypingRate")
            < code.index("id: hBiaoDingCount")
            < code.index("id: hPeakKeyStroke")
            < code.index("id: hPeakCodeLength")
            < code.index("id: hCodeLength")
            < code.index("id: hKeyStroke\n")
            < code.index("id: hEffectiveSpeed\n")
            < code.index("id: hCharAccuracy\n")
            < code.index("id: hPenalizedCharCount\n")
            < code.index("id: hCorrectionRate\n")
            < code.index("id: hBackspaceRate\n")
            < code.index("id: hBiaoDingRate\n")
            < code.index("id: hSlowestCharTime\n")
            < code.index("id: hSlowCharCount\n")
            < code.index("id: hSlowCharTotalTime\n")
            < code.index("id: hFirstCharTime\n")
            < code.index("id: hFastestCharTime\n")
            < code.index("id: hLongestCorrectStreak\n")
        )
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code

    def test_settings_daily_trend_untouched(self) -> None:
        # 设置页按日趋势只走 build_daily_totals 各分图：本轮只补个人中心
        # 趋势图，设置页按日趋势一行不动，avgChars 与 peakChars 与 avgCorrectChars 与 peakCorrectChars 与 avgKeyStrokeCount 与 peakKeyStrokeCount 与 totalKeyStrokeCount 与 avgSlowestCharTime 与 avgLongestCorrectStreak 与 avgLongestWrongStreak 不进该载体。
        assert "avgChars" not in _read(DAILY_REPORT)
        assert "peakChars" not in _read(DAILY_REPORT)
        assert "avgCorrectChars" not in _read(DAILY_REPORT)
        assert "peakCorrectChars" not in _read(DAILY_REPORT)
        assert "avgKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "peakKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "totalKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "avgSlowestCharTime" not in _read(DAILY_REPORT)
        assert "slowestCharTime" not in _read(DAILY_REPORT)
        assert "slowest_char_time" not in _read(DAILY_REPORT)
        assert "peakSlowestCharTime" not in _read(DAILY_REPORT)
        assert "avgLongestCorrectStreak" not in _read(DAILY_REPORT)
        assert "longestCorrectStreak" not in _read(DAILY_REPORT)
        assert "longest_correct_streak" not in _read(DAILY_REPORT)
        assert "peakLongestCorrectStreak" not in _read(DAILY_REPORT)
        assert "avgLongestWrongStreak" not in _read(DAILY_REPORT)
        assert "longestWrongStreak" not in _read(DAILY_REPORT)
        assert "longest_wrong_streak" not in _read(DAILY_REPORT)
        assert "peakLongestWrongStreak" not in _read(DAILY_REPORT)

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code
