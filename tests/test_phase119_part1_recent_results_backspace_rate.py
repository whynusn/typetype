"""个人中心最近成绩单场退格率列（Phase 119-part1，见 ADR-385）。

缺口：注册表 20 项指标至此全部有 history_key 且全部进表（Phase 118
收口），但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 /
回改率）仍无单场退格率落库原值——退格率 backspace_rate =
backspace_count / char_count × 100 是两已立值之比派生的单场原值：
退格次数 backspaceCount（第十三列）与字数 charNum（第五列）均已落库，
但二者的比值从未落库，要比较两场“每打 100 字退格几次”仍需逐行用退格
除以字数心算（例如两场各打 100 字、速度同为 100.0 字/分、耗时同为
60.0 秒、错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为
95.0%、击键总数同为 300、回改同为 5 次、回改率同为 5.0%、打词率同为
40.0%、标顶同为 3 次、峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、
平均码长同为 3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0 字/分、
字准同为 95.0%、有效字数同为 75 字，一场退格 10 键、一场退格 40 键，
退格率分别为 10.0% 与 40.0%——本例两场键准亦不同（91.7% 与 81.7%，
键准公式含退格，见 ADR-385）。

本轮：历史记录自本轮起落库 backspaceRate——注册表末位新增
Metric（history_key 为 "backspaceRate"、slice_key 为
"backspace_rate"、label 为“退格率”、unit 为 "%"；分片快照同步新增
该键）；网关 _normalize_record 以 _safe_float 归一（缺失 / 非法归一为
0.0，负值不钳制、落库保留，显示侧以 "-" 兜底，与字准列同款，见
ADR-379）；趋势图不加指标（旧记录无此键、归一为 0.0，若读落库值会把
旧场计 0 拉低周期均值，与 Phase 103 keyStrokeCount 旧记录口径同款，
见 ADR-353）；ProfileRecentResults 新增“退格率”列（表头末位、行末
单元格），单场 backspaceRate 原值数值 1 位小数、单位“%”，与字准 /
键准 / 打词率列同款百分数量纲（见 ADR-273/283/365）；缺失 / 非法 /
负值显示侧以 "-" 兜底（0.0 可直显：无退格的场记 0.0 是落库值本身，
与速度同款，见 ADR-259）；不是退格列——退格是单场 backspaceCount
原值整数计数、单位“键”（见 ADR-363），退格率是落库原值直显；也不是
键准列——键准由击键总数、退格与回改 × 码长派生（见
SessionStat.keyAccuracy），退格率只计退格与字数；也不是回改率列——
回改率只计回改与字数（见 ADR-383），退格率只计退格与字数。数值上
退格率等于退格 / 字数 × 100，但列是落库原值直显——与正确率列同款
（正确率亦由 charNum / wrongNum 派生仍独立成列，见 ADR-283），不是
显示侧反推。既有二十三列顺序、取值、行高、斑马纹、键准着色、右键复制、
无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动。
不联网、不启动 UI。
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
    / "385-phase119-part1-recent-results-backspace-rate.md"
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


class TestGatewayRecordsCarryBackspaceRate:
    def test_two_sessions_differing_in_backspace_rate_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同打词率同标顶同峰值击键同最短码长同平均码长同击键同有效速度
        # 同字准同有效字数：两场除退格与退格率外同高——退格率即
        # backspace_count / char_count × 100（10.0% 与 40.0%），退格率列
        # 把落库原值直接读出，不必逐行用退格除以字数心算（与正确率列同款
        # 落库原值直显，见 ADR-283）。数值耦合不回避：两场退格亦不同
        # （10 与 40 键），因退格率由退格决定；键准（91.67% 与 81.67%）
        # 亦随之不同（键准公式含退格，见 SessionStat.keyAccuracy），
        # 见 ADR-385。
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
                backspaceCount=40,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                peakCodeLength=1.8,
                codeLength=3.0,
                keyStroke=5.0,
                effectiveSpeed=95.0,
                accuracy=95.0,
                penalizedCharCount=75,
                keyAccuracy=81.67,
                correctionRate=5.0,
                backspaceRate=40.0,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["correctionRate"] == records[1]["correctionRate"] == 5.0
        assert records[0]["wordTypingRate"] == records[1]["wordTypingRate"] == 40.0
        assert records[0]["biaoDingCount"] == records[1]["biaoDingCount"] == 3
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
        assert records[0]["keyAccuracy"] == 81.67
        assert records[1]["keyAccuracy"] == 91.67
        assert records[0]["backspaceRate"] == 40.0
        assert records[1]["backspaceRate"] == 10.0

    def test_missing_or_invalid_backspace_rate_normalizes_to_zero(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 backspaceRate 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 落库保留（不钳制，与字准列同款，
        # 见 ADR-379），显示侧以 "-" 兜底，不由网关钳制。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, backspaceRate="bad"))
        gateway.append_record(_record(speed=80.0, backspaceRate=None))
        gateway.append_record(_record(speed=80.0, backspaceRate=-5.0))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0，
        # 负值落库保留 -5.0。
        assert [r["backspaceRate"] for r in records] == [-5.0, 0.0, 0.0, 0.0]

    def test_backspace_rate_is_not_backspace_count_or_key_accuracy(self) -> None:
        # 退格率不是退格次数、也不是键准：字数 100、退格 20 的场，退格
        # 次数为 20、退格率为 20.0%；字数 100、退格 0 的场，退格次数与
        # 退格率同为 0；同一场速度 100.0 字/分时退格率可为 5.0%（速度计
        # 字/分、退格率计百分比，见 ADR-385）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=10,
                backspaceCount=20,
                backspaceRate=20.0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=0,
                backspaceCount=0,
                backspaceRate=0.0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=5,
                backspaceCount=5,
                backspaceRate=5.0,
            )
        )
        records = gateway.get_records(50)
        assert [r["backspaceRate"] for r in records] == [5.0, 0.0, 20.0]
        assert [r["backspaceCount"] for r in records] == [5, 0, 20]
        assert [r["speed"] for r in records] == [100.0, 100.0, 100.0]
        assert records[0]["charNum"] - records[0]["wrongNum"] == 95
        assert records[0]["backspaceRate"] == 5.0

    def test_registry_builds_backspace_rate_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 空字场记 0.0（无字则无退格）；退格超过字数的场比值不钳制
        # （同一字反复退格，见 ADR-385）。
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0, char_count=100, wrong_char_count=5, backspace_count=10
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["backspaceRate"] == 10.0
        assert build_slice_stats(ctx)["backspace_rate"] == 10.0
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).backspace_rate == 0.0
        assert build_history_record(empty_ctx)["backspaceRate"] == 0.0
        assert build_slice_stats(empty_ctx)["backspace_rate"] == 0.0
        over_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=100, backspace_count=150),
            peaks=PeakValues(),
        )
        assert build_history_record(over_ctx)["backspaceRate"] == 150.0
        metric = next(m for m in METRICS if m.history_key == "backspaceRate")
        assert metric.slice_key == "backspace_rate"
        assert metric.label == "退格率"
        assert metric.unit == "%"

    def test_records_order_newest_first_backspace_rates_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(backspaceRate=4.0))
        gateway.append_record(_record(backspaceRate=7.5))
        gateway.append_record(_record(backspaceRate=5.0))
        records = gateway.get_records(50)
        assert [r["backspaceRate"] for r in records] == [5.0, 7.5, 4.0]
        assert sum(r["backspaceRate"] for r in records) == 16.5


class TestRecentResultsRenderBackspaceRate:
    def test_twenty_four_headers_in_order_with_backspace_rate_last(self) -> None:
        code = _read(RECENT)
        assert "id: hBackspaceRate" in code
        assert 'text: qsTr("退格率")' in code
        # 既有二十三列顺序不动，退格率列在回改率之后、表头末位。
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
        )

    def test_backspace_rate_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbr = code[code.index("id: hBackspaceRate\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_backspace_rate_format_percent_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatBackspaceRate(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(1) + "%";' in code
        # 供下轮收口门禁断言：Phase 119-part1 文本与格式化函数调用各恰 2 处。
        assert code.count("Phase 119-part1") == 2
        assert code.count("_formatBackspaceRate(") == 2

    def test_delegate_cell_reads_row_backspace_rate_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatBackspaceRate(rowData.backspaceRate) : "-"' in code
        )
        # 行末单元格：回改率单元格仍在退格率单元格之前。
        assert code.index("_formatCorrectionRate(rowData.correctionRate)") < code.index(
            "_formatBackspaceRate(rowData.backspaceRate)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 退格率列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase119:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-385"
        assert "Phase 119-part1" in _read(ADR)
        assert "Phase 119-part1" in _read(ARCH)
        assert "ADR-385" in _read(ARCH)
