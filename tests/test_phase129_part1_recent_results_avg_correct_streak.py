"""个人中心最近成绩平均连对列（Phase 129-part1，见 ADR-405）。

缺口：注册表 29 项指标至此全部有 history_key 且全部进表（Phase 128
收口），最近成绩表三十二列已补齐全部落库的单场原值、三个比率、一个慢
字极值、一个慢字广度、一个慢字总和、一个开局耗时、一个单字流畅极值与
一对正确性分布极值，但“本场各段连续正确字的长度均值”从未落库为单值——
要比较两场“谁的连对更均匀”仍无单场原值可读（例如两场各打 100 字、速度
同为 100.0 字/分、耗时同为 60.0 秒、错字同为 5、正确字同为 95、峰值速
度同为 70.0、正确率同为 95.0%、击键总数同为 300、回改同为 5 次、回改率
同为 5.0%、退格同为 10 键、退格率同为 10.0%、打词率同为 40.0%、标顶同
为 3 次、标顶率同为 3.0%、峰值击键同为 6.2 键/秒、最短码长同为 1.80
键/字、平均码长同为 3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0
字/分、字准同为 95.0%、有效字数同为 75 字、键准同为 91.67%、最慢字耗
时同为 1.2 秒、慢字个数同为 2 个、慢字总耗时同为 2.3 秒、首字耗时同为
0.8 秒、最快字耗时同为 0.1 秒、最长连对同为 19 字、最长连错同为 1 字，
一场连对段为 19、19、19、19、19（平均连对 19.0 字）、另一场连对段为
19、19、19、19、9、10（平均连对 15.8 字），平均连对分别为 19.0 字与
15.8 字——本例两场错字总数相同、最长连对相同、最长连错相同，因平均连
对计逐字正确性序列里各正确段长度的均值，不是总数或最大值的函数，见
ADR-405）。

本轮：历史记录自本轮起落库 avgCorrectStreak——注册表末位新增
Metric（history_key 为 "avgCorrectStreak"、slice_key 为
"avg_correct_streak"、label 为“平均连对”、unit 为 "字"、
history_precision 为 1（数值 1 位小数，与速度列同款，见 ADR-259）；
分片快照同步新增该键）；网关 _normalize_record 以 _safe_float
归一（缺失 / 非法归 0.0，负值落库保留、显示侧兜底，与首字耗时列同款，
见 ADR-395）；事件溯源计量：TextCommitted 事件流内折叠，无新增事件
类型（逐字正确性已在事件流内，见 ADR-405；纯追加路径逐字增量维护已
闭合段累计，覆盖 / 替换 / 删除路径按已打文本全量重算，平均连对无
“历史最大值不回退”语义——它是当前已打文本的函数，与最长连对的峰值
语义不同，见 ADR-405；SessionCleared 与 TotalCharsSet 均归零；
states_equal 覆盖该字段，verify_replay 等价，见 ADR-405；无
get_history_record 回退路径——平均连对的数据已在事件流内，未走捕获
即无此值，不存在“未捕获需现算”的第二来源，与最快字耗时需回退路径不
同，见 ADR-397）；趋势图不加指标（旧记录无此键、归一为 0，若读落库值
会把旧场计 0 拉低周期均值，与 Phase 103 keyStrokeCount 旧记录口径同
款，见 ADR-353）；本轮无趋势均值交叉核对——平均连对不进趋势聚合；
ProfileRecentResults 新增“平均连对”列（表头末位、行末单元格），单场
avgCorrectStreak 原值数值 1 位小数、单位“字”（与速度列同款 1 位小数
显示，见 ADR-259）；0.0 是合法值（无正确字场记 0.0 是落库值本身），
显示侧直接显示 0.0，不设“-”哨兵，与错字 / 回改 / 退格等计数列同款，
见 ADR-363。既有三十二列顺序、取值、行高、斑马纹、键准着色、右键复制、
无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动。不联
网、不启动 UI。
"""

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
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "405-phase129-part1-recent-results-avg-correct-streak.md"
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


def _with_errors(length: int, positions) -> str:
    chars = ["测"] * length
    for pos in positions:
        chars[pos] = "错"
    return "".join(chars)


class TestGatewayRecordsCarryAvgCorrectStreak:
    def test_two_sessions_differing_in_avg_correct_streak_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时同
        # 慢字个数同慢字总耗时同首字耗时同最快字耗时同最长连对同最长连错：
        # 两场除平均连对外同高——平均连对即本场各段连续正确字的长度均值
        # （19.0 字与 15.8 字），平均连对列把落库原值直接读出，不必由既
        # 有 32 列反推（需要逐字正确性序列，均值不是总数或最大值的函数，
        # 见 ADR-405）。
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
                longestCorrectStreak=19,
                longestWrongStreak=1,
                avgCorrectStreak=19.0,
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
                fastestCharTime=0.1,
                longestCorrectStreak=19,
                longestWrongStreak=1,
                avgCorrectStreak=15.8,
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
        assert records[0]["fastestCharTime"] == records[1]["fastestCharTime"] == 0.1
        assert (
            records[0]["longestCorrectStreak"]
            == records[1]["longestCorrectStreak"]
            == 19
        )
        assert records[0]["longestWrongStreak"] == records[1]["longestWrongStreak"] == 1
        assert records[0]["avgCorrectStreak"] == 15.8
        assert records[1]["avgCorrectStreak"] == 19.0

    def test_missing_or_invalid_avg_correct_streak_normalizes(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 avgCorrectStreak 键（_record 默认不带此键）；其余为
        # 非法 / None；_safe_float 把三者一律归 0.0（与首字耗时列同款，
        # 见 ADR-395）；末条负值落库保留 -5.0，由显示侧以 "-" 兜底（与
        # 首字耗时列同款，见 ADR-395），不由网关钳制为 0；2.75 原样直通。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, avgCorrectStreak="bad"))
        gateway.append_record(_record(speed=80.0, avgCorrectStreak=None))
        gateway.append_record(_record(speed=80.0, avgCorrectStreak=-5))
        gateway.append_record(_record(speed=80.0, avgCorrectStreak=2.75))
        records = gateway.get_records(50)
        # 记录按最新在前返回。
        assert [r["avgCorrectStreak"] for r in records] == [2.75, -5.0, 0.0, 0.0, 0.0]

    def test_avg_correct_streak_is_not_wrong_or_correct_or_accuracy(
        self,
    ) -> None:
        # 平均连对不是错字数：同错字 5 个的两场，平均连对可为 19.0 字或
        # 15.8 字；也不是正确字数（同为 95 字）或字准（同为 95.0%）或最长
        # 连对（同为 19 字）或最长连错（同为 1 字）——总数与最大值相同、
        # 位置分布不同，平均连对仍可不同，见 ADR-405。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                wrongNum=5,
                accuracy=95.0,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowestCharTime=1.2,
                slowCharCount=2,
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.1,
                longestCorrectStreak=19,
                longestWrongStreak=1,
                avgCorrectStreak=19.0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                wrongNum=5,
                accuracy=95.0,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowestCharTime=1.2,
                slowCharCount=2,
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.1,
                longestCorrectStreak=19,
                longestWrongStreak=1,
                avgCorrectStreak=15.8,
            )
        )
        records = gateway.get_records(50)
        assert [r["avgCorrectStreak"] for r in records] == [15.8, 19.0]
        assert [r["wrongNum"] for r in records] == [5, 5]
        assert [r["accuracy"] for r in records] == [95.0, 95.0]
        assert [r["longestCorrectStreak"] for r in records] == [19, 19]
        assert [r["longestWrongStreak"] for r in records] == [1, 1]
        assert [r["time"] for r in records] == [60.0, 60.0]
        assert [r["peakSpeed"] for r in records] == [70.0, 70.0]

    def test_registry_builds_avg_correct_streak_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 未打字场记 0.0（合法值，不是哨兵，见 ADR-405）；数值 1 位小数，
        # history_precision 为 1（与速度列同款，见 ADR-259）。
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                longest_correct_streak=19,
                longest_wrong_streak=1,
                avg_correct_streak=15.8,
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["avgCorrectStreak"] == 15.8
        assert build_slice_stats(ctx)["avg_correct_streak"] == 15.8
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).avg_correct_streak == 0.0
        assert build_history_record(empty_ctx)["avgCorrectStreak"] == 0.0
        assert build_slice_stats(empty_ctx)["avg_correct_streak"] == 0.0
        metric = next(m for m in METRICS if m.history_key == "avgCorrectStreak")
        assert metric.slice_key == "avg_correct_streak"
        assert metric.label == "平均连对"
        assert metric.unit == "字"
        assert metric.history_precision == 1
        assert list(build_history_record(ctx).keys())[-1] == "avgWrongStreak"
        assert list(build_history_record(ctx).keys())[-2] == "avgCorrectStreak"
        assert list(build_history_record(ctx).keys())[-3] == "longestWrongStreak"
        assert list(build_slice_stats(ctx).keys())[-2] == "avg_wrong_streak"
        assert list(build_slice_stats(ctx).keys())[-3] == "avg_correct_streak"
        assert list(build_slice_stats(ctx).keys())[-4] == "longest_wrong_streak"
        assert list(build_slice_stats(ctx).keys())[-5] == "longest_correct_streak"
        assert "avgAvgCorrectStreak" not in build_history_record(ctx)
        assert "peakAvgCorrectStreak" not in build_history_record(ctx)

    def test_records_order_newest_first_avg_correct_streaks_preserved(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(avgCorrectStreak=3.0))
        gateway.append_record(_record(avgCorrectStreak=2.5))
        gateway.append_record(_record(avgCorrectStreak=0.0))
        records = gateway.get_records(50)
        assert [r["avgCorrectStreak"] for r in records] == [0.0, 2.5, 3.0]
        assert sum(r["avgCorrectStreak"] for r in records) == 5.5

    def test_trend_does_not_read_avg_correct_streak(self) -> None:
        # 平均连对不进趋势聚合（见 ADR-405）：趋势逐周期桶里没有任何含
        # avgcorrectstreak 的键，周期字数均值仍由 charNum 派生（两场各
        # 100 字，avgChars 为 100.0），周期平均标顶次数仍由 biaoDingCount
        # 原值派生（3 与 12 次，avgBiaoDings 为 7.5，见 ADR-337），不读落
        # 库 avgCorrectStreak；旧记录无此键、归一为 0，若读落库值会把
        # 旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同
        # 款，见 ADR-353）。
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
                    longestCorrectStreak=19,
                    longestWrongStreak=1,
                    avgCorrectStreak=19.0,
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
                    fastestCharTime=0.1,
                    longestCorrectStreak=19,
                    longestWrongStreak=1,
                    avgCorrectStreak=15.8,
                ),
            ]
        )
        trend = gateway.get_trend("day")
        assert not any("avgcorrectstreak" in key.lower() for key in trend[-1])
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-1]["avgBiaoDings"] == 7.5
        records = gateway.get_records(50)
        assert sorted(r["avgCorrectStreak"] for r in records) == [15.8, 19.0]
        assert sum(r["avgCorrectStreak"] for r in records) == pytest.approx(34.8)


class TestAvgCorrectStreakMeasuredInEvents:
    def test_service_folds_avg_from_text_committed_events(self) -> None:
        # 真实提交流（QML onTextChanged 每次传全文，grow 为增量）：三字
        # 全对平均连对 3.0；第 4 字打错，当前连续正确 0、已闭合段累计
        # （3 字，1 段）、平均连对仍 3.0；续打 2 字全对，正确段为 3、2，
        # 平均连对 2.5；计量发生在事件流内（TextCommitted 事件折叠，无新
        # 增事件类型），回放等价逐项比对覆盖该字段；get_history_record
        # 落库 avgCorrectStreak 2.5。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        assert service.state.score_data.avg_correct_streak == 3.0
        assert service.state.current_correct_streak == 3
        assert service.state.closed_correct_streak_chars == 0
        assert service.state.closed_correct_streak_runs == 0
        service.handle_committed_text("测试打错", 1)
        assert service.state.score_data.avg_correct_streak == 3.0
        assert service.state.current_correct_streak == 0
        assert service.state.closed_correct_streak_chars == 3
        assert service.state.closed_correct_streak_runs == 1
        service.handle_committed_text("测试打错文本", 2)
        assert service.state.score_data.avg_correct_streak == 2.5
        assert service.state.current_correct_streak == 2
        assert service.state.closed_correct_streak_chars == 3
        assert service.state.closed_correct_streak_runs == 1
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgCorrectStreak"] == 2.5

    def test_correct_char_breaks_streak_and_avg_recomputes(self) -> None:
        # 5 字全对后连错 2 字（平均连对仍 5.0、当前连续正确 0），再对 1
        # 字（正确段为 5、1，平均连对 3.0、最长连对仍 5）；平均连对无
        # “历史最大值不回退”语义——它是当前已打文本的函数，见 ADR-405；
        # 回放等价。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.avg_correct_streak == 5.0
        assert service.state.current_correct_streak == 5
        service.handle_committed_text("测试打字文错错", 2)
        assert service.state.score_data.avg_correct_streak == 5.0
        assert service.state.current_correct_streak == 0
        assert service.state.closed_correct_streak_chars == 5
        assert service.state.closed_correct_streak_runs == 1
        service.handle_committed_text("测试打字文错错容", 1)
        assert service.state.score_data.avg_correct_streak == 3.0
        assert service.state.current_correct_streak == 1
        assert service.state.score_data.longest_correct_streak == 5
        assert service.verify_replay() is True

    def test_pure_append_increments_avg(self) -> None:
        # 纯追加路径（只传新增子串，begin_pos == 提交前字数）：5 字全对后
        # 只提交两个错字，逐字增量维护——错字闭合当前正确段（累计 5 字、
        # 1 段）、平均连对仍 5.0；再只提交一个正确字，新段开启，正确段为
        # 5、1，平均连对 3.0；回放等价，落库 avgCorrectStreak 3.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.avg_correct_streak == 5.0
        service.handle_committed_text("错错", 2)
        assert service.state.score_data.avg_correct_streak == 5.0
        assert service.state.current_correct_streak == 0
        assert service.state.closed_correct_streak_chars == 5
        assert service.state.closed_correct_streak_runs == 1
        assert service.state.score_data.longest_correct_streak == 5
        service.handle_committed_text("容", 1)
        assert service.state.score_data.avg_correct_streak == 3.0
        assert service.state.current_correct_streak == 1
        assert service.state.closed_correct_streak_chars == 5
        assert service.state.closed_correct_streak_runs == 1
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgCorrectStreak"] == 3.0

    def test_delete_and_overwrite_recompute_avg(self) -> None:
        # 删除与覆盖路径全量重算：7 字（对对对错对对对，正确段 3、3，平均
        # 连对 3.0）删 2 字剩“测试打错文”（正确段 3、1，平均连对 2.0、
        # 最长连对仍 3）；再删 1 字剩“测试打错”（正确段 3，平均连对 3.0、
        # 当前连续正确 0）；覆盖改对第 4 字（“测试打字文内”，第 6 字仍
        # 错），正确段 5，平均连对 5.0、最长连对升为 5；回放等价，落库
        # avgCorrectStreak 5.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        service.handle_committed_text("测试打错", 1)
        service.handle_committed_text("测试打错文本内", 3)
        assert service.state.score_data.avg_correct_streak == 3.0
        assert service.state.score_data.longest_correct_streak == 3
        service.handle_committed_text("测试打错文", -2)
        assert service.state.score_data.avg_correct_streak == 2.0
        assert service.state.score_data.longest_correct_streak == 3
        assert service.state.score_data.char_count == 5
        service.handle_committed_text("测试打错", -1)
        assert service.state.score_data.avg_correct_streak == 3.0
        assert service.state.current_correct_streak == 0
        assert service.state.score_data.char_count == 4
        service.handle_committed_text("测试打字文内", 2)
        assert service.state.score_data.avg_correct_streak == 5.0
        assert service.state.score_data.longest_correct_streak == 5
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgCorrectStreak"] == 5.0

    def test_avg_changes_via_overwrite_recompute(self) -> None:
        # 全量重算路径能改变平均连对：5 字全对（平均连对 5.0），删 2 字
        # 回到 3 字全对（平均连对 3.0）；覆盖重打为“测错打错文”（对错对
        # 错对，正确段 1、1、1），重算后平均连对降为 1.0、最长连对仍 5
        # （历史最大值不回退，见 ADR-399）；回放等价，落库
        # avgCorrectStreak 1.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.avg_correct_streak == 5.0
        service.handle_committed_text("测试打", -2)
        assert service.state.score_data.avg_correct_streak == 3.0
        assert service.state.score_data.char_count == 3
        service.handle_committed_text("测错打错文", 2)
        assert service.state.score_data.avg_correct_streak == 1.0
        assert service.state.current_correct_streak == 1
        assert service.state.score_data.longest_correct_streak == 5
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgCorrectStreak"] == 1.0

    def test_all_wrong_session_avg_is_zero(self) -> None:
        # 全错场：无正确段，平均连对 0.0（合法值，不是哨兵，见 ADR-405）；
        # 最长连对 0、最长连错 3；回放等价，落库 avgCorrectStreak 0.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("错错错", 3)
        assert service.state.score_data.avg_correct_streak == 0.0
        assert service.state.score_data.longest_correct_streak == 0
        assert service.state.score_data.longest_wrong_streak == 3
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgCorrectStreak"] == 0.0

    def test_clear_and_reload_remeasures_avg(self) -> None:
        # 首局平均连对 3.0；clear + 重载文本，第二局平均连对 5.0——
        # SessionCleared 与 TotalCharsSet 均归零，重新计量，见 ADR-405。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        service.handle_committed_text("测试打错错", 2)
        assert service.state.score_data.avg_correct_streak == 3.0
        service.clear()
        assert service.state.score_data.avg_correct_streak == 0.0
        assert service.state.closed_correct_streak_chars == 0
        assert service.state.closed_correct_streak_runs == 0
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        service.handle_committed_text("测试打字文错错错", 3)
        assert service.state.score_data.avg_correct_streak == 5.0
        assert service.verify_replay() is True

    def test_hundred_char_sessions_differ_only_in_avg(self) -> None:
        # 百字鉴别例（见 ADR-405）：两场各 100 字、错字同为 5、最长连对
        # 同为 19、最长连错同为 1，A 场连对段 19、19、19、19、19（平均
        # 连对 19.0），B 场连对段 19、19、19、19、9、10（平均连对 15.8）；
        # 事件流折叠直接算出该值，不必由既有 32 列反推。
        doc = "测" * 100
        service_a = TypingService()
        service_a.set_total_chars(100)
        service_a.set_plain_doc(doc)
        service_a.handle_committed_text(_with_errors(100, (19, 39, 59, 79, 99)), 100)
        assert service_a.state.score_data.char_count == 100
        assert service_a.state.score_data.wrong_char_count == 5
        assert service_a.state.score_data.longest_correct_streak == 19
        assert service_a.state.score_data.longest_wrong_streak == 1
        assert service_a.state.score_data.avg_correct_streak == 19.0
        assert service_a.verify_replay() is True
        assert service_a.get_history_record()["avgCorrectStreak"] == 19.0
        service_b = TypingService()
        service_b.set_total_chars(100)
        service_b.set_plain_doc(doc)
        service_b.handle_committed_text(_with_errors(100, (19, 39, 59, 79, 89)), 100)
        assert service_b.state.score_data.char_count == 100
        assert service_b.state.score_data.wrong_char_count == 5
        assert service_b.state.score_data.longest_correct_streak == 19
        assert service_b.state.score_data.longest_wrong_streak == 1
        assert service_b.state.score_data.avg_correct_streak == 15.8
        assert service_b.verify_replay() is True
        assert service_b.get_history_record()["avgCorrectStreak"] == 15.8


class TestRecentResultsRenderAvgCorrectStreak:
    def test_thirty_three_headers_in_order_with_avg_correct_streak_last(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "id: hAvgCorrectStreak" in code
        assert 'text: qsTr("平均连对")' in code
        # 既有三十二列顺序不动，平均连对列在最长连错之后、表头末位。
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
            < code.index("id: hLongestCorrectStreak\n")
            < code.index("id: hLongestWrongStreak\n")
            < code.index("id: hAvgCorrectStreak\n")
        )

    def test_avg_correct_streak_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbr = code[code.index("id: hAvgCorrectStreak\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_avg_correct_streak_format_one_decimal_chars_and_fallback(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "function _formatAvgCorrectStreak(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(1) + qsTr("字");' in code
        # 0.0 是合法值直接显示（无正确字场记 0.0 是落库值本身，与速度
        # 同款，见 ADR-259），不设“-”哨兵，与错字 / 回改 / 退格等计数列
        # 同款，见 ADR-363；格式化函数内不得出现 value <= 0 哨兵守卫
        # （与首字耗时 / 最快字耗时列 0.0 为“未测得”哨兵不同，见
        # ADR-395 / ADR-397）。
        fn = code[code.index("function _formatAvgCorrectStreak(value)") :]
        fn = fn[: fn.index("}\n")]
        assert "value <= 0" not in fn
        assert "toFixed(1)" in fn
        assert code.count("Phase 129-part1") == 2
        assert code.count("_formatAvgCorrectStreak(") == 2

    def test_delegate_cell_reads_row_avg_correct_streak_at_row_end(
        self,
    ) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatAvgCorrectStreak(rowData.avgCorrectStreak) : "-"'
            in code
        )
        # 行末单元格：最长连错单元格仍在平均连对单元格之前。
        assert code.index(
            "_formatLongestWrongStreak(rowData.longestWrongStreak)"
        ) < code.index("_formatAvgCorrectStreak(rowData.avgCorrectStreak)")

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
        assert 'text: qsTr("最快字耗时")' in code
        assert 'text: qsTr("最长连对")' in code
        assert 'text: qsTr("最长连错")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 平均连对列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase129:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-405"
        assert "Phase 129-part1" in _read(ADR)
        assert "Phase 129-part1" in _read(ARCH)
        assert "ADR-405" in _read(ARCH)
