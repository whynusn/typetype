"""Phase 110 完成宣告收口门禁（见 ADR-368）。

审计 Phase 110 的既定范围是否全部落地：part1（ADR-367：个人中心最近成绩表
第十五列标顶——ProfileRecentResults 新增“标顶”列（表头末位、行末单元格），
单场 biaoDingCount 原值整显、单位“次”；缺失 / 非法 / 负值显示侧以 "-" 兜底；不是回改次数 correctionCount（次，见 ADR-361）——
correctionCount 只计回改动作，biaoDingCount 只计标顶次数；
也不是逐周期总标顶次数 biaoDings（各场 biaoDingCount 原值的和，见 ADR-297）
或平均标顶次数 avgBiaoDings（各场原值的均值，见 ADR-337）或峰值标顶次数
peakBiaoDings（各场原值的最大值，见 ADR-339），标顶列是单场原值本身；
缺失 / 非法 / 负值由 _safe_int 在落库归一时钳制为 0（见 ADR-297），显示侧再对 undefined / null / 负值 /
NaN 以 "-" 兜底，与退格列同款双层守卫（见 Phase 108 收口）；
既有十四列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动；
Bridge / 快照 / 页面链路原样不动，后端零改动）。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 110 完成：门禁覆盖 ADR-367/368 各一篇、网关记录单场标顶次数落库口径（含鉴别例 3 次 vs 0 次、回改 / 退格区分、
缺失 / 非法 / 负值钳制为 0、趋势总量 / 均值 / 峰值交叉核对 4 / 2.0 / 3.0、
注册表 history_key 为 biaoDingCount / slice_key 为 None / 无 unit /
build_history_record 含 biaoDingCount 且无 avg/peakBiaoDings、
build_slice_stats 不含 biaoDingCount 与 biao_ding_count）、最近成绩表十五列表头顺序与标顶列宽 /
对齐 / 格式化 / 行末单元格、其余十四列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 109 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“标顶”项是 ADR-148 可定制成绩文本 11 项可选项之一
（key "biao_ding"，值取单场 biao_ding_count，单位“次”、格式 "d"——与最近成绩表
标顶列的单位“次”与整显同款口径），不是本轮新增——本收口只断言该可选项与“峰值…”组合项均不动，不给成绩文本加
独立的单场标顶列；注册表“标顶”指标的 history_key 为 biaoDingCount、
slice_key 为 None（单场标顶次数不进分片快照，与退格列的 slice_key 为
backspace_count 不同，见 ADR-363）、无 unit、history_precision 为 None。

编号说明：Phase 110 的 ADR 是连续的——367（part1），本收口为 368。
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
PART1_TEST = REPO_ROOT / "tests/test_phase110_part1_recent_results_biao_ding_count.py"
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


class TestPhase110Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(367)
        assert "标顶" in part1
        assert "biaoDingCount" in part1
        assert "Phase 110-part1" in part1
        closure = _read_adr(368)
        assert "完成" in closure
        assert "标顶" in closure
        assert "biaoDingCount" in closure
        assert "Phase 110" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "十五列" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 110-part1 测试文件必须仍在"

    def test_architecture_declares_phase110_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 110 已收口完成" in arch
        assert "ADR-368" in arch


class TestGatewayRecordsCarrySessionBiaoDingCount:
    def test_same_fourteen_columns_different_biao_dings_distinguished(self) -> None:
        # 同速度同键准同字数同耗时同错字同峰值速度同正确率同击键总数同回改
        # 同退格同打词率：两场前十四列同高，标顶列一高一低（3 次与 0 次，与趋势
        # 总标顶次数同款字段、不同聚合，见 ADR-297）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=60.0,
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
            )
        )
        gateway.append_record(
            _record(
                speed=60.0,
                keyAccuracy=90.0,
                charNum=100,
                time=60.0,
                wrongNum=5,
                peakSpeed=70.0,
                keyStrokeCount=300,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=0,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["wrongNum"] == records[1]["wrongNum"] == 5
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["keyStrokeCount"] == records[1]["keyStrokeCount"] == 300
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == records[1]["backspaceCount"] == 10
        assert records[0]["wordTypingRate"] == records[1]["wordTypingRate"] == 40.0
        assert records[0]["biaoDingCount"] == 0
        assert records[1]["biaoDingCount"] == 3

    def test_missing_or_invalid_biao_ding_count_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 biaoDingCount 键（_record 默认不带此键）；其余三条为
        # 非法 / None / 负值；_safe_int 把缺失 / 非法 / 负值钳制为 0
        # （与打词率列的 _safe_float 原样保留负值不同，见 ADR-297）。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, biaoDingCount="bad"))
        gateway.append_record(_record(speed=80.0, biaoDingCount=None))
        gateway.append_record(_record(speed=80.0, biaoDingCount=-3))
        records = gateway.get_records(50)
        # 记录按最新在前返回：缺失 / 非法 / 负值均钳制为 0。
        assert [r["biaoDingCount"] for r in records] == [0, 0, 0, 0]

    def test_biao_ding_count_is_not_correction_or_backspace_count(self) -> None:
        # 标顶次数不是回改次数、也不是退格次数：单场标顶 3 次、回改 5 次、
        # 退格 10 键（见 ADR-297：标顶次数只计标点键 20ms 内随上屏文本
        # 末字标点，修正次数只计回改动作，退格次数只计退格键）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, biaoDingCount=3, correctionCount=5, backspaceCount=10)
        )
        records = gateway.get_records(50)
        assert records[0]["biaoDingCount"] == 3
        assert records[0]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == 10

    def test_trend_biao_dings_sum_avg_peak_cross_check(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 biaoDings / avgBiaoDings /
        # peakBiaoDings 是周期内各场原值的和 / 均值 / 最大值（见 ADR-297 /
        # 337 / 339），最近成绩表标顶列是单场原值；单日两场时三者与单场原值
        # 满足总量 = 单场原值之和、均值 = 总量 / 场次、峰值 = 单场原值最大值。
        gateway = _gateway(
            [
                _record(date="2026-11-10 10:00:00", biaoDingCount=3),
                _record(date="2026-11-10 11:00:00", biaoDingCount=1),
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["biaoDings"] == 4
        assert trend[-1]["avgBiaoDings"] == 2.0
        assert trend[-1]["peakBiaoDings"] == 3.0
        records = gateway.get_records(50)
        # 直接入 store 的记录按存入顺序返回（与 append_record 的最新在前
        # 不同），故只断言集合与均值关系，不锁定顺序。
        assert sorted(r["biaoDingCount"] for r in records) == [1, 3]
        assert sum(r["biaoDingCount"] for r in records) / 2 == trend[-1]["avgBiaoDings"]

    def test_biao_ding_count_persisted_in_history_record_not_slice_snapshot(
        self,
    ) -> None:
        # 单场标顶次数由历史记录直接落库的 biaoDingCount 原值直读（与单场字数同款落库口径）：
        # 注册表 history_key 为 biaoDingCount，build_history_record 的
        # 键集里有 biaoDingCount；单场标顶次数的 slice_key 为 None（不进分片快照，
        # 与退格列的 slice_key 为 backspace_count 不同，见 ADR-363），故
        # build_slice_stats 不含 biaoDingCount 与 biao_ding_count——逐周期
        # biaoDings / avgBiaoDings / peakBiaoDings 只进趋势图，不进历史记录与
        # 分片快照，单场标顶次数本身只进历史记录。
        # 注：标顶注册项无 unit、history_precision 为 None。
        bd_metric = next(m for m in METRICS if m.history_key == "biaoDingCount")
        assert bd_metric.slice_key is None
        assert bd_metric.label == "标顶"
        assert bd_metric.unit == ""
        assert bd_metric.history_precision is None
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=50,
                key_stroke_count=200,
                backspace_count=7,
                correction_count=7,
                biao_ding_count=3,
            ),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
        assert record["biaoDingCount"] == 3
        assert record["charNum"] == 100
        assert record["wrongNum"] == 50
        assert "biaoDings" not in record
        assert "avgBiaoDings" not in record
        assert "peakBiaoDings" not in record
        assert record["speed"] == 100.0
        slice_stats = build_slice_stats(ctx)
        assert "biaoDingCount" not in slice_stats
        assert "biao_ding_count" not in slice_stats
        assert "biaoDings" not in slice_stats
        assert "avgBiaoDings" not in slice_stats
        assert "peakBiaoDings" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 50
        assert slice_stats["backspace_count"] == 7


class TestRecentResultsBiaoDingCountColumnGate:
    def test_fifteen_headers_in_order_with_biao_ding_count_last(self) -> None:
        code = _read(RECENT)
        assert "id: hBiaoDingCount" in code
        assert 'text: qsTr("标顶")' in code
        # 既有十四列顺序不动，标顶列在打词率之后、表头末位。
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
        )

    def test_biao_ding_count_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbd = code[code.index("id: hBiaoDingCount") :]
        assert "Layout.preferredWidth: 70" in hbd[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbd[:400]

    def test_biao_ding_count_format_integer_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatBiaoDingCount(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("次");' in code

    def test_delegate_cell_reads_row_biao_ding_count_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatBiaoDingCount(rowData.biaoDingCount) : "-"' in code
        )
        # 行末单元格：打词率单元格仍在标顶单元格之前。
        assert code.index("_formatWordTypingRate(rowData.wordTypingRate)") < code.index(
            "_formatBiaoDingCount(rowData.biaoDingCount)"
        )

    def test_header_comment_lists_thirty_four_columns(self) -> None:
        code = _read(RECENT)
        assert (
            "表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / "
            "峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）"
        ) in code

    def test_format_function_defined_once_and_called_once(self) -> None:
        code = _read(RECENT)
        assert code.count("function _formatBiaoDingCount(count)") == 1
        # 定义一处 + 行末单元格调用一处，共两处；不在他处复用。
        assert code.count("_formatBiaoDingCount(") == 2

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 标顶列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code

    def test_column_comment_names_phase110_part1(self) -> None:
        code = _read(RECENT)
        # 列段落注释与格式化函数注释各提一次 Phase 110-part1，共两处；
        # 标顶列的 ADR 归属见 ADR-367 与 ARCHITECTURE.md，不在 QML 注释里重复编号。
        assert code.count("Phase 110-part1") == 2
        assert "标顶列（Phase 110-part1）" in code
        assert "单场标顶次数显示（Phase 110-part1）" in code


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
    def test_score_text_peak_combo_and_biao_ding_item_unchanged(self) -> None:
        # 成绩文本不走最近成绩表列：ScoreDTO 的峰值组合项仍为硬编码
        # “峰值 speed/keyStroke/codeLength”；“标顶”项是 ADR-148 可定制
        # 成绩文本 11 项可选项之一（key "biao_ding"，值取单场
        # biao_ding_count，单位“次”、格式 "d"——与最近成绩表标顶列的
        # 单位“次”与整显同款口径），不是本轮新增，本轮不给成绩文本加
        # 独立的单场标顶列；逐周期总 / 平均 / 峰值标顶次数不进成绩文本。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("biao_ding", "标顶")' in code
        assert 'key="biao_ding"' in code
        assert 'unit="次"' in code
        assert 'value_format="d"' in code
        assert '("peak", "峰值")' in code
        assert "biaoDingCount" not in code
        assert "biaoDings" not in code
        assert "avgBiaoDings" not in code
        assert "peakBiaoDings" not in code
        assert "平均标顶" not in code
        assert "峰值标顶" not in code
        assert "总标顶" not in code
        assert "avgChars" not in code
        assert "peakChars" not in code
        assert "avgCorrectChars" not in code
        assert "peakCorrectChars" not in code
        assert "avgKeyStrokeCount" not in code
        assert "peakKeyStrokeCount" not in code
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
        # 最近成绩表，设置页按日趋势一行不动，biaoDingCount 与
        # biaoDings / avgBiaoDings / peakBiaoDings 不进该载体。
        assert "biaoDingCount" not in _read(DAILY_REPORT)
        assert "biaoDings" not in _read(DAILY_REPORT)
        assert "avgBiaoDings" not in _read(DAILY_REPORT)
        assert "peakBiaoDings" not in _read(DAILY_REPORT)
        assert "biao_ding_count" not in _read(DAILY_REPORT)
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
