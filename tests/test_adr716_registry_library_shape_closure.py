"""ADR-716：开源文库直达面形状收口（RegistryAdapter + 模型 + DTO）。

探针：URL Slot 非 str 裸崩、十万字直达 worker/落盘、QML 容器转
"[object Object]" 落盘为订阅；enabled="false" 启用+物化并写盘；
ref 容器清掉已有钉扎；authority 容器驻留刷新集合后 unhashable
裸崩；回包 dict/str 让缓存变键/单字列表、claims 十万字注入条目；
模型 set_entries dict/str 静默清空、toggleGroup 幽灵键落盘、
setSearch 非 str 裸崩、maxEntries 巨数进 QML。
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.backend.models.dto.catalog_entry import CatalogEntry
from src.backend.presentation.adapters.registry_adapter import RegistryAdapter
from src.backend.presentation.models.open_library_model import OpenLibraryListModel
from src.backend.utils.safe_numbers import MAX_QT_INT, clean_identity_text

HUGE = "x" * 100_000
URL = "https://example.test/repo.json"
POISON = [None, [], {}, True, 10**30, HUGE, "false", "[object Object]", "x,y"]


class _Pool:
    def __init__(self):
        self.started = []

    def start(self, worker):
        self.started.append(worker)


def _adapter(catalog=None, config=None):
    adapter = RegistryAdapter(
        MagicMock(), MagicMock(), runtime_config=config, catalog=catalog
    )
    adapter._thread_pool = _Pool()
    return adapter


def _config():
    config = MagicMock()
    config.source_repos.repos = []
    return config


@pytest.mark.parametrize(
    ("value", "expected"),
    [("a", "a"), ("", ""), (None, ""), ([], ""), (True, ""), ("x" * 5, "")],
)
def test_clean_identity_text(value, expected):
    assert clean_identity_text(value, 4) == expected


@pytest.mark.parametrize("poison", POISON)
def test_preview_and_add_reject_poison_url(poison):
    config = _config()
    adapter = _adapter(config=config)
    failed, previewed = [], []
    adapter.reposLoadFailed.connect(failed.append)
    adapter.repoManifestPreviewed.connect(previewed.append)
    result = adapter.previewRepoManifest(poison)
    assert result["pending"] is False and result["error"]
    adapter.addRepo(poison)
    assert adapter._thread_pool.started == []
    config.add_source_repo.assert_not_called()
    assert failed and previewed


def test_add_and_preview_legal_url_unchanged():
    config = _config()
    adapter = _adapter(config=config)
    assert adapter.previewRepoManifest(URL) == {"url": URL, "pending": True}
    adapter.addRepo(URL + "/")
    config.add_source_repo.assert_called_once()
    assert config.add_source_repo.call_args[0][0] == URL


@pytest.mark.parametrize("poison", POISON)
def test_url_lookup_slots_do_not_crash(poison):
    config = _config()
    adapter = _adapter(config=config)
    adapter.removeRepo(poison)
    adapter.confirmRepoTrust(poison)
    adapter.rejectRepoTrust(poison)
    adapter.refreshRepo(poison)
    config.remove_source_repo.assert_not_called()
    config.confirm_source_repo_trust.assert_not_called()
    assert adapter._thread_pool.started == []


@pytest.mark.parametrize("enabled", ["false", [], {}, None, 1, HUGE])
def test_set_repo_enabled_only_true_bool(enabled):
    config = _config()
    repo = MagicMock()
    repo.url = URL
    config.source_repos.repos = [repo]
    adapter = _adapter(config=config)
    adapter.setRepoEnabled(URL, enabled)
    config.set_source_repo_enabled.assert_not_called()


def test_set_repo_enabled_legal():
    config = _config()
    repo = MagicMock()
    repo.url = URL
    config.source_repos.repos = [repo]
    adapter = _adapter(config=config)
    adapter.setRepoEnabled(URL, False)
    config.set_source_repo_enabled.assert_called_once_with(URL, False)


@pytest.mark.parametrize("ref", [None, [], {}, True, 10**30, "v" * 129])
def test_pinned_ref_poison_does_not_clear_pin(ref):
    config = _config()
    adapter = _adapter(config=config)
    adapter.setRepoPinnedRef(URL, ref)
    config.set_source_repo_pinned_ref.assert_not_called()


def test_pinned_ref_empty_clears_and_legal_sets():
    config = _config()
    config.set_source_repo_pinned_ref.return_value = True
    adapter = _adapter(config=config)
    adapter.setRepoPinnedRef(URL, "")
    adapter.setRepoPinnedRef(URL, "v1")
    assert config.set_source_repo_pinned_ref.call_count == 2


@pytest.mark.parametrize("poison", [None, [], {}, True, 10**30, HUGE, ""])
def test_refresh_identity_poison_no_worker_no_residue(poison):
    adapter = _adapter(catalog=MagicMock())
    adapter.refreshSourceEntries(poison)
    adapter.refreshRepoEntries(poison)
    assert adapter._thread_pool.started == []
    assert adapter.refreshing_authorities == []
    assert adapter.refreshing_repo == ""


def test_refresh_registry_force_only_true_bool():
    fetcher = MagicMock()
    fetcher.fetch_json_with_cache.return_value = None
    adapter = _adapter()
    adapter._registry_fetcher = fetcher
    adapter.refreshRegistryIndex("false")
    worker = adapter._thread_pool.started[0]
    with pytest.raises(Exception):
        worker._task()
    assert fetcher.fetch_json_with_cache.call_args.kwargs["force"] is False


def test_repos_loaded_poison_payload():
    adapter = _adapter()
    got = []
    adapter.reposChanged.connect(got.append)
    for poison in [None, True, 10**30, {"a": 1}, HUGE]:
        adapter._on_repos_loaded(poison)
        assert adapter.getRepos() == []
    adapter._on_repos_loaded([{"url": URL}, "junk", 3])
    assert adapter.getRepos() == [{"url": URL}]
    assert got[-1] == [{"url": URL}]


def test_registry_index_loaded_poison_payload():
    adapter = _adapter()
    failed = []
    adapter.registryIndexFailed.connect(failed.append)
    for poison in [None, [], True, 10**30, HUGE]:
        adapter._on_registry_index_loaded(poison)
    assert len(failed) == 5
    assert adapter.getRegistryIndex() == {}


def test_claims_bounded_and_unhashable_entry_safe():
    adapter = _adapter()
    adapter._registry_cache = {
        "claims": [
            {"repo_id": "r1", "source_id": "s1", "claimed_by": HUGE},
            {"repo_id": [], "source_id": "s2", "claimed_by": "x"},
        ]
    }
    entries = [
        {"_repo_id": "r1", "_source_id": "s1"},
        {"_repo_id": [], "_source_id": "s1"},
        "junk",
    ]
    out = adapter._annotate_claims(entries)
    assert len(out) == 2
    assert len(out[0]["_claimed_by"]) == 128
    assert "_claimed_by" not in out[1]


def test_entries_refreshed_poison_result_keeps_view():
    adapter = _adapter()
    loaded, failed, status = [], [], []
    adapter.entriesLoaded.connect(loaded.append)
    adapter.entriesLoadFailed.connect(failed.append)
    adapter.sourceStatusChanged.connect(lambda a, s: status.append((a, s)))
    adapter._on_entries_refreshed(None)
    adapter._on_entries_refreshed(HUGE, authority="auth1")
    assert loaded == []
    assert len(failed) == 1 and status[0][0] == "auth1"
    adapter._on_entries_refreshed(
        {"entries": [{"entry_id": "e"}], "ok": "abc", "failed": [None, {}]}
    )
    assert loaded == [[{"entry_id": "e"}]]


def test_failed_messages_bounded():
    adapter = _adapter()
    got = []
    adapter.reposLoadFailed.connect(got.append)
    adapter._on_repos_load_failed(HUGE)
    adapter._on_repos_load_failed(None)
    assert len(got[0]) == 512 and got[1]


def test_flush_and_statuses_cleaned():
    catalog = MagicMock()
    catalog.flush_pending_status.return_value = "false"
    catalog.list_source_statuses.return_value = {"a": {"state": "ok"}, HUGE: {}}
    adapter = _adapter(catalog=catalog)
    assert adapter.flush_pending_status() is False
    assert adapter.source_statuses == {"a": {"state": "ok"}}


def test_registry_url_poison_falls_back_default():
    adapter = RegistryAdapter(MagicMock(), MagicMock(), registry_url=[])
    assert adapter._registry_url.startswith("https://")


# ---------------------------------------------------------------- 模型


def _entry(authority="a", entry_id="1", **kw):
    return {"_authority": authority, "entry_id": entry_id, "title": "t", **kw}


def test_model_set_entries_poison_preserves_state():
    m = OpenLibraryListModel()
    m.set_entries([_entry()])
    assert m.rowCount() == 2
    for poison in [True, 10**30, {"a": 1}, "abc", HUGE]:
        m.set_entries(poison)
        assert m.rowCount() == 2
    m.set_entries(None)
    assert m.rowCount() == 0


def test_model_toggle_unknown_or_poison_no_ghost():
    store = MagicMock()
    store.load_expanded.return_value = {}
    m = OpenLibraryListModel(store)
    m.set_entries([_entry()])
    for poison in [None, [], {}, True, HUGE, "", "missing", "[object Object]"]:
        m.toggleGroup(poison)
        m.toggleHistory(poison)
    assert m._explicit == {}
    store.save_expanded.assert_not_called()
    m.toggleGroup("a")
    assert m._explicit == {"a": False}


def test_model_search_and_filter_poison():
    m = OpenLibraryListModel()
    m.set_entries([_entry(_source_label="甲")])
    for poison in [None, [], {}, True, 10**30]:
        m.setSearch(poison)
        m.setSourceFilter(poison)
    assert m.rowCount() == 2
    m.setSearch(HUGE)
    assert len(m._search) <= 512


def test_model_store_poison_cleaned():
    store = MagicMock()
    store.load_expanded.return_value = {"a": "false", "b": True, HUGE: True}
    m = OpenLibraryListModel(store)
    assert m._explicit == {"b": True}
    store2 = MagicMock()
    store2.load_expanded.return_value = ["a"]
    assert OpenLibraryListModel(store2)._explicit == {}


def test_model_data_rowcount_poison():
    m = OpenLibraryListModel()
    m.set_entries([_entry()])
    assert m.data(None) is None
    assert m.data(m.index(0), []) is None
    assert m.rowCount(None) == 2
    assert m.is_expanded([]) is False


def test_catalog_entry_bounds():
    e = CatalogEntry.from_dict(
        {
            "entry_id": HUGE,
            "_authority": HUGE,
            "title": HUGE,
            "_source_label": HUGE,
            "tags": [HUGE] * 100,
            "char_count": 10**30,
            "_claimed_by": HUGE,
            "_repo_id": HUGE,
            "_repo_url": HUGE,
            "_repo_max_entries": 10**30,
        }
    )
    assert e.entry_id == "" and e.authority == ""
    assert len(e.title) == 512 and len(e.source_label) == 512
    assert len(e.tags) == 64 and len(e.tags[0]) == 128
    assert e.char_count == MAX_QT_INT
    assert e.repo.max_entries == MAX_QT_INT
    assert e.repo.repo_id == "" and e.repo.url == ""
    legal = CatalogEntry.from_dict(_entry(_repo_max_entries=50, char_count=123))
    assert legal.repo.max_entries == 50 and legal.char_count == 123
