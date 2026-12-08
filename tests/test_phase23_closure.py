"""Phase 23 完成宣告收口门禁（见 ADR-189）。

审计 Phase 23 的既定范围是否全部落地：Phase 23 只有 part1
（ADR-188：回执同事务记实际行区间 + 旧库幂等迁移补列 +
Service 预览 / CLI 干跑的非阻塞重叠预警 + 设置页确认框预警行）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
收口门禁把 part1 的不变量锁死为自动化测试——区间闭区间边界、
区间取自行不取声明、多回执链式预警、已导入文件永不预警、
旧行未知区间永不伪造重叠、预览与干跑严格不写盘、预警只提示
不拦截（Service / CLI / QML 三面一致）、QML 超 20 天截断。
重叠预警不是 double-count 证明，更不是多设备水位同步：回执不记
设备来源，无法区分“另一台设备的正常数据”与“同一设备的重复
导出”，故预警到此为止，拦截与水位同步均不在本 Phase 立项；
52dazi 官方格式仍待用户决策，一律不动。不联网、不启动 UI。

编号说明：Phase 23 的 ADR 是连续的——188（part1），本收口为 189。
"""

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_transfer import (
    daily_detail_to_dict,
    receipt_overlap_days,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PART1 = REPO_ROOT / "tests" / "test_phase23_part1_daily_import_overlap.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_23c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_23c"] = cli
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


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _payload(rows: list[DailyCharStat], start: str, end: str) -> dict:
    return daily_detail_to_dict(rows, start, end)


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestPhase23Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        part1 = _read_adr(188)
        assert "重叠" in part1 and "不拦截" in part1
        closure = _read_adr(189)
        assert "完成" in closure and "收口" in closure
        assert "188" in closure
        # 收口不得把预警升级为拦截，也不得谎称水位同步已落地。
        assert "不拦截" in closure
        assert "水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1.is_file()


class TestInclusiveIntervalBoundaries:
    def test_interval_endpoints_are_inclusive(self) -> None:
        days, count = receipt_overlap_days(
            ["2026-09-30", "2026-10-01", "2026-10-03", "2026-10-04"],
            [("2026-10-01", "2026-10-03")],
        )
        # 起止两端都算重叠，区间外一天都不算。
        assert days == ["2026-10-01", "2026-10-03"]
        assert count == 1

    def test_single_day_receipt_matches_only_that_day(self) -> None:
        days, count = receipt_overlap_days(
            ["2026-10-01", "2026-10-02"],
            [("2026-10-01", "2026-10-01")],
        )
        assert days == ["2026-10-01"]
        assert count == 1


class TestIntervalComesFromRowsNotDeclaration:
    def test_sparse_rows_do_not_extend_receipt_interval(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        # 声明区间 10-01..10-05，但实际行只有 10-02 与 10-04。
        service.import_daily_detail(
            _payload(
                [_row("2026-10-02", "的"), _row("2026-10-04", "我")],
                "2026-10-01",
                "2026-10-05",
            )
        )
        entry = service.list_daily_import_receipts()["entries"][0]
        assert entry["start_day"] == "2026-10-02"
        assert entry["end_day"] == "2026-10-04"
        # 声明区间的空白天（10-01、10-05）不得伪造重叠。
        preview = service.preview_daily_import(
            _payload(
                [_row("2026-10-01", "你"), _row("2026-10-05", "他")],
                "2026-10-01",
                "2026-10-05",
            )
        )
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0
        # 区间内的空白天（10-03）同样是行区间覆盖，算重叠。
        preview = service.preview_daily_import(
            _payload([_row("2026-10-03", "你")], "2026-10-03", "2026-10-03")
        )
        assert preview["overlap_days"] == ["2026-10-03"]
        assert preview["overlap_receipt_count"] == 1


class TestMultiReceiptChain:
    def test_two_receipts_chain_and_third_import_still_applies(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        service.import_daily_detail(
            _payload(
                [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
                "2026-10-01",
                "2026-10-02",
            )
        )
        second = _payload(
            [_row("2026-10-02", "我", count=7), _row("2026-10-03", "你")],
            "2026-10-02",
            "2026-10-03",
        )
        preview = service.preview_daily_import(second)
        assert preview["overlap_days"] == ["2026-10-02"]
        assert preview["overlap_receipt_count"] == 1
        # 预警不拦截：第二份照常导入。
        imported = service.import_daily_detail(second)
        assert imported["already_imported"] is False
        assert imported["applied_rows"] == 2
        # 第三份横跨两份既往回执：三天全重叠、命中两条回执。
        third = _payload(
            [
                _row("2026-10-01", "的", count=3),
                _row("2026-10-02", "我", count=3),
                _row("2026-10-03", "你", count=3),
            ],
            "2026-10-01",
            "2026-10-03",
        )
        preview = service.preview_daily_import(third)
        assert preview["overlap_days"] == ["2026-10-01", "2026-10-02", "2026-10-03"]
        assert preview["overlap_receipt_count"] == 2
        imported = service.import_daily_detail(third)
        assert imported["applied_rows"] == 3
        assert len(service.list_daily_import_receipts()["entries"]) == 3


class TestAlreadyImportedNeverWarns:
    def test_repreview_of_imported_file_stays_silent_after_overlap(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        first = _payload(
            [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
            "2026-10-01",
            "2026-10-02",
        )
        service.import_daily_detail(first)
        service.import_daily_detail(
            _payload(
                [_row("2026-10-02", "我", count=7), _row("2026-10-03", "你")],
                "2026-10-02",
                "2026-10-03",
            )
        )
        # 第一份的天与第二份回执重叠，但重预览第一份仍是 no-op，不预警。
        preview = service.preview_daily_import(first)
        assert preview["already_imported"] is True
        assert preview["changed"] == 0
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0
        # 重导入同样是 no-op，库严格不变。
        again = service.import_daily_detail(first)
        assert again["already_imported"] is True
        assert again["applied_rows"] == 0


class TestLegacyUnknownNeverFakes:
    def test_legacy_row_stays_unknown_beside_a_real_receipt(
        self, tmp_path: Path
    ) -> None:
        db_path = tmp_path / "legacy.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE daily_import_receipts ("
            "fingerprint TEXT PRIMARY KEY, "
            "imported_at TEXT NOT NULL DEFAULT '', "
            "row_count INTEGER NOT NULL DEFAULT 0)"
        )
        conn.execute(
            "INSERT INTO daily_import_receipts VALUES ('oldfp', '2026-10-01', 3)"
        )
        conn.commit()
        conn.close()
        service = _service(tmp_path, "legacy.db")
        service.import_daily_detail(
            _payload([_row("2026-10-05", "你")], "2026-10-05", "2026-10-05")
        )
        # 只撞旧行未知区间：不伪造重叠。
        preview = service.preview_daily_import(
            _payload([_row("2026-10-01", "的")], "2026-10-01", "2026-10-01")
        )
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0
        # 撞真实回执：只计真实那一条，旧行不计入。
        preview = service.preview_daily_import(
            _payload(
                [_row("2026-10-01", "的"), _row("2026-10-05", "你", count=2)],
                "2026-10-01",
                "2026-10-05",
            )
        )
        assert preview["overlap_days"] == ["2026-10-05"]
        assert preview["overlap_receipt_count"] == 1


class TestPreviewAndDryRunWriteNothing:
    def test_service_preview_and_cli_dry_run_leave_db_untouched(
        self, tmp_path: Path, capsys
    ) -> None:
        db = str(tmp_path / "b.db")
        first = tmp_path / "first.json"
        first.write_text(
            json.dumps(
                _payload(
                    [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
                    "2026-10-01",
                    "2026-10-02",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert cli.main(["daily-import", "--file", str(first), "--db", db]) == 0
        capsys.readouterr()
        second = tmp_path / "second.json"
        second.write_text(
            json.dumps(
                _payload(
                    [_row("2026-10-02", "我", count=7), _row("2026-10-03", "你")],
                    "2026-10-02",
                    "2026-10-03",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert (
            cli.main(["daily-import", "--file", str(second), "--db", db, "--dry-run"])
            == 0
        )
        dry = json.loads(capsys.readouterr().out)
        assert dry["overlap_days"] == ["2026-10-02"]
        assert dry["overlap_receipt_count"] == 1
        # 干跑后回执仍只有第一条；再真实导入才记第二条，且报告含重叠。
        assert cli.main(["daily-import-receipts", "--db", db]) == 0
        assert len(json.loads(capsys.readouterr().out)["entries"]) == 1
        assert cli.main(["daily-import", "--file", str(second), "--db", db]) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["applied_rows"] == 2
        assert report["overlap_days"] == ["2026-10-02"]


class TestQmlOverlapWiring:
    def test_confirm_dialog_wiring_and_truncation(self) -> None:
        qml = SECTION.read_text(encoding="utf-8")
        assert "pendingDailyDetailOverlapText" in qml
        assert "data.overlap_days" in qml
        # 已导入文件提前返回时清空旧预警，防止残留到下一次确认框。
        assert 'pendingDailyDetailOverlapText = ""' in qml
        # 超 20 天截断：展示前 20 天并注明总天数。
        assert "overlap.slice(0, 20)" in qml
        assert "等 %1 天" in qml
        assert "确认这不是同一设备的重复导出" in qml
