"""ADR-718：ai/wenlai/ziti/font/trainer/local_article 直达面形状收口。

探针：ai updateBaseUrl/Model/ApiFormat 十万字与容器直达 config
落盘、updateMaxChars 毒化驻留、api_key 容器进密钥环、回包
success="false" 冒充正文；wenlai login 凭据毒化先派发、
updateConfig strict_length="false" 落盘、选项回包裸崩/巨数
溢出、载文回包先写状态后崩；ziti setEnabled("false") 驻留、
load/import path 先派发、get_hint int 裸崩、hints 毒化驻留；
font add/remove path/name 毒化直达、remove 十万字回显、条目
isBundled="false"；trainer/local 段参数毒化先派发占 loading、
预览 unhashable id 裸崩、非 str 预览进缓存、目录/段回包巨数
溢出 Qt int。
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.backend.presentation.adapters.ai_text_adapter import AiTextAdapter
from src.backend.presentation.adapters.font_adapter import FontAdapter
from src.backend.presentation.adapters.local_article_adapter import (
    LocalArticleAdapter,
)
from src.backend.presentation.adapters.trainer_adapter import TrainerAdapter
from src.backend.presentation.adapters.wenlai_adapter import WenlaiAdapter
from src.backend.presentation.adapters.ziti_adapter import ZitiAdapter
from src.backend.utils.safe_numbers import MAX_QT_INT

HUGE = "x" * 100_000
POISON_IDENTITY = [None, [], {}, True, 123, "", HUGE, "a\x00b"]


class Pool:
    def __init__(self):
        self.started = []

    def start(self, worker):
        self.started.append(worker)


def _collect(obj, name):
    got = []
    getattr(obj, name).connect(lambda *a: got.append(a))
    return got


# --- AI ---


def _ai():
    cfg, llm, tok, uc = MagicMock(), MagicMock(), MagicMock(), MagicMock()
    adapter = AiTextAdapter(
        usecase=uc, llm_provider=llm, runtime_config=cfg, token_store=tok
    )
    adapter._thread_pool = Pool()
    return adapter, cfg, llm, tok


@pytest.mark.parametrize("value", POISON_IDENTITY)
@pytest.mark.parametrize("method", ["updateBaseUrl", "updateModel"])
def test_ai_identity_config_poison_rejected(method, value):
    adapter, cfg, llm, _ = _ai()
    changed = _collect(adapter, "configChanged")
    getattr(adapter, method)(value)
    cfg.update_ai_config.assert_not_called()
    llm.update_config.assert_not_called()
    assert changed  # 回滚信号


@pytest.mark.parametrize("value", POISON_IDENTITY + ["bogus"])
def test_ai_api_format_poison_rejected(value):
    adapter, cfg, llm, _ = _ai()
    adapter.updateApiFormat(value)
    cfg.update_ai_config.assert_not_called()
    llm.update_config.assert_not_called()


@pytest.mark.parametrize(
    "value", ["false", None, [], {}, True, 3.7, 10**30, -5, 0, 49, 100_001, "300"]
)
def test_ai_max_chars_poison_rejected(value):
    adapter, cfg, llm, _ = _ai()
    adapter.updateMaxChars(value)
    cfg.update_ai_config.assert_not_called()
    llm.update_config.assert_not_called()


def test_ai_config_legal_unchanged():
    adapter, cfg, llm, _ = _ai()
    adapter.updateBaseUrl("https://api.example.com/v1")
    adapter.updateModel("gpt-x")
    adapter.updateApiFormat("anthropic")
    adapter.updateMaxChars(50)
    adapter.updateMaxChars(100_000)
    assert cfg.update_ai_config.call_count == 5
    assert llm.update_config.call_count == 5


@pytest.mark.parametrize("value", POISON_IDENTITY)
def test_ai_api_key_poison_rejected(value):
    adapter, _, _, tok = _ai()
    assert adapter.updateApiKey(value) is False
    tok.save_token.assert_not_called()


def test_ai_api_key_legal():
    adapter, _, _, tok = _ai()
    tok.save_token.return_value = True
    assert adapter.updateApiKey("sk-test") is True
    tok.save_token.assert_called_once()


@pytest.mark.parametrize(
    "result",
    [
        None,
        "str",
        123,
        [],
        SimpleNamespace(success="false", text="t", title="x", error_message="e"),
        SimpleNamespace(success=1, text="t", title="x", error_message="e"),
        SimpleNamespace(success=True, text=None, title="x", error_message=""),
        SimpleNamespace(success=True, text=[], title="x", error_message=""),
        SimpleNamespace(success=False, text="", title="", error_message=HUGE),
        SimpleNamespace(success=False, text="", title="", error_message=None),
    ],
)
def test_ai_success_poison_fails_bounded(result):
    adapter, *_ = _ai()
    adapter._loading = True
    generated = _collect(adapter, "textGenerated")
    failed = _collect(adapter, "generationFailed")
    adapter._on_success(result, adapter._generation)
    assert not generated
    assert failed and len(failed[0][0]) <= 512
    assert adapter.loading is False


def test_ai_success_legal_title_truncated():
    adapter, *_ = _ai()
    adapter._loading = True
    generated = _collect(adapter, "textGenerated")
    adapter._on_success(
        SimpleNamespace(success=True, text="正文", title=HUGE, error_message=""),
        adapter._generation,
    )
    assert generated[0][0] == "正文"
    assert len(generated[0][1]) == 512


@pytest.mark.parametrize("chunk", [None, 123, [], {}])
def test_ai_chunk_non_str_dropped(chunk):
    adapter, *_ = _ai()
    adapter._loading = True
    chunks = _collect(adapter, "textChunk")
    adapter._on_chunk(chunk, adapter._generation)
    adapter._on_chunk("好", adapter._generation)
    assert chunks == [("好",)]


@pytest.mark.parametrize("msg", [None, 123, [], HUGE])
def test_ai_failed_bounded(msg):
    adapter, *_ = _ai()
    failed = _collect(adapter, "generationFailed")
    adapter._on_failed(msg, adapter._generation)
    assert failed and len(failed[0][0]) <= 512


# --- Wenlai ---


def _wenlai():
    gw, uc = MagicMock(), MagicMock()
    gw.config = SimpleNamespace(
        display_name="",
        username="u",
        base_url="https://x",
        length=0,
        difficulty_level=0,
        category="",
        segment_mode="manual",
        strict_length=False,
    )
    adapter = WenlaiAdapter(gateway=gw, load_usecase=uc)
    adapter._thread_pool = Pool()
    return adapter, gw


@pytest.mark.parametrize(
    "username,password",
    [
        (None, "p"),
        ([], "p"),
        (HUGE, "p"),
        ("", "p"),
        ("u", None),
        ("u", []),
        ("u", HUGE),
        ("u", ""),
        (123, 456),
    ],
)
def test_wenlai_login_poison_not_dispatched(username, password):
    adapter, _ = _wenlai()
    results = _collect(adapter, "loginResult")
    adapter.login(username, password)
    assert adapter._thread_pool.started == []
    assert results and results[0][0] is False
    assert len(results[0][1]) <= 512


def test_wenlai_login_legal_dispatched():
    adapter, _ = _wenlai()
    adapter.login("user", "secret")
    assert len(adapter._thread_pool.started) == 1


_WENLAI_BASE = dict(
    base_url="https://x",
    length=100,
    difficulty_level=1,
    category="c",
    segment_mode="manual",
    strict_length=True,
)


@pytest.mark.parametrize(
    "key,value",
    [
        ("base_url", None),
        ("base_url", []),
        ("base_url", ""),
        ("base_url", HUGE),
        ("length", "false"),
        ("length", None),
        ("length", True),
        ("length", 3.7),
        ("length", 10**30),
        ("length", -1),
        ("difficulty_level", "false"),
        ("difficulty_level", None),
        ("difficulty_level", 10**30),
        ("difficulty_level", -1),
        ("category", None),
        ("category", []),
        ("category", HUGE),
        ("segment_mode", None),
        ("segment_mode", []),
        ("segment_mode", "bogus"),
        ("segment_mode", HUGE),
        ("strict_length", "false"),
        ("strict_length", 1),
        ("strict_length", 0),
        ("strict_length", None),
        ("strict_length", []),
    ],
)
def test_wenlai_update_config_poison_rejected(key, value):
    adapter, gw = _wenlai()
    changed = _collect(adapter, "configChanged")
    kw = dict(_WENLAI_BASE)
    kw[key] = value
    adapter.updateConfig(
        kw["base_url"],
        kw["length"],
        kw["difficulty_level"],
        kw["category"],
        kw["segment_mode"],
        kw["strict_length"],
    )
    gw.update_config.assert_not_called()
    assert changed


def test_wenlai_update_config_legal():
    adapter, gw = _wenlai()
    adapter.updateConfig("https://x", 0, 0, "", "auto", False)
    gw.update_config.assert_called_once()


@pytest.mark.parametrize("items", [None, "abc", {}, 123])
def test_wenlai_difficulties_non_list_fails(items):
    adapter, _ = _wenlai()
    loaded = _collect(adapter, "difficultiesLoaded")
    failed = _collect(adapter, "optionsLoadFailed")
    adapter._on_difficulties_loaded(items)
    assert not loaded
    assert failed and failed[0][0] == "difficulties"


def test_wenlai_difficulties_items_cleaned():
    adapter, _ = _wenlai()
    loaded = _collect(adapter, "difficultiesLoaded")
    adapter._on_difficulties_loaded(
        [
            None,
            SimpleNamespace(id=10**30, name=HUGE, count=10**30),
            SimpleNamespace(id="x", name="n", count=1),
            SimpleNamespace(id=2, name=HUGE, count=10**30),
        ]
    )
    assert loaded[0][0] == [{"id": 2, "name": "x" * 512, "count": MAX_QT_INT}]


@pytest.mark.parametrize("items", [None, "abc", {}, 123])
def test_wenlai_categories_non_list_fails(items):
    adapter, _ = _wenlai()
    loaded = _collect(adapter, "categoriesLoaded")
    failed = _collect(adapter, "optionsLoadFailed")
    adapter._on_categories_loaded(items)
    assert not loaded
    assert failed and failed[0][0] == "categories"


def test_wenlai_categories_items_cleaned():
    adapter, _ = _wenlai()
    loaded = _collect(adapter, "categoriesLoaded")
    adapter._on_categories_loaded(
        [
            None,
            SimpleNamespace(code=HUGE, name=None),
            SimpleNamespace(code="c1", name=HUGE),
        ]
    )
    assert loaded[0][0] == [{"code": "c1", "name": "x" * 512}]


@pytest.mark.parametrize(
    "result",
    [
        None,
        "str",
        [],
        SimpleNamespace(text=None),
        SimpleNamespace(text=SimpleNamespace(content=None, display_title="t")),
        SimpleNamespace(text=SimpleNamespace(content=[], display_title="t")),
    ],
)
def test_wenlai_text_poison_no_state_write(result):
    adapter, _ = _wenlai()
    loaded = _collect(adapter, "textLoaded")
    failed = _collect(adapter, "loadFailed")
    adapter._on_text_loaded(result)
    assert not loaded and failed
    assert adapter.current_text is None
    assert adapter.is_active is False


def test_wenlai_text_legal_title_truncated():
    adapter, _ = _wenlai()
    loaded = _collect(adapter, "textLoaded")
    text = SimpleNamespace(content="正文内容", display_title=HUGE)
    adapter._on_text_loaded(SimpleNamespace(text=text))
    assert loaded and len(loaded[0][1]) == 512
    assert adapter.is_active is True


@pytest.mark.parametrize("msg", [None, 123, [], HUGE])
def test_wenlai_failed_bounded(msg):
    adapter, _ = _wenlai()
    failed = _collect(adapter, "loadFailed")
    adapter._on_failed(msg)
    assert failed and len(failed[0][0]) <= 512


# --- Ziti ---


def _ziti():
    gw = MagicMock()
    adapter = ZitiAdapter(gateway=gw)
    adapter._thread_pool = Pool()
    return adapter, gw


@pytest.mark.parametrize("value", ["false", "true", 1, 0, None, []])
def test_ziti_set_enabled_poison_rejected(value):
    adapter, _ = _ziti()
    adapter.setEnabled(value)
    assert adapter.enabled is False


def test_ziti_set_enabled_legal():
    adapter, _ = _ziti()
    adapter.setEnabled(True)
    assert adapter.enabled is True
    adapter.setEnabled(False)
    assert adapter.enabled is False


@pytest.mark.parametrize("value", POISON_IDENTITY)
@pytest.mark.parametrize(
    "method,signal",
    [("loadScheme", "schemeLoadFailed"), ("importScheme", "schemeImportFailed")],
)
def test_ziti_path_poison_not_dispatched(method, signal, value):
    adapter, _ = _ziti()
    failed = _collect(adapter, signal)
    getattr(adapter, method)(value)
    assert adapter._thread_pool.started == []
    assert failed and len(failed[0][0]) <= 512


@pytest.mark.parametrize("char", [None, [], {}, 123, ""])
def test_ziti_get_hint_poison(char):
    adapter, _ = _ziti()
    adapter._hints = {"a": "hint"}
    assert adapter.get_hint(char) == ""
    assert adapter.get_hint("a") == "hint"


@pytest.mark.parametrize("schemes", [None, "abc", {}, 123])
def test_ziti_schemes_non_list_fails(schemes):
    adapter, _ = _ziti()
    loaded = _collect(adapter, "schemesLoaded")
    failed = _collect(adapter, "schemesLoadFailed")
    adapter._on_schemes_loaded(schemes)
    assert not loaded and failed


def test_ziti_schemes_items_cleaned():
    adapter, _ = _ziti()
    loaded = _collect(adapter, "schemesLoaded")
    adapter._on_schemes_loaded(
        [
            {"name": HUGE, "entryCount": 1},
            {"name": "s1", "entryCount": 10**30},
            "junk",
        ]
    )
    assert loaded[0][0] == [{"name": "s1", "entryCount": MAX_QT_INT}]


@pytest.mark.parametrize(
    "data",
    [
        None,
        "str",
        SimpleNamespace(scheme=None, hints={}),
        SimpleNamespace(scheme=SimpleNamespace(name=HUGE), hints={}),
        SimpleNamespace(scheme=SimpleNamespace(name="s"), hints=None),
        SimpleNamespace(scheme=SimpleNamespace(name="s"), hints=[("a", "b")]),
    ],
)
def test_ziti_scheme_loaded_poison_no_state_write(data):
    adapter, _ = _ziti()
    adapter._current_scheme = "old"
    adapter._hints = {"a": "old"}
    failed = _collect(adapter, "schemeLoadFailed")
    adapter._on_scheme_loaded(data)
    assert failed
    assert adapter.current_scheme == "old"
    assert adapter._hints == {"a": "old"}


def test_ziti_scheme_loaded_hints_cleaned():
    adapter, _ = _ziti()
    loaded = _collect(adapter, "schemeLoaded")
    adapter._on_scheme_loaded(
        SimpleNamespace(
            scheme=SimpleNamespace(name="s1"),
            hints={"a": "hint", "ab": "drop", "b": None, HUGE: HUGE, "c": HUGE},
        )
    )
    assert adapter.current_scheme == "s1"
    assert adapter._hints == {"a": "hint", "c": "x" * 512}
    assert loaded[0] == ("s1", 2)


@pytest.mark.parametrize("name", [None, [], HUGE, 123, ""])
def test_ziti_imported_poison_not_dispatched(name):
    adapter, _ = _ziti()
    failed = _collect(adapter, "schemeImportFailed")
    adapter._on_scheme_imported(name)
    assert adapter._thread_pool.started == []
    assert failed


def test_ziti_list_schemes_gateway_poison():
    adapter, gw = _ziti()
    gw.list_schemes.return_value = None
    with pytest.raises(ValueError):
        adapter._list_schemes()
    gw.list_schemes.return_value = [
        None,
        SimpleNamespace(name=HUGE, entry_count=1),
        SimpleNamespace(name="s1", entry_count=10**30),
    ]
    assert adapter._list_schemes() == [{"name": "s1", "entryCount": MAX_QT_INT}]


# --- Font ---


def _font():
    gw = MagicMock()
    return FontAdapter(gateway=gw), gw


@pytest.mark.parametrize("value", POISON_IDENTITY)
def test_font_add_poison_rejected(value):
    adapter, gw = _font()
    added = _collect(adapter, "fontAdded")
    adapter.addFont(value)
    gw.add_font.assert_not_called()
    assert added and added[0][0] is False


@pytest.mark.parametrize("value", POISON_IDENTITY)
def test_font_remove_poison_rejected(value):
    adapter, gw = _font()
    removed = _collect(adapter, "fontRemoved")
    adapter.removeFont(value)
    gw.remove_font.assert_not_called()
    assert removed and removed[0][0] is False
    assert len(removed[0][1]) <= 512


def test_font_entries_cleaned():
    adapter, gw = _font()
    loaded = _collect(adapter, "fontsLoaded")
    gw.list_fonts.return_value = [
        None,
        SimpleNamespace(
            name=HUGE, file_path="/f.ttf", file_name="f.ttf", is_bundled=True
        ),
        SimpleNamespace(
            name="F1", file_path="/f1.ttf", file_name="f1.ttf", is_bundled="false"
        ),
        SimpleNamespace(
            name="F2", file_path="/f2.ttf", file_name="f2.ttf", is_bundled=True
        ),
    ]
    adapter.loadFonts()
    assert loaded[0][0] == [
        {"name": "F1", "filePath": "/f1.ttf", "fileName": "f1.ttf", "isBundled": False},
        {"name": "F2", "filePath": "/f2.ttf", "fileName": "f2.ttf", "isBundled": True},
    ]


@pytest.mark.parametrize("entries", [None, "abc", {}, 123])
def test_font_entries_non_list_fails(entries):
    adapter, gw = _font()
    loaded = _collect(adapter, "fontsLoaded")
    failed = _collect(adapter, "fontsLoadFailed")
    gw.list_fonts.return_value = entries
    adapter.loadFonts()
    assert not loaded and failed


# --- Trainer ---


def _trainer():
    gw, uc = MagicMock(), MagicMock()
    adapter = TrainerAdapter(gateway=gw, load_segment_usecase=uc)
    adapter._thread_pool = Pool()
    return adapter, gw, uc


@pytest.mark.parametrize(
    "args",
    [
        (None, 1, 10),
        ([], 1, 10),
        (HUGE, 1, 10),
        ("", 1, 10),
        ("id", None, 10),
        ("id", "false", 10),
        ("id", True, 10),
        ("id", 3.7, 10),
        ("id", 10**30, 10),
        ("id", 0, 10),
        ("id", -1, 10),
        ("id", 1, None),
        ("id", 1, 0),
        ("id", 1, -5),
        ("id", 1, 10**30),
        ("id", 1, "10"),
    ],
)
def test_trainer_segment_poison_not_dispatched(args):
    adapter, _, _ = _trainer()
    failed = _collect(adapter, "trainerSegmentLoadFailed")
    adapter.loadTrainerSegment(*args)
    assert adapter._thread_pool.started == []
    assert adapter.trainer_loading is False
    assert failed and len(failed[0][0]) <= 512


@pytest.mark.parametrize(
    "kw",
    [
        dict(full_shuffle="false"),
        dict(full_shuffle=1),
        dict(seed=True),
        dict(seed=HUGE),
        dict(seed=10**30),
        dict(seed="1"),
        dict(seed=-1),
    ],
)
def test_trainer_segment_shuffle_seed_poison(kw):
    adapter, _, _ = _trainer()
    adapter.loadTrainerSegment("id", 1, 10, **kw)
    assert adapter._thread_pool.started == []


def test_trainer_segment_legal_dispatched():
    adapter, _, _ = _trainer()
    adapter.loadTrainerSegment("id", 1, 10, full_shuffle=True, seed=42)
    assert len(adapter._thread_pool.started) == 1


@pytest.mark.parametrize("value", POISON_IDENTITY)
def test_trainer_preview_poison_not_dispatched(value):
    adapter, _, _ = _trainer()
    failed = _collect(adapter, "trainerPreviewFailed")
    adapter.loadTrainerPreview(value)
    assert adapter._thread_pool.started == []
    assert failed


@pytest.mark.parametrize("value", [None, "false", True, 3.7, 10**30, -1, 0])
def test_trainer_set_segment_poison(value):
    adapter, _, _ = _trainer()
    failed = _collect(adapter, "trainerSegmentLoadFailed")
    adapter.setTrainerSegment(value)
    assert adapter._thread_pool.started == []
    assert failed


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "abc",
        [],
        {"trainerId": HUGE, "content": "x"},
        {"trainerId": "t", "content": None},
    ],
)
def test_trainer_segment_payload_poison_fails(payload):
    adapter, _, _ = _trainer()
    loaded = _collect(adapter, "trainerSegmentLoaded")
    failed = _collect(adapter, "trainerSegmentLoadFailed")
    adapter._on_segment_loaded(adapter._request_generation, payload)
    assert not loaded and failed


def test_trainer_segment_payload_cleaned():
    adapter, _, _ = _trainer()
    loaded = _collect(adapter, "trainerSegmentLoaded")
    adapter._on_segment_loaded(
        adapter._request_generation,
        {
            "trainerId": "t1",
            "title": HUGE,
            "content": "正文",
            "items": ["a", None, 1, "b"],
            "index": 10**30,
            "total": None,
            "mode": HUGE,
            "groupSize": "false",
        },
    )
    payload = loaded[0][0]
    assert payload["index"] == MAX_QT_INT
    assert payload["total"] == 0
    assert payload["items"] == ["a", "b"]
    assert len(payload["title"]) == 512
    assert len(payload["mode"]) == 64
    assert payload["groupSize"] == 0


@pytest.mark.parametrize("items", [None, "abc", {}, 123])
def test_trainer_catalog_non_list_fails(items):
    adapter, _, _ = _trainer()
    loaded = _collect(adapter, "trainersLoaded")
    failed = _collect(adapter, "trainersLoadFailed")
    adapter._on_trainers_loaded(adapter._request_generation, items)
    assert not loaded and failed


def test_trainer_catalog_items_cleaned():
    adapter, gw, _ = _trainer()
    gw.list_trainers.return_value = [
        None,
        SimpleNamespace(
            trainer_id=HUGE, title="t", path="/p", entry_count=1, modified_timestamp=1.0
        ),
        SimpleNamespace(
            trainer_id="t1",
            title=HUGE,
            path="/p1",
            entry_count=10**30,
            modified_timestamp=10**30,
        ),
    ]
    items = adapter._list_trainers()
    assert len(items) == 1
    assert items[0]["entryCount"] == MAX_QT_INT
    assert items[0]["modifiedTimestamp"] == 10.0**12
    assert len(items[0]["title"]) == 512


@pytest.mark.parametrize("content", [None, 123, [], {}])
def test_trainer_preview_content_poison_not_cached(content):
    adapter, _, _ = _trainer()
    adapter._current_preview_trainer_id = "id1"
    loaded = _collect(adapter, "trainerPreviewLoaded")
    failed = _collect(adapter, "trainerPreviewFailed")
    adapter._on_preview_loaded(adapter._preview_request_generation, content)
    assert not loaded and failed
    assert adapter._preview_cache == {}


@pytest.mark.parametrize("msg", [None, 123, HUGE])
def test_trainer_preview_failed_bounded(msg):
    adapter, _, _ = _trainer()
    failed = _collect(adapter, "trainerPreviewFailed")
    adapter._on_preview_failed(adapter._preview_request_generation, msg)
    assert failed and len(failed[0][0]) <= 512


# --- Local article ---


def _local():
    gw, uc = MagicMock(), MagicMock()
    adapter = LocalArticleAdapter(gateway=gw, load_segment_usecase=uc)
    adapter._thread_pool = Pool()
    return adapter, gw, uc


@pytest.mark.parametrize(
    "args",
    [
        (None, 1, 10),
        ([], 1, 10),
        (HUGE, 1, 10),
        ("", 1, 10),
        ("id", None, 10),
        ("id", True, 10),
        ("id", 10**30, 10),
        ("id", 0, 10),
        ("id", 1, None),
        ("id", 1, 0),
        ("id", 1, 10**30),
    ],
)
def test_local_segment_poison_not_dispatched(args):
    adapter, _, _ = _local()
    failed = _collect(adapter, "localArticleSegmentLoadFailed")
    adapter.loadLocalArticleSegment(*args)
    assert adapter._thread_pool.started == []
    assert adapter.local_article_loading is False
    assert failed


def test_local_segment_legal_dispatched():
    adapter, _, _ = _local()
    adapter.loadLocalArticleSegment("a1", 1, 500)
    assert len(adapter._thread_pool.started) == 1


@pytest.mark.parametrize("value", POISON_IDENTITY)
@pytest.mark.parametrize(
    "method,signal",
    [
        ("deleteArticle", "localArticleDeleted"),
        ("loadLocalArticlePreview", "localArticlePreviewFailed"),
    ],
)
def test_local_id_poison_not_dispatched(method, signal, value):
    adapter, _, _ = _local()
    failed = _collect(adapter, signal)
    getattr(adapter, method)(value)
    assert adapter._thread_pool.started == []
    assert failed


@pytest.mark.parametrize(
    "args",
    [
        (None, "t"),
        ([], "t"),
        (HUGE, "t"),
        ("id", None),
        ("id", []),
        ("id", HUGE),
        ("id", ""),
        ("", "t"),
    ],
)
def test_local_rename_poison_not_dispatched(args):
    adapter, _, _ = _local()
    failed = _collect(adapter, "localArticleRenamed")
    adapter.renameArticle(*args)
    assert adapter._thread_pool.started == []
    assert failed and failed[0][0] is False


@pytest.mark.parametrize("value", [None, [], HUGE, ""])
def test_local_direct_reads_poison(value):
    adapter, gw, _ = _local()
    assert adapter.get_full_article_content(value) == ""
    assert adapter.get_article_title(value) == ""
    assert adapter.resolve_article_path(value) is None
    gw.load_content.assert_not_called()
    gw.get_article.assert_not_called()
    gw.resolve_article_path.assert_not_called()


def test_local_direct_reads_return_cleaned():
    adapter, gw, _ = _local()
    gw.load_content.return_value = None
    assert adapter.get_full_article_content("a1") == ""
    gw.get_article.return_value = SimpleNamespace(title=HUGE)
    assert len(adapter.get_article_title("a1")) == 512
    gw.resolve_article_path.return_value = HUGE
    assert adapter.resolve_article_path("a1") is None
    gw.resolve_article_path.return_value = "/tmp/a.txt"
    assert adapter.resolve_article_path("a1") == "/tmp/a.txt"


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "abc",
        [],
        {"articleId": HUGE, "content": "x"},
        {"articleId": "a", "content": None},
    ],
)
def test_local_segment_payload_poison_fails(payload):
    adapter, _, _ = _local()
    loaded = _collect(adapter, "localArticleSegmentLoaded")
    failed = _collect(adapter, "localArticleSegmentLoadFailed")
    adapter._on_segment_loaded(adapter._request_generation, payload)
    assert not loaded and failed


def test_local_segment_payload_cleaned():
    adapter, _, _ = _local()
    loaded = _collect(adapter, "localArticleSegmentLoaded")
    adapter._on_segment_loaded(
        adapter._request_generation,
        {
            "articleId": "a1",
            "title": HUGE,
            "content": "正文",
            "index": 10**30,
            "total": None,
        },
    )
    assert loaded[0][0]["index"] == MAX_QT_INT
    assert loaded[0][0]["total"] == 0
    assert len(loaded[0][0]["title"]) == 512


@pytest.mark.parametrize("items", [None, "abc", {}, 123])
def test_local_catalog_non_list_fails(items):
    adapter, _, _ = _local()
    loaded = _collect(adapter, "localArticlesLoaded")
    failed = _collect(adapter, "localArticlesLoadFailed")
    adapter._on_articles_loaded(adapter._request_generation, items)
    assert not loaded and failed


def test_local_catalog_items_cleaned():
    adapter, gw, _ = _local()
    gw.list_articles.return_value = [
        None,
        SimpleNamespace(
            article_id=HUGE,
            title="t",
            path="/p",
            char_count=1,
            modified_timestamp=1.0,
            is_bundled=True,
        ),
        SimpleNamespace(
            article_id="a1",
            title=HUGE,
            path="/p1",
            char_count=10**30,
            modified_timestamp=10**30,
            is_bundled="false",
        ),
    ]
    items = adapter._list_articles()
    assert len(items) == 1
    assert items[0]["charCount"] == MAX_QT_INT
    assert items[0]["isBundled"] is False
    assert len(items[0]["title"]) == 512


@pytest.mark.parametrize("content", [None, 123, [], {}])
def test_local_preview_content_poison_not_cached(content):
    adapter, _, _ = _local()
    adapter._current_preview_article_id = "a1"
    loaded = _collect(adapter, "localArticlePreviewLoaded")
    failed = _collect(adapter, "localArticlePreviewFailed")
    adapter._on_preview_loaded(adapter._preview_request_generation, content)
    assert not loaded and failed
    assert adapter._preview_cache == {}


@pytest.mark.parametrize("msg", [None, 123, HUGE])
def test_local_preview_failed_bounded(msg):
    adapter, _, _ = _local()
    failed = _collect(adapter, "localArticlePreviewFailed")
    adapter._on_preview_failed(adapter._preview_request_generation, msg)
    assert failed and len(failed[0][0]) <= 512
