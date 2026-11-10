"""个人中心最近成绩表单场字准列（Phase 116-part1，见 ADR-379）。

缺口：注册表 17 项指标中仅剩字准 accuracy 的 history_key 为 None
（只进分片快照、不进历史记录，见 ADR-377）；趋势图已在 Phase 71-part1 /
86-part1 下发逐周期平均正确率与峰值正确率（各场正确率原值的均值 /
最大值，见 ADR-281/319），最近成绩表亦有“正确率”列（Phase 68-part1，
行内 charNum − wrongNum 派生），但最近成绩表（日期 / 段 / 速度 / 键准 /
字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 /
打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度）仍无
单场字准落库原值——ADR-377 曾判断字准与正确率列“逐行完全相同”故不立列，
实地核对后该判断只在非空正常场成立：SessionStat.accuracy 对字数为 0
的场记 100.0（定义使然，有效速度运算所依赖，见 ADR-379），而正确率列
对字数为 0 的场以 "-" 兜底；脏数据 wrongNum 大于 charNum 时亦不同
（字准落库负值、显示侧以 "-" 兜底，正确率钳制为 0.0%）。字准列补齐
注册表最后一项落库，二十一列至此覆盖全部 17 个 history_key。

本轮：历史记录自本轮起落库 accuracy——注册表 history_key 由 None 改为
"accuracy"（分片快照早已有此键；SessionStat 终值 (char_count −
wrong_char_count) / char_count × 100，字数为 0 的场记 100.0，
history_precision 为 2），网关 _normalize_record 以 _safe_float 归一
（缺失 / 非法归一为 0.0）；趋势图平均 / 峰值正确率仍由 charNum /
wrongNum 派生，不读落库值——Phase 116 前落库的旧记录无此键、归一为
0.0，若读落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount
旧记录口径同款，见 ADR-353）；字数为 0 的场不计入趋势均值——落库
accuracy 对无字场记 100.0，趋势口径不收该约定（见 ADR-379）；
ProfileRecentResults 新增“字准”列（表头末位、行末单元格），单场
accuracy 原值 1 位小数、单位“%”，与键准 / 正确率列同款百分数量纲，
缺失 / 非法 / 负值显示侧以 "-" 兜底（0.0 可直显：错字等于字数的场记
0.0 是落库值本身，与速度同款，见 ADR-259）；不是正确率列——正确率由
行内 charNum − wrongNum 派生、字数为 0 的场以 "-" 兜底（见 ADR-283），
字准是落库原值直显；也不是逐周期平均正确率 avgAccuracy（各场正确率
原值的均值，见 ADR-281）或逐周期峰值正确率 peakAccuracy（各场正确率
原值的最大值，见 ADR-319）。数值上非空正常场字准等于正确率，但列是
落库原值直显——与正确率列同款（正确率亦由 charNum / wrongNum 派生仍
独立成列，见 ADR-283），不是显示侧反推。既有二十列顺序、取值、行高、
斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动。不联网、不启动 UI。
"""

from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.domain.metrics import (
    MetricContext,
    PeakValues,
    build_history_record,
)
from src.backend.models.entity.session_stat import SessionStat

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "379-phase116-part1-recent-results-char-accuracy.md"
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


class TestGatewayRecordsCarrySessionCharAccuracy:
    def test_two_sessions_differing_in_accuracy_distinguished(self) -> None:
        # 同速度同键准同耗时同峰值速度同回改同退格同打词率同标顶
        # 同峰值击键同最短码长同平均码长同击键：两场除错字与字准外
        # 同高——字准即 (charNum − wrongNum) / charNum × 100（95.0 与
        # 90.0%），字准列把落库原值直接读出，不必逐行用字数减错字心算
        # （与正确率列同款落库原值直显，见 ADR-283）。数值耦合不回避：
        # 两场错字亦不同（5 与 10 字），因 accuracy 由错字决定；有效速度
        # 亦随之不同（95.0 与 90.0 字/分，speed × 字准 / 100），见 ADR-379。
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

    def test_missing_or_invalid_accuracy_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 accuracy 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 原样保留（与峰值速度列同款，
        # 见 ADR-275），只由显示侧兜底，不在此断言。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, accuracy="bad"))
        gateway.append_record(_record(speed=80.0, accuracy=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0。
        assert [r["accuracy"] for r in records] == [0.0, 0.0, 0.0]

    def test_accuracy_is_not_speed_or_key_accuracy(self) -> None:
        # 字准不是整场速度、也不是键准：速度 100.0 字/分、错字 10 的场
        # 与速度 90.0 字/分、错字 0 的场，字准分别为 90.0% 与 100.0%
        # （速度不同、字准各异）；同一场键准 90.0% 时字准可为 95.0%
        # （键准计击键、字准计字符，见 ADR-273/283）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=100.0, charNum=100, wrongNum=10, accuracy=90.0)
        )
        gateway.append_record(
            _record(speed=90.0, charNum=100, wrongNum=0, accuracy=100.0)
        )
        gateway.append_record(
            _record(
                speed=80.0, charNum=100, wrongNum=5, accuracy=95.0, keyAccuracy=90.0
            )
        )
        records = gateway.get_records(50)
        assert [r["accuracy"] for r in records] == [95.0, 100.0, 90.0]
        assert [r["speed"] for r in records] == [80.0, 90.0, 100.0]
        assert records[0]["keyAccuracy"] == 90.0
        assert records[0]["accuracy"] == 95.0

    def test_records_order_newest_first_accuracies_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(accuracy=76.0))
        gateway.append_record(_record(accuracy=95.0))
        gateway.append_record(_record(accuracy=90.0))
        records = gateway.get_records(50)
        assert [r["accuracy"] for r in records] == [90.0, 95.0, 76.0]
        assert round(sum(r["accuracy"] for r in records), 2) == 261.0

    def test_trend_avg_accuracy_from_session_values(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 avgAccuracy 是周期内
        # 各场正确率派生值的均值（见 ADR-281），最近成绩表字准列
        # 是单场落库原值；单日两场时二者与单场原值满足均值 = 单场原值之和 /
        # 场次。本轮趋势仍由 charNum / wrongNum 派生，不读落库 accuracy
        # （旧记录兼容，见 ADR-379）；本例两场均为新记录，派生值与落库值
        # 一致（95.0 与 90.0），故均值 92.5 与落库原值之均交叉核对。
        # 空字场：SessionStat.accuracy 对 char_count == 0 记 100.0，
        # build_history_record 由此落库 100.0；但趋势均值不计入该场
        # （字数为 0 的场不计入，见 ADR-281），均值仍为 92.5——落库原值
        # 与趋势口径在此分叉，见 ADR-379。
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).accuracy == 100.0
        assert build_history_record(empty_ctx)["accuracy"] == 100.0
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
                accuracy=95.0,
            )
        )
        gateway.append_record(
            _record(
                date="2026-11-11 11:00:00",
                speed=100.0,
                charNum=100,
                wrongNum=10,
                accuracy=90.0,
            )
        )
        gateway.append_record(
            _record(
                date="2026-11-11 12:00:00",
                speed=0.0,
                charNum=0,
                wrongNum=0,
                accuracy=100.0,
            )
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["avgAccuracy"] == 92.5
        records = gateway.get_records(50)
        assert sorted(r["accuracy"] for r in records) == [90.0, 95.0, 100.0]
        assert (
            sum(r["accuracy"] for r in records if r["charNum"] > 0) / 2
            == (trend[-1]["avgAccuracy"])
        )


class TestRecentResultsRenderSessionCharAccuracy:
    def test_twenty_one_headers_in_order_with_char_accuracy_last(self) -> None:
        code = _read(RECENT)
        assert "id: hCharAccuracy" in code
        assert 'text: qsTr("字准")' in code
        # 既有二十列顺序不动，字准列在有效速度之后、表头末位。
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
        )

    def test_char_accuracy_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hca = code[code.index("id: hCharAccuracy\n") :]
        assert "Layout.preferredWidth: 70" in hca[:400]
        assert "horizontalAlignment: Text.AlignRight" in hca[:400]

    def test_char_accuracy_format_one_decimal_percent_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatAccuracyValue(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(1) + "%";' in code
        # 供下轮收口门禁断言：Phase 116-part1 文本与格式化函数调用各恰 2 处。
        assert code.count("Phase 116-part1") == 2
        assert code.count("_formatAccuracyValue(") == 2

    def test_delegate_cell_reads_row_accuracy_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatAccuracyValue(rowData.accuracy) : "-"' in code
        # 行末单元格：有效速度单元格仍在字准单元格之前。
        assert code.index("_formatEffectiveSpeed(rowData.effectiveSpeed)") < code.index(
            "_formatAccuracyValue(rowData.accuracy)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 字准列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase116:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-379"
        assert "Phase 116-part1" in _read(ADR)
        assert "Phase 116-part1" in _read(ARCH)
        assert "ADR-379" in _read(ARCH)
