"""ADR-678: 跨进程持久化真相收口测试。

探针实证三处同病——单进程内都正确、第二进程一进来就丢数据：
累计表绝对覆盖写让陈旧快照回退已落盘计数（110 -> 50）；
atomic_write 的 os.replace 把符号链接本身换成普通文件；
config 保存整份覆盖启动时快照（他方改 111、无关保存回 2000），
且锁在 commit 前随句柄关闭释放。另 apply_daily_import 先查后写
在 DEFERRED 事务里不持写锁，竞态下撞 IntegrityError 而非 False。
"""

import json
import sys
import threading

import pytest

from src.backend.config import runtime_config as rc_module
from src.backend.config.runtime_config import RuntimeConfig, _merge_changed
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat
from src.backend.utils.atomic_write import (
    atomic_copy_file,
    atomic_write_text,
    commit_staged,
    make_staged_path,
)

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX 符号链接/锁")


def _link(link, target):
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("无符号链接权限")


def _repo(tmp_path) -> SqliteCharStatsRepository:
    repo = SqliteCharStatsRepository(str(tmp_path / "stats.db"))
    repo.init_db()
    return repo


# --- 累计表 max 合并 ---


def test_stale_save_does_not_regress_cumulative(tmp_path):
    repo = _repo(tmp_path)
    repo.save(
        CharStat(
            char="a",
            char_count=110,
            error_char_count=9,
            total_ms=1100.0,
            min_ms=50.0,
            max_ms=300.0,
            last_seen="2026-12-10 10:00:00",
        )
    )
    # 陈旧进程持旧快照后落盘：整行不得回退
    repo.save(
        CharStat(
            char="a",
            char_count=50,
            error_char_count=2,
            total_ms=500.0,
            min_ms=80.0,
            max_ms=200.0,
            last_seen="2026-12-09 10:00:00",
        )
    )
    got = repo.get("a")
    assert (got.char_count, got.error_char_count, got.total_ms) == (110, 9, 1100.0)
    assert (got.min_ms, got.max_ms) == (50.0, 300.0)
    assert got.last_seen == "2026-12-10 10:00:00"


def test_save_batch_max_merges_and_inserts_new(tmp_path):
    repo = _repo(tmp_path)
    repo.save(CharStat(char="a", char_count=10, total_ms=100.0, min_ms=0.0))
    repo.save_batch(
        [
            CharStat(char="a", char_count=4, total_ms=40.0, min_ms=30.0),
            CharStat(char="b", char_count=3, total_ms=30.0),
        ]
    )
    assert repo.get("a").char_count == 10
    assert repo.get("a").min_ms == 30.0  # 0 表示无正确击键，采纳真实最小值
    assert repo.get("b").char_count == 3


def test_save_min_ms_zero_does_not_erase(tmp_path):
    repo = _repo(tmp_path)
    repo.save(CharStat(char="a", char_count=5, min_ms=42.0))
    repo.save(CharStat(char="a", char_count=6, min_ms=0.0))
    assert repo.get("a").min_ms == 42.0
    assert repo.get("a").char_count == 6


# --- apply_daily_import 回执先行 ---


def test_daily_import_duplicate_returns_false(tmp_path):
    repo = _repo(tmp_path)
    stats = [DailyCharStat(day="2026-01-01", char="a", char_count=5)]
    assert repo.apply_daily_import(stats, "fp", "2026-01-02") is True
    assert repo.apply_daily_import(stats, "fp", "2026-01-03") is False
    rows = repo.get_daily_range("2026-01-01", "2026-01-01")
    assert rows[0].char_count == 5


def test_daily_import_concurrent_same_fingerprint(tmp_path):
    _repo(tmp_path).close()
    stats = [DailyCharStat(day="2026-01-01", char="a", char_count=5)]
    results: list = []

    def imp():
        repo = SqliteCharStatsRepository(str(tmp_path / "stats.db"))
        try:
            results.append(repo.apply_daily_import(stats, "fp", "2026-01-02"))
        except Exception as exc:  # noqa: BLE001 - 断言不抛错
            results.append(exc)
        finally:
            repo.close()

    threads = [threading.Thread(target=imp) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results, key=str) == [False, False, False, True]
    repo = _repo(tmp_path)
    assert repo.get_daily_range("2026-01-01", "2026-01-01")[0].char_count == 5


def test_daily_import_failure_rolls_back_receipt(tmp_path):
    repo = _repo(tmp_path)
    bad = DailyCharStat(day="2026-01-01", char="a", char_count=5)
    bad.day = None  # type: ignore[assignment]  # 触发 NOT NULL 失败
    with pytest.raises(Exception):
        repo.apply_daily_import([bad], "fp", "2026-01-02")
    # 回执同事务回滚：修正后同指纹可重试导入
    good = [DailyCharStat(day="2026-01-01", char="a", char_count=5)]
    assert repo.apply_daily_import(good, "fp", "2026-01-02") is True


# --- atomic_write 写穿符号链接 ---


@posix_only
def test_atomic_write_through_symlink(tmp_path):
    real = tmp_path / "real.txt"
    real.write_text("old", encoding="utf-8")
    link = tmp_path / "link.txt"
    _link(link, real)
    atomic_write_text(link, "new")
    assert link.is_symlink()
    assert real.read_text(encoding="utf-8") == "new"


@posix_only
def test_atomic_write_dangling_symlink_creates_target(tmp_path):
    real = tmp_path / "sub" / "real.txt"
    real.parent.mkdir()
    link = tmp_path / "link.txt"
    _link(link, real)
    atomic_write_text(link, "data")
    assert link.is_symlink()
    assert real.read_text(encoding="utf-8") == "data"


@posix_only
def test_commit_staged_cross_dir_symlink(tmp_path):
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    real = real_dir / "data.txt"
    real.write_text("old", encoding="utf-8")
    link = tmp_path / "link.txt"
    _link(link, real)
    staged = make_staged_path(link)  # staged 在链接所在目录
    staged.write_text("new", encoding="utf-8")
    commit_staged(staged, link)
    assert link.is_symlink()
    assert real.read_text(encoding="utf-8") == "new"
    assert not list(tmp_path.glob("*.tmp"))
    assert not list(real_dir.glob("*.tmp"))


@posix_only
def test_atomic_copy_through_symlink(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("payload", encoding="utf-8")
    real = tmp_path / "real.txt"
    real.write_text("old", encoding="utf-8")
    link = tmp_path / "link.txt"
    _link(link, real)
    atomic_copy_file(src, link)
    assert link.is_symlink()
    assert real.read_text(encoding="utf-8") == "payload"


# --- config 三方合并 ---


def _saved_pair(tmp_path):
    path = tmp_path / "config.json"
    first = RuntimeConfig(_config_path=str(path))
    first._save_to_file()
    second = RuntimeConfig.load_from_file(str(path))
    return path, first, second


def test_config_stale_snapshot_preserves_other_process_change(tmp_path):
    path, first, second = _saved_pair(tmp_path)
    first.typing_history_max_records = 111
    first._save_to_file()
    second.wenlai.length = 500  # 陈旧实例的无关修改
    second._save_to_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["typing_history_max_records"] == 111
    assert data["wenlai"]["length"] == 500


def test_config_nested_dict_fields_merge(tmp_path):
    path, first, second = _saved_pair(tmp_path)
    first.ai.model = "model-x"
    first._save_to_file()
    second.ai.max_chars = 999
    second._save_to_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["ai"]["model"] == "model-x"
    assert data["ai"]["max_chars"] == 999


def test_config_unknown_and_deleted_keys(tmp_path):
    path, first, second = _saved_pair(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["future_field"] = {"x": 1}
    path.write_text(json.dumps(data), encoding="utf-8")
    second.blocked_content_hashes = ["abc"]
    second._save_to_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["future_field"] == {"x": 1}
    assert data["blocked_content_hashes"] == ["abc"]
    # 本实例删掉的键不被磁盘旧值复活
    second.blocked_content_hashes = []
    second._save_to_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["blocked_content_hashes"] == []


def test_config_ui_direct_write_preserved_and_update_forces(tmp_path):
    path, first, second = _saved_pair(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["ui"] = {"theme": "dark"}  # RinUI 直写
    path.write_text(json.dumps(data), encoding="utf-8")
    second.wenlai.length = 700
    second._save_to_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["ui"] == {"theme": "dark"}
    second.update_ui_config(reader_font_path="/tmp/font.ttf")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["ui"]["reader_font_path"] == "/tmp/font.ttf"


def test_merge_changed_semantics():
    missing = object()
    # 没动过 -> 磁盘值；改过 -> 新值；删键 -> 消失；磁盘独有 -> 保留
    assert _merge_changed({"a": 9}, {"a": 1}, {"a": 1}) == {"a": 9}
    assert _merge_changed({"a": 9}, {"a": 1}, {"a": 2}) == {"a": 2}
    assert _merge_changed({"a": 9, "b": 1}, {"a": 1}, {}) == {"b": 1}
    assert _merge_changed({}, {"a": 1}, {"a": 1}) == {"a": 1}  # 磁盘缺键补齐
    assert _merge_changed(
        {"s": {"x": 9, "y": 1}}, {"s": {"x": 1, "y": 1}}, {"s": {"x": 1, "y": 2}}
    ) == {"s": {"x": 9, "y": 2}}
    assert missing is not None


@posix_only
def test_config_lock_held_through_commit(tmp_path, monkeypatch):
    import fcntl  # POSIX-only，顶层导入会被 CI 平台门禁拦

    path, first, _second = _saved_pair(tmp_path)
    lock_path = tmp_path / "config.json.lock"
    assert lock_path.exists()
    observed = {}
    real_commit = rc_module.commit_staged

    def spy_commit(staged, target, mode=None):
        with lock_path.open("a+") as probe:
            try:
                fcntl.flock(probe.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                observed["acquired"] = True
            except OSError:
                observed["acquired"] = False
        return real_commit(staged, target, mode)

    monkeypatch.setattr(rc_module, "commit_staged", spy_commit)
    first.wenlai.length = 123
    first._save_to_file()
    assert observed["acquired"] is False  # commit 时锁仍被持有


@posix_only
def test_config_symlink_writes_through(tmp_path):
    real_dir = tmp_path / "synced"
    real_dir.mkdir()
    real = real_dir / "config.json"
    link = tmp_path / "config.json"
    _link(link, real)
    cfg = RuntimeConfig(_config_path=str(link))
    cfg._save_to_file()
    assert link.is_symlink()
    assert json.loads(real.read_text(encoding="utf-8"))["schema_version"] == 2
    assert (real_dir / "config.json.lock").exists()
