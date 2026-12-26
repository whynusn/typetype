"""Phase 29 完成宣告收口门禁（见 ADR-206）。

审计 Phase 29 的既定范围是否全部落地：Phase 29 只有 part1
（ADR-204：纯领域 build_daily_char_history + Service
daily_char_history + CLI daily-char-history）与 part2
（ADR-205：Adapter 查看 / 导出 + Bridge 四路信号与三槽 +
设置页单字历史轨迹卡与卡片外逐日文本明细展示区，有意不画
折线图）与本收口 part3。本轮不新增任何统计口径、载体格式、
合并语义与界面组件：收口门禁把 part1 + part2 的不变量锁死为
自动化测试——领域 + Service + CLI + QML 四路同口径、逐日连续
展开含无记录占位天、区间聚合不受 min_count 门槛影响、同日
多行加法聚合、他字与区间外行不计入、导出时重新聚合（不是
上次查看的缓存）、导出失败不清空已展示轨迹、导出只读不写库
不记账不记回执、无日仓退化为空轨迹仍查看与导出成功、非法
参数与写盘失败零写盘且不发 exported、CLI stdout 与 --out
文件同口径、设置页“区间对比卡 → 单字历史轨迹卡（查看 +
导出同卡）”顺序与接线完整。多设备水位同步与 52dazi 官方格式
一律不动；不联网、不启动 UI。

编号说明：Phase 29 的 ADR 是连续的——204（part1）、
205（part2），本收口为 206。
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
PART1 = REPO_ROOT / "tests" / "test_phase29_part1_daily_char_history.py"
PART2 = REPO_ROOT / "tests" / "test_phase29_part2_daily_char_history_qml_entry.py"
PHASE28_CLOSURE = REPO_ROOT / "tests" / "test_phase28_closure.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_29c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_29c"] = cli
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
    adapter.charStatsDailyCharHistoryLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyCharHistoryFailed.connect(captured["failed"].append)
    adapter.charStatsDailyCharHistoryExported.connect(captured["exported"].append)
    adapter.charStatsDailyCharHistoryExportFailed.connect(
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
    _row(
        "2026-10-01",
        "的",
        count=5,
        errors=0,
        total_ms=1000.0,
        min_ms=0.0,
        max_ms=400.0,
    ),
    _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
    _row("2026-10-02", "罕", count=1, errors=1, total_ms=300.0),
    _row("2026-10-01", "我", count=100, errors=100, total_ms=10000.0),
    _row("2026-10-05", "的", count=99, errors=9, total_ms=9000.0),
]


class TestPhase29Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 29-part1" in _read_adr(204)
        assert "Phase 29-part2" in _read_adr(205)
        closure = _read_adr(206)
        assert "Phase 29-part3" in closure
        # 收口 ADR 明确多设备水位同步与 52dazi 官方格式仍为未做事项。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1.exists()
        assert PART2.exists()
        assert PHASE28_CLOSURE.exists()


class TestHistoryChainInvariants:
    def test_continuous_series_gap_and_no_threshold(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "s.db", _SEED)
        service = _service(tmp_path, "s.db")
        history = service.daily_char_history("的", "2026-10-01", "2026-10-03")
        # 同日两行加法聚合：10-01 为 15 次 / 5 错；区间外行 10-05
        # 与他字“我”不计入；10-03 无记录占位不断档。
        assert history["char"] == "的"
        assert history["days_in_range"] == 3
        assert history["days_with_records"] == 2
        assert history["days_without_records"] == 1
        assert history["first_record_day"] == "2026-10-01"
        assert history["last_record_day"] == "2026-10-02"
        assert history["totals"] == {
            "total_keystrokes": 25,
            "total_errors": 6,
            "error_rate": 24.0,
            "avg_ms": 200.0,
            "total_ms": 5000.0,
        }
        series = history["series"]
        assert [entry["day"] for entry in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
        ]
        assert series[0]["charCount"] == 15
        assert series[0]["errorRate"] == 33.3
        # min 按“忽略 0 取最小”合并：0 不把 min 拉成 0。
        assert series[0]["minMs"] == 200.0
        assert series[0]["maxMs"] == 400.0
        assert series[0]["hasRecord"] is True
        assert series[1]["errorRate"] == 10.0
        assert series[2] == {
            "day": "2026-10-03",
            "charCount": 0,
            "errorCharCount": 0,
            "errorRate": 0.0,
            "avgMs": 0.0,
            "minMs": 0.0,
            "maxMs": 0.0,
            "totalMs": 0.0,
            "hasRecord": False,
        }
        # 轨迹不设 min_count 门槛：只练 1 次的字也有完整轨迹。
        single = service.daily_char_history("罕", "2026-10-01", "2026-10-03")
        assert single["totals"]["total_keystrokes"] == 1
        assert single["totals"]["total_errors"] == 1
        assert single["series"][1]["hasRecord"] is True
        assert single["series"][1]["charCount"] == 1

    def test_export_file_equals_service_history_and_is_repeatable(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "s.db", _SEED)
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "history.json"
        adapter.exportDailyCharHistory("的", "2026-10-01", "2026-10-03", str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        # 导出文件即 Service 轨迹（与查看 / CLI 同口径），重复导出一致。
        assert json.loads(out.read_text(encoding="utf-8")) == (
            service.daily_char_history("的", "2026-10-01", "2026-10-03")
        )
        first = out.read_text(encoding="utf-8")
        adapter.exportDailyCharHistory("的", "2026-10-01", "2026-10-03", str(out))
        assert out.read_text(encoding="utf-8") == first
        assert len(captured["exported"]) == 2
        # 只读：库内行数内容不变（同日同字两行入仓时已合并为 15）。
        assert sorted(_rows(service, "2026-10-01", "2026-10-05")) == sorted(
            [
                ("2026-10-01", "的", 15),
                ("2026-10-02", "的", 10),
                ("2026-10-02", "罕", 1),
                ("2026-10-01", "我", 100),
                ("2026-10-05", "的", 99),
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
        out = tmp_path / "history.json"
        # 不先查看直接导出：导出必须先 flush 再聚合，含待落库行。
        adapter.exportDailyCharHistory("的", yesterday, today, str(out))
        assert captured["export_failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_keystrokes"] == 1

    def test_no_daily_repo_degrades_to_placeholder_export(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "history.json"
            adapter.exportDailyCharHistory("的", "2026-10-01", "2026-10-03", str(out))
            # 无日仓不是失败：仍导出占位轨迹。
            assert captured["export_failed"] == []
            assert len(captured["exported"]) == 1
            payload = json.loads(out.read_text(encoding="utf-8"))
            assert payload["totals"]["total_keystrokes"] == 0
            assert payload["first_record_day"] is None
            assert payload["last_record_day"] is None
            assert len(payload["series"]) == 3
            assert all(entry["hasRecord"] is False for entry in payload["series"])

    def test_invalid_and_write_failure_write_nothing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "history.json"
        adapter.exportDailyCharHistory("的我", "2026-10-01", "2026-10-03", str(out))
        adapter.exportDailyCharHistory("的", "2026-10-03", "2026-10-01", str(out))
        adapter.exportDailyCharHistory("的", "2026-10-01", "2026-10-03", str(tmp_path))
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 3
        assert not out.exists()


class TestCliHistoryClosure:
    def test_stdout_and_out_file_agree(self, tmp_path, capsys) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", _SEED)
        assert (
            cli._cmd_daily_char_history(
                argparse.Namespace(
                    char="的",
                    start="2026-10-01",
                    end="2026-10-03",
                    db=db,
                    out=None,
                )
            )
            == 0
        )
        stdout_history = json.loads(capsys.readouterr().out)
        out = str(tmp_path / "history.json")
        assert (
            cli._cmd_daily_char_history(
                argparse.Namespace(
                    char="的",
                    start="2026-10-01",
                    end="2026-10-03",
                    db=db,
                    out=out,
                )
            )
            == 0
        )
        # 设置页导出文件与 CLI --out 同口径：此处 CLI 两路一致即锁死口径源。
        assert json.loads(Path(out).read_text(encoding="utf-8")) == stdout_history


class TestQmlHistoryLoopWiring:
    def test_history_card_follows_comparison_card_with_view_and_export(
        self,
    ) -> None:
        text = SECTION.read_text(encoding="utf-8")
        comparison_pos = text.index('title: qsTr("区间对比")')
        history_pos = text.index('title: qsTr("单字历史轨迹")')
        assert history_pos > comparison_pos
        # 查看与导出同卡、同单字输入框与起止日期框。
        assert "查看单字轨迹" in text
        assert "导出单字轨迹" in text
        assert "dailyCharHistoryCharTextField" in text
        assert "dailyCharHistoryStartDayTextField" in text
        assert "dailyCharHistoryEndDayTextField" in text
        assert "onCharStatsDailyCharHistoryLoaded" in text
        assert "onCharStatsDailyCharHistoryFailed" in text
        assert "onCharStatsDailyCharHistoryExported" in text
        assert "onCharStatsDailyCharHistoryExportFailed" in text
        # 单字输入框只作输入便利：最大长度 1，校验仍在 Service 侧。
        assert "maximumLength: 1" in text
        # 轨迹卡只读：不写库、不记账、不记回执，且与 CLI 同口径、先 flush。
        assert "只读" in text
        assert "daily-char-history" in text
        assert "flush" in text
        assert "不写库" in text
        assert "不记账" in text
        assert "不记回执" in text
        # 展示区在卡片外、共享 loaded 门控：汇总行与逐日文本明细
        # 齐全，无记录天明示“无记录”，且不新增柱状图。
        display_pos = text.index("visible: dailyCharHistoryLoaded")
        assert display_pos > history_pos
        assert "dailyCharHistoryTotalsText" in text
        assert "dailyCharHistorySeriesText" in text
        assert "无记录" in text
        assert text.count("DailyRankingBarChart {") == 6

    def test_export_handlers_do_not_clear_displayed_history(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        exported = _function_body(text, "onCharStatsDailyCharHistoryExported")
        failed = _function_body(text, "onCharStatsDailyCharHistoryExportFailed")
        # 导出成功 / 失败只改状态行：不得清空已展示的轨迹与 loaded 标记。
        # 注意：查看失败处理器本来就会清空，这是查看语义，不是导出语义。
        for body in (exported, failed):
            assert "dailyCharHistoryLoaded = false" not in body
            assert "dailyCharHistoryTotalsText = " not in body
            assert "dailyCharHistorySeriesText = " not in body

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyCharHistoryLoaded",
            "charStatsDailyCharHistoryFailed",
            "charStatsDailyCharHistoryExported",
            "charStatsDailyCharHistoryExportFailed",
            "loadCharStatsDailyCharHistory",
            "exportCharStatsDailyCharHistory",
            "exportCharStatsDailyCharHistoryTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyCharHistoryLoaded",
            "charStatsDailyCharHistoryFailed",
            "charStatsDailyCharHistoryExported",
            "charStatsDailyCharHistoryExportFailed",
            "loadDailyCharHistory",
            "exportDailyCharHistory",
        ):
            assert name in adapter, name
        assert "char-stats-daily-char-history.json" in bridge
