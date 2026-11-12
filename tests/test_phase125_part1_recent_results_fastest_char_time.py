"""个人中心最近成绩最快字耗时列（Phase 125-part1，见 ADR-397）。

缺口：注册表 25 项指标至此全部有 history_key 且全部进表（Phase 124
收口），最近成绩表二十九列已补齐全部落库的单场原值、三个比率、一个慢
字极值、一个慢字广度、一个慢字总和与一个开局耗时，但“本场打得最快的
那一个单字的平均耗时”从未落库为单值——要比较两场“谁的单字上限更快”
仍无单场原值可读（例如两场各打 100 字、速度同为 100.0 字/分、耗时同
为 60.0 秒、错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为
95.0%、击键总数同为 300、回改同为 5 次、回改率同为 5.0%、退格同为 10
键、退格率同为 10.0%、打词率同为 40.0%、标顶同为 3 次、标顶率同为
3.0%、峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、平均码长同为
3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0 字/分、字准同为
95.0%、有效字数同为 75 字、键准同为 91.67%、最慢字耗时同为 1.2 秒、
慢字个数同为 2 个、慢字总耗时同为 2.3 秒、首字耗时同为 0.8 秒，一场最
快字 0.1 秒、另一场最快字 0.3 秒，最快字耗时分别为 0.1 秒与 0.3 秒——
本例两场最慢字耗时相同，因最快字耗时计单字平均耗时的最小值、最慢字
耗时计单字平均耗时的最大值，二者是同一分布的两极，不是同一值，见
ADR-397）。

本轮：历史记录自本轮起落库 fastestCharTime——注册表末位新增 Metric
（history_key 为 "fastestCharTime"、slice_key 为 "fastest_char_time"、
label 为“最快字耗时”、unit 为 "秒"、history_precision 显式写 2；分片
快照同步新增该键）；网关 _normalize_record 以 _safe_float 归一（缺失 /
非法归 0.0，负值落库保留、显示侧兜底，与首字耗时列同款，见 ADR-395）；
事件溯源计量：TypingService.capture_slow_chars 同调用点随慢字条目一并
捕获（FastestCharCaptured 事件，见 ADR-397；未走捕获的回退路径由
get_history_record 现算并回写进 score_data，注册表取值与记录同源，与
slow_chars 回退写法同款，见 ADR-389；SessionCleared 与 TotalCharsSet
均归零；states_equal 覆盖该字段，verify_replay 等价，见 ADR-397）；
趋势图不加指标（旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低周
期均值，与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；本
轮无趋势均值交叉核对——最快字耗时不进趋势聚合；ProfileRecentResults
新增“最快字耗时”列（表头末位、行末单元格），单场 fastestCharTime 原值
数值 2 位小数、单位“秒”（最快字值落在 0.0–0.5 秒区间，1 位小数会把真
实 0.04 秒抹成 0.0 与“未测得”哨兵重合，故服务侧 round(..., 2)、落库
2 位、显示 toFixed(2)，见 ADR-397）；0.0 是“未测得”哨兵，显示侧以 "-"
兜底（与首字耗时列同款，见 ADR-395）。既有二十九列顺序、取值、行高、
斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动。不联网、不启动 UI。
"""

from datetime import date
from pathlib import Path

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
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "397-phase125-part1-recent-results-fastest-char-time.md"
)
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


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


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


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


class TestGatewayRecordsCarryFastestCharTime:
    def test_two_sessions_differing_in_fastest_char_time_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时同
        # 慢字个数同慢字总耗时同首字耗时：两场除最快字耗时外同高——最快字
        # 耗时即本场打得最快的那一个单字的平均耗时（0.1 秒与 0.3 秒），
        # 最快字耗时列把落库原值直接读出，不必由既有 29 列反推（最小值不
        # 是最大 / 个数 / 总和的函数，见 ADR-397）。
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

    def test_fastest_char_time_is_not_time_or_slowest_or_first(self) -> None:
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

    def test_registry_builds_fastest_char_time_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 未打字场记 0.0（哨兵，见 ADR-397）；0.04 秒原值直通——1 位小数
        # 会把它抹成 0.0 与哨兵重合，故 history_precision 显式写 2。
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                fastest_char_time=0.04,
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["fastestCharTime"] == 0.04
        assert build_slice_stats(ctx)["fastest_char_time"] == 0.04
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).fastest_char_time == 0.0
        assert build_history_record(empty_ctx)["fastestCharTime"] == 0.0
        assert build_slice_stats(empty_ctx)["fastest_char_time"] == 0.0
        metric = next(m for m in METRICS if m.history_key == "fastestCharTime")
        assert metric.slice_key == "fastest_char_time"
        assert metric.label == "最快字耗时"
        assert metric.unit == "秒"
        assert metric.history_precision == 2
        # Phase 130-part1 演进：注册表末位新增 avgWrongStreak，历史记录
        # 末键随之变为 avgWrongStreak，avgCorrectStreak 为其前一位、
        # longestWrongStreak 为其前两位。
        assert list(build_history_record(ctx).keys())[-1] == "avgWrongStreak"
        assert list(build_history_record(ctx).keys())[-2] == "avgCorrectStreak"
        assert list(build_history_record(ctx).keys())[-3] == "longestWrongStreak"
        assert list(build_slice_stats(ctx).keys())[-2] == "avg_wrong_streak"
        assert list(build_slice_stats(ctx).keys())[-3] == "avg_correct_streak"
        assert list(build_slice_stats(ctx).keys())[-4] == "longest_wrong_streak"
        assert list(build_slice_stats(ctx).keys())[-5] == "longest_correct_streak"
        assert "avgFastestCharTime" not in build_history_record(ctx)
        assert "peakFastestCharTime" not in build_history_record(ctx)

    def test_records_order_newest_first_fastest_char_times_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(fastestCharTime=0.1))
        gateway.append_record(_record(fastestCharTime=0.3))
        gateway.append_record(_record(fastestCharTime=0.0))
        records = gateway.get_records(50)
        assert [r["fastestCharTime"] for r in records] == [0.0, 0.3, 0.1]
        assert sum(r["fastestCharTime"] for r in records) == 0.4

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
        assert sorted(r["fastestCharTime"] for r in records) == [0.1, 0.3]
        assert sum(r["fastestCharTime"] for r in records) == 0.4


class TestFastestCharTimeMeasuredInEvents:
    def test_service_captures_fastest_char_time_from_session_cache(self) -> None:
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

    def test_fastest_is_session_average_min_not_single_keystroke(self) -> None:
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


class TestRecentResultsRenderFastestCharTime:
    def test_thirty_headers_in_order_with_fastest_char_time_last(self) -> None:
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
        hbr = code[code.index("id: hFastestCharTime\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_fastest_char_time_format_two_decimals_seconds_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatFastestCharTime(value)" in code
        assert (
            'if (value === undefined || value === null || value <= 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(2) + qsTr("秒");' in code
        # 0.0 是“未测得”哨兵，显示 "-"（与首字耗时列同款，见 ADR-395），
        # 与最慢字耗时列 0.0 可直显不同，见 ADR-397；2 位小数防真实 0.04
        # 秒被抹成 0.0 与哨兵重合。
        assert code.count("Phase 125-part1") == 2
        assert code.count("_formatFastestCharTime(") == 2

    def test_delegate_cell_reads_row_fastest_char_time_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatFastestCharTime(rowData.fastestCharTime) : "-"'
            in code
        )
        # 行末单元格：首字耗时单元格仍在最快字耗时单元格之前。
        assert code.index("_formatFirstCharTime(rowData.firstCharTime)") < code.index(
            "_formatFastestCharTime(rowData.fastestCharTime)"
        )

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        assert 'text: qsTr("日期")' in code
        assert 'text: qsTr("段")' in code
        assert 'text: qsTr("速度")' in code
        assert 'text: qsTr("键准")' in code
        assert 'text: qsTr("字数")' in code
        assert 'text: qsTr("耗时")' in code
        assert 'text: qsTr("错字")' in code
        assert 'text: qsTr("正确字")' in code
        assert 'text: qsTr("峰值速度")' in code
        assert 'text: qsTr("正确率")' in code
        assert 'text: qsTr("击键总数")' in code
        assert 'text: qsTr("回改")' in code
        assert 'text: qsTr("退格")' in code
        assert 'text: qsTr("打词率")' in code
        assert 'text: qsTr("标顶")' in code
        assert 'text: qsTr("峰值击键")' in code
        assert 'text: qsTr("最短码长")' in code
        assert 'text: qsTr("平均码长")' in code
        assert 'text: qsTr("击键")' in code
        assert 'text: qsTr("有效速度")' in code
        assert 'text: qsTr("字准")' in code
        assert 'text: qsTr("有效字数")' in code
        assert 'text: qsTr("回改率")' in code
        assert 'text: qsTr("退格率")' in code
        assert 'text: qsTr("标顶率")' in code
        assert 'text: qsTr("最慢字耗时")' in code
        assert 'text: qsTr("慢字个数")' in code
        assert 'text: qsTr("慢字总耗时")' in code
        assert 'text: qsTr("首字耗时")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 最快字耗时列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase125:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-397"
        assert "Phase 125-part1" in _read(ADR)
        assert "Phase 125-part1" in _read(ARCH)
        assert "ADR-397" in _read(ARCH)
