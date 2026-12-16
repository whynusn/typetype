"""Phase 114 完成宣告收口门禁（见 ADR-376）。

审计 Phase 114 的既定范围是否全部落地：part1（ADR-375：个人中心最近成绩表
第十九列击键——ProfileRecentResults 新增“击键”列（表头末位、行末单元格），
单场 keyStroke 原值 1 位小数、与峰值速度列同款无单位裸数显示；缺失 / 非法 /
负值显示侧以 "-" 兜底（0.0 可直显：time 为 0 的场记 0.0 是落库值本身，
与速度同款，见 ADR-259）；不是单场击键总数 keyStrokeCount（次，见
ADR-359）——keyStrokeCount 是单场敲键总次数，keyStroke 是整场击键速率；
不是单场峰值击键 peakKeyStroke（键/秒，见 ADR-369）——peakKeyStroke
是单场内峰值击键速率；不是逐周期平均击键 avgKeyStroke（各场
keyStroke 原值的均值，见 ADR-311），击键列是单场原值本身；
数值上 keyStroke 等于击键总数 / 耗时、亦等于平均码长 × 速度 / 60，
但列是落库原值直显——与正确率列同款（正确率亦由 charNum / wrongNum
派生仍独立成列，见 ADR-283），不是显示侧反推；缺失 / 非法由
`_safe_float` 在落库归一时归一为 0.0（见 ADR-275），负值不归零、
显示侧再对 undefined / null / 负值 / NaN 以 "-" 兜底，与峰值速度列
同款双层守卫、0.0 分支为击键列特有（0.0 可直显，与平均码长列不同：
码长 0.0 是“无字场”哨兵，见 ADR-299）；既有十八列顺序、取值、行高、
斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动；Bridge / 快照 / 页面链路原样不动，后端零改动）。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 114 完成：门禁覆盖 ADR-375/376 各一篇、网关记录单场击键落库口径（含鉴别例 5.0 vs 4.0 键/秒、单场峰值击键 / 击键总数区分、缺失 /
非法归一为 0.0、负值与 0.0 落库保留由显示侧兜底、趋势均值交叉核对
4.5、注册表 history_key 为 keyStroke / slice_key 为 keyStroke /
label 为“击键”/ unit 为“键/秒”/ history_precision 为 2、
build_history_record 含 keyStroke 且无 avgKeyStroke、
build_slice_stats 含 keyStroke）、最近成绩表十九列表头顺序与击键列宽 /
对齐 / 格式化 / 行末单元格、其余十八列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 113 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke），
均不是本轮新增——本收口只断言二者原样不动，不给成绩文本加
独立的单场击键列；注册表“击键”指标的 history_key 为
keyStroke、slice_key 为 keyStroke（单场击键进分片快照，与标顶列的
slice_key 为 None 不同，见 ADR-375——分片快照含 keyStroke 是注册表既有
口径，本轮不改）、unit 为“键/秒”、history_precision 为 2。

编号说明：Phase 114 的 ADR 是连续的——375（part1），本收口为 376。
"""

import re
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
from src.backend.models.entity.session_stat import SessionStat

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
DAILY_REPORT = REPO_ROOT / "src/backend/domain/services/char_daily_report.py"
METRICS_PY = REPO_ROOT / "src/backend/domain/metrics.py"
SCORE_DTO = REPO_ROOT / "src/backend/models/dto/score_dto.py"
PART1_TEST = REPO_ROOT / "tests/test_phase114_part1_recent_results_key_stroke.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

METRIC_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "正确率",
    "速度",
    "场次",
    "最高速度",
    "键准",
    "峰值速度",
    "平均峰值速度",
    "平均正确率",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "平均码长",
    "平均打词率",
    "峰值码长",
    "平均峰值码长",
    "峰值击键",
    "平均峰值击键",
    "平均击键",
    "平均有效速度",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "平均错字",
    "峰值错字",
    "平均修正",
    "峰值修正",
    "平均退格",
    "峰值退格",
    "平均标顶",
    "峰值标顶",
    "平均耗时",
    "峰值耗时",
    "平均字数",
    "峰值字数",
    "平均正确字数",
    "峰值正确字数",
    "平均击键总数",
    "峰值击键总数",
    "总击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "峰值最长连对",
]

# ADR-468：指标条已按统计口径分组（总量 / 速率 / 平均 / 峰值 / 平均峰值）；
# 文件内文案顺序是组顺序，扁平顺序由 metricGroupFlatIndices 还原——
# 顺序断言用此表，集合与缺省仍以 METRIC_LABELS 为准。
GROUP_ORDER_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "场次",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "总击键总数",
    "正确率",
    "速度",
    "键准",
    "平均正确率",
    "平均码长",
    "平均打词率",
    "平均击键",
    "平均有效速度",
    "平均错字",
    "平均修正",
    "平均退格",
    "平均标顶",
    "平均耗时",
    "平均字数",
    "平均正确字数",
    "平均击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "最高速度",
    "峰值速度",
    "峰值码长",
    "峰值击键",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "峰值错字",
    "峰值修正",
    "峰值退格",
    "峰值标顶",
    "峰值耗时",
    "峰值字数",
    "峰值正确字数",
    "峰值击键总数",
    "峰值最长连对",
    "平均峰值速度",
    "平均峰值码长",
    "平均峰值击键",
]

CARD_LABELS = [
    "今日字数",
    "总字数",
    "平均速度",
    "最高速度",
    "平均键准",
    "总场次",
    "总耗时",
    "总错误字数",
    "总正确字数",
    "最高峰值速度",
    "平均正确率",
    "平均峰值速度",
]

HEADER_LABELS = [
    "日期",
    "段",
    "速度",
    "键准",
    "字数",
    "耗时",
    "错字",
    "正确字",
    "峰值速度",
    "正确率",
    "击键总数",
    "回改",
    "退格",
    "打词率",
    "标顶",
    "峰值击键",
    "最短码长",
    "平均码长",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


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
    record = {"date": "2026-11-10 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _gateway(records):
    return TypingHistoryGateway(
        InMemoryTypingHistoryStore(records),
        today_provider=lambda: date(2026, 11, 10),
    )


class TestPhase114Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(375)
        assert "击键" in part1
        assert "keyStroke" in part1
        assert "Phase 114-part1" in part1
        closure = _read_adr(376)
        assert "完成" in closure
        assert "击键" in closure
        assert "keyStroke" in closure
        assert "Phase 114" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "十九列" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 114-part1 测试文件必须仍在"

    def test_architecture_declares_phase114_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 114 已收口完成" in arch
        assert "ADR-376" in arch


class TestGatewayRecordsCarrySessionKeyStroke:
    def test_two_sessions_differing_in_key_stroke_distinguished(self) -> None:
        # 同速度同键准同耗时同错字同峰值速度同正确率同回改同退格同打词率
        # 同标顶同峰值击键同最短码长同平均码长：两场除击键总数外同高，击键
        # 列一高一低（5.0 与 4.0 键/秒，与趋势平均击键同款字段、不同
        # 聚合，见 ADR-311）。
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
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                keyAccuracy=90.0,
                charNum=100,
                time=60.0,
                wrongNum=5,
                peakSpeed=70.0,
                keyStrokeCount=240,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                peakCodeLength=1.8,
                codeLength=2.4,
                keyStroke=4.0,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["wrongNum"] == records[1]["wrongNum"] == 5
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == records[1]["backspaceCount"] == 10
        assert records[0]["wordTypingRate"] == records[1]["wordTypingRate"] == 40.0
        assert records[0]["biaoDingCount"] == records[1]["biaoDingCount"] == 3
        assert records[0]["peakKeyStroke"] == records[1]["peakKeyStroke"] == 6.2
        assert records[0]["peakCodeLength"] == records[1]["peakCodeLength"] == 1.8
        assert records[0]["codeLength"] == 2.4
        assert records[1]["codeLength"] == 3.0
        assert records[0]["keyStrokeCount"] == 240
        assert records[1]["keyStrokeCount"] == 300
        assert records[0]["keyStroke"] == 4.0
        assert records[1]["keyStroke"] == 5.0

    def test_missing_or_invalid_key_stroke_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 keyStroke 键（_record 默认不带此键）；其余两条为
        # 非法 / None；_safe_float 把缺失 / 非法归一为 0.0（与峰值速度列
        # 同款，见 ADR-275）。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, keyStroke="bad"))
        gateway.append_record(_record(speed=80.0, keyStroke=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：缺失 / 非法归一为 0.0。
        assert [r["keyStroke"] for r in records] == [0.0, 0.0, 0.0]
        # 负值与 0.0 由 _safe_float 原样保留（与标顶列的 _safe_int 钳制为 0
        # 不同），只由显示侧 _formatKeyStroke 以 "-" 兜底（0.0 可直显，
        # 见 ADR-259）。
        gateway2 = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway2.append_record(_record(speed=80.0, keyStroke=-1.5))
        assert gateway2.get_records(50)[0]["keyStroke"] == -1.5
        gateway3 = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway3.append_record(_record(speed=80.0, keyStroke=0.0))
        assert gateway3.get_records(50)[0]["keyStroke"] == 0.0

    def test_key_stroke_is_not_peak_key_stroke_or_key_stroke_count(self) -> None:
        # 击键不是单场峰值击键、也不是击键总数：单场击键 5.0 键/秒、
        # 单场峰值击键 6.2 键/秒、击键总数 300 次
        # （见 ADR-311：击键是整场击键速率 key_stroke_count / time；
        # 见 ADR-369：峰值击键是单场内峰值击键速率；见 ADR-359：
        # 击键总数是单场敲键总次数，三者量纲与口径均不同）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=100.0, keyStroke=5.0, peakKeyStroke=6.2, keyStrokeCount=300)
        )
        records = gateway.get_records(50)
        assert records[0]["keyStroke"] == 5.0
        assert records[0]["peakKeyStroke"] == 6.2
        assert records[0]["keyStrokeCount"] == 300

    def test_trend_avg_key_stroke_cross_check(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 avgKeyStroke 是周期内各场
        # keyStroke 原值的均值（见 ADR-311），最近成绩表击键列是
        # 单场原值；单日两场时二者与单场原值满足均值 = 单场原值之和 /
        # 场次（0.0 计入均值——time 为 0 的场 keyStroke 记 0.0 是落库值
        # 本身，见 ADR-259；本例两场均为非零场）。
        gateway = _gateway(
            [
                _record(date="2026-11-10 10:00:00", keyStroke=5.0),
                _record(date="2026-11-10 11:00:00", keyStroke=4.0),
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["avgKeyStroke"] == 4.5
        records = gateway.get_records(50)
        # 直接入 store 的记录按存入顺序返回（与 append_record 的最新在前
        # 不同），故只断言集合与均值关系，不锁定顺序。
        assert sorted(r["keyStroke"] for r in records) == [4.0, 5.0]
        assert sum(r["keyStroke"] for r in records) / 2 == trend[-1]["avgKeyStroke"]
        assert min(r["keyStroke"] for r in records) == 4.0

    def test_key_stroke_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场击键由历史记录直接落库的 keyStroke 原值直读（与单场字数同款落库口径）：
        # 注册表 history_key 为 keyStroke，build_history_record 的
        # 键集里有 keyStroke；单场击键的 slice_key 亦为
        # keyStroke（与标顶列的 slice_key 为 None 不同，见 ADR-375），
        # 故 build_slice_stats 同样含 keyStroke——逐周期平均击键
        # avgKeyStroke 只进趋势图，不进历史记录与分片快照，单场击键
        # 本身进历史记录与分片快照。
        # 注：击键注册项 label 为“击键”、unit 为“键/秒”、
        # history_precision 为 2（默认）。
        ks_metric = next(m for m in METRICS if m.history_key == "keyStroke")
        assert ks_metric.slice_key == "keyStroke"
        assert ks_metric.label == "击键"
        assert ks_metric.unit == "键/秒"
        assert ks_metric.history_precision == 2
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=50,
                key_stroke_count=300,
                backspace_count=7,
                correction_count=5,
                biao_ding_count=3,
            ),
            peaks=PeakValues(speed=70.0, key_stroke=6.2, code_length=1.8),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
        assert record["keyStroke"] == 5.0
        assert record["peakKeyStroke"] == 6.2
        assert record["keyStrokeCount"] == 300
        assert record["codeLength"] == 3.0
        assert record["peakCodeLength"] == 1.8
        assert record["peakSpeed"] == 70.0
        assert record["charNum"] == 100
        assert record["wrongNum"] == 50
        assert record["biaoDingCount"] == 3
        assert "avgKeyStroke" not in record
        assert record["speed"] == 100.0
        slice_stats = build_slice_stats(ctx)
        assert slice_stats["keyStroke"] == 5.0
        assert slice_stats["peakKeyStroke"] == 6.2
        assert slice_stats["peakCodeLength"] == 1.8
        assert slice_stats["peakSpeed"] == 70.0
        assert "avgKeyStroke" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 50
        assert slice_stats["backspace_count"] == 7


class TestRecentResultsKeyStrokeColumnGate:
    def test_nineteen_headers_in_order_with_key_stroke_last(self) -> None:
        code = _read(RECENT)
        assert "id: hKeyStroke" in code
        assert 'text: qsTr("击键")' in code
        # 既有十八列顺序不动，击键列在平均码长之后、表头末位。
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
        )

    def test_key_stroke_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hks = code[code.index("id: hKeyStroke\n") :]
        assert "Layout.preferredWidth: 70" in hks[:400]
        assert "horizontalAlignment: Text.AlignRight" in hks[:400]

    def test_key_stroke_format_one_decimal_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatKeyStroke(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert "return v.toFixed(1);" in code

    def test_delegate_cell_reads_row_key_stroke_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatKeyStroke(rowData.keyStroke) : "-"' in code
        # 行末单元格：平均码长单元格仍在击键单元格之前。
        assert code.index("_formatCodeLength(rowData.codeLength)") < code.index(
            "_formatKeyStroke(rowData.keyStroke)"
        )

    def test_header_comment_lists_thirty_four_columns(self) -> None:
        code = _read(RECENT)
        assert (
            "表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / "
            "峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）"
        ) in code

    def test_format_function_defined_once_and_called_once(self) -> None:
        code = _read(RECENT)
        assert code.count("function _formatKeyStroke(value)") == 1
        # 定义一处 + 行末单元格调用一处，共两处；不在他处复用。
        assert code.count("_formatKeyStroke(") == 2

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 击键列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code

    def test_column_comment_names_phase114_part1(self) -> None:
        code = _read(RECENT)
        # 列段落注释与格式化函数注释各提一次 Phase 114-part1，共两处；
        # 击键列的 ADR 归属见 ADR-375 与 ARCHITECTURE.md，不在 QML 注释里重复编号。
        assert code.count("Phase 114-part1") == 2
        assert "击键列（Phase 114-part1）" in code
        assert "单场击键显示（Phase 114-part1）" in code


class TestRecentResultsSnapshotChain:
    def test_recent_results_still_fed_from_snapshot_not_bridge(self) -> None:
        code = _read(RECENT)
        assert "property var typingHistoryRecords: []" in code
        assert "appBridge.typingHistoryRecords" not in code
        assert "typingHistoryRecords: profileSnapshot.typingHistoryRecords" in _code(
            _read(PAGE)
        )

    def test_snapshot_property_bridges_records_to_page(self) -> None:
        code = _code(_read(SNAPSHOT))
        assert "property var typingHistoryRecords: []" in code
        assert "typingHistoryRecords = appBridge.typingHistoryRecords" in code


class TestNeighbouringSurfacesUntouched:
    def test_score_text_peak_combo_and_key_stroke_summary_item_unchanged(
        self,
    ) -> None:
        # 成绩文本不走最近成绩表列：ScoreDTO 的峰值组合项仍为硬编码
        # “峰值 speed/keyStroke/codeLength”；成绩文本已有“击键”摘要项
        # （key="key_stroke"，值取 score_data.keyStroke），不是本轮
        # 新增——本收口只断言该摘要项与峰值组合项原样不动，不给成绩文本
        # 加独立的单场击键列；逐周期平均击键 avgKeyStroke 亦不进
        # 成绩文本。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("peak", "峰值")' in code
        assert 'key="key_stroke",' in code
        assert 'label="击键",' in code
        assert 'value=getattr(score_data, "keyStroke", 0),' in code
        # 全文件仅一处 camelCase keyStroke（即上述“击键”摘要项的值），
        # 无新增的击键可选项。
        assert code.count("keyStroke") == 1
        assert "avgKeyStroke" not in code
        assert "平均击键" not in code
        assert "keyStrokeCount" not in code
        assert "avgKeyStrokeCount" not in code
        assert "totalKeyStrokeCount" not in code

    def test_stats_cards_twelve_cards_unchanged(self) -> None:
        code = _code(_read(CARDS))
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为今日字数 / 总字数 / 平均速度 / 最高速度 / "
            "平均键准 / 总场次 / 总耗时 / 总错误字数 / 总正确字数 / "
            "最高峰值速度 / 平均正确率 / 平均峰值速度，平均峰值速度末位"
        )
        assert "columns: width >= 760 ? 3 : 2" in code
        assert "typingHistoryMaxPeakSpeed.toFixed(1)" in code
        assert "typingHistoryAverageAccuracy.toFixed(1)" in code
        assert "typingHistoryAveragePeakSpeed.toFixed(1)" in code

    def test_trend_chart_forty_five_metrics_unchanged(self) -> None:
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        assert "currentIndex: 0" in code
        positions = [
            code.index(f'SegmentedItem {{ text: qsTr("{label}") }}')
            for label in GROUP_ORDER_LABELS
        ]
        assert positions == sorted(positions), (
            "ADR-468：指标条已按统计口径分组，文件内文案顺序须为组顺序"
            "（总量 / 速率 / 平均 / 峰值 / 平均峰值）；扁平顺序由 "
            "metricGroupFlatIndices 还原，见 test_adr468_trend_metric_grouping.py"
        )
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code

    def test_settings_daily_trend_untouched(self) -> None:
        # 设置页按日趋势只走 build_daily_totals 各分图：本轮只补个人中心
        # 最近成绩表，设置页按日趋势一行不动，peakCodeLength 与
        # avgPeakCodeLength 与 codeLength 不进该载体。
        assert "peakCodeLength" not in _read(DAILY_REPORT)
        assert "avgPeakCodeLength" not in _read(DAILY_REPORT)
        assert "peakCodeLengthCount" not in _read(DAILY_REPORT)
        assert "codeLength" not in _read(DAILY_REPORT)
        assert "peakKeyStroke" not in _read(DAILY_REPORT)
        assert "avgPeakKeyStroke" not in _read(DAILY_REPORT)
        assert "keyStroke" not in _read(DAILY_REPORT)
        assert "wordTypingRate" not in _read(DAILY_REPORT)
        assert "avgWordTypingRate" not in _read(DAILY_REPORT)
        assert "peakWordTypingRate" not in _read(DAILY_REPORT)
        assert "backspaces" not in _read(DAILY_REPORT)
        assert "avgBackspaces" not in _read(DAILY_REPORT)
        assert "peakBackspaces" not in _read(DAILY_REPORT)
        assert "avgChars" not in _read(DAILY_REPORT)
        assert "peakChars" not in _read(DAILY_REPORT)
        assert "avgCorrectChars" not in _read(DAILY_REPORT)
        assert "peakCorrectChars" not in _read(DAILY_REPORT)
        assert "avgKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "peakKeyStrokeCount" not in _read(DAILY_REPORT)
        assert "totalKeyStrokeCount" not in _read(DAILY_REPORT)

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code

    def test_recent_results_does_not_instantiate_other_components(self) -> None:
        code = _code(_read(RECENT))
        assert "ProfileTrendChart {" not in code
        assert "ProfileStatsCards {" not in code
        assert "ProfileSnapshot {" not in code
