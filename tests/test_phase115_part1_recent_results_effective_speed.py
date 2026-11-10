"""个人中心最近成绩表单场有效速度列（Phase 115-part1，见 ADR-377）。

缺口：趋势图已在 Phase 84-part1 / 85-part1 下发逐周期平均有效速度与
峰值有效速度（各场有效速度派生值的均值 / 最大值，见 ADR-315/317），
但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 /
峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长 / 击键）仍无单场有效速度——同速度
同键准同耗时同错字同正确字同峰值速度同正确率同回改同退格同打词率
同标顶同峰值击键同最短码长同平均码长同击键的两场，要比较扣错后的
实际有效速度仍需逐行用速度乘正确率心算；速度与有效速度配对（原值
vs 扣错后有效值，同速度 / 峰值速度配对），整场速度与扣错后有效速度
的差距亦无从一眼读出。

本轮：历史记录自本轮起落库 effectiveSpeed——注册表 history_key 由
None 改为 "effectiveSpeed"（分片快照早已有此键；SessionStat
终值 speed × accuracy / 100，history_precision 为 2），网关
_normalize_record 以 _safe_float 归一（缺失 / 非法归一为 0.0）；
趋势图平均 / 峰值有效速度仍由 speed 与 charNum / wrongNum 派生，
不读落库值——Phase 115 前落库的旧记录无此键、归一为 0.0，若读落库值
会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径
同款，见 ADR-353）；ProfileRecentResults 新增“有效速度”列（表头末位、
行末单元格），单场 effectiveSpeed 原值 1 位小数、与速度列同款无单位
裸数显示，缺失 / 非法 / 负值显示侧以 "-" 兜底（0.0 可直显：speed 为
0 的场记 0.0 是落库值本身，与速度同款，见 ADR-259）；不是整场速度
speed（字/分，见 ADR-259），也不是逐周期平均有效速度 avgEffectiveSpeed
（各场有效速度派生值的均值，见 ADR-315）或逐周期峰值有效速度
peakEffectiveSpeed（各场有效速度派生值的最大值，见 ADR-317）。
数值上 effectiveSpeed 等于速度 × 正确率 / 100，但列是落库原值直显——
与正确率列同款（正确率亦由 charNum / wrongNum 派生仍独立成列，见
ADR-283），不是显示侧反推。既有十九列顺序、取值、行高、斑马纹、键准着色、
右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动。
不联网、不启动 UI。
"""

from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "377-phase115-part1-recent-results-effective-speed.md"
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


class TestGatewayRecordsCarrySessionEffectiveSpeed:
    def test_two_sessions_differing_in_effective_speed_distinguished(self) -> None:
        # 同速度同键准同耗时同峰值速度同回改同退格同打词率同标顶
        # 同峰值击键同最短码长同平均码长同击键：两场除错字与有效速度外
        # 同高——有效速度即速度 × 正确率 / 100（95.0 与 90.0 字/分），
        # 有效速度列把扣错后实际速度直接读出，不必逐行相乘（与正确率列
        # 同款落库原值直显，见 ADR-283）。数值耦合不回避：两场错字亦
        # 不同（5 与 10 字），因 effectiveSpeed = speed × 正确率 / 100，
        # 正确率由错字决定，见 ADR-377。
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
        assert records[0]["effectiveSpeed"] == 90.0
        assert records[1]["effectiveSpeed"] == 95.0

    def test_missing_or_invalid_effective_speed_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 effectiveSpeed 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 原样保留（与峰值速度列同款，
        # 见 ADR-275），只由显示侧兜底，不在此断言。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, effectiveSpeed="bad"))
        gateway.append_record(_record(speed=80.0, effectiveSpeed=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0。
        assert [r["effectiveSpeed"] for r in records] == [0.0, 0.0, 0.0]

    def test_effective_speed_is_not_speed_or_accuracy(self) -> None:
        # 有效速度不是整场速度、也不是正确率：速度 100.0 字/分、错字
        # 10 的场与速度 90.0 字/分、错字 0 的场，有效速度同为 90.0
        # 字/分（100 × 90% = 90 × 100%）；速度 80.0 字/分、错字 5
        # 的场，有效速度 76.0 字/分、不等于正确率 95.0%（见 ADR-377：
        # effectiveSpeed = speed × accuracy / 100）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=100.0, charNum=100, wrongNum=10, effectiveSpeed=90.0)
        )
        gateway.append_record(
            _record(speed=90.0, charNum=100, wrongNum=0, effectiveSpeed=90.0)
        )
        gateway.append_record(
            _record(speed=80.0, charNum=100, wrongNum=5, effectiveSpeed=76.0)
        )
        records = gateway.get_records(50)
        assert [r["effectiveSpeed"] for r in records] == [76.0, 90.0, 90.0]
        assert [r["speed"] for r in records] == [80.0, 90.0, 100.0]
        # 第三条（最新在前之末位）：正确率 95.0% 不等于有效速度 76.0。
        assert 100.0 * (100 - 5) / 100 == 95.0
        assert records[0]["effectiveSpeed"] == 76.0

    def test_records_order_newest_first_effective_speeds_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(effectiveSpeed=76.0))
        gateway.append_record(_record(effectiveSpeed=95.0))
        gateway.append_record(_record(effectiveSpeed=90.0))
        records = gateway.get_records(50)
        assert [r["effectiveSpeed"] for r in records] == [90.0, 95.0, 76.0]
        assert round(sum(r["effectiveSpeed"] for r in records), 2) == 261.0

    def test_trend_avg_effective_speed_from_session_values(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 avgEffectiveSpeed 是周期内
        # 各场有效速度派生值的均值（见 ADR-315），最近成绩表有效速度列
        # 是单场原值；单日两场时二者与单场原值满足均值 = 单场原值之和 /
        # 场次。本轮趋势仍由 speed 与 charNum / wrongNum 派生，不读落库
        # effectiveSpeed（旧记录兼容，见 ADR-377）；本例两场均为新记录，
        # 派生值与落库值一致（95.0 与 90.0），故均值 92.5 与落库原值之
        # 均交叉核对。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 11),
        )
        gateway.append_record(
            _record(
                date="2026-11-11 10:00:00",
                speed=100.0,
                charNum=100,
                wrongNum=5,
                effectiveSpeed=95.0,
            )
        )
        gateway.append_record(
            _record(
                date="2026-11-11 11:00:00",
                speed=100.0,
                charNum=100,
                wrongNum=10,
                effectiveSpeed=90.0,
            )
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["avgEffectiveSpeed"] == 92.5
        records = gateway.get_records(50)
        assert sorted(r["effectiveSpeed"] for r in records) == [90.0, 95.0]
        assert (
            sum(r["effectiveSpeed"] for r in records) / 2
            == (trend[-1]["avgEffectiveSpeed"])
        )


class TestRecentResultsRenderSessionEffectiveSpeed:
    def test_twenty_headers_in_order_with_effective_speed_last(self) -> None:
        code = _read(RECENT)
        assert "id: hEffectiveSpeed" in code
        assert 'text: qsTr("有效速度")' in code
        # 既有十九列顺序不动，有效速度列在击键之后、表头末位。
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
        )

    def test_effective_speed_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hes = code[code.index("id: hEffectiveSpeed\n") :]
        assert "Layout.preferredWidth: 70" in hes[:400]
        assert "horizontalAlignment: Text.AlignRight" in hes[:400]

    def test_effective_speed_format_one_decimal_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatEffectiveSpeed(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert "return v.toFixed(1);" in code

    def test_delegate_cell_reads_row_effective_speed_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatEffectiveSpeed(rowData.effectiveSpeed) : "-"'
            in code
        )
        # 行末单元格：击键单元格仍在有效速度单元格之前。
        assert code.index("_formatKeyStroke(rowData.keyStroke)") < code.index(
            "_formatEffectiveSpeed(rowData.effectiveSpeed)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 有效速度列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase115:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-377"
        assert "Phase 115-part1" in _read(ADR)
        assert "Phase 115-part1" in _read(ARCH)
        assert "ADR-377" in _read(ARCH)
