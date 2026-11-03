"""Phase 24 完成宣告收口门禁（见 ADR-192）。

审计 Phase 24 的既定范围是否全部落地：Phase 24 只有 part1
（ADR-190：Service preview_daily_delete / delete_daily_detail_range
+ CLI daily-delete）与 part2（ADR-191：Adapter / Bridge / QML
设置页删除卡）。本轮不新增任何统计口径、载体格式、合并语义
与界面组件：收口门禁把 part1 + part2 的不变量锁死为自动化
测试——删除只删闭区间、区间外行不动、回执与账本不动、删除
不是撤销导入（删后重导同一文件仍被回执挡住）、空区间删 0 行
不报错、非法区间零写盘、预览与干跑严格不写盘、CLI 备份可经
daily-restore 写回还原（删除可逆的唯一落点是事先备份）、
设置页“预警 → 删除 → 恢复备份”闭环接线完整。
多设备水位同步与 52dazi 官方格式一律不动；不联网、不启动 UI。

编号说明：Phase 24 的 ADR 是连续的——190（part1）、191（part2），
本收口为 192。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_transfer import daily_detail_to_dict
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
PART1 = REPO_ROOT / "tests" / "test_phase24_part1_daily_delete.py"
PART2 = REPO_ROOT / "tests" / "test_phase24_part2_daily_delete_qml_entry.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_24c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_24c"] = cli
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


def _db_rows(db: str, start: str, end: str) -> list[tuple]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return [(s.day, s.char, s.char_count) for s in repo.get_daily_range(start, end)]
    finally:
        repo.close()


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestPhase24Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        part1 = _read_adr(190)
        assert "daily-delete" in part1 and "preview_daily_delete" in part1
        part2 = _read_adr(191)
        assert "按日明细删除" in part2 and "previewDailyDetailDelete" in part2
        closure = _read_adr(192)
        assert "完成" in closure and "收口" in closure
        assert "190" in closure and "191" in closure
        # 收口不得谎称未做事项已落地。
        assert "水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1.is_file()
        assert PART2.is_file()


class TestDeleteChainInvariants:
    def test_preview_delete_keeps_outside_rows_receipts_and_ledger(
        self, tmp_path: Path
    ) -> None:
        db = str(tmp_path / "a.db")
        _seed_repo(
            tmp_path,
            "a.db",
            [
                _row("2026-10-01", "的"),
                _row("2026-10-02", "我"),
                _row("2026-10-03", "你"),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            assert repo.apply_daily_import(
                [_row("2026-10-01", "的")], "fp-closure-test", "2026-10-04 00:00:00"
            )
            assert repo.record_daily_export(
                "fp-ledger-closure",
                "2026-10-01",
                "2026-10-01",
                1,
                "2026-10-04 00:00:00",
            )
            receipts_before = repo.list_daily_import_receipts()
            ledger_before = repo.list_daily_export_ledger()
        finally:
            repo.close()
        service = _service(tmp_path, "a.db")
        # 预览只算数不写盘：三天都在。注意回执导入是加法合并，
        # 10-01“的”行由 10 变 20：行数口径（2 行）不受影响。
        preview = service.preview_daily_delete("2026-10-01", "2026-10-02")
        assert preview["existing_rows"] == 2
        assert preview["days_with_rows"] == ["2026-10-01", "2026-10-02"]
        assert _rows(service, "2026-10-01", "2026-10-03") == [
            ("2026-10-01", "的", 20),
            ("2026-10-02", "我", 10),
            ("2026-10-03", "你", 10),
        ]
        # 删除闭区间：两端都删，区间外 10-03 不动。
        report = service.delete_daily_detail_range("2026-10-01", "2026-10-02")
        assert report["deleted"] == 2
        assert _rows(service, "2026-10-01", "2026-10-03") == [("2026-10-03", "你", 10)]
        assert service.list_daily_import_receipts()["entries"] == receipts_before
        assert service.list_daily_export_ledger()["entries"] == ledger_before

    def test_delete_is_not_import_undo(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        incoming = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=3)], "2026-10-01", "2026-10-01"
        )
        service.import_daily_detail(incoming)
        service.delete_daily_detail_range("2026-10-01", "2026-10-01")
        assert _rows(service, "2026-10-01", "2026-10-01") == []
        # 删除只删行、不删导入事实：重导仍被回执挡住。
        again = service.import_daily_detail(incoming)
        assert again["already_imported"] is True
        assert again["applied_rows"] == 0
        assert len(service.list_daily_import_receipts()["entries"]) == 1

    def test_empty_interval_deletes_zero_and_invalid_writes_nothing(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-02", "我")])
        service = _service(tmp_path, "a.db")
        assert (
            service.delete_daily_detail_range("2026-10-01", "2026-10-01")["deleted"]
            == 0
        )
        with pytest.raises(ValueError):
            service.delete_daily_detail_range("2026-10-02", "2026-10-01")
        assert _rows(service, "2026-10-02", "2026-10-02") == [("2026-10-02", "我", 10)]


class TestCliDeleteClosure:
    def test_dry_run_writes_nothing_and_invalid_opens_no_db(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path, "s.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    dry_run=True,
                    backup_to=None,
                )
            )
            == 0
        )
        report = json.loads(capsys.readouterr().out)
        assert report["dry_run"] is True
        assert report["existing_rows"] == 1
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]
        # 非法区间在开库之前拒绝：新库文件都不建。
        fresh = str(tmp_path / "fresh.db")
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-02",
                    end="2026-10-01",
                    db=fresh,
                    dry_run=False,
                    backup_to=None,
                )
            )
            == 2
        )
        assert not (tmp_path / "fresh.db").exists()

    def test_backup_is_the_only_reversibility_path(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        backup = str(tmp_path / "backup.json")
        _seed_repo(
            tmp_path, "s.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    dry_run=False,
                    backup_to=backup,
                )
            )
            == 0
        )
        capsys.readouterr()
        assert _db_rows(db, "2026-10-01", "2026-10-01") == []
        # 备份本身就是 daily-restore 的合法输入：删错可写回还原。
        assert cli._cmd_daily_restore(argparse.Namespace(file=backup, db=db)) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["restored"] == 1
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]


class TestQmlDeleteRestoreLoopWiring:
    def test_delete_card_follows_restore_card_with_backup_loop(self) -> None:
        qml = SECTION.read_text(encoding="utf-8")
        restore_at = qml.index('title: qsTr("按日明细恢复")')
        delete_at = qml.index('title: qsTr("按日明细删除")')
        # 删除卡在恢复卡之后：预警 → 删除 → 恢复备份的闭环顺序。
        assert restore_at < delete_at
        assert "dailyDetailDeleteConfirmDialog" in qml
        assert "回执与账本不动" in qml
        assert "删除不是撤销导入" in qml
        assert "删后重导同一文件仍会被回执挡住" in qml
        # 确认框与状态行双双指明删错的唯一补救：事先备份经恢复卡写回。
        assert "恢复卡" in qml
        assert "删后重导仍会被回执挡住" in qml

    def test_bridge_and_adapter_delete_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyDetailDeletePreviewed",
            "charStatsDailyDetailDeleted",
            "charStatsDailyDetailDeleteFailed",
            "previewCharStatsDailyDetailDelete",
            "deleteCharStatsDailyDetailFrom",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyDetailDeletePreviewed",
            "charStatsDailyDetailDeleted",
            "charStatsDailyDetailDeleteFailed",
            "previewDailyDetailDelete",
            "deleteDailyDetail",
        ):
            assert name in adapter, name
