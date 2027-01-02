"""Phase 130 完成宣告收口门禁（见 ADR-408）。

审计 Phase 130 的既定范围是否全部落地：part1（ADR-407：个人中心最近成绩表
第三十四列平均连错——ProfileRecentResults 新增“平均连错”列（表头末位、行末单元格），
单场 avgWrongStreak 原值数值 1 位小数、单位“字”，与速度列同款 1 位小数显示
（见 ADR-259）；缺失 / 非法由网关 `_safe_float` 在落库归一时归 0.0，负值落库保留、
显示侧兜底（与首字耗时列同款，见 ADR-395；与最长连错列负值钳制为 0 不同——
平均连错是浮点原值，负值无计数语义但落库保留由显示侧兜底）；2.75 原样直通；
0.0 是合法值（无错误字场记 0.0 是落库值本身），显示侧直接显示 0.0，不设“-”哨兵，
与错字 / 回改 / 退格等计数列同款，见 ADR-363）；不是最长连错列——最长连错是连续打错的最大段长，
平均连错是各错误段长度的均值；不是字准列——字准是正确字占比，平均连错是位置
分布的均值；不是错字列——错字是单场错误字总数，平均连错是错误段长度的均值；
不是平均连对列——平均连对是各正确段长度的均值，平均连错是各错误段长度的均值；
数值关系不回避：平均连错数值上不大于最长连错（均值不大于最大值），但两场最长连错相同平均连错仍可不同
（段长分布与最大值无关）；平均连错与错字数无关（错字数只给总数，段划分由错字位置决定）；
平均连错与最慢字耗时无关（慢字是耗时分布，平均连错是正确性分布）；平均连错与
字准无关（字准是正确字占比，平均连错是错误段长度的均值；两场字准相同、平均连错仍可不同，见下鉴别例）；
平均连错与平均连对无关（平均连对是正确段长度的均值，平均连错是错误段长度的均值；两场平均连对相同、
平均连错仍可不同，见下鉴别例——A 场错误段在文首之外、B 场错误段含文首段，正确段数同为 4 而错误段数分别为 3 与 4）；
列是落库原值直显，不是显示侧反推；且与最长连错列配对
（最大值与均值，同速度 / 峰值速度配对，见 ADR-275），与错字列配对
（总数与分布，同速度 / 峰值速度配对，见 ADR-275），与平均连对列配对
（正向均值与反向均值）；既有三十三列顺序、取值、行高、
斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与
明细载体均不动；本轮有后端改动——SessionStat 新增 avg_wrong_streak 字段
（实测状态，默认 0.0；`__post_init__` 负值钳制为 0.0，与 first_char_time /
fastest_char_time 同款，`max()` 写法，见 ADR-403；0.0 为合法值，不是哨兵），事件溯源计量
（`typing_events.py`，无新增事件类型：`_apply_text_committed` 内折叠——纯追加
路径逐字增量维护已闭合段累计（正确字闭合当前错误段、计入累计，错字延续当前连续），
提交结束时 `_sync_avg_wrong_streak` 同步一次；覆盖 / 替换 / 删除路径调
`_recompute_correct_streak` 按已打文本全量重算（逐位读 wrong_char_prefix_sum，
无条目位置按打断计，同时重算已闭合段累计，末尾同步平均连错；平均连错无“历史最大值
不回退”语义——它是当前已打文本的函数，删除 / 覆盖后按新文本重算，与最长连对 /
最长连错的峰值语义不同）；`TypingState` 新增 closed_wrong_streak_chars /
closed_wrong_streak_runs 暂存已闭合错误段的累计字数与段数（计算中间态，不直接落库）；
`states_equal` 覆盖三字段；`verify_replay` 逐项比对覆盖该字段；
`SessionCleared` 与 `TotalCharsSet` 均归零；live 与回放走同一事件流；无
get_history_record 回退路径——数据已在事件流内，未走捕获即无此值，不存在
第二来源，与 ADR-397 的最快字耗时需回退路径不同），注册表末位新增 Metric
（history_key 为 "avgWrongStreak"、slice_key 为 "avg_wrong_streak"、
label 为“平均连错”、unit 为 "字"、history_precision 为 1（数值 1 位小数，与速度列同款，
见 ADR-259；值已在事件流同步时 `round(..., 1)`，落库即 1 位小数）），网关 _normalize_record 补 _safe_float 归一，
分片快照同步新增该键；注册表至此 31 项指标全部有 history_key，无一为 None；
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0
拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；本轮无趋势均值
交叉核对——平均连错不进趋势聚合，趋势平均连错仍不设指标）。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 130 完成：门禁覆盖 ADR-407/408 各一篇、网关记录单场平均连错落库口径（含鉴别例 1.7 字 vs 1.2 字、单场平均连错 / 错字 / 正确字 / 字准 / 最长连对 / 最长连错 / 平均连对区分、缺失 /
非法归 0.0 / 负值落库保留显示侧兜底、2.75 原样直通、0.0 是合法值直接显示、趋势聚合不读落库平均连错、注册表 history_key 为
avgWrongStreak / slice_key 为 avg_wrong_streak / label 为“平均连错”/
unit 为 "字" / history_precision 为 1、build_history_record 含
avgWrongStreak（末键）、build_slice_stats 含 avg_wrong_streak（在
avg_correct_streak 之后、slowChars 之前）、事件溯源计量折叠 0 字 /
三字全对平均连错 0.0 / 第 4 字打错平均连错 1.0 / 续打 2 字全对平均连错仍 1.0 /
5 字全对后连错 2 字平均连错 2.0 再对 1 字平均连错仍 2.0 / 纯追加增量闭合累计 2 字 1 段 /
删除与覆盖重算平均连错 1.0 / 覆盖重算平均连错升为 1.0 / 全对场平均连错 0.0 /
clear + 重载重计第二局 3.0 / 百字鉴别例 1.7 vs 1.2 /
verify_replay 等价（无回退路径））、最近成绩表
三十四列表头顺序与平均连错列宽 / 对齐 / 格式化 / 行末单元格、其余三十三列
与行为原样不动、快照下发链路（Bridge → ProfileSnapshot → ProfilePage →
ProfileRecentResults）与统计卡片十二卡与趋势图四十六指标与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 129 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与平均连错不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场平均连错列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非平均连错，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“平均连错”指标的
history_key 为 avgWrongStreak、slice_key 为 avg_wrong_streak（单场
平均连错进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-407）、unit
为 "字"（数值 1 位小数，见 metrics.py）、history_precision 为 1（数值 1 位小数，
与速度列同款，见 ADR-259）。

编号说明：Phase 130 的 ADR 是连续的——407（part1），本收口为 408。
"""

import re
from datetime import date
from pathlib import Path

import pytest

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
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
DAILY_REPORT = REPO_ROOT / "src/backend/domain/services/char_daily_report.py"
METRICS_PY = REPO_ROOT / "src/backend/domain/metrics.py"
SCORE_DTO = REPO_ROOT / "src/backend/models/dto/score_dto.py"
PART1_TEST = REPO_ROOT / "tests/test_phase130_part1_recent_results_avg_wrong_streak.py"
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
    "有效字数",
    "回改率",
    "退格率",
    "标顶率",
    "最慢字耗时",
    "慢字个数",
    "慢字总耗时",
    "首字耗时",
    "最快字耗时",
    "最长连对",
    "最长连错",
    "平均连对",
    "平均连错",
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


def _with_errors(length: int, positions) -> str:
    chars = ["测"] * length
    for pos in positions:
        chars[pos] = "错"
    return "".join(chars)


class TestPhase130Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(407)
        assert "平均连错" in part1
        assert "avgWrongStreak" in part1
        assert "Phase 130-part1" in part1
        closure = _read_adr(408)
        assert "完成" in closure
        assert "平均连错" in closure
        assert "avgWrongStreak" in closure
        assert "Phase 130" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "三十四列" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 130-part1 测试文件必须仍在"

    def test_architecture_declares_phase130_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 130 已收口完成" in arch
        assert "ADR-408" in arch


class TestGatewayRecordsCarryAvgWrongStreak:
    def test_two_sessions_differing_in_avg_wrong_streak_distinguished(
        self,
    ) -> None:
        # 同速度同耗时同错字同正确字同峰值速度同正确率同击键总数同回改
        # 同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长
        # 同平均码长同击键同有效速度同字准同有效字数同键准同最慢字耗时同
        # 慢字个数同慢字总耗时同首字耗时同最快字耗时同最长连对同最长连错
        # 同平均连对：两场除平均连错外同高——平均连错即本场各段连续错误
        # 字的长度均值（1.7 字与 1.2 字），平均连错列把落库原值直接读出，
        # 不必由既有 33 列反推（需要逐字正确性序列，均值不是总数或最大
        # 值的函数，见 ADR-407）。
        # 数值关系不回避：平均连错数值上不大于最长连错（均值不大于最大
        # 值），但两场最长连错相同平均连错仍可不同（段长分布与最大值无
        # 关）；平均连错与错字数无关（错字数只给总数，段划分由错字位置决
        # 定）；平均连错与字准无关（字准是正确字占比，平均连错是错误段长
        # 度的均值；两场字准相同、平均连错仍可不同，见 ADR-407）；平均连
        # 错与平均连对无关（平均连对是正确段长度的均值，平均连错是错误段
        # 长度的均值；两场平均连对相同、平均连错仍可不同，见 ADR-407）。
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
                fastestCharTime=0.1,
                longestCorrectStreak=38,
                longestWrongStreak=2,
                avgCorrectStreak=23.8,
                avgWrongStreak=1.7,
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
                firstCharTime=0.8,
                fastestCharTime=0.1,
                longestCorrectStreak=38,
                longestWrongStreak=2,
                avgCorrectStreak=23.8,
                avgWrongStreak=1.2,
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
        assert records[0]["firstCharTime"] == records[1]["firstCharTime"] == 0.8
        assert records[0]["fastestCharTime"] == records[1]["fastestCharTime"] == 0.1
        assert (
            records[0]["longestCorrectStreak"]
            == records[1]["longestCorrectStreak"]
            == 38
        )
        assert records[0]["longestWrongStreak"] == records[1]["longestWrongStreak"] == 2
        assert records[0]["avgCorrectStreak"] == records[1]["avgCorrectStreak"] == 23.8
        assert records[0]["avgWrongStreak"] == 1.2
        assert records[1]["avgWrongStreak"] == 1.7

    def test_missing_or_invalid_avg_wrong_streak_normalizes(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 avgWrongStreak 键（_record 默认不带此键）；其余为
        # 非法 / None；_safe_float 把三者一律归 0.0（与首字耗时列同款，
        # 见 ADR-395）；末条负值落库保留 -5.0，由显示侧以 "-" 兜底（与
        # 首字耗时列同款，见 ADR-395），不由网关钳制为 0；2.75 原样直通。
        gateway.append_record({"date": "2026-11-11 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, avgWrongStreak="bad"))
        gateway.append_record(_record(speed=80.0, avgWrongStreak=None))
        gateway.append_record(_record(speed=80.0, avgWrongStreak=-5))
        gateway.append_record(_record(speed=80.0, avgWrongStreak=2.75))
        records = gateway.get_records(50)
        # 记录按最新在前返回。
        assert [r["avgWrongStreak"] for r in records] == [2.75, -5.0, 0.0, 0.0, 0.0]
        # 0.0 是合法值（无错误字场记 0.0 是落库值本身），显示侧
        # 直接显示 0.0，不设“-”哨兵，与错字 / 回改 / 退格等计数列同款，
        # 见 ADR-363。
        gateway2 = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway2.append_record(_record(speed=80.0, avgWrongStreak=0.0))
        assert gateway2.get_records(50)[0]["avgWrongStreak"] == 0.0

    def test_avg_wrong_streak_is_not_wrong_or_correct_or_accuracy(
        self,
    ) -> None:
        # 平均连错不是错字数：同错字 5 个的两场，平均连错可为 1.7 字或
        # 1.2 字；也不是正确字数（同为 95 字）或字准（同为 95.0%）或最长
        # 连对（同为 38 字）或最长连错（同为 2 字）或平均连对（同为 23.8
        # 字）——总数与最大值与正向均值相同、位置分布不同，平均连错仍可
        # 不同，见 ADR-407。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                wrongNum=5,
                accuracy=95.0,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowestCharTime=1.2,
                slowCharCount=2,
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.1,
                longestCorrectStreak=38,
                longestWrongStreak=2,
                avgCorrectStreak=23.8,
                avgWrongStreak=1.7,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                charNum=100,
                time=60.0,
                peakSpeed=70.0,
                wrongNum=5,
                accuracy=95.0,
                slowChars=[("难", 1.2), ("打", 1.1)],
                slowestCharTime=1.2,
                slowCharCount=2,
                slowCharTotalTime=2.3,
                firstCharTime=0.8,
                fastestCharTime=0.1,
                longestCorrectStreak=38,
                longestWrongStreak=2,
                avgCorrectStreak=23.8,
                avgWrongStreak=1.2,
            )
        )
        records = gateway.get_records(50)
        assert [r["avgWrongStreak"] for r in records] == [1.2, 1.7]
        assert [r["wrongNum"] for r in records] == [5, 5]
        assert [r["accuracy"] for r in records] == [95.0, 95.0]
        assert [r["longestCorrectStreak"] for r in records] == [38, 38]
        assert [r["longestWrongStreak"] for r in records] == [2, 2]
        assert [r["avgCorrectStreak"] for r in records] == [23.8, 23.8]
        assert [r["time"] for r in records] == [60.0, 60.0]
        assert [r["peakSpeed"] for r in records] == [70.0, 70.0]

    def test_trend_does_not_read_avg_wrong_streak(self) -> None:
        # 平均连错不进趋势聚合（见 ADR-407）：趋势逐周期桶里没有任何含
        # avgwrongstreak 的键，周期字数均值仍由 charNum 派生（两场各 100 字，
        # avgChars 为 100.0），周期平均标顶次数仍由 biaoDingCount 原值
        # 派生（3 与 12 次，avgBiaoDings 为 7.5，见 ADR-337），不读落库
        # avgWrongStreak；旧记录无此键、归一为 0，若读落库值会把旧场计 0
        # 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，
        # 见 ADR-353）。
        gateway = _gateway(
            [
                _record(
                    date="2026-11-11 10:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=5,
                    biaoDingCount=3,
                    biaoDingRate=3.0,
                    slowChars=[("测", 1.2), ("试", 0.5)],
                    slowestCharTime=1.2,
                    slowCharCount=2,
                    slowCharTotalTime=1.7,
                    firstCharTime=0.8,
                    fastestCharTime=0.1,
                    longestCorrectStreak=38,
                    longestWrongStreak=2,
                    avgCorrectStreak=23.8,
                    avgWrongStreak=1.7,
                ),
                _record(
                    date="2026-11-11 11:00:00",
                    speed=100.0,
                    charNum=100,
                    wrongNum=10,
                    biaoDingCount=12,
                    biaoDingRate=12.0,
                    slowChars=[("难", 1.2), ("打", 1.1)],
                    slowestCharTime=1.2,
                    slowCharCount=2,
                    slowCharTotalTime=2.3,
                    firstCharTime=0.8,
                    fastestCharTime=0.1,
                    longestCorrectStreak=38,
                    longestWrongStreak=2,
                    avgCorrectStreak=23.8,
                    avgWrongStreak=1.2,
                ),
            ]
        )
        trend = gateway.get_trend("day")
        assert not any("avgwrongstreak" in key.lower() for key in trend[-1])
        assert trend[-1]["avgChars"] == 100.0
        assert trend[-1]["avgBiaoDings"] == 7.5
        records = gateway.get_records(50)
        # 直接入 store 的记录按存入顺序返回（与 append_record 的最新在前
        # 不同），故只断言集合，不锁定顺序。
        assert sorted(r["avgWrongStreak"] for r in records) == [1.2, 1.7]
        assert sum(r["avgWrongStreak"] for r in records) == pytest.approx(2.9)

    def test_avg_wrong_streak_persisted_in_history_record_and_slice_snapshot(
        self,
    ) -> None:
        # 单场平均连错由历史记录直接落库的 avgWrongStreak 原值直读：
        # 注册表 history_key 为 avgWrongStreak，build_history_record 的
        # 键集里有 avgWrongStreak（注册表末位，历史记录末键）；单场平均连错
        # 的 slice_key 为 avg_wrong_streak（与打词率列的 slice_key 为 None
        # 不同，见 ADR-407），故 build_slice_stats 同样含 avg_wrong_streak
        # （在 avg_correct_streak 之后、slowChars 之前）。
        # 注：平均连错注册项 label 为“平均连错”、unit 为 "字"、
        # history_precision 为 1（数值 1 位小数，与速度列同款，见 ADR-259）；
        # 无逐周期平均 / 峰值平均连错指标；平均连错由事件流在 _apply_text_committed
        # 内折叠进 score_data.avg_wrong_streak（无新增事件类型），
        # 注册表取值与事件流同源（见 metrics.py）。
        metric = next(m for m in METRICS if m.history_key == "avgWrongStreak")
        assert metric.slice_key == "avg_wrong_streak"
        assert metric.label == "平均连错"
        assert metric.unit == "字"
        assert metric.history_precision == 1
        ctx = MetricContext(
            stat=SessionStat(
                time=60.0,
                char_count=100,
                wrong_char_count=5,
                key_stroke_count=300,
                backspace_count=7,
                correction_count=5,
                biao_ding_count=3,
                slow_chars=[("测", 1.5), ("试", 3.5)],
                first_char_time=1.8,
                fastest_char_time=0.04,
                longest_correct_streak=38,
                longest_wrong_streak=2,
                avg_correct_streak=23.8,
                avg_wrong_streak=1.7,
            ),
            peaks=PeakValues(speed=70.0, key_stroke=6.2, code_length=1.8),
            word_typing_rate=40.0,
        )
        record = build_history_record(ctx, date="2026-07-09 10:00:00")
        assert record["avgWrongStreak"] == 1.7
        assert record["avgCorrectStreak"] == 23.8
        assert record["longestWrongStreak"] == 2
        assert record["longestCorrectStreak"] == 38
        assert record["fastestCharTime"] == 0.04
        assert record["firstCharTime"] == 1.8
        assert record["slowCharTotalTime"] == 5.0
        assert record["slowCharCount"] == 2
        assert record["slowestCharTime"] == 3.5
        assert record["biaoDingRate"] == 3.0
        assert record["backspaceRate"] == 7.0
        assert record["correctionRate"] == 5.0
        assert record["effectiveSpeed"] == 95.0
        assert record["speed"] == 100.0
        assert record["peakKeyStroke"] == 6.2
        assert record["keyStrokeCount"] == 300
        assert record["codeLength"] == 3.0
        assert record["peakCodeLength"] == 1.8
        assert record["peakSpeed"] == 70.0
        assert record["charNum"] == 100
        assert record["wrongNum"] == 5
        assert "avgAvgWrongStreak" not in record
        assert "peakAvgWrongStreak" not in record
        assert "avgAvgCorrectStreak" not in record
        assert "peakAvgCorrectStreak" not in record
        assert "avgLongestWrongStreak" not in record
        assert "peakLongestWrongStreak" not in record
        assert "avgLongestCorrectStreak" not in record
        assert "peakLongestCorrectStreak" not in record
        # 注册表末位即 avgWrongStreak，历史记录末键为 avgWrongStreak，
        # avgCorrectStreak 为其前一位、longestWrongStreak 为其前两位、
        # longestCorrectStreak 为其前三位、fastestCharTime 为倒数第五键、
        # firstCharTime 为倒数第六键、slowCharTotalTime 为倒数第七键、
        # slowCharCount 为倒数第八键、slowestCharTime 为倒数第九键。
        assert list(record.keys())[-1] == "avgWrongStreak"
        assert list(record.keys())[-2] == "avgCorrectStreak"
        assert list(record.keys())[-3] == "longestWrongStreak"
        assert list(record.keys())[-4] == "longestCorrectStreak"
        assert list(record.keys())[-5] == "fastestCharTime"
        assert list(record.keys())[-6] == "firstCharTime"
        assert list(record.keys())[-7] == "slowCharTotalTime"
        assert list(record.keys())[-8] == "slowCharCount"
        assert list(record.keys())[-9] == "slowestCharTime"
        slice_stats = build_slice_stats(ctx)
        # 分片快照取未取整原值：平均连错 1.7 直通；avg_wrong_streak 在
        # avg_correct_streak 之后、slowChars 之前（见 ADR-407 键顺序），
        # 分片快照末键为 slowChars，avg_wrong_streak 为其前一位、
        # avg_correct_streak 为其前两位、longest_wrong_streak 为其前三位、
        # longest_correct_streak 为其前四位、fastest_char_time 为其前五位。
        assert slice_stats["avg_wrong_streak"] == 1.7
        assert slice_stats["avg_correct_streak"] == 23.8
        assert slice_stats["longest_wrong_streak"] == 2
        assert slice_stats["longest_correct_streak"] == 38
        assert list(slice_stats.keys()).index("avg_wrong_streak") > list(
            slice_stats.keys()
        ).index("avg_correct_streak")
        assert list(slice_stats.keys()).index("avg_wrong_streak") < list(
            slice_stats.keys()
        ).index("slowChars")
        assert list(slice_stats.keys())[-2] == "avg_wrong_streak"
        assert list(slice_stats.keys())[-3] == "avg_correct_streak"
        assert list(slice_stats.keys())[-4] == "longest_wrong_streak"
        assert list(slice_stats.keys())[-5] == "longest_correct_streak"
        assert list(slice_stats.keys())[-6] == "fastest_char_time"
        # 标顶次数本身不进分片快照（biaoDingCount 的 slice_key 为 None，
        # 见 ADR-367），只有标顶率进分片快照。
        assert "biao_ding_count" not in slice_stats
        # 7 / 100 × 100 的浮点结果为 7.000000000000001（见 ADR-386 同款
        # 写法），分片快照取未取整原值，故此处用 approx 断言。
        assert slice_stats["backspace_rate"] == pytest.approx(7.0)
        assert slice_stats["correction_rate"] == 5.0
        assert slice_stats["peakKeyStroke"] == 6.2
        assert slice_stats["peakCodeLength"] == 1.8
        assert slice_stats["peakSpeed"] == 70.0
        assert "avgAvgWrongStreak" not in slice_stats
        assert "peakAvgWrongStreak" not in slice_stats
        assert "avgAvgCorrectStreak" not in slice_stats
        assert "peakAvgCorrectStreak" not in slice_stats
        assert "avgLongestWrongStreak" not in slice_stats
        assert "peakLongestWrongStreak" not in slice_stats
        assert "avgLongestCorrectStreak" not in slice_stats
        assert "peakLongestCorrectStreak" not in slice_stats
        assert slice_stats["char_count"] == 100
        assert slice_stats["wrong_char_count"] == 5
        assert slice_stats["backspace_count"] == 7
        # 未打字场记 0.0（合法值，不是哨兵，见 ADR-407）：空字场无击键，
        # avg_wrong_streak 保持默认 0.0。
        empty_ctx = MetricContext(
            stat=SessionStat(time=60.0, char_count=0), peaks=PeakValues()
        )
        assert SessionStat(time=60.0, char_count=0).avg_wrong_streak == 0.0
        assert build_history_record(empty_ctx)["avgWrongStreak"] == 0.0
        assert build_slice_stats(empty_ctx)["avg_wrong_streak"] == 0.0
        # 无回退路径：数据已在事件流内，未走捕获即无此值，不存在第二来源
        # （与 ADR-397 的最快字耗时需回退路径不同，见 ADR-407）；未开始
        # 未提交的服务记录平均连错为 0.0（合法值，不是哨兵），最长连对亦为 0。
        service = TypingService()
        service_record = service.get_history_record()
        assert service_record["avgWrongStreak"] == 0.0
        assert service_record["longestCorrectStreak"] == 0


class TestAvgWrongStreakMeasuredInEvents:
    def test_service_folds_avg_from_text_committed_events(self) -> None:
        # 真实提交流（QML onTextChanged 每次传全文，grow 为增量）：三字
        # 全对平均连错 0.0；第 4 字打错，当前连续错误 1、平均连错 1.0；
        # 续打 2 字全对，错误段为 1，平均连错仍 1.0；计量发生在事件流内
        # （TextCommitted 事件折叠，无新增事件类型），回放等价逐项比对覆
        # 盖该字段；get_history_record 落库 avgWrongStreak 1.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        assert service.state.score_data.avg_wrong_streak == 0.0
        assert service.state.current_wrong_streak == 0
        assert service.state.closed_wrong_streak_chars == 0
        assert service.state.closed_wrong_streak_runs == 0
        service.handle_committed_text("测试打错", 1)
        assert service.state.score_data.avg_wrong_streak == 1.0
        assert service.state.current_wrong_streak == 1
        assert service.state.closed_wrong_streak_chars == 0
        assert service.state.closed_wrong_streak_runs == 0
        service.handle_committed_text("测试打错文本", 2)
        assert service.state.score_data.avg_wrong_streak == 1.0
        assert service.state.current_wrong_streak == 0
        assert service.state.closed_wrong_streak_chars == 1
        assert service.state.closed_wrong_streak_runs == 1
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgWrongStreak"] == 1.0

    def test_correct_char_breaks_streak_and_avg_recomputes(self) -> None:
        # 5 字全对后连错 2 字（平均连错 2.0、当前连续错误 2），再对 1
        # 字（错误段为 2，平均连错仍 2.0、最长连错仍 2）；平均连错无
        # “历史最大值不回退”语义——它是当前已打文本的函数，见 ADR-407；
        # 回放等价。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.avg_wrong_streak == 0.0
        assert service.state.current_wrong_streak == 0
        service.handle_committed_text("测试打字文错错", 2)
        assert service.state.score_data.avg_wrong_streak == 2.0
        assert service.state.current_wrong_streak == 2
        assert service.state.closed_wrong_streak_chars == 0
        assert service.state.closed_wrong_streak_runs == 0
        service.handle_committed_text("测试打字文错错容", 1)
        assert service.state.score_data.avg_wrong_streak == 2.0
        assert service.state.current_wrong_streak == 0
        assert service.state.closed_wrong_streak_chars == 2
        assert service.state.closed_wrong_streak_runs == 1
        assert service.state.score_data.longest_wrong_streak == 2
        assert service.verify_replay() is True

    def test_pure_append_increments_avg(self) -> None:
        # 纯追加路径（只传新增子串，begin_pos == 提交前字数）：5 字全对后
        # 只提交两个错字，逐字增量维护——当前连续错误 1 再 2、平均连错
        # 2.0；再只提交一个正确字，错误段闭合（累计 2 字、1 段）、平均连
        # 错仍 2.0；回放等价，落库 avgWrongStreak 2.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.avg_wrong_streak == 0.0
        service.handle_committed_text("错错", 2)
        assert service.state.score_data.avg_wrong_streak == 2.0
        assert service.state.current_wrong_streak == 2
        assert service.state.closed_wrong_streak_chars == 0
        assert service.state.closed_wrong_streak_runs == 0
        assert service.state.score_data.longest_wrong_streak == 2
        service.handle_committed_text("容", 1)
        assert service.state.score_data.avg_wrong_streak == 2.0
        assert service.state.current_wrong_streak == 0
        assert service.state.closed_wrong_streak_chars == 2
        assert service.state.closed_wrong_streak_runs == 1
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgWrongStreak"] == 2.0

    def test_delete_and_overwrite_recompute_avg(self) -> None:
        # 删除与覆盖路径全量重算：7 字（对对对错对对对，错误段 1，平均
        # 连错 1.0）删 2 字剩“测试打错文”（错误段 1，平均连错 1.0、
        # 最长连错仍 1）；再删 1 字剩“测试打错”（错误段 1 在末尾，平均连
        # 错 1.0、当前连续错误 1）；覆盖改对第 4 字（“测试打字文内”，第
        # 6 字仍错），错误段 1，平均连错 1.0、最长连对升为 5；回放等价，
        # 落库 avgWrongStreak 1.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        service.handle_committed_text("测试打错", 1)
        service.handle_committed_text("测试打错文本内", 3)
        assert service.state.score_data.avg_wrong_streak == 1.0
        assert service.state.score_data.longest_wrong_streak == 1
        service.handle_committed_text("测试打错文", -2)
        assert service.state.score_data.avg_wrong_streak == 1.0
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.state.score_data.char_count == 5
        service.handle_committed_text("测试打错", -1)
        assert service.state.score_data.avg_wrong_streak == 1.0
        assert service.state.current_wrong_streak == 1
        assert service.state.score_data.char_count == 4
        service.handle_committed_text("测试打字文内", 2)
        assert service.state.score_data.avg_wrong_streak == 1.0
        assert service.state.score_data.longest_correct_streak == 5
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgWrongStreak"] == 1.0

    def test_avg_changes_via_overwrite_recompute(self) -> None:
        # 全量重算路径能改变平均连错：5 字全对（平均连错 0.0），删 2 字
        # 回到 3 字全对（平均连错 0.0）；覆盖重打为“测错打错文”（对错对
        # 错对，错误段 1、1），重算后平均连错升为 1.0、最长连错 1；回放
        # 等价，落库 avgWrongStreak 1.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        assert service.state.score_data.avg_wrong_streak == 0.0
        service.handle_committed_text("测试打", -2)
        assert service.state.score_data.avg_wrong_streak == 0.0
        assert service.state.score_data.char_count == 3
        service.handle_committed_text("测错打错文", 2)
        assert service.state.score_data.avg_wrong_streak == 1.0
        assert service.state.current_wrong_streak == 0
        assert service.state.score_data.longest_wrong_streak == 1
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgWrongStreak"] == 1.0

    def test_all_correct_session_avg_is_zero(self) -> None:
        # 全对场：无错误段，平均连错 0.0（合法值，不是哨兵，见 ADR-407）；
        # 最长连错 0、最长连对 3；回放等价，落库 avgWrongStreak 0.0。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        assert service.state.score_data.avg_wrong_streak == 0.0
        assert service.state.score_data.longest_wrong_streak == 0
        assert service.state.score_data.longest_correct_streak == 3
        assert service.verify_replay() is True
        record = service.get_history_record()
        assert record["avgWrongStreak"] == 0.0

    def test_clear_and_reload_remeasures_avg(self) -> None:
        # 首局平均连错 2.0；clear + 重载文本，第二局平均连错 3.0——
        # SessionCleared 与 TotalCharsSet 均归零，重新计量，见 ADR-407。
        service = TypingService()
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打", 3)
        service.handle_committed_text("测试打错错", 2)
        assert service.state.score_data.avg_wrong_streak == 2.0
        service.clear()
        assert service.state.score_data.avg_wrong_streak == 0.0
        assert service.state.closed_wrong_streak_chars == 0
        assert service.state.closed_wrong_streak_runs == 0
        service.set_total_chars(10)
        service.set_plain_doc("测试打字文本内容")
        service.handle_committed_text("测试打字文", 5)
        service.handle_committed_text("测试打字文错错错", 3)
        assert service.state.score_data.avg_wrong_streak == 3.0
        assert service.verify_replay() is True

    def test_hundred_char_sessions_differ_only_in_avg(self) -> None:
        # 百字鉴别例（见 ADR-407）：两场各 100 字、错字同为 5、最长连对
        # 同为 38、最长连错同为 2、平均连对同为 23.8，A 场连错段 2、2、1
        # （平均连错 1.7），B 场连错段 2、1、1、1（平均连错 1.2）；
        # 事件流折叠直接算出该值，不必由既有 33 列反推。
        doc = "测" * 100
        service_a = TypingService()
        service_a.set_total_chars(100)
        service_a.set_plain_doc(doc)
        service_a.handle_committed_text(_with_errors(100, (38, 39, 59, 60, 80)), 100)
        assert service_a.state.score_data.char_count == 100
        assert service_a.state.score_data.wrong_char_count == 5
        assert service_a.state.score_data.longest_correct_streak == 38
        assert service_a.state.score_data.longest_wrong_streak == 2
        assert service_a.state.score_data.avg_correct_streak == 23.8
        assert service_a.state.score_data.avg_wrong_streak == 1.7
        assert service_a.verify_replay() is True
        assert service_a.get_history_record()["avgWrongStreak"] == 1.7
        service_b = TypingService()
        service_b.set_total_chars(100)
        service_b.set_plain_doc(doc)
        service_b.handle_committed_text(_with_errors(100, (0, 1, 40, 60, 80)), 100)
        assert service_b.state.score_data.char_count == 100
        assert service_b.state.score_data.wrong_char_count == 5
        assert service_b.state.score_data.longest_correct_streak == 38
        assert service_b.state.score_data.longest_wrong_streak == 2
        assert service_b.state.score_data.avg_correct_streak == 23.8
        assert service_b.state.score_data.avg_wrong_streak == 1.2
        assert service_b.verify_replay() is True
        assert service_b.get_history_record()["avgWrongStreak"] == 1.2


class TestRecentResultsAvgWrongStreakColumnGate:
    def test_thirty_four_headers_in_order_with_avg_wrong_streak_last(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "id: hAvgWrongStreak" in code
        assert 'text: qsTr("平均连错")' in code
        # 既有三十三列顺序不动，平均连错列在平均连对之后、表头末位。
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
            < code.index("id: hFastestCharTime\n")
            < code.index("id: hLongestCorrectStreak\n")
            < code.index("id: hLongestWrongStreak\n")
            < code.index("id: hAvgCorrectStreak\n")
            < code.index("id: hAvgWrongStreak\n")
        )

    def test_avg_wrong_streak_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbr = code[code.index("id: hAvgWrongStreak\n") :]
        assert "Layout.preferredWidth: 70" in hbr[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbr[:400]

    def test_avg_wrong_streak_format_one_decimal_chars_and_fallback(
        self,
    ) -> None:
        code = _read(RECENT)
        assert "function _formatAvgWrongStreak(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "var v = Number(value);" in code
        assert 'if (isNaN(v) || v < 0) return "-";' in code
        assert 'return v.toFixed(1) + qsTr("字");' in code
        fn = code[code.index("function _formatAvgWrongStreak(value)") :]
        fn = fn[: fn.index("}")]
        assert "value <= 0" not in fn
        assert "toFixed(1)" in fn

    def test_delegate_cell_reads_row_avg_wrong_streak_at_row_end(
        self,
    ) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatAvgWrongStreak(rowData.avgWrongStreak) : "-"'
            in code
        )
        # 行末单元格：平均连对单元格仍在平均连错单元格之前。
        assert code.index(
            "_formatAvgCorrectStreak(rowData.avgCorrectStreak)"
        ) < code.index("_formatAvgWrongStreak(rowData.avgWrongStreak)")

    def test_header_comment_lists_thirty_four_columns(self) -> None:
        code = _read(RECENT)
        assert (
            "表头行（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / "
            "峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对 / 平均连错）"
        ) in code

    def test_format_function_defined_once_and_called_once(self) -> None:
        code = _read(RECENT)
        assert code.count("function _formatAvgWrongStreak(value)") == 1
        # 定义一处 + 行末单元格调用一处，共两处；不在他处复用。
        assert code.count("_formatAvgWrongStreak(") == 2

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatKeyStroke(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code
        assert "function _formatAccuracyValue(value)" in code
        assert "function _formatEffectiveSpeed(value)" in code
        assert "function _formatPenalizedCharCount(count)" in code
        assert "function _formatCorrectionRate(value)" in code
        assert "function _formatBackspaceRate(value)" in code
        assert "function _formatBiaoDingRate(value)" in code
        assert "function _formatSlowestCharTime(value)" in code
        assert "function _formatSlowCharCount(count)" in code
        assert "function _formatSlowCharTotalTime(value)" in code
        assert "function _formatFirstCharTime(value)" in code
        assert "function _formatFastestCharTime(value)" in code
        assert "function _formatLongestWrongStreak(count)" in code
        assert "function _formatLongestCorrectStreak(count)" in code
        assert "function _formatAvgCorrectStreak(value)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 最慢字耗时列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code

    def test_column_comment_names_phase130_part1(self) -> None:
        code = _read(RECENT)
        # 列段落注释与格式化函数注释各提一次 Phase 130-part1，共两处；
        # 平均连错列的 ADR 归属见 ADR-407 与 ARCHITECTURE.md，不在 QML 注释里重复编号。
        assert code.count("Phase 130-part1") == 2
        assert "平均连错列（Phase 130-part1）" in code
        assert "单场平均连错显示（Phase 130-part1）" in code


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
        # 与平均连错不同，见 ADR-273），均不是本轮新增——本收口只断言该两摘要项
        # 与峰值组合项原样不动，不给成绩文本加独立的单场平均连错列；成绩文本
        # 已有“标顶”摘要项（key="biao_ding"，值取 score_data.biao_ding_count，
        # 计标顶次数非平均连错，见 ADR-367），亦不是本轮新增——本收口只断言其
        # 原样不动；逐周期平均正确率 avgAccuracy 与逐周期峰值正确率 peakAccuracy
        # 亦不进成绩文本。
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
        assert 'key="backspaces",' in code
        assert 'label="退格",' in code
        assert 'value=getattr(score_data, "backspace_count", 0),' in code
        assert 'key="biao_ding",' in code
        assert 'label="标顶",' in code
        assert 'value=getattr(score_data, "biao_ding_count", 0),' in code
        # 全文件仅一处 camelCase keyStroke（即上述“击键”摘要项的值），
        # 无新增的击键可选项。
        assert code.count("keyStroke") == 1
        assert "avgKeyStroke" not in code
        assert "平均击键" not in code
        assert "keyStrokeCount" not in code
        assert "avgKeyStrokeCount" not in code
        assert "totalKeyStrokeCount" not in code
        # 最慢字耗时不进成绩文本：无独立的单场 slowestCharTime 字段与
        # “最慢字耗时”可选项；标顶率亦不进成绩文本（见 ADR-388）；退格率亦不进成绩文本（见 ADR-386）；回改率亦不进成绩文本（见 ADR-384）；有效字数亦不进成绩文本（见 ADR-382）；字准亦
        # 不进成绩文本（"accuracy" 带引号的精确形式；key_accuracy /
        # keyAccuracy 是既有的键准摘要项，计击键非计字符，不与字准混淆）。
        assert "slowestCharTime" not in code
        assert "slowest_char_time" not in code
        assert "最慢字耗时" not in code
        assert "avgSlowestCharTime" not in code
        assert "peakSlowestCharTime" not in code
        assert "slowCharCount" not in code
        assert "slow_char_count" not in code
        assert "慢字个数" not in code
        assert "avgSlowCharCount" not in code
        assert "peakSlowCharCount" not in code
        assert "slowCharTotalTime" not in code
        assert "slow_char_total_time" not in code
        assert "慢字总耗时" not in code
        assert "avgSlowCharTotalTime" not in code
        assert "peakSlowCharTotalTime" not in code
        assert "firstCharTime" not in code
        assert "first_char_time" not in code
        assert "首字耗时" not in code
        assert "avgFirstCharTime" not in code
        assert "peakFirstCharTime" not in code
        assert "fastestCharTime" not in code
        assert "fastest_char_time" not in code
        assert "最快字耗时" not in code
        assert "avgFastestCharTime" not in code
        assert "peakFastestCharTime" not in code
        assert "longestCorrectStreak" not in code
        assert "longest_correct_streak" not in code
        assert "最长连对" not in code
        assert "avgLongestCorrectStreak" not in code
        assert "peakLongestCorrectStreak" not in code
        assert "longestWrongStreak" not in code
        assert "longest_wrong_streak" not in code
        assert "最长连错" not in code
        assert "avgLongestWrongStreak" not in code
        assert "peakLongestWrongStreak" not in code
        assert "avgCorrectStreak" not in code
        assert "avg_correct_streak" not in code
        assert "平均连对" not in code
        assert "avgAvgCorrectStreak" not in code
        assert "peakAvgCorrectStreak" not in code
        assert "avgWrongStreak" not in code
        assert "avg_wrong_streak" not in code
        assert "平均连错" not in code
        assert "avgAvgWrongStreak" not in code
        assert "peakAvgWrongStreak" not in code
        assert "biaoDingRate" not in code
        assert "biao_ding_rate" not in code
        assert "标顶率" not in code
        assert "avgBiaoDingRate" not in code
        assert "peakBiaoDingRate" not in code
        assert "backspaceRate" not in code
        assert "backspace_rate" not in code
        assert "退格率" not in code
        assert "avgBackspaceRate" not in code
        assert "peakBackspaceRate" not in code
        assert "correctionRate" not in code
        assert "correction_rate" not in code
        assert "回改率" not in code
        assert "avgCorrectionRate" not in code
        assert "peakCorrectionRate" not in code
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

    def test_trend_chart_forty_six_metrics_unchanged(self) -> None:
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
        # 最近成绩表，设置页按日趋势一行不动，最慢字耗时与逐周期平均 /
        # 峰值正确率不进该载体（char_daily_report.py 自有的
        # slowest_by_avg_ms 是按日单字榜单口径，与单场 slowestCharTime
        # 无关，不在本断言之列）。
        assert "slowestCharTime" not in _read(DAILY_REPORT)
        assert "slowest_char_time" not in _read(DAILY_REPORT)
        assert "avgSlowestCharTime" not in _read(DAILY_REPORT)
        assert "peakSlowestCharTime" not in _read(DAILY_REPORT)
        assert "slowCharCount" not in _read(DAILY_REPORT)
        assert "slow_char_count" not in _read(DAILY_REPORT)
        assert "avgSlowCharCount" not in _read(DAILY_REPORT)
        assert "peakSlowCharCount" not in _read(DAILY_REPORT)
        assert "slowCharTotalTime" not in _read(DAILY_REPORT)
        assert "slow_char_total_time" not in _read(DAILY_REPORT)
        assert "avgSlowCharTotalTime" not in _read(DAILY_REPORT)
        assert "peakSlowCharTotalTime" not in _read(DAILY_REPORT)
        assert "firstCharTime" not in _read(DAILY_REPORT)
        assert "first_char_time" not in _read(DAILY_REPORT)
        assert "avgFirstCharTime" not in _read(DAILY_REPORT)
        assert "peakFirstCharTime" not in _read(DAILY_REPORT)
        assert "fastestCharTime" not in _read(DAILY_REPORT)
        assert "fastest_char_time" not in _read(DAILY_REPORT)
        assert "avgFastestCharTime" not in _read(DAILY_REPORT)
        assert "peakFastestCharTime" not in _read(DAILY_REPORT)
        assert "longestCorrectStreak" not in _read(DAILY_REPORT)
        assert "longest_correct_streak" not in _read(DAILY_REPORT)
        assert "avgLongestCorrectStreak" not in _read(DAILY_REPORT)
        assert "peakLongestCorrectStreak" not in _read(DAILY_REPORT)
        assert "longestWrongStreak" not in _read(DAILY_REPORT)
        assert "longest_wrong_streak" not in _read(DAILY_REPORT)
        assert "avgLongestWrongStreak" not in _read(DAILY_REPORT)
        assert "peakLongestWrongStreak" not in _read(DAILY_REPORT)
        assert "avgCorrectStreak" not in _read(DAILY_REPORT)
        assert "avg_correct_streak" not in _read(DAILY_REPORT)
        assert "avgAvgCorrectStreak" not in _read(DAILY_REPORT)
        assert "peakAvgCorrectStreak" not in _read(DAILY_REPORT)
        assert "avgWrongStreak" not in _read(DAILY_REPORT)
        assert "avg_wrong_streak" not in _read(DAILY_REPORT)
        assert "avgAvgWrongStreak" not in _read(DAILY_REPORT)
        assert "peakAvgWrongStreak" not in _read(DAILY_REPORT)
        assert "biaoDingRate" not in _read(DAILY_REPORT)
        assert "biao_ding_rate" not in _read(DAILY_REPORT)
        assert "avgBiaoDingRate" not in _read(DAILY_REPORT)
        assert "peakBiaoDingRate" not in _read(DAILY_REPORT)
        assert "backspaceRate" not in _read(DAILY_REPORT)
        assert "backspace_rate" not in _read(DAILY_REPORT)
        assert "avgBackspaceRate" not in _read(DAILY_REPORT)
        assert "peakBackspaceRate" not in _read(DAILY_REPORT)
        assert "correctionRate" not in _read(DAILY_REPORT)
        assert "correction_rate" not in _read(DAILY_REPORT)
        assert "avgCorrectionRate" not in _read(DAILY_REPORT)
        assert "peakCorrectionRate" not in _read(DAILY_REPORT)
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
