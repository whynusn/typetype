"""ADR-535：`src/` 七处 90%+ 模块剩余单点盲区目标测试收口。

收口对象（ADR-533 实测表 `hidden_files/coverage_adr533_src.txt` 遗留的
90%+ 近失模块单点盲区；ADR-534 已收口其中三处 99% 模块）：
- `src/backend/domain/metrics.py` 319->321 弧：`build_history_record`
  里 `history_key is None` 的 False 弧从未走过；
- `src/backend/domain/services/weak_practice_service.py` 146->145 弧：
  `_rates_by_char` 里 `stat.char` 为空跳过后继续循环的弧从未走过；
- `src/backend/application/usecases/slice_progress_usecase.py` 128 行
  与 131->126 弧：`find` 标题扫描跳过非 dict 条目、以及“后候选更旧、
  best 不变”的回环弧从未走过；
- `src/backend/ott_sdk/snapshot.py` 164 行：`_snapshot_sort_key` 里
  非 str `entry_id` 转 str 从未走过；
- `src/backend/ott_sdk/execution.py` 131 行：`plan_rule_execution`
  里非 dict `headers` 归一化为空 dict 从未走过；
- `src/backend/ports/key_codes.py` 172 行：`KeyCodes.punct_key_chars`
  从未被调用（生产代码亦无调用方，见 ADR 正文）；
- `src/backend/ott_sdk/dsl_engine.py` 156、159 行：`run_pipeline`
  里步骤形态校验（非 dict / 缺 `fn` / `fn` 非 str、args 非 list）
  的 `raise DslEngineError` 从未走过。

生产代码一字未动，QML 一字未动；只加测试锁定既有口径。
"""

from types import SimpleNamespace

import pytest

from src.backend.application.usecases.slice_progress_usecase import (
    SliceProgressUseCase,
)
from src.backend.domain.metrics import (
    Metric,
    MetricContext,
    PeakValues,
    build_history_record,
)
from src.backend.domain.services.weak_practice_service import (
    WeakPracticeService,
)
from src.backend.models.entity.char_stat import CharStat
from src.backend.models.entity.session_stat import SessionStat
from src.backend.ott_sdk.dsl_engine import DslEngineError, run_pipeline
from src.backend.ott_sdk.execution import plan_rule_execution
from src.backend.ott_sdk.snapshot import _snapshot_sort_key, sort_snapshots
from src.backend.ports.key_codes import KeyCodes


def _ctx() -> MetricContext:
    stat = SessionStat(
        time=60.0,
        key_stroke_count=300,
        char_count=100,
        wrong_char_count=5,
        backspace_count=10,
        correction_count=2,
        biao_ding_count=3,
        slow_chars=[("测", 1.5)],
    )
    return MetricContext(
        stat=stat,
        peaks=PeakValues(speed=120.5, key_stroke=6.25, code_length=float("inf")),
        word_typing_rate=42.5,
    )


# ---------------------------------------------------------------------------
# metrics.build_history_record：history_key 为 None 的指标（319->321 弧）
# ---------------------------------------------------------------------------


def test_history_record_skips_metric_without_history_key():
    # 注册表只含 history_key=None 的指标：不产生任何键，也不插入
    # date / slowChars（321、323 行的两处 == 比较均为 False）。
    ghost = Metric(history_key=None, slice_key=None, label="ghost")
    assert build_history_record(_ctx(), registry=(ghost,)) == {}


def test_history_record_mixed_registry_renders_only_keyed_metrics():
    # 对照：None 键指标与正常指标混用时，正常指标照常渲染，None 键
    # 指标不产生键；date 仍只跟在 time 指标后（本注册表无 time，
    # 故不出现 date）。
    ghost = Metric(history_key=None, slice_key=None, label="ghost")
    custom = Metric(
        history_key="custom",
        slice_key=None,
        label="custom",
        value=lambda ctx: 7.0,
        history_precision=None,
    )
    assert build_history_record(_ctx(), registry=(ghost, custom)) == {"custom": 7.0}


# ---------------------------------------------------------------------------
# weak_practice_service._rates_by_char：空 char 统计跳过（146->145 弧）
# ---------------------------------------------------------------------------


def test_rates_by_char_skips_empty_char_stat_and_continues():
    # CharStat 自身禁止空 char（__post_init__ 抛 ValueError），故用
    # 仅取 .char / .error_rate 的鸭子类型对象喂入空 char 统计：跳过
    # 后继续循环（146->145 弧）。chars 里带 "" 使跳过可观测：若守卫
    # 被删，"" 会按 99.0 计入；守卫在位时 "" 按缺失计 0.0。
    stats = [
        SimpleNamespace(char="", error_rate=99.0),
        CharStat(char="a", char_count=10, error_char_count=5),
    ]
    assert WeakPracticeService._rates_by_char(["a", ""], stats) == {
        "a": 50.0,
        "": 0.0,
    }


def test_rates_by_char_takes_max_for_repeated_char():
    # 对照：同一字出现多次取最高错误率；循环体走完后继续下一统计。
    stats = [
        CharStat(char="a", char_count=10, error_char_count=2),
        CharStat(char="a", char_count=10, error_char_count=8),
    ]
    assert WeakPracticeService._rates_by_char(["a"], stats) == {"a": 80.0}


def test_rates_by_char_missing_char_defaults_zero():
    # 对照：统计中没有的字按 0 计。
    stats = [CharStat(char="a", char_count=10, error_char_count=5)]
    assert WeakPracticeService._rates_by_char(["a", "b"], stats) == {
        "a": 50.0,
        "b": 0.0,
    }


# ---------------------------------------------------------------------------
# slice_progress_usecase.find：标题扫描的非 dict 跳过与 best 不变回环
# ---------------------------------------------------------------------------


class _DictStore:
    """直接以给定 dict 充当 load() 结果的内存存储。"""

    def __init__(self, data: dict) -> None:
        self.data = data

    def load(self) -> dict:
        return dict(self.data)


def _scan_entry(title: str, last_accessed: str) -> dict:
    return {"text_title": title, "last_accessed": last_accessed}


def test_find_title_scan_skips_non_dict_item():
    # store 数据里混入一条非 dict 值（128 行 continue）：跳过后仍能
    # 按标题前缀命中后继 dict 条目；hash 查找先 miss 才进扫描。
    store = _DictStore(
        {
            "junk-key": "not-a-dict",
            "good-key": _scan_entry("我的文章", "2026-01-02"),
        }
    )
    entry, key = SliceProgressUseCase(store).find("missing-key", "我的")
    assert entry is not None and entry["text_title"] == "我的文章"
    assert key == "good-key"


def test_find_title_scan_keeps_newer_when_later_candidate_older():
    # 两条同前缀候选：先遇较新、后遇较旧，best 不变（131->126 弧：
    # `best is None or ...` 为 False 后回环继续扫描）。
    store = _DictStore(
        {
            "newer-key": _scan_entry("我的文章·上", "2026-01-02"),
            "older-key": _scan_entry("我的文章·下", "2026-01-01"),
        }
    )
    entry, key = SliceProgressUseCase(store).find("missing-key", "我的文章")
    assert entry is not None and entry["last_accessed"] == "2026-01-02"
    assert key == "newer-key"


def test_find_title_scan_prefers_newer_later_candidate():
    # 对照：后遇候选更新时 best 替换为后者。
    store = _DictStore(
        {
            "older-key": _scan_entry("我的文章·上", "2026-01-01"),
            "newer-key": _scan_entry("我的文章·下", "2026-01-02"),
        }
    )
    entry, key = SliceProgressUseCase(store).find("missing-key", "我的文章")
    assert entry is not None and entry["last_accessed"] == "2026-01-02"
    assert key == "newer-key"


# ---------------------------------------------------------------------------
# snapshot._snapshot_sort_key：非 str entry_id 转 str（164 行）
# ---------------------------------------------------------------------------


def test_snapshot_sort_key_coerces_non_str_entry_id():
    assert _snapshot_sort_key({"captured_at": 1.5, "entry_id": 7}) == (
        1.5,
        "",
    )  # ADR-724 身份不强转


def test_sort_snapshots_with_int_entry_id_orders_by_captured():
    # 对照：int entry_id 不抛 TypeError，按 captured_at 倒序排列。
    entries = [
        {"captured_at": 1.0, "entry_id": 7},
        {"captured_at": 2.0, "entry_id": "a"},
    ]
    ordered = sort_snapshots(entries)
    assert [e["entry_id"] for e in ordered] == ["a", 7]


# ---------------------------------------------------------------------------
# execution.plan_rule_execution：非 dict headers 归一化（131 行）
# ---------------------------------------------------------------------------

API_LEVEL = 2


def _rule_with_headers(headers):
    return {
        "request": {
            "url": "https://example.com/api",
            "method": "GET",
            "headers": headers,
        },
        "steps": [{"fn": "get", "args": ["$.title"]}],
    }


@pytest.mark.parametrize("headers", ["content-type: application/json", ["x"], 123])
def test_plan_coerces_non_dict_headers_without_crashing(headers):
    # 非 dict headers 一律归一化为空 dict：不断言文案，只锁定“不抛错、
    # 计划照常产出、且因空 headers 未声明 Content-Type 而 content_type_ok
    # 为 False”（steps 存在故 requires_content_type 为 True）。
    plan = plan_rule_execution(_rule_with_headers(headers), API_LEVEL)
    assert plan.url_template == "https://example.com/api"
    assert plan.requires_content_type is True
    assert plan.content_type_ok is False


def test_plan_dict_headers_with_content_type_still_ok():
    # 对照：dict headers 声明 Content-Type 时仍走正常通过路径。
    plan = plan_rule_execution(
        _rule_with_headers({"Content-Type": "application/json"}), API_LEVEL
    )
    assert plan.requires_content_type is True
    assert plan.content_type_ok is True


# ---------------------------------------------------------------------------
# key_codes.KeyCodes.punct_key_chars：标点键字符集（172 行）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key_code", "chars"),
    [
        (KeyCodes.EVDEV_COMMA, "，《,<"),
        (KeyCodes.EVDEV_DOT, "。》.>"),
        (KeyCodes.EVDEV_SLASH, "？/?、"),
        (KeyCodes.EVDEV_SEMICOLON, "；：;:"),
        (KeyCodes.EVDEV_SPACE, " "),
        (KeyCodes.EVDEV_1, "！!"),
        (KeyCodes.EVDEV_6, "……^"),
    ],
)
def test_punct_key_chars_returns_mapped_chars(key_code, chars):
    assert KeyCodes.punct_key_chars(key_code) == chars


def test_punct_key_chars_returns_empty_for_non_punctuation():
    # 非标点键返回空字符串；999 不在映射内。
    assert KeyCodes.punct_key_chars(999) == ""
    assert KeyCodes.punct_key_chars(KeyCodes.EVDEV_SPACE) == " "


# ---------------------------------------------------------------------------
# dsl_engine.run_pipeline：步骤形态校验（156、159 行）
# ---------------------------------------------------------------------------


def _prims():
    return {
        "str": lambda v: str(v),
        "add": lambda a, b: a + b,
    }


def test_run_pipeline_rejects_non_dict_step():
    with pytest.raises(DslEngineError):
        run_pipeline(["not-a-step"], _prims())


def test_run_pipeline_rejects_step_missing_fn():
    with pytest.raises(DslEngineError):
        run_pipeline([{"args": []}], _prims())


def test_run_pipeline_rejects_non_str_fn():
    with pytest.raises(DslEngineError):
        run_pipeline([{"fn": 123, "args": []}], _prims())


def test_run_pipeline_rejects_non_list_args():
    with pytest.raises(DslEngineError):
        run_pipeline([{"fn": "add", "args": {"a": 1}}], _prims())
