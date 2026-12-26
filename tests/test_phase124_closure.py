"""Phase 124 完成宣告收口门禁（见 ADR-396）。

审计 Phase 124 的既定范围是否全部落地：part1（ADR-395：个人中心最近成绩表
第二十九列首字耗时——ProfileRecentResults 新增“首字耗时”列（表头末位、行末单元格），
单场 firstCharTime 原值数值 1 位小数、单位“秒”，与最慢字耗时列同款秒数量纲
（见 ADR-389）；缺失 / 非法由网关 `_safe_float` 在落库归一时
归 0.0，负值落库保留、显示侧兜底（与最慢字耗时列同款，见 ADR-389；0.0 是
“未测得”哨兵，显示侧以 "-" 兜底，与峰值码长列同款，见 ADR-371，与最慢字耗时列
0.0 可直显不同，见 ADR-389）；不是耗时列——耗时是单场 time 总用时（见 ADR-259），
首字耗时计开局一段；不是最慢字耗时列——最慢字耗时是单场慢字条目中的最大单字平均
耗时（秒，见 ADR-389），首字耗时计开始到首字；不是 slowChars 明细——slowChars 是
单场最慢 10 字明细（字，秒），首字耗时与慢字条目无关；数值关系不回避：首字耗时数值
上不大于耗时（开局一段不长于整场），但两场耗时相同首字耗时仍可不同（开局快慢与整场
总用时无关）；首字耗时与最慢字耗时无关（首字未必是慢字，慢字也未必是首字）；列是落库
原值直显，不是显示侧反推；且与耗时列配对（开局一段 vs 整场总用时，同速度 / 峰值速度
配对，见 ADR-275）；既有二十八列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录
占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动；本轮有后端改动——SessionStat
新增 first_char_time 字段（实测状态，默认 0.0 为“未测得”哨兵；`__post_init__` 负值钳制
为 0.0，与 time / char_count 同款），事件溯源计量（`typing_events.py` 的
`_apply_text_committed` 正向分支：首个正向提交时以 SessionStarted 写下的
last_commit_time_ms 为锚点计首字耗时，单调时钟毫秒差再 round(..., 1)；三守卫缺一不可：
提交前 char_count == 0、防重开不清字数误计量；first_char_time == 0.0、保只计一次；
锚点 > 0.0、防未按「开始」直接提交；暂停后恢复重锚，暂停区间不计入，与用时口径一致；
SessionCleared 与 TotalCharsSet 均归零；live 与回放走同一事件流，verify_replay 逐项比对
覆盖 first_char_time），注册表末位新增 Metric（history_key 为 "firstCharTime"、slice_key 为
"first_char_time"、label 为“首字耗时”、unit 为 "秒"、history_precision 为
默认 2（与最慢字耗时列同款，不显式写出）），网关 _normalize_record 补 _safe_float 归一，
分片快照同步新增该键；TypingService.get_history_record 无改动——首字耗时由事件流在
apply_event 内计量进 score_data，注册表取值与事件流同源，无需回写（与 slowChars 回退
路径不同，见 ADR-395）；趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0
拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；本轮无趋势均值
交叉核对——首字耗时不进趋势聚合，趋势平均首字耗时仍不设指标）。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 124 完成：门禁覆盖 ADR-395/396 各一篇、网关记录单场首字耗时落库口径（含鉴别例 0.8 秒 vs 2.4 秒、单场首字耗时 / 耗时 / 最慢字耗时区分、缺失 /
非法归 0.0、负值落库保留、0.0 是哨兵显示 "-"、趋势聚合不读落库首字耗时、注册表 history_key 为
firstCharTime / slice_key 为 first_char_time / label 为“首字耗时”/
unit 为 "秒" / history_precision 为 2、build_history_record 含
firstCharTime（末键）、build_slice_stats 含 first_char_time、事件溯源计量只计一次 /
暂停重锚 / 未按开始不计量 / 清零重计 / verify_replay 等价）、最近成绩表
二十九列表头顺序与首字耗时列宽 / 对齐 / 格式化 / 行末单元格、其余二十八列
与行为原样不动、快照下发链路（Bridge → ProfileSnapshot → ProfilePage →
ProfileRecentResults）与统计卡片十二卡与趋势图四十五指标与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 123 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与首字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场首字耗时列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非首字耗时，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“首字耗时”指标的
history_key 为 firstCharTime、slice_key 为 first_char_time（单场
首字耗时进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-395）、unit
为 "秒"（秒数量纲，见 metrics.py）、history_precision 为 2（与最慢字耗时列同款，
不显式写出，见 ADR-395）。

编号说明：Phase 124 的 ADR 是连续的——395（part1），本收口为 396。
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
PART1_TEST = REPO_ROOT / "tests/test_phase124_part1_recent_results_first_char_time.py"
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


class _FakeClock:
    """单调时钟桩：start()/提交事件的 timestamp_ms 均取自它。"""

    def __init__(self, start: float):
        self.now = start

    def __call__(self) -> float:
        return self.now


def _typed_service(clock: _FakeClock) -> TypingService:
    service = TypingService(clock=clock)
    service.set_total_chars(10)
    service.set_plain_doc("测试打字文本内容")
    return service


class TestPhase124Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(395)
        assert "首字耗时" in part1
        assert "firstCharTime" in part1
        assert "Phase 124-part1" in part1
        closure = _read_adr(396)
        assert "完成" in closure
        assert "首字耗时" in closure
        assert "firstCharTime" in closure
        assert "Phase 124" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "二十九列" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 124-part1 测试文件必须仍在"

    def test_architecture_declares_phase124_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 124 已收口完成" in arch
        assert "ADR-396" in arch


class TestGatewayRecordsCarryFirstCharTime:
    def test_two_sessions_differing_in_first_char_time_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时
        # 同慢字个数同慢字总耗时：两场除首字耗时外同高——首字耗时即按下
        # 「开始」到打出第一个字之间计时器累计的用时（0.8 秒与 2.4 秒），
        # 首字耗时列把落库原值直接读出，不必由耗时反推（耗时是整场总用时，
        # 与首字耗时无关，见 ADR-395）。
        # 数值关系不回避：两场耗时（总用时）同为 60.0 秒，因首字耗时计的
        # 是开局一段，不是整场；首字耗时与最慢字耗时无关（首字未必是慢字，
        # 慢字也未必是首字），见 ADR-395。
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
                firstCharTime=2.4,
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
        assert records[0]["firstCharTime"] == 2.4
        assert records[1]["firstCharTime"] == 0.8

    def test_missing_or_invalid_first_char_time_normalizes(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 firstCharTime 键（_record 默认不带此键）；其余两条为
        # 非法 / None；_safe_float 把三者一律归 0.0（与最慢字耗时列同款，
        # 见 ADR-389）；末条负值落库保留 -5.0，由显示侧以 "-" 兜底（与
        # 慢字个数列的 _safe_int 钳制为 0 不同，见 ADR-391）。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, firstCharTime="bad"))
        gateway.append_record(_record(speed=80.0, firstCharTime=None))
        gateway.append_record(_record(speed=80.0, firstCharTime=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回。
        assert [r["firstCharTime"] for r in records] == [-5.0, 0.0, 0.0, 0.0]
        # 0.0 是“未测得”哨兵（无首字提交的场记 0.0），显示侧以 "-" 兜底，
        # 与最慢字耗时列 0.0 可直显不同，见 ADR-395。
        gateway2 = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway2.append_record(_record(speed=80.0, firstCharTime=0.0))
        assert gateway2.get_records(50)[0]["firstCharTime"] == 0.0

    def test_first_char_time_is_not_time_or_slowest_char_time(self) -> None:
        # 首字耗时不是耗时：同耗时 60.0 秒的两场，首字耗时可为 0.8 秒或
        # 2.4 秒；首字耗时也不是最慢字耗时：首字未必是慢字（首字 0.8 秒
        # 但最慢字 1.2 秒），慢字也未必是首字，见 ADR-395。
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
                firstCharTime=2.4,
            )
        )
        records = gateway.get_records(50)
        assert [r["firstCharTime"] for r in records] == [2.4, 0.8]
        assert [r["slowestCharTime"] for r in records] == [1.2, 1.2]
        assert [r["time"] for r in records] == [60.0, 60.0]
        assert [r["peakSpeed"] for r in records] == [70.0, 70.0]

    def test_trend_does_not_read_first_char_time(self) -> None:
        # 首字耗时不进趋势聚合（见 ADR-395）：趋势逐周期桶里没有任何含
        # firstCharTime 的键，周期字数均值仍由 charNum 派生（两场各 100 字，
        # avgChars 为 100.0），周期平均标顶次数仍由 biaoDingCount 原值
        # 派生（3 与 12 次，avgBiaoDings 为 7.5，见 ADR-337），不读落库
        # firstCharTime；旧记录无此键、归一为 0，若读落库值会把旧场计 0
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
                    slowChars=[("难", 1.2), ("打", 1.1)],
                    slowestCharTime=1.2,
                    slowCharCount=2,
                    slowCharTotalTime=2.3,
                    firstCharTime=0.8,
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
                    firstCharTime=2.4,
                ),
            ]
        )
        trend = gateway.get_trend("day")
        assert not any("firstchartime" in key.lower() for key in trend[-1])
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-1]["avgBiaoDings"] == 7.5
        records = gateway.get_records(50)
        # 直接入 store 的记录按存入顺序返回（与 append_record 的最新在前
        # 不同），故只断言集合，不锁定顺序。
        assert sorted(r["firstCharTime"] for r in records) == [0.8, 2.4]
        assert sum(r["firstCharTime"] for r in records) == 3.2

    def test_first_char_time_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场首字耗时由历史记录直接落库的 firstCharTime 原值直读：
        # 注册表 history_key 为 firstCharTime，build_history_record 的
        # 键集里有 firstCharTime（Phase 126-part1 演进：注册表末位为
        # avgWrongStreak，firstCharTime 为其前五位、历史记录倒数第六键）；单场首字耗时
        # 的 slice_key 为 first_char_time（与打词率列的 slice_key 为 None
        # 不同，见 ADR-395），故 build_slice_stats 同样含 first_char_time
        # （在 slow_char_total_time 之后、slowChars 之前）。
        # 注：首字耗时注册项 label 为“首字耗时”、unit 为 "秒"、
        # history_precision 为默认 2（与最慢字耗时列同款，不显式写出，
        # 见 ADR-395）；无逐周期平均 / 峰值首字耗时指标；首字耗时由事件流
        # 在 apply_event 内计量进 score_data.first_char_time，注册表取值
        # 与事件流同源（见 metrics.py）。
        metric = next(m for m in METRICS if m.history_key == "firstCharTime")
        assert metric.slice_key == "first_char_time"
        assert metric.label == "首字耗时"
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
            ),
            peaks=PeakValues(speed=70.0, key_stroke=6.2, code_length=1.8),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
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
        assert "avgFirstCharTime" not in record
        assert "peakFirstCharTime" not in record
        # Phase 130-part1 演进：注册表末位新增 avgWrongStreak，历史记录
        # 末键随之变为 avgWrongStreak，avgCorrectStreak 为其前一位、
        # longestWrongStreak 为其前两位。
        assert list(record.keys())[-1] == "avgWrongStreak"
        assert list(record.keys())[-2] == "avgCorrectStreak"
        assert list(record.keys())[-3] == "longestWrongStreak"
        slice_stats = build_slice_stats(ctx)
        # 分片快照取未取整原值：首字耗时 1.8 秒直通；first_char_time 在
        # slow_char_total_time 之后、slowChars 之前（见 ADR-395 键顺序）。
        assert slice_stats["first_char_time"] == 1.8
        assert list(slice_stats.keys()).index("first_char_time") > list(
            slice_stats.keys()
        ).index("slow_char_total_time")
        assert list(slice_stats.keys()).index("first_char_time") < list(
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
        assert "avgFirstCharTime" not in slice_stats
        assert "peakFirstCharTime" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 5
        assert slice_stats["backspace_count"] == 7
        # 未测得场记 0.0（哨兵，见 ADR-395）：空字场无首字提交，
        # first_char_time 保持默认 0.0。
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).first_char_time == 0.0
        assert build_history_record(empty_ctx)["firstCharTime"] == 0.0
        assert build_slice_stats(empty_ctx)["first_char_time"] == 0.0
        # 无回退路径：首字耗时由事件流在 apply_event 内计量进 score_data，
        # get_history_record 直接读注册表取值，不现算回写（与 slowChars
        # 回退路径不同，见 ADR-395）；未开始未提交的服务记录首字耗时为
        # 哨兵 0.0。
        service = TypingService()
        service_record = service.get_history_record()
        assert service_record["firstCharTime"] == 0.0


class TestFirstCharTimeMeasuredInEvents:
    def test_service_measures_first_char_time_from_session_start(self) -> None:
        # 假时钟：开始于 1000.0 秒，首字提交于 1001.8 秒——首字耗时 1.8 秒；
        # 计量发生在 apply_event 内（事件流），回放等价逐项比对覆盖该字段。
        clock = _FakeClock(1000.0)
        service = _typed_service(clock)
        service.start()
        clock.now = 1001.8
        service.handle_committed_text("测", 1)
        assert service.state.score_data.first_char_time == 1.8
        assert service.state.score_data.char_count == 1
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["firstCharTime"] == 1.8

    def test_second_commit_does_not_overwrite_first_char_time(self) -> None:
        clock = _FakeClock(1000.0)
        service = _typed_service(clock)
        service.start()
        clock.now = 1000.8
        service.handle_committed_text("测", 1)
        clock.now = 1005.0
        service.handle_committed_text("试", 1)
        assert service.state.score_data.first_char_time == 0.8
        assert service.state.score_data.char_count == 2
        assert service.verify_replay() is True

    def test_pause_before_first_char_excluded_by_reanchor(self) -> None:
        # 首字前暂停 5 秒：开始于 1000.0 秒，1005.0 秒暂停，1010.0 秒恢复
        # （重锚），1011.2 秒首字提交——首字耗时 1.2 秒，暂停区间不计入，
        # 与用时口径一致，见 ADR-395。
        clock = _FakeClock(1000.0)
        service = _typed_service(clock)
        service.start()
        clock.now = 1005.0
        service.stop()
        clock.now = 1010.0
        service.start()
        clock.now = 1011.2
        service.handle_committed_text("测", 1)
        assert service.state.score_data.first_char_time == 1.2
        assert service.verify_replay() is True

    def test_clear_and_reload_remeasures_first_char_time(self) -> None:
        # 首局 0.8 秒；clear + 重载文本 + 重新开始，第二局首字 2.5 秒——
        # SessionCleared 与 TotalCharsSet 均归零，重新计量，见 ADR-395。
        clock = _FakeClock(1000.0)
        service = _typed_service(clock)
        service.start()
        clock.now = 1000.8
        service.handle_committed_text("测", 1)
        assert service.state.score_data.first_char_time == 0.8
        service.clear()
        assert service.state.score_data.first_char_time == 0.0
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        clock.now = 2000.0
        service.start()
        clock.now = 2002.5
        service.handle_committed_text("测", 1)
        assert service.state.score_data.first_char_time == 2.5
        assert service.verify_replay() is True

    def test_commit_without_start_leaves_first_char_time_unmeasured(self) -> None:
        # 未按「开始」直接提交：锚点 last_commit_time_ms 为 0.0，不计量，
        # 首字耗时保持哨兵 0.0，见 ADR-395。
        clock = _FakeClock(1000.0)
        service = _typed_service(clock)
        service.handle_committed_text("测", 1)
        assert service.state.score_data.first_char_time == 0.0
        assert service.state.score_data.char_count == 1
        assert service.verify_replay() is True


class TestRecentResultsFirstCharTimeColumnGate:
    def test_twenty_nine_headers_in_order_with_first_char_time_last(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "id: hFirstCharTime" in code
        assert 'text: qsTr("首字耗时")' in code
        # 既有二十八列顺序不动，首字耗时列在慢字总耗时之后、表头末位。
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
        )

    def test_first_char_time_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hfc = code[code.index("id: hFirstCharTime\n") :]
        assert "Layout.preferredWidth: 70" in hfc[:400]
        assert "horizontalAlignment: Text.AlignRight" in hfc[:400]

    def test_first_char_time_format_one_decimal_seconds_and_fallback(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "function _formatFirstCharTime(value)" in code
        assert (
            'if (value === undefined || value === null || value <= 0) return "-";'
            in code
        )
        assert "var v = Number(value);" in code
        assert 'if (isNaN(v) || v <= 0) return "-";' in code
        assert 'return v.toFixed(1) + qsTr("秒");' in code

    def test_delegate_cell_reads_row_first_char_time_at_row_end(
        self,
    ) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatFirstCharTime(rowData.firstCharTime) : "-"' in code
        )
        # 行末单元格：慢字总耗时单元格仍在首字耗时单元格之前。
        assert code.index(
            "_formatSlowCharTotalTime(rowData.slowCharTotalTime)"
        ) < code.index("_formatFirstCharTime(rowData.firstCharTime)")

    def test_header_comment_lists_thirty_four_columns(self) -> None:
        code = _read(RECENT)
        assert (
            "表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / "
            "峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）"
        ) in code

    def test_format_function_defined_once_and_called_once(self) -> None:
        code = _read(RECENT)
        assert code.count("function _formatFirstCharTime(value)") == 1
        # 定义一处 + 行末单元格调用一处，共两处；不在他处复用。
        assert code.count("_formatFirstCharTime(") == 2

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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 最慢字耗时列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code

    def test_column_comment_names_phase124_part1(self) -> None:
        code = _read(RECENT)
        # 列段落注释与格式化函数注释各提一次 Phase 124-part1，共两处；
        # 首字耗时列的 ADR 归属见 ADR-395 与 ARCHITECTURE.md，不在 QML 注释里重复编号。
        assert code.count("Phase 124-part1") == 2
        assert "首字耗时列（Phase 124-part1）" in code
        assert "单场首字耗时显示（Phase 124-part1）" in code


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
        # 与首字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言该两摘要项
        # 与峰值组合项原样不动，不给成绩文本加独立的单场首字耗时列；成绩文本
        # 已有“标顶”摘要项（key="biao_ding"，值取 score_data.biao_ding_count，
        # 计标顶次数非首字耗时，见 ADR-367），亦不是本轮新增——本收口只断言其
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
