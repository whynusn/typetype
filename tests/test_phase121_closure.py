"""Phase 121 完成宣告收口门禁（见 ADR-390）。

审计 Phase 121 的既定范围是否全部落地：part1（ADR-389：个人中心最近成绩表
第二十六列最慢字耗时——ProfileRecentResults 新增“最慢字耗时”列（表头末位、行末单元格），
单场 slowestCharTime 原值数值 1 位小数、单位“秒”，与耗时列同款秒量纲
（见 ADR-259）；缺失 / 非法由网关 `_safe_float` 在落库归一时
归为 0.0，负值不钳制、落库保留，显示侧以 "-" 兜底（与字准列同款，
见 ADR-379；0.0 可直显：无慢字的场记 0.0 是落库值本身，与速度同款，
见 ADR-259；空字场落库 0.0 直显 "0.0秒"，与字准列的空字场 100.0% 不同是
定义不同——最慢字耗时是“最卡单字耗时”，无慢字则无卡顿；字准是“正确占比”，
无字则全对）；不是耗时列——耗时是单场 time 总用时（见 ADR-259），最慢字
耗时是单场慢字条目中的最大单字平均耗时；不是峰值速度列——峰值速度是单场内
峰值速度（字/分，见 ADR-275），最慢字耗时计单字卡顿极值（秒）；不是
slowChars 明细——slowChars 是单场最慢 10 字明细（字，秒），最慢字耗时是
其最大秒数单值；数值上非空正常场最慢字耗时等于 slowChars 各条秒数的最大
值，但列是落库原值直显——与正确率列同款（正确率亦由 charNum /
wrongNum 派生仍独立成列，见 ADR-283），不是显示侧反推；缺失 / 非法 / 负值
口径与字准列同款、与有效字数列的 `_safe_int` 钳制为 0 不同（见 ADR-381）；
既有二十五列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动；本轮有后端改动——SessionStat 新增
slowest_char_time 属性（max(slow_chars 各条秒数），无慢字场 0.0，慢字条目
秒数 1 位小数，最慢字耗时不钳制上限），注册表末位新增 Metric（history_key 为
"slowestCharTime"、slice_key 为 "slowest_char_time"、label 为“最慢字耗时”、unit
为 "秒"、history_precision 取派生默认 2 位小数落库），网关 _normalize_record
补 _safe_float 归一，分片快照同步新增该键；TypingService.get_history_record
回写慢字条目进 score_data，使注册表取值与记录 slowChars 同源（未走
capture_slow_chars 的回退路径也在此回写）；趋势图不加指标：旧记录无此键、
归一为 0.0，若读落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount
旧记录口径同款，见 ADR-353）；本轮无趋势均值交叉核对——最慢字耗时不进趋势聚合，
趋势平均慢字耗时仍不设指标）。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 121 完成：门禁覆盖 ADR-389/390 各一篇、网关记录单场最慢字耗时落库口径（含鉴别例 1.2 秒 vs 3.5 秒、单场最慢字耗时 / 耗时 / 峰值速度区分、缺失 /
非法归一为 0.0、负值落库保留、0.0 可直显、趋势聚合不读落库最慢字耗时、注册表 history_key 为
slowestCharTime / slice_key 为 slowest_char_time / label 为“最慢字耗时”/
unit 为 "秒" / history_precision 为 2、build_history_record 含
slowestCharTime、build_slice_stats 含 slowest_char_time、回退路径
get_history_record 回写 slow_chars 使二者同源）、最近成绩表
二十六列表头顺序与最慢字耗时列宽 / 对齐 / 格式化 / 行末单元格、其余二十五列
与行为原样不动、快照下发链路（Bridge → ProfileSnapshot → ProfilePage →
ProfileRecentResults）与统计卡片十二卡与趋势图四十五指标与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 120 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与最慢字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场最慢字耗时列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非最慢字耗时，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“最慢字耗时”指标的
history_key 为 slowestCharTime、slice_key 为 slowest_char_time（单场
最慢字耗时进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-389）、unit
为 "秒"（秒量纲，见 metrics.py）、history_precision 为 2（派生默认，
与字准 / 键准 / 有效速度列同款，见 ADR-389）。

编号说明：Phase 121 的 ADR 是连续的——389（part1），本收口为 390。
Phase 127 演进（见 ADR-401）：趋势自此读落库 slowestCharTime 派生
avgSlowestCharTime，本收口 test_trend_does_not_read_slowest_char_time
已随之改为 test_trend_reads_slowest_char_time_as_avg；其余门禁不变。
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
from src.backend.domain.services.typing_service import TypingService
from src.backend.models.entity.session_stat import SessionStat

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
DAILY_REPORT = REPO_ROOT / "src/backend/domain/services/char_daily_report.py"
METRICS_PY = REPO_ROOT / "src/backend/domain/metrics.py"
SCORE_DTO = REPO_ROOT / "src/backend/models/dto/score_dto.py"
PART1_TEST = REPO_ROOT / "tests/test_phase121_part1_recent_results_slowest_char_time.py"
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


def _record(**fields):
    record = {"date": "2026-11-11 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _gateway(records):
    return TypingHistoryGateway(
        InMemoryTypingHistoryStore(records),
        today_provider=lambda: date(2026, 11, 11),
    )


class _StubSlowCharStatsService:
    """只提供 get_slow_entries 的桩：模拟未走 capture_slow_chars 的回退路径。"""

    def __init__(self, entries):
        self._entries = entries

    def get_slow_entries(
        self, text, threshold_ms=500.0, limit=10, phrase_positions=None
    ):
        return list(self._entries)


class TestPhase121Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(389)
        assert "最慢字耗时" in part1
        assert "slowestCharTime" in part1
        assert "Phase 121-part1" in part1
        closure = _read_adr(390)
        assert "完成" in closure
        assert "最慢字耗时" in closure
        assert "slowestCharTime" in closure
        assert "Phase 121" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "二十六列" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 121-part1 测试文件必须仍在"

    def test_architecture_declares_phase121_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 121 已收口完成" in arch
        assert "ADR-390" in arch


class TestGatewayRecordsCarrySlowestCharTime:
    def test_two_sessions_differing_in_slowest_char_time_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准：两场除慢字
        # 明细与最慢字耗时外同高——最慢字耗时即 max(slowChars 各条秒数）
        # （1.2 秒与 3.5 秒），最慢字耗时列把落库原值直接读出，不必逐行
        # 翻 slowChars 取最大值心算（与正确率列同款落库原值直显，见
        # ADR-283）。数值耦合不回避：两场 slowChars 明细亦不同（最慢条
        # 分别为 1.2 秒与 3.5 秒），因最慢字耗时由 slowChars 决定；但
        # 耗时（60.0 秒）与峰值速度（70.0 字/分）两场相同——耗时只计单场
        # 总用时、峰值速度只计单场内峰值速度，均与单字卡顿无关，见 ADR-389。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                wrongNum=5,
                peakSpeed=70.0,
                keyStrokeCount=300,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                peakCodeLength=1.8,
                codeLength=3.0,
                keyStroke=5.0,
                effectiveSpeed=95.0,
                accuracy=95.0,
                penalizedCharCount=75,
                keyAccuracy=91.67,
                correctionRate=5.0,
                backspaceRate=10.0,
                biaoDingRate=3.0,
                slowChars=[("测", 1.2), ("试", 0.8)],
                slowestCharTime=1.2,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                wrongNum=5,
                peakSpeed=70.0,
                keyStrokeCount=300,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                peakCodeLength=1.8,
                codeLength=3.0,
                keyStroke=5.0,
                effectiveSpeed=95.0,
                accuracy=95.0,
                penalizedCharCount=75,
                keyAccuracy=91.67,
                correctionRate=5.0,
                backspaceRate=10.0,
                biaoDingRate=3.0,
                slowChars=[("难", 3.5), ("测", 1.2)],
                slowestCharTime=3.5,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["correctionRate"] == records[1]["correctionRate"] == 5.0
        assert records[0]["backspaceCount"] == records[1]["backspaceCount"] == 10
        assert records[0]["backspaceRate"] == records[1]["backspaceRate"] == 10.0
        assert records[0]["wordTypingRate"] == records[1]["wordTypingRate"] == 40.0
        assert records[0]["peakKeyStroke"] == records[1]["peakKeyStroke"] == 6.2
        assert records[0]["peakCodeLength"] == records[1]["peakCodeLength"] == 1.8
        assert records[0]["codeLength"] == records[1]["codeLength"] == 3.0
        assert records[0]["keyStroke"] == records[1]["keyStroke"] == 5.0
        assert records[0]["keyStrokeCount"] == records[1]["keyStrokeCount"] == 300
        assert records[0]["wrongNum"] == records[1]["wrongNum"] == 5
        assert records[0]["accuracy"] == records[1]["accuracy"] == 95.0
        assert records[0]["effectiveSpeed"] == records[1]["effectiveSpeed"] == 95.0
        assert (
            records[0]["penalizedCharCount"] == records[1]["penalizedCharCount"] == 75
        )
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 91.67
        assert records[0]["biaoDingRate"] == records[1]["biaoDingRate"] == 3.0
        assert records[0]["slowestCharTime"] == 3.5
        assert records[1]["slowestCharTime"] == 1.2

    def test_missing_or_invalid_slowest_char_time_normalizes_to_zero(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 slowestCharTime 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 落库保留（不钳制，与字准列同款，
        # 见 ADR-379；与有效字数列的 _safe_int 钳制为 0 不同，见 ADR-381），
        # 显示侧以 "-" 兜底，不由网关钳制。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, slowestCharTime="bad"))
        gateway.append_record(_record(speed=80.0, slowestCharTime=None))
        gateway.append_record(_record(speed=80.0, slowestCharTime=-5.0))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0，
        # 负值落库保留 -5.0。
        assert [r["slowestCharTime"] for r in records] == [-5.0, 0.0, 0.0, 0.0]
        # 0.0 是落库值本身（无慢字的场记 0.0），可直显，见 ADR-259。
        gateway2 = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway2.append_record(_record(speed=80.0, slowestCharTime=0.0))
        assert gateway2.get_records(50)[0]["slowestCharTime"] == 0.0

    def test_slowest_char_time_is_not_session_time_or_peak_speed(self) -> None:
        # 最慢字耗时不是单场耗时、也不是峰值速度：耗时 60.0 秒、峰值速度
        # 70.0 字/分的场，最慢字耗时可为 1.2 秒（耗时计总用时、峰值速度
        # 计字/分、最慢字耗时计单字卡顿极值秒数，见 ADR-389）；无慢字的
        # 场最慢字耗时与 slowChars 同为空（0.0 / []）；也不是 slowChars
        # 明细本身——slowChars 是最慢 10 字明细，最慢字耗时是其最大秒数单值。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                slowChars=[("测", 1.2)],
                slowestCharTime=1.2,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                slowChars=[],
                slowestCharTime=0.0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                slowChars=[("难", 3.5)],
                slowestCharTime=3.5,
            )
        )
        records = gateway.get_records(50)
        assert [r["slowestCharTime"] for r in records] == [3.5, 0.0, 1.2]
        assert [r["slowChars"] for r in records] == [
            [("难", 3.5)],
            [],
            [("测", 1.2)],
        ]
        assert [r["time"] for r in records] == [60.0, 60.0, 60.0]
        assert [r["peakSpeed"] for r in records] == [70.0, 70.0, 70.0]

    def test_trend_reads_slowest_char_time_as_avg(self) -> None:
        # Phase 127-part1 起最慢字耗时进趋势聚合（见 ADR-401，本测试由
        # test_trend_does_not_read_slowest_char_time 随之改名）：趋势逐周期
        # 新增 avgSlowestCharTime——周期内各场 slowestCharTime 原值的均值
        # （两场 1.2 与 3.5 秒，均值 2.35 取整 1 位小数得 2.4），且是趋势
        # 项里唯一含 slowestCharTime 的键；周期字数均值仍由 charNum 派生
        # （两场各 100 字，avgChars 为 100.0），周期平均标顶次数仍由
        # biaoDingCount 原值派生（3 与 12 次，avgBiaoDings 为 7.5，
        # 见 ADR-337）；旧记录无此键、归一为 0.0，若含旧场会把周期均值
        # 拉低（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）。
        gateway = _gateway(
            [
                _record(
                    date="2026-11-11 10:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=5,
                    biaoDingCount=3,
                    biaoDingRate=3.0,
                    slowChars=[("测", 1.2), ("试", 0.8)],
                    slowestCharTime=1.2,
                ),
                _record(
                    date="2026-11-11 11:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=10,
                    biaoDingCount=12,
                    biaoDingRate=12.0,
                    slowChars=[("难", 3.5), ("测", 1.2)],
                    slowestCharTime=3.5,
                ),
            ]
        )
        trend = gateway.get_trend("day")
        assert [k for k in trend[-1] if "slowestchartime" in k.lower()] == [
            "avgSlowestCharTime"
        ]
        assert trend[-1]["avgSlowestCharTime"] == 2.4
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-1]["avgBiaoDings"] == 7.5
        records = gateway.get_records(50)
        # 直接入 store 的记录按存入顺序返回（与 append_record 的最新在前
        # 不同），故只断言集合，不锁定顺序。
        assert sorted(r["slowestCharTime"] for r in records) == [1.2, 3.5]
        assert sum(r["slowestCharTime"] for r in records) == 4.7

    def test_slowest_char_time_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场最慢字耗时由历史记录直接落库的 slowestCharTime 原值直读：
        # 注册表 history_key 为 slowestCharTime，build_history_record 的
        # 键集里有 slowestCharTime（Phase 124-part1 演进：注册表末位为
        # firstCharTime，slowestCharTime 为其前八位、历史记录倒数第九键）；
        # 单场最慢字耗时的 slice_key 为 slowest_char_time（与打词率列的 slice_key
        # 为 None 不同，见 ADR-389），故 build_slice_stats 同样含
        # slowest_char_time（在 slowChars 之前）。
        # 注：最慢字耗时注册项 label 为“最慢字耗时”、unit 为 "秒"、
        # history_precision 为 2（派生默认，见 ADR-389）；无逐周期平均 /
        # 峰值最慢字耗时指标；历史记录的 slowChars 明细由调用方随构建传入
        # （默认 []），不由 stat.slow_chars 派生，最慢字耗时单值才由
        # stat.slowest_char_time 取值（见 metrics.py）。
        metric = next(m for m in METRICS if m.history_key == "slowestCharTime")
        assert metric.slice_key == "slowest_char_time"
        assert metric.label == "最慢字耗时"
        assert metric.unit == "秒"
        assert metric.history_precision == 2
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
            ),
            peaks=PeakValues(speed=70.0, key_stroke=6.2, code_length=1.8),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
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
        assert "avgSlowestCharTime" not in record
        assert "peakSlowestCharTime" not in record
        # Phase 130-part1 演进：注册表末位新增 avgWrongStreak，历史记录
        # 末键随之变为 avgWrongStreak，avgCorrectStreak 为其前一位、
        # longestWrongStreak 为其前两位。
        assert list(record.keys())[-1] == "avgWrongStreak"
        assert list(record.keys())[-2] == "avgCorrectStreak"
        assert list(record.keys())[-3] == "longestWrongStreak"
        slice_stats = build_slice_stats(ctx)
        # 分片快照取未取整原值：max(1.5, 3.5) 恰为 3.5；slowest_char_time
        # 在 slowChars 之前（见 ADR-389 键顺序）。
        assert slice_stats["slowest_char_time"] == 3.5
        assert list(slice_stats.keys()).index("slowest_char_time") < list(
            slice_stats.keys()
        ).index("slowChars")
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
        assert "avgSlowestCharTime" not in slice_stats
        assert "peakSlowestCharTime" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 5
        assert slice_stats["backspace_count"] == 7
        # 空字场与条目未按耗时降序场：空字场记 0.0（无慢字则无卡顿），
        # 条目未按耗时降序时仍取最大值（不依赖首条）。
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).slowest_char_time == 0.0
        assert build_history_record(empty_ctx)["slowestCharTime"] == 0.0
        assert build_slice_stats(empty_ctx)["slowest_char_time"] == 0.0
        unsorted_ctx = MetricContext(
            stat=SessionStat(
                time=60.0, char_count=100, slow_chars=[("试", 3.5), ("测", 1.5)]
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(unsorted_ctx)["slowestCharTime"] == 3.5
        assert build_slice_stats(unsorted_ctx)["slowest_char_time"] == 3.5
        # 回退路径：未走 capture_slow_chars 时 get_history_record 内现算
        # slow_chars 后回写进 score_data，注册表取值与记录 slowChars
        # 读同一份慢字条目（见 ADR-389）；否则 slowestCharTime 恒 0.0
        # 而 slowChars 非空，记录自相矛盾。
        service = TypingService(
            char_stats_service=_StubSlowCharStatsService([("慢", 2.2)])
        )
        service_record = service.get_history_record()
        assert service_record["slowChars"] == [("慢", 2.2)]
        assert service_record["slowestCharTime"] == 2.2


class TestRecentResultsSlowestCharTimeColumnGate:
    def test_twenty_six_headers_in_order_with_slowest_char_time_last(self) -> None:
        code = _read(RECENT)
        assert "id: hSlowestCharTime" in code
        assert 'text: qsTr("最慢字耗时")' in code
        # 既有二十五列顺序不动，最慢字耗时列在标顶率之后、表头末位。
        # 注意 "id: hKeyStroke" 是 "id: hKeyStrokeCount" 的前缀，表头 id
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
        )

    def test_slowest_char_time_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hsc = code[code.index("id: hSlowestCharTime\n") :]
        assert "Layout.preferredWidth: 70" in hsc[:400]
        assert "horizontalAlignment: Text.AlignRight" in hsc[:400]

    def test_slowest_char_time_format_seconds_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatSlowestCharTime(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(1) + qsTr("秒");' in code

    def test_delegate_cell_reads_row_slowest_char_time_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatSlowestCharTime(rowData.slowestCharTime) : "-"'
            in code
        )
        # 行末单元格：标顶率单元格仍在最慢字耗时单元格之前。
        assert code.index("_formatBiaoDingRate(rowData.biaoDingRate)") < code.index(
            "_formatSlowestCharTime(rowData.slowestCharTime)"
        )

    def test_header_comment_lists_thirty_four_columns(self) -> None:
        code = _read(RECENT)
        assert (
            "表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / "
            "峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）"
        ) in code

    def test_format_function_defined_once_and_called_once(self) -> None:
        code = _read(RECENT)
        assert code.count("function _formatSlowestCharTime(value)") == 1
        # 定义一处 + 行末单元格调用一处，共两处；不在他处复用。
        assert code.count("_formatSlowestCharTime(") == 2

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatKeyStroke(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code
        assert "function _formatAccuracyValue(value)" in code
        assert "function _formatEffectiveSpeed(value)" in code
        assert "function _formatPenalizedCharCount(count)" in code
        assert "function _formatCorrectionRate(value)" in code
        assert "function _formatBackspaceRate(value)" in code
        assert "function _formatBiaoDingRate(value)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 最慢字耗时列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code

    def test_column_comment_names_phase121_part1(self) -> None:
        code = _read(RECENT)
        # 列段落注释与格式化函数注释各提一次 Phase 121-part1，共两处；
        # 最慢字耗时列的 ADR 归属见 ADR-389 与 ARCHITECTURE.md，不在 QML 注释里重复编号。
        assert code.count("Phase 121-part1") == 2
        assert "最慢字耗时列（Phase 121-part1）" in code
        assert "单场最慢字耗时显示（Phase 121-part1）" in code


class TestRecentResultsSnapshotChain:
    def test_recent_results_still_fed_from_snapshot_not_bridge(self) -> None:
        code = _read(RECENT)
        assert "property var typingHistoryRecords: []" in code
        assert "appBridge.typingHistoryRecords" not in code
        assert "typingHistoryRecords: profileSnapshot.typingHistoryRecords" in _code(
            _read(PAGE)
        )

    def test_snapshot_property_bridges_records_to_page(self) -> None:
        code = _code(_read(SNAPSHOT))
        assert "property var typingHistoryRecords: []" in code
        assert "typingHistoryRecords = appBridge.typingHistoryRecords" in code


class TestNeighbouringSurfacesUntouched:
    def test_score_text_peak_combo_and_key_stroke_summary_item_unchanged(
        self,
    ) -> None:
        # 成绩文本不走最近成绩表列：ScoreDTO 的峰值组合项仍为硬编码
        # “峰值 speed/keyStroke/codeLength”；成绩文本已有“击键”摘要项
        # （key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
        # （key="key_accuracy"，值取 score_data.keyAccuracy，计击键非计字符，
        # 与最慢字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言该两摘要项
        # 与峰值组合项原样不动，不给成绩文本加独立的单场最慢字耗时列；成绩文本
        # 已有“标顶”摘要项（key="biao_ding"，值取 score_data.biao_ding_count，
        # 计标顶次数非最慢字耗时，见 ADR-367），亦不是本轮新增——本收口只断言其
        # 原样不动；逐周期平均正确率 avgAccuracy 与逐周期峰值正确率 peakAccuracy
        # 亦不进成绩文本。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("peak", "峰值")' in code
        assert 'key="key_stroke",' in code
        assert 'label="击键",' in code
        assert 'value=getattr(score_data, "keyStroke", 0),' in code
        assert 'key="key_accuracy",' in code
        assert 'label="键准",' in code
        assert 'value=getattr(score_data, "keyAccuracy", 0),' in code
        assert 'key="backspaces",' in code
        assert 'label="退格",' in code
        assert 'value=getattr(score_data, "backspace_count", 0),' in code
        assert 'key="biao_ding",' in code
        assert 'label="标顶",' in code
        assert 'value=getattr(score_data, "biao_ding_count", 0),' in code
        # 全文件仅一处 camelCase keyStroke（即上述“击键”摘要项的值），
        # 无新增的击键可选项。
        assert code.count("keyStroke") == 1
        assert "avgKeyStroke" not in code
        assert "平均击键" not in code
        assert "keyStrokeCount" not in code
        assert "avgKeyStrokeCount" not in code
        assert "totalKeyStrokeCount" not in code
        # 最慢字耗时不进成绩文本：无独立的单场 slowestCharTime 字段与
        # “最慢字耗时”可选项；标顶率亦不进成绩文本（见 ADR-388）；退格率亦不进成绩文本（见 ADR-386）；回改率亦不进成绩文本（见 ADR-384）；有效字数亦不进成绩文本（见 ADR-382）；字准亦
        # 不进成绩文本（"accuracy" 带引号的精确形式；key_accuracy /
        # keyAccuracy 是既有的键准摘要项，计击键非计字符，不与字准混淆）。
        assert "slowestCharTime" not in code
        assert "slowest_char_time" not in code
        assert "最慢字耗时" not in code
        assert "avgSlowestCharTime" not in code
        assert "peakSlowestCharTime" not in code
        assert "biaoDingRate" not in code
        assert "biao_ding_rate" not in code
        assert "标顶率" not in code
        assert "avgBiaoDingRate" not in code
        assert "peakBiaoDingRate" not in code
        assert "backspaceRate" not in code
        assert "backspace_rate" not in code
        assert "退格率" not in code
        assert "avgBackspaceRate" not in code
        assert "peakBackspaceRate" not in code
        assert "correctionRate" not in code
        assert "correction_rate" not in code
        assert "回改率" not in code
        assert "avgCorrectionRate" not in code
        assert "peakCorrectionRate" not in code
        assert "penalizedCharCount" not in code
        assert "penalized_char_count" not in code
        assert "有效字数" not in code
        assert '"accuracy"' not in code
        assert "avgAccuracy" not in code
        assert "peakAccuracy" not in code
        assert "字准" not in code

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

    def test_trend_chart_forty_five_metrics_unchanged(self) -> None:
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

    def test_settings_daily_trend_untouched(self) -> None:
        # 设置页按日趋势只走 build_daily_totals 各分图：本轮只补个人中心
        # 最近成绩表，设置页按日趋势一行不动，最慢字耗时与逐周期平均 /
        # 峰值正确率不进该载体（char_daily_report.py 自有的
        # slowest_by_avg_ms 是按日单字榜单口径，与单场 slowestCharTime
        # 无关，不在本断言之列）。
        assert "slowestCharTime" not in _read(DAILY_REPORT)
        assert "slowest_char_time" not in _read(DAILY_REPORT)
        assert "avgSlowestCharTime" not in _read(DAILY_REPORT)
        assert "peakSlowestCharTime" not in _read(DAILY_REPORT)
        assert "biaoDingRate" not in _read(DAILY_REPORT)
        assert "biao_ding_rate" not in _read(DAILY_REPORT)
        assert "avgBiaoDingRate" not in _read(DAILY_REPORT)
        assert "peakBiaoDingRate" not in _read(DAILY_REPORT)
        assert "backspaceRate" not in _read(DAILY_REPORT)
        assert "backspace_rate" not in _read(DAILY_REPORT)
        assert "avgBackspaceRate" not in _read(DAILY_REPORT)
        assert "peakBackspaceRate" not in _read(DAILY_REPORT)
        assert "correctionRate" not in _read(DAILY_REPORT)
        assert "correction_rate" not in _read(DAILY_REPORT)
        assert "avgCorrectionRate" not in _read(DAILY_REPORT)
        assert "peakCorrectionRate" not in _read(DAILY_REPORT)
        assert "penalizedCharCount" not in _read(DAILY_REPORT)
        assert "penalized_char_count" not in _read(DAILY_REPORT)
        assert "avgPenalizedCharCount" not in _read(DAILY_REPORT)
        assert "peakPenalizedCharCount" not in _read(DAILY_REPORT)
        assert "accuracy" not in _read(DAILY_REPORT)
        assert "avgAccuracy" not in _read(DAILY_REPORT)
        assert "peakAccuracy" not in _read(DAILY_REPORT)
        assert "effectiveSpeed" not in _read(DAILY_REPORT)
        assert "avgEffectiveSpeed" not in _read(DAILY_REPORT)
        assert "peakEffectiveSpeed" not in _read(DAILY_REPORT)
        assert "peakCodeLength" not in _read(DAILY_REPORT)
        assert "avgPeakCodeLength" not in _read(DAILY_REPORT)
        assert "peakCodeLengthCount" not in _read(DAILY_REPORT)
        assert "codeLength" not in _read(DAILY_REPORT)
        assert "peakKeyStroke" not in _read(DAILY_REPORT)
        assert "avgPeakKeyStroke" not in _read(DAILY_REPORT)
        assert "keyStroke" not in _read(DAILY_REPORT)
        assert "wordTypingRate" not in _read(DAILY_REPORT)
        assert "avgWordTypingRate" not in _read(DAILY_REPORT)
        assert "peakWordTypingRate" not in _read(DAILY_REPORT)
        assert "backspaces" not in _read(DAILY_REPORT)
        assert "avgBackspaces" not in _read(DAILY_REPORT)
        assert "peakBackspaces" not in _read(DAILY_REPORT)
        assert "avgChars" not in _read(DAILY_REPORT)
        assert "peakChars" not in _read(DAILY_REPORT)
        assert "avgCorrectChars" not in _read(DAILY_REPORT)
        assert "peakCorrectChars" not in _read(DAILY_REPORT)
        assert "avgKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "peakKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "totalKeyStrokeCount" not in _read(DAILY_REPORT)

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code

    def test_recent_results_does_not_instantiate_other_components(self) -> None:
        code = _code(_read(RECENT))
        assert "ProfileTrendChart {" not in code
        assert "ProfileStatsCards {" not in code
        assert "ProfileSnapshot {" not in code
