"""Phase 125 完成宣告收口门禁（见 ADR-398）。

审计 Phase 125 的既定范围是否全部落地：part1（ADR-397：个人中心最近成绩表
第三十列最快字耗时——ProfileRecentResults 新增“最快字耗时”列（表头末位、行末单元格），
单场 fastestCharTime 原值数值 2 位小数、单位“秒”，与最慢字耗时列同款秒数量纲
（见 ADR-389）；缺失 / 非法由网关 `_safe_float` 在落库归一时
归 0.0，负值落库保留、显示侧兜底（与首字耗时列同款，见 ADR-395；0.0 是
“未测得”哨兵，显示侧以 "-" 兜底，与首字耗时列同款，见 ADR-395，与最慢字耗时列
0.0 可直显不同，见 ADR-389）；精度是关键口径：最快字值落在 0.0–0.5 秒区间，
1 位小数会把真实 0.04 秒抹成 0.0 与哨兵重合，故服务侧 round(..., 2)、注册表
history_precision 显式写 2、显示侧 toFixed(2)；不是耗时列——耗时是单场 time 总用时
（见 ADR-259），最快字耗时计单字平均耗时的最小值；不是最慢字耗时列——最慢字耗时是
单场慢字条目中的最大单字平均耗时（秒，见 ADR-389），最快字耗时是全量单字的最小
单字平均耗时；不是 slowChars 明细——slowChars 是单场最慢 10 字明细（字，秒），
最快字耗时与慢字条目无关（快字不在慢字阈值内）；数值关系不回避：最快字耗时数值
上不大于最慢字耗时（同一分布的最小值不大于最大值），但两场最慢字耗时相同最快字
耗时仍可不同（分布的下极值与上极值无关）；最快字耗时与首字耗时无关（首字未必是
最快字，最快字也未必是首字）；列是落库原值直显，不是显示侧反推；且与最慢字耗时列
配对（单字耗时分布的两极，同速度 / 峰值速度配对，见 ADR-275）；既有二十九列顺序、
取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动；本轮有后端改动——SessionStat 新增 fastest_char_time 字段
（实测状态，默认 0.0 为“未测得”哨兵；`__post_init__` 负值钳制为 0.0，与
first_char_time 同款），事件溯源计量（`typing_events.py` 新增 FastestCharCaptured
事件，`time_seconds` 字段：`TypingService.capture_slow_chars` 同调用点随慢字条目
一并捕获——先 `_record(SlowCharsCaptured(...))`，再 `get_fastest_char_time()` 取最小值
并 `_record(FastestCharCaptured(time_seconds=...))`，须在 `flush_char_stats` 之前调用，
否则 `_dirty` 被清空后无法获取；`getattr` 守卫兼容只有 `get_slow_entries` 的旧测试桩；
`apply_event` 落值进 `score_data.fastest_char_time`；`verify_replay` 逐项比对覆盖该字段；
`SessionCleared` 与 `TotalCharsSet` 均归零；live 与回放走同一事件流），注册表末位
新增 Metric（history_key 为 "fastestCharTime"、slice_key 为 "fastest_char_time"、
label 为“最快字耗时”、unit 为 "秒"、history_precision 显式写 2），网关
_normalize_record 补 _safe_float 归一，分片快照同步新增该键；注册表至此 26 项指标
全部有 history_key，无一为 None；`TypingService.get_history_record` 回退路径：未走
捕获时现算最快字耗时并回写进 score_data（镜像 slow_chars 回退写法，见 ADR-389），
已捕获场不重算（只计一次）；回退回写是读时状态同步，不在事件日志内，故测试中不对
回退值 assert verify_replay（与 slow_chars 回退同款，Phase 121 亦未对回退路径
assert verify_replay）；趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0
拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；本轮无趋势均值
交叉核对——最快字耗时不进趋势聚合，趋势平均最快字耗时仍不设指标）。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 125 完成：门禁覆盖 ADR-397/398 各一篇、网关记录单场最快字耗时落库口径（含鉴别例 0.1 秒 vs 0.3 秒、单场最快字耗时 / 耗时 / 最慢字耗时 / 首字耗时区分、缺失 /
非法归 0.0、负值落库保留、0.0 是哨兵显示 "-"、精度 2 位小数、趋势聚合不读落库最快字耗时、注册表 history_key 为
fastestCharTime / slice_key 为 fastest_char_time / label 为“最快字耗时”/
unit 为 "秒" / history_precision 显式写 2、build_history_record 含
fastestCharTime（末键）、build_slice_stats 含 fastest_char_time（在
first_char_time 之后、slowChars 之前）、事件溯源计量捕获 0.04 秒 /
单字平均最小值 0.05 秒非单次最快击键 0.04 秒 / 回退路径现算 0.09 秒后桩值改 0.15
仍为 0.09 / clear + 重载重计第二局 0.25 秒 / verify_replay 等价（捕获路径；
回退回写不在事件日志内，不 assert verify_replay））、最近成绩表
三十列表头顺序与最快字耗时列宽 / 对齐 / 格式化 / 行末单元格、其余二十九列
与行为原样不动、快照下发链路（Bridge → ProfileSnapshot → ProfilePage →
ProfileRecentResults）与统计卡片十二卡与趋势图四十五指标与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 124 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与最快字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场最快字耗时列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非最快字耗时，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“最快字耗时”指标的
history_key 为 fastestCharTime、slice_key 为 fastest_char_time（单场
最快字耗时进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-397）、unit
为 "秒"（秒数量纲，见 metrics.py）、history_precision 显式写 2（本轮精度是关键口径，
显式写出防后人误改为 1，见 ADR-397）。

编号说明：Phase 125 的 ADR 是连续的——397（part1），本收口为 398。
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
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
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
PART1_TEST = REPO_ROOT / "tests/test_phase125_part1_recent_results_fastest_char_time.py"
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


class _StubFastestCharStatsService:
    """只提供 get_slow_entries / get_fastest_char_time 的桩：模拟未走
    capture_slow_chars 的回退路径。"""

    def __init__(self, entries, fastest):
        self._entries = entries
        self.fastest = fastest

    def get_slow_entries(
        self, text, threshold_ms=500.0, limit=10, phrase_positions=None
    ):
        return list(self._entries)

    def get_fastest_char_time(self):
        return self.fastest


def _real_char_service() -> CharStatsService:
    return CharStatsService(repository=NoopCharStatsRepository())


class TestPhase125Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(397)
        assert "最快字耗时" in part1
        assert "fastestCharTime" in part1
        assert "Phase 125-part1" in part1
        closure = _read_adr(398)
        assert "完成" in closure
        assert "最快字耗时" in closure
        assert "fastestCharTime" in closure
        assert "Phase 125" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "三十列" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 125-part1 测试文件必须仍在"

    def test_architecture_declares_phase125_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 125 已收口完成" in arch
        assert "ADR-398" in arch


class TestGatewayRecordsCarryFastestCharTime:
    def test_two_sessions_differing_in_fastest_char_time_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时
        # 同慢字个数同慢字总耗时同首字耗时：两场除最快字耗时外同高——最快字
        # 耗时即本场打得最快的那一个单字的平均耗时（0.1 秒与 0.3 秒），
        # 最快字耗时列把落库原值直接读出，不必由既有 29 列反推（最小值不
        # 是最大 / 个数 / 总和的函数，见 ADR-397）。
        # 数值关系不回避：两场耗时（总用时）同为 60.0 秒，因最快字耗时计的
        # 是单字平均耗时的最小值，不是整场；最快字耗时与最慢字耗时无关（同一
        # 分布的两极，下极值与上极值无关），与首字耗时无关（首字未必是最快字，
        # 最快字也未必是首字），见 ADR-397。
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
                slowestCharTime=1.2,
                slowCharCount=2,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.1,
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
                slowestCharTime=1.2,
                slowCharCount=2,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.3,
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
        assert records[0]["slowestCharTime"] == records[1]["slowestCharTime"] == 1.2
        assert records[0]["slowCharCount"] == records[1]["slowCharCount"] == 2
        assert records[0]["slowCharTotalTime"] == records[1]["slowCharTotalTime"] == 2.3
        assert records[0]["firstCharTime"] == records[1]["firstCharTime"] == 0.8
        assert records[0]["fastestCharTime"] == 0.3
        assert records[1]["fastestCharTime"] == 0.1

    def test_missing_or_invalid_fastest_char_time_normalizes(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 fastestCharTime 键（_record 默认不带此键）；其余两条为
        # 非法 / None；_safe_float 把三者一律归 0.0（与首字耗时列同款，
        # 见 ADR-395）；末条负值落库保留 -5.0，由显示侧以 "-" 兜底（与
        # 字准列同款，见 ADR-389），不由网关钳制为 0。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, fastestCharTime="bad"))
        gateway.append_record(_record(speed=80.0, fastestCharTime=None))
        gateway.append_record(_record(speed=80.0, fastestCharTime=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回。
        assert [r["fastestCharTime"] for r in records] == [-5.0, 0.0, 0.0, 0.0]
        # 0.0 是“未测得”哨兵（无击键的场记 0.0），显示侧以 "-" 兜底，
        # 与首字耗时列同款，见 ADR-397。
        gateway2 = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway2.append_record(_record(speed=80.0, fastestCharTime=0.0))
        assert gateway2.get_records(50)[0]["fastestCharTime"] == 0.0

    def test_fastest_char_time_is_not_time_or_slowest_or_first(
        self,
    ) -> None:
        # 最快字耗时不是耗时：同耗时 60.0 秒的两场，最快字耗时可为 0.1 秒
        # 或 0.3 秒；也不是最慢字耗时（同为 1.2 秒的两场，最快字可为 0.1
        # 秒或 0.3 秒）；也不是首字耗时（同为 0.8 秒的两场，最快字仍可
        # 不同），见 ADR-397。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowestCharTime=1.2,
                slowCharCount=2,
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.1,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowestCharTime=1.2,
                slowCharCount=2,
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.3,
            )
        )
        records = gateway.get_records(50)
        assert [r["fastestCharTime"] for r in records] == [0.3, 0.1]
        assert [r["slowestCharTime"] for r in records] == [1.2, 1.2]
        assert [r["firstCharTime"] for r in records] == [0.8, 0.8]
        assert [r["time"] for r in records] == [60.0, 60.0]
        assert [r["peakSpeed"] for r in records] == [70.0, 70.0]

    def test_trend_does_not_read_fastest_char_time(self) -> None:
        # 最快字耗时不进趋势聚合（见 ADR-397）：趋势逐周期桶里没有任何含
        # fastestCharTime 的键，周期字数均值仍由 charNum 派生（两场各 100 字，
        # avgChars 为 100.0），周期平均标顶次数仍由 biaoDingCount 原值
        # 派生（3 与 12 次，avgBiaoDings 为 7.5，见 ADR-337），不读落库
        # fastestCharTime；旧记录无此键、归一为 0，若读落库值会把旧场计 0
        # 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，
        # 见 ADR-353）。
        gateway = _gateway(
            [
                _record(
                    date="2026-11-11 10:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=5,
                    biaoDingCount=3,
                    biaoDingRate=3.0,
                    slowChars=[("测", 1.2), ("试", 0.5)],
                    slowestCharTime=1.2,
                    slowCharCount=2,
                    slowCharTotalTime=1.7,
                    firstCharTime=0.8,
                    fastestCharTime=0.1,
                ),
                _record(
                    date="2026-11-11 11:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=10,
                    biaoDingCount=12,
                    biaoDingRate=12.0,
                    slowChars=[("难", 1.2), ("打", 1.1)],
                    slowestCharTime=1.2,
                    slowCharCount=2,
                    slowCharTotalTime=2.3,
                    firstCharTime=0.8,
                    fastestCharTime=0.3,
                ),
            ]
        )
        trend = gateway.get_trend("day")
        assert not any("fastestchartime" in key.lower() for key in trend[-1])
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-1]["avgBiaoDings"] == 7.5
        records = gateway.get_records(50)
        # 直接入 store 的记录按存入顺序返回（与 append_record 的最新在前
        # 不同），故只断言集合，不锁定顺序。
        assert sorted(r["fastestCharTime"] for r in records) == [0.1, 0.3]
        assert sum(r["fastestCharTime"] for r in records) == 0.4

    def test_fastest_char_time_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场最快字耗时由历史记录直接落库的 fastestCharTime 原值直读：
        # 注册表 history_key 为 fastestCharTime，build_history_record 的
        # 键集里有 fastestCharTime（注册表末位，历史记录末键）；单场最快字耗时
        # 的 slice_key 为 fastest_char_time（与打词率列的 slice_key 为 None
        # 不同，见 ADR-397），故 build_slice_stats 同样含 fastest_char_time
        # （在 first_char_time 之后、slowChars 之前）。
        # 注：最快字耗时注册项 label 为“最快字耗时”、unit 为 "秒"、
        # history_precision 显式写 2（默认亦为 2，但本轮精度是关键口径，
        # 显式写出防后人误改为 1，见 ADR-397）；无逐周期平均 / 峰值最快字耗时指标；
        # 最快字耗时由事件流在 apply_event 内计量进 score_data.fastest_char_time，
        # 注册表取值与事件流同源（见 metrics.py）。
        metric = next(m for m in METRICS if m.history_key == "fastestCharTime")
        assert metric.slice_key == "fastest_char_time"
        assert metric.label == "最快字耗时"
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
                first_char_time=1.8,
                fastest_char_time=0.04,
            ),
            peaks=PeakValues(speed=70.0, key_stroke=6.2, code_length=1.8),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
        assert record["fastestCharTime"] == 0.04
        assert record["firstCharTime"] == 1.8
        assert record["slowCharTotalTime"] == 5.0
        assert record["slowCharCount"] == 2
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
        assert "avgFastestCharTime" not in record
        assert "peakFastestCharTime" not in record
        # 注册表末位即 avgWrongStreak，历史记录末键为 avgWrongStreak，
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
        # 分片快照取未取整原值：最快字耗时 0.04 秒直通；fastest_char_time 在
        # first_char_time 之后、longest_correct_streak 之前（见 ADR-397 键顺序），
        # 分片快照末键为 slowChars，avg_wrong_streak 为其前一位、
        # avg_correct_streak 为其前两位、longest_wrong_streak 为其前三位、
        # longest_correct_streak 为其前四位。
        assert slice_stats["fastest_char_time"] == 0.04
        assert list(slice_stats.keys()).index("fastest_char_time") > list(
            slice_stats.keys()
        ).index("first_char_time")
        assert list(slice_stats.keys()).index("fastest_char_time") < list(
            slice_stats.keys()
        ).index("slowChars")
        assert list(slice_stats.keys())[-2] == "avg_wrong_streak"
        assert list(slice_stats.keys())[-3] == "avg_correct_streak"
        assert list(slice_stats.keys())[-4] == "longest_wrong_streak"
        assert list(slice_stats.keys())[-5] == "longest_correct_streak"
        assert list(slice_stats.keys())[-6] == "fastest_char_time"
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
        assert "avgFastestCharTime" not in slice_stats
        assert "peakFastestCharTime" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 5
        assert slice_stats["backspace_count"] == 7
        # 未测得场记 0.0（哨兵，见 ADR-397）：空字场无击键，
        # fastest_char_time 保持默认 0.0。
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).fastest_char_time == 0.0
        assert build_history_record(empty_ctx)["fastestCharTime"] == 0.0
        assert build_slice_stats(empty_ctx)["fastest_char_time"] == 0.0
        # 回退路径：未走捕获时 get_history_record 现算最快字耗时并回写
        # 进 score_data（与 slow_chars 回退写法同款，见 ADR-397）；未开始
        # 未提交的服务记录最快字耗时为哨兵 0.0。
        service = TypingService()
        service_record = service.get_history_record()
        assert service_record["fastestCharTime"] == 0.0


class TestFastestCharTimeMeasuredInEvents:
    def test_service_captures_fastest_char_time_from_session_cache(
        self,
    ) -> None:
        # 真实 CharStatsService：三字会话平均耗时分别为 40ms / 120ms /
        # 800ms，capture_slow_chars 同调用点捕获最快字 0.04 秒；计量发生
        # 在事件流内（FastestCharCaptured 事件），回放等价逐项比对覆盖
        # 该字段；get_history_record 落库 fastestCharTime 0.04。
        char_service = _real_char_service()
        char_service.accumulate("测", 40.0, False)
        char_service.accumulate("试", 120.0, False)
        char_service.accumulate("难", 800.0, False)
        service = TypingService(char_stats_service=char_service)
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.capture_slow_chars()
        assert service.state.score_data.fastest_char_time == 0.04
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["fastestCharTime"] == 0.04

    def test_fastest_is_session_average_min_not_single_keystroke(
        self,
    ) -> None:
        # 同一字打两次（40ms + 60ms，平均 50ms = 0.05 秒）与另一字 120ms：
        # 最快字取单字平均耗时的最小值 0.05 秒，不是单次最快击键 0.04 秒，
        # 与最慢字耗时取单字平均耗时同款定义，见 ADR-397。
        char_service = _real_char_service()
        char_service.accumulate("测", 40.0, False)
        char_service.accumulate("测", 60.0, False)
        char_service.accumulate("试", 120.0, False)
        service = TypingService(char_stats_service=char_service)
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.capture_slow_chars()
        assert service.state.score_data.fastest_char_time == 0.05
        assert service.verify_replay() is True

    def test_fallback_path_computes_fastest_char_time_once(self) -> None:
        # 未走 capture_slow_chars 的回退路径：get_history_record 内现算
        # 最快字耗时后回写进 score_data，注册表取值与记录 fastestCharTime
        # 读同一份会话缓存（见 ADR-397）；已捕获场不重算——桩值改为 0.15
        # 后第二次 get_history_record 仍为首次算出的 0.09（只计一次）。
        stub = _StubFastestCharStatsService([("慢", 2.2)], 0.09)
        service = TypingService(char_stats_service=stub)
        record = service.get_history_record()
        assert record["fastestCharTime"] == 0.09
        assert service.state.score_data.fastest_char_time == 0.09
        stub.fastest = 0.15
        assert service.get_history_record()["fastestCharTime"] == 0.09
        # 回退回写是读时状态同步（不在事件日志内），与 slow_chars 回退
        # 写法同款（见 ADR-389），故此处不 assert verify_replay——捕获
        # 路径的回放等价由 test_service_captures_* 覆盖。

    def test_clear_and_reload_remeasures_fastest_char_time(self) -> None:
        # 首局最快字 0.04 秒；clear + 重载文本，第二局只打 250ms 的字，
        # 最快字 0.25 秒——SessionCleared 与 TotalCharsSet 均归零，
        # char_stats 会话缓存亦清，重新计量，见 ADR-397。
        char_service = _real_char_service()
        char_service.accumulate("测", 40.0, False)
        char_service.accumulate("试", 120.0, False)
        service = TypingService(char_stats_service=char_service)
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.capture_slow_chars()
        assert service.state.score_data.fastest_char_time == 0.04
        service.clear()
        assert service.state.score_data.fastest_char_time == 0.0
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        char_service.accumulate("测", 250.0, False)
        service.capture_slow_chars()
        assert service.state.score_data.fastest_char_time == 0.25
        assert service.verify_replay() is True


class TestRecentResultsFastestCharTimeColumnGate:
    def test_thirty_headers_in_order_with_fastest_char_time_last(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "id: hFastestCharTime" in code
        assert 'text: qsTr("最快字耗时")' in code
        # 既有二十九列顺序不动，最快字耗时列在首字耗时之后、表头末位。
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
            < code.index("id: hSlowCharCount\n")
            < code.index("id: hSlowCharTotalTime\n")
            < code.index("id: hFirstCharTime\n")
            < code.index("id: hFastestCharTime\n")
        )

    def test_fastest_char_time_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hfc = code[code.index("id: hFastestCharTime\n") :]
        assert "Layout.preferredWidth: 70" in hfc[:400]
        assert "horizontalAlignment: Text.AlignRight" in hfc[:400]

    def test_fastest_char_time_format_two_decimals_seconds_and_fallback(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "function _formatFastestCharTime(value)" in code
        assert (
            'if (value === undefined || value === null || value <= 0) return "-";'
            in code
        )
        assert "var v = Number(value);" in code
        assert 'if (isNaN(v) || v <= 0) return "-";' in code
        assert 'return v.toFixed(2) + qsTr("秒");' in code

    def test_delegate_cell_reads_row_fastest_char_time_at_row_end(
        self,
    ) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatFastestCharTime(rowData.fastestCharTime) : "-"'
            in code
        )
        # 行末单元格：首字耗时单元格仍在最快字耗时单元格之前。
        assert code.index("_formatFirstCharTime(rowData.firstCharTime)") < code.index(
            "_formatFastestCharTime(rowData.fastestCharTime)"
        )

    def test_header_comment_lists_thirty_four_columns(self) -> None:
        code = _read(RECENT)
        assert (
            "表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / "
            "峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）"
        ) in code

    def test_format_function_defined_once_and_called_once(self) -> None:
        code = _read(RECENT)
        assert code.count("function _formatFastestCharTime(value)") == 1
        # 定义一处 + 行末单元格调用一处，共两处；不在他处复用。
        assert code.count("_formatFastestCharTime(") == 2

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
        assert "function _formatSlowestCharTime(value)" in code
        assert "function _formatSlowCharCount(count)" in code
        assert "function _formatSlowCharTotalTime(value)" in code
        assert "function _formatFirstCharTime(value)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 最慢字耗时列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code

    def test_column_comment_names_phase125_part1(self) -> None:
        code = _read(RECENT)
        # 列段落注释与格式化函数注释各提一次 Phase 125-part1，共两处；
        # 最快字耗时列的 ADR 归属见 ADR-397 与 ARCHITECTURE.md，不在 QML 注释里重复编号。
        assert code.count("Phase 125-part1") == 2
        assert "最快字耗时列（Phase 125-part1）" in code
        assert "单场最快字耗时显示（Phase 125-part1）" in code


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
        # 与最快字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言该两摘要项
        # 与峰值组合项原样不动，不给成绩文本加独立的单场最快字耗时列；成绩文本
        # 已有“标顶”摘要项（key="biao_ding"，值取 score_data.biao_ding_count，
        # 计标顶次数非最快字耗时，见 ADR-367），亦不是本轮新增——本收口只断言其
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
        assert "slowCharCount" not in code
        assert "slow_char_count" not in code
        assert "慢字个数" not in code
        assert "avgSlowCharCount" not in code
        assert "peakSlowCharCount" not in code
        assert "slowCharTotalTime" not in code
        assert "slow_char_total_time" not in code
        assert "慢字总耗时" not in code
        assert "avgSlowCharTotalTime" not in code
        assert "peakSlowCharTotalTime" not in code
        assert "firstCharTime" not in code
        assert "first_char_time" not in code
        assert "首字耗时" not in code
        assert "avgFirstCharTime" not in code
        assert "peakFirstCharTime" not in code
        assert "fastestCharTime" not in code
        assert "fastest_char_time" not in code
        assert "最快字耗时" not in code
        assert "avgFastestCharTime" not in code
        assert "peakFastestCharTime" not in code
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
        assert "slowCharCount" not in _read(DAILY_REPORT)
        assert "slow_char_count" not in _read(DAILY_REPORT)
        assert "avgSlowCharCount" not in _read(DAILY_REPORT)
        assert "peakSlowCharCount" not in _read(DAILY_REPORT)
        assert "slowCharTotalTime" not in _read(DAILY_REPORT)
        assert "slow_char_total_time" not in _read(DAILY_REPORT)
        assert "avgSlowCharTotalTime" not in _read(DAILY_REPORT)
        assert "peakSlowCharTotalTime" not in _read(DAILY_REPORT)
        assert "firstCharTime" not in _read(DAILY_REPORT)
        assert "first_char_time" not in _read(DAILY_REPORT)
        assert "avgFirstCharTime" not in _read(DAILY_REPORT)
        assert "peakFirstCharTime" not in _read(DAILY_REPORT)
        assert "fastestCharTime" not in _read(DAILY_REPORT)
        assert "fastest_char_time" not in _read(DAILY_REPORT)
        assert "avgFastestCharTime" not in _read(DAILY_REPORT)
        assert "peakFastestCharTime" not in _read(DAILY_REPORT)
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
