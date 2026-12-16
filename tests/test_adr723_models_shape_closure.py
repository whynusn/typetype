"""ADR-723: models DTO/entity 直达面形状收口。

探针实证：CatalogEntry.from_dict 非 dict 裸崩/raw 嵌套别名/
preview 十万字/tags tuple 被丢/直接构造 tags=str 逐字匹配/
matches(None) 裸崩/source_type=list unhashable；Score DTO
毒化驻留+slow 别名、to_html 未转义+peak inf、value_format
填充爆炸、enabled 串逐字/unhashable、slow_chars_limit 毒化
裸崩、items=str/slow_chars=dict 裸崩；WenlaiText 毒化裸崩/
NaN 展示/sort_num=True 展示 True；FetchedText/UpdateInfo/
Ziti 别名+毒化；FontEntry is_bundled='false' 为真；
SessionStat 构造毒化裸崩/驻留、slow_chars 别名/串/毒化；
CharStat/DailyCharStat accumulate 假 bool、merge/add 毒化
部分写/绕过字段驻留/跨实体裸崩。另走查 local_article/
text_session/trainer DTO 同类问题。
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from src.backend.models.dto.catalog_entry import CatalogEntry, RepoRef
from src.backend.models.dto.fetched_text import FetchedText
from src.backend.models.dto.font_entry import FontEntry
from src.backend.models.dto.local_article import (
    LocalArticleCatalogItem,
    LocalArticleSegment,
)
from src.backend.models.dto.score_dto import ScoreSummaryDTO, ScoreSummaryItemDTO
from src.backend.models.dto.text_session import SegmentResult, TextHandle, TextKind
from src.backend.models.dto.trainer import (
    TrainerCatalogItem,
    TrainerLexicon,
    TrainerSegment,
)
from src.backend.models.dto.update_info import UpdateInfo
from src.backend.models.dto.wenlai_dto import (
    WenlaiCategory,
    WenlaiDifficulty,
    WenlaiLoginResult,
    WenlaiText,
)
from src.backend.models.dto.ziti import ZitiScheme, ZitiSchemeData
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat
from src.backend.models.entity.session_stat import SessionStat

HUGE = "x" * 100_000
NAN = float("nan")
INF = float("inf")


# --- CatalogEntry ---


@pytest.mark.parametrize("poison", [None, [1], "x", 5, {"a"}])
def test_catalog_from_dict_non_dict_no_crash(poison):
    entry = CatalogEntry.from_dict(poison)
    assert entry.entry_id == "" and entry.raw == {}


def test_catalog_raw_deep_alias_and_preview_bounded():
    raw = {
        "entry_id": "e",
        "authority": "a",
        "tags": ["t"],
        "nested": {"k": 1},
        "content": HUGE,
    }
    entry = CatalogEntry.from_dict(raw)
    raw["nested"]["k"] = 99
    raw["tags"].append("u")
    assert entry.raw["nested"] == {"k": 1}
    assert entry.tags == ("t",)
    assert len(entry.preview) == 512
    # 全文仍在 raw 载入协议里（正文不截断）
    assert entry.raw["content"] == HUGE


def test_catalog_tags_tuple_kept_and_str_not_split():
    assert CatalogEntry.from_dict({"tags": ("t", "u")}).tags == ("t", "u")
    entry = CatalogEntry(entry_id="e", authority="a", title="T", tags="abc")
    assert entry.tags == ()
    assert not entry.matches("b")
    assert entry.matches("T")


@pytest.mark.parametrize("needle", [None, 5, ["x"], {"a": 1}])
def test_catalog_matches_poison_needle(needle):
    assert CatalogEntry(entry_id="e", authority="a", title="T").matches(needle) is False


def test_catalog_direct_construction_poison():
    entry = CatalogEntry(
        entry_id=HUGE,
        authority=["a"],
        title=HUGE,
        source_type=["ott-rule"],
        preview=HUGE,
        char_count=10**30,
        repo="nope",
        raw=[1],
    )
    assert entry.entry_id == "" and entry.authority == ""
    assert len(entry.title) == 512 and len(entry.preview) == 512
    assert entry.on_demand is False
    assert entry.char_count == 2**31 - 1
    assert entry.repo == RepoRef() and entry.raw == {}
    repo = RepoRef(repo_id=HUGE, name=HUGE, max_entries=NAN)
    assert repo.repo_id == "" and len(repo.name) == 512 and repo.max_entries == 0


def test_catalog_legal_unchanged():
    entry = CatalogEntry.from_dict(
        {
            "entry_id": "x",
            "authority": "a",
            "title": "标题",
            "_source_type": "ott-rule",
            "content": "全文",
            "tags": ["甲"],
            "char_count": 12,
        }
    )
    assert entry.on_demand is True and entry.preview == "全文"
    assert entry.matches("甲") and entry.char_count == 12


# --- Score DTO ---


def _poison_score_data():
    return SimpleNamespace(
        speed=NAN,
        keyStroke=INF,
        codeLength=1,
        wrong_char_count="5",
        correction_count=0,
        backspace_count=0,
        keyAccuracy=90,
        char_count=10,
        time=60,
        key_stroke_count=20,
        word_typing_rate=INF,
        biao_ding_count=0,
        peak_speed=INF,
        peak_key_stroke=NAN,
        peak_code_length=INF,
        slow_chars=[("a", 1.0)],
    )


def test_score_from_score_data_poison_and_alias():
    data = _poison_score_data()
    dto = ScoreSummaryDTO.from_score_data(data)
    data.slow_chars.append(("b", 2.0))
    assert dto.items[0].value == 0
    assert dto.peak_speed == 0.0 and dto.peak_code_length == 0.0
    assert dto.slow_chars == [("a", 1.0)]
    text = dto.to_clipboard_text()
    assert "nan" not in text and "inf" not in text


@pytest.mark.parametrize("poison", [None, [], "x", 5])
def test_score_from_score_data_non_object(poison):
    dto = ScoreSummaryDTO.from_score_data(poison)
    assert len(dto.items) == 12
    assert "nan" not in dto.to_plain_text()


def test_score_to_html_escapes_and_peak_finite():
    dto = ScoreSummaryDTO(
        items=[
            ScoreSummaryItemDTO("speed", "<script>x</script>", 1.0, "<b>u</b>", ".2f")
        ],
        peak_speed=INF,
        peak_key_stroke=1,
        peak_code_length=1,
        slow_chars=[("<i>a</i>", 1.0)],
    )
    html = dto.to_html()
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<i>a</i>" not in html and "inf" not in html
    # 纯文本不转义
    assert "<script>x</script>" in dto.to_plain_text()


def test_score_value_format_whitelist_no_padding_bomb():
    dto = ScoreSummaryDTO(items=[ScoreSummaryItemDTO("speed", "s", 1.0, "", ">100000")])
    assert len(dto.to_clipboard_text()) < 100
    item = ScoreSummaryItemDTO("speed", "s", "5", "", "d")
    assert item.value == 0
    assert ScoreSummaryItemDTO("speed", "s", 3.7, "", "d").value == 3


@pytest.mark.parametrize(
    "enabled", ["peak", [["peak"]], {"peak": 1}, 5, [None, ["peak"]]]
)
def test_score_enabled_poison(enabled):
    dto = ScoreSummaryDTO(
        items=[ScoreSummaryItemDTO("speed", "速度", 1.0, "", ".2f")],
        peak_speed=10.0,
        slow_chars=[("a", 1.0)],
    )
    text = dto.to_clipboard_text(enabled_optional_keys=enabled)
    assert "峰值" not in text and "慢字" not in text
    assert "峰值" in dto.to_clipboard_text(enabled_optional_keys=["peak"])


@pytest.mark.parametrize("limit", ["5", None, NAN, INF, True, 2.5, -1, [1]])
def test_score_slow_chars_limit_poison(limit):
    dto = ScoreSummaryDTO(items=[], slow_chars=[("a", 1.0)])
    assert "慢字" not in dto.to_clipboard_text(slow_chars_limit=limit)
    assert "慢字:a(1.0s)" in dto.to_clipboard_text(slow_chars_limit=1)
    assert "慢字" in dto.to_clipboard_text(slow_chars_limit=10**30)


@pytest.mark.parametrize(
    "items,slow",
    [("abc", None), ([], {"a": 1}), (None, "ab"), ([{"k": 1}], [("a", "5")])],
)
def test_score_items_slow_poison_no_crash(items, slow):
    dto = ScoreSummaryDTO(items=items, slow_chars=slow)
    assert isinstance(dto.to_clipboard_text(), str)
    assert isinstance(dto.to_html(), str)


def test_score_legal_unchanged():
    dto = ScoreSummaryDTO.from_score_data(
        SessionStat(
            time=60.0,
            key_stroke_count=300,
            char_count=240,
            wrong_char_count=10,
            slow_chars=[("a", 2.0)],
        )
    )
    text = dto.to_clipboard_text()
    assert "速度240.00" in text and "慢字:a(2.0s)" in text


# --- Wenlai ---


def test_wenlai_text_poison():
    text = WenlaiText(
        title=HUGE,
        content=["a"],
        mark=123,
        sort_num="5",
        difficulty_label="L",
        difficulty_score="5",
        category=HUGE,
    )
    assert len(text.title) == 4096 and text.content == "" and text.mark == ""
    assert text.sort_num == 0 and text.category == ""
    assert text.display_title.startswith("[L(0.00)]")
    assert text.progress_text == ""
    assert "字数0" in text.sender_content
    nan_text = WenlaiText(
        title="T", content="c", difficulty_label="L", difficulty_score=NAN
    )
    assert "nan" not in nan_text.display_title
    assert WenlaiText(title="T", content="c", sort_num=True).progress_text == ""
    assert WenlaiText(title="T", content=HUGE).content == HUGE  # 正文无上限


def test_wenlai_other_dtos_poison_and_legal():
    login = WenlaiLoginResult(token=HUGE, user_id="5", username=HUGE)
    assert login.token == "" and login.user_id == 0 and len(login.username) == 512
    assert WenlaiLoginResult(token="t", user_id=7, username="u").user_id == 7
    diff = WenlaiDifficulty(id=True, name=HUGE, count=NAN)
    assert diff.id == 0 and diff.count == 0 and len(diff.name) == 512
    cat = WenlaiCategory(code=HUGE, name="名")
    assert cat.code == "" and cat.name == "名"


# --- FetchedText / UpdateInfo / Ziti / FontEntry ---


def test_fetched_update_ziti_alias_and_poison():
    entries = [{"a": {"k": 1}}]
    fetched = FetchedText(
        content="c",
        text_id="5",
        entries=entries,
        segment_count=NAN,
        entry_id=HUGE,
        title=HUGE,
    )
    entries[0]["a"]["k"] = 99
    entries.append({"b": 2})
    assert fetched.entries == [{"a": {"k": 1}}]
    assert fetched.segment_count == 0 and fetched.text_id is None
    assert fetched.entry_id == "" and len(fetched.title) == 512
    assert FetchedText(content=HUGE, text_id=7).content == HUGE
    assert FetchedText(content="c", text_id=7).text_id == 7

    assets = [{"name": "x", "nested": {"k": 1}}]
    update = UpdateInfo(version=HUGE, assets=assets, source="s", release_notes=HUGE * 2)
    assets[0]["nested"]["k"] = 99
    assert update.version == "" and update.assets[0]["nested"] == {"k": 1}
    assert len(update.release_notes) == 128 * 1024
    assert UpdateInfo(version="1.2.3", assets=[], source="manifest").version == "1.2.3"
    assert UpdateInfo(version="1", assets="nope", source=5).assets == []

    hints = {"a": "b"}
    data = ZitiSchemeData(scheme=ZitiScheme("s", 1), hints=hints)
    hints["c"] = "d"
    assert data.hints == {"a": "b"}
    poison = ZitiSchemeData(scheme="nope", hints={HUGE: "v", "k": 5, 1: "v"})
    assert poison.scheme == ZitiScheme("", 0) and poison.hints == {}
    assert ZitiScheme(name=HUGE, entry_count="5").entry_count == 0


@pytest.mark.parametrize("poison", ["false", 1, [], None, "true"])
def test_font_entry_bool_only_true_bool(poison):
    assert FontEntry("n", "p", "f", poison).is_bundled is False
    assert FontEntry("n", "p", "f", True).is_bundled is True
    assert FontEntry(HUGE, HUGE, "f", False).file_path == ""


# --- local_article / text_session / trainer ---


def test_local_article_text_session_trainer_poison():
    item = LocalArticleCatalogItem(HUGE, HUGE, HUGE, NAN, INF, "false")
    assert item.article_id == "" and item.path == ""
    assert item.char_count == 0 and item.modified_timestamp == 0.0
    assert item.is_bundled is False and len(item.title) == 512
    segment = LocalArticleSegment("a", "t", ["x"], "1", -5)
    assert segment.content == "" and segment.index == 0 and segment.total == 0
    assert LocalArticleSegment("a", "t", HUGE, 1, 2).content == HUGE

    handle = TextHandle(
        kind="custom",
        identifier=HUGE,
        title=HUGE,
        char_count=10**30,
        version=HUGE,
        server_text_id="5",
    )
    assert handle.kind is TextKind.MEMORY_TEXT
    assert handle.identifier == "" and handle.version == ""
    assert handle.server_text_id is None and len(handle.title) == 512
    legal = TextHandle(
        kind="ott",
        identifier="id",
        title="t",
        char_count=3,
        version="1",
        server_text_id=7,
    )
    assert legal.kind is TextKind.OTT and legal.server_text_id == 7
    seg = SegmentResult(content=None, index=NAN, total="5")
    assert seg.content == "" and seg.index == 0 and seg.total == 0

    catalog = TrainerCatalogItem(HUGE, HUGE, HUGE, "5", NAN)
    assert catalog.trainer_id == "" and catalog.entry_count == 0
    groups = [["甲", 5], "乙丙"]
    lexicon = TrainerLexicon("t", "标题", HUGE, groups, True)
    groups[0].append("丁")
    assert lexicon.groups == (("甲",), ())
    assert lexicon.group_size == 0 and len(lexicon.mode) == 512
    tseg = TrainerSegment("t", "标题", HUGE, "甲乙", NAN, INF, "fixed", "5")
    assert tseg.content == HUGE and tseg.items == ()
    assert tseg.index == 0 and tseg.total == 0 and tseg.group_size == 0


# --- SessionStat ---


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(time="5"),
        dict(time=None),
        dict(char_count=[1]),
        dict(longest_wrong_streak="5"),
        dict(avg_correct_streak=None),
        dict(time=NAN),
        dict(peak_speed=INF),
        dict(biao_ding_count=-3),
    ],
)
def test_session_stat_construction_poison_no_crash(kwargs):
    stat = SessionStat(**kwargs)
    assert math.isfinite(stat.speed) and math.isfinite(stat.accuracy)


def test_session_stat_poison_not_resident():
    stat = SessionStat(
        time=NAN,
        char_count=10,
        wrong_char_count=20,
        peak_speed=INF,
        word_typing_rate="5",
        biao_ding_count=-3,
        penalized_speed_enabled="false",
        date=123,
        id={"x": 1},
        slow_chars=[("a", NAN)],
    )
    assert stat.speed == 0.0 and stat.accuracy == 0.0
    assert isinstance(stat.date, str) and len(stat.date) == 19
    assert isinstance(stat.id, str) and stat.id
    assert stat.word_typing_rate == 0.0 and stat.biao_ding_count == 0
    assert stat.wrong_char_count == 10  # 错字不超过字数
    assert stat.slow_chars == [("a", 0.0)]


def test_session_stat_penalized_false_string_no_penalty():
    stat = SessionStat(
        time=60, char_count=100, wrong_char_count=10, penalized_speed_enabled="false"
    )
    assert stat.speed == 100.0
    penalized = SessionStat(
        time=60, char_count=100, wrong_char_count=10, penalized_speed_enabled=True
    )
    assert penalized.speed == 50.0


def test_session_stat_slow_chars_alias_and_poison():
    slow = [("a", 1.0)]
    stat = SessionStat(slow_chars=slow)
    slow.append(("b", 2.0))
    assert stat.slow_char_count == 1 and stat.slowest_char_time == 1.0
    assert SessionStat(slow_chars="ab").slowest_char_time == 0.0
    assert SessionStat(slow_chars=[("a", "5")]).slow_char_total_time == 0.0
    # 构造后直写毒化读侧不裸崩
    stat.slow_chars = "ab"
    assert stat.slow_char_count == 0
    stat.char_count = "5"
    assert stat.accuracy == 100.0 and stat.speed == 0.0


def test_session_stat_legal_unchanged():
    stat = SessionStat(
        time=60.0,
        key_stroke_count=300,
        char_count=240,
        wrong_char_count=10,
        date="2024-01-01 00:00:00",
    )
    assert stat.speed == 240.0 and stat.keyStroke == 5.0
    assert stat.accuracy == pytest.approx(95.833, abs=0.01)
    assert stat.date == "2024-01-01 00:00:00"


# --- CharStat / DailyCharStat ---


@pytest.mark.parametrize("poison", ["false", [], 1, None, "true"])
def test_char_accumulate_is_error_only_true_bool(poison):
    stat = CharStat("a", char_count=10, error_char_count=2, total_ms=100)
    stat.accumulate(100, is_error=poison)
    # 毒化既不计错也不当正确更新 min
    assert stat.char_count == 11 and stat.error_char_count == 2
    assert stat.total_ms == 200.0 and stat.min_ms == 0.0
    daily = DailyCharStat("2026-01-01", "a", char_count=10)
    daily.accumulate(100, is_error=poison)
    assert daily.error_char_count == 0 and daily.min_ms == 0.0


def test_char_accumulate_legal_unchanged():
    stat = CharStat("a")
    stat.accumulate(100, is_error=False)
    assert (stat.char_count, stat.min_ms, stat.max_ms) == (1, 100.0, 100.0)
    stat.accumulate(100, is_error=True)
    assert stat.error_char_count == 1 and stat.total_ms == 700.0


def test_char_merge_poison_no_partial_write():
    stat = CharStat("a", char_count=10, error_char_count=2, total_ms=100)
    other = CharStat("a", char_count=20, error_char_count=5, total_ms=200)
    other.total_ms = "5"  # 绕过构造直写
    stat.merge(other)
    assert stat.char_count == 20 and stat.error_char_count == 5
    assert stat.total_ms == 100.0  # 毒化 total 清洗为 0 后取 max


def test_char_merge_bypassed_fields_not_resident():
    stat = CharStat("a", char_count=10, error_char_count=2)
    other = CharStat("a")
    other.char_count = 10**30
    other.error_char_count = 10**30
    other.last_seen = HUGE
    other.min_ms = 999
    other.max_ms = 1
    stat.merge(other)
    assert stat.char_count == 10**15
    assert stat.error_rate == 100.0
    assert len(stat.last_seen) <= 64
    assert stat.min_ms <= stat.max_ms


@pytest.mark.parametrize("other", [None, "a", DailyCharStat("2026-01-01", "a")])
def test_char_merge_cross_entity_value_error(other):
    stat = CharStat("a", char_count=10)
    with pytest.raises(ValueError):
        stat.merge(other)
    assert stat.char_count == 10  # 校验在写状态前


def test_daily_add_poison_and_cross_entity():
    stat = DailyCharStat(
        "2026-01-01", "a", char_count=10, error_char_count=2, total_ms=100
    )
    other = DailyCharStat(
        "2026-01-01", "a", char_count=20, error_char_count=5, total_ms=200
    )
    other.total_ms = None
    stat.add(other)
    assert stat.char_count == 30 and stat.error_char_count == 7
    assert stat.total_ms == 100.0
    with pytest.raises(ValueError):
        stat.add(CharStat("a"))
    with pytest.raises(ValueError):
        stat.add(None)
    assert stat.char_count == 30


def test_char_stat_min_max_consistency():
    stat = CharStat("a", char_count=1, min_ms=999, max_ms=1)
    assert stat.min_ms == 1.0 and stat.max_ms == 1.0
    assert CharStat("a", char_count=1, min_ms=50).max_ms == 50.0
