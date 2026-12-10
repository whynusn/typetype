"""ADR-667 缓存磁盘配额收口测试。

此前各缓存面只有单文件上限与 TTL：TTL 到期只触发刷新、从不
删除，退订/换源/条目轮换的旧键永久占盘（探针：300 键 ×
100 KiB 写后 300 文件 30,009,190 字节无一淘汰；快照 200 源
× 5 条 50,234,646 字节只增不减）。本文件锁死单点配额淘汰
（utils.cache_quota）与五个写面的接入。
"""

from __future__ import annotations

import ast
import os
import time
from pathlib import Path

import httpx
import pytest

from src.backend.config.runtime_config import OttConfig
from src.backend.integration.entry_snapshot_store import EntrySnapshotStore
from src.backend.integration.ott_cached_fetcher import OttCachedFetcher
from src.backend.integration.ott_script_client import ScriptCache
from src.backend.integration.source_status_store import SourceStatusStore
from src.backend.ott_sdk.refresh_policy import RefreshPolicy
from src.backend.utils import cache_quota
from src.backend.utils.cache_quota import maybe_prune_cache, prune_cache

REPO_ROOT = Path(__file__).resolve().parents[1]


def _seed(root: Path, name: str, size: int, age_seconds: float) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    old = time.time() - age_seconds
    os.utime(path, (old, old))
    return path


def test_prune_evicts_oldest_until_byte_cap(tmp_path: Path) -> None:
    for i in range(5):
        _seed(tmp_path, f"repo-{i}.json", 1000, age_seconds=10000 - i * 100)
    result = prune_cache(tmp_path, suffixes={".json"}, max_bytes=2500, max_files=100)
    assert result.deleted_files == 3
    assert result.remaining_bytes == 2000
    assert sorted(p.name for p in tmp_path.glob("*.json")) == [
        "repo-3.json",
        "repo-4.json",
    ]


def test_prune_evicts_until_file_cap(tmp_path: Path) -> None:
    for i in range(6):
        _seed(tmp_path, f"s{i}.json", 10, age_seconds=10000 - i * 100)
    result = prune_cache(tmp_path, suffixes={".json"}, max_bytes=10**9, max_files=2)
    assert result.deleted_files == 4
    assert result.remaining_files == 2


def test_prune_within_cap_deletes_nothing(tmp_path: Path) -> None:
    _seed(tmp_path, "a.json", 100, age_seconds=10000)
    result = prune_cache(tmp_path, suffixes={".json"}, max_bytes=1000, max_files=10)
    assert result.deleted_files == 0
    assert (tmp_path / "a.json").exists()


def test_protect_and_grace_never_evicted(tmp_path: Path) -> None:
    fresh = _seed(tmp_path, "fresh.json", 5000, age_seconds=0)
    protected = _seed(tmp_path, "just-written.json", 5000, age_seconds=10000)
    _seed(tmp_path, "old.json", 5000, age_seconds=20000)
    result = prune_cache(
        tmp_path,
        suffixes={".json"},
        max_bytes=100,
        max_files=100,
        protect=protected,
    )
    # old 被淘汰；fresh 在宽限期内、protected 被保护，总量仍超
    # 配额但如实返回，不强删。
    assert result.deleted_files == 1
    assert fresh.exists() and protected.exists()
    assert not (tmp_path / "old.json").exists()
    assert result.remaining_bytes == 10000


def test_symlinks_and_other_suffixes_untouched(tmp_path: Path) -> None:
    target = _seed(tmp_path, "target.txt", 5000, age_seconds=20000)
    link = tmp_path / "link.json"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("平台不支持符号链接")
    _seed(tmp_path, "keep.py", 5000, age_seconds=20000)
    _seed(tmp_path, ".hidden.json", 5000, age_seconds=20000)
    _seed(tmp_path, "victim.json", 5000, age_seconds=19000)
    result = prune_cache(tmp_path, suffixes={".json"}, max_bytes=100, max_files=100)
    assert result.deleted_files == 1
    assert link.is_symlink() and target.exists()
    assert (tmp_path / "keep.py").exists()
    assert (tmp_path / ".hidden.json").exists()


def test_recursive_prune_and_empty_dir_cleanup(tmp_path: Path) -> None:
    _seed(tmp_path, "auth-a/e1.json", 1000, age_seconds=20000)
    _seed(tmp_path, "auth-b/e1.json", 1000, age_seconds=10000)
    outside = _seed(tmp_path, "auth-a/note.txt", 1000, age_seconds=20000)
    result = prune_cache(
        tmp_path,
        suffixes={".json"},
        max_bytes=1500,
        max_files=100,
        recursive=True,
    )
    assert result.deleted_files == 1
    assert not (tmp_path / "auth-a" / "e1.json").exists()
    # auth-a 还有 note.txt 不回收；auth-b 未动。
    assert outside.exists()
    assert (tmp_path / "auth-b" / "e1.json").exists()


def test_recursive_does_not_follow_symlinked_dir(tmp_path: Path) -> None:
    outside_dir = tmp_path / "outside"
    _seed(outside_dir, "secret.json", 5000, age_seconds=20000)
    root = tmp_path / "cache"
    root.mkdir()
    try:
        (root / "linked").symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("平台不支持符号链接")
    _seed(root, "victim.json", 5000, age_seconds=19000)
    result = prune_cache(
        root, suffixes={".json"}, max_bytes=100, max_files=100, recursive=True
    )
    assert result.deleted_files == 1
    assert (outside_dir / "secret.json").exists()


def test_invalid_caps_fall_back_to_defaults(tmp_path: Path) -> None:
    _seed(tmp_path, "a.json", 100, age_seconds=20000)
    for bad in (0, -1, float("nan"), float("inf")):
        result = prune_cache(
            tmp_path,
            suffixes={".json"},
            max_bytes=bad,
            max_files=bad,  # type: ignore[arg-type]
        )
        assert result.deleted_files == 0
    assert (tmp_path / "a.json").exists()


def test_missing_root_is_noop(tmp_path: Path) -> None:
    result = prune_cache(
        tmp_path / "nope", suffixes={".json"}, max_bytes=1, max_files=1
    )
    assert result.deleted_files == 0
    assert result.remaining_files == 0


def test_maybe_prune_throttles_per_root(tmp_path: Path) -> None:
    _seed(tmp_path, "a.json", 1000, age_seconds=20000)
    _seed(tmp_path, "b.json", 1000, age_seconds=19000)
    first = maybe_prune_cache(
        tmp_path, suffixes={".json"}, max_bytes=1500, max_files=100
    )
    assert first.deleted_files == 1
    _seed(tmp_path, "c.json", 1000, age_seconds=18000)
    second = maybe_prune_cache(
        tmp_path, suffixes={".json"}, max_bytes=1500, max_files=100
    )
    # 节流窗内不重扫：c 暂留，下一次节流窗后收敛。
    assert second.deleted_files == 0
    assert (tmp_path / "c.json").exists()


def test_fetcher_write_prunes_old_keys(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cache_quota, "FETCHER_CACHE_MAX_BYTES", 3000)
    # 写面在 import 时绑定常量名，同步 patch 接入模块的引用。
    from src.backend.integration import ott_cached_fetcher

    monkeypatch.setattr(ott_cached_fetcher, "FETCHER_CACHE_MAX_BYTES", 3000)
    for i in range(4):
        _seed(tmp_path, f"repo-old{i}.json", 1000, age_seconds=20000 - i * 100)
    fetcher = OttCachedFetcher(
        OttConfig(), tmp_path, httpx.Client(trust_env=False), None
    )
    fetcher.write_cache("repo-new", {"content": "x" * 100})
    names = sorted(p.name for p in tmp_path.glob("*.json"))
    assert "repo-new.json" in names
    assert "repo-old0.json" not in names
    total = sum(p.stat().st_size for p in tmp_path.glob("*.json"))
    assert total <= 3000


def test_snapshot_save_prunes_across_sources(tmp_path: Path, monkeypatch) -> None:
    from src.backend.integration import entry_snapshot_store

    monkeypatch.setattr(entry_snapshot_store, "SNAPSHOT_CACHE_MAX_BYTES", 3000)
    root = tmp_path / "snapshots"
    for i in range(4):
        _seed(root, f"auth{i}/e.json", 1000, age_seconds=20000 - i * 100)
    store = EntrySnapshotStore(cache_dir=tmp_path, max_per_source=5)
    store.save(
        {"entry_id": "e-new", "_authority": "auth-new", "content": "x" * 100},
        time.time(),
        RefreshPolicy(),
    )
    remaining = list(root.rglob("*.json"))
    total = sum(p.stat().st_size for p in remaining)
    assert total <= 3000
    assert store.get("auth-new", "e-new") is not None


def test_script_cache_write_prunes(tmp_path: Path, monkeypatch) -> None:
    from src.backend.integration import ott_script_client

    monkeypatch.setattr(ott_script_client, "SCRIPT_CACHE_MAX_BYTES", 3000)
    for i in range(4):
        _seed(tmp_path, f"script-old{i}.py", 1000, age_seconds=20000 - i * 100)
    cache = ScriptCache(tmp_path, httpx.Client(trust_env=False))
    cache._write_cache("script-new", "x" * 100)
    assert (tmp_path / "script-new.py").exists()
    assert not (tmp_path / "script-old0.py").exists()
    total = sum(p.stat().st_size for p in tmp_path.glob("*.py"))
    assert total <= 3000


def test_source_status_update_prunes(tmp_path: Path, monkeypatch) -> None:
    from src.backend.integration import source_status_store

    monkeypatch.setattr(source_status_store, "SOURCE_STATUS_MAX_BYTES", 3000)
    root = tmp_path / "source_status"
    for i in range(4):
        _seed(root, f"old{i}.json", 1000, age_seconds=20000 - i * 100)
    store = SourceStatusStore(cache_dir=tmp_path)
    store.update("auth-new", state="ok")
    total = sum(p.stat().st_size for p in root.glob("*.json"))
    assert total <= 3000
    assert store.get("auth-new")["state"] == "ok"


def test_quota_constants_are_sane() -> None:
    assert cache_quota.FETCHER_CACHE_MAX_BYTES == 256 * 1024 * 1024
    assert cache_quota.SCRIPT_CACHE_MAX_BYTES == 64 * 1024 * 1024
    assert cache_quota.SNAPSHOT_CACHE_MAX_BYTES == 128 * 1024 * 1024
    assert cache_quota.SOURCE_STATUS_MAX_BYTES == 16 * 1024 * 1024
    for cap in (
        cache_quota.FETCHER_CACHE_MAX_FILES,
        cache_quota.SCRIPT_CACHE_MAX_FILES,
        cache_quota.SNAPSHOT_CACHE_MAX_FILES,
        cache_quota.SOURCE_STATUS_MAX_FILES,
    ):
        assert 0 < cap <= 8192


def test_cache_write_surfaces_all_prune() -> None:
    """AST 盘点：缓存写面必须接配额，用户数据面明确豁免并登记。

    新增 atomic_write 写面时本测试会失败——先判定它是缓存
    （接 maybe_prune_cache）还是用户数据（登记豁免理由），
    不许无声新增无界落盘面。
    """
    quota_surfaces = {
        "src/backend/integration/ott_cached_fetcher.py",
        "src/backend/integration/ott_repo_manifest.py",
        "src/backend/integration/ott_script_client.py",
        "src/backend/integration/entry_snapshot_store.py",
        "src/backend/integration/source_status_store.py",
    }
    # 用户数据 / 配置 / 凭据：删除即丢数据，不走缓存配额。
    exempt = {
        "src/backend/config/app_paths.py",
        "src/backend/config/runtime_config.py",
        "src/backend/integration/file_font_repository.py",
        "src/backend/integration/file_local_article_repository.py",
        "src/backend/integration/file_segment_provider.py",
        "src/backend/integration/file_trainer_repository.py",
        "src/backend/integration/file_ziti_repository.py",
        "src/backend/integration/json_typing_history_store.py",
        "src/backend/integration/json_typing_totals_store.py",
        "src/backend/integration/open_library_view_state_store.py",
        "src/backend/integration/slice_metrics_prefs_store.py",
        "src/backend/integration/text_slice_progress_store.py",
        "src/backend/integration/update_checker.py",
        "src/backend/presentation/adapters/upload_text_adapter.py",
        "src/backend/presentation/adapters/char_stats_adapter.py",
        "src/backend/security/secure_storage.py",
        "src/backend/utils/atomic_write.py",
    }
    found = set()
    for path in (REPO_ROOT / "src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in (
                    "atomic_write_text",
                    "atomic_write_bytes",
                    "atomic_copy_file",
                    "commit_staged",
                ):
                    found.add(path.relative_to(REPO_ROOT).as_posix())
    assert found == quota_surfaces | exempt, (
        f"未登记写面: {sorted(found - quota_surfaces - exempt)}; "
        f"登记已失效: {sorted((quota_surfaces | exempt) - found)}"
    )
    for rel in quota_surfaces:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "maybe_prune_cache(" in text, rel
