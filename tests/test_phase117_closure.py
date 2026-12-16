"""Phase 117 完成宣告收口门禁（见 ADR-382）。

审计 Phase 117 的既定范围是否全部落地：part1（ADR-381：个人中心最近成绩表
第二十二列有效字数——ProfileRecentResults 新增“有效字数”列（表头末位、行末单元格），
单场 penalizedCharCount 原值整数计数、单位“字”，与字数 / 错字 / 正确字列同款
整数字数显示（见 ADR-263/267）；缺失 / 非法 / 负值由网关 `_safe_int` 在落库归一时
钳制为 0（与击键总数列同款，见 ADR-359），显示侧再对 undefined / null / 负值 /
NaN 以 "-" 兜底（0 可直显：错字过多致有效字数为 0 的场记 0 是落库值本身，
与速度同款，见 ADR-259）；不是正确字列——正确字由行内 charNum − wrongNum
派生、字数为 0 的场以 "-" 兜底（见 ADR-267），有效字数是落库原值直显；
也不是整场速度 speed——开关开启后 speed 改用 penalized_char_count 计算
（见 ADR-147），有效字数是字数本身不是速度；数值上非空正常场有效字数等于
字数 − 错字 × 5（下限 0），但列是落库原值直显——与正确率列同款（正确率亦由
charNum / wrongNum 派生仍独立成列，见 ADR-283），不是显示侧反推；缺失 /
非法 / 负值由 `_safe_int` 在落库归一时钳制为 0（与字准列的 `_safe_float`
保留负值不同，见 ADR-379）；既有二十一列顺序、取值、行高、斑马纹、键准着色、
右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动；
本轮有后端改动——注册表末位新增 Metric（history_key 为 "penalizedCharCount"、
slice_key 为 "penalized_char_count"、label 为“有效字数”、history_precision
为 None），网关 _normalize_record 补 _safe_int 归一，分片快照同步新增该键；
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值
（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；本轮无趋势均值
交叉核对——有效字数不进趋势聚合）。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 117 完成：门禁覆盖 ADR-381/382 各一篇、网关记录单场有效字数落库口径（含鉴别例 75 字 vs 50 字、单场速度 / 键准区分、缺失 /
非法 / 负值归一为 0、0 可直显、趋势聚合不读落库有效字数、注册表 history_key 为
penalizedCharCount / slice_key 为 penalized_char_count / label 为“有效字数”/
unit 为 "" / history_precision 为 None、build_history_record 含
penalizedCharCount、build_slice_stats 含 penalized_char_count）、最近成绩表
二十二列表头顺序与有效字数列宽 / 对齐 / 格式化 / 行末单元格、其余二十一列
与行为原样不动、快照下发链路（Bridge → ProfileSnapshot → ProfilePage →
ProfileRecentResults）与统计卡片十二卡与趋势图四十五指标与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 116 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与有效字数不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场有效字数列；注册表“有效字数”指标的
history_key 为 penalizedCharCount、slice_key 为 penalized_char_count（单场
有效字数进分片快照，与标顶列的 slice_key 为 None 不同，见 ADR-381）、unit
为 ""（计数原样输出，见 metrics.py）、history_precision 为 None。

编号说明：Phase 117 的 ADR 是连续的——381（part1），本收口为 382。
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
PART1_TEST = (
    REPO_ROOT / "tests/test_phase117_part1_recent_results_penalized_char_count.py"
)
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
    "击键",
    "有效速度",
    "字准",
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
    record = {"date": "2026-11-11 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _gateway(records):
    return TypingHistoryGateway(
        InMemoryTypingHistoryStore(records),
        today_provider=lambda: date(2026, 11, 11),
    )


class TestPhase117Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(381)
        assert "有效字数" in part1
        assert "penalizedCharCount" in part1
        assert "Phase 117-part1" in part1
        closure = _read_adr(382)
        assert "完成" in closure
        assert "有效字数" in closure
        assert "penalizedCharCount" in closure
        assert "Phase 117" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "二十二列" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 117-part1 测试文件必须仍在"

    def test_architecture_declares_phase117_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 117 已收口完成" in arch
        assert "ADR-382" in arch


class TestGatewayRecordsCarryPenalizedCharCount:
    def test_two_sessions_differing_in_penalized_char_count_distinguished(
        self,
    ) -> None:
        # 同速度同键准同耗时同峰值速度同回改同退格同打词率同标顶
        # 同峰值击键同最短码长同平均码长同击键同有效速度同字准……除错字与有效字数外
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
        assert records[0]["effectiveSpeed"] == 90.0
        assert records[1]["effectiveSpeed"] == 95.0

    def test_missing_or_invalid_penalized_char_count_normalizes_to_zero(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 penalizedCharCount 键（_record 默认不带此键）；其余三条为
        # 非法 / None / 负值；_safe_int 把缺失 / 非法 / 负值归一为 0
        # （与击键总数列同款，见 ADR-359；与字准列的 _safe_float 保留负值
        # 不同，见 ADR-379）。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, penalizedCharCount="bad"))
        gateway.append_record(_record(speed=80.0, penalizedCharCount=None))
        gateway.append_record(_record(speed=80.0, penalizedCharCount=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_int 把缺失 / 非法 / 负值归一为 0。
        assert [r["penalizedCharCount"] for r in records] == [0, 0, 0, 0]
        # 0 是落库值本身（错字过多致有效字数为 0 的场），可直显，见 ADR-259。
        gateway2 = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway2.append_record(_record(speed=80.0, penalizedCharCount=0))
        assert gateway2.get_records(50)[0]["penalizedCharCount"] == 0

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

    def test_trend_does_not_read_penalized_char_count(self) -> None:
        # 有效字数不进趋势聚合（见 ADR-381）：趋势逐周期桶里没有任何含
        # penalized 的键，周期字数均值仍由 charNum 派生（两场各 100 字，
        # avgChars 为 100.0），不读落库 penalizedCharCount；旧记录无此键、
        # 归一为 0，若读落库值会把旧场计 0 拉低周期均值（与 Phase 103
        # keyStrokeCount 旧记录口径同款，见 ADR-353）。
        gateway = _gateway(
            [
                _record(
                    date="2026-11-11 10:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=5,
                    penalizedCharCount=75,
                ),
                _record(
                    date="2026-11-11 11:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=10,
                    penalizedCharCount=50,
                ),
            ]
        )
        trend = gateway.get_trend("day")
        assert not any("penalized" in key.lower() for key in trend[-1])
        assert trend[-1]["avgChars"] == 100.0
        records = gateway.get_records(50)
        # 直接入 store 的记录按存入顺序返回（与 append_record 的最新在前
        # 不同），故只断言集合，不锁定顺序。
        assert sorted(r["penalizedCharCount"] for r in records) == [50, 75]
        assert sum(r["penalizedCharCount"] for r in records) == 125

    def test_penalized_char_count_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场有效字数由历史记录直接落库的 penalizedCharCount 原值直读：
        # 注册表 history_key 为 penalizedCharCount，build_history_record 的
        # 键集里有 penalizedCharCount；单场有效字数的 slice_key 为
        # penalized_char_count（与标顶列的 slice_key 为 None 不同，见
        # ADR-381），故 build_slice_stats 同样含 penalized_char_count。
        # 注：有效字数注册项 label 为“有效字数”、unit 为 ""（计数原样输出）、
        # history_precision 为 None；无逐周期平均 / 峰值有效字数指标。
        metric = next(m for m in METRICS if m.history_key == "penalizedCharCount")
        assert metric.slice_key == "penalized_char_count"
        assert metric.label == "有效字数"
        assert metric.unit == ""
        assert metric.history_precision is None
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                key_stroke_count=300,
                backspace_count=7,
                correction_count=5,
                biao_ding_count=3,
            ),
            peaks=PeakValues(speed=70.0, key_stroke=6.2, code_length=1.8),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
        assert record["penalizedCharCount"] == 75
        assert record["effectiveSpeed"] == 95.0
        assert record["speed"] == 100.0
        assert record["peakKeyStroke"] == 6.2
        assert record["keyStrokeCount"] == 300
        assert record["codeLength"] == 3.0
        assert record["peakCodeLength"] == 1.8
        assert record["peakSpeed"] == 70.0
        assert record["charNum"] == 100
        assert record["wrongNum"] == 5
        assert record["biaoDingCount"] == 3
        assert "avgPenalizedCharCount" not in record
        assert "peakPenalizedCharCount" not in record
        slice_stats = build_slice_stats(ctx)
        assert slice_stats["penalized_char_count"] == 75
        assert slice_stats["peakKeyStroke"] == 6.2
        assert slice_stats["peakCodeLength"] == 1.8
        assert slice_stats["peakSpeed"] == 70.0
        assert "avgPenalizedCharCount" not in slice_stats
        assert "peakPenalizedCharCount" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 5
        assert slice_stats["backspace_count"] == 7


class TestRecentResultsPenalizedCharCountColumnGate:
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

    def test_header_comment_lists_thirty_four_columns(self) -> None:
        code = _read(RECENT)
        assert (
            "表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / "
            "峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）"
        ) in code

    def test_format_function_defined_once_and_called_once(self) -> None:
        code = _read(RECENT)
        assert code.count("function _formatPenalizedCharCount(count)") == 1
        # 定义一处 + 行末单元格调用一处，共两处；不在他处复用。
        assert code.count("_formatPenalizedCharCount(") == 2

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatKeyStroke(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code
        assert "function _formatAccuracyValue(value)" in code
        assert "function _formatEffectiveSpeed(value)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 有效字数列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code

    def test_column_comment_names_phase117_part1(self) -> None:
        code = _read(RECENT)
        # 列段落注释与格式化函数注释各提一次 Phase 117-part1，共两处；
        # 有效字数列的 ADR 归属见 ADR-381 与 ARCHITECTURE.md，不在 QML 注释里重复编号。
        assert code.count("Phase 117-part1") == 2
        assert "有效字数列（Phase 117-part1）" in code
        assert "单场有效字数显示（Phase 117-part1）" in code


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
        # （key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
        # （key="key_accuracy"，值取 score_data.keyAccuracy，计击键非计字符，
        # 与有效字数不同，见 ADR-273），均不是本轮新增——本收口只断言该两摘要项
        # 与峰值组合项原样不动，不给成绩文本加独立的单场有效字数列；逐周期平均
        # 正确率 avgAccuracy 与逐周期峰值正确率 peakAccuracy 亦不进成绩文本。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("peak", "峰值")' in code
        assert 'key="key_stroke",' in code
        assert 'label="击键",' in code
        assert 'value=getattr(score_data, "keyStroke", 0),' in code
        assert 'key="key_accuracy",' in code
        assert 'label="键准",' in code
        assert 'value=getattr(score_data, "keyAccuracy", 0),' in code
        # 全文件仅一处 camelCase keyStroke（即上述“击键”摘要项的值），
        # 无新增的击键可选项。
        assert code.count("keyStroke") == 1
        assert "avgKeyStroke" not in code
        assert "平均击键" not in code
        assert "keyStrokeCount" not in code
        assert "avgKeyStrokeCount" not in code
        assert "totalKeyStrokeCount" not in code
        # 有效字数不进成绩文本：无独立的单场 penalizedCharCount 字段与
        # “有效字数”可选项；字准亦不进成绩文本（"accuracy" 带引号
        # 的精确形式；key_accuracy / keyAccuracy 是既有的键准摘要项，
        # 计击键非计字符，不与字准混淆）。
        assert "penalizedCharCount" not in code
        assert "penalized_char_count" not in code
        assert "有效字数" not in code
        assert '"accuracy"' not in code
        assert "avgAccuracy" not in code
        assert "peakAccuracy" not in code
        assert "字准" not in code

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
        # 最近成绩表，设置页按日趋势一行不动，有效字数与逐周期平均 /
        # 峰值正确率不进该载体。
        assert "penalizedCharCount" not in _read(DAILY_REPORT)
        assert "penalized_char_count" not in _read(DAILY_REPORT)
        assert "avgPenalizedCharCount" not in _read(DAILY_REPORT)
        assert "peakPenalizedCharCount" not in _read(DAILY_REPORT)
        assert "accuracy" not in _read(DAILY_REPORT)
        assert "avgAccuracy" not in _read(DAILY_REPORT)
        assert "peakAccuracy" not in _read(DAILY_REPORT)
        assert "effectiveSpeed" not in _read(DAILY_REPORT)
        assert "avgEffectiveSpeed" not in _read(DAILY_REPORT)
        assert "peakEffectiveSpeed" not in _read(DAILY_REPORT)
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
