"""按日明细恢复设置页入口（Phase 21-part1，见 ADR-184）。

把 CLI daily-restore（ADR-182）接到设置页：Service 新增
preview_daily_restore / restore_daily_detail（与 CLI 同款语义：
整包校验、原子替换声明区间、回执与账本一律不动），Adapter
新增 previewDailyDetailRestore / restoreDailyDetail 与
restorePreviewed / restored / restoreFailed 三路信号，Bridge
转发信号并提供 restoreCharStatsDailyDetail（含文件对话框）
/ previewRestoreCharStatsDailyDetailFrom /
restoreCharStatsDailyDetailFrom 三个槽，CharStatsSyncSection.qml
在传输卡后新增“按日明细恢复”卡片（预览按钮 + 状态行）与
确认对话框（区间 + 载体行数 + 本机现有行数）；同时修正导入
确认对话框里已过时的“不设备份”说法——导错后的补救现在是
恢复卡（导入前导出的备份可作恢复输入）。
不联网、不启动 UI。
"""

import json
from pathlib import Path

from src.backend.domain.services.char_daily_transfer import daily_detail_to_dict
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
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
SERVICE = REPO_ROOT / "src/backend/domain/services/char_stats_service.py"
ADR = REPO_ROOT / "docs" / "decisions" / "184-phase21-daily-restore-qml-entry.md"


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


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _rows(service: CharStatsService, start: str, end: str) -> list[tuple]:
    assert service._daily_repo is not None
    return [
        (s.day, s.char, s.char_count)
        for s in service._daily_repo.get_daily_range(start, end)
    ]


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"previewed": [], "restored": [], "failed": []}
    adapter.charStatsDailyDetailRestorePreviewed.connect(captured["previewed"].append)
    adapter.charStatsDailyDetailRestored.connect(captured["restored"].append)
    adapter.charStatsDailyDetailRestoreFailed.connect(captured["failed"].append)
    return captured


class TestServiceRestore:
    def test_preview_reports_interval_and_counts_without_writing(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path, "a.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        service = _service(tmp_path, "a.db")
        payload = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=7)], "2026-10-01", "2026-10-01"
        )
        preview = service.preview_daily_restore(payload)
        assert preview["start_day"] == "2026-10-01"
        assert preview["end_day"] == "2026-10-01"
        assert preview["incoming"] == 1
        assert preview["existing"] == 1
        assert preview["daily_repository"] is True
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]

    def test_restore_replaces_interval_and_keeps_outside_rows(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path, "a.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        service = _service(tmp_path, "a.db")
        backup = daily_detail_to_dict(
            [_row("2026-10-01", "的")], "2026-10-01", "2026-10-01"
        )
        incoming = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=3), _row("2026-10-01", "你", count=4)],
            "2026-10-01",
            "2026-10-01",
        )
        service.import_daily_detail(incoming)
        assert ("2026-10-01", "的", 13) in _rows(service, "2026-10-01", "2026-10-01")
        report = service.restore_daily_detail(backup)
        assert report == {
            "restored": 1,
            "start_day": "2026-10-01",
            "end_day": "2026-10-01",
            "row_count": 1,
        }
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]

    def test_restore_keeps_receipts_and_reimport_stays_blocked(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        backup = daily_detail_to_dict(
            [_row("2026-10-01", "的")], "2026-10-01", "2026-10-01"
        )
        incoming = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=3)], "2026-10-01", "2026-10-01"
        )
        service.import_daily_detail(incoming)
        service.restore_daily_detail(backup)
        receipts = service.list_daily_import_receipts()
        assert receipts["receipt_supported"] is True
        assert len(receipts["entries"]) == 1
        again = service.import_daily_detail(incoming)
        assert again["already_imported"] is True
        assert again["applied_rows"] == 0

    def test_restore_empty_payload_clears_interval_only(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path, "a.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        service = _service(tmp_path, "a.db")
        report = service.restore_daily_detail(
            daily_detail_to_dict([], "2026-10-01", "2026-10-01")
        )
        assert report["restored"] == 0
        assert _rows(service, "2026-10-01", "2026-10-02") == [("2026-10-02", "我", 10)]

    def test_invalid_payload_raises_and_writes_nothing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        before = _rows(service, "2026-10-01", "2026-10-01")
        try:
            service.restore_daily_detail({"kind": "snapshot", "entries": []})
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError for non daily-detail payload")
        assert _rows(service, "2026-10-01", "2026-10-01") == before

    def test_repo_without_replace_capability_raises(self, tmp_path: Path) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        payload = daily_detail_to_dict(
            [_row("2026-10-01", "的")], "2026-10-01", "2026-10-01"
        )
        try:
            service.restore_daily_detail(payload)
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError for replace-less repository")


class TestAdapterRestore:
    def _write(self, tmp_path: Path, name: str, payload: object) -> str:
        path = tmp_path / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return str(path)

    def test_no_service_fails(self) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailRestore("/nonexistent.json")
        adapter.restoreDailyDetail("/nonexistent.json")
        assert captured["previewed"] == []
        assert captured["restored"] == []
        assert len(captured["failed"]) == 2
        assert all("不可用" in message for message in captured["failed"])

    def test_preview_and_restore_round_trip(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path, "a.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        backup = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=7)], "2026-10-01", "2026-10-01"
        )
        path = self._write(tmp_path, "backup.json", backup)
        adapter.previewDailyDetailRestore(path)
        assert captured["failed"] == []
        assert len(captured["previewed"]) == 1
        preview = captured["previewed"][0]
        assert preview["start_day"] == "2026-10-01"
        assert preview["incoming"] == 1
        assert preview["existing"] == 1
        adapter.restoreDailyDetail(path)
        assert len(captured["restored"]) == 1
        assert captured["restored"][0]["restored"] == 1
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 7),
            ("2026-10-02", "我", 10),
        ]

    def test_bad_file_and_bad_payload_fail_without_writing(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        bad_json = tmp_path / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        adapter.restoreDailyDetail(str(bad_json))
        bad_payload = self._write(
            tmp_path, "bad-payload.json", {"kind": "snapshot", "entries": []}
        )
        adapter.restoreDailyDetail(bad_payload)
        assert captured["restored"] == []
        assert len(captured["failed"]) == 2
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]


class TestStaticWiring:
    def test_qml_card_dialog_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "按日明细恢复" in text
        assert "预览明细恢复" in text
        assert "restoreCharStatsDailyDetail()" in text
        assert "dailyDetailRestoreConfirmDialog" in text
        assert "restoreCharStatsDailyDetailFrom(pendingDailyDetailRestorePath)" in text
        assert "onCharStatsDailyDetailRestorePreviewed" in text
        assert "onCharStatsDailyDetailRestored" in text
        assert "onCharStatsDailyDetailRestoreFailed" in text
        assert "不设备份" not in text

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        service = SERVICE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyDetailRestorePreviewed",
            "charStatsDailyDetailRestored",
            "charStatsDailyDetailRestoreFailed",
            "restoreCharStatsDailyDetail",
            "previewRestoreCharStatsDailyDetailFrom",
            "restoreCharStatsDailyDetailFrom",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyDetailRestorePreviewed",
            "charStatsDailyDetailRestored",
            "charStatsDailyDetailRestoreFailed",
            "previewDailyDetailRestore",
            "restoreDailyDetail",
        ):
            assert name in adapter, name
        for name in ("preview_daily_restore", "restore_daily_detail"):
            assert name in service, name

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        assert "Phase 21-part1" in ADR.read_text(encoding="utf-8")
