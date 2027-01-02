"""ADR-698: 分片进度恢复值域收口。

进度 JSON 的 slice_stats / slice_pass_counts / slice_metrics /
metrics 此前原样直灌 SessionContext：非 dict、缺键、字符串、
NaN、负数、巨数在状态摘要/达标判定/综合成绩处抛错或展示
nan。恢复边界统一经 utils.slice_snapshot 清洗，合法数据不变。
"""

from __future__ import annotations

import math
from unittest.mock import MagicMock

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.application.session_context import TypingSessionContext
from src.backend.domain.metrics import METRICS, MetricContext, build_slice_stats
from src.backend.models.entity.session_stat import SessionStat
from src.backend.utils.safe_numbers import MAX_SAFE_COUNT, MAX_SAFE_METRIC
from src.backend.utils.slice_snapshot import (
    SLICE_COUNT_KEYS,
    SLICE_METRIC_KEYS,
    sanitize_slice_metrics,
    sanitize_slice_stats,
)


def _ctx() -> TypingSessionContext:
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("abcdefghij", 5, 1, 1.0, 10, 90, 2, "retype")
    return ctx


def test_snapshot_key_sets_match_metrics_registry() -> None:
    """清洗键集合与注册表 slice_key 锁死，新增指标必须同步。"""
    registry = {m.slice_key for m in METRICS if m.slice_key}
    assert set(SLICE_COUNT_KEYS) | set(SLICE_METRIC_KEYS) == registry
    assert not set(SLICE_COUNT_KEYS) & set(SLICE_METRIC_KEYS)


def test_legit_snapshot_round_trips_unchanged() -> None:
    """build_slice_stats 的合法快照清洗后逐字不变（含键序）。"""
    stat = SessionStat()
    stat.char_count = 100
    stat.key_stroke_count = 250
    snapshot = build_slice_stats(MetricContext(stat=stat), slow_chars=[["字", 1.5]])
    clean = sanitize_slice_stats(snapshot)
    assert clean == {**snapshot, "slowChars": [["字", 1.5]]}
    assert list(clean) == list(snapshot)


def test_poisoned_stats_become_complete_finite_snapshot() -> None:
    clean = sanitize_slice_stats(
        {
            "speed": float("nan"),
            "keyStroke": float("inf"),
            "codeLength": -2.0,
            "keyAccuracy": "fast",
            "char_count": 10**400,
            "wrong_char_count": -3,
            "time": -5.0,
            "key_stroke_count": True,
            "slowChars": [["字", float("nan")], "junk", [123, 1.0]],
            "futureMetric": 3.5,
            "nested": {"x": 1},
        }
    )
    assert clean is not None
    assert clean["speed"] == 0.0
    assert clean["keyStroke"] == 0.0
    assert clean["codeLength"] == 0.0
    assert clean["keyAccuracy"] == 0.0
    assert clean["char_count"] == MAX_SAFE_COUNT
    assert clean["wrong_char_count"] == 0
    assert clean["time"] == 0.0
    assert clean["key_stroke_count"] == 0  # bool 不算数值
    assert clean["slowChars"] == [["字", 0.0]]
    assert clean["futureMetric"] == 3.5  # 未知标量前向兼容
    assert "nested" not in clean
    assert all(math.isfinite(v) for v in clean.values() if isinstance(v, float))


def test_non_dict_stats_entry_is_no_score() -> None:
    assert sanitize_slice_stats("junk") is None
    assert sanitize_slice_stats(None) is None
    ctx = _ctx()
    ctx.restore_progress({"slice_stats": ["junk", {"speed": 120}]})
    assert ctx._slice_stats[0] is None
    assert ctx._slice_stats[1]["speed"] == 120.0
    assert ctx._slice_stats[1]["keyAccuracy"] == 0.0  # 缺键补全
    # 状态摘要不再缺键/类型崩溃
    assert "120CPM" in ctx.get_slice_status() or ctx.get_slice_status()


def test_restore_pass_counts_and_metrics_sanitized() -> None:
    ctx = _ctx()
    ctx.restore_progress(
        {
            "metrics": {
                "speed_min": "fast",
                "key_stroke_min": float("nan"),
                "accuracy_min": 95,
                "pass_count_min": 0,
                "on_fail_action": "evil",
                "auto_decrease_enabled": "false",
                "speed_decrease": "x",
            },
            "slice_pass_counts": ["2", -1],
            "slice_metrics": ["junk", {"speed_min": 130}],
        }
    )
    # 非法阈值保留生效值，不钳成 0 静默关门、NaN 不恒 fail
    assert ctx._speed_min == 10
    assert ctx._key_stroke_min == 1.0
    # 当前片 per-slice 指标（junk→生效值 90）在标量 metrics 之后
    # 恢复并覆盖，与旧恢复顺序一致
    assert ctx._accuracy_min == 90
    assert ctx._pass_count_min == 2  # 当前片生效值覆盖标量恢复值
    assert ctx._on_fail_action == "retype"
    assert ctx._auto_decrease_enabled is False
    assert ctx._slice_pass_counts == [2, 0]
    # 非 dict per-slice 指标保持该片生效值，不再恢复时崩溃
    assert ctx._slice_metrics[0]["speed_min"] == 10
    assert ctx._slice_metrics[1]["speed_min"] == 130
    assert ctx.check_slice_result() in {"fail", "pass", "advance"}


def test_legit_zero_thresholds_survive_sanitize() -> None:
    """ADR-696 合法 0 阈值 + 连达标 3 + 不重打，清洗后不变。"""
    base = {
        "key_stroke_min": 6.0,
        "speed_min": 100,
        "accuracy_min": 95,
        "pass_count_min": 1,
        "on_fail_action": "retype",
        "auto_decrease_enabled": False,
        "key_stroke_decrease": 0.0,
        "speed_decrease": 0,
        "accuracy_decrease": 0,
    }
    clean = sanitize_slice_metrics(
        {
            "key_stroke_min": 0.0,
            "speed_min": 0,
            "accuracy_min": 0,
            "pass_count_min": 3,
            "on_fail_action": "none",
        },
        base,
    )
    assert clean["key_stroke_min"] == 0.0
    assert clean["speed_min"] == 0
    assert clean["accuracy_min"] == 0
    assert clean["pass_count_min"] == 3
    assert clean["on_fail_action"] == "none"
    # 连达标次数钳到面板 [1, 9999]
    assert sanitize_slice_metrics({"pass_count_min": 0}, base)["pass_count_min"] == 1
    assert (
        sanitize_slice_metrics({"pass_count_min": 10**9}, base)["pass_count_min"]
        == 9999
    )


def test_aggregate_tolerates_poisoned_snapshots() -> None:
    gateway = ScoreGateway(MagicMock())
    text = gateway.build_aggregate_plain_text(
        [
            {
                "speed": float("nan"),
                "keyStroke": float("inf"),
                "codeLength": -2,
                "char_count": 10**400,
                "time": -5,
                "correction_count": "x",
            },
            "junk",
            None,
        ],
        3,
    )
    assert "nan" not in text
    assert "inf" not in text
    assert f"字数{MAX_SAFE_COUNT}" in text
    assert gateway.build_aggregate_plain_text(["junk", None], 2) == ""
    assert gateway.build_aggregate_message([], 0) == ""


def test_huge_finite_metric_capped_not_inf() -> None:
    clean = sanitize_slice_stats({"speed": 1e308, "time": 1e308})
    assert clean is not None
    assert clean["speed"] == MAX_SAFE_METRIC
    assert clean["time"] == MAX_SAFE_METRIC
