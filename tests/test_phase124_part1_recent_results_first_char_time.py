"""个人中心最近成绩首字耗时列（Phase 124-part1，见 ADR-395）。

缺口：注册表 24 项指标至此全部有 history_key 且全部进表（Phase 123
收口），最近成绩表二十八列已补齐全部落库的单场原值、三个比率、一个慢
字极值、一个慢字广度与一个慢字总和，但“按下「开始」到打出第一个字之
间计时器累计的用时”从未落库为单值——要比较两场“开局谁更快进入状态”
仍无单场原值可读（例如两场各打 100 字、速度同为 100.0 字/分、耗时同
为 60.0 秒、错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为
95.0%、击键总数同为 300、回改同为 5 次、回改率同为 5.0%、退格同为 10
键、退格率同为 10.0%、打词率同为 40.0%、标顶同为 3 次、标顶率同为
3.0%、峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、平均码长同为
3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0 字/分、字准同为
95.0%、有效字数同为 75 字、键准同为 91.67%、最慢字耗时同为 1.2 秒、
慢字个数同为 2 个、慢字总耗时同为 2.3 秒，一场按下「开始」后 0.8 秒打
出第一个字、另一场 2.4 秒才打出第一个字，首字耗时分别为 0.8 秒与 2.4
秒——本例两场耗时（总用时）相同，因首字耗时计的是开局一段，不是整场，
见 ADR-395）。

本轮：历史记录自本轮起落库 firstCharTime——注册表末位新增 Metric
（history_key 为 "firstCharTime"、slice_key 为 "first_char_time"、
label 为“首字耗时”、unit 为 "秒"、history_precision 为默认 2，与最慢
字耗时列同款；分片快照同步新增该键）；网关 _normalize_record 以
_safe_float 归一（缺失 / 非法归 0.0，负值落库保留、显示侧兜底，与最慢
字耗时列同款，见 ADR-389）；事件溯源计量：首个正向 TextCommitted 事件
在 apply_event 内以 SessionStarted 写下的 last_commit_time_ms 为锚点
计首字耗时（单调时钟毫秒差，round(..., 1)；暂停后恢复重锚，暂停区间
不计入，与用时口径一致；未按「开始」直接提交不计量；只计一次，删光
重打不重计；SessionCleared 与 TotalCharsSet 均归零；states_equal 覆
盖该字段，verify_replay 等价，见 ADR-395）；TypingService.get_history_record
无改动——首字耗时由事件流计量进 score_data，注册表取值与事件流同源；
趋势图不加指标（旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低周
期均值，与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；本
轮无趋势均值交叉核对——首字耗时不进趋势聚合；ProfileRecentResults
新增“首字耗时”列（表头末位、行末单元格），单场 firstCharTime 原值数
值 1 位小数、单位“秒”，与最慢字耗时列同款秒数量纲（见 ADR-389）；
0.0 是“未测得”哨兵，显示侧以 "-" 兜底（与峰值码长列同款，见
ADR-371）；不是耗时列——耗时是单场 time 总用时（见 ADR-259），首字耗
时计开局一段；不是最慢字耗时列——最慢字耗时是单场慢字条目中的最大单
字平均耗时（秒，见 ADR-389），首字耗时与慢字条目无关。既有二十八列顺
序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势
图、统计卡片、导出、快照与明细载体均不动。不联网、不启动 UI。
"""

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
    / "395-phase124-part1-recent-results-first-char-time.md"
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


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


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


class TestGatewayRecordsCarryFirstCharTime:
    def test_two_sessions_differing_in_first_char_time_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时同
        # 慢字个数同慢字总耗时：两场除首字耗时外同高——首字耗时即按下
        # 「开始」到打出第一个字之间计时器累计的用时（0.8 秒与 2.4 秒），
        # 首字耗时列把落库原值直接读出，不必由耗时反推（耗时是整场总用时，
        # 与首字耗时无关，见 ADR-395）。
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
        # 字准列同款，见 ADR-389），不由网关钳制为 0。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, firstCharTime="bad"))
        gateway.append_record(_record(speed=80.0, firstCharTime=None))
        gateway.append_record(_record(speed=80.0, firstCharTime=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回。
        assert [r["firstCharTime"] for r in records] == [-5.0, 0.0, 0.0, 0.0]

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

    def test_registry_builds_first_char_time_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 未测得场记 0.0（哨兵，见 ADR-395）；1.8 秒原值直通。
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                first_char_time=1.8,
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["firstCharTime"] == 1.8
        assert build_slice_stats(ctx)["first_char_time"] == 1.8
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).first_char_time == 0.0
        assert build_history_record(empty_ctx)["firstCharTime"] == 0.0
        assert build_slice_stats(empty_ctx)["first_char_time"] == 0.0
        metric = next(m for m in METRICS if m.history_key == "firstCharTime")
        assert metric.slice_key == "first_char_time"
        assert metric.label == "首字耗时"
        assert metric.unit == "秒"
        assert metric.history_precision == 2
        # Phase 129-part1 演进：注册表末位新增 avgCorrectStreak，历史记录
        # 末键随之变为 avgCorrectStreak，longestWrongStreak 为其前一位、
        # longestCorrectStreak 为其前两位。
        assert list(build_history_record(ctx).keys())[-1] == "avgCorrectStreak"
        assert list(build_history_record(ctx).keys())[-2] == "longestWrongStreak"
        assert list(build_history_record(ctx).keys())[-3] == "longestCorrectStreak"
        assert "avgFirstCharTime" not in build_history_record(ctx)
        assert "peakFirstCharTime" not in build_history_record(ctx)

    def test_records_order_newest_first_first_char_times_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(firstCharTime=0.8))
        gateway.append_record(_record(firstCharTime=2.4))
        gateway.append_record(_record(firstCharTime=0.0))
        records = gateway.get_records(50)
        assert [r["firstCharTime"] for r in records] == [0.0, 2.4, 0.8]
        assert sum(r["firstCharTime"] for r in records) == 3.2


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


class TestRecentResultsRenderFirstCharTime:
    def test_twenty_nine_headers_in_order_with_first_char_time_last(self) -> None:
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
        hbr = code[code.index("id: hFirstCharTime\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_first_char_time_format_one_decimal_seconds_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatFirstCharTime(value)" in code
        assert (
            'if (value === undefined || value === null || value <= 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(1) + qsTr("秒");' in code
        # 0.0 是“未测得”哨兵，显示 "-"（与峰值码长列同款，见 ADR-371），
        # 与最慢字耗时列 0.0 可直显不同，见 ADR-395。
        assert code.count("Phase 124-part1") == 2
        assert code.count("_formatFirstCharTime(") == 2

    def test_delegate_cell_reads_row_first_char_time_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatFirstCharTime(rowData.firstCharTime) : "-"' in code
        )
        # 行末单元格：慢字总耗时单元格仍在首字耗时单元格之前。
        assert code.index(
            "_formatSlowCharTotalTime(rowData.slowCharTotalTime)"
        ) < code.index("_formatFirstCharTime(rowData.firstCharTime)")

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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 首字耗时列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase124:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-395"
        assert "Phase 124-part1" in _read(ADR)
        assert "Phase 124-part1" in _read(ARCH)
        assert "ADR-395" in _read(ARCH)
