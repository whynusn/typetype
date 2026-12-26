"""薄弱字卡片总耗时展示（Phase 46-part1，见 ADR-239）。

缺口：Phase 45 起 CharStat.to_dict() 已下发 totalMs，Worker →
Adapter → Bridge → 页面模型原样透传，但薄弱字单字卡片
WeakCharsCharCard 从未展示它——同均速不同总投入的两字在卡片上
仍只看得到相同的平均耗时，无法从卡片本身读出单字总投入。
本轮只补展示，不改后端：卡片新增 totalMs 属性，显示在第二行
错误率之后、lastSeen 之前；页面委托按 model.totalMs 供给。

不改：排序键与顺序（Worker 不排序，只透传 Service 顺序）、
卡片高度 72、字宽 48、错误率阈值（>20 严重、>10 注意）、
首行（已打次数 / 平均耗时）与进度条、EmptyState、重载逻辑；
后端生产代码零改动（Worker 载体 Phase 45 已含 totalMs）。
不联网、不启动 UI。
"""

import re
from pathlib import Path
from unittest.mock import MagicMock

from src.backend.models.entity.char_stat import CharStat
from src.backend.workers.weak_chars_query_worker import WeakCharsQueryWorker

REPO_ROOT = Path(__file__).resolve().parents[1]
CARD = REPO_ROOT / "src/qml/weakchars/WeakCharsCharCard.qml"
PAGE = REPO_ROOT / "src/qml/pages/WeakCharsPage.qml"
ADR = REPO_ROOT / "docs/decisions/239-phase46-weak-total-time.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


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


def test_worker_payload_carries_total_ms_and_preserves_order():
    # 同均速不同总投入：两字平均耗时同为 100.0ms，总投入一高一低。
    stats = [
        _stat("甲", 10, 5, 1000.0),
        _stat("乙", 5, 3, 500.0),
    ]
    service, worker = _worker_with(stats)
    payload = worker._query()
    service.get_weakest_chars.assert_called_once_with(10, "error_rate", None)
    assert [entry["ch"] for entry in payload] == ["甲", "乙"]
    assert [entry["avgMs"] for entry in payload] == [100.0, 100.0]
    assert [entry["totalMs"] for entry in payload] == [1000.0, 500.0]
    # 薄弱字载体与实体键集一致：恰九项，totalMs 紧跟 avgMs。
    assert list(payload[0].keys()) == [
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


def test_worker_total_ms_is_raw_value_not_avg_times_count():
    # 鉴别例（Phase 45 同款）：6 次 / 300.12ms，原值取整 300.1ms，
    # 不是 avgMs（取整 50.0ms）反推的 300.0ms。
    _, worker = _worker_with([_stat("丙", 6, 0, 300.12)])
    payload = worker._query()
    assert payload[0]["avgMs"] == 50.0
    assert payload[0]["totalMs"] == 300.1


def test_worker_empty_and_sort_passthrough():
    service, worker = _worker_with([], sort_mode="error_count")
    assert worker._query() == []
    service.get_weakest_chars.assert_called_once_with(10, "error_count", None)
    _, weighted = _worker_with([], sort_mode="weighted", weights={"error_rate": 0.6})
    weighted._query()
    weighted._char_stats_service.get_weakest_chars.assert_called_once_with(
        10, "weighted", {"error_rate": 0.6}
    )


def test_char_card_declares_total_ms_and_shows_it_in_second_row():
    code = _code(_read(CARD))
    assert "property real totalMs: 0" in code
    assert 'text: qsTr("总耗时 %1 ms").arg(totalMs || 0)' in code
    # 第二行位置：错误率之后、lastSeen 可见性之前，且在同一行布局内。
    assert code.index('qsTr("错误率: %1%")') < code.index('qsTr("总耗时 %1 ms")')
    assert code.index('qsTr("总耗时 %1 ms")') < code.index(
        "visible: lastSeen.length > 0"
    )


def test_char_card_keeps_layout_thresholds_and_first_row():
    code = _code(_read(CARD))
    assert "height: 72" in code
    assert "Layout.preferredWidth: 48" in code
    assert "errorRate > 20" in code
    assert "errorRate > 10" in code
    assert 'text: qsTr("已打 %1 次").arg(charCount)' in code
    assert 'text: qsTr("平均 %1 ms").arg(avgMs)' in code
    assert 'text: qsTr("错误率: %1%").arg(errorRate)' in code
    assert "value: errorRate" in code
    # 既有六属性原样保留，只新增 totalMs 一个属性。
    for prop in (
        "property string ch",
        "property int errorCharCount",
        "property int charCount",
        "property int avgMs",
        "property real errorRate",
        "property string lastSeen",
    ):
        assert prop in code


def test_page_wires_total_ms_and_keeps_orchestration_only():
    code = _code(_read(PAGE))
    assert "totalMs: model.totalMs" in code
    assert code.index("avgMs: model.avgMs") < code.index("totalMs: model.totalMs")
    assert code.index("totalMs: model.totalMs") < code.index(
        "errorRate: model.errorRate"
    )
    for forbidden in (
        "InfoBadge",
        "ProgressBar",
        "Frame {",
        "已打 %1 次",
        "总耗时 %1 ms",
    ):
        assert forbidden not in code, f"page must not hold {forbidden}"


def test_adr_239_exists_and_names_scope():
    text = _read(ADR)
    assert "薄弱字" in text
    assert "totalMs" in text
    assert "52dazi" in text
