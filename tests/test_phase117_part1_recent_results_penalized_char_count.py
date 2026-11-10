"""个人中心最近成绩单场有效字数列（Phase 117-part1，见 ADR-381）。

缺口：注册表 18 项指标至此全部有 history_key 且全部进表（Phase 116
收口），但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准）仍无单场
有效字数落库原值——错一罚五有效字数 penalized_char_count =
max(0, char_count − wrong_char_count × 5)（见 ADR-147）是 SessionStat
早已有之的单场原值：开关开启后 speed 改用它计算，但它从未进历史记录
与分片快照，要比较两场“扣错后还剩多少字”仍需逐行用字数减错字乘 5
心算（例如两场各打 100 字、速度同为 100.0 字/分、键准同为 90.0%、
耗时同为 60.0 秒、正确字同为 95 与 90、峰值速度同为 70.0、正确率同为
95.0% 与 90.0%、回改同为 5 次、退格同为 10 键、打词率同为 40.0%、
标顶同为 3 次、峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、平均
码长同为 3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0 与 90.0
字/分、字准同为 95.0% 与 90.0%，一场错字 5、一场错字 10，有效字数
分别为 75 与 50——本例有效字数与正确字（95 与 90）亦不同，见 ADR-381）。

本轮：历史记录自本轮起落库 penalizedCharCount——注册表末位新增
Metric（history_key 为 "penalizedCharCount"、slice_key 为
"penalized_char_count"、label 为“有效字数”、history_precision 为
None；分片快照同步新增该键）；网关 _normalize_record 以 _safe_int
归一（缺失 / 非法归一为 0，负值钳制为 0，与击键总数列同款，见
ADR-359）；趋势图不加指标（旧记录无此键、归一为 0，若读落库值会把
旧场计 0 拉低周期均值，与 Phase 103 keyStrokeCount 旧记录口径同款，
见 ADR-353）；ProfileRecentResults 新增“有效字数”列（表头末位、行末
单元格），单场 penalizedCharCount 原值整数计数、单位“字”，与字数 /
错字 / 正确字列同款整数字数显示（见 ADR-263/267）；缺失 / 非法 /
负值显示侧以 "-" 兜底（0 可直显：错字过多致有效字数为 0 的场记 0 是
落库值本身，与速度同款，见 ADR-259）；不是正确字列——正确字由行内
charNum − wrongNum 派生、字数为 0 的场以 "-" 兜底（见 ADR-267），
有效字数是落库原值直显；也不是整场速度 speed——开关开启后 speed 改用
penalized_char_count 计算（见 ADR-147），有效字数是字数本身不是速度。
数值上有效字数等于字数 − 错字 × 5（下限 0），但列是落库原值直显——
与正确率列同款（正确率亦由 charNum / wrongNum 派生仍独立成列，见
ADR-283），不是显示侧反推。既有二十一列顺序、取值、行高、斑马纹、
键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照
与明细载体均不动。不联网、不启动 UI。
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
from src.backend.models.entity.session_stat import SessionStat

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "381-phase117-part1-recent-results-penalized-char-count.md"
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


class TestGatewayRecordsCarryPenalizedCharCount:
    def test_two_sessions_differing_in_penalized_char_count_distinguished(
        self,
    ) -> None:
        # 同速度同键准同耗时同峰值速度同回改同退格同打词率同标顶
        # 同峰值击键同最短码长同平均码长同击键同字准：两场除错字与有效字数外
        # 同高——有效字数即 max(0, charNum − wrongNum × 5)（75 与 50 字），
        # 有效字数列把落库原值直接读出，不必逐行用字数减错字乘 5 心算
        # （与正确率列同款落库原值直显，见 ADR-283）。数值耦合不回避：
        # 两场错字亦不同（5 与 10 字），因有效字数由错字决定；正确字
        # （95 与 90）与有效速度（95.0 与 90.0 字/分）亦随之不同，见 ADR-381。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                keyAccuracy=90.0,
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
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                keyAccuracy=90.0,
                charNum=100,
                time=60.0,
                wrongNum=10,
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
                effectiveSpeed=90.0,
                accuracy=90.0,
                penalizedCharCount=50,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == records[1]["backspaceCount"] == 10
        assert records[0]["wordTypingRate"] == records[1]["wordTypingRate"] == 40.0
        assert records[0]["biaoDingCount"] == records[1]["biaoDingCount"] == 3
        assert records[0]["peakKeyStroke"] == records[1]["peakKeyStroke"] == 6.2
        assert records[0]["peakCodeLength"] == records[1]["peakCodeLength"] == 1.8
        assert records[0]["codeLength"] == records[1]["codeLength"] == 3.0
        assert records[0]["keyStroke"] == records[1]["keyStroke"] == 5.0
        assert records[0]["keyStrokeCount"] == records[1]["keyStrokeCount"] == 300
        assert records[0]["wrongNum"] == 10
        assert records[1]["wrongNum"] == 5
        assert records[0]["accuracy"] == 90.0
        assert records[1]["accuracy"] == 95.0
        assert records[0]["penalizedCharCount"] == 50
        assert records[1]["penalizedCharCount"] == 75

    def test_missing_or_invalid_penalized_char_count_normalizes_to_zero(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 penalizedCharCount 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_int 钳制为 0（与击键总数列同款，见
        # ADR-359），不由显示侧兜底。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, penalizedCharCount="bad"))
        gateway.append_record(_record(speed=80.0, penalizedCharCount=None))
        gateway.append_record(_record(speed=80.0, penalizedCharCount=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_int 把缺失 / 非法 / 负值归一为 0。
        assert [r["penalizedCharCount"] for r in records] == [0, 0, 0, 0]

    def test_penalized_char_count_is_not_correct_chars_or_speed(self) -> None:
        # 有效字数不是正确字、也不是速度：字数 100、错字 10 的场，正确字
        # 为 90、有效字数为 50（字数 − 错字 × 5）；字数 100、错字 0 的场，
        # 正确字与有效字数同为 100；同一场速度 100.0 字/分时有效字数可为
        # 75 字（速度计字/分、有效字数计字，见 ADR-147）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=10,
                penalizedCharCount=50,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=0,
                penalizedCharCount=100,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=5,
                penalizedCharCount=75,
            )
        )
        records = gateway.get_records(50)
        assert [r["penalizedCharCount"] for r in records] == [75, 100, 50]
        assert [r["speed"] for r in records] == [100.0, 100.0, 100.0]
        assert records[0]["charNum"] - records[0]["wrongNum"] == 95
        assert records[0]["penalizedCharCount"] == 75

    def test_registry_builds_penalized_char_count_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 空字场与错字过多场下限钳制为 0（SessionStat 定义，见 ADR-147）。
        ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=100, wrong_char_count=5),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["penalizedCharCount"] == 75
        assert build_slice_stats(ctx)["penalized_char_count"] == 75
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).penalized_char_count == 0
        assert build_history_record(empty_ctx)["penalizedCharCount"] == 0
        assert build_slice_stats(empty_ctx)["penalized_char_count"] == 0
        clamped_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=100, wrong_char_count=30),
            peaks=PeakValues(),
        )
        assert build_history_record(clamped_ctx)["penalizedCharCount"] == 0
        metric = [m for m in METRICS if m.history_key == "penalizedCharCount"][0]
        assert metric.slice_key == "penalized_char_count"
        assert metric.label == "有效字数"
        assert metric.history_precision is None

    def test_records_order_newest_first_penalized_counts_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(penalizedCharCount=40))
        gateway.append_record(_record(penalizedCharCount=75))
        gateway.append_record(_record(penalizedCharCount=50))
        records = gateway.get_records(50)
        assert [r["penalizedCharCount"] for r in records] == [50, 75, 40]
        assert sum(r["penalizedCharCount"] for r in records) == 165


class TestRecentResultsRenderPenalizedCharCount:
    def test_twenty_two_headers_in_order_with_penalized_last(self) -> None:
        code = _read(RECENT)
        assert "id: hPenalizedCharCount" in code
        assert 'text: qsTr("有效字数")' in code
        # 既有二十一列顺序不动，有效字数列在字准之后、表头末位。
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
        )

    def test_penalized_char_count_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hpc = code[code.index("id: hPenalizedCharCount\n") :]
        assert "Layout.preferredWidth: 70" in hpc[:400]
        assert "horizontalAlignment: Text.AlignRight" in hpc[:400]

    def test_penalized_char_count_format_integer_chars_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatPenalizedCharCount(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("字");' in code
        # 供下轮收口门禁断言：Phase 117-part1 文本与格式化函数调用各恰 2 处。
        assert code.count("Phase 117-part1") == 2
        assert code.count("_formatPenalizedCharCount(") == 2

    def test_delegate_cell_reads_row_penalized_count_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatPenalizedCharCount(rowData.penalizedCharCount) : "-"'
            in code
        )
        # 行末单元格：字准单元格仍在有效字数单元格之前。
        assert code.index("_formatAccuracyValue(rowData.accuracy)") < code.index(
            "_formatPenalizedCharCount(rowData.penalizedCharCount)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 有效字数列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase117:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-381"
        assert "Phase 117-part1" in _read(ADR)
        assert "Phase 117-part1" in _read(ARCH)
        assert "ADR-381" in _read(ARCH)
