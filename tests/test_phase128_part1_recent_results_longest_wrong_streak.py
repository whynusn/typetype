"""个人中心最近成绩最长连错列（Phase 128-part1，见 ADR-403）。

缺口：注册表 28 项指标至此全部有 history_key 且全部进表（Phase 127
收口），最近成绩表三十一列已补齐全部落库的单场原值、三个比率、一个慢
字极值、一个慢字广度、一个慢字总和、一个开局耗时、一个单字流畅极值与
一个正确性分布极值，但“本场连续打错的字数的最大值”从未落库为单值——
要比较两场“谁错得更集中”仍无单场原值可读（例如两场各打 100 字、速度
同为 100.0 字/分、耗时同为 60.0 秒、错字同为 5、正确字同为 95、峰值速
度同为 70.0、正确率同为 95.0%、击键总数同为 300、回改同为 5 次、回改率
同为 5.0%、退格同为 10 键、退格率同为 10.0%、打词率同为 40.0%、标顶同
为 3 次、标顶率同为 3.0%、峰值击键同为 6.2 键/秒、最短码长同为 1.80
键/字、平均码长同为 3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0
字/分、字准同为 95.0%、有效字数同为 75 字、键准同为 91.67%、最慢字耗
时同为 1.2 秒、慢字个数同为 2 个、慢字总耗时同为 2.3 秒、首字耗时同为
0.8 秒、最快字耗时同为 0.1 秒、最长连对同为 19 字，一场错字均匀分散
（最长连错 1 字）、另一场错字两两成对后接三单（最长连错 2 字），最长连
错分别为 1 字与 2 字——本例两场错字总数相同、最长连对相同，因最长连错
计逐字正确性序列里的最长连续错误段，不是总数的函数，见 ADR-403）。

本轮：历史记录自本轮起落库 longestWrongStreak——注册表末位新增
Metric（history_key 为 "longestWrongStreak"、slice_key 为
"longest_wrong_streak"、label 为“最长连错”、unit 为 "字"、
history_precision 为 None（计数原样输出，与慢字个数列同款，见
ADR-391）；分片快照同步新增该键）；网关 _normalize_record 以 _safe_int
归一（缺失 / 非法 / 负值钳制为 0，与慢字个数列同款，见 ADR-391）；
事件溯源计量：TextCommitted 事件流内折叠，无新增事件类型（逐字正确性
已在事件流内，见 ADR-403；纯追加路径逐字增量更新，覆盖 / 替换 / 删除
路径按已打文本全量重算，历史最大值不回退，与峰值速度“峰值不回退”同款
语义；SessionCleared 与 TotalCharsSet 均归零；states_equal 覆盖该字段，
verify_replay 等价，见 ADR-403；无 get_history_record 回退路径——最长
连错的数据已在事件流内，未走捕获即无此值，不存在“未捕获需现算”的第二
来源，与最快字耗时需回退路径不同，见 ADR-397）；趋势图不加指标（旧记
录无此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，与 Phase 103
keyStrokeCount 旧记录口径同款，见 ADR-353）；本轮无趋势均值交叉核对——
最长连错不进趋势聚合；ProfileRecentResults 新增“最长连错”列（表头末
位、行末单元格），单场 longestWrongStreak 原值整数计数、单位“字”
（与慢字个数列同款整数量纲，见 ADR-391）；0 是合法值（未打出连续错误
字的场记 0 是落库值本身），显示侧直接显示 0，不设“-”哨兵，与错字 /
回改 / 退格等计数列同款，见 ADR-363。既有三十一列顺序、取值、行高、
斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动。不联网、不启动 UI。
Phase 132 演进（见 ADR-411）：趋势自此读落库 longestWrongStreak 派生
avgLongestWrongStreak，本文件 test_trend_does_not_read_longest_wrong_streak
已随之改为 test_trend_reads_longest_wrong_streak_as_avg；其余断言不变。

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
from src.backend.domain.services.typing_service import TypingService
from src.backend.models.entity.session_stat import SessionStat

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "403-phase128-part1-recent-results-longest-wrong-streak.md"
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


class TestGatewayRecordsCarryLongestWrongStreak:
    def test_two_sessions_differing_in_longest_wrong_streak_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时同
        # 慢字个数同慢字总耗时同首字耗时同最快字耗时同最长连对：两场除最长
        # 连错外同高——最长连错即本场连续打错的字数的最大值（1 字与 2 字），
        # 最长连错列把落库原值直接读出，不必由既有 31 列反推（需要逐字正
        # 确性序列，错字数只给总数不给位置分布，见 ADR-403）。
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
                longestWrongStreak=2,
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
        assert records[0]["longestWrongStreak"] == 2
        assert records[1]["longestWrongStreak"] == 1

    def test_missing_or_invalid_longest_wrong_streak_normalizes(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 longestWrongStreak 键（_record 默认不带此键）；其余为
        # 非法 / None / 负值；_safe_int 把三者一律钳制为 0（与慢字个数列同
        # 款，见 ADR-391；与最快字耗时列负值落库保留不同——计数列无负值语
        # 义）；末条 2.7 截断为 2（int 截断，与 keyStrokeCount 同款）。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, longestWrongStreak="bad"))
        gateway.append_record(_record(speed=80.0, longestWrongStreak=None))
        gateway.append_record(_record(speed=80.0, longestWrongStreak=-5))
        gateway.append_record(_record(speed=80.0, longestWrongStreak=2.7))
        records = gateway.get_records(50)
        # 记录按最新在前返回。
        assert [r["longestWrongStreak"] for r in records] == [2, 0, 0, 0, 0]

    def test_longest_wrong_streak_is_not_wrong_or_correct_or_accuracy(
        self,
    ) -> None:
        # 最长连错不是错字数：同错字 5 个的两场，最长连错可为 1 字或 2
        # 字；也不是正确字数（同为 95 字）或字准（同为 95.0%）或最长连对
        # （同为 19 字）——总数相同、位置分布不同，最长连错仍可不同，见
        # ADR-403。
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
                longestWrongStreak=2,
            )
        )
        records = gateway.get_records(50)
        assert [r["longestWrongStreak"] for r in records] == [2, 1]
        assert [r["wrongNum"] for r in records] == [5, 5]
        assert [r["accuracy"] for r in records] == [95.0, 95.0]
        assert [r["longestCorrectStreak"] for r in records] == [19, 19]
        assert [r["time"] for r in records] == [60.0, 60.0]
        assert [r["peakSpeed"] for r in records] == [70.0, 70.0]

    def test_registry_builds_longest_wrong_streak_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 未打字场记 0（合法值，不是哨兵，见 ADR-403）；计数原样输出，
        # history_precision 为 None（与慢字个数列同款，见 ADR-391）。
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                longest_correct_streak=19,
                longest_wrong_streak=2,
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["longestWrongStreak"] == 2
        assert build_slice_stats(ctx)["longest_wrong_streak"] == 2
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).longest_wrong_streak == 0
        assert build_history_record(empty_ctx)["longestWrongStreak"] == 0
        assert build_slice_stats(empty_ctx)["longest_wrong_streak"] == 0
        metric = next(m for m in METRICS if m.history_key == "longestWrongStreak")
        assert metric.slice_key == "longest_wrong_streak"
        assert metric.label == "最长连错"
        assert metric.unit == "字"
        assert metric.history_precision is None
        assert list(build_history_record(ctx).keys())[-1] == "avgWrongStreak"
        assert list(build_history_record(ctx).keys())[-2] == "avgCorrectStreak"
        assert list(build_history_record(ctx).keys())[-3] == "longestWrongStreak"
        assert list(build_slice_stats(ctx).keys())[-2] == "avg_wrong_streak"
        assert list(build_slice_stats(ctx).keys())[-3] == "avg_correct_streak"
        assert list(build_slice_stats(ctx).keys())[-4] == "longest_wrong_streak"
        assert list(build_slice_stats(ctx).keys())[-5] == "longest_correct_streak"
        assert "avgLongestWrongStreak" not in build_history_record(ctx)
        assert "peakLongestWrongStreak" not in build_history_record(ctx)

    def test_records_order_newest_first_longest_wrong_streaks_preserved(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(longestWrongStreak=1))
        gateway.append_record(_record(longestWrongStreak=2))
        gateway.append_record(_record(longestWrongStreak=0))
        records = gateway.get_records(50)
        assert [r["longestWrongStreak"] for r in records] == [0, 2, 1]
        assert sum(r["longestWrongStreak"] for r in records) == 3

    def test_trend_reads_longest_wrong_streak_as_avg(self) -> None:
        # Phase 132-part1 起最长连错进趋势聚合（见 ADR-411，本测试由
        # test_trend_does_not_read_longest_wrong_streak 随之改名）：趋势逐周期
        # 新增 avgLongestWrongStreak——周期内各场 longestWrongStreak 原值的均值
        # （两场 1 与 2 字，均值 1.5），且是趋势项里唯一含 longestWrongStreak
        # 的键；周期字数均值仍由 charNum 派生（两场各 100 字，avgChars 为
        # 100.0），周期平均标顶次数仍由 biaoDingCount 原值派生（3 与 12 次，
        # avgBiaoDings 为 7.5，见 ADR-337）；旧记录无此键、归一为 0，若含旧场会把
        # 周期均值拉低（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）。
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
                    longestWrongStreak=2,
                ),
            ]
        )
        trend = gateway.get_trend("day")
        assert [k for k in trend[-1] if "longestwrongstreak" in k.lower()] == [
            "avgLongestWrongStreak"
        ]
        assert trend[-1]["avgLongestWrongStreak"] == 1.5
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-1]["avgBiaoDings"] == 7.5
        records = gateway.get_records(50)
        assert sorted(r["longestWrongStreak"] for r in records) == [1, 2]
        assert sum(r["longestWrongStreak"] for r in records) == 3


class TestLongestWrongStreakMeasuredInEvents:
    def test_service_folds_streak_from_text_committed_events(self) -> None:
        # 真实提交流（QML onTextChanged 每次传全文，grow 为增量）：三字
        # 全对最长连错 0；第 4 字打错，当前连续错误 1、最长连错 1；续打
        # 3 字全对，当前连续错误 0、最长连错仍 1；计量发生在事件流内
        # （TextCommitted 事件折叠，无新增事件类型），回放等价逐项比对覆
        # 盖该字段；get_history_record 落库 longestWrongStreak 1。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        assert service.state.score_data.longest_wrong_streak == 0
        assert service.state.current_wrong_streak == 0
        service.handle_committed_text("测试打错", 1)
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.state.current_wrong_streak == 1
        service.handle_committed_text("测试打错文本内", 3)
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.state.current_wrong_streak == 0
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["longestWrongStreak"] == 1

    def test_correct_char_breaks_wrong_streak_and_max_is_kept(self) -> None:
        # 5 字全对后连错 2 字（最长连错 2、当前连续错误 2），再对 1 字
        # （最长连错仍 2、当前连续错误 0）：历史最大值不回退（与峰值速度
        # 同款语义，见 ADR-403）；回放等价。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.longest_wrong_streak == 0
        assert service.state.current_wrong_streak == 0
        service.handle_committed_text("测试打字文错错", 2)
        assert service.state.score_data.longest_wrong_streak == 2
        assert service.state.current_wrong_streak == 2
        service.handle_committed_text("测试打字文错错容", 1)
        assert service.state.score_data.longest_wrong_streak == 2
        assert service.state.current_wrong_streak == 0
        assert service.verify_replay() is True

    def test_pure_append_increments_wrong_streak(self) -> None:
        # 纯追加路径（只传新增子串，begin_pos == 提交前字数）：5 字全对后
        # 只提交两个错字，逐字增量更新——当前连续错误 1 再 2、最长连错 2；
        # 再只提交一个正确字，当前连续错误清零、最长连错仍 2；回放等价，
        # 落库 longestWrongStreak 2。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.longest_wrong_streak == 0
        service.handle_committed_text("错错", 2)
        assert service.state.score_data.longest_wrong_streak == 2
        assert service.state.current_wrong_streak == 2
        assert service.state.score_data.longest_correct_streak == 5
        assert service.state.current_correct_streak == 0
        service.handle_committed_text("容", 1)
        assert service.state.score_data.longest_wrong_streak == 2
        assert service.state.current_wrong_streak == 0
        assert service.state.current_correct_streak == 1
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["longestWrongStreak"] == 2

    def test_delete_and_overwrite_recompute_streak(self) -> None:
        # 删除与覆盖路径全量重算：7 字（对对对错对对对，最长连错 1、当前连
        # 续错误 0）删 2 字剩“测试打错文”，末尾连续错误 0、最长连错仍 1；
        # 再删 1 字剩“测试打错”，末尾是错字（当前连续错误 1、最长连错仍
        # 1）；覆盖改对第 4 字（“测试打字文内”，第 6 字仍错），最长连对升
        # 为 5、最长连错仍 1、当前连续错误 1；回放等价，落库
        # longestWrongStreak 1。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        service.handle_committed_text("测试打错", 1)
        service.handle_committed_text("测试打错文本内", 3)
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.state.current_wrong_streak == 0
        service.handle_committed_text("测试打错文", -2)
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.state.current_wrong_streak == 0
        assert service.state.score_data.char_count == 5
        service.handle_committed_text("测试打错", -1)
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.state.current_wrong_streak == 1
        assert service.state.score_data.char_count == 4
        service.handle_committed_text("测试打字文内", 2)
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.state.current_wrong_streak == 1
        assert service.state.score_data.longest_correct_streak == 5
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["longestWrongStreak"] == 1

    def test_wrong_streak_grows_via_overwrite_recompute(self) -> None:
        # 全量重算路径也能抬高最长连错：5 字全对后连错 2 字（最长连错 2），
        # 删 2 字回到 5 字全对（当前连续错误 0、最长连错仍 2）；覆盖重打
        # 3 个错字（“测试打字文错错错”，第 6–8 字错），重算后最长连错升为
        # 3、当前连续错误 3；回放等价，落库 longestWrongStreak 3。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        service.handle_committed_text("测试打字文错错", 2)
        assert service.state.score_data.longest_wrong_streak == 2
        assert service.state.current_wrong_streak == 2
        service.handle_committed_text("测试打字文", -2)
        assert service.state.score_data.longest_wrong_streak == 2
        assert service.state.current_wrong_streak == 0
        assert service.state.score_data.char_count == 5
        service.handle_committed_text("测试打字文错错错", 3)
        assert service.state.score_data.longest_wrong_streak == 3
        assert service.state.current_wrong_streak == 3
        assert service.state.score_data.longest_correct_streak == 5
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["longestWrongStreak"] == 3

    def test_clear_and_reload_remeasures_streak(self) -> None:
        # 首局最长连错 2；clear + 重载文本，第二局连错 3 字，最长连错
        # 3——SessionCleared 与 TotalCharsSet 均归零，重新计量，
        # 见 ADR-403。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        service.handle_committed_text("测试打错错", 2)
        assert service.state.score_data.longest_wrong_streak == 2
        service.clear()
        assert service.state.score_data.longest_wrong_streak == 0
        assert service.state.current_wrong_streak == 0
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        service.handle_committed_text("测试打字文错错错", 3)
        assert service.state.score_data.longest_wrong_streak == 3
        assert service.verify_replay() is True


class TestRecentResultsRenderLongestWrongStreak:
    def test_thirty_two_headers_in_order_with_longest_wrong_streak_last(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "id: hLongestWrongStreak" in code
        assert 'text: qsTr("最长连错")' in code
        # 既有三十一列顺序不动，最长连错列在最长连对之后、表头末位。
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
        )

    def test_longest_wrong_streak_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbr = code[code.index("id: hLongestWrongStreak\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_longest_wrong_streak_format_integer_chars_and_fallback(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "function _formatLongestWrongStreak(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("字");' in code
        # 0 是合法值直接显示（未打出连续错误字的场记 0 是落库值本身，与
        # 速度同款，见 ADR-259），不设“-”哨兵，与错字 / 回改 / 退格等计
        # 数列同款，见 ADR-363。
        assert code.count("Phase 128-part1") == 2
        assert code.count("_formatLongestWrongStreak(") == 2

    def test_delegate_cell_reads_row_longest_wrong_streak_at_row_end(
        self,
    ) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatLongestWrongStreak(rowData.longestWrongStreak) : "-"'
            in code
        )
        # 行末单元格：最长连对单元格仍在最长连错单元格之前。
        assert code.index(
            "_formatLongestCorrectStreak(rowData.longestCorrectStreak)"
        ) < code.index("_formatLongestWrongStreak(rowData.longestWrongStreak)")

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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 最长连错列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase128:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-403"
        assert "Phase 128-part1" in _read(ADR)
        assert "Phase 128-part1" in _read(ARCH)
        assert "ADR-403" in _read(ARCH)
