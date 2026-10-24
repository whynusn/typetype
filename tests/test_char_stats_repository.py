import sqlite3
import tempfile
from pathlib import Path

from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.models.entity.char_stat import CharStat


class TestSqliteCharStatsRepository:
    def _create_repo(self):
        path = tempfile.mktemp(suffix=".db")
        repo = SqliteCharStatsRepository(db_path=path)
        repo.init_db()
        return repo, path

    def test_init_db_creates_table(self):
        path = tempfile.mktemp(suffix=".db")
        repo = SqliteCharStatsRepository(db_path=path)
        repo.init_db()
        assert Path(path).exists()
        with sqlite3.connect(path) as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='char_stats'"
            ).fetchone()
            assert row is not None

    def test_save_and_get(self):
        repo, path = self._create_repo()
        stat = CharStat(
            char="测",
            char_count=5,
            error_char_count=1,
            total_ms=500.0,
            min_ms=80.0,
            max_ms=120.0,
            last_seen="2026-01-01 00:00:00",
        )
        repo.save(stat)
        loaded = repo.get("测")
        assert loaded is not None
        assert loaded.char == "测"
        assert loaded.char_count == 5
        assert loaded.error_char_count == 1
        assert loaded.total_ms == 500.0

    def test_save_upsert(self):
        repo, path = self._create_repo()
        repo.save(CharStat(char="A", char_count=3, error_char_count=1))
        repo.save(CharStat(char="A", char_count=8, error_char_count=2))
        loaded = repo.get("A")
        assert loaded.char_count == 8
        assert loaded.error_char_count == 2

    def test_save_batch(self):
        repo, path = self._create_repo()
        stats = [
            CharStat(char="A", char_count=1, error_char_count=0),
            CharStat(char="B", char_count=2, error_char_count=1),
            CharStat(char="C", char_count=3, error_char_count=0),
        ]
        repo.save_batch(stats)
        all_stats = repo.get_all()
        assert len(all_stats) == 3

    def test_get_all_empty(self):
        repo, path = self._create_repo()
        assert repo.get_all() == []

    def test_get_nonexistent(self):
        repo, path = self._create_repo()
        assert repo.get("Z") is None

    def test_wal_mode_and_connection_reuse(self):
        repo, path = self._create_repo()
        repo.save(CharStat(char="A", char_count=1))
        with sqlite3.connect(path) as conn:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode == "wal"
        # 单连接复用：多次调用不更换连接对象
        conn_before = repo._conn
        assert conn_before is not None
        repo.get("A")
        repo.get_all()
        assert repo._conn is conn_before
        repo.close()
        assert repo._conn is None

    def test_concurrent_read_write_no_lock_error(self):
        """主线程读 + 多线程批量写并发，不得出现 database is locked。"""
        import threading

        repo, _path = self._create_repo()
        errors: list[Exception] = []
        barrier = threading.Barrier(5)

        def writer(idx: int):
            try:
                barrier.wait(timeout=10)
                for i in range(50):
                    repo.save_batch([CharStat(char=chr(0x4E00 + idx), char_count=i)])
            except Exception as e:  # noqa: BLE001 - 收集后统一断言
                errors.append(e)

        def reader():
            try:
                barrier.wait(timeout=10)
                for _ in range(50):
                    repo.get("一")
                    repo.get_all()
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(4)]
        threads.append(threading.Thread(target=reader))
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        assert errors == []
        repo.close()


class TestNoopCharStatsRepository:
    def test_all_noop(self):
        repo = NoopCharStatsRepository()
        repo.init_db()
        assert repo.get("A") is None
        repo.save(CharStat(char="A", char_count=1))
        assert repo.get_all() == []
