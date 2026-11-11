"""个人中心最近成绩单场慢字个数列（Phase 122-part1，见 ADR-391）。

缺口：注册表 22 项指标至此全部有 history_key 且全部进表（Phase 121
收口），但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 /
回改率 / 退格率 / 标顶率 / 最慢字耗时）仍无单场慢字个数落库原值——慢字
个数 slow_char_count = len(slow_chars）是已落库 slowChars 明细派生的
单场原值：慢字条目 slowChars（最慢 10 字明细）每场已落库，但其条目数
从未落库为单值，要比较两场“本场有多少字打得慢”仍需逐行数 slowChars
条目心算（例如两场各打 100 字、速度同为 100.0 字/分、耗时同为 60.0 秒、
错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为 95.0%、击键总
数同为 300、回改同为 5 次、回改率同为 5.0%、退格同为 10 键、退格率同为
10.0%、打词率同为 40.0%、标顶同为 3 次、标顶率同为 3.0%、峰值击键同为
6.2 键/秒、最短码长同为 1.80 键/字、平均码长同为 3.00 键/字、击键同为
5.0 键/秒、有效速度同为 95.0 字/分、字准同为 95.0%、有效字数同为 75 字、
键准同为 91.67%、最慢字耗时同为 1.2 秒，一场慢字 1 条、一场慢字 8 条，
慢字个数分别为 1 个与 8 个——本例两场最慢字耗时相同，因最慢字耗时只计
最大单字耗时、与条目数无关，见 ADR-391）。

本轮：历史记录自本轮起落库 slowCharCount——注册表末位新增
Metric（history_key 为 "slowCharCount"、slice_key 为
"slow_char_count"、label 为“慢字个数”、unit 为 "个"、
history_precision 为 None（计数类原样输出，与回改 / 退格 / 标顶计数
同款）；分片快照同步新增该键）；网关 _normalize_record 以 _safe_int
归一（缺失 / 非法 / 负值钳制为 0，与退格次数列同款，见 ADR-363）；
TypingService 无改动——Phase 121 已在 get_history_record 回写慢字条目
进 score_data，注册表取值与记录 slowChars 同源（见 ADR-389）；趋势图
不加指标（旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值，
与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353；旧记录虽有
slowChars 可派生，但趋势侧是否读 slowChars 派生另议，不在本轮）；
ProfileRecentResults 新增“慢字个数”列（表头末位、行末单元格），单场
slowCharCount 原值整数计数、单位“个”，与标顶列同款整数量纲（见
ADR-367）；缺失 / 非法 / 负值显示侧以 "-" 兜底（0 可直显：无慢字的场
记 0 是落库值本身，与速度同款，见 ADR-259）；不是最慢字耗时列——最慢
字耗时是单场慢字条目中的最大单字平均耗时（秒，见 ADR-389），慢字个数
是其条目数；不是 slowChars 明细——slowChars 是单场最慢 10 字明细
（字，秒），慢字个数是其条目数单值。数值上慢字个数等于 slowChars 的
条目数，但列是落库原值直显——与正确率列同款（正确率亦由 charNum /
wrongNum 派生仍独立成列，见 ADR-283），不是显示侧反推。既有二十六列
顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动。不联网、不启动 UI。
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
    / "391-phase122-part1-recent-results-slow-char-count.md"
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


class _StubSlowCharStatsService:
    """只提供 get_slow_entries 的桩：模拟未走 capture_slow_chars 的回退路径。"""

    def __init__(self, entries):
        self._entries = entries

    def get_slow_entries(
        self, text, threshold_ms=500.0, limit=10, phrase_positions=None
    ):
        return list(self._entries)


class TestGatewayRecordsCarrySlowCharCount:
    def test_two_sessions_differing_in_slow_char_count_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时：
        # 两场除慢字明细与慢字个数外同高——慢字个数即 len(slowChars）
        # （1 个与 8 个），慢字个数列把落库原值直接读出，不必逐行数
        # slowChars 条目心算（与正确率列同款落库原值直显，见 ADR-283）。
        # 数值耦合不回避：两场 slowChars 明细亦不同（条目数分别为 1 与
        # 8），因慢字个数由 slowChars 决定；但最慢字耗时（1.2 秒）两场
        # 相同——最慢字耗时只计最大单字耗时、与条目数无关，见 ADR-391。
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
                slowChars=[("测", 1.2)],
                slowCharCount=1,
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
                slowChars=[
                    ("难", 1.2),
                    ("测", 1.1),
                    ("试", 1.0),
                    ("打", 0.9),
                    ("字", 0.8),
                    ("慢", 0.7),
                    ("卡", 0.6),
                    ("顿", 0.5),
                ],
                slowCharCount=8,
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
        assert records[0]["slowCharCount"] == 8
        assert records[1]["slowCharCount"] == 1

    def test_missing_or_invalid_slow_char_count_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 slowCharCount 键（_record 默认不带此键）；其余三条为
        # 非法 / None / 负值；_safe_int 把四者一律钳制为 0（与退格次数
        # 列同款，见 ADR-363），不由网关保留负值落库。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, slowCharCount="bad"))
        gateway.append_record(_record(speed=80.0, slowCharCount=None))
        gateway.append_record(_record(speed=80.0, slowCharCount=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回。
        assert [r["slowCharCount"] for r in records] == [0, 0, 0, 0]

    def test_slow_char_count_is_not_slowest_char_time(self) -> None:
        # 慢字个数不是最慢字耗时：最慢字耗时 1.2 秒的场，慢字个数可为
        # 1 个、0 个（无慢字场 slowChars 为空、个数为 0）或 8 个（最慢字
        # 耗时只计最大单字耗时、慢字个数计条目数，见 ADR-391）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                slowChars=[("测", 1.2)],
                slowestCharTime=1.2,
                slowCharCount=1,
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
                slowCharCount=0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                slowChars=[("难", 1.2), ("测", 1.1)],
                slowestCharTime=1.2,
                slowCharCount=2,
            )
        )
        records = gateway.get_records(50)
        assert [r["slowCharCount"] for r in records] == [2, 0, 1]
        assert [r["slowChars"] for r in records] == [
            [("难", 1.2), ("测", 1.1)],
            [],
            [("测", 1.2)],
        ]
        assert [r["slowestCharTime"] for r in records] == [1.2, 0.0, 1.2]
        assert [r["time"] for r in records] == [60.0, 60.0, 60.0]
        assert [r["peakSpeed"] for r in records] == [70.0, 70.0, 70.0]

    def test_registry_builds_slow_char_count_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 无慢字场记 0；条目数即 len(slow_chars)，不依赖秒数大小。
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                slow_chars=[("测", 1.5), ("试", 3.5)],
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["slowCharCount"] == 2
        assert build_slice_stats(ctx)["slow_char_count"] == 2
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).slow_char_count == 0
        assert build_history_record(empty_ctx)["slowCharCount"] == 0
        assert build_slice_stats(empty_ctx)["slow_char_count"] == 0
        metric = next(m for m in METRICS if m.history_key == "slowCharCount")
        assert metric.slice_key == "slow_char_count"
        assert metric.label == "慢字个数"
        assert metric.unit == "个"
        assert metric.history_precision is None

    def test_service_history_record_carries_slow_char_count(self) -> None:
        # 未走 capture_slow_chars 的回退路径：get_history_record 内现算
        # slow_chars 后回写进 score_data（Phase 121 已落地，见 ADR-389），
        # 注册表取值（ctx.stat.slow_char_count）与记录 slowChars 读同一份
        # 慢字条目；本轮 TypingService 无改动，只断言同源结果。
        service = TypingService(
            char_stats_service=_StubSlowCharStatsService([("慢", 2.2), ("字", 1.1)])
        )
        record = service.get_history_record()
        assert record["slowChars"] == [("慢", 2.2), ("字", 1.1)]
        assert record["slowCharCount"] == 2
        assert record["slowestCharTime"] == 2.2

    def test_records_order_newest_first_slow_char_counts_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(slowCharCount=1))
        gateway.append_record(_record(slowCharCount=5))
        gateway.append_record(_record(slowCharCount=0))
        records = gateway.get_records(50)
        assert [r["slowCharCount"] for r in records] == [0, 5, 1]
        assert sum(r["slowCharCount"] for r in records) == 6


class TestRecentResultsRenderSlowCharCount:
    def test_twenty_seven_headers_in_order_with_slow_char_count_last(self) -> None:
        code = _read(RECENT)
        assert "id: hSlowCharCount" in code
        assert 'text: qsTr("慢字个数")' in code
        # 既有二十六列顺序不动，慢字个数列在最慢字耗时之后、表头末位。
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
        )

    def test_slow_char_count_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbr = code[code.index("id: hSlowCharCount\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_slow_char_count_format_integer_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatSlowCharCount(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("个");' in code
        # 供下轮收口门禁断言：Phase 122-part1 文本与格式化函数调用各恰 2 处。
        assert code.count("Phase 122-part1") == 2
        assert code.count("_formatSlowCharCount(") == 2

    def test_delegate_cell_reads_row_slow_char_count_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatSlowCharCount(rowData.slowCharCount) : "-"' in code
        )
        # 行末单元格：最慢字耗时单元格仍在慢字个数单元格之前。
        assert code.index(
            "_formatSlowestCharTime(rowData.slowestCharTime)"
        ) < code.index("_formatSlowCharCount(rowData.slowCharCount)")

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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 慢字个数列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase122:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-391"
        assert "Phase 122-part1" in _read(ADR)
        assert "Phase 122-part1" in _read(ARCH)
        assert "ADR-391" in _read(ARCH)
