"""Phase 12 完成宣告收口门禁（见 ADR-167）。

审计 Phase 12 的既定范围是否全部落地：part1 按日明细导出区间
账本（ADR-165：纯领域重叠判定 + SQLite 账本表 + Service 守卫
入口 + CLI daily-export --guarded / daily-export-ledger）与 part2
设置页守卫导出入口（ADR-166：Service 补记账 + Adapter 守卫方法
与三路信号 + Bridge 对话框槽与直写路径槽 + 传输卡内守卫导出
按钮与放行按钮）。本轮不新增任何统计口径与传输语义：收口门禁
用真实 SQLite 库、经 Service / Adapter / CLI 三路跑通同一守卫
闭环——首导记账 → 重叠拒绝且零写盘零记账 → 显式放行成功且
不重复记账 → 相邻区间新增行 → 空导出不记账，证明两段提交
（先查账、只读导出、写盘，写盘成功后才记账）在三路口径一致。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 12 的 ADR 是连续的——165（part1）、
166（part2），本收口为 167。
"""

import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_12c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_12c"] = cli
_spec.loader.exec_module(cli)


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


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


def _seed_fixed(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(
            [
                _row("2026-10-01", "的"),
                _row(
                    "2026-10-02",
                    "是",
                    count=3,
                    errors=0,
                    total_ms=1200.0,
                    min_ms=400.0,
                    max_ms=400.0,
                ),
                _row(
                    "2026-10-03",
                    "我",
                    count=5,
                    errors=0,
                    total_ms=500.0,
                    min_ms=100.0,
                    max_ms=100.0,
                ),
            ]
        )
    finally:
        repo.close()
    return CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / name))
    )


def _seed_today(service: CharStatsService) -> None:
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    service.flush()


def _ledger(service: CharStatsService) -> list:
    return service.list_daily_export_ledger()["entries"]


def _capture_guarded(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"exported": [], "blocked": [], "failed": []}
    adapter.charStatsDailyDetailGuardedExported.connect(captured["exported"].append)
    adapter.charStatsDailyDetailGuardBlocked.connect(captured["blocked"].append)
    adapter.charStatsDailyDetailGuardedExportFailed.connect(captured["failed"].append)
    return captured


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


class TestPhase12Adrs:
    def test_part_adrs_and_closure_adr_exist(self):
        for number, keyword in (
            (165, "导出区间账本"),
            (166, "守卫导出设置页"),
            (167, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"


class TestServiceGuardedLoop:
    def test_first_blocks_release_adjacent_and_empty(self, tmp_path: Path):
        service = _seed_fixed(tmp_path, "s.db")
        first = service.export_daily_detail_guarded("2026-10-01", "2026-10-02")
        assert first["exported"] is True and first["recorded"] is True
        assert len(first["payload"]["entries"]) == 2
        assert len(_ledger(service)) == 1
        assert _ledger(service)[0]["row_count"] == 2

        blocked = service.export_daily_detail_guarded("2026-10-02", "2026-10-02")
        assert blocked["exported"] is False and blocked["payload"] is None
        assert blocked["recorded"] is False
        assert len(blocked["overlapping"]) == 1
        assert len(_ledger(service)) == 1

        released = service.export_daily_detail_guarded(
            "2026-10-01", "2026-10-02", allow_overlap=True
        )
        assert released["exported"] is True and released["recorded"] is False
        assert len(_ledger(service)) == 1

        adjacent = service.export_daily_detail_guarded("2026-10-03", "2026-10-03")
        assert adjacent["exported"] is True and adjacent["recorded"] is True
        assert len(_ledger(service)) == 2
        assert [row["start_day"] for row in _ledger(service)] == [
            "2026-10-01",
            "2026-10-03",
        ]

        empty = service.export_daily_detail_guarded("2026-09-01", "2026-09-02")
        assert empty["exported"] is True and empty["recorded"] is False
        assert empty["payload"]["entries"] == []
        assert len(_ledger(service)) == 2


class TestAdapterGuardedLoop:
    def test_first_blocks_release_and_write_failure_isolated(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed_today(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture_guarded(adapter)

        out = tmp_path / "guarded.json"
        adapter.exportDailyDetailGuarded(str(out), 30)
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["recorded"] is True
        assert out.exists() and len(_ledger(service)) == 1

        blocked_out = tmp_path / "blocked.json"
        adapter.exportDailyDetailGuarded(str(blocked_out), 30)
        assert len(captured["blocked"]) == 1
        assert captured["blocked"][0]["overlapping"]
        assert not blocked_out.exists()
        assert len(_ledger(service)) == 1

        adapter.exportDailyDetailGuarded(str(blocked_out), 30, True)
        assert len(captured["exported"]) == 2
        assert captured["exported"][1]["recorded"] is False
        assert blocked_out.exists() and len(_ledger(service)) == 1

        # 写盘失败隔离用全新库：该窗口尚未记账，才会走到写盘分支；
        # 失败不记账，且随后一次合法导出不受它阻挡。
        fresh = _service(tmp_path, "b.db")
        _seed_today(fresh)
        fresh_adapter = CharStatsAdapter(char_stats_service=fresh)
        fresh_adapter._thread_pool = SyncThreadPool()
        fresh_captured = _capture_guarded(fresh_adapter)
        fresh_adapter.exportDailyDetailGuarded(
            str(tmp_path / "no-such-dir" / "x.json"), 30
        )
        assert len(fresh_captured["failed"]) == 1
        assert _ledger(fresh) == []
        good = tmp_path / "good.json"
        fresh_adapter.exportDailyDetailGuarded(str(good), 30)
        assert len(fresh_captured["exported"]) == 1
        assert fresh_captured["exported"][0]["recorded"] is True
        assert good.exists() and len(_ledger(fresh)) == 1


class TestCliGuardedLoop:
    def test_cli_guard_blocks_release_and_ledger_is_readonly(
        self, tmp_path: Path, capsys
    ):
        _seed_fixed(tmp_path, "c.db")
        db = str(tmp_path / "c.db")
        out = tmp_path / "cli-guarded.json"
        assert (
            cli.main(
                [
                    "daily-export",
                    "--db",
                    db,
                    "--out",
                    str(out),
                    "--start",
                    "2026-10-01",
                    "--end",
                    "2026-10-02",
                    "--guarded",
                ]
            )
            == 0
        )
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["kind"] == "daily-detail" and len(data["entries"]) == 2
        assert cli.main(["daily-export-ledger", "--db", db]) == 0
        assert len(json.loads(capsys.readouterr().out)["entries"]) == 1

        blocked_out = tmp_path / "cli-blocked.json"
        assert (
            cli.main(
                [
                    "daily-export",
                    "--db",
                    db,
                    "--out",
                    str(blocked_out),
                    "--start",
                    "2026-10-01",
                    "--end",
                    "2026-10-02",
                    "--guarded",
                ]
            )
            == 2
        )
        assert not blocked_out.exists()
        assert cli.main(["daily-export-ledger", "--db", db]) == 0
        assert len(json.loads(capsys.readouterr().out)["entries"]) == 1

        assert (
            cli.main(
                [
                    "daily-export",
                    "--db",
                    db,
                    "--out",
                    str(blocked_out),
                    "--start",
                    "2026-10-01",
                    "--end",
                    "2026-10-02",
                    "--guarded",
                    "--allow-overlap",
                ]
            )
            == 0
        )
        assert blocked_out.exists()
        assert cli.main(["daily-export-ledger", "--db", db]) == 0
        assert len(json.loads(capsys.readouterr().out)["entries"]) == 1

        assert (
            cli.main(
                [
                    "daily-export",
                    "--db",
                    db,
                    "--out",
                    str(tmp_path / "cli-empty.json"),
                    "--start",
                    "2026-09-01",
                    "--end",
                    "2026-09-02",
                    "--guarded",
                ]
            )
            == 0
        )
        assert cli.main(["daily-export-ledger", "--db", db]) == 0
        assert len(json.loads(capsys.readouterr().out)["entries"]) == 1


class TestClosureStaticContract:
    def test_qml_guarded_buttons_handlers_and_pending_clearing(self):
        text = SECTION.read_text(encoding="utf-8")
        assert "守卫导出按日明细" in text
        assert "exportCharStatsDailyDetailGuarded(dailyDetailDaysSpinBox.value)" in text
        assert "仍要导出（放行重叠）" in text
        assert (
            "exportCharStatsDailyDetailGuardedTo(pendingGuardedDailyDetailPath, "
            "pendingGuardedDailyDetailDays, true)" in text
        )
        for handler in (
            "onCharStatsDailyDetailGuardedExported",
            "onCharStatsDailyDetailGuardBlocked",
            "onCharStatsDailyDetailGuardedExportFailed",
        ):
            assert handler in text
        blocked = _handler_body(text, "onCharStatsDailyDetailGuardBlocked")
        # ADR-725：回包形状收口——非对象整包拒绝，path 只认 string，
        # days 经 _validCount 清洗、非法回落 30，重叠行清洗后展示。
        assert "if (!_isEntry(data)) return" in blocked
        assert "pendingGuardedDailyDetailPath = _textValue(data.path)" in blocked
        assert "var guardedDays = _validCount(data.days)" in blocked
        assert (
            "pendingGuardedDailyDetailDays = guardedDays >= 0 ? guardedDays : 30"
            in blocked
        )
        assert "_cleanEntries(data.overlapping, 500)" in blocked
        exported = _handler_body(text, "onCharStatsDailyDetailGuardedExported")
        assert 'pendingGuardedDailyDetailPath = ""' in exported
        failed = _handler_body(text, "onCharStatsDailyDetailGuardedExportFailed")
        assert 'pendingGuardedDailyDetailPath = ""' in failed
        assert "pendingDailyDetail" not in failed
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyDetailGuardedExported",
            "charStatsDailyDetailGuardBlocked",
            "charStatsDailyDetailGuardedExportFailed",
        ):
            assert name in adapter_text
            assert name in bridge_text
        for slot in (
            "exportCharStatsDailyDetailGuarded",
            "exportCharStatsDailyDetailGuardedTo",
        ):
            assert slot in bridge_text
        assert "exportDailyDetailGuarded" in adapter_text
        # 守卫路径不复用写盘前记账的 Service 方法（两段提交锁死点）。
        assert "export_daily_detail_guarded" not in adapter_text

    def test_page_and_qmldir_unchanged(self):
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_closure_adr_states_water_level_still_open(self):
        text = _read_adr(167)
        assert "多设备水位同步" in text
        assert "后续" in text
