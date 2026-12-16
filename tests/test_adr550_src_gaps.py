"""ADR-550：两处近失模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-549 轮，hidden_files/coverage_adr549_src.txt）：
- domain/services/char_stats_service.py 87%（454 句 / 34 缺失 / 32 未走完弧）：
  __init__ 显式日仓（111 行）、accumulate / get_slow_entries 日志守卫
  （167、1121 行）、warm_chars 整方法（175-182 行）、flush / flush_async
  路径（203->207、212、220-223、227->229、229->exit）、直通 get_weakest_chars
  （238 行）与无日仓退化（348、428、456、632、744、783、816 行）、
  守卫导出 / 记账退化（543->553、591 行）、预览 / 导入退化
  （684->669、707->716、709->708、760-761 行）、增量确认非法输入
  （917、921、926 行）、空快照导入（962->966 行）、慢字堆
  （1049->1048、1051->1048、1055-1056、1073->1072、1102->1101、
  1174-1175 行）。1164->1162 弧严格不可达（见 ADR-550），不写测试。
- ott_sdk/registry.py 86%（226 句 / 29 缺失 / 15 未走完弧）：_parse_hub
  形状校验（155、158、172、182、189、198 行）、signature_status 验签异常
  （234-235 行）、claims 日期非规范形式（291 行）、parse 根与枚举校验
  （316、329、331、333 行）、trust 形状校验（382、385、388 行）、
  默认抓取（465-476 行）、fetch trust-required 拒收坏签名（500 行）。
- ott_sdk/manifest.py 99%（215 句 / 1 缺失）：末尾 return None（382 行）
  已证严格不可达（见 ADR-550），不写测试。
- ott_sdk/normalize.py 99%（132 句 / 1 缺失）：155 行已证严格不可达
  （见 ADR-550），不写测试。

生产代码一字未动。
"""

from __future__ import annotations

import copy
import json
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.domain.services import char_stats_service as css_mod
from src.backend.domain.services.char_daily_transfer import daily_detail_to_dict
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.char_stats_sync import snapshot_to_dict
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat
from src.backend.ott_sdk import registry as _registry_module
from src.backend.ott_sdk.registry import (
    MAX_REGISTRY_BYTES,
    RegistryError,
    default_fetch_registry_json,
    fetch_registry_index,
    parse_registry_index,
    signature_status,
)

DAY = "2026-12-05"
PUBKEY = "8b8392d551ddb45173db18ceb076d8cbb0eb46990b91a33a60b51edb45900335"


def _service(tmp_path: Path, **kwargs) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "stats.db"))
    return CharStatsService(repository=repo, **kwargs)


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


class _FakeExecutor:
    """异步执行器替身：立即执行提交的任务，并记录提交次数。"""

    def __init__(self):
        self.submitted: list = []

    def submit(self, fn):
        self.submitted.append(fn)
        fn()


class _DailyOnlyRepo:
    """只实现日协议 + 账本读；刻意不实现记账 / 回执 / 恢复方法。

    供 543->553、591、707->716、760-761 用：sqlite 与 Noop 都不满足
    “有账本读、无记账写”的组合，必须用此替身才能卡进退化分支。
    """

    def __init__(self):
        self.rows: list[DailyCharStat] = []
        self.ledger: list[dict] = []

    def add_daily_batch(self, stats: list[DailyCharStat]) -> None:
        for stat in stats:
            for row in self.rows:
                if row.day == stat.day and row.char == stat.char:
                    row.add(stat)
                    break
            else:
                self.rows.append(
                    DailyCharStat(
                        day=stat.day,
                        char=stat.char,
                        char_count=stat.char_count,
                        error_char_count=stat.error_char_count,
                        total_ms=stat.total_ms,
                        min_ms=stat.min_ms,
                        max_ms=stat.max_ms,
                    )
                )

    def get_daily_range(self, start: str, end: str) -> list[DailyCharStat]:
        return [row for row in self.rows if start <= row.day <= end]

    def list_daily_export_ledger(self) -> list[dict]:
        return [dict(entry) for entry in self.ledger]


class _DailyOnlyRepoWithBadReceiptLister(_DailyOnlyRepo):
    """_DailyOnlyRepo 变体：回执表里混入一条非 dict 行（709->708）。"""

    def list_daily_import_receipts(self) -> list:
        return ["not-a-dict"]


def _daily_row(**overrides) -> DailyCharStat:
    row = {
        "day": DAY,
        "char": "的",
        "char_count": 10,
        "error_char_count": 1,
        "total_ms": 1000.0,
        "min_ms": 100.0,
        "max_ms": 500.0,
    }
    row.update(overrides)
    return DailyCharStat(**row)


def _daily_payload(rows: list[DailyCharStat]) -> dict:
    return daily_detail_to_dict(rows, DAY, DAY)


def _sample_index() -> dict:
    return {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "io.example.ott-registry",
        "name": "Example Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "maintainer": {"name": "Example"},
        "hubs": [
            {
                "repo_id": "io.example.hub-a",
                "name": "Hub A",
                "manifest_url": "https://example.org/a/ott-repo.json",
                "pubkey_fingerprint": PUBKEY,
                "status": "active",
                "description": "Active hub",
                "tags": ["quotes"],
                "languages": ["zh"],
                "mirrors": ["https://cdn.example.org/a/ott-repo.json"],
                "endorsements": [],
                "maintainer": {"name": "Alice"},
            },
            {
                "repo_id": "io.example.hub-b",
                "name": "Hub B",
                "manifest_url": "https://example.org/b/ott-repo.json",
                "pubkey_fingerprint": "0" * 64,
                "status": "unmaintained",
                "description": "Old hub",
                "tags": [],
                "endorsements": [
                    {"endorser_repo_id": "io.example.hub-a", "signature": "a" * 128}
                ],
            },
            {
                "repo_id": "io.example.hub-c",
                "name": "Hub C",
                "manifest_url": "https://example.org/c/ott-repo.json",
                "pubkey_fingerprint": "f" * 64,
                "status": "suspended",
                "description": "Suspended hub",
            },
        ],
        "trust": {"pubkey": PUBKEY, "required": False},
    }


def _canonical_bytes(data: dict) -> bytes:
    body = {k: v for k, v in data.items() if k != "trust"}
    return json.dumps(
        body, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def _sign(data: dict) -> tuple[str, str]:
    """用临时密钥签发；返回 (pubkey_hex, signature_hex)。"""
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes_raw().hex()
    sig = key.sign(_canonical_bytes(data)).hex()
    return pub, sig


def _claim(**overrides) -> dict:
    claim = {
        "repo_id": "io.example.hub-a",
        "source_id": "hitokoto",
        "claimed_by": "whynusn",
        "since": "2026-11-24",
    }
    claim.update(overrides)
    return claim


class TestExplicitDailyRepo:
    def test_explicit_daily_repository_is_adopted(self, tmp_path: Path) -> None:
        """111 行：显式传入 daily_repository 时直接采用（不走复用分支）。"""
        fake = _DailyOnlyRepo()
        service = _service(tmp_path, daily_repository=fake)
        assert service._daily_repo is fake
        service.accumulate("的", 100.0, False)
        service.flush()
        assert [row.char for row in fake.get_daily_range(_today(), _today())] == ["的"]


class TestLogDebugGuard:
    def test_accumulate_debug_log_when_enabled(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """167 行：log_debug_enabled 为真时 accumulate 写调试日志。"""
        calls: list[str] = []
        monkeypatch.setattr(css_mod, "log_debug_enabled", lambda: True)
        monkeypatch.setattr(css_mod, "log_debug", calls.append)
        service = _service(tmp_path)
        service.accumulate("的", 100.0, False)
        assert service._session_cache["的"].char_count == 1
        assert len(calls) == 1
        assert "accumulate" in calls[0]

    def test_get_slow_entries_debug_log_when_enabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """1121 行：log_debug_enabled 为真时 get_slow_entries 写调试日志。"""
        calls: list[str] = []
        monkeypatch.setattr(css_mod, "log_debug_enabled", lambda: True)
        monkeypatch.setattr(css_mod, "log_debug", calls.append)
        service = CharStatsService(repository=NoopCharStatsRepository())
        service._session_cache["马"] = CharStat(char="马", total_ms=1200, char_count=1)
        service._session_dirty.add("马")
        result = service.get_slow_entries("马", threshold_ms=500)
        assert result == [("马", 1.2)]
        # 只有 1121 行守卫内的那条日志含 slow_positions=，其余无守卫
        # 调用（phrase_ranges / phrase word / result）都不含它。
        assert any("slow_positions=" in call for call in calls)


class TestWarmChars:
    def test_empty_list_returns_early(self, tmp_path: Path) -> None:
        """175-176 行：空列表早退，不动缓存。"""
        service = _service(tmp_path)
        service.warm_chars([])
        assert service._cache == {}

    def test_miss_fills_blank_stat(self, tmp_path: Path) -> None:
        """180-182 行：未命中补空白 CharStat。"""
        service = _service(tmp_path)
        service.warm_chars(["的", "打"])
        assert service._cache["的"].char_count == 0
        assert service._cache["打"].char_count == 0

    def test_hit_loads_persisted_row(self, tmp_path: Path) -> None:
        """177-179 行：已持久化行经 get_batch 进缓存。"""
        first = _service(tmp_path)
        first.accumulate("的", 100.0, False)
        first.flush()
        second = _service(tmp_path)
        second.warm_chars(["的"])
        assert second._cache["的"].char_count == 1


class TestFlushPaths:
    def test_flush_daily_only_when_cumulative_clean(self, tmp_path: Path) -> None:
        """203->207 弧：_dirty 为空、日待落库行非空时只写日行。

        公开 API 达不到该状态（accumulate 同时填两集），白盒往
        _daily_pending 里 seeding 一行。
        """
        service = _service(tmp_path)
        service._daily_pending[(DAY, "的")] = _daily_row(char_count=3)
        service.flush()
        rows = service._daily_repo.get_daily_range(DAY, DAY)
        assert [(row.char, row.char_count) for row in rows] == [("的", 3)]
        assert service._daily_pending == {}

    def test_flush_async_idle_returns_early(self, tmp_path: Path) -> None:
        """212 行：_dirty 与 _daily_pending 双空时直接返回。"""
        service = _service(tmp_path)
        service.flush_async()
        assert service._daily_pending == {}

    def test_flush_async_with_executor(self, tmp_path: Path) -> None:
        """有执行器时累计与日行经执行器写盘（ADR-675 起合并为
        一个在途批次任务，认领保证日行加法只执行一次）。"""
        executor = _FakeExecutor()
        service = _service(tmp_path, async_executor=executor)
        service.accumulate("的", 100.0, False)
        service.flush_async()
        assert len(executor.submitted) == 1
        assert service._repo.get("的") is not None
        assert service._daily_repo.get_daily_range(_today(), _today()) != []

    def test_flush_async_with_executor_daily_only(self, tmp_path: Path) -> None:
        """220->222 弧：有执行器、累计脏集为空时跳过 save_batch 提交。"""
        executor = _FakeExecutor()
        service = _service(tmp_path, async_executor=executor)
        service._daily_pending[(DAY, "的")] = _daily_row(char_count=3)
        service.flush_async()
        assert len(executor.submitted) == 1
        rows = service._daily_repo.get_daily_range(DAY, DAY)
        assert [(row.char, row.char_count) for row in rows] == [("的", 3)]

    def test_flush_async_with_executor_no_daily_repo(self, tmp_path: Path) -> None:
        """222->exit 弧：有执行器、日仓缺失时跳过日行提交。"""
        executor = _FakeExecutor()
        service = _service(tmp_path, async_executor=executor)
        service.accumulate("的", 100.0, False)
        service._daily_repo = None
        service.flush_async()
        assert len(executor.submitted) == 1
        assert service._repo.get("的") is not None

    def test_flush_async_daily_only_when_cumulative_clean(self, tmp_path: Path) -> None:
        """227->229 弧：无执行器、_dirty 为空时跳过 save_batch、只写日行。"""
        service = _service(tmp_path)
        service._daily_pending[(DAY, "的")] = _daily_row(char_count=3)
        service.flush_async()
        rows = service._daily_repo.get_daily_range(DAY, DAY)
        assert [(row.char, row.char_count) for row in rows] == [("的", 3)]

    def test_flush_async_without_daily_repo_exits(self, tmp_path: Path) -> None:
        """229->exit 弧：有累计脏行、无待落库日行（且无日仓）时直接退出。"""
        service = _service(tmp_path)
        service._daily_repo = None
        service.accumulate("的", 100.0, False)
        service.flush_async()
        assert service._repo.get("的") is not None


class TestWeakestAndNoDailyRepo:
    def test_get_weakest_chars_forwards_to_repo(self, tmp_path: Path) -> None:
        """238 行：纯转发，n / sort_mode / weights 原样透传。"""
        service = _service(tmp_path)
        for _ in range(3):
            service.accumulate("错", 100.0, True)
        for _ in range(6):
            service.accumulate("的", 100.0, False)
        service.flush()
        # 空库时两边都是 []，断言会空洞；先落库再比对透传。
        assert service.get_weakest_chars(3) == service._repo.get_chars_by_sort(
            "error_rate", None, 3
        )
        assert service.get_weakest_chars(
            3, sort_mode="error_count"
        ) == service._repo.get_chars_by_sort("error_count", None, 3)
        assert service.get_weakest_chars(3, sort_mode="error_count") != []
        weights = {"error_rate": 1.0, "total_count": 0.5, "error_count": 0.5}
        assert service.get_weakest_chars(
            3, sort_mode="weighted", weights=weights
        ) == service._repo.get_chars_by_sort("weighted", weights, 3)

    def test_no_daily_repo_reads_degrade(self, tmp_path: Path) -> None:
        """348、428、456 行：日仓置空后只读方法退化为空结构、不抛错。"""
        service = _service(tmp_path)
        service._daily_repo = None
        comparison = service.daily_range_comparison(
            "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"
        )
        assert isinstance(comparison, dict)
        assert service.list_daily_export_ledger() == {
            "ledger_supported": False,
            "entries": [],
        }
        assert service.list_daily_import_receipts() == {
            "receipt_supported": False,
            "entries": [],
        }

    def test_no_daily_repo_preview_reports_unavailable(self, tmp_path: Path) -> None:
        """632、783 行：日仓置空后预览报告 daily_repository 为 False。"""
        service = _service(tmp_path)
        service._daily_repo = None
        payload = _daily_payload([_daily_row(char_count=2)])
        assert service.preview_daily_import(payload)["daily_repository"] is False
        assert service.preview_daily_restore(payload)["daily_repository"] is False

    def test_no_daily_repo_import_and_restore_raise(self, tmp_path: Path) -> None:
        """744、816 行：日仓置空后导入 / 恢复抛 ValueError。"""
        service = _service(tmp_path)
        service._daily_repo = None
        payload = _daily_payload([_daily_row(char_count=2)])
        with pytest.raises(ValueError):
            service.import_daily_detail(payload)
        with pytest.raises(ValueError):
            service.restore_daily_detail(payload)


class TestGuardedExportWithoutRecorder:
    def test_guarded_export_records_nothing(self, tmp_path: Path) -> None:
        """543->553 弧：有账本读、无记账写时守卫导出照常产出、不记账。"""
        fake = _DailyOnlyRepo()
        service = _service(tmp_path, daily_repository=fake)
        assert service._daily_repo is fake
        service.accumulate("的", 100.0, False)
        service.flush()
        today = _today()
        result = service.export_daily_detail_guarded(today, today)
        assert result["exported"] is True
        assert result["recorded"] is False
        assert result["ledger_supported"] is True

    def test_record_daily_export_reports_no_recorder(self, tmp_path: Path) -> None:
        """591 行：无记账能力时补记返回 recorded=False。"""
        fake = _DailyOnlyRepo()
        service = _service(tmp_path, daily_repository=fake)
        service.accumulate("的", 100.0, False)
        service.flush()
        today = _today()
        result = service.record_daily_export(today, today)
        assert result["recorded"] is False
        assert result["ledger_supported"] is False


class TestPreviewImportDegraded:
    def test_preview_zero_row_reports_no_change(self, tmp_path: Path) -> None:
        """684->669 弧：全零 incoming 行合并后五字段全等，不进 changed_rows。"""
        service = _service(tmp_path)
        service._repo.add_daily_batch([_daily_row()])
        payload = _daily_payload([DailyCharStat(day=DAY, char="的")])
        preview = service.preview_daily_import(payload)
        assert preview["changed"] == 0
        assert preview["changed_rows"] == []
        assert preview["merged"] == 1

    def test_preview_without_receipt_lister(self, tmp_path: Path) -> None:
        """707->716 弧：日仓无 list_daily_import_receipts 时重叠表为空。"""
        fake = _DailyOnlyRepo()
        service = _service(tmp_path, daily_repository=fake)
        payload = _daily_payload([_daily_row(char_count=2)])
        preview = service.preview_daily_import(payload)
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0
        assert preview["changed_rows"] == [f"{DAY}:的"]

    def test_preview_receipt_row_not_dict_skipped(self, tmp_path: Path) -> None:
        """709->708 弧：回执表里非 dict 行被跳过、继续循环。"""
        fake = _DailyOnlyRepoWithBadReceiptLister()
        service = _service(tmp_path, daily_repository=fake)
        payload = _daily_payload([_daily_row(char_count=2)])
        preview = service.preview_daily_import(payload)
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0

    def test_import_without_apply_falls_back_to_batch(self, tmp_path: Path) -> None:
        """760-761 行：无 apply_daily_import 时退化为直接加法合并。"""
        fake = _DailyOnlyRepo()
        service = _service(tmp_path, daily_repository=fake)
        payload = _daily_payload([_daily_row(char_count=2)])
        result = service.import_daily_detail(payload)
        assert result["receipt_guarded"] is False
        assert result["applied_rows"] == 1
        assert [(row.char, row.char_count) for row in fake.rows] == [("的", 2)]


class TestConfirmDeltaValidation:
    @pytest.mark.parametrize(
        ("payload", "message"),
        [
            ({"kind": "delta", "entries": {}}, "must be a list"),
            ({"kind": "delta", "entries": [{"ch": 5}]}, "missing a valid ch"),
            ({"kind": "delta", "entries": [{"ch": "a"}]}, "missing exported_at"),
        ],
    )
    def test_invalid_delta_payload_rejected(self, payload: dict, message: str) -> None:
        """917、921、926 行：entries 非 list / 条目缺合法 ch / 缺 exported_at。"""
        service = CharStatsService(repository=NoopCharStatsRepository())
        with pytest.raises(ValueError, match=message):
            service.confirm_delta_export(payload)


class TestEmptySnapshotImport:
    def test_empty_snapshot_import_writes_nothing(self, tmp_path: Path) -> None:
        """962->966 弧：incoming 为空时 affected 为空，跳过写盘与缓存刷新。"""
        service = _service(tmp_path)
        payload = snapshot_to_dict([], exported_at="2026-12-05 00:00:00")
        assert service.import_snapshot(payload) == {
            "imported": 0,
            "new": 0,
            "merged": 0,
            "changed": 0,
        }
        # 阳性对照：非空导入照常写盘，锁定 if affected 的真分支。
        payload = snapshot_to_dict(
            [CharStat(char="的", char_count=2, total_ms=200.0)],
            exported_at="2026-12-05 00:00:00",
        )
        assert service.import_snapshot(payload)["new"] == 1
        assert service._repo.get("的") is not None


class TestSlowCharsHeap:
    def test_ghost_dirty_char_skipped(self) -> None:
        """1049->1048、1073->1072、1102->1101 弧：脏集有、缓存无的字被跳过。

        公开 API 达不到该状态（accumulate 同时填两集），白盒往
        _session_dirty 里 seeding 一个幽灵字。
        """
        service = CharStatsService(repository=NoopCharStatsRepository())
        service._session_cache["的"] = CharStat(char="的", total_ms=1200, char_count=1)
        service._session_dirty.add("的")
        service._session_dirty.add("幽")
        assert service.get_slow_chars() == [("的", 1.2)]
        assert service.get_fastest_char_time() == 1.2
        assert service.get_slow_entries("幽") == [("的", 1.2)]

    def test_fast_char_below_threshold(self) -> None:
        """1051->1048 弧：平均耗时低于慢字阈值时不进堆。"""
        service = CharStatsService(repository=NoopCharStatsRepository())
        service.accumulate("的", 100.0, False)
        assert service.get_slow_chars() == []

    def test_get_slow_chars_heapreplace(self) -> None:
        """1055-1056 行：堆满且新值大于堆顶时替换进去。

        _session_dirty 是 set，迭代顺序随进程哈希种子变化；白盒把它
        换成顺序受控的列表（本方法只做 in 判断与迭代），保证确定性。
        """
        service = CharStatsService(repository=NoopCharStatsRepository())
        for char, ms in (("a", 600.0), ("b", 700.0), ("c", 800.0)):
            service._session_cache[char] = CharStat(
                char=char, total_ms=ms, char_count=1
            )
        service._session_dirty = ["a", "b", "c"]  # type: ignore[assignment]
        assert service.get_slow_chars(limit=2) == [("c", 0.8), ("b", 0.7)]

    def test_get_slow_chars_heap_full_no_replace(self) -> None:
        """1055->1048 弧：堆满且新值不大于堆顶时不替换、继续循环。"""
        service = CharStatsService(repository=NoopCharStatsRepository())
        for char, ms in (("a", 600.0), ("b", 700.0), ("c", 800.0)):
            service._session_cache[char] = CharStat(
                char=char, total_ms=ms, char_count=1
            )
        service._session_dirty = ["c", "b", "a"]  # type: ignore[assignment]
        assert service.get_slow_chars(limit=2) == [("c", 0.8), ("b", 0.7)]

    def test_get_slow_entries_heapreplace(self) -> None:
        """1174-1175 行：get_slow_entries 的同款堆替换（遍历列表，顺序确定）。"""
        service = CharStatsService(repository=NoopCharStatsRepository())
        service.accumulate("a", 600.0, False)
        service.accumulate("b", 700.0, False)
        service.accumulate("c", 800.0, False)
        assert service.get_slow_entries("abc", limit=2) == [("c", 0.8), ("b", 0.7)]

    def test_get_slow_entries_heap_full_no_replace(self) -> None:
        """1174->1171 弧：堆满且新值不大于堆顶时不替换、继续循环。"""
        service = CharStatsService(repository=NoopCharStatsRepository())
        service.accumulate("c", 800.0, False)
        service.accumulate("b", 700.0, False)
        service.accumulate("a", 600.0, False)
        assert service.get_slow_entries("cba", limit=2) == [("c", 0.8), ("b", 0.7)]


class TestParseHubShapes:
    @pytest.mark.parametrize(
        "case",
        [
            "not_object",
            "missing_field",
            "bad_mirrors",
            "endorsements_not_list",
            "endorsement_missing_key",
            "maintainer_not_object",
        ],
    )
    def test_parse_hub_shape_rejected(self, case: str) -> None:
        """155、158、172、182、189、198 行：_parse_hub 六种形状校验。"""
        data = copy.deepcopy(_sample_index())
        if case == "not_object":
            data["hubs"] = ["not-a-dict"]
        elif case == "missing_field":
            del data["hubs"][0]["status"]
        elif case == "bad_mirrors":
            data["hubs"][0]["mirrors"] = ["http://example.org/x"]
        elif case == "endorsements_not_list":
            data["hubs"][0]["endorsements"] = {}
        elif case == "endorsement_missing_key":
            data["hubs"][1]["endorsements"] = [{"endorser_repo_id": "x"}]
        elif case == "maintainer_not_object":
            data["hubs"][0]["maintainer"] = "Alice"
        with pytest.raises(RegistryError):
            parse_registry_index(data)


class TestRegistryRootShapes:
    @pytest.mark.parametrize(
        "case", ["not_object", "bad_protocol", "bad_version", "bad_type"]
    )
    def test_registry_root_rejected(self, case: str) -> None:
        """316、329、331、333 行：根非对象 / protocol / version / type 错。"""
        if case == "not_object":
            with pytest.raises(RegistryError):
                parse_registry_index("not-a-dict")
            return
        data = copy.deepcopy(_sample_index())
        if case == "bad_protocol":
            data["protocol"] = "other"
        elif case == "bad_version":
            data["version"] = "2.0"
        elif case == "bad_type":
            data["type"] = "catalog"
        with pytest.raises(RegistryError):
            parse_registry_index(data)


class TestTrustShapes:
    @pytest.mark.parametrize("case", ["not_object", "bad_pubkey", "bad_signature"])
    def test_trust_shape_rejected(self, case: str) -> None:
        """382、385、388 行：trust 非对象 / pubkey 非法 / signature 非法。"""
        data = copy.deepcopy(_sample_index())
        if case == "not_object":
            data["trust"] = "yes"
        elif case == "bad_pubkey":
            data["trust"] = {"pubkey": "zz", "required": False}
        elif case == "bad_signature":
            data["trust"] = {"pubkey": PUBKEY, "signature": "zz"}
        with pytest.raises(RegistryError):
            parse_registry_index(data)


class TestSignatureStatusException:
    def test_signature_status_unserializable_returns_invalid(self) -> None:
        """234-235 行：待签内容不可序列化时验签抛异常，折为 signed-invalid。"""
        status = signature_status(
            {
                "trust": {"pubkey": "a" * 64, "signature": "b" * 128},
                "extra": {1, 2},
            }
        )
        assert status == "signed-invalid"

    def test_parse_index_with_unserializable_extra(self) -> None:
        """234-235 行（端到端）：解析仍成功，签名状态标为 signed-invalid。"""
        data = _sample_index()
        data["extra"] = {1, 2}
        data["trust"] = {"pubkey": PUBKEY, "signature": "a" * 128}
        index = parse_registry_index(data)
        assert index.signature_status == "signed-invalid"


class TestClaimsNonCanonicalDate:
    @pytest.mark.parametrize("since", ["20260105", "2026-W01-1"])
    def test_claim_since_must_be_canonical(self, since: str) -> None:
        """291 行：since 能解析、但不是 YYYY-MM-DD 规范写法时拒绝整份索引。"""
        data = _sample_index()
        data["claims"] = [_claim(since=since)]
        with pytest.raises(RegistryError):
            parse_registry_index(data)


class _FakeHTTPResponse:
    """urlopen 替身：上下文管理器 + read() 回固定 bytes。"""

    def __init__(self, body: bytes):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return self._body


class TestDefaultFetch:
    def test_fetch_success_returns_dict(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """465-476 行（成功路）：合法 JSON dict 原样返回。"""
        monkeypatch.setattr(
            _registry_module,
            "urlopen_with_redirect_policy",
            lambda url, timeout=10: _FakeHTTPResponse(b'{"a": 1}'),
        )
        assert default_fetch_registry_json("https://example.org/registry.json") == {
            "a": 1
        }

    @pytest.mark.parametrize(
        "case",
        ["url_error", "oversize", "bad_json", "bad_utf8", "non_dict"],
    )
    def test_fetch_failures_return_none(
        self, case: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """465-476 行（失败路）：抓取错 / 超限 / 非法 JSON / 非法 UTF-8 /
        非 dict 一律回 None。"""
        if case == "url_error":
            monkeypatch.setattr(
                _registry_module,
                "urlopen_with_redirect_policy",
                lambda url, timeout=10: (_ for _ in ()).throw(
                    urllib.error.URLError("boom")
                ),
            )
        else:
            bodies = {
                "oversize": b'{"a": "' + b"x" * (MAX_REGISTRY_BYTES + 1) + b'"}',
                "bad_json": b"{bad",
                "bad_utf8": b"\xff\xfe",
                "non_dict": b"[1, 2]",
            }
            body = bodies[case]
            monkeypatch.setattr(
                _registry_module,
                "urlopen_with_redirect_policy",
                lambda url, timeout=10: _FakeHTTPResponse(body),
            )
        assert default_fetch_registry_json("https://example.org/registry.json") is None


class TestFetchRejectsBadSignature:
    def test_fetch_rejects_tampered_signature(self) -> None:
        """500 行：trust.required 为真、签名在场但验签不过时整份拒绝。

        阳性对照区分于 497 行的解析失败路径：同一份数据解析成功、
        signature_status 确为 signed-invalid。
        """
        data = _sample_index()
        pub, sig = _sign(data)
        data["hubs"][0]["name"] = "Tampered"
        data["trust"] = {"pubkey": pub, "signature": sig, "required": True}
        assert parse_registry_index(data).signature_status == "signed-invalid"
        assert fetch_registry_index(fetch_json=lambda url: data) is None
