"""RegistryAdapter 认领标注（ADR-465）。

覆盖：无注册表缓存时条目原样发出；有 claims 时按 (repo_id, source_id)
注 _claimed_by（只注匹配条目、不动原 dict、其余状态的条目照注——显示
层才按 unmaintained 过滤）；形状非法的 claim 跳过；索引加载后重发已
缓存条目（带上认领）。

构造沿用 test_registry_adapter.py 的 DummyThreadPool + MagicMock。
"""

from __future__ import annotations

from unittest.mock import MagicMock

from src.backend.presentation.adapters.registry_adapter import RegistryAdapter

REPO_ID = "io.example.hub-a"


class DummyThreadPool:
    """捕获被 start 的 worker，不真正执行（确定性测试）。"""

    def __init__(self) -> None:
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)


def _build_adapter(catalog=None):
    federation = MagicMock()
    manifest_cache = MagicMock()
    adapter = RegistryAdapter(federation, manifest_cache, catalog=catalog)
    pool = DummyThreadPool()
    adapter._thread_pool = pool
    return adapter, pool


def _entry(entry_id, repo_id=REPO_ID, source_id="hitokoto", status="unmaintained"):
    return {
        "entry_id": entry_id,
        "_authority": f"rule:{repo_id}:{source_id}",
        "_repo_id": repo_id,
        "_source_id": source_id,
        "_rights_status": status,
    }


def _claims_payload(*claims) -> dict:
    return {
        "registry_id": "io.example.ott-registry",
        "name": "Example Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "trust_required": False,
        "signature_status": "unsigned",
        "hubs": [],
        "claims": list(claims),
    }


def _claim(**overrides) -> dict:
    claim = {
        "repo_id": REPO_ID,
        "source_id": "hitokoto",
        "claimed_by": "whynusn",
        "since": "2026-11-24",
    }
    claim.update(overrides)
    return claim


def test_no_registry_cache_entries_unchanged():
    adapter, _ = _build_adapter()
    entries = [_entry("e1")]
    assert adapter._annotate_claims(entries) is entries
    assert "_claimed_by" not in entries[0]


def test_matching_entry_gets_claimed_by_and_original_untouched():
    adapter, _ = _build_adapter()
    adapter._registry_cache = _claims_payload(_claim())
    original = _entry("e1")
    annotated = adapter._annotate_claims([original])
    assert annotated[0]["_claimed_by"] == "whynusn"
    assert "_claimed_by" not in original  # 浅拷贝，不动原 dict


def test_non_matching_entry_not_annotated():
    adapter, _ = _build_adapter()
    adapter._registry_cache = _claims_payload(_claim())
    entries = adapter._annotate_claims(
        [
            _entry("e1", source_id="other-source"),
            _entry("e2", repo_id="io.example.other-hub"),
            _entry("e3", status="disputed"),  # 争议源照注（显示层才过滤）
        ]
    )
    assert "_claimed_by" not in entries[0]
    assert "_claimed_by" not in entries[1]
    assert entries[2]["_claimed_by"] == "whynusn"


def test_malformed_claims_skipped():
    adapter, _ = _build_adapter()
    adapter._registry_cache = _claims_payload(
        {"repo_id": REPO_ID},  # 缺字段
        "not-a-claim",
        _claim(claimed_by=""),
        _claim(source_id="jisubei", claimed_by="someone"),
    )
    entries = adapter._annotate_claims(
        [_entry("e1"), _entry("e2", source_id="jisubei")]
    )
    assert "_claimed_by" not in entries[0]
    assert entries[1]["_claimed_by"] == "someone"


def test_index_loaded_reemits_cached_entries_annotated():
    catalog = MagicMock()
    catalog.list_cached.return_value = [_entry("e1"), _entry("e2", source_id="other")]
    adapter, _ = _build_adapter(catalog=catalog)
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter._on_registry_index_loaded(_claims_payload(_claim()))

    assert len(loaded) == 1
    assert loaded[0][0]["_claimed_by"] == "whynusn"
    assert "_claimed_by" not in loaded[0][1]
    # 原快照 dict 不动（浅拷贝隔离）。
    assert "_claimed_by" not in catalog.list_cached.return_value[0]


def test_entries_loaded_path_annotates():
    catalog = MagicMock()
    catalog.list_cached.return_value = [_entry("e1")]
    adapter, _ = _build_adapter(catalog=catalog)
    adapter._registry_cache = _claims_payload(_claim())
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter._on_entries_loaded([_entry("e1")])

    assert loaded[0][0]["_claimed_by"] == "whynusn"
