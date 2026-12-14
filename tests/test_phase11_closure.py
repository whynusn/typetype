"""Phase 11 完成宣告收口门禁（见 ADR-164）。

审计 Phase 11 的既定范围是否全部落地：part1 按日明细离线传输
（ADR-162：纯领域载体 + 回执表 + Service 三路入口 + CLI
daily-export / daily-import）与 part2 设置页 QML 入口（ADR-163：
Adapter 三路方法与五路信号 + Bridge 对话框槽与直写路径槽 +
CharStatsSyncSection 按日明细传输卡片与确认对话框）。本轮不新增
任何统计口径与传输语义：收口门禁用真实 SQLite 库、经
CharStatsAdapter 信号跑通“导出 → 预览 → 导入 → 重复导入
no-op”整条链路，并用 CLI 走通同一载体的第二条路，证明两路
同载体同口径、加法语义与快照 max 语义不混用。不联网、
不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 11 的 ADR 是连续的——162（part1）、
163（part2），本收口为 164。
"""

import importlib.util
import json
import sys
from datetime import date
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

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_11c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_11c"] = cli
_spec.loader.exec_module(cli)


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed_source(service: CharStatsService) -> None:
    # 与 Phase 11-part2 同款种子，全部落在今天：的 10 次 1 错、
    # 我 5 次 0 错。
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    service.flush()


def _rows_of(service: CharStatsService, day: str) -> dict[str, DailyCharStat]:
    return {
        r.char: r
        for r in service._daily_repo.get_daily_range(day, day)  # type: ignore[attr-defined]
    }


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "exported": [],
        "export_failed": [],
        "previewed": [],
        "imported": [],
        "failed": [],
    }
    adapter.charStatsDailyDetailExported.connect(captured["exported"].append)
    adapter.charStatsDailyDetailExportFailed.connect(captured["export_failed"].append)
    adapter.charStatsDailyDetailImportPreviewed.connect(captured["previewed"].append)
    adapter.charStatsDailyDetailImported.connect(captured["imported"].append)
    adapter.charStatsDailyDetailFailed.connect(captured["failed"].append)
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


class TestPhase11Adrs:
    def test_part_adrs_and_closure_adr_exist(self):
        for number, keyword in (
            (162, "按日明细离线传输"),
            (163, "按日明细设置页"),
            (164, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"


class TestDetailChainThroughAdapter:
    def test_export_preview_import_adds_and_repeat_is_noop(self, tmp_path: Path):
        source = _service(tmp_path, "src.db")
        _seed_source(source)
        today = date.today().isoformat()
        source_rows = _rows_of(source, today)

        target = _service(tmp_path, "tgt.db")
        for _ in range(2):
            target.accumulate("的", 250.0, False)
        target.flush()
        target_before = _rows_of(target, today)

        src_adapter = CharStatsAdapter(char_stats_service=source)
        src_adapter._thread_pool = SyncThreadPool()
        src_captured = _capture(src_adapter)
        out = tmp_path / "detail.json"
        src_adapter.exportDailyDetail(str(out), 30)
        assert src_captured["export_failed"] == []
        assert len(src_captured["exported"]) == 1
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["kind"] == "daily-detail"
        assert payload["schema_version"] == 1
        # 载体用原始日行字段：totalMs 必须在场，往返求和才不失真。
        assert all("totalMs" in e for e in payload["entries"])
        # exported_at 是导出时刻的秒级时间戳，两次导出
        # 跨秒即不同（全量实测 flake）；比对前摘掉，
        # 其余载体字段必须逐字一致。
        again = source.export_daily_detail(payload["start_day"], payload["end_day"])
        assert payload.pop("exported_at")
        assert again.pop("exported_at")
        assert payload == again

        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailImport(str(out))
        assert captured["failed"] == []
        preview = captured["previewed"][0]
        assert preview["already_imported"] is False
        assert preview["imported"] == 2
        assert preview["new"] == 1
        # changed 只计已存在行确实变化的行（的）；changed_rows 则列出
        # 全部将变化的行（含新增的我），与 ADR-162 的口径一致。
        assert preview["changed"] == 1
        assert preview["changed_rows"] == sorted([f"{today}:的", f"{today}:我"])
        # 预览不写盘：预览前后目标库严格不变。
        assert _rows_of(target, today).keys() == target_before.keys()
        assert (
            _rows_of(target, today)["的"].char_count == target_before["的"].char_count
        )

        adapter.importDailyDetail(str(out))
        assert captured["failed"] == []
        report = captured["imported"][0]
        assert report["already_imported"] is False
        assert report["applied_rows"] == 2
        after = _rows_of(target, today)
        # 加法语义，不是快照 max 语义：的 2 + 10 = 12，不是 max(2, 10)。
        assert after["的"].char_count == 12
        assert after["我"].char_count == 5
        assert after["的"].total_ms == (
            target_before["的"].total_ms + source_rows["的"].total_ms
        )
        assert after["我"].total_ms == source_rows["我"].total_ms
        totals = target.daily_totals(today, today)
        assert totals[0]["total_keystrokes"] == 17

        # 重复导入是成功的 no-op：预览与导入均报已导入，库严格不变。
        adapter.previewDailyDetailImport(str(out))
        assert captured["previewed"][-1]["already_imported"] is True
        assert captured["previewed"][-1]["changed"] == 0
        assert captured["previewed"][-1]["changed_rows"] == []
        adapter.importDailyDetail(str(out))
        assert captured["imported"][-1]["already_imported"] is True
        assert captured["imported"][-1]["applied_rows"] == 0
        again = _rows_of(target, today)
        assert again["的"].char_count == 12
        assert again["我"].char_count == 5
        assert again["的"].total_ms == after["的"].total_ms

    def test_empty_range_exports_empty_payload_not_failure(self, tmp_path: Path):
        service = _service(tmp_path, "empty.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "empty.json"
        adapter.exportDailyDetail(str(out), 30)
        assert captured["export_failed"] == []
        assert captured["exported"][0]["entry_count"] == 0
        assert json.loads(out.read_text(encoding="utf-8"))["entries"] == []

    def test_export_failure_does_not_touch_import_preview_state(self, tmp_path: Path):
        source = _service(tmp_path, "s2.db")
        _seed_source(source)
        out = tmp_path / "detail2.json"
        _adapter = CharStatsAdapter(char_stats_service=source)
        _adapter._thread_pool = SyncThreadPool()
        _adapter.exportDailyDetail(str(out), 30)
        target = _service(tmp_path, "t2.db")
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewDailyDetailImport(str(out))
        assert len(captured["previewed"]) == 1
        # 导出失败走专用信号：不发 previewed / imported，不清空预览。
        adapter.exportDailyDetail(str(tmp_path / "no-such-dir" / "x.json"), 30)
        assert len(captured["export_failed"]) == 1
        assert len(captured["previewed"]) == 1
        assert captured["imported"] == []
        # 导出失败后同一文件仍可正常导入。
        adapter.importDailyDetail(str(out))
        assert len(captured["imported"]) == 1
        assert captured["imported"][0]["already_imported"] is False

    def test_illegal_file_fails_with_zero_writes(self, tmp_path: Path):
        target = _service(tmp_path, "t3.db")
        _seed_source(target)
        today = date.today().isoformat()
        before = _rows_of(target, today)
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        bad = tmp_path / "bad.json"
        bad.write_text(
            json.dumps({"kind": "daily-detail", "entries": [{"day": "not-a-day"}]}),
            encoding="utf-8",
        )
        adapter.previewDailyDetailImport(str(bad))
        adapter.importDailyDetail(str(bad))
        assert captured["previewed"] == []
        assert captured["imported"] == []
        assert len(captured["failed"]) == 2
        after = _rows_of(target, today)
        assert {c: r.char_count for c, r in after.items()} == {
            c: r.char_count for c, r in before.items()
        }


class TestDetailChainThroughCli:
    def test_cli_export_dryrun_import_duplicate_same_payload(
        self, tmp_path: Path, capsys
    ):
        repo_a = SqliteCharStatsRepository(db_path=str(tmp_path / "a.db"))
        try:
            repo_a.init_db()
            repo_a.add_daily_batch(
                [
                    DailyCharStat(
                        day="2026-10-01",
                        char="的",
                        char_count=10,
                        error_char_count=1,
                        total_ms=2500.0,
                        min_ms=200.0,
                        max_ms=300.0,
                    ),
                    DailyCharStat(
                        day="2026-10-02",
                        char="是",
                        char_count=3,
                        error_char_count=0,
                        total_ms=1200.0,
                        min_ms=400.0,
                        max_ms=400.0,
                    ),
                ]
            )
        finally:
            repo_a.close()
        repo_b = SqliteCharStatsRepository(db_path=str(tmp_path / "b.db"))
        try:
            repo_b.init_db()
        finally:
            repo_b.close()
        out = tmp_path / "cli-detail.json"
        assert (
            cli.main(
                [
                    "daily-export",
                    "--db",
                    str(tmp_path / "a.db"),
                    "--out",
                    str(out),
                    "--start",
                    "2026-10-01",
                    "--end",
                    "2026-10-02",
                ]
            )
            == 0
        )
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["kind"] == "daily-detail" and len(data["entries"]) == 2
        # CLI 载体与 Adapter 载体同口径：可直接由 Service 读回。
        assert (
            cli.main(
                [
                    "daily-import",
                    "--file",
                    str(out),
                    "--db",
                    str(tmp_path / "b.db"),
                    "--dry-run",
                ]
            )
            == 0
        )
        dry = json.loads(capsys.readouterr().out)
        assert dry["already_imported"] is False and dry["new"] == 2
        assert cli.main(["daily", "--db", str(tmp_path / "b.db")]) == 0
        assert json.loads(capsys.readouterr().out) == []
        assert (
            cli.main(
                ["daily-import", "--file", str(out), "--db", str(tmp_path / "b.db")]
            )
            == 0
        )
        imported = json.loads(capsys.readouterr().out)
        assert imported["applied_rows"] == 2
        assert imported["already_imported"] is False
        assert (
            cli.main(
                ["daily-import", "--file", str(out), "--db", str(tmp_path / "b.db")]
            )
            == 0
        )
        duplicate = json.loads(capsys.readouterr().out)
        assert duplicate["already_imported"] is True
        assert duplicate["applied_rows"] == 0
        assert cli.main(["daily", "--db", str(tmp_path / "b.db")]) == 0
        totals = json.loads(capsys.readouterr().out)
        assert {t["day"]: t["total_keystrokes"] for t in totals} == {
            "2026-10-01": 10,
            "2026-10-02": 3,
        }


class TestClosureStaticContract:
    def test_qml_card_dialog_and_failure_isolation(self):
        text = SECTION.read_text(encoding="utf-8")
        assert "按日明细传输" in text
        assert "dailyDetailDaysSpinBox" in text
        assert "exportCharStatsDailyDetail(dailyDetailDaysSpinBox.value)" in text
        assert "previewCharStatsDailyDetailImport()" in text
        assert "dailyDetailConfirmDialog" in text
        assert "importCharStatsDailyDetailImportFrom(pendingDailyDetailPath)" in text
        # 确认对话框必须明示加法不可撤销；Phase 21-part1（ADR-184）
        # 起不再说“不设备份”——导错后的补救是恢复卡，对话框须
        # 指明该补救路径。
        assert "无法撤销" in text
        assert "按日明细恢复" in text
        # 已导入文件不弹对话框：预览处理器里 already_imported 分支
        # 必须在 open() 之前 return。
        body = _handler_body(text, "onCharStatsDailyDetailImportPreviewed")
        assert "already_imported" in body
        assert body.index("return") < body.index("dailyDetailConfirmDialog.open()")
        # 导出失败处理器只改状态行，不碰导入预览与确认对话框。
        export_failed = _handler_body(text, "onCharStatsDailyDetailExportFailed")
        assert "dailyDetailConfirmDialog" not in export_failed
        assert "pendingDailyDetail" not in export_failed
        for handler in (
            "onCharStatsDailyDetailExported",
            "onCharStatsDailyDetailExportFailed",
            "onCharStatsDailyDetailImportPreviewed",
            "onCharStatsDailyDetailImported",
            "onCharStatsDailyDetailFailed",
        ):
            assert handler in text
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyDetailExported",
            "charStatsDailyDetailExportFailed",
            "charStatsDailyDetailImportPreviewed",
            "charStatsDailyDetailImported",
            "charStatsDailyDetailFailed",
        ):
            assert name in adapter_text
            assert name in bridge_text

    def test_page_and_qmldir_unchanged(self):
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_closure_adr_states_watermark_still_open(self):
        text = _read_adr(164)
        assert "多设备水位同步" in text
        assert "后续" in text
