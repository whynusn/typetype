"""Phase 104 完成宣告收口门禁（见 ADR-356）。

审计 Phase 104 的既定范围是否全部落地：part1（ADR-355：个人中心趋势图
峰值单场击键总数系列——网关趋势四粒度逐周期新增 peakKeyStrokeCount：周期内
各场 keyStrokeCount 原值的最大值，取整 1 位小数；无有效场的周期 0.0；
不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
keyStrokes——keyStrokes 是各场 keyStroke 速率原值的和（int，见 ADR-283），
峰值单场击键总数是各场击键总数的最高水平；与逐周期 peakCorrectChars
同款最大值口径（见 ADR-351），仅字段不同；也不是平均击键总数本身——平均击键总数是同一批原值的均值（见 ADR-353），
峰值是同一批原值的最大值；缺失 / 非法 / 负值由 _safe_int 钳制为 0
计入峰值，与总量 chars 同款守卫，见 ADR-253；
0 不影响最大值——keyStrokeCount 记 0 是落库值本身（无击键场）与旧记录缺失的归一值，与总量同款，见 ADR-253；
旧记录（Phase 104 前落库）无此键，归一为 0 不影响最大值，见 ADR-355；
复用 Phase 103 已收集的各粒度 key_stroke_counts 列表，不新增收集、不新增
_safe_int(r.get("keyStrokeCount")) 调用点；
新增 _max_key_stroke_count 辅助函数（置于 _mean_key_stroke_count 之后，与 _max_correct_chars 同口径，仅字段不同）；
峰值恒 ≥ 均值、恒 ≤ 单场击键总数之和；
单场击键总数由历史记录直接落库的 keyStrokeCount 原值直读——Phase 103 已补数据缺口：
注册表“键数”指标 history_key 为 "keyStrokeCount"（slice_key 仍为 key_stroke_count），
_normalize_record 白名单已补 keyStrokeCount；
趋势项键集恰五十一项；
ProfileTrendChart 指标切换补第四十四项“峰值击键总数”（轴上限
max(5, ceil(max × 1.15))、刻度一位小数、柱色主色）；范围切换与横轴标签
与无数据占位均不动；Bridge / 快照 / 页面零改动；get_trend docstring
顺手补全峰值击键总数一项。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 104 完成：门禁覆盖 ADR-355/356 各一篇、网关四粒度
五十一键与峰值单场击键总数最大值口径（含鉴别例 300.0 vs 200.0、非总击键数、
非平均击键、非平均耗时、非平均修正次数、非平均击键总数、守卫与 0 场不影响最大值、
峰值 ≥ 均值与峰值 ≤ 总量、单场钳制峰值 25.0 与全负场峰值 0.0（≠ 未钳制最大值 -5.0）的区分、
新增 _max_key_stroke_count 调用点为五处、复用 key_stroke_counts 收集与 _mean_key_stroke_count 调用点仍为五处、_safe_int keyStrokeCount 调用点仍为四处、_safe_int charNum 调用点仍为十七处、
wrongNum 守卫仍为十七处、backspaceCount 与 correctionCount 守卫仍为四处）、
单场击键总数落库历史记录与分片快照（注册表 history_key 为 keyStrokeCount、slice_key 为
key_stroke_count，build_history_record 含 keyStrokeCount、build_slice_stats 含
key_stroke_count——逐周期 avgKeyStrokeCount 与 peakKeyStrokeCount
只进趋势图，不进快照与明细载体，单场击键总数本身进分片快照与历史记录）、趋势图四十九指标顺序与峰值击键总数轴上限 /
刻度 / 柱标签 / 绘图值、其余四十八指标原样不动、快照下发链路与
统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 102 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：metrics.py 注册表“键数”指标的 history_key 在 Phase 103 已由 None 改为 keyStrokeCount、slice_key
仍为 key_stroke_count，注册表 label
“键数”不动——单场击键总数不是新口径，Phase 103 只补落库缺口，本收口只断言落库口径不变；注册项无 unit
（Metric 默认空串），本收口不断言 unit。

编号说明：Phase 104 的 ADR 是连续的——355（part1），本收口为 356。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.domain.metrics import (
    METRICS,
    MetricContext,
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
    REPO_ROOT / "tests/test_phase104_part1_profile_trend_peak_key_stroke_count.py"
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

# Phase 104-part1 鉴别例（见 ADR-355）：两天字数同为 200、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均击键总数同为 200.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、
# 最高速度同为 100.0、总错误字数同为 100、平均码长同为 2.00、平均打词率同为 50.0、峰值码长（最小值）同为 1.50、平均峰值码长同为
# 1.50、峰值速度同为 120.0、平均峰值速度同为 120.0、峰值击键同为 12.0、平均峰值击键同为 12.0、平均击键同为
# 10.0、平均正确率同为 50.0、平均有效速度同为 50.0、
# 峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0，一天两场单场击键总数为
# 300 与 100、一天两场单场击键总数为 200 与 200——chars、avgCorrectChars、peakCorrectChars、avgKeyStrokeCount、avgTime、peakTime、accuracy、speed、maxSpeed、errorChars、correctChars、
# avgCodeLength、avgWordTypingRate、peakCodeLength、avgPeakCodeLength、peakSpeed、avgPeakSpeed、peakKeyStroke、avgPeakKeyStroke、avgKeyStroke、avgAccuracy、avgEffectiveSpeed、peakWordTypingRate、keyAccuracy、avgCorrections、peakCorrections、avgBackspaces、peakBackspaces、avgBiaoDings、peakBiaoDings、avgErrorChars、peakErrorChars、avgChars、peakChars、peakAccuracy、peakKeyAccuracy、peakEffectiveSpeed
# 四十三柱同高（平均击键总数同为 200.0 亦在其中——两天单场击键总数之和同为 400、场次同为 2，均值相同），peakKeyStrokeCount 300.0 与 200.0 不再同高；
# 周期取各场 keyStrokeCount 原值的最大值（不是总击键数——两天总击键数同为 20，峰值击键总数 300.0 与 200.0 不同；不是平均击键——两天平均击键同为 10.0；不是平均耗时——两天平均耗时同为 80.0；不是平均击键总数——两天平均击键总数同为 200.0）。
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
        "keyStrokeCount": 300,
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
        "keyStrokeCount": 200,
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


class TestPhase104Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(355)
        assert "峰值击键总数" in part1
        assert "peakKeyStrokeCount" in part1
        assert "Phase 104-part1" in part1
        closure = _read_adr(356)
        assert "完成" in closure
        assert "峰值击键总数" in closure
        assert "peakKeyStrokeCount" in closure
        assert "Phase 104" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "四十四指标" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 103-part1 测试文件必须仍在"

    def test_architecture_declares_phase104_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 104 已收口完成" in arch
        assert "ADR-356" in arch


class TestPeakKeyStrokeCountMaxSemantics:
    def test_four_granularities_carry_46_key_set(self) -> None:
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

    def test_discrimination_two_days_300_0_vs_200_0(self) -> None:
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
        assert trend[-2]["avgKeyStrokeCount"] == 200.0
        assert trend[-1]["avgKeyStrokeCount"] == 200.0
        assert trend[-2]["peakKeyStrokeCount"] == 300.0
        assert trend[-1]["peakKeyStrokeCount"] == 200.0
        assert isinstance(trend[-1]["peakKeyStrokeCount"], float)
        # 不是总正确字数：两天峰值击键总数 300.0 与 200.0、总正确字数同为 100。
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["correctChars"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["correctChars"]
        # 不是总击键数：两天总击键数同为 20，峰值击键总数 300.0 与 200.0 不同。
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["keyStrokes"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["keyStrokes"]
        # 不是总耗时：两天总耗时同为 160.0，峰值击键总数 300.0 与 200.0 不同。
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["timeSeconds"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["timeSeconds"]
        # 不是平均耗时：两天平均耗时同为 80.0，峰值击键总数 300.0 与 200.0 不同。
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgTime"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["avgTime"]
        # 不是平均击键：两天平均击键同为 10.0，峰值击键总数 300.0 与 200.0 不同。
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgKeyStroke"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["avgKeyStroke"]
        # 不是平均修正次数：两天平均修正次数同为 7.0，峰值击键总数 300.0 与 200.0 不同。
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgCorrections"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["avgCorrections"]
        # 不是平均击键总数：第一天峰值 300.0、均值 200.0；第二天峰值与均值同为 200.0。
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgKeyStrokeCount"]
        assert trend[-1]["peakKeyStrokeCount"] == trend[-1]["avgKeyStrokeCount"]
        # 峰值恒 ≥ 均值、恒 ≤ 单场击键总数之和（300.0 ≥ 200.0、300.0 ≤ 400.0；200.0 ≥ 200.0、200.0 ≤ 400.0）。
        assert trend[-2]["peakKeyStrokeCount"] >= trend[-2]["avgKeyStrokeCount"]
        assert trend[-1]["peakKeyStrokeCount"] >= trend[-1]["avgKeyStrokeCount"]
        assert trend[-2]["peakKeyStrokeCount"] <= 400.0
        assert trend[-1]["peakKeyStrokeCount"] <= 400.0

    def test_peak_key_stroke_count_is_not_total_or_mean(self) -> None:
        # 峰值击键总数是各场 keyStrokeCount 原值的最大值，不是单场击键总数之和，
        # 也不是总击键数、不是平均耗时、不是平均击键、不是平均修正次数、不是平均击键总数：
        # 两天周期速度同为 60.0、总耗时同为 180.0、平均耗时同为 60.0，一天三场单场击键总数为 300、100、50、一天三场
        # 单场击键总数为 50、50、50，speed 与 timeSeconds 与 avgTime
        # 同高，peakKeyStrokeCount 300.0 与 50.0 不同——
        # 峰值只取单场原值的最大者（第一天若无 300 场峰值为 100.0，计入 300 场后为 300.0）；
        # 均值恒 ≤ 峰值恒 ≤ 总和（第一天 150.0 ≤ 300.0 ≤ 450.0；第二天 50.0 ≤ 50.0 ≤ 150.0）。
        # 注：两天场次相同（3 与 3），总耗时与平均耗时随之相同（180.0 与 180.0、
        # 60.0 与 60.0），那是另一组总量与均值指标；本测试只断言峰值击键总数
        # 与总量 / 总击键数 / 平均耗时 / 平均击键 / 平均修正次数 / 平均击键总数的区分。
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
                    "keyStrokeCount": 100,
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
                    "keyStrokeCount": 50,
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
        assert trend[-2]["avgKeyStrokeCount"] == 150.0
        assert trend[-1]["avgKeyStrokeCount"] == 50.0
        assert trend[-2]["peakKeyStrokeCount"] == 300.0
        assert trend[-1]["peakKeyStrokeCount"] == 50.0
        assert trend[-2]["avgCorrections"] == trend[-1]["avgCorrections"] == 5.0
        assert trend[-2]["peakCorrections"] == trend[-1]["peakCorrections"] == 5.0
        assert trend[-2]["avgKeyStroke"] == trend[-1]["avgKeyStroke"] == 10.0
        # 不是单场击键总数之和（第一天峰值 300.0、和 450；第二天峰值 50.0、和 150）、不是总击键数
        # （两天总击键数同为 30，峰值击键总数 300.0 与 50.0）、不是平均耗时
        # （两天峰值击键总数 300.0 与 50.0、平均耗时 60.0）、不是平均击键
        # （两天峰值击键总数 300.0 与 50.0、平均击键 10.0）、不是平均修正次数
        # （两天峰值击键总数 300.0 与 50.0、平均修正次数 5.0）、不是平均击键总数
        # （第一天峰值 300.0、均值 150.0；第二天峰值 50.0、均值 50.0）。
        assert trend[-2]["peakKeyStrokeCount"] != 450
        assert trend[-1]["peakKeyStrokeCount"] != 150
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["keyStrokes"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["keyStrokes"]
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgTime"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["avgTime"]
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgKeyStroke"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["avgKeyStroke"]
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgCorrections"]
        assert trend[-1]["peakKeyStrokeCount"] != trend[-1]["avgCorrections"]
        assert trend[-2]["peakKeyStrokeCount"] != trend[-2]["avgKeyStrokeCount"]
        assert trend[-1]["peakKeyStrokeCount"] == trend[-1]["avgKeyStrokeCount"]
        # 均值恒 ≤ 峰值恒 ≤ 总和（150.0 ≤ 300.0 ≤ 450.0；50.0 ≤ 50.0 ≤ 150.0）。
        assert (
            trend[-2]["avgKeyStrokeCount"] <= trend[-2]["peakKeyStrokeCount"] <= 450.0
        )
        assert (
            trend[-1]["avgKeyStrokeCount"] <= trend[-1]["peakKeyStrokeCount"] <= 150.0
        )

    def test_zero_when_no_records(self) -> None:
        trend = _gateway([]).get_trend("day")
        assert all(item["peakKeyStrokeCount"] == 0.0 for item in trend)
        assert all(item["correctChars"] == 0 for item in trend)

    def test_guards_invalid_sessions_and_zero_does_not_lower_peak(self) -> None:
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量
        # chars 的守卫相同——总量亦用 _safe_int 累加，见 ADR-253，
        # 非法场对总量与峰值均贡献 0；峰值取整 1 位小数；无有效场的周期为 0.0；字数为 0 的场仍计入收集——
        # 0 场不影响最大值（2026-07-07 两场 10 与 0，峰值 10.0；与均值不同，均值 5.0，
        # 本测试锁定该差异，见 ADR-351）。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-06 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": -5,
                },
                {
                    "date": "2026-07-06 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": "bad",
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
                    "keyStrokeCount": 10,
                },
                {
                    "date": "2026-07-07 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": 0,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": 10,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": 10,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 11,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": 11,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 8,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": 8,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-4]["peakKeyStrokeCount"] == 0.0
        assert trend[-3]["peakKeyStrokeCount"] == 10.0
        assert trend[-2]["peakKeyStrokeCount"] == 11.0
        assert trend[-1]["peakKeyStrokeCount"] == 8.0
        # 对照：同一批记录的总字数为 30 / 20 / 31 / 8——
        # 非法场贡献 0、合法场相加（2026-07-06 全非法 keyStrokeCount 故峰值 0.0，但字数仍为 30）；
        # 同一批记录的平均击键总数为 0.0 / 5.0 / 10.3 / 8.0——
        # 0 场拉低均值（5.0）但不影响最大值（10.0），与峰值正确字数同款峰值口径。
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
        assert trend[-4]["avgKeyStrokeCount"] == 0.0
        assert trend[-3]["avgKeyStrokeCount"] == 5.0
        assert trend[-2]["avgKeyStrokeCount"] == 10.3
        assert trend[-1]["avgKeyStrokeCount"] == 8.0
        # 峰值恒 ≥ 均值（10.0 ≥ 5.0、11.0 ≥ 10.3、8.0 ≥ 8.0）。
        assert trend[-3]["peakKeyStrokeCount"] >= trend[-3]["avgKeyStrokeCount"]
        assert trend[-2]["peakKeyStrokeCount"] >= trend[-2]["avgKeyStrokeCount"]
        assert trend[-1]["peakKeyStrokeCount"] >= trend[-1]["avgKeyStrokeCount"]

    def test_peak_key_stroke_count_clamps_negative_to_zero(self) -> None:
        # 单场 keyStrokeCount 为负值时钳制为 0 计入峰值（与总量 chars 同款守卫，
        # 见 ADR-253），不是负值：2026-07-09 两场 keyStrokeCount -5
        # 与 -10，计入峰值的两场为 0 与 0，峰值 0.0；未钳制的原值最大值
        # 为 -5.0，本测试锁定钳制后的 0.0（与未钳制区分）。
        # 2026-07-08 两场 -5 与 25：钳制后为 0 与 25，峰值 25.0——
        # 有正值场时钳制不改变最大值（未钳制最大值亦为 25.0），钳制只在
        # 全负场合改变峰值（0.0 而非 -5.0）。
        # 缺失 keyStrokeCount 视为 0（见非法场测试）。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": -5,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": 25,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": -5,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "speed": 60.0,
                    "keyStrokeCount": -10,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["peakKeyStrokeCount"] == 25.0
        assert trend[-1]["peakKeyStrokeCount"] == 0.0
        assert isinstance(trend[-1]["peakKeyStrokeCount"], float)
        assert trend[-2]["chars"] == 20
        assert trend[-2]["correctChars"] == 20
        assert trend[-1]["chars"] == 20
        assert trend[-1]["correctChars"] == 20
        # 峰值是钳制后原值的最大值（max(0, 0) = 0.0），与未钳制最大值 -5.0 不同。
        assert trend[-1]["peakKeyStrokeCount"] != -5.0
        # 峰值恒 ≥ 均值：2026-07-08 均值 12.5、峰值 25.0；2026-07-09 均值 0.0、峰值 0.0。
        assert trend[-2]["avgKeyStrokeCount"] == 12.5
        assert trend[-1]["avgKeyStrokeCount"] == 0.0
        assert trend[-2]["peakKeyStrokeCount"] >= trend[-2]["avgKeyStrokeCount"]
        assert trend[-1]["peakKeyStrokeCount"] >= trend[-1]["avgKeyStrokeCount"]

    def test_peak_bounds_peak_ge_mean_and_le_sum(self) -> None:
        # 峰值 ≥ 均值、峰值 ≤ 单场击键总数之和：单场周期里峰值即该场原值，
        # 也等于均值与总量；三场击键总数分别为 0、10、20，峰值 20.0、均值 10.0、总量 30.0；
        # 峰值与总量不同（20 ≠ 30），与均值不同（20 ≠ 10）。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 7.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "keyStrokeCount": 100,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 0,
                    "time": 0,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "keyStrokeCount": 0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 10,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "keyStrokeCount": 10,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 20,
                    "time": 20,
                    "wrongNum": 0,
                    "speed": 60.0,
                    "keyStrokeCount": 20,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["peakKeyStrokeCount"] == 100.0
        assert trend[-2]["avgKeyStrokeCount"] == 100.0
        assert trend[-2]["correctChars"] == 100
        assert trend[-2]["chars"] == 100
        assert trend[-2]["avgTime"] == 7.0
        assert trend[-2]["timeSeconds"] == 7.0
        assert trend[-2]["sessions"] == 1
        assert trend[-1]["peakKeyStrokeCount"] == 20.0
        assert trend[-1]["avgKeyStrokeCount"] == 10.0
        assert trend[-1]["correctChars"] == 30
        assert trend[-1]["chars"] == 30
        assert trend[-1]["avgTime"] == 10.0
        assert trend[-1]["timeSeconds"] == 30.0
        assert trend[-1]["sessions"] == 3
        # 峰值恒 ≥ 均值、恒 ≤ 单场击键总数之和（单场周期取等，多场周期严格小于总量）。
        assert trend[-2]["peakKeyStrokeCount"] >= trend[-2]["avgKeyStrokeCount"]
        assert trend[-1]["peakKeyStrokeCount"] >= trend[-1]["avgKeyStrokeCount"]
        assert trend[-2]["peakKeyStrokeCount"] <= 100.0
        assert trend[-1]["peakKeyStrokeCount"] <= 30.0
        assert trend[-1]["peakKeyStrokeCount"] != 30
        assert trend[-1]["peakKeyStrokeCount"] != 10.0
        assert trend[-2]["peakKeyStrokeCount"] == trend[-2]["avgKeyStrokeCount"]

    def test_max_helper_empty_is_zero_and_rounds_to_one_decimal(self) -> None:
        assert TypingHistoryGateway._max_key_stroke_count([]) == 0.0
        assert TypingHistoryGateway._max_key_stroke_count([300.0, 100.0]) == 300.0
        assert TypingHistoryGateway._max_key_stroke_count([50.0, 50.0, 50.0]) == 50.0
        assert TypingHistoryGateway._max_key_stroke_count([10.0, 10.0, 11.0]) == 11.0
        assert TypingHistoryGateway._max_key_stroke_count([0.0, 5.0]) == 5.0

    def test_peak_key_stroke_count_uses_key_stroke_counts_and_safe_int_sites(
        self,
    ) -> None:
        # 峰值击键总数复用各粒度 key_stroke_counts 收集列表（Phase 103 新增，
        # Phase 104 不新增收集、不新增 _safe_int 调用点），
        # 单场击键总数由历史记录 keyStrokeCount 原值直读，缺失 / 非法 / 负值由
        # _safe_int 钳制为 0；
        # _safe_int(r.get("keyStrokeCount")) 四处——四粒度各一处（收集）；
        # _safe_int(r.get("charNum")) 十七处——摘要五处加四粒度各三处（一处
        # chars 累加、一处 char_counts 收集、一处 correct_char_counts 收集）；
        # _safe_int(r.get("wrongNum")) 十七处——摘要五处加四粒度各三处（一处
        # correct_char_counts 收集、一处 errors 累加、一处 error_counts 收集）；
        # 新增 _max_key_stroke_count 辅助函数（定义一处加四粒度调用四处，共五处，置于 _mean_key_stroke_count 之后；
        # 四粒度出项均读 key_stroke_counts），_mean_key_stroke_count 仍为
        # 五处（定义一处加四粒度调用四处），平均正确字数仍由 _mean_correct_chars 算出
        # （五处），峰值正确字数仍由 _max_correct_chars 算出
        # （五处），峰值字数仍由 _max_chars 算出
        # （五处），平均字数仍由 _mean_chars 算出
        # （五处），峰值耗时仍由 _max_time 算出
        # （五处），平均耗时仍由 _mean_time 算出（五处），峰值标顶次数仍由 _max_biao_dings 算出（五处），
        # 平均标顶次数仍由 _mean_biao_dings 算出（五处），_safe_time_seconds 调用点仍为八处，
        # backspaceCount 守卫仍为四处，correctionCount 守卫仍为四处，
        # 与 ADR-355 记述一致——峰值击键总数不新增 backspaceCount /
        # correctionCount 收集，不新增 charNum / wrongNum 守卫调用点。
        gateway_source = _read(GATEWAY)
        assert gateway_source.count('self._safe_int(r.get("keyStrokeCount"))') == 4
        assert gateway_source.count('self._safe_int(r.get("charNum"))') == 17
        assert gateway_source.count('self._safe_int(r.get("wrongNum"))') == 17
        assert gateway_source.count("_max_key_stroke_count(") == 5
        assert (
            gateway_source.count('"peakKeyStrokeCount": self._max_key_stroke_count(')
            == 4
        )
        assert gateway_source.count("_mean_key_stroke_count(") == 5
        assert (
            gateway_source.count('"avgKeyStrokeCount": self._mean_key_stroke_count(')
            == 4
        )
        assert gateway_source.count("_max_correct_chars(") == 5
        assert gateway_source.count('"peakCorrectChars": self._max_correct_chars(') == 4
        assert gateway_source.count("_mean_correct_chars(") == 5
        assert gateway_source.count('"avgCorrectChars": self._mean_correct_chars(') == 4
        assert gateway_source.count("_max_chars(") == 5
        assert gateway_source.count('"peakChars": self._max_chars(') == 4
        assert gateway_source.count("_mean_chars(") == 5
        assert gateway_source.count('"avgChars": self._mean_chars(') == 4
        assert gateway_source.count('self._safe_int(r.get("backspaceCount"))') == 4
        assert gateway_source.count('self._safe_int(r.get("correctionCount"))') == 4
        assert gateway_source.count('self._safe_time_seconds(r.get("time"))') == 8
        assert gateway_source.count("_max_time(") == 5
        assert gateway_source.count("_mean_time(") == 5
        assert gateway_source.count("_max_biao_dings(") == 5
        assert gateway_source.count("_mean_biao_dings(") == 5
        assert gateway_source.count("_max_backspaces(") == 5
        assert gateway_source.count("_mean_backspaces(") == 5
        assert "daily_char_counts" in gateway_source
        assert "hourly_char_counts" in gateway_source
        assert "weekly_char_counts" in gateway_source
        assert "monthly_char_counts" in gateway_source
        assert "daily_correct_char_counts" in gateway_source
        assert "hourly_correct_char_counts" in gateway_source
        assert "weekly_correct_char_counts" in gateway_source
        assert "monthly_correct_char_counts" in gateway_source
        assert "daily_key_stroke_counts" in gateway_source
        assert "hourly_key_stroke_counts" in gateway_source
        assert "weekly_key_stroke_counts" in gateway_source
        assert "monthly_key_stroke_counts" in gateway_source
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

    def test_key_stroke_count_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场击键总数由历史记录直接落库的 keyStrokeCount 原值直读（与单场字数同款落库口径）：
        # 注册表 history_key 为 keyStrokeCount，build_history_record 的
        # 键集里有 keyStrokeCount；与单场字数同款，单场击键总数的 slice_key 为
        # key_stroke_count（分片快照收单场击键总数），故 build_slice_stats 含
        # key_stroke_count——逐周期 avgKeyStrokeCount 与 peakKeyStrokeCount 只进趋势图，不进快照与明细载体，
        # 单场击键总数本身进历史记录与分片快照。
        # 注：keyStrokeCount 注册项无 unit（Metric 默认空串），本测试不断言 unit。
        key_metric = next(m for m in METRICS if m.history_key == "keyStrokeCount")
        assert key_metric.slice_key == "key_stroke_count"
        assert key_metric.label == "键数"
        assert key_metric.history_precision is None
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=50,
                key_stroke_count=200,
                backspace_count=7,
                correction_count=7,
                biao_ding_count=20,
            ),
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
        assert record["keyStrokeCount"] == 200
        assert record["charNum"] == 100
        assert record["wrongNum"] == 50
        assert "avgKeyStrokeCount" not in record
        assert "peakKeyStrokeCount" not in record
        assert record["speed"] == 100.0
        slice_stats = build_slice_stats(ctx)
        assert slice_stats["key_stroke_count"] == 200
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 50
        assert "avgKeyStrokeCount" not in slice_stats
        assert "peakKeyStrokeCount" not in slice_stats


class TestTrendChartPeakKeyStrokeCountMetricGate:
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

    def test_peak_key_stroke_count_axis_max_and_label_format(self) -> None:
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
        # 峰值击键总数轴上限走自己的 max(5, ceil(max × 1.15))，
        # 与峰值字数同款轴底 5、峰值量纲，无 100 封顶；峰值击键总数为
        # 末位 else 分支，平均击键总数仍为 metricIndex === 42 显式分支，峰值正确字数仍为 metricIndex === 41 显式分支，平均正确字数仍为 metricIndex === 40 显式分支，峰值字数仍为 metricIndex === 39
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

    def test_peak_key_stroke_count_bar_label_and_values(self) -> None:
        code = _code(_read(TREND))
        # 柱标签：平均击键为 metricIndex === 22 显式分支、平均有效速度为
        # metricIndex === 23 显式分支、峰值有效速度为 metricIndex === 24
        # 显式分支、峰值正确率为 metricIndex === 25 显式分支、峰值打词率为
        # metricIndex === 26 显式分支、峰值键准为 metricIndex === 27
        # 显式分支、平均错字为 metricIndex === 28 显式分支、峰值错字为
        # metricIndex === 29 显式分支、平均修正为 metricIndex === 30 显式分支、峰值修正为 metricIndex === 31 显式分支、平均退格为 metricIndex === 32 显式分支、峰值退格为 metricIndex === 33 显式分支、平均标顶为 metricIndex === 34 显式分支、峰值标顶为 metricIndex === 35 显式分支、平均耗时为 metricIndex === 36 显式分支、峰值耗时为 metricIndex === 37 显式分支、平均字数为 metricIndex === 38 显式分支、峰值字数为 metricIndex === 39 显式分支、平均正确字数为 metricIndex === 40 显式分支、峰值正确字数为 metricIndex === 41 显式分支、平均击键总数为 metricIndex === 42 显式分支、末位 else 为峰值击键总数。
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
        # 绘图值：总击键总数读逐周期 totalKeyStrokeCount 原值，缺失以 0 兜底，
        # 末位 else 分支、无 metricIndex === 44 显式分支；峰值击键总数仍为
        # metricIndex === 43 显式分支，平均击键总数仍为 metricIndex === 42 显式分支，峰值正确字数仍为 metricIndex === 41 显式分支，平均正确字数仍为 metricIndex === 40 显式分支，峰值字数仍为 metricIndex === 39 显式分支，平均字数仍为 metricIndex === 38 显式分支，峰值耗时仍为 metricIndex === 37
        # 显式分支，平均耗时仍为 metricIndex === 36 显式分支，
        # 总击键总数绘图值在峰值击键总数绘图值之后。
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
        # 峰值击键总数系列用主色（峰值量纲，不另设专色），错误字仍用警示色，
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
        assert "id: trendRangeSelector" in code
        assert "currentIndex: 1" in code
        assert '["hour", "day", "week", "month"][currentIndex]' in code
        assert "appBridge.setTrendRange(range)" in code
        assert "function formatAxisLabel(item, index)" in code
        assert "displayData.length > 30 ? 0.45 : 0.72" in code
        assert "暂无趋势数据" in code

    def test_get_trend_docstring_lists_peak_key_stroke_count(self) -> None:
        gateway_source = _read(GATEWAY)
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
        # 网关各粒度复用 key_stroke_counts 收集列表；
        # 峰值击键总数由 _max_key_stroke_count 算出，平均击键总数仍由 _mean_key_stroke_count 算出，峰值正确字数仍由 _max_correct_chars 算出，平均正确字数仍由 _mean_correct_chars 算出，峰值字数仍由 _max_chars 算出，平均字数仍由 _mean_chars 算出，峰值耗时仍由 _max_time 算出，平均耗时仍由 _mean_time 算出，
        # 峰值标顶次数仍由 _max_biao_dings 算出，平均标顶次数仍由 _mean_biao_dings 算出。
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
        # 峰值击键总数项。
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
        assert "avgChars" not in code
        assert "peakChars" not in code
        assert "avgCorrectChars" not in code
        assert "peakCorrectChars" not in code
        assert "avgKeyStrokeCount" not in code
        assert "peakKeyStrokeCount" not in code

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
        # 趋势图，设置页按日趋势一行不动，avgChars 与 peakChars 与 avgCorrectChars 与 peakCorrectChars 与 avgKeyStrokeCount 与 peakKeyStrokeCount 不进该载体。
        assert "avgChars" not in _read(DAILY_REPORT)
        assert "peakChars" not in _read(DAILY_REPORT)
        assert "avgCorrectChars" not in _read(DAILY_REPORT)
        assert "peakCorrectChars" not in _read(DAILY_REPORT)
        assert "avgKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "peakKeyStrokeCount" not in _read(DAILY_REPORT)

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code
