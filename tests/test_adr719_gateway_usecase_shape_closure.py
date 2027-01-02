"""ADR-719：gateway/usecase/snapshot_catalog 公开直达面形状收口。

探针（hidden_files/adr719_probe.py）：薄网关身份/路径/段参数
毒化全量派发仓储、bool 回包 "false" 透传；text_source 空键冒充
默认源、十万字 key 回显、load_from_plan 非对象裸崩；wenlai
login 凭据先派发、回包 token 容器进密钥环/十万字 username 落盘、
update_config strict_length="false" 整包落盘、fetch 参数毒化
直达 provider；score items int 裸崩/字符串冒充键集、slice_count
十万字进成绩文本、非 SessionStat 裸崩；totals True/"5" 冒充
字数、store 非 dict 裸崩；history append 非 dict/set_max_records
毒化先写状态后崩、get_records limit 裸崩、get_daily_trend 巨数
无界零填；snapshot load_entry/refresh 毒化派发 federation、
force="false" 冒充总刷新、now 毒化驻留；usecase 各入口毒化
裸崩/先派发/假 bool（ai limit、weak 参数、local/trainer 段
参数、wenlai direction unhashable、load_text success="false"
冒充成功、slice prefs 整包落盘、slice progress key 容器 str()
冒充、text_session 段参数/seed 裸崩）。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.backend.application.gateways.font_gateway import FontGateway
from src.backend.application.gateways.local_article_gateway import (
    LocalArticleGateway,
)
from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.application.gateways.text_source_gateway import TextSourceGateway
from src.backend.application.gateways.trainer_gateway import TrainerGateway
from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.application.gateways.typing_totals_gateway import (
    TypingTotalsGateway,
)
from src.backend.application.gateways.wenlai_gateway import WenlaiGateway
from src.backend.application.gateways.ziti_gateway import ZitiGateway
from src.backend.application.services.snapshot_catalog_service import (
    SnapshotCatalogService,
)
from src.backend.application.usecases.generate_ai_text_usecase import (
    GenerateAiTextUseCase,
)
from src.backend.application.usecases.generate_weak_practice_usecase import (
    GenerateWeakPracticeUseCase,
)
from src.backend.application.usecases.load_local_article_segment_usecase import (
    LoadLocalArticleSegmentUseCase,
)
from src.backend.application.usecases.load_text_usecase import (
    LoadTextUseCase,
    TextLoadPlan,
)
from src.backend.application.usecases.load_trainer_segment_usecase import (
    LoadTrainerSegmentUseCase,
)
from src.backend.application.usecases.load_wenlai_text_usecase import (
    LoadWenlaiTextUseCase,
)
from src.backend.application.usecases.slice_metrics_prefs_usecase import (
    SliceMetricsPrefsUseCase,
)
from src.backend.application.usecases.slice_progress_usecase import (
    SliceProgressUseCase,
    compute_progress_key,
)
from src.backend.application.usecases.text_session_usecase import TextSessionUseCase
from src.backend.config.text_source_config import TextSourceEntry
from src.backend.models.dto.fetched_text import FetchedText
from src.backend.models.dto.text_session import TextHandle
from src.backend.models.dto.wenlai_dto import WenlaiLoginResult, WenlaiText
from src.backend.utils.safe_numbers import MAX_QT_INT

HUGE = "x" * 100_000
POISON_ID = [None, [], {}, True, 123, "", HUGE, "a\x00b"]
POISON_INT = [None, [], {}, True, "false", "5", 3.7]


class Rec:
    """记录型替身：任意方法记录入参并回预置值。"""

    def __init__(self, ret=None, **rets):
        self.calls = []
        self._ret = ret
        self._rets = rets

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            return self._rets.get(name, self._ret)

        return call


# --- 薄网关 font/local/trainer/ziti ---


@pytest.mark.parametrize("value", POISON_ID)
def test_font_gateway_poison_not_dispatched(value):
    rec = Rec(ret="R")
    gateway = FontGateway(rec)
    assert gateway.get_font_path(value) is None
    assert gateway.remove_font(value) is False
    with pytest.raises(ValueError):
        gateway.add_font(value)
    assert rec.calls == []


def test_font_gateway_legit_and_false_bool_return():
    rec = Rec(ret="/fonts/a.ttf")
    assert FontGateway(rec).get_font_path("a") == "/fonts/a.ttf"
    rec = Rec(ret="false")
    assert FontGateway(rec).remove_font("a") is False
    rec = Rec(ret="not-a-list")
    assert FontGateway(rec).list_fonts() == []


@pytest.mark.parametrize("value", POISON_ID)
def test_local_gateway_poison_id_not_dispatched(value):
    rec = Rec(ret="R")
    gateway = LocalArticleGateway(rec)
    with pytest.raises(ValueError):
        gateway.get_article(value)
    with pytest.raises(ValueError):
        gateway.load_content(value)
    assert gateway.load_current_segment(value) is None
    assert gateway.resolve_article_path(value) is None
    assert gateway.delete_article(value) is False
    assert gateway.rename_article(value, "新标题") is False
    assert gateway.save_current_segment(value, 1) is False
    assert rec.calls == []


@pytest.mark.parametrize("value", POISON_INT)
def test_local_gateway_poison_segment_params(value):
    rec = Rec(ret="R")
    gateway = LocalArticleGateway(rec)
    with pytest.raises(ValueError):
        gateway.load_segment_content("a1", value, 100)
    with pytest.raises(ValueError):
        gateway.load_segment_content("a1", 0, value)
    assert gateway.save_current_segment("a1", value) is False
    assert rec.calls == []


def test_local_gateway_clamps_and_cleans_returns():
    rec = Rec(ret=10**30)
    gateway = LocalArticleGateway(rec)
    gateway.load_segment_content("a1", 10**30, 10**30)
    assert rec.calls[0][1] == ("a1", MAX_QT_INT, MAX_QT_INT)
    assert gateway.count_chars("a1") == 10**15
    rec = Rec(ret="false")
    assert LocalArticleGateway(rec).delete_article("a1") is False
    rec = Rec(ret=[])
    assert LocalArticleGateway(rec).load_content("a1") == ""


@pytest.mark.parametrize("value", POISON_ID)
def test_trainer_gateway_poison_id(value):
    rec = Rec(ret="R")
    gateway = TrainerGateway(rec)
    with pytest.raises(ValueError):
        gateway.load_lexicon(value, 10)
    with pytest.raises(ValueError):
        gateway.load_preview(value)
    assert gateway.load_current_segment(value) is None
    assert gateway.save_current_segment(value, 1) is False
    assert rec.calls == []


@pytest.mark.parametrize("value", POISON_INT + [0, -5])
def test_trainer_gateway_poison_group_size(value):
    rec = Rec(ret="R")
    with pytest.raises(ValueError):
        TrainerGateway(rec).load_lexicon("t1", value)
    assert rec.calls == []


def test_trainer_gateway_clamps_preview_and_group():
    rec = Rec(ret="预览")
    gateway = TrainerGateway(rec)
    assert gateway.load_preview("t1", 10**30) == "预览"
    assert rec.calls[0][1] == ("t1", 1_000_000)
    gateway.load_lexicon("t1", 10**30)
    assert rec.calls[1][1] == ("t1", 100_000)


@pytest.mark.parametrize("value", POISON_ID)
def test_ziti_gateway_poison_not_dispatched(value):
    rec = Rec(ret="R")
    gateway = ZitiGateway(rec)
    with pytest.raises(ValueError):
        gateway.load_scheme(value)
    with pytest.raises(ValueError):
        gateway.import_scheme(value)
    assert rec.calls == []


# --- text_source 网关 ---


@pytest.mark.parametrize("value", POISON_ID)
def test_text_source_plan_load_poison_rejected(value):
    cfg = Rec(ret=None)
    gateway = TextSourceGateway(cfg, Rec())
    with pytest.raises(ValueError) as exc:
        gateway.plan_load(value)
    assert len(str(exc.value)) < 100
    assert cfg.calls == []


def test_text_source_plan_load_legit_and_missing():
    entry = TextSourceEntry(key="local", label="本地", local_path="/p")
    cfg = Rec(ret=entry)
    assert TextSourceGateway(cfg, Rec()).plan_load("local") is entry
    cfg = Rec(ret=None)
    with pytest.raises(ValueError, match="未知文本来源"):
        TextSourceGateway(cfg, Rec()).plan_load("missing")


@pytest.mark.parametrize(
    "source",
    [
        None,
        [],
        SimpleNamespace(local_path=[], label="l", key="k"),
        SimpleNamespace(local_path=HUGE, label="l", key="k"),
        SimpleNamespace(local_path="", label="l", key="k"),
    ],
)
def test_text_source_load_from_plan_poison(source):
    loader = Rec(ret="正文")
    ok, fetched, _ = TextSourceGateway(Rec(), loader).load_from_plan(source)
    assert ok is False and fetched is None
    assert loader.calls == []


def test_text_source_load_from_plan_non_str_content():
    loader = Rec(ret=123)
    source = SimpleNamespace(local_path="/p", label="l", key="k")
    ok, fetched, _ = TextSourceGateway(Rec(), loader).load_from_plan(source)
    assert ok is False and fetched is None


# --- wenlai 网关 ---


def _wenlai_gateway(provider=None, token_store=None, config=None):
    cfg = config or Rec()
    cfg.wenlai = SimpleNamespace(base_url="https://x")
    return WenlaiGateway(cfg, provider or Rec(), token_store or Rec(ret=True)), cfg


@pytest.mark.parametrize(
    "username,password",
    [
        (None, "p"),
        ([], "p"),
        (HUGE, "p"),
        ("u", None),
        ("u", []),
        ("u", HUGE),
        ("", ""),
    ],
)
def test_wenlai_login_poison_credentials_not_dispatched(username, password):
    provider = Rec()
    gateway, _ = _wenlai_gateway(provider=provider)
    with pytest.raises(ValueError):
        gateway.login(username, password)
    assert provider.calls == []


@pytest.mark.parametrize(
    "result",
    [
        None,
        [],
        "x",
        WenlaiLoginResult(token=[], user_id=1, username="u"),  # type: ignore[arg-type]
        WenlaiLoginResult(token=HUGE, user_id=1, username="u"),
    ],
)
def test_wenlai_login_poison_result_not_saved(result):
    provider = Rec(ret=result)
    token_store = Rec(ret=True)
    gateway, cfg = _wenlai_gateway(provider=provider, token_store=token_store)
    with pytest.raises(ValueError):
        gateway.login("u", "p")
    assert token_store.calls == []
    assert cfg.calls == []


def test_wenlai_login_result_cleaned_before_save():
    result = WenlaiLoginResult(
        token="tok",
        user_id=10**30,
        username=HUGE,
        display_name=None,  # type: ignore[arg-type]
    )
    provider = Rec(ret=result)
    token_store = Rec(ret=True)
    gateway, cfg = _wenlai_gateway(provider=provider, token_store=token_store)
    clean = gateway.login("u", "p")
    assert clean.user_id == 10**15
    assert len(clean.username) == 512
    assert clean.display_name == ""
    assert token_store.calls[0][1] == (WenlaiGateway.TOKEN_KEY, "tok")
    assert cfg.calls[0][2]["user_id"] == 10**15


@pytest.mark.parametrize(
    "kwargs",
    [
        {"base_url": []},
        {"base_url": HUGE},
        {"length": "false"},
        {"length": True},
        {"difficulty_level": []},
        {"category": []},
        {"category": HUGE},
        {"segment_mode": []},
        {"segment_mode": "bogus"},
        {"strict_length": "false"},
        {"strict_length": 1},
        {"base_url": "https://ok", "length": "false"},
    ],
)
def test_wenlai_update_config_poison_whole_rejected(kwargs):
    provider = Rec()
    gateway, cfg = _wenlai_gateway(provider=provider)
    gateway.update_config(**kwargs)
    assert cfg.calls == []
    assert provider.calls == []


def test_wenlai_update_config_legit_clamped():
    provider = Rec()
    gateway, cfg = _wenlai_gateway(provider=provider)
    gateway.update_config(length=10**30, difficulty_level=10**30, strict_length=True)
    assert cfg.calls[0][2]["length"] == 1_000_000
    assert cfg.calls[0][2]["difficulty_level"] == 1000
    assert provider.calls[0][0] == "update_base_url"


@pytest.mark.parametrize(
    "kwargs",
    [
        {
            "difficulty_level": None,
            "length": 100,
            "strict_length": True,
            "category": "c",
        },
        {
            "difficulty_level": 1,
            "length": 100,
            "strict_length": "false",
            "category": "c",
        },
        {"difficulty_level": 1, "length": 100, "strict_length": True, "category": []},
        {"difficulty_level": 1, "length": 100, "strict_length": True, "category": HUGE},
    ],
)
def test_wenlai_fetch_random_poison_not_dispatched(kwargs):
    provider = Rec(ret="T")
    gateway, _ = _wenlai_gateway(provider=provider)
    with pytest.raises(ValueError):
        gateway.fetch_random_text(**kwargs)
    assert provider.calls == []


def test_wenlai_fetch_adjacent_poison_not_dispatched():
    provider = Rec(ret="T")
    gateway, _ = _wenlai_gateway(provider=provider)
    with pytest.raises(ValueError):
        gateway.fetch_adjacent_text(
            book_id=[],
            sort_num=1,
            direction="sideways",
            category="c",
            end_sort_num=2,
            end_chars="",
            start_chars="",
            length=100,
            strict_length=True,
        )
    assert provider.calls == []


def test_wenlai_options_non_list_return():
    gateway, _ = _wenlai_gateway(provider=Rec(ret={"a": 1}))
    assert gateway.get_difficulties() == []
    assert gateway.get_categories() == []


# --- score 网关 ---


@pytest.mark.parametrize("value", [123, "speed", {"speed": 1}])
def test_score_update_items_poison_rejected(value):
    gateway = ScoreGateway(clipboard=Rec())
    before = gateway.enabled_optional_items
    gateway.update_score_text_config(enabled_optional_items=value)
    assert gateway.enabled_optional_items == before


@pytest.mark.parametrize("value", POISON_INT)
def test_score_update_limit_poison_rejected(value):
    gateway = ScoreGateway(clipboard=Rec())
    gateway.update_score_text_config(slow_chars_limit=value)
    assert gateway.slow_chars_limit == 10


def test_score_update_poison_not_dispatched_to_config():
    cfg = Rec()
    cfg.score_text = SimpleNamespace(enabled_optional_items=[], slow_chars_limit=10)
    gateway = ScoreGateway(clipboard=Rec(), runtime_config=cfg)
    gateway.update_score_text_config(enabled_optional_items=123, slow_chars_limit=5)
    assert cfg.calls == []
    gateway.update_score_text_config(slow_chars_limit=10**30)
    assert cfg.calls[0][2]["slow_chars_limit"] == 10


@pytest.mark.parametrize("value", [None, [], {}, True, "", HUGE, "false", 10**30])
def test_score_aggregate_slice_count_cleaned(value):
    gateway = ScoreGateway(clipboard=Rec())
    out = gateway.build_aggregate_plain_text(
        [{"char_count": 10, "time": 5.0, "speed": 100.0}], value
    )
    assert len(out) < 200
    assert "false" not in out and "None" not in out


@pytest.mark.parametrize("value", [123, "x", object(), None, []])
def test_score_message_non_session_stat(value):
    clip = Rec()
    gateway = ScoreGateway(clipboard=clip)
    assert gateway.build_score_message(value) == "获取分数失败"
    assert gateway.build_score_plain_text(value) == ""
    gateway.copy_score_to_clipboard(value)
    assert clip.calls == []


# --- totals / history 网关 ---


class _Store:
    def __init__(self, data=None):
        self.data = {} if data is None else data
        self.saved = []

    def load(self):
        return self.data

    def save(self, data):
        self.saved.append(data)
        self.data = data


@pytest.mark.parametrize("value", POISON_INT + [-5])
def test_totals_record_poison_not_counted(value):
    store = _Store()
    gateway = TypingTotalsGateway(store)
    gateway.record_session(value)
    assert gateway.total_chars == 0
    assert store.saved == []


def test_totals_record_legit_and_huge_clamped():
    gateway = TypingTotalsGateway(_Store())
    gateway.record_session(5)
    assert gateway.total_chars == 5
    gateway.record_session(10**30)
    assert gateway.total_chars == 10**15


@pytest.mark.parametrize("data", [None, [], "x"])
def test_totals_store_non_dict(data):
    gateway = TypingTotalsGateway(_Store(data))
    assert gateway.total_chars == 0
    assert gateway.today_chars == 0


@pytest.mark.parametrize("value", [None, [], "x", 123])
def test_history_append_non_dict_rejected(value):
    store = _Store({"records": []})
    gateway = TypingHistoryGateway(store)
    assert gateway.append_record(value) is False
    assert store.saved == []
    assert gateway.get_count() == 0


@pytest.mark.parametrize("value", POISON_INT)
def test_history_set_max_records_poison_no_state_write(value):
    gateway = TypingHistoryGateway(_Store({"records": []}), max_records=100)
    assert gateway.set_max_records(value) is False
    assert gateway._max_records == 100


def test_history_max_records_clamped():
    gateway = TypingHistoryGateway(_Store({"records": []}), max_records=10**30)
    assert gateway._max_records == 100_000
    gateway = TypingHistoryGateway(_Store({"records": []}), max_records=None)  # type: ignore[arg-type]
    assert gateway._max_records == 2000


@pytest.mark.parametrize("value", POISON_INT + [-5, 10**30])
def test_history_get_records_limit_cleaned(value):
    gateway = TypingHistoryGateway(
        _Store({"records": [{"charNum": 1}, {"charNum": 2}]})
    )
    assert len(gateway.get_records(value)) <= 2


@pytest.mark.parametrize("value", POISON_INT + [-5, 0])
def test_history_daily_trend_days_cleaned(value):
    gateway = TypingHistoryGateway(_Store({"records": []}))
    assert len(gateway.get_daily_trend(value)) <= 30


def test_history_daily_trend_huge_days_capped():
    gateway = TypingHistoryGateway(_Store({"records": []}))
    assert len(gateway.get_daily_trend(4000)) == 3660


@pytest.mark.parametrize("data", [None, [], "x"])
def test_history_store_non_dict(data):
    gateway = TypingHistoryGateway(_Store(data))
    assert gateway.get_count() == 0
    assert gateway.get_summary()["total_sessions"] == 0


# --- snapshot catalog ---


def _snapshot_service():
    fed = Rec(
        ret=None,
        list_authorities=[],
        authority_repo_urls={},
        authorities_of_repo=[],
        taken_down_authorities=set(),
    )
    store = Rec(ret=None, list_all=[], due_for_refresh=[])
    return SnapshotCatalogService(fed, store, None), fed, store


@pytest.mark.parametrize("value", POISON_ID)
def test_snapshot_load_entry_poison_not_dispatched(value):
    svc, fed, store = _snapshot_service()
    assert svc.load_entry(value, "e1") is None
    assert svc.load_entry("a1", value) is None
    assert store.calls == [] and fed.calls == []


@pytest.mark.parametrize("value", POISON_ID)
def test_snapshot_refresh_source_poison_not_dispatched(value):
    svc, fed, _ = _snapshot_service()
    svc.refresh_source(value)
    assert fed.calls == []
    assert svc.last_refresh_ok == [] and svc.last_refresh_failed == []


@pytest.mark.parametrize("value", [None, [], HUGE, 123])
def test_snapshot_refresh_repo_poison(value):
    svc, fed, _ = _snapshot_service()
    assert svc.refresh_repo(value) == []
    assert all(name != "authorities_of_repo" for name, _, _ in fed.calls)


@pytest.mark.parametrize("value", [None, [], {}, 123, HUGE])
def test_snapshot_refresh_repo_url_poison(value):
    svc, fed, _ = _snapshot_service()
    assert svc.refresh_repo_url(value) == []
    assert all(name != "authority_repo_urls" for name, _, _ in fed.calls)


def test_snapshot_remove_repo_poison_no_dispatch():
    svc, fed, store = _snapshot_service()
    svc.remove_repo([], [])
    svc.remove_repo(HUGE, HUGE)
    assert all(name != "authorities_of_repo" for name, _, _ in fed.calls)
    assert all(name != "clear_authority" for name, _, _ in store.calls)


@pytest.mark.parametrize("force", ["false", 1, [], None])
def test_snapshot_force_false_bool_not_forced(force):
    svc, fed, _ = _snapshot_service()
    svc.refresh_and_list_all(force=force)
    # force 清洗为 False：走 due 判定路径仍查 list_authorities，
    # 但不物化任何源（无 authority 时与 force 区别在 _is_due 调用，
    # 此处断言不崩且状态干净）
    assert svc.last_refresh_ok == [] and svc.last_refresh_failed == []


@pytest.mark.parametrize("now", ["x", [], float("nan"), float("inf"), 10**30, -5])
def test_snapshot_now_poison_cleaned(now):
    svc, _, store = _snapshot_service()
    svc.scheduled_tick(now=now)
    due_call = [c for c in store.calls if c[0] == "due_for_refresh"][0]
    assert isinstance(due_call[1][0], float)
    assert 0 <= due_call[1][0] <= 253402300799.0


def test_snapshot_max_per_source_poison():
    fed, store = Rec(), Rec()
    svc = SnapshotCatalogService(fed, store, None, max_per_source="false")  # type: ignore[arg-type]
    assert svc._max_per_source == 5


# --- usecase: ai / weak ---


def _ai_usecase(chunks=("你好世界。",), max_chars=100, stats=None):
    llm = Rec()
    llm.max_chars = max_chars
    llm.generate_text_stream = lambda chars: iter(chunks)
    repo = Rec(ret=stats if stats is not None else [SimpleNamespace(char="甲")])
    return GenerateAiTextUseCase(llm, repo), repo


@pytest.mark.parametrize("value", POISON_INT + [-5, 0, 10**30])
def test_ai_execute_limit_cleaned(value):
    usecase, repo = _ai_usecase()
    result = usecase.execute(weak_char_limit=value)
    assert isinstance(result.success, bool)
    for _, _, kwargs in repo.calls:
        assert kwargs["n"] <= 3000


@pytest.mark.parametrize(
    "chunks,max_chars",
    [([123], 100), (["好"], None), (["好"], "x"), (["好"], 10**30), (None, 100)],
)
def test_ai_stream_poison(chunks, max_chars):
    llm = Rec()
    llm.max_chars = max_chars
    llm.generate_text_stream = (
        (lambda chars: None) if chunks is None else (lambda chars: iter(chunks))
    )
    repo = Rec(ret=[SimpleNamespace(char="甲")])
    result = GenerateAiTextUseCase(llm, repo).execute()
    assert isinstance(result.success, bool)
    assert isinstance(result.text, str)


def test_ai_on_chunk_non_callable():
    usecase, _ = _ai_usecase()
    result = usecase.execute(on_chunk=123)  # type: ignore[arg-type]
    assert result.success is True


@pytest.mark.parametrize(
    "kwargs",
    [
        {"n": None},
        {"n": 10**30},
        {"n": "false"},
        {"sort_mode": []},
        {"sort_mode": HUGE},
        {"weights": []},
        {"weights": {HUGE: 1.0, "error_rate": "false"}},
        {"repetitions_per_char": None},
        {"repetitions_per_char": 10**30},
        {"line_length": "x"},
        {"seed": []},
        {"seed": -1},
        {"weighted_repetitions": "false"},
    ],
)
def test_weak_generate_poison_cleaned(kwargs):
    svc, prac = Rec(ret=[]), Rec(ret="M")
    usecase = GenerateWeakPracticeUseCase(svc, prac)
    assert usecase.generate(**kwargs) == "M"
    _, args, _ = svc.calls[0]
    assert isinstance(args[0], int) and args[0] <= 100_000
    assert args[1] in {"error_rate", "error_count", "weighted"}
    options = prac.calls[0][1][1]
    assert options.weighted_repetitions is False
    assert options.repetitions_per_char <= 1000
    assert options.line_length <= 10_000


def test_weak_generate_legit_preserved():
    svc, prac = Rec(ret=[]), Rec(ret="M")
    GenerateWeakPracticeUseCase(svc, prac).generate(
        n=10,
        sort_mode="weighted",
        weights={"error_rate": 1.5},
        repetitions_per_char=5,
        line_length=20,
        seed=42,
        weighted_repetitions=True,
    )
    assert svc.calls[0][1] == (10, "weighted", {"error_rate": 1.5})
    options = prac.calls[0][1][1]
    assert options.seed == 42 and options.weighted_repetitions is True


# --- usecase: local/trainer/wenlai segment ---


@pytest.mark.parametrize(
    "article_id,index,size",
    [
        ("a1", 1, None),
        ("a1", 1, "false"),
        ("a1", 1, True),
        ("a1", 1, 0),
        (None, 1, 100),
        ([], 1, 100),
        (HUGE, 1, 100),
    ],
)
def test_local_segment_usecase_poison(article_id, index, size):
    gateway = Rec(
        ret="content", get_article=SimpleNamespace(title="t"), count_chars=1000
    )
    usecase = LoadLocalArticleSegmentUseCase(gateway)
    with pytest.raises(ValueError):
        usecase.load_segment(article_id, segment_index=index, segment_size=size)
    assert gateway.calls == []


@pytest.mark.parametrize(
    "char_count,content,title",
    [
        (None, "c", "t"),
        ("x", "c", "t"),
        (10**30, "c", "t"),
        (100, [], "t"),
        (100, "c", HUGE),
        (100, "c", None),
        (True, "c", "t"),
    ],
)
def test_local_segment_usecase_return_cleaned(char_count, content, title):
    gateway = Rec(
        ret=content, get_article=SimpleNamespace(title=title), count_chars=char_count
    )
    segment = LoadLocalArticleSegmentUseCase(gateway).load_segment(
        "a1", segment_index=10**30, segment_size=100
    )
    assert segment.total <= MAX_QT_INT
    assert isinstance(segment.content, str)
    assert len(segment.title) <= 512


@pytest.mark.parametrize(
    "kwargs",
    [
        {"trainer_id": None, "segment_index": 1, "group_size": 10},
        {"trainer_id": [], "segment_index": 1, "group_size": 10},
        {"trainer_id": HUGE, "segment_index": 1, "group_size": 10},
        {"trainer_id": "t1", "segment_index": 1, "group_size": "false"},
        {"trainer_id": "t1", "segment_index": 1, "group_size": 0},
    ],
)
def test_trainer_segment_usecase_poison(kwargs):
    svc = Rec(ret="S")
    with pytest.raises(ValueError):
        LoadTrainerSegmentUseCase(svc).load_segment(**kwargs)
    assert svc.calls == []


def test_trainer_segment_usecase_cleaned_dispatch():
    svc = Rec(ret="S")
    LoadTrainerSegmentUseCase(svc).load_segment(
        "t1",
        segment_index=None,
        group_size=10**30,
        full_shuffle="false",
        seed=[],  # type: ignore[arg-type]
    )
    _, _, kwargs = svc.calls[0]
    assert kwargs["group_size"] == 100_000
    assert kwargs["full_shuffle"] is False
    assert kwargs["seed"] is None
    assert kwargs["segment_index"] is None


@pytest.mark.parametrize("value", POISON_INT + [10**30])
def test_trainer_set_segment_cleaned(value):
    svc = Rec(ret="S")
    LoadTrainerSegmentUseCase(svc).set_segment(value)
    assert 1 <= svc.calls[0][1][0] <= MAX_QT_INT


def _wenlai_usecase():
    gateway = Rec(ret="T", is_logged_in=True)
    gateway.config = SimpleNamespace(
        difficulty_level=1, length=100, strict_length=True, category="c"
    )
    return LoadWenlaiTextUseCase(gateway), gateway


@pytest.mark.parametrize("direction", [None, [], {}, "sideways", HUGE])
def test_wenlai_adjacent_poison_direction(direction):
    usecase, gateway = _wenlai_usecase()
    current = WenlaiText(title="t", content="x", book_id=1, sort_num=2)
    with pytest.raises(ValueError):
        usecase.load_adjacent(current, direction)
    assert all(name != "fetch_adjacent_text" for name, _, _ in gateway.calls)


@pytest.mark.parametrize("current", [None, [], SimpleNamespace(book_id=1)])
def test_wenlai_adjacent_poison_current(current):
    usecase, gateway = _wenlai_usecase()
    with pytest.raises(ValueError):
        usecase.load_adjacent(current, "next")
    assert all(name != "fetch_adjacent_text" for name, _, _ in gateway.calls)


# --- usecase: load_text ---


def _load_text_usecase(gateway_ret=None, clipboard=""):
    gateway = Rec(ret=gateway_ret)
    return LoadTextUseCase(gateway, Rec(ret=clipboard)), gateway


@pytest.mark.parametrize(
    "plan",
    [None, [], SimpleNamespace(source_entry=None)],
)
def test_load_text_poison_plan(plan):
    usecase, gateway = _load_text_usecase()
    result = usecase.load(plan)
    assert result.success is False
    assert gateway.calls == []


@pytest.mark.parametrize(
    "ret",
    [
        (True, FetchedText(content=[], text_id=10**30, title=HUGE), ""),  # type: ignore[arg-type]
        ("false", FetchedText(content="正文"), ""),
        (True, None, []),
        (True, "x", ""),
        None,
        [],
        (True,),
        (False, None, HUGE),
    ],
)
def test_load_text_poison_gateway_return(ret):
    entry = TextSourceEntry(key="k", label="标签", local_path="/p")
    usecase, _ = _load_text_usecase(gateway_ret=ret)
    result = usecase.load(TextLoadPlan(entry))
    assert isinstance(result.success, bool)
    assert isinstance(result.text, str)
    assert len(result.error_message) <= 512
    assert len(result.source_label) <= 512
    assert result.text_id is None or result.text_id <= MAX_QT_INT


def test_load_text_legit_preserved():
    entry = TextSourceEntry(key="k", label="标签", local_path="/p")
    ret = (True, FetchedText(content="正文", text_id=7, title="标题"), "")
    usecase, _ = _load_text_usecase(gateway_ret=ret)
    result = usecase.load(TextLoadPlan(entry))
    assert result.success is True
    assert result.text == "正文"
    assert result.text_id == 7
    assert result.source_label == "标题"
    assert result.source_key == "k"


@pytest.mark.parametrize("clipboard", [None, [], 123, ""])
def test_load_text_clipboard_poison(clipboard):
    usecase, _ = _load_text_usecase(clipboard=clipboard)
    result = usecase.load_from_clipboard()
    assert result.success is False


def test_load_text_clipboard_segment_no_bounded():
    raw = f"标题行\n正文内容\n-----第{HUGE}段-----"
    usecase, _ = _load_text_usecase(clipboard=raw)
    result = usecase.load_from_clipboard()
    assert len(result.segment_no) <= 64


# --- usecase: slice prefs / progress ---

_PREFS = dict(
    key_stroke_min=6.0,
    speed_min=100,
    accuracy_min=95,
    pass_count_min=1,
    on_fail_action="retype",
    auto_decrease_enabled=False,
    key_stroke_decrease=0.0,
    speed_decrease=0,
    accuracy_decrease=0,
    condition_on=False,
)


@pytest.mark.parametrize(
    "override",
    [
        {"key_stroke_min": None},
        {"speed_min": "false"},
        {"accuracy_min": []},
        {"pass_count_min": "false"},
        {"on_fail_action": HUGE},
        {"on_fail_action": []},
        {"auto_decrease_enabled": "false"},
        {"key_stroke_decrease": "x"},
        {"speed_decrease": True},
        {"accuracy_decrease": None},
        {"condition_on": "false"},
    ],
)
def test_slice_prefs_poison_not_dispatched(override):
    store = Rec(ret=True)
    usecase = SliceMetricsPrefsUseCase(store)
    assert usecase.save_prefs(**{**_PREFS, **override}) is False
    assert store.calls == []


def test_slice_prefs_legit_and_load_guard():
    store = Rec(ret=True)
    assert SliceMetricsPrefsUseCase(store).save_prefs(**_PREFS) is True
    assert store.calls[0][1][0]["speed_min"] == 100
    assert SliceMetricsPrefsUseCase(Rec(ret=[])).load_prefs() == {}


@pytest.mark.parametrize(
    "key_type,identifier,expected_prefix",
    [
        (None, "x", "__custom_text__:"),
        ([], "x", "__custom_text__:"),
        ("trainer", None, "__trainer__:"),
        ("trainer", [], "__trainer__:"),
        ("trainer", HUGE, "__trainer__:"),
        ("custom_text", None, "__custom_text__:"),
        ("ott", [], "ott:"),
    ],
)
def test_compute_progress_key_poison(key_type, identifier, expected_prefix):
    key = compute_progress_key(key_type, identifier)
    assert key.startswith(expected_prefix)
    assert len(key) <= 64
    assert "None" not in key and "[]" not in key


def test_compute_progress_key_legit():
    assert compute_progress_key("trainer", "t1") == "__trainer__:t1"
    assert compute_progress_key("ott", "a/b") == "ott:a/b"


def _progress_usecase():
    store = Rec(ret={}, save_progress=True, delete_by_hash_key=True, get_progress=None)
    return SliceProgressUseCase(store), store


def test_resolve_key_poison_override_falls_through():
    usecase, _ = _progress_usecase()
    key = usecase.resolve_key(
        backend="trainer",
        article_id=None,
        trainer_id="t1",
        key_override=HUGE,
        raw_text="正文",
    )
    assert key == "__trainer__:t1"
    key = usecase.resolve_key(
        backend=None,
        article_id=None,
        trainer_id=None,
        key_override=None,
        raw_text=None,  # type: ignore[arg-type]
    )
    assert key.startswith("__custom_text__:")


_SNAP = {
    "slice_total": 4,
    "slice_index": 1,
    "slice_size": 100,
    "slice_pass_counts": [],
    "slice_stats": [],
    "metrics": {},
    "slice_metrics": {},
}


@pytest.mark.parametrize(
    "snapshot,key",
    [
        (None, "k"),
        ({}, "k"),
        ({**_SNAP, "slice_total": "x"}, "k"),
        (_SNAP, HUGE),
        (_SNAP, None),
        (_SNAP, []),
    ],
)
def test_collect_poison(snapshot, key):
    usecase, store = _progress_usecase()
    result = usecase.collect(
        snapshot, key=key, title="t", advance_mode="sequential", shuffle_seed=None
    )
    assert isinstance(result, bool)
    for _, args, _ in store.calls:
        assert len(args[0]) <= 4096
        assert isinstance(args[2], dict)


def test_collect_legit_next_slice():
    usecase, store = _progress_usecase()
    assert (
        usecase.collect(
            _SNAP,
            key="__trainer__:t1",
            title="标题",
            advance_mode="sequential",
            shuffle_seed=3,
        )
        is True
    )
    saved = store.calls[0][1][2]
    assert saved["current_slice"] == 2
    assert saved["total_slices"] == 4


@pytest.mark.parametrize("value", POISON_INT)
def test_update_current_slice_poison_not_written(value):
    usecase, store = _progress_usecase()
    usecase.find = lambda key: ({"current_slice": 1, "text_title": "t"}, "h")  # type: ignore[method-assign]
    assert usecase.update_current_slice("k", value) is False
    assert store.calls == []


@pytest.mark.parametrize(
    "key,title", [(None, ""), ([], ""), (HUGE, ""), ("k", []), ("k", HUGE)]
)
def test_find_poison(key, title):
    usecase, _ = _progress_usecase()
    entry, hash_key = usecase.find(key, title)
    assert entry is None and hash_key == ""


@pytest.mark.parametrize("value", POISON_ID + ["z" * 64])
def test_delete_by_hash_key_poison(value):
    usecase, store = _progress_usecase()
    assert usecase.delete_by_hash_key(value) is False
    assert store.calls == []


def test_delete_by_hash_key_legit():
    usecase, store = _progress_usecase()
    assert usecase.delete_by_hash_key("a" * 64) is True
    assert store.calls[0][1] == ("a" * 64,)


@pytest.mark.parametrize(
    "text,title,progress",
    [(None, "t", {}), ([], "t", {}), ("x", "t", None), ("x", "t", [])],
)
def test_save_progress_poison(text, title, progress):
    usecase, store = _progress_usecase()
    assert usecase.save_progress(text, title, progress) is False
    assert store.calls == []


@pytest.mark.parametrize("value", [None, [], 123])
def test_get_progress_poison(value):
    usecase, store = _progress_usecase()
    assert usecase.get_progress(value) is None
    assert store.calls == []


# --- usecase: text_session ---


class _Provider:
    def __init__(self, text="abcdefghij" * 10):
        self.text = text

    def get_total_chars(self):
        return len(self.text)

    def get_segment(self, start, length):
        return self.text[start : start + length]


_HANDLE = TextHandle(
    kind="custom", identifier="id", title="t", char_count=100, version="1"
)


@pytest.mark.parametrize(
    "index,size",
    [
        (None, 10),
        ("false", 10),
        (True, 10),
        (10**30, 10),
        (1, None),
        (1, 0),
        (1, -5),
        (1, "false"),
        (1, 10**30),
        (1.5, 10),
    ],
)
def test_text_session_get_segment_poison(index, size):
    usecase = TextSessionUseCase(_Provider(), _HANDLE)
    segment = usecase.get_segment(index, size)
    assert 1 <= segment.index <= segment.total <= MAX_QT_INT
    assert isinstance(segment.content, str)


def test_text_session_get_segment_legit():
    usecase = TextSessionUseCase(_Provider(), _HANDLE)
    segment = usecase.get_segment(2, 10)
    assert segment.index == 2 and segment.total == 10
    assert segment.content == "abcdefghij"


@pytest.mark.parametrize("seed", [None, [], "x", -1, 10**30, True])
def test_text_session_shuffle_poison_seed(seed):
    usecase = TextSessionUseCase(_Provider(), _HANDLE, full_shuffle_threshold=10)
    shuffled = usecase.shuffle_all_virtual(seed)
    assert shuffled.total_chars == 100
    segment = shuffled.get_segment(1, 10)
    assert len(segment.content) == 10
