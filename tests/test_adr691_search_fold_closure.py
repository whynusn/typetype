"""ADR-691 收口：搜索折叠归单点（NFKC + casefold + 多词 AND）。

三处搜索面旧口径只做 lower/toLowerCase 整串子串（探针实测
全不命中）：全角查询「ＴＡＮＧ」搜不到半角标题、NFD 标题
搜不到 NFC 查询、多词换序「李白 唐诗」永不命中、全角空格
分隔、ß/ss、ﬁ 连字、① 兼容数字。本文件锁死 Python 单点
（utils.text_normalize.fold_for_search/search_tokens/
matches_search）与 QML 单点（helpers/SearchText.js，QJSEngine
实跑）样本一致，并静态锁死三处接线（开源文库模型、本地
列表面板、注册表发现页）。
"""

import json
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

from src.backend.models.dto.catalog_entry import CatalogEntry
from src.backend.utils.text_normalize import (
    fold_for_search,
    matches_search,
    search_tokens,
)

ROOT = Path(__file__).resolve().parents[1]

# 双实现一致性样本：全角/NFD/casefold 差异点/兼容字/不可见空格
PARITY_SAMPLES = [
    "ＴＡＮＧ １２３",
    "Cafe\u0301",
    "Straße ẞ",
    "ΟΣ ος",
    "ﬁle①",
    "唐诗\u200b三百",
    "\ufeff唐诗",
    "İ",
    "ＡＢＣ\u3000ｄｅｆ",
    "ﬀ",
    "Ǆeněk",
    "唐诗三百首",
    "",
]


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/SearchText.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    yield eng
    del app


def _eval(engine, expr):
    result = engine.evaluate(expr)
    assert not result.isError(), result.toString()
    return result


def test_fullwidth_and_nfd_match_both_directions():
    entry = CatalogEntry.from_dict({"title": "Tang Poetry 123"})
    assert entry.matches("ＴＡＮＧ")
    assert CatalogEntry.from_dict({"title": "Ｔａｎｇ诗选"}).matches("tang")
    assert CatalogEntry.from_dict({"title": "Cafe\u0301 诗选"}).matches("café")
    assert CatalogEntry.from_dict({"title": "Café 诗选"}).matches("cafe\u0301")


def test_multi_token_and_across_fields_and_order():
    entry = CatalogEntry.from_dict(
        {"title": "唐诗三百首", "tags": ["李白"], "category": "诗歌"}
    )
    assert entry.matches("李白 唐诗")
    assert entry.matches("唐诗　诗歌")  # 全角空格分隔
    assert entry.matches("唐诗  李白")  # 多余空白
    assert not entry.matches("李白 宋词")  # 一词不中整查不中
    assert not entry.matches("宋词")


def test_casefold_and_compat_folding():
    assert matches_search("Straße 练习", "strasse")
    assert matches_search("ﬁle 练习", "file")
    assert matches_search("第①篇", "1")
    assert matches_search("唐诗\u200b三百", "唐诗 三百")  # 零宽空格词界


def test_empty_query_matches_everything():
    assert matches_search("唐诗", "")
    assert matches_search("唐诗", " 　")
    assert CatalogEntry.from_dict({"title": "唐诗"}).matches("")
    assert search_tokens(" 李白　ＴＡＮＧ  唐诗 ") == ["李白", "tang", "唐诗"]


def test_fold_is_idempotent():
    for sample in PARITY_SAMPLES:
        assert fold_for_search(fold_for_search(sample)) == fold_for_search(sample)


def test_js_fold_parity_with_python(engine):
    for sample in PARITY_SAMPLES:
        got = _eval(
            engine,
            f"foldForSearch({json.dumps(sample, ensure_ascii=False)})",
        ).toString()
        assert got == fold_for_search(sample), sample


def test_js_matches_search_semantics(engine):
    cases = [
        ("Tang Poetry", "ＴＡＮＧ", True),
        ("唐诗三百首 李白", "李白 唐诗", True),
        ("唐诗 李白", "李白 宋词", False),
        ("唐诗", "", True),
        ("Straße", "strasse", True),
    ]
    for haystack, query, expected in cases:
        expr = "matchesSearch({}, {})".format(
            json.dumps(haystack, ensure_ascii=False),
            json.dumps(query, ensure_ascii=False),
        )
        assert _eval(engine, expr).toBool() is expected


def test_wiring_surfaces_use_single_point():
    panel = (ROOT / "src/qml/typing/TextSourceListPanel.qml").read_text(
        encoding="utf-8"
    )
    assert 'import "../helpers/SearchText.js" as SearchText' in panel
    assert "SearchText.matchesSearch(haystack, text)" in panel
    assert "toLowerCase().indexOf" not in panel

    dialog = (ROOT / "src/qml/hub/HubRegistryDiscoveryDialog.qml").read_text(
        encoding="utf-8"
    )
    assert 'import "../helpers/SearchText.js" as SearchText' in dialog
    assert "SearchText.matchesSearch(hay, root._searchText" in dialog

    model = (ROOT / "src/backend/presentation/models/open_library_model.py").read_text(
        encoding="utf-8"
    )
    # ADR-716：非 str 忽略 + 截断后仍走 search_tokens 单点
    assert '" ".join(search_tokens(text[:_MAX_SEARCH_CHARS]))' in model

    entry = (ROOT / "src/backend/models/dto/catalog_entry.py").read_text(
        encoding="utf-8"
    )
    assert "matches_search(haystack, needle)" in entry
