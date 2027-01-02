"""Phase 21 完成宣告收口门禁（见 ADR-185）。

审计 Phase 21 的既定范围是否全部落地：Phase 21 只有 part1
（ADR-184：把 CLI daily-restore 接到设置页——Service 预览 /
恢复、Adapter 三路恢复信号、Bridge 对话框槽、设置页“按日明细
恢复”卡与确认对话框，并修正导入确认对话框里已过时的
“不设备份”说法）。本轮不新增任何统计口径、载体格式、合并
语义与界面组件：收口门禁经设置页路径（Service + Adapter）在
真实 SQLite 库上跑通“导出备份 → 导错 → 预览 → 恢复 → 回执与
账本不动 → 重导仍被回执挡”的完整闭环，外加设置页恢复与
CLI daily-restore 的同款语义等价、恢复失败的信号隔离、预览
后文件改动仍以恢复时文件为准、空载体只清区间，以及 QML
确认对话框的边界文案。恢复只改日行本身，不删除导入事实——
不得把恢复说成“撤销导入”；多设备水位同步与 52dazi 官方格式
一律不动。不联网、不启动 UI。

编号说明：Phase 21 的 ADR 是连续的——184（part1），本收口为 185。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_transfer import daily_detail_to_dict
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_21c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_21c"] = cli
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


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "previewed": [],
        "restored": [],
        "restore_failed": [],
        "imported": [],
        "import_failed": [],
    }
    adapter.charStatsDailyDetailRestorePreviewed.connect(captured["previewed"].append)
    adapter.charStatsDailyDetailRestored.connect(captured["restored"].append)
    adapter.charStatsDailyDetailRestoreFailed.connect(captured["restore_failed"].append)
    adapter.charStatsDailyDetailImported.connect(captured["imported"].append)
    adapter.charStatsDailyDetailFailed.connect(captured["import_failed"].append)
    return captured


def _write(tmp_path: Path, name: str, payload: object) -> str:
    path = tmp_path / name
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return str(path)


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestPhase21Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        for number, keyword in (
            (184, "按日明细恢复"),
            (185, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"

    def test_closure_adr_states_boundaries(self) -> None:
        text = _read_adr(185)
        assert "恢复不是撤销导入" in text
        assert "多设备水位同步" in text
        assert "52dazi" in text
        assert "daily-restore" in text
        assert "按日明细恢复" in text


class TestSettingsRestoreLoop:
    def test_export_wrong_import_preview_restore_reimport_loop(
        self, tmp_path: Path
    ) -> None:
        """设置页路径完整闭环：备份 → 导错 → 预览 → 恢复 → 重导仍挡。"""
        _seed_repo(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
        )
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        # 导入前先守卫导出本机明细：既产出备份载体，也留下一条账本。
        guarded = service.export_daily_detail_guarded("2026-10-01", "2026-10-01")
        assert guarded["exported"] is True
        assert guarded["recorded"] is True
        backup = guarded["payload"]
        assert backup is not None
        backup_path = _write(tmp_path, "backup.json", backup)
        ledger_before = service.list_daily_export_ledger()["entries"]

        # 导错：加法合并把“的”从 10 推到 13，并新增“你”，记一条回执。
        wrong = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=3), _row("2026-10-01", "你", count=4)],
            "2026-10-01",
            "2026-10-01",
        )
        imported = service.import_daily_detail(wrong)
        assert imported["already_imported"] is False
        assert imported["applied_rows"] == 2
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "你", 4),
            ("2026-10-01", "的", 13),
            ("2026-10-02", "我", 10),
        ]
        receipts_before = service.list_daily_import_receipts()["entries"]
        assert len(receipts_before) == 1

        # 预览不写盘：预览前后持久态严格不变。
        adapter.previewDailyDetailRestore(backup_path)
        assert captured["restore_failed"] == []
        assert len(captured["previewed"]) == 1
        preview = captured["previewed"][0]
        assert preview["start_day"] == "2026-10-01"
        assert preview["end_day"] == "2026-10-01"
        assert preview["incoming"] == 1
        assert preview["existing"] == 2
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "你", 4),
            ("2026-10-01", "的", 13),
            ("2026-10-02", "我", 10),
        ]

        # 恢复：区间写回备份值，区间外不动，回执与账本一律不动。
        adapter.restoreDailyDetail(backup_path)
        assert captured["restore_failed"] == []
        assert len(captured["restored"]) == 1
        assert captured["restored"][0]["restored"] == 1
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]
        assert service.list_daily_import_receipts()["entries"] == receipts_before
        assert service.list_daily_export_ledger()["entries"] == ledger_before

        # 重导同一错文件仍被回执挡：恢复没有删除“曾经导入过”的事实。
        again = service.import_daily_detail(wrong)
        assert again["already_imported"] is True
        assert again["applied_rows"] == 0
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]

    def test_restore_uses_file_at_restore_time_not_preview_time(
        self, tmp_path: Path
    ) -> None:
        """预览后文件被改写，恢复须以恢复时文件为准，不得用预览缓存。"""
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        path = _write(
            tmp_path,
            "backup.json",
            daily_detail_to_dict(
                [_row("2026-10-01", "的", count=7)],
                "2026-10-01",
                "2026-10-01",
            ),
        )
        adapter.previewDailyDetailRestore(path)
        assert captured["previewed"][0]["incoming"] == 1
        # 预览后改写文件：恢复时应读到新值 9，而不是预览时的 7。
        Path(path).write_text(
            json.dumps(
                daily_detail_to_dict(
                    [_row("2026-10-01", "的", count=9)],
                    "2026-10-01",
                    "2026-10-01",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        adapter.restoreDailyDetail(path)
        assert captured["restored"][0]["restored"] == 1
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 9)]

    def test_restore_failure_isolated_to_restore_signal(self, tmp_path: Path) -> None:
        """恢复失败只走恢复专用信号，不得污染导入侧信号。"""
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        bad_json = tmp_path / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        adapter.restoreDailyDetail(str(bad_json))
        bad_payload = _write(
            tmp_path, "bad-payload.json", {"kind": "snapshot", "entries": []}
        )
        adapter.restoreDailyDetail(bad_payload)
        assert len(captured["restore_failed"]) == 2
        assert captured["restored"] == []
        assert captured["previewed"] == []
        assert captured["imported"] == []
        assert captured["import_failed"] == []
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_empty_payload_via_adapter_clears_interval_only(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
        )
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        path = _write(
            tmp_path,
            "empty.json",
            daily_detail_to_dict([], "2026-10-01", "2026-10-01"),
        )
        adapter.restoreDailyDetail(path)
        assert captured["restore_failed"] == []
        assert captured["restored"][0]["restored"] == 0
        assert _rows(service, "2026-10-01", "2026-10-02") == [("2026-10-02", "我", 10)]


class TestCliParity:
    def test_settings_restore_matches_cli_daily_restore(
        self, tmp_path: Path, capsys
    ) -> None:
        """同一备份文件：设置页恢复与 CLI daily-restore 结果必须一致。"""
        seed = [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        _seed_repo(tmp_path, "settings.db", seed)
        _seed_repo(tmp_path, "cli.db", seed)
        backup = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=7)],
            "2026-10-01",
            "2026-10-01",
        )
        backup_path = _write(tmp_path, "backup.json", backup)
        # 两库先同样导错，再分别走设置页路径与 CLI 路径恢复。
        wrong = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=3)],
            "2026-10-01",
            "2026-10-01",
        )
        settings_service = _service(tmp_path, "settings.db")
        settings_service.import_daily_detail(wrong)
        cli_service = _service(tmp_path, "cli.db")
        cli_service.import_daily_detail(wrong)

        adapter = CharStatsAdapter(char_stats_service=settings_service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.restoreDailyDetail(backup_path)
        assert captured["restored"][0]["restored"] == 1

        namespace = argparse.Namespace(file=backup_path, db=str(tmp_path / "cli.db"))
        assert cli._cmd_daily_restore(namespace) == 0
        report = json.loads(capsys.readouterr().out)
        assert report == {
            "restored": 1,
            "start_day": "2026-10-01",
            "end_day": "2026-10-01",
            "row_count": 1,
        }
        assert (
            _rows(settings_service, "2026-10-01", "2026-10-02")
            == _rows(cli_service, "2026-10-01", "2026-10-02")
            == [("2026-10-01", "的", 7), ("2026-10-02", "我", 10)]
        )


class TestStaticWiring:
    def test_qml_confirm_dialog_states_boundaries(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "按日明细恢复" in text
        assert "dailyDetailRestoreConfirmDialog" in text
        assert "restoreCharStatsDailyDetailFrom(pendingDailyDetailRestorePath)" in text
        assert "onCharStatsDailyDetailRestorePreviewed" in text
        assert "onCharStatsDailyDetailRestored" in text
        assert "onCharStatsDailyDetailRestoreFailed" in text
        # 确认对话框必须同时明示删行风险与回执账本不动、恢复非撤销。
        assert "文件里没有的行会被删除" in text
        assert "回执与账本不动" in text
        assert "恢复不是撤销导入" in text
        assert "回执与账本未动" in text
        assert "不设备份" not in text
