"""按日明细守卫导出设置页入口（Phase 12-part2，见 ADR-166）。

把 Phase 12-part1（ADR-165）的区间账本接到设置页：
CharStatsAdapter 新增 exportDailyDetailGuarded 与三路信号
（guardedExported / guardBlocked / guardedExportFailed），Bridge
转发信号并提供对话框槽与直写路径槽（含 allow_overlap 三参槽），
CharStatsSyncSection.qml 在按日明细传输卡内新增守卫导出按钮与
放行按钮（blocked 时才可见，用同一路径直接放行，不再弹对话框）；
SettingsPage 与 qmldir 零改动（沿用 Phase 11-part2 在同一区块内
加卡片的做法）。

关键顺序与 CLI --guarded 同款两段提交，本文件逐项锁死：
先查账、只读导出、写盘，写盘成功后才记账——Adapter 不调
Service.export_daily_detail_guarded（它在写盘前就记账，写盘失败
会留下一条挡住日后导出的账本行）；重叠判定复用纯函数，
记账走 Service.record_daily_export。只读导出 exportDailyDetail
一行未动；账本不是多设备水位同步，本文件不测跨库同步。
不联网、不启动 UI。
"""

import json
from datetime import date, timedelta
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
ADR = REPO_ROOT / "docs" / "decisions" / "166-phase12-daily-detail-guarded-qml-entry.md"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    service.flush()


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "exported": [],
        "blocked": [],
        "failed": [],
    }
    adapter.charStatsDailyDetailGuardedExported.connect(captured["exported"].append)
    adapter.charStatsDailyDetailGuardBlocked.connect(captured["blocked"].append)
    adapter.charStatsDailyDetailGuardedExportFailed.connect(captured["failed"].append)
    return captured


def _ledger(service: CharStatsService) -> list:
    return service.list_daily_export_ledger()["entries"]


class TestAdapterGuardedExport:
    def test_first_export_records_and_second_overlapping_blocks_without_file(
        self, tmp_path: Path
    ):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "guarded.json"

        adapter.exportDailyDetailGuarded(str(out), 30)

        assert captured["failed"] == [] and captured["blocked"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["recorded"] is True
        assert captured["exported"][0]["ledger_supported"] is True
        assert json.loads(out.read_text(encoding="utf-8"))["kind"] == "daily-detail"
        assert len(_ledger(service)) == 1

        blocked_out = tmp_path / "blocked.json"
        adapter.exportDailyDetailGuarded(str(blocked_out), 30)

        assert captured["exported"] and len(captured["exported"]) == 1
        assert len(captured["blocked"]) == 1
        assert not blocked_out.exists()
        overlapping = captured["blocked"][0]["overlapping"]
        assert len(overlapping) == 1
        today = date.today()
        assert overlapping[0]["start_day"] == (today - timedelta(days=29)).isoformat()
        assert overlapping[0]["end_day"] == today.isoformat()
        assert len(_ledger(service)) == 1

    def test_allow_overlap_succeeds_without_duplicate_ledger_row(self, tmp_path: Path):
        service = _service(tmp_path, "b.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.exportDailyDetailGuarded(str(tmp_path / "one.json"), 30)
        adapter.exportDailyDetailGuarded(
            str(tmp_path / "two.json"), 30, allow_overlap=True
        )

        assert captured["blocked"] == [] and captured["failed"] == []
        assert len(captured["exported"]) == 2
        assert (tmp_path / "two.json").exists()
        assert len(_ledger(service)) == 1

    def test_empty_export_writes_file_without_recording(self, tmp_path: Path):
        service = _service(tmp_path, "c.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "empty.json"

        adapter.exportDailyDetailGuarded(str(out), 30)

        assert captured["blocked"] == [] and captured["failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["recorded"] is False
        assert json.loads(out.read_text(encoding="utf-8"))["entries"] == []
        assert _ledger(service) == []

        # 空导出没记账：随后有数据的同区间导出不受阻。
        _seed(service)
        adapter.exportDailyDetailGuarded(str(tmp_path / "after.json"), 30)
        assert captured["blocked"] == []
        assert len(captured["exported"]) == 2
        assert len(_ledger(service)) == 1

    def test_write_failure_does_not_record(self, tmp_path: Path):
        service = _service(tmp_path, "d.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.exportDailyDetailGuarded(str(tmp_path / "no-such-dir" / "x.json"), 30)

        assert captured["exported"] == [] and captured["blocked"] == []
        assert len(captured["failed"]) == 1
        assert _ledger(service) == []

        adapter.exportDailyDetailGuarded(str(tmp_path / "ok.json"), 30)
        assert captured["blocked"] == []
        assert len(captured["exported"]) == 1
        assert len(_ledger(service)) == 1

    def test_no_service_and_bad_days_fail_without_export_or_record(
        self, tmp_path: Path
    ):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyDetailGuarded(str(tmp_path / "x.json"), 30)
        assert captured["exported"] == [] and captured["blocked"] == []
        assert len(captured["failed"]) == 1
        assert not (tmp_path / "x.json").exists()

        service = _service(tmp_path, "e.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        for bad in (0, 366, True, "30"):
            adapter.exportDailyDetailGuarded(str(tmp_path / "x.json"), bad)  # type: ignore[arg-type]
        assert captured["exported"] == [] and captured["blocked"] == []
        assert len(captured["failed"]) == 4
        assert _ledger(service) == []

    def test_unsupported_ledger_degrades_to_plain_export(self, tmp_path: Path):
        class _NoLedgerService:
            def __init__(self) -> None:
                self.record_calls = 0

            def export_daily_detail(self, start_day: str, end_day: str) -> dict:
                return {
                    "kind": "daily-detail",
                    "start_day": start_day,
                    "end_day": end_day,
                    "entries": [{"day": start_day, "char": "的", "char_count": 1}],
                }

            def list_daily_export_ledger(self) -> dict:
                return {"ledger_supported": False, "entries": []}

            def record_daily_export(self, start_day: str, end_day: str) -> dict:
                self.record_calls += 1
                return {"recorded": False, "ledger_supported": False}

        fake = _NoLedgerService()
        adapter = CharStatsAdapter(char_stats_service=fake)  # type: ignore[arg-type]
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "plain.json"

        adapter.exportDailyDetailGuarded(str(out), 30)

        assert captured["blocked"] == [] and captured["failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["recorded"] is False
        assert captured["exported"][0]["ledger_supported"] is False
        assert out.exists()


class TestServiceRecordDailyExport:
    def test_record_only_after_explicit_call_and_empty_never_records(
        self, tmp_path: Path
    ):
        service = _service(tmp_path, "f.db")
        today = date.today().isoformat()

        assert service.record_daily_export(today, today)["recorded"] is False
        assert _ledger(service) == []

        _seed(service)
        result = service.record_daily_export(today, today)
        assert result["recorded"] is True
        assert result["ledger_supported"] is True
        assert len(_ledger(service)) == 1

        # 同一指纹再记不新增行（仓库 INSERT OR IGNORE）。
        service.record_daily_export(today, today)
        assert len(_ledger(service)) == 1

    def test_record_adjacent_range_adds_row(self, tmp_path: Path):
        service = _service(tmp_path, "g.db")
        old_day = (date.today() - timedelta(days=40)).isoformat()
        service._daily_repo.add_daily_batch(  # type: ignore[attr-defined]
            [
                DailyCharStat(
                    day=old_day,
                    char="古",
                    char_count=2,
                    error_char_count=0,
                    total_ms=200.0,
                    min_ms=100.0,
                    max_ms=100.0,
                )
            ]
        )
        result = service.record_daily_export(old_day, old_day)
        assert result["recorded"] is True
        assert len(_ledger(service)) == 1
        assert _ledger(service)[0]["start_day"] == old_day


class TestStaticContract:
    def test_adapter_and_bridge_signals_and_slots(self):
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

    def test_qml_card_buttons_and_handlers(self):
        text = SECTION.read_text(encoding="utf-8")
        assert "守卫导出按日明细" in text
        assert "exportCharStatsDailyDetailGuarded(dailyDetailDaysSpinBox.value)" in text
        assert "仍要导出（放行重叠）" in text
        assert (
            "exportCharStatsDailyDetailGuardedTo(pendingGuardedDailyDetailPath, "
            "pendingGuardedDailyDetailDays, true)" in text
        )
        assert "dailyDetailGuardBlocked" in text
        for handler in (
            "onCharStatsDailyDetailGuardedExported",
            "onCharStatsDailyDetailGuardBlocked",
            "onCharStatsDailyDetailGuardedExportFailed",
        ):
            assert handler in text

    def test_page_and_qmldir_unchanged(self):
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_adr_exists_and_states_two_phase_and_not_water_level(self):
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 12-part2" in text
        assert "写盘失败不记账" in text
        assert "不是多设备水位同步" in text
