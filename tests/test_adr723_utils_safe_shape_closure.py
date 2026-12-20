"""ADR-723：utils 安全清洗/文本/子进程直达面收口。

口径：bool 只认真 bool、default 本身毒化不透传、界限参数
毒化不裸崩/不变无界、未知键不无界驻留、别名拷贝、校验在
spawn/写状态前、毒化不裸崩、合法语义保留。
"""

from __future__ import annotations

import json
import logging
import math
import random
import sys
from pathlib import Path

import pytest

from src.backend.utils import logger as lg
from src.backend.utils import safe_json as sj
from src.backend.utils import safe_numbers as sn
from src.backend.utils import segment_progress as sp
from src.backend.utils import slice_criteria as sc
from src.backend.utils import slice_snapshot as ss
from src.backend.utils import subprocess_output as so
from src.backend.utils import text_normalize as tn

BIG = "x" * 100_000
SURROGATE = "\ud800"


# --- safe_numbers ---


def test_finite_default_poison_not_passed_through():
    assert sn.finite_int(None, {"d": 1}) == 0
    assert sn.finite_int("oops", "y") == 0
    assert sn.finite_int(None, True) == 0
    assert sn.finite_float("x", "y") == 0.0
    assert sn.finite_float(None, [1]) == 0.0
    assert sn.finite_float(None, math.inf) == 0.0
    assert sn.finite_float(None, 10**400) == 0.0
    # 合法语义保留（ADR-660 锁定口径）
    assert sn.finite_int(True, 7) == 1
    assert sn.finite_int("42", 7) == 42
    assert sn.finite_int(10**30, 7) == 10**30
    assert sn.finite_float("3.25", 1.5) == 3.25


def test_clamp_bool_and_bounds_poison():
    assert sn.clamp_count(True) == 0
    assert sn.clamp_metric(True) == 0.0
    assert sn.clamp_count("5") == 5  # 字符串数字解析是既有口径
    assert sn.clamp_finite_int(math.nan, 0, 10, 10**30) == 10
    assert sn.clamp_finite_int(5, "a", 10, 0) == 5
    assert sn.clamp_finite_int(5, 10, 0, 0) == 5  # low>high 交换
    assert sn.clamp_finite_int(True, 0, 10, 3) == 3
    assert sn.clamp_finite_int(math.inf, 1, 10, 5) == 10
    assert sn.clamp_integral("x", 0, 10, "dflt") == 0
    assert sn.clamp_integral("x", 0, 10, -1) == -1  # 界外哨兵保留
    assert sn.clamp_integral(5, "a", None, 0) == 0
    assert sn.clamp_integral(99, 0, 10, 0) == 10


def test_text_max_len_poison_bounded():
    assert sn.clean_identity_text(BIG, math.inf) == ""
    assert sn.clean_identity_text("abc", "5") == ""
    assert sn.clean_identity_text("abc", None) == ""
    assert sn.clean_identity_text("abc", -1) == ""
    assert sn.clean_identity_text("abc", 3) == "abc"
    assert sn.clean_identity_text("a" + SURROGATE, 10) == ""
    assert sn.clean_identity_text("a\x00b", 10) == ""
    assert sn.clean_bounded_text("abcdef", -1) == ""
    assert sn.clean_bounded_text("abcdef", 2.5) == ""
    assert sn.clean_bounded_text(BIG, math.inf) == ""
    assert (
        len(sn.clean_bounded_text(BIG, 10**30)) == 1_000_000
        or len(sn.clean_bounded_text("x" * 2_000_000, 10**30)) == 1_000_000
    )
    assert sn.clean_bounded_text("a" + SURROGATE + "b", 10) == "a\ufffdb"
    assert sn.is_valid_identity_text("abc", None) is False
    assert sn.is_valid_identity_text("abc", "5") is False
    assert sn.is_valid_identity_text("abc", 3) is True


# --- safe_json ---


def test_json_depth_poison():
    deep = "[" * 300 + "]" * 300
    assert sj.json_depth_exceeds(b"[]") is False
    assert sj.json_depth_exceeds(deep.encode()) is True
    assert sj.json_depth_exceeds(deep, math.nan) is True
    assert sj.json_depth_exceeds("[]", "5") is False
    assert sj.json_depth_exceeds(deep, "5") is True
    assert sj.json_depth_exceeds(deep, math.inf) is True
    assert sj.json_depth_exceeds(None) is True
    assert sj.json_depth_exceeds("[]", 256) is False


def test_bounded_json_loads_hook_validation():
    with pytest.raises(TypeError):
        sj.bounded_json_loads("1", parse_int=123)
    with pytest.raises(TypeError):
        sj.bounded_json_loads("{}", object_hook="x")
    with pytest.raises(TypeError):
        sj.bounded_json_loads("{}", bogus_kwarg=1)
    with pytest.raises(TypeError):
        sj.bounded_json_load(None)
    # 合法钩子保留；钩子注入的孤立代理被替换不驻留
    assert sj.bounded_json_loads("1", parse_int=lambda s: int(s) + 1) == 2
    assert sj.bounded_json_loads(
        '{"a": 1}', object_hook=lambda d: {SURROGATE: SURROGATE}
    ) == {"\ufffd": "\ufffd"}
    assert sj.bounded_json_loads('{"a": "\\ud800"}') == {"a": "\ufffd"}


def test_clean_bounded_json_value_surrogate_rejected_and_alias():
    assert sj.clean_bounded_json_value(SURROGATE + "abc") is None
    assert sj.clean_bounded_json_value({SURROGATE: 1}) is None
    src = {"a": [1, 2]}
    cleaned = sj.clean_bounded_json_value(src)
    cleaned["a"].append(3)
    assert src == {"a": [1, 2]}  # 深拷贝断别名
    assert sj.clean_bounded_json_value({"a": 1}) == {"a": 1}


# --- slice_criteria ---


def test_infer_condition_on_poison():
    assert sc.infer_condition_on(None, on_fail_counts=True) is False
    assert sc.infer_condition_on({"speed_min": "5"}, on_fail_counts=False) is False
    assert sc.infer_condition_on({"speed_min": math.nan}, on_fail_counts=False) is False
    assert sc.infer_condition_on({"speed_min": True}, on_fail_counts=False) is False
    assert (
        sc.infer_condition_on({"on_fail_action": "retype"}, on_fail_counts="false")
        is False
    )
    assert (
        sc.infer_condition_on({"on_fail_action": "evil"}, on_fail_counts=True) is False
    )
    # 合法语义保留
    assert sc.infer_condition_on({"speed_min": 100}, on_fail_counts=False) is True
    assert sc.infer_condition_on({"pass_count_min": 3}, on_fail_counts=False) is True
    assert (
        sc.infer_condition_on({"on_fail_action": "retype"}, on_fail_counts=True) is True
    )
    assert sc.infer_condition_on({}, on_fail_counts=True) is False


# --- slice_snapshot ---


def test_slice_stats_unknown_keys_bounded():
    value = {BIG: 1, SURROGATE: 2, **{f"k{i}": i for i in range(5000)}}
    result = ss.sanitize_slice_stats(value)
    assert len(result) <= len(ss.SLICE_COUNT_KEYS) + len(ss.SLICE_METRIC_KEYS) + 1 + 64
    assert max(len(k) for k in result) <= 128
    assert SURROGATE not in result
    assert result["speed"] == 0.0  # 已知形状补全不变


def test_slice_metrics_base_poison_and_alias():
    base = {"speed_min": 100, "evil": {"nested": BIG}, "lst": [1]}
    result = ss.sanitize_slice_metrics({}, base)
    assert "evil" not in result and "lst" not in result
    assert result["speed_min"] == 100
    assert ss.sanitize_slice_metrics({}, None)["pass_count_min"] == 1
    assert ss.sanitize_slice_metrics(None, "poison")["on_fail_action"] == "none"
    poisoned = ss.sanitize_slice_metrics({}, {"speed_min": BIG, "condition_on": "x"})
    assert poisoned["speed_min"] == 0
    # 合法覆盖保留
    assert ss.sanitize_slice_metrics({"speed_min": 80}, base)["speed_min"] == 80


def test_progress_entry_huge_lists_capped():
    entry = ss.sanitize_progress_entry(
        {"slice_pass_counts": [1] * 200_000, "slice_stats": [None] * 200_000}
    )
    assert len(entry["slice_pass_counts"]) == 100_000
    assert len(entry["slice_stats"]) == 100_000


def test_pending_params_shape_preserved():
    pending = ss.clean_pending_slice_params(None)
    assert pending["advance_mode"] == "sequential"
    assert pending["full_shuffle"] is False
    assert pending["on_fail_action"] == "retype"
    updated = ss.clean_pending_slice_params({"speed_min": 80})
    assert updated["speed_min"] == 80
    assert updated["advance_mode"] == "sequential"


def test_prefs_defaults_poison():
    result = ss.sanitize_slice_metrics_prefs(
        {}, {"condition_on": "false", "speed_min": BIG}
    )
    assert result["condition_on"] is False
    assert result["speed_min"] == 0
    full = ss.sanitize_slice_metrics_prefs({}, None)
    assert full["condition_on"] is False and "speed_min" in full
    assert ss.sanitize_slice_metrics_prefs({}, {})["pass_count_min"] == 1


# --- segment_progress ---


def test_segment_progress_poison(tmp_path: Path):
    assert sp.read_segment_progress("/tmp/nonexistent-progress-adr723.json") == {}
    assert sp.read_segment_progress(None) == {}
    assert sp.read_segment_progress(123) == {}
    assert sp.clean_segment_progress({SURROGATE: {"current_segment": 1}}) == {}
    assert sp.clean_segment_progress({"a\x00b": {"current_segment": 1}}) == {}
    assert sp.clean_segment_progress({"ok": {"current_segment": 2}}) == {
        "ok": {"current_segment": 2}
    }
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"a": {"current_segment": 3}}), encoding="utf-8")
    assert sp.read_segment_progress(str(path)) == {"a": {"current_segment": 3}}


# --- text_normalize ---


def test_text_normalize_non_str_no_crash():
    assert tn.normalize_text(None) == ""
    assert tn.prepare_typing_text(["a"]) == ""
    assert tn.replace_lone_surrogates(None) == ""
    assert tn.fold_for_search(None) == ""
    assert tn.search_tokens(None) == []
    assert tn.matches_search(None, "x") is False
    assert tn.matches_search("唐诗", None) is False
    assert tn.matches_search("唐诗", "") is True
    assert tn.typing_chars_match(None, None) is False
    assert tn.typing_chars_match([" "], " ") is False
    assert tn.typing_chars_match("", "") is False
    assert tn.typing_chars_match(" ", "\u00a0") is True
    assert tn.fold_space_char(None) == ""
    assert tn.fold_space_char([" "]) == ""
    assert tn.grapheme_clusters(["a", "b"]) == []
    assert tn.grapheme_clusters({"a": 1}) == []
    assert list(tn.cluster_offsets(None)) == [0]
    assert tn.has_cluster_forming(b"abc") is False
    assert tn.natural_sort_key(None) == ((), "")
    # rng 毒化不裸崩，合法 rng 语义保留
    assert sorted(tn.shuffle_text_clusters("abc", rng={"x": 1})) == ["a", "b", "c"]
    assert tn.shuffle_text_clusters(
        "abc", rng=random.Random(1)
    ) == tn.shuffle_text_clusters("abc", rng=random.Random(1))


def test_snap_boundary_poison():
    assert tn.snap_boundary("abc", math.nan, 2) == 0
    assert tn.snap_boundary("abc", 2.5, 2) == 0
    assert tn.snap_boundary("abc", "1", 2) == 0
    assert tn.snap_boundary("abc", True, 2) == 0
    assert tn.snap_boundary(None, 1, 2) == 0
    assert tn.snap_boundary("a\u0301bc", 1, "x") == 1
    assert tn.snap_boundary("a\u0301bc", 1, 10) == 2  # 合法吸附保留
    assert tn.snap_boundary("abc", 99, 10) == 3


# --- subprocess_output ---


def _run(**kwargs):
    kwargs.setdefault("timeout", 5)
    kwargs.setdefault("stdout_limit", 1024)
    kwargs.setdefault("stderr_limit", 1024)
    # 写字节而非 print：Windows 文本模式把 \n 转 CRLF（ADR-894）
    code = "import sys; sys.stdout.buffer.write(b'hi\\n')"
    return so.run_bounded([sys.executable, "-c", code], **kwargs)


def test_run_bounded_poison_rejected_before_spawn(tmp_path: Path):
    marker = tmp_path / "spawned"
    code = f"open({str(marker)!r}, 'w').write('x')"
    args = [sys.executable, "-c", code]
    for kwargs in (
        {"timeout": "5"},
        {"timeout": math.nan},
        {"timeout": {}},
        {"timeout": True},
        {"stdout_limit": "x"},
        {"stdout_limit": 2.5},
        {"stdout_limit": math.nan},
        {"stderr_limit": -1},
        {"input_bytes": "hello"},
        {"pass_fds": "12"},
        {"pass_fds": (True,)},
    ):
        full = {"timeout": 5, "stdout_limit": 10, "stderr_limit": 10, **kwargs}
        with pytest.raises((TypeError, ValueError)):
            so.run_bounded(args, **full)
        assert not marker.exists()  # spawn 前校验，子进程未启动
    with pytest.raises((TypeError, ValueError)):
        so.run_bounded("/bin/true", timeout=5, stdout_limit=10, stderr_limit=10)
    with pytest.raises((TypeError, ValueError)):
        so.run_bounded([123], timeout=5, stdout_limit=10, stderr_limit=10)
    with pytest.raises((TypeError, ValueError)):
        so.run_bounded([], timeout=5, stdout_limit=10, stderr_limit=10)


def test_run_bounded_legit_semantics():
    result = _run()
    assert result.returncode == 0 and result.stdout == b"hi\n"
    echo = so.run_bounded(
        [
            sys.executable,
            "-c",
            "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())",
        ],
        timeout=5,
        stdout_limit=100,
        stderr_limit=100,
        input_bytes=bytearray(b"hello"),
    )
    assert echo.stdout == b"hello"


# --- logger ---


def test_logger_poison():
    assert lg.ColoredFormatter(use_color="false")._use_color is False
    assert lg.ColoredFormatter(use_color=True)._use_color is True
    assert lg.ColoredFormatter(use_color=1)._use_color is False
    # 非 str / % 占位不崩、不回显容器
    assert lg._clean_log_message({"a": 1}) == "<dict>"
    assert lg._clean_log_message(None) == "<NoneType>"
    assert len(lg._clean_log_message(BIG)) <= 16_384 + len("…[truncated]")
    assert lg._clean_log_message("a" + SURROGATE) == "a\ufffd"
    lg.log_info({"a": 1})
    lg.log_info("%s %s")
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "%s", ("x",), None)
    assert "x" in lg.ColoredFormatter("%(message)s", use_color=False).format(record)
