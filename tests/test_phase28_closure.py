"""Phase 28 完成宣告收口门禁（见 ADR-203）。

审计 Phase 28 的既定范围是否全部落地：Phase 28 只有 part1
（ADR-201：纯领域 build_daily_range_comparison + Service
daily_range_comparison + CLI daily-range-comparison）与 part2
（ADR-202：Adapter 查看 / 导出 + Bridge 四路信号与三槽 +
设置页区间对比卡与卡片外文本明细展示区，有意不画柱状图）
与本收口 part3。本轮不新增任何统计口径、载体格式、合并
语义与界面组件：收口门禁把 part1 + part2 的不变量锁死为
自动化测试——领域 + Service + CLI + QML 四路同口径、总量差
为 compare − base、变化榜只收两区间均达标且错误率有变化
的字、单侧字不进榜、区间外行不计入、重叠区间合法、导出时
重新聚合（不是上次查看的缓存）、导出失败不清空已展示对比、
导出只读不写库不记账不记回执、无日仓退化为空对比仍查看与
导出成功、非法区间与写盘失败零写盘且不发 exported、CLI
stdout 与 --out 文件同口径、设置页“区间榜单卡 → 区间对比卡
（查看 + 导出同卡）”顺序与接线完整。多设备水位同步与
52dazi 官方格式一律不动；不联网、不启动 UI。

编号说明：Phase 28 的 ADR 是连续的——201（part1）、
202（part2），本收口为 203。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
SERVICE = REPO_ROOT / "src/backend/domain/services/char_stats_service.py"
PART1 = REPO_ROOT / "tests" / "test_phase28_part1_daily_range_comparison.py"
PART2 = REPO_ROOT / "tests" / "test_phase28_part2_daily_range_comparison_qml_entry.py"
PHASE27_CLOSURE = REPO_ROOT / "tests" / "test_phase27_closure.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_28c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_28c"] = cli
_spec.loader.exec_module(cli)


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 1,
    total_ms: float = 2500.0,
    min_ms: float = 200.0,
    max_ms: float = 300.0,
) -> DailyCharStat:
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=min_ms,
        max_ms=max_ms,
    )


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _rows(service: CharStatsService, start: str, end: str) -> list[tuple]:
    assert service._daily_repo is not None
    return [
        (s.day, s.char, s.char_count)
        for s in service._daily_repo.get_daily_range(start, end)
    ]


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyRangeComparisonLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyRangeComparisonFailed.connect(captured["failed"].append)
    adapter.charStatsDailyRangeComparisonExported.connect(captured["exported"].append)
    adapter.charStatsDailyRangeComparisonExportFailed.connect(
        captured["export_failed"].append
    )
    return captured


def _function_body(text: str, name: str) -> str:
    start = text.index(f"function {name}")
    rest = text[start:]
    nxt = rest.find("\n        function ", 1)
    return rest if nxt == -1 else rest[:nxt]


_SEED = [
    _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
    _row("2026-10-01", "我", count=10, errors=0, total_ms=1000.0),
    _row("2026-10-01", "他", count=10, errors=2, total_ms=2000.0),
    _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
    _row("2026-10-02", "我", count=10, errors=3, total_ms=1500.0),
    _row("2026-10-05", "你", count=99, errors=9, total_ms=9000.0),
]


class TestPhase28Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 28-part1" in _read_adr(201)
        assert "Phase 28-part2" in _read_adr(202)
        closure = _read_adr(203)
        assert "Phase 28-part3" in closure
        # 收口 ADR 明确多设备水位同步与 52dazi 官方格式仍为未做事项。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1.exists()
        assert PART2.exists()
        assert PHASE27_CLOSURE.exists()


class TestComparisonChainInvariants:
    def test_closed_interval_overlap_and_change_lists(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "s.db", _SEED)
        service = _service(tmp_path, "s.db")
        comparison = service.daily_range_comparison(
            "2026-10-01", "2026-10-02", "2026-10-02", "2026-10-03"
        )
        # 共享日 10-02 计入两侧（重叠合法）；区间外行 10-05 不计入。
        # 基准：50 次 / 11 错 / 22.0% / 170.0ms / 总耗时 8500.0ms；
        # 对比：20 次 / 4 错 / 20.0% / 175.0ms / 总耗时 3500.0ms；
        # 差值：去重 -1 字 / -30 次 / -7 错 / -2.0 百分点 /
        # +5.0ms / -5000.0ms（Phase 40-part1，见 ADR-227）。
        assert comparison["base"]["days_in_range"] == 2
        assert comparison["base"]["days_with_records"] == 2
        assert comparison["compare"]["days_in_range"] == 2
        assert comparison["compare"]["days_with_records"] == 1
        assert comparison["base"]["total_keystrokes"] == 50
        assert comparison["base"]["error_rate"] == 22.0
        assert comparison["compare"]["total_keystrokes"] == 20
        assert comparison["totals_delta"] == {
            "distinct_chars": -1,
            "total_keystrokes": -30,
            "total_errors": -7,
            "error_rate_pp": -2.0,
            "avg_ms": 5.0,
            "total_ms": -5000.0,
        }
        # “的”跨日聚合基准 30.0% → 对比 10.0% 进步；
        # “我”基准 15.0% → 对比 30.0% 退步；
        # 只在基准出现的“他”不进任何一榜，但仍计入基准 totals。
        assert [e["ch"] for e in comparison["most_improved"]] == ["的"]
        assert comparison["most_improved"][0]["deltaErrorRate"] == -20.0
        assert comparison["most_improved"][0]["baseErrorRate"] == 30.0
        assert comparison["most_improved"][0]["compareErrorRate"] == 10.0
        assert [e["ch"] for e in comparison["most_worsened"]] == ["我"]
        assert comparison["most_worsened"][0]["deltaErrorRate"] == 15.0
        assert comparison["base"]["distinct_chars"] == 3
        assert comparison["compare"]["distinct_chars"] == 2

    def test_export_file_equals_service_comparison_and_is_repeatable(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "s.db", _SEED)
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        # 导出文件即 Service 对比（与查看 / CLI 同口径），重复导出一致。
        assert json.loads(
            out.read_text(encoding="utf-8")
        ) == service.daily_range_comparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        first = out.read_text(encoding="utf-8")
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert out.read_text(encoding="utf-8") == first
        assert len(captured["exported"]) == 2
        # 只读：库内行数内容不变。
        assert sorted(_rows(service, "2026-10-01", "2026-10-05")) == sorted(
            [
                ("2026-10-01", "的", 10),
                ("2026-10-01", "我", 10),
                ("2026-10-01", "他", 10),
                ("2026-10-02", "的", 10),
                ("2026-10-02", "我", 10),
                ("2026-10-05", "你", 99),
            ]
        )

    def test_export_recomputes_pending_session_rows(self, tmp_path: Path) -> None:
        from datetime import datetime, timedelta

        today = datetime.now().strftime("%Y-%m-%d")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "comparison.json"
        # 不先查看直接导出：导出必须先 flush 再聚合，含待落库行。
        adapter.exportDailyRangeComparison(yesterday, yesterday, today, today, str(out))
        assert captured["export_failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["compare"]["total_keystrokes"] == 1
        assert payload["totals_delta"]["total_keystrokes"] == 1

    def test_no_daily_repo_degrades_to_empty_comparison_export(
        self, tmp_path: Path
    ) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        # 无日仓不是失败：仍导出空对比。
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["base"]["total_keystrokes"] == 0
        assert payload["compare"]["total_keystrokes"] == 0
        assert payload["most_improved"] == []
        assert payload["most_worsened"] == []
        assert payload["base"]["days_in_range"] == 1
        assert payload["compare"]["days_in_range"] == 1

    def test_invalid_and_write_failure_write_nothing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-02", "2026-10-01", "2026-10-03", "2026-10-03", str(out)
        )
        adapter.exportDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            str(tmp_path),
        )
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 2
        assert not out.exists()


class TestCliComparisonClosure:
    def test_stdout_and_out_file_agree(self, tmp_path, capsys) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", _SEED)
        assert (
            cli._cmd_daily_range_comparison(
                argparse.Namespace(
                    base_start="2026-10-01",
                    base_end="2026-10-01",
                    compare_start="2026-10-02",
                    compare_end="2026-10-02",
                    db=db,
                    out=None,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        stdout_comparison = json.loads(capsys.readouterr().out)
        out = str(tmp_path / "comparison.json")
        assert (
            cli._cmd_daily_range_comparison(
                argparse.Namespace(
                    base_start="2026-10-01",
                    base_end="2026-10-01",
                    compare_start="2026-10-02",
                    compare_end="2026-10-02",
                    db=db,
                    out=out,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        # 设置页导出文件与 CLI --out 同口径：此处 CLI 两路一致即锁死口径源。
        assert json.loads(Path(out).read_text(encoding="utf-8")) == stdout_comparison


class TestQmlComparisonLoopWiring:
    def test_comparison_card_follows_ranking_card_with_view_and_export(
        self,
    ) -> None:
        text = SECTION.read_text(encoding="utf-8")
        ranking_pos = text.index('title: qsTr("区间单字榜单")')
        comparison_pos = text.index('title: qsTr("区间对比")')
        assert comparison_pos > ranking_pos
        # 查看与导出同卡、同基准 / 对比起止日期框、同榜单参数框。
        assert "查看区间对比" in text
        assert "导出区间对比" in text
        assert "dailyRangeComparisonBaseStartDayTextField" in text
        assert "dailyRangeComparisonBaseEndDayTextField" in text
        assert "dailyRangeComparisonCompareStartDayTextField" in text
        assert "dailyRangeComparisonCompareEndDayTextField" in text
        assert "dailyRangeComparisonTopNSpinBox" in text
        assert "dailyRangeComparisonMinCountSpinBox" in text
        assert "onCharStatsDailyRangeComparisonLoaded" in text
        assert "onCharStatsDailyRangeComparisonFailed" in text
        assert "onCharStatsDailyRangeComparisonExported" in text
        assert "onCharStatsDailyRangeComparisonExportFailed" in text
        # 对比卡只读：不写库、不记账、不记回执，且与 CLI 同口径、先 flush。
        assert "只读" in text
        assert "daily-range-comparison" in text
        assert "flush" in text
        assert "不写库" in text
        assert "不记账" in text
        assert "不记回执" in text
        # 展示区在卡片外、共享 loaded 门控：基准行、对比行、总量差行、
        # 进步榜与退步榜文本明细，且不新增柱状图。
        display_pos = text.index("visible: dailyRangeComparisonLoaded")
        assert display_pos > comparison_pos
        assert "进步最大" in text
        assert "退步最多" in text
        assert "总量差" in text
        assert text.count("DailyRankingBarChart {") == 6

    def test_export_handlers_do_not_clear_displayed_comparison(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        exported = _function_body(text, "onCharStatsDailyRangeComparisonExported")
        failed = _function_body(text, "onCharStatsDailyRangeComparisonExportFailed")
        # 导出成功 / 失败只改状态行：不得清空已展示的对比与 loaded 标记。
        # 注意：查看失败处理器本来就会清空，这是查看语义，不是导出语义。
        for body in (exported, failed):
            assert "dailyRangeComparisonLoaded = false" not in body
            assert "dailyRangeComparisonBaseText = " not in body
            assert "dailyRangeComparisonCompareText = " not in body
            assert "dailyRangeComparisonDeltaText = " not in body
            assert "dailyRangeComparisonImprovedText = " not in body
            assert "dailyRangeComparisonWorsenedText = " not in body

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyRangeComparisonLoaded",
            "charStatsDailyRangeComparisonFailed",
            "charStatsDailyRangeComparisonExported",
            "charStatsDailyRangeComparisonExportFailed",
            "loadCharStatsDailyRangeComparison",
            "exportCharStatsDailyRangeComparison",
            "exportCharStatsDailyRangeComparisonTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyRangeComparisonLoaded",
            "charStatsDailyRangeComparisonFailed",
            "charStatsDailyRangeComparisonExported",
            "charStatsDailyRangeComparisonExportFailed",
            "loadDailyRangeComparison",
            "exportDailyRangeComparison",
        ):
            assert name in adapter, name
        assert "char-stats-daily-range-comparison.json" in bridge
