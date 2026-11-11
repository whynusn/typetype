"""个人中心最近成绩单场标顶率列（Phase 120-part1，见 ADR-387）。

缺口：注册表 20 项指标至此全部有 history_key 且全部进表（Phase 119
收口），但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 /
回改率 / 退格率）仍无单场标顶率落库原值——标顶率 biao_ding_rate =
biao_ding_count / char_count × 100 是两已立值之比派生的单场原值：
标顶次数 biaoDingCount（第十五列）与字数 charNum（第五列）均已落库，
但二者的比值从未落库，要比较两场“每打 100 字标点顶字几次”仍需逐行用标顶
除以字数心算（例如两场各打 100 字、速度同为 100.0 字/分、耗时同为
60.0 秒、错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为
95.0%、击键总数同为 300、回改同为 5 次、回改率同为 5.0%、退格同为
10 键、退格率同为 10.0%、打词率同为 40.0%、峰值击键同为 6.2 键/秒、
最短码长同为 1.80 键/字、平均码长同为 3.00 键/字、击键同为 5.0 键/秒、
有效速度同为 95.0 字/分、字准同为 95.0%、有效字数同为 75 字、键准同为
91.67%，一场标顶 3 次、一场标顶 12 次，标顶率分别为 3.0% 与 12.0%——
本例两场键准相同，因键准公式不含标顶，见 ADR-387）。

本轮：历史记录自本轮起落库 biaoDingRate——注册表末位新增
Metric（history_key 为 "biaoDingRate"、slice_key 为
"biao_ding_rate"、label 为“标顶率”、unit 为 "%"；分片快照同步新增
该键）；网关 _normalize_record 以 _safe_float 归一（缺失 / 非法归一为
0.0，负值不钳制、落库保留，显示侧以 "-" 兜底，与字准列同款，见
ADR-379）；趋势图不加指标（旧记录无此键、归一为 0.0，若读落库值会把
旧场计 0 拉低周期均值，与 Phase 103 keyStrokeCount 旧记录口径同款，
见 ADR-353）；ProfileRecentResults 新增“标顶率”列（表头末位、行末
单元格），单场 biaoDingRate 原值数值 1 位小数、单位“%”，与字准 /
键准 / 打词率列同款百分数量纲（见 ADR-273/283/365）；缺失 / 非法 /
负值显示侧以 "-" 兜底（0.0 可直显：无标顶的场记 0.0 是落库值本身，
与速度同款，见 ADR-259）；不是标顶列——标顶是单场 biaoDingCount
原值整数计数、单位“次”（见 ADR-367），标顶率是落库原值直显；也不是
键准列——键准由击键总数、退格与回改 × 码长派生（见
SessionStat.keyAccuracy），键准公式不含标顶，标顶率只计标顶与字数；
也不是回改率列——回改率只计回改与字数（见 ADR-383），标顶率只计标顶
与字数；也不是退格率列——退格率只计退格与字数（见 ADR-385），标顶率
只计标顶与字数。数值上标顶率等于标顶 / 字数 × 100，但列是落库原值
直显——与正确率列同款（正确率亦由 charNum / wrongNum 派生仍独立成列，
见 ADR-283），不是显示侧反推。既有二十四列顺序、取值、行高、斑马纹、
键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与
明细载体均不动。不联网、不启动 UI。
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
    / "387-phase120-part1-recent-results-biao-ding-rate.md"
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


class TestGatewayRecordsCarryBiaoDingRate:
    def test_two_sessions_differing_in_biao_ding_rate_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同峰值击键同最短码长同平均码长同击键
        # 同有效速度同字准同有效字数同键准：两场除标顶与标顶率外同高——
        # 标顶率即 biao_ding_count / char_count × 100（3.0% 与 12.0%），
        # 标顶率列把落库原值直接读出，不必逐行用标顶除以字数心算（与正确率
        # 列同款落库原值直显，见 ADR-283）。数值耦合不回避：两场标顶亦不同
        # （3 与 12 次），因标顶率由标顶决定；但键准（91.67%）两场相同——
        # 键准公式不含标顶（见 SessionStat.keyAccuracy），见 ADR-387。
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
                biaoDingCount=12,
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
                biaoDingRate=12.0,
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
        assert records[0]["biaoDingRate"] == 12.0
        assert records[1]["biaoDingRate"] == 3.0

    def test_missing_or_invalid_biao_ding_rate_normalizes_to_zero(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 biaoDingRate 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 落库保留（不钳制，与字准列同款，
        # 见 ADR-379），显示侧以 "-" 兜底，不由网关钳制。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, biaoDingRate="bad"))
        gateway.append_record(_record(speed=80.0, biaoDingRate=None))
        gateway.append_record(_record(speed=80.0, biaoDingRate=-5.0))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0，
        # 负值落库保留 -5.0。
        assert [r["biaoDingRate"] for r in records] == [-5.0, 0.0, 0.0, 0.0]

    def test_biao_ding_rate_is_not_biao_ding_count_or_key_accuracy(self) -> None:
        # 标顶率不是标顶次数、也不是键准：字数 100、标顶 20 的场，标顶
        # 次数为 20、标顶率为 20.0%；字数 100、标顶 0 的场，标顶次数与
        # 标顶率同为 0；同一场速度 100.0 字/分时标顶率可为 5.0%（速度计
        # 字/分、标顶率计百分比，见 ADR-387）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=10,
                biaoDingCount=20,
                biaoDingRate=20.0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=0,
                biaoDingCount=0,
                biaoDingRate=0.0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                wrongNum=5,
                biaoDingCount=5,
                biaoDingRate=5.0,
            )
        )
        records = gateway.get_records(50)
        assert [r["biaoDingRate"] for r in records] == [5.0, 0.0, 20.0]
        assert [r["biaoDingCount"] for r in records] == [5, 0, 20]
        assert [r["speed"] for r in records] == [100.0, 100.0, 100.0]
        assert records[0]["charNum"] - records[0]["wrongNum"] == 95
        assert records[0]["biaoDingRate"] == 5.0

    def test_registry_builds_biao_ding_rate_in_both_outputs(self) -> None:
        # 注册表末位新增 Metric：历史记录与分片快照同步出现该键；
        # 空字场记 0.0（无字则无标顶）；标顶超过字数的场比值不钳制
        # （标顶按提交事件计次、字数按增长计，零增长提交仍可计标顶，
        # 见 ADR-387）。
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0, char_count=100, wrong_char_count=5, biao_ding_count=3
            ),
            peaks=PeakValues(),
        )
        assert build_history_record(ctx)["biaoDingRate"] == 3.0
        assert build_slice_stats(ctx)["biao_ding_rate"] == 3.0
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).biao_ding_rate == 0.0
        assert build_history_record(empty_ctx)["biaoDingRate"] == 0.0
        assert build_slice_stats(empty_ctx)["biao_ding_rate"] == 0.0
        over_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=100, biao_ding_count=150),
            peaks=PeakValues(),
        )
        assert build_history_record(over_ctx)["biaoDingRate"] == 150.0
        metric = next(m for m in METRICS if m.history_key == "biaoDingRate")
        assert metric.slice_key == "biao_ding_rate"
        assert metric.label == "标顶率"
        assert metric.unit == "%"

    def test_records_order_newest_first_biao_ding_rates_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(biaoDingRate=4.0))
        gateway.append_record(_record(biaoDingRate=7.5))
        gateway.append_record(_record(biaoDingRate=5.0))
        records = gateway.get_records(50)
        assert [r["biaoDingRate"] for r in records] == [5.0, 7.5, 4.0]
        assert sum(r["biaoDingRate"] for r in records) == 16.5


class TestRecentResultsRenderBiaoDingRate:
    def test_twenty_five_headers_in_order_with_biao_ding_rate_last(self) -> None:
        code = _read(RECENT)
        assert "id: hBiaoDingRate" in code
        assert 'text: qsTr("标顶率")' in code
        # 既有二十四列顺序不动，标顶率列在退格率之后、表头末位。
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
        )

    def test_biao_ding_rate_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbr = code[code.index("id: hBiaoDingRate\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_biao_ding_rate_format_percent_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatBiaoDingRate(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(1) + "%";' in code
        # 供下轮收口门禁断言：Phase 120-part1 文本与格式化函数调用各恰 2 处。
        assert code.count("Phase 120-part1") == 2
        assert code.count("_formatBiaoDingRate(") == 2

    def test_delegate_cell_reads_row_biao_ding_rate_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatBiaoDingRate(rowData.biaoDingRate) : "-"' in code
        # 行末单元格：退格率单元格仍在标顶率单元格之前。
        assert code.index("_formatBackspaceRate(rowData.backspaceRate)") < code.index(
            "_formatBiaoDingRate(rowData.biaoDingRate)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 标顶率列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase120:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-387"
        assert "Phase 120-part1" in _read(ADR)
        assert "Phase 120-part1" in _read(ARCH)
        assert "ADR-387" in _read(ARCH)
