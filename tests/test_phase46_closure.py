"""Phase 46 完成宣告收口门禁（见 ADR-240）。

审计 Phase 46 的既定范围是否全部落地：part1（ADR-239：薄弱字
卡片总耗时展示——Phase 45 起 Worker 载体已含 totalMs，Adapter /
Bridge / 页面模型原样透传，本轮只补展示：卡片新增 totalMs 属性，
第二行错误率之后显示“总耗时 %1 ms”（缺失以 0 兜底），页面委托
补 model.totalMs 接线，后端生产代码零改动；卡片高 72、字宽 48、
错误率阈值、首行与进度条、排序与权重、练习材料生成均不动；
页面注释合并一行后仍为 100 行预算内）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 46 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 46 的 ADR 是连续的——239（part1），本收口为 240。
"""

import re
from pathlib import Path
from unittest.mock import MagicMock

from src.backend.models.entity.char_stat import CharStat
from src.backend.workers.weak_chars_query_worker import WeakCharsQueryWorker

REPO_ROOT = Path(__file__).resolve().parents[1]
CARD = REPO_ROOT / "src/qml/weakchars/WeakCharsCharCard.qml"
PAGE = REPO_ROOT / "src/qml/pages/WeakCharsPage.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase46_part1_weak_total_time.py"

CARD_KEYS = [
    "ch",
    "charCount",
    "errorCharCount",
    "errorRate",
    "avgMs",
    "totalMs",
    "minMs",
    "maxMs",
    "lastSeen",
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


def _stat(ch, count, errors, total_ms):
    return CharStat(
        char=ch,
        char_count=count,
        error_char_count=errors,
        total_ms=float(total_ms),
        min_ms=100.0,
        max_ms=900.0,
        last_seen="2026-10-31 20:00:00",
    )


def _worker_with(stats, sort_mode="error_rate", weights=None):
    service = MagicMock()
    service.get_weakest_chars.return_value = stats
    worker = WeakCharsQueryWorker(service, n=10, sort_mode=sort_mode, weights=weights)
    return service, worker


class TestPhase46Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(239)
        assert "薄弱字" in part1
        assert "totalMs" in part1
        closure = _read_adr(240)
        assert "完成" in closure
        assert "薄弱字" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 46-part1 测试文件必须仍在"


class TestWorkerTotalMsInvariants:
    def test_same_avg_different_total_is_visible_on_card_payload(self):
        # 两字均速同为 100.0ms，但总投入 1000ms 对 500ms：
        # 此前卡片只有平均耗时，两字同高；现 totalMs 把差异读出。
        stats = [_stat("甲", 10, 5, 1000.0), _stat("乙", 5, 3, 500.0)]
        _, worker = _worker_with(stats)
        payload = worker._query()
        assert [entry["ch"] for entry in payload] == ["甲", "乙"]
        assert [entry["avgMs"] for entry in payload] == [100.0, 100.0]
        assert [entry["totalMs"] for entry in payload] == [1000.0, 500.0]
        assert list(payload[0].keys()) == CARD_KEYS

    def test_worker_total_ms_is_raw_value_not_avg_times_count(self):
        # 鉴别例（Phase 45 同款）：6 次 / 300.12ms，原值取整 300.1ms，
        # 不是 avgMs（取整 50.0ms）反推的 300.0ms。
        _, worker = _worker_with([_stat("丙", 6, 0, 300.12)])
        payload = worker._query()
        assert payload[0]["avgMs"] == 50.0
        assert payload[0]["totalMs"] == 300.1

    def test_worker_empty_and_sort_passthrough(self):
        service, worker = _worker_with([], sort_mode="error_count")
        assert worker._query() == []
        service.get_weakest_chars.assert_called_once_with(10, "error_count", None)
        _, weighted = _worker_with(
            [], sort_mode="weighted", weights={"error_rate": 0.6}
        )
        weighted._query()
        weighted._char_stats_service.get_weakest_chars.assert_called_once_with(
            10, "weighted", {"error_rate": 0.6}
        )


class TestCardSurface:
    def test_card_declares_exactly_seven_properties(self):
        code = _code(_read(CARD))
        props = re.findall(r"property \w+ (\w+):", code)
        assert props == [
            "ch",
            "errorCharCount",
            "charCount",
            "avgMs",
            "totalMs",
            "errorRate",
            "lastSeen",
        ]
        assert "property real totalMs: 0" in code
        assert code.index("property int avgMs") < code.index("property real totalMs")

    def test_card_shows_total_ms_in_second_row_after_error_rate(self):
        code = _code(_read(CARD))
        assert 'text: qsTr("总耗时 %1 ms").arg(totalMs || 0)' in code
        assert code.index('qsTr("错误率: %1%")') < code.index('qsTr("总耗时 %1 ms")')
        assert code.index('qsTr("总耗时 %1 ms")') < code.index(
            "visible: lastSeen.length > 0"
        )

    def test_card_keeps_layout_thresholds_and_first_row(self):
        code = _code(_read(CARD))
        assert "height: 72" in code
        assert "Layout.preferredWidth: 48" in code
        assert "errorRate > 20" in code
        assert "errorRate > 10" in code
        assert 'text: qsTr("已打 %1 次").arg(charCount)' in code
        assert 'text: qsTr("平均 %1 ms").arg(avgMs)' in code
        assert "value: errorRate" in code


class TestPageSurface:
    def test_page_wires_total_ms_and_keeps_line_budget(self):
        raw = _read(PAGE)
        # ADR-725：onWeakestCharsLoaded 整表校验（校验后才 clear/append）
        # 使页面由 100 行增至 133 行，行预算按新现状更新。
        assert len(raw.splitlines()) == 133, "ADR-725 整表校验后页面为 133 行"
        code = _code(raw)
        assert "totalMs: model.totalMs" in code
        assert code.index("avgMs: model.avgMs") < code.index("totalMs: model.totalMs")
        assert code.index("totalMs: model.totalMs") < code.index(
            "errorRate: model.errorRate"
        )

    def test_page_holds_orchestration_only(self):
        code = _code(_read(PAGE))
        for forbidden in (
            "InfoBadge",
            "ProgressBar",
            "Frame {",
            "已打 %1 次",
            "总耗时 %1 ms",
        ):
            assert forbidden not in code, f"page must not hold {forbidden}"

    def test_page_model_loading_and_practice_wiring_unchanged(self):
        code = _code(_read(PAGE))
        assert "function onWeakestCharsLoaded(data)" in code
        assert "weakCharsModel.clear()" in code
        assert "weakCharsModel.append(data[i])" in code
        assert "WeakPracticeGenerator" in code
        assert "function onWeakPracticeGenerated(data)" in code
        assert 'qsTr("暂无薄弱字记录")' in code
