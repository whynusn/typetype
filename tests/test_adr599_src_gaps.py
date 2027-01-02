"""ADR-599: source_status_store.py 剩余单点盲区目标测试收口。

覆盖 ADR-598 轮全量报告中 source_status_store.py 的 22 行缺失
（75% -> 100%）：__init__ mkdir 失败降级 / get 非 dict JSON 与损坏
JSON / list_all 根目录缺失、非文件条目、损坏文件、非 dict 内容、
无 authority、 外层 OSError / remove 空 authority 与 unlink 失败 /
update 空 authority、repo_id/repo_url 元数据、写盘 OSError / 失败
更新的默认文案与失败计数。全部以 tmp_path 真实文件系统驱动，无
Qt 调用、无网络；OSError 注入只走 Path 子类替身或真实文件系统
形态（目录占位），不改生产代码。
"""

import json
import shutil
from pathlib import Path

from src.backend.integration.source_status_store import SourceStatusStore


def _store(tmp_path) -> SourceStatusStore:
    return SourceStatusStore(tmp_path)


def _write_raw(store: SourceStatusStore, authority: str, text: str) -> Path:
    path = store._path(authority)
    path.write_text(text, encoding="utf-8")
    return path


# A. __init__ mkdir 失败降级


def test_a1_init_mkdir_failure_degrades_to_noop(tmp_path, monkeypatch):
    calls: list[str] = []

    class _MkdirFailingPath(Path):
        def mkdir(self, *args, **kwargs):
            calls.append("mkdir")
            raise OSError("read-only")

    monkeypatch.setattr(
        "src.backend.integration.source_status_store.Path", _MkdirFailingPath
    )

    store = SourceStatusStore(tmp_path)

    assert calls == ["mkdir"]
    assert store.get("a1")["state"] == "unknown"


# B. get：非 dict / 损坏 JSON / 缺 authority


def test_b1_get_list_json_returns_empty_status(tmp_path):
    store = _store(tmp_path)
    _write_raw(store, "a1", "[1, 2]")

    status = store.get("a1")

    assert status["state"] == "unknown"
    assert status["authority"] == "a1"
    assert status["consecutive_failures"] == 0


def test_b2_get_string_json_returns_empty_status(tmp_path):
    store = _store(tmp_path)
    _write_raw(store, "a1", '"just a string"')

    assert store.get("a1")["state"] == "unknown"


def test_b3_get_dict_without_authority_fills_it(tmp_path):
    store = _store(tmp_path)
    _write_raw(store, "a1", '{"state": "ok", "consecutive_failures": 3}')

    status = store.get("a1")

    assert status["authority"] == "a1"
    assert status["state"] == "ok"
    assert status["consecutive_failures"] == 3


def test_b4_get_corrupt_json_returns_empty_status(tmp_path):
    store = _store(tmp_path)
    _write_raw(store, "a1", "{not json")

    assert store.get("a1")["state"] == "unknown"


# C. list_all：根目录缺失


def test_c1_list_all_with_missing_root_returns_empty(tmp_path):
    store = _store(tmp_path)
    shutil.rmtree(store._root)

    assert store.list_all() == {}


# D. list_all：非文件条目


def test_d1_list_all_skips_directory_entry(tmp_path):
    store = _store(tmp_path)
    store.update("a1", state="ok", checked_at=10.0)
    (store._root / "dir.json").mkdir()

    result = store.list_all()

    assert set(result) == {"a1"}
    assert result["a1"]["state"] == "ok"


# E. list_all：损坏文件


def test_e1_list_all_skips_corrupt_file(tmp_path):
    store = _store(tmp_path)
    store.update("a2", state="ok", checked_at=10.0)
    _write_raw(store, "a1", "{broken")

    result = store.list_all()

    assert set(result) == {"a2"}


# F. list_all：非 dict 内容


def test_f1_list_all_skips_non_dict_content(tmp_path):
    store = _store(tmp_path)
    store.update("a2", state="failed", message="x", checked_at=10.0)
    _write_raw(store, "a1", "[1, 2]")

    result = store.list_all()

    assert set(result) == {"a2"}
    assert result["a2"]["state"] == "failed"


# G. list_all：无 authority


def test_g1_list_all_skips_empty_object(tmp_path):
    store = _store(tmp_path)
    store.update("a2", state="ok", checked_at=10.0)
    _write_raw(store, "a1", "{}")

    assert set(store.list_all()) == {"a2"}


def test_g2_list_all_skips_empty_authority_string(tmp_path):
    store = _store(tmp_path)
    store.update("a2", state="ok", checked_at=10.0)
    _write_raw(store, "a1", '{"authority": ""}')

    assert set(store.list_all()) == {"a2"}


# H. list_all：外层 OSError


def test_h1_list_all_root_exists_raises_returns_empty(tmp_path):
    class _ExistsRaisingPath(Path):
        def exists(self) -> bool:
            raise OSError("boom")

    store = _store(tmp_path)
    store._root = _ExistsRaisingPath(store._root)

    assert store.list_all() == {}


# I. remove：空 authority


def test_i1_remove_empty_authority_leaves_sentinel_file(tmp_path):
    store = _store(tmp_path)
    sentinel = store._path("")
    sentinel.write_text("keep-me", encoding="utf-8")

    store.remove("")

    assert sentinel.read_text(encoding="utf-8") == "keep-me"


# J. remove：unlink 失败与删除成功


def test_j1_remove_directory_entry_does_not_raise(tmp_path):
    store = _store(tmp_path)
    entry = store._path("a1")
    entry.mkdir()

    store.remove("a1")

    assert entry.is_dir()


def test_j2_remove_deletes_persisted_file(tmp_path):
    store = _store(tmp_path)
    store.update("a1", state="ok", checked_at=10.0)
    assert store._path("a1").exists()

    store.remove("a1")

    assert not store._path("a1").exists()
    assert store.get("a1")["state"] == "unknown"


# K. update：空 authority


def test_k1_update_empty_authority_creates_nothing(tmp_path):
    store = _store(tmp_path)

    store.update("", state="ok")

    assert list(store._root.glob("*.json")) == []


# L. update：repo_id / repo_url 元数据


def test_l1_update_persists_repo_id_and_repo_url(tmp_path):
    store = _store(tmp_path)

    store.update(
        "a1",
        state="ok",
        checked_at=100.0,
        source_label="一言",
        source_type="ott-rule",
        repo_id="r1",
        repo_name="OTT Source Hub",
        repo_url="https://example.invalid/r1",
    )

    status = store.get("a1")
    assert status["state"] == "ok"
    assert status["message"] == ""
    assert status["last_success_at"] == 100.0
    assert status["last_checked_at"] == 100.0
    assert status["consecutive_failures"] == 0
    assert status["repo_id"] == "r1"
    assert status["repo_url"] == "https://example.invalid/r1"
    assert status["source_label"] == "一言"
    assert status["repo_name"] == "OTT Source Hub"
    raw = json.loads(store._path("a1").read_text(encoding="utf-8"))
    assert raw["authority"] == "a1"


# M. update：写盘 OSError


def test_m1_update_replace_failure_is_silent(tmp_path, monkeypatch):
    # ADR-656 后写盘走 atomic_write_text，失败点移到 os.replace
    def _boom(*args):
        raise OSError("boom")

    monkeypatch.setattr("src.backend.utils.atomic_write.os.replace", _boom)

    store = SourceStatusStore(tmp_path)
    store.update("a1", state="ok", checked_at=10.0)

    assert not store._path("a1").exists()
    assert not list(tmp_path.rglob(".*.tmp"))


# N. update：失败默认文案与计数


def test_n1_failed_update_without_message_uses_default(tmp_path):
    store = _store(tmp_path)

    store.update("a1", state="failed")

    status = store.get("a1")
    assert status["state"] == "failed"
    assert status["message"] == "刷新失败"
    assert status["last_error"] == "刷新失败"
    assert status["consecutive_failures"] == 1
    assert status["last_checked_at"] > 0
    assert status["last_error_at"] == status["last_checked_at"]
