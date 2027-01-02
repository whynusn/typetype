"""按日明细删除设置页入口（Phase 24-part2，见 ADR-191）。

把 CLI daily-delete（ADR-190）接到设置页：Adapter 新增
previewDailyDetailDelete / deleteDailyDetail 与
deletePreviewed / deleted / deleteFailed 三路信号，Bridge
转发信号并提供 previewCharStatsDailyDetailDelete /
deleteCharStatsDailyDetailFrom 两个槽（日期由 QML 文本框
传入，无需文件对话框），CharStatsSyncSection.qml 在恢复卡
后新增“按日明细删除”卡片（起止日期框 + 预览按钮 + 状态行）
与确认对话框（区间 + 现有行数 + 有记录的天 + 回执账本不动
+ 删前备份提示）。Service 层方法本身已由 part1 覆盖，本轮
只测新增的 Adapter / Bridge / QML 接线与删除语义在 QML
入口上的复现：只删闭区间、区间外行不动、回执不动且删后
重导同一文件仍被回执挡住、非法区间零写盘、无日仓能力时
预览退化为 daily_repository=False 而删除走 failed。
不联网、不启动 UI。
"""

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
ADR = REPO_ROOT / "docs" / "decisions" / "191-phase24-daily-delete-qml-entry.md"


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
    captured: dict[str, list] = {"previewed": [], "deleted": [], "failed": []}
    adapter.charStatsDailyDetailDeletePreviewed.connect(captured["previewed"].append)
    adapter.charStatsDailyDetailDeleted.connect(captured["deleted"].append)
    adapter.charStatsDailyDetailDeleteFailed.connect(captured["failed"].append)
    return captured


class TestAdapterDelete:
    def test_no_service_fails(self) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailDelete("2026-10-01", "2026-10-01")
        adapter.deleteDailyDetail("2026-10-01", "2026-10-01")
        assert captured["previewed"] == []
        assert captured["deleted"] == []
        assert len(captured["failed"]) == 2
        assert all("不可用" in message for message in captured["failed"])

    def test_preview_and_delete_round_trip_keeps_outside_rows(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path, "a.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailDelete("2026-10-01", "2026-10-01")
        assert captured["failed"] == []
        assert len(captured["previewed"]) == 1
        preview = captured["previewed"][0]
        assert preview["start_day"] == "2026-10-01"
        assert preview["end_day"] == "2026-10-01"
        assert preview["existing_rows"] == 1
        assert preview["days_with_rows"] == ["2026-10-01"]
        assert preview["daily_repository"] is True
        # 预览不写盘：区间外行与区间行都在。
        assert _rows(service, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]
        adapter.deleteDailyDetail("2026-10-01", "2026-10-01")
        assert len(captured["deleted"]) == 1
        assert captured["deleted"][0]["deleted"] == 1
        assert _rows(service, "2026-10-01", "2026-10-02") == [("2026-10-02", "我", 10)]

    def test_delete_keeps_receipts_and_reimport_stays_blocked(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        incoming = daily_detail_to_dict(
            [_row("2026-10-01", "的", count=3)], "2026-10-01", "2026-10-01"
        )
        service.import_daily_detail(incoming)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.deleteDailyDetail("2026-10-01", "2026-10-01")
        assert captured["failed"] == []
        assert captured["deleted"][0]["deleted"] == 1
        assert _rows(service, "2026-10-01", "2026-10-01") == []
        receipts = service.list_daily_import_receipts()
        assert receipts["receipt_supported"] is True
        assert len(receipts["entries"]) == 1
        again = service.import_daily_detail(incoming)
        assert again["already_imported"] is True
        assert again["applied_rows"] == 0

    def test_invalid_interval_fails_without_writing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailDelete("2026-10-02", "2026-10-01")
        adapter.deleteDailyDetail("2026-10-02", "2026-10-01")
        assert captured["previewed"] == []
        assert captured["deleted"] == []
        assert len(captured["failed"]) == 2
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_no_daily_repo_preview_degrades_and_delete_fails(
        self, tmp_path: Path
    ) -> None:
        # part1 同款手法：日仓置空时预览退化为 daily_repository=False
        # （QML 据此不弹确认对话框），删除则因无日仓走 failed。
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        service._daily_repo = None  # type: ignore[assignment]
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailDelete("2026-10-01", "2026-10-01")
        adapter.deleteDailyDetail("2026-10-01", "2026-10-01")
        assert len(captured["previewed"]) == 1
        assert captured["previewed"][0]["daily_repository"] is False
        assert captured["deleted"] == []
        assert len(captured["failed"]) == 1

    def test_repo_without_replace_capability_delete_fails(self) -> None:
        # Noop 仓已实现日读协议（预览可读、daily_repository 为 True），
        # 但无 replace_daily_range：删除走 failed 且零写盘。
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailDelete("2026-10-01", "2026-10-01")
        adapter.deleteDailyDetail("2026-10-01", "2026-10-01")
        assert len(captured["previewed"]) == 1
        assert captured["previewed"][0]["daily_repository"] is True
        assert captured["deleted"] == []
        assert len(captured["failed"]) == 1


class TestStaticWiring:
    def test_qml_card_dialog_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "按日明细删除" in text
        assert "预览明细删除" in text
        assert "previewCharStatsDailyDetailDelete(" in text
        assert "dailyDetailDeleteConfirmDialog" in text
        assert (
            "deleteCharStatsDailyDetailFrom(pendingDailyDetailDeleteStartDay, pendingDailyDetailDeleteEndDay)"
            in text
        )
        assert "onCharStatsDailyDetailDeletePreviewed" in text
        assert "onCharStatsDailyDetailDeleted" in text
        assert "onCharStatsDailyDetailDeleteFailed" in text
        # 确认框必须同时说清三点：回执账本不动、不是撤销导入、
        # 删错只能靠事先备份经恢复卡写回。
        assert "回执与账本不动" in text
        assert "恢复卡" in text

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        service = SERVICE.read_text(encoding="utf-8")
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
        for name in ("preview_daily_delete", "delete_daily_detail_range"):
            assert name in service, name

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        assert "Phase 24-part2" in ADR.read_text(encoding="utf-8")
