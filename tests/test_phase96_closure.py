"""Phase 96 完成宣告收口门禁（见 ADR-340）。

审计 Phase 96 的既定范围是否全部落地：part1（ADR-339：个人中心趋势图
峰值标顶次数系列——网关趋势四粒度逐周期新增 peakBiaoDings：周期内
各场 biaoDingCount 原值的最大值，取整 1 位小数；无有效场的周期 0.0；
不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数
biaoDings——biaoDings 是各场 biaoDingCount 原值的和（见 ADR-295），
峰值标顶次数是各场标顶次数的最坏水平；也不是平均标顶次数本身——
平均标顶次数是周期内各场 biaoDingCount 原值的均值，峰值标顶次数是
周期内各场 biaoDingCount 原值的最大值；与逐周期 peakBackspaces
同款峰值口径（见 ADR-335），仅字段不同；缺失 / 非法 / 负值由 _safe_int 钳制为 0
不影响最大值，与总量 biaoDings 的 isinstance ≥ 0 守卫不同——总量跳过非法场，
峰值计入钳制后的 0；0 不影响最大值——biaoDingCount 记 0 是落库值本身
（未标顶的场），与峰值退格同款，见 ADR-335；与平均标顶次数守卫同款，
见 ADR-337；与平均标顶次数口径有一处不同：0 场不拉低峰值（见 ADR-337），
拉低均值，本收口测试锁定该差异；峰值 ≥ 均值、峰值 ≤ 总量（单场全为 0 的周期除外，峰值 0.0 ≤ 总量 0）；
复用 Phase 95 已收集的各粒度 *_biao_ding_counts 列表
（四粒度各一处 _safe_int(r.get("biaoDingCount"))），不新增收集、
不新增 _safe_int 调用点；新增 _max_biao_dings 辅助函数（置于 _mean_biao_dings 之后）；
单场 biaoDingCount 由历史记录直接落库
（注册表 history_key 为 biaoDingCount 的“标顶”指标，见 metrics.py），
网关内直接读原值，不由 charNum / wrongNum 派生比值；趋势项键集恰五十一项；
ProfileTrendChart 指标切换补第三十六项“峰值标顶”（轴上限
max(5, ceil(max × 1.15))、刻度一位小数、柱色主色）；范围切换与横轴标签
与无数据占位均不动；Bridge / 快照 / 页面零改动；get_trend docstring
顺手补全峰值标顶次数一项。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 96 完成：门禁覆盖 ADR-339/340 各一篇、网关四粒度
五十一键与峰值标顶次数最大值口径（含鉴别例 7.0 vs 14.0、非总标顶次数、
非平均标顶次数、非峰值错误字数、非平均击键、守卫与 0 不拉低峰值与
字数为 0 的场仍计入、峰值 ≥ 均值且峰值 ≤ 总量、复用 biao_ding_counts 收集与
_max_biao_dings 调用点为五处、_safe_int 调用点仍为四处、
backspaceCount 与 correctionCount 守卫仍为四处、wrongNum 守卫仍为十三处）、
单场标顶次数落库历史记录与分片快照（与单场正确率不落库不同；与退格不同，
标顶次数的 slice_key 为 None，故分片快照既不含 biao_ding_count
也不含 biaoDingCount）、趋势图四十九指标顺序与峰值标顶轴上限 /
刻度 / 柱标签 / 绘图值、其余四十八指标原样不动、快照下发链路与
统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：metrics.py 注册表标顶次数的 history_key 仍为 biaoDingCount，slice_key
仍为 None，本轮只读趋势展示，不给历史记录补字段；注册表 label
“标顶”不动——单场标顶次数不是新口径，本轮不重复改。

编号说明：Phase 96 的 ADR 是连续的——339（part1），本收口为 340。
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
PART1_TEST = REPO_ROOT / "tests/test_phase96_part1_profile_trend_peak_biao_dings.py"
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

# Phase 96-part1 鉴别例（见 ADR-339）：两天字数同为 200、总耗时同为 200.0、
# 周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为
# 100、平均码长同为 2.00、平均打词率同为 50.0、峰值码长（最小值）同为 1.50、
# 平均峰值码长同为 1.50、峰值速度同为 120.0、平均峰值速度同为 120.0、峰值击键同为 12.0、平均峰值击键同为
# 12.0、平均击键同为 10.0、平均正确率同为 50.0、平均有效速度同为 50.0、
# 峰值有效速度同为 50.0、峰值正确率同为 50.0、峰值打词率同为 50.0、平均键准同为
# 80.0、峰值键准同为 100.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、
# 峰值退格次数同为 7.0、总标顶次数同为 14、平均标顶次数同为 7.0、平均错误字数同为 50.0、
# 峰值错误字数同为 50.0，一天两场单场标顶次数均为 7、
# 一天两场单场标顶次数分别为 14 与 0，三十一柱同高，
# peakBiaoDings 7.0 与 14.0 不再同高。
DISCRIMINATION_RECORDS = [
    {
        "date": "2026-07-08 10:00:00",
        "charNum": 100,
        "time": 100.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 100.0,
        "keyStroke": 10.0,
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
        "time": 100.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 60.0,
        "keyStroke": 10.0,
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
        "time": 100.0,
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 100.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 7,
        "biaoDingCount": 14,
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
        "wrongNum": 50,
        "speed": 100.0,
        "keyAccuracy": 60.0,
        "keyStroke": 10.0,
        "correctionCount": 7,
        "backspaceCount": 7,
        "biaoDingCount": 0,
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


class TestPhase96Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(339)
        assert "峰值标顶次数" in part1
        assert "peakBiaoDings" in part1
        assert "Phase 96-part1" in part1
        closure = _read_adr(340)
        assert "完成" in closure
        assert "峰值标顶次数" in closure
        assert "peakBiaoDings" in closure
        assert "Phase 96" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "三十六指标" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 96-part1 测试文件必须仍在"

    def test_architecture_declares_phase96_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 96 已收口完成" in arch
        assert "ADR-340" in arch


class TestPeakBiaoDingsMaxSemantics:
    def test_four_granularities_carry_38_key_set(self) -> None:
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

    def test_discrimination_two_days_7_0_vs_14_0(self) -> None:
        trend = _gateway(DISCRIMINATION_RECORDS).get_trend("day")
        assert trend[-2]["chars"] == trend[-1]["chars"] == 200
        assert trend[-2]["timeSeconds"] == trend[-1]["timeSeconds"] == 200.0
        assert trend[-2]["accuracy"] == trend[-1]["accuracy"] == 50.0
        assert trend[-2]["speed"] == trend[-1]["speed"] == 100.0
        assert trend[-2]["maxSpeed"] == trend[-1]["maxSpeed"] == 100.0
        assert trend[-2]["errorChars"] == trend[-1]["errorChars"] == 100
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
            trend[-2]["peakEffectiveSpeed"] == trend[-1]["peakEffectiveSpeed"] == 50.0
        )
        assert trend[-2]["peakAccuracy"] == trend[-1]["peakAccuracy"] == 50.0
        assert (
            trend[-2]["peakWordTypingRate"] == trend[-1]["peakWordTypingRate"] == 50.0
        )
        assert trend[-2]["keyAccuracy"] == trend[-1]["keyAccuracy"] == 80.0
        assert trend[-2]["peakKeyAccuracy"] == trend[-1]["peakKeyAccuracy"] == 100.0
        assert trend[-2]["corrections"] == trend[-1]["corrections"] == 14
        assert trend[-2]["avgCorrections"] == trend[-1]["avgCorrections"] == 7.0
        assert trend[-2]["peakCorrections"] == trend[-1]["peakCorrections"] == 7.0
        assert trend[-2]["backspaces"] == trend[-1]["backspaces"] == 14
        assert trend[-2]["avgBackspaces"] == trend[-1]["avgBackspaces"] == 7.0
        assert trend[-2]["peakBackspaces"] == trend[-1]["peakBackspaces"] == 7.0
        assert trend[-2]["avgErrorChars"] == trend[-1]["avgErrorChars"] == 50.0
        assert trend[-2]["peakErrorChars"] == trend[-1]["peakErrorChars"] == 50.0
        assert trend[-2]["sessions"] == trend[-1]["sessions"] == 2
        assert trend[-2]["biaoDings"] == trend[-1]["biaoDings"] == 14
        assert trend[-2]["avgBiaoDings"] == trend[-1]["avgBiaoDings"] == 7.0
        assert trend[-2]["peakBiaoDings"] == 7.0
        assert trend[-1]["peakBiaoDings"] == 14.0
        assert isinstance(trend[-1]["peakBiaoDings"], float)
        # 不是总标顶次数：两天总标顶次数同为 14，峰值标顶次数 7.0 与 14.0 不同。
        assert trend[-2]["peakBiaoDings"] != trend[-2]["biaoDings"]
        # 不是平均标顶次数：两天平均标顶次数同为 7.0，峰值标顶次数 7.0 与 14.0 不同。
        assert trend[-1]["peakBiaoDings"] != trend[-1]["avgBiaoDings"]
        # 峰值 ≥ 均值、峰值 ≤ 总量。
        assert trend[-2]["peakBiaoDings"] >= trend[-2]["avgBiaoDings"]
        assert trend[-1]["peakBiaoDings"] >= trend[-1]["avgBiaoDings"]
        assert trend[-2]["peakBiaoDings"] <= trend[-2]["biaoDings"]
        assert trend[-1]["peakBiaoDings"] <= trend[-1]["biaoDings"]

    def test_peak_biao_dings_is_not_total_or_mean_or_peak_error_chars_or_avg_key_stroke(
        self,
    ) -> None:
        # 峰值标顶次数是各场 biaoDingCount 原值的最大值，不是总量，也不是
        # 平均标顶次数、不是峰值错误字数、不是平均击键：
        # 两天周期速度同为 60.0、平均正确率同为 50.0、
        # 平均有效速度同为 30.0、平均错误字数同为 50.0、平均击键同为 10.0、
        # 总标顶次数同为 12，一天三场单场标顶次数为 3、9、0、一天四场
        # 单场标顶次数为 3、9、0、0，speed 与 avgAccuracy 与
        # avgEffectiveSpeed 与 avgErrorChars 与 avgKeyStroke 与 biaoDings
        # 同高，peakBiaoDings 同为 9.0，而 avgBiaoDings 4.0 与 3.0 不同——
        # 0 场拉低均值，不拉低峰值；峰值只取单场最大值。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 3,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 9,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 0,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 3,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 9,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 0,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
                {
                    "date": "2026-07-09 13:00:00",
                    "charNum": 100,
                    "speed": 60.0,
                    "wrongNum": 50,
                    "keyAccuracy": 50.0,
                    "keyStroke": 10.0,
                    "correctionCount": 5,
                    "backspaceCount": 5,
                    "biaoDingCount": 0,
                    "codeLength": 2.0,
                    "wordTypingRate": 50.0,
                    "peakSpeed": 100.0,
                    "peakKeyStroke": 12.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["speed"] == trend[-1]["speed"] == 60.0
        assert trend[-2]["avgAccuracy"] == trend[-1]["avgAccuracy"] == 50.0
        assert trend[-2]["avgEffectiveSpeed"] == trend[-1]["avgEffectiveSpeed"] == 30.0
        assert trend[-2]["avgErrorChars"] == trend[-1]["avgErrorChars"] == 50.0
        assert trend[-2]["avgKeyStroke"] == trend[-1]["avgKeyStroke"] == 10.0
        assert trend[-2]["biaoDings"] == trend[-1]["biaoDings"] == 12
        assert trend[-2]["peakBiaoDings"] == trend[-1]["peakBiaoDings"] == 9.0
        assert trend[-2]["avgBiaoDings"] == 4.0
        assert trend[-1]["avgBiaoDings"] == 3.0
        assert trend[-2]["avgCorrections"] == trend[-1]["avgCorrections"] == 5.0
        assert trend[-2]["peakCorrections"] == trend[-1]["peakCorrections"] == 5.0
        assert trend[-2]["avgBackspaces"] == trend[-1]["avgBackspaces"] == 5.0
        assert trend[-2]["peakBackspaces"] == trend[-1]["peakBackspaces"] == 5.0
        # 不是总量（第一天峰值 9.0、总量 12）、不是平均标顶次数
        # （第一天峰值 9.0、平均标顶次数 4.0）、不是峰值错误字数
        # （两天峰值标顶次数 9.0、峰值错误字数 50.0）、不是平均击键
        # （两天峰值标顶次数 9.0、平均击键 10.0）。
        assert trend[-2]["peakBiaoDings"] != trend[-2]["biaoDings"]
        assert trend[-2]["peakBiaoDings"] != trend[-2]["avgBiaoDings"]
        assert trend[-1]["peakBiaoDings"] != trend[-1]["peakErrorChars"]
        assert trend[-1]["peakBiaoDings"] != trend[-1]["avgKeyStroke"]
        # 峰值 ≥ 均值、峰值 ≤ 总量。
        assert trend[-2]["peakBiaoDings"] >= trend[-2]["avgBiaoDings"]
        assert trend[-1]["peakBiaoDings"] >= trend[-1]["avgBiaoDings"]
        assert trend[-2]["peakBiaoDings"] <= trend[-2]["biaoDings"]
        assert trend[-1]["peakBiaoDings"] <= trend[-1]["biaoDings"]

    def test_zero_when_no_records(self) -> None:
        trend = _gateway([]).get_trend("day")
        assert all(item["peakBiaoDings"] == 0.0 for item in trend)
        assert all(item["chars"] == 0 for item in trend)

    def test_guards_invalid_sessions_and_zero_does_not_lower_peak(self) -> None:
        # 缺失 / 非法 / 负值由 _safe_int 钳制为 0，不影响最大值，与总量 biaoDings
        # 的 isinstance ≥ 0 守卫不同——总量跳过非法场，峰值计入钳制后的 0，
        # 见 ADR-339；0.0 是合法原值、不拉低峰值；峰值取整 1 位小数；
        # 无有效场的周期为 0.0；字数为 0 的场仍计入——标顶次数收集无字数守卫
        # （与打词率不同，打词率在无字场上无定义，见 ADR-301），本测试锁定该差异；
        # 与平均标顶次数守卫有一处不同：0 场拉低均值（见 ADR-337），不拉低峰值，
        # 本测试锁定该差异。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-06 10:00:00",
                    "charNum": 10,
                    "biaoDingCount": -5,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-06 11:00:00",
                    "charNum": 10,
                    "biaoDingCount": "bad",
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-06 12:00:00",
                    "charNum": 10,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-07 10:00:00",
                    "charNum": 10,
                    "biaoDingCount": 10,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-07 11:00:00",
                    "charNum": 10,
                    "biaoDingCount": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "biaoDingCount": 10,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 10,
                    "biaoDingCount": 10,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-08 12:00:00",
                    "charNum": 10,
                    "biaoDingCount": 11,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 0,
                    "biaoDingCount": 8,
                    "speed": 60.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-4]["peakBiaoDings"] == 0.0
        assert trend[-3]["peakBiaoDings"] == 10.0
        assert trend[-2]["peakBiaoDings"] == 11.0
        assert trend[-1]["peakBiaoDings"] == 8.0
        # 对照：同一批记录的平均标顶次数为 0.0 / 5.0 / 10.3 / 8.0——
        # 0 场拉低均值（5.0），不拉低峰值（10.0）；总量口径对照：非法场跳过、
        # 合法场相加（2026-07-06 全非法故为 0，2026-07-08 为 31）。
        assert trend[-4]["avgBiaoDings"] == 0.0
        assert trend[-3]["avgBiaoDings"] == 5.0
        assert trend[-2]["avgBiaoDings"] == 10.3
        assert trend[-1]["avgBiaoDings"] == 8.0
        assert trend[-4]["biaoDings"] == 0
        assert trend[-3]["biaoDings"] == 10
        assert trend[-2]["biaoDings"] == 31
        assert trend[-1]["biaoDings"] == 8
        # 峰值 ≥ 均值、峰值 ≤ 总量（单场全为 0 的周期除外，峰值 0.0 ≤ 总量 0）。
        assert trend[-3]["peakBiaoDings"] >= trend[-3]["avgBiaoDings"]
        assert trend[-2]["peakBiaoDings"] >= trend[-2]["avgBiaoDings"]
        assert trend[-3]["peakBiaoDings"] <= trend[-3]["biaoDings"]
        assert trend[-2]["peakBiaoDings"] <= trend[-2]["biaoDings"]

    def test_peak_bounds_peak_ge_mean_and_le_total(self) -> None:
        # 峰值 ≥ 均值、峰值 ≤ 总量：单场周期里峰值即该场原值，
        # 也等于均值与总量；三场标顶次数分别为 0、10、20，峰值 20.0、均值 10.0、总量 30。
        gateway = _gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "biaoDingCount": 7,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "biaoDingCount": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 100,
                    "biaoDingCount": 10,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 100,
                    "biaoDingCount": 20,
                    "speed": 60.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["peakBiaoDings"] == 7.0
        assert trend[-2]["avgBiaoDings"] == 7.0
        assert trend[-2]["biaoDings"] == 7
        assert trend[-2]["sessions"] == 1
        assert trend[-1]["peakBiaoDings"] == 20.0
        assert trend[-1]["avgBiaoDings"] == 10.0
        assert trend[-1]["biaoDings"] == 30
        assert trend[-1]["sessions"] == 3
        assert trend[-2]["peakBiaoDings"] >= trend[-2]["avgBiaoDings"]
        assert trend[-1]["peakBiaoDings"] >= trend[-1]["avgBiaoDings"]
        assert trend[-2]["peakBiaoDings"] <= trend[-2]["biaoDings"]
        assert trend[-1]["peakBiaoDings"] <= trend[-1]["biaoDings"]

    def test_max_helper_empty_is_zero_and_rounds_to_one_decimal(self) -> None:
        assert TypingHistoryGateway._max_biao_dings([]) == 0.0
        assert TypingHistoryGateway._max_biao_dings([7.0, 7.0]) == 7.0
        assert TypingHistoryGateway._max_biao_dings([14.0, 0.0]) == 14.0
        assert TypingHistoryGateway._max_biao_dings([10.0, 10.0, 11.0]) == 11.0
        assert TypingHistoryGateway._max_biao_dings([25.0, 25.0, 25.0, 25.0]) == 25.0

    def test_peak_reuses_biao_ding_counts_and_safe_int_sites(self) -> None:
        # 峰值标顶次数复用 Phase 95 各粒度 biao_ding_counts 收集列表
        # （四粒度各一处 _safe_int 收集），不新增收集、不新增 _safe_int
        # 调用点；新增 _max_biao_dings 辅助函数（定义一处加四粒度调用四处，
        # 共五处，置于 _mean_biao_dings 之后；四粒度出项均读 biao_ding_counts），
        # backspaceCount 守卫仍为四处，correctionCount 守卫仍为四处，
        # wrongNum 守卫仍为十三处，与 ADR-339 记述一致——峰值标顶次数
        # 不新增 backspaceCount / correctionCount / wrongNum 收集。
        gateway_source = _read(GATEWAY)
        assert gateway_source.count('self._safe_int(r.get("biaoDingCount"))') == 4
        assert gateway_source.count("_max_biao_dings(") == 5
        assert gateway_source.count('"peakBiaoDings": self._max_biao_dings(') == 4
        assert gateway_source.count("_mean_biao_dings(") == 5
        assert gateway_source.count('"avgBiaoDings": self._mean_biao_dings(') == 4
        assert gateway_source.count('self._safe_int(r.get("backspaceCount"))') == 4
        assert gateway_source.count('self._safe_int(r.get("correctionCount"))') == 4
        assert gateway_source.count('self._safe_int(r.get("wrongNum"))') == 17
        assert "daily_biao_ding_counts" in gateway_source
        assert "hourly_biao_ding_counts" in gateway_source
        assert "weekly_biao_ding_counts" in gateway_source
        assert "monthly_biao_ding_counts" in gateway_source
        assert "_mean_backspaces" in gateway_source
        assert "_max_backspaces" in gateway_source
        assert gateway_source.index("def _mean_biao_dings") < gateway_source.index(
            "def _max_biao_dings"
        )

    def test_biao_ding_count_is_persisted_to_history(self) -> None:
        # 单场标顶次数由历史记录直接落库（与单场正确率不落库不同）：
        # 注册表 history_key 为 biaoDingCount，build_history_record 的
        # 键集里有 biaoDingCount；与退格不同，标顶次数的 slice_key 为
        # None（计数类分片快照不收标顶次数），故 build_slice_stats 既不含
        # biao_ding_count 也不含 biaoDingCount——逐周期 peakBiaoDings
        # 只进趋势图，不进快照与明细载体，单场标顶次数本身亦不进分片快照。
        metric = next(m for m in METRICS if m.history_key == "biaoDingCount")
        assert metric.slice_key is None
        assert metric.label == "标顶"
        assert metric.unit == ""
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
        assert record["biaoDingCount"] == 20
        assert record["speed"] == 100.0
        slice_stats = build_slice_stats(ctx)
        assert "biao_ding_count" not in slice_stats
        assert "biaoDingCount" not in slice_stats


class TestTrendChartPeakBiaoDingsMetricGate:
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

    def test_peak_biao_dings_axis_max_and_label_format(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxAvgBackspaces" in code
        assert "Number(displayData[i].avgBackspaces)" in code
        assert "property real maxPeakBackspaces" in code
        assert "Number(displayData[i].peakBackspaces)" in code
        assert "property real maxAvgBiaoDings" in code
        assert "Number(displayData[i].avgBiaoDings)" in code
        assert "property real maxPeakBiaoDings" in code
        assert "Number(displayData[i].peakBiaoDings)" in code
        # 峰值最长连对轴上限走自己的 max(5, ceil(max × 1.15))，
        # 与平均最长连错同款轴底 5、峰值量纲，无 100 封顶；平均最长连错仍为
        # metricIndex === 47 显式分支，平均最长连对仍为 metricIndex === 46
        # 显式分支，峰值最长连对为末位 else 分支；峰值键准仍为
        # metricIndex === 27 显式分支。
        assert "Math.max(5, Math.ceil(maxAvgBiaoDings * 1.15))" in code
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

    def test_peak_biao_dings_bar_label_and_values(self) -> None:
        code = _code(_read(TREND))
        # 柱标签：平均击键为 metricIndex === 22 显式分支、平均有效速度为
        # metricIndex === 23 显式分支、峰值有效速度为 metricIndex === 24
        # 显式分支、峰值正确率为 metricIndex === 25 显式分支、峰值打词率为
        # metricIndex === 26 显式分支、峰值键准为 metricIndex === 27
        # 显式分支、平均错字为 metricIndex === 28 显式分支、峰值错字为
        # metricIndex === 29 显式分支、平均修正为 metricIndex === 30 显式分支、峰值修正为 metricIndex === 31 显式分支、平均退格为 metricIndex === 32 显式分支、峰值退格为 metricIndex === 33 显式分支、平均标顶为 metricIndex === 34 显式分支、峰值标顶为 metricIndex === 35 显式分支、平均耗时为 metricIndex === 36 显式分支、峰值耗时为 metricIndex === 37 显式分支、平均字数为 metricIndex === 38 显式分支、末位 else 为峰值字数。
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
        # metricIndex === 43 显式分支，平均击键总数仍为 metricIndex === 42
        # 显式分支，总击键总数绘图值在峰值击键总数绘图值之后。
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
        # 平均标顶系列用主色（均值量纲，不另设专色），错误字仍用警示色，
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

    def test_get_trend_docstring_lists_peak_biao_dings(self) -> None:
        gateway_source = _read(GATEWAY)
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
        # 网关各粒度复用 biao_ding_counts 收集列表；
        # 峰值标顶次数由 _max_biao_dings 算出，平均标顶次数仍由 _mean_biao_dings 算出。
        assert "biao_ding_counts" in gateway_source
        assert "daily_biao_ding_counts" in gateway_source
        assert "hourly_biao_ding_counts" in gateway_source
        assert "weekly_biao_ding_counts" in gateway_source
        assert "monthly_biao_ding_counts" in gateway_source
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
        # 峰值标顶项。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("peak", "峰值")' in code
        assert "峰值标顶" not in code
        assert "peakBiaoDings" not in code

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
        # 趋势图，设置页按日趋势一行不动，peakBiaoDings 与
        # biaoDingCount 不进该载体。
        assert "peakBiaoDings" not in _read(DAILY_REPORT)
        assert "biaoDingCount" not in _read(DAILY_REPORT)

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code
