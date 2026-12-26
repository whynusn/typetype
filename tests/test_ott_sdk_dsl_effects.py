"""OTT SDK DSL 效应原语纯判定测试（Phase 3b-part49）。

只测 ott_sdk.dsl_effects 的纯判定/格式化/失败折叠：时钟值、随机源、
正则执行器一律以替身注入，不读真实时钟、不调真实随机、不启动子进程。
"""

from datetime import datetime, timezone

import pytest

from src.backend.ott_sdk.dsl_effects import (
    iso_from_datetime,
    random_int,
    regex_extract,
    regex_input_allowed,
    regex_replace,
    unix_from_epoch,
)
from src.backend.ott_sdk.dsl_value import DslValueError


def _no_nested(_pattern: str) -> bool:
    return False


def _nested(_pattern: str) -> bool:
    return True


def test_unix_from_epoch_truncates() -> None:
    assert unix_from_epoch(1_700_000_000.9) == 1_700_000_000
    assert unix_from_epoch(0.0) == 0


def test_iso_from_datetime_keeps_utc_isoformat() -> None:
    dt = datetime(2026, 10, 29, 5, 44, 35, tzinfo=timezone.utc)
    assert iso_from_datetime(dt) == "2026-10-29T05:44:35+00:00"


def test_random_int_uses_injected_source() -> None:
    seen: list[tuple[int, int]] = []

    def fake_randint(lo: int, hi: int) -> int:
        seen.append((lo, hi))
        return lo

    assert random_int(5, 7, fake_randint) == 5
    assert seen == [(5, 7)]
    assert random_int(7, 7, fake_randint) == 7


def test_random_int_rejects_bad_bounds() -> None:
    with pytest.raises(DslValueError):
        random_int(8, 7, lambda lo, hi: lo)
    with pytest.raises(DslValueError):
        random_int(True, 7, lambda lo, hi: lo)
    with pytest.raises(DslValueError):
        random_int("5", 7, lambda lo, hi: lo)


def test_regex_input_allowed() -> None:
    assert regex_input_allowed(
        "a+", "abc", max_input_chars=10, has_nested_quantifier=_no_nested
    )
    assert not regex_input_allowed(
        "a" * 11, "abc", max_input_chars=10, has_nested_quantifier=_no_nested
    )
    assert not regex_input_allowed(
        "a+", "b" * 11, max_input_chars=10, has_nested_quantifier=_no_nested
    )
    assert not regex_input_allowed(
        "a+", "abc", max_input_chars=10, has_nested_quantifier=_nested
    )


def test_regex_extract_folds_failures_to_empty() -> None:
    calls: list[tuple[str, str, str, str]] = []

    def runner(pattern: str, text: str, op: str, repl: str) -> str | None:
        calls.append((pattern, text, op, repl))
        return "hit"

    assert (
        regex_extract(
            "<h1>Hi</h1>",
            "<h1>(.*?)</h1>",
            runner,
            max_input_chars=10_000,
            has_nested_quantifier=_no_nested,
        )
        == "hit"
    )
    assert calls[0][2] == "search"

    # 守卫拒绝时不调用执行器，返回空串。
    calls.clear()
    assert (
        regex_extract(
            "abc",
            "a+",
            runner,
            max_input_chars=10,
            has_nested_quantifier=_nested,
        )
        == ""
    )
    assert calls == []

    # 执行器返回 None / 非 str 时同样折叠为空串。
    assert (
        regex_extract(
            "abc",
            "a+",
            lambda p, t, o, r: None,
            max_input_chars=10,
            has_nested_quantifier=_no_nested,
        )
        == ""
    )
    assert (
        regex_extract(
            "abc",
            "a+",
            lambda p, t, o, r: 123,  # type: ignore[return-value]
            max_input_chars=10,
            has_nested_quantifier=_no_nested,
        )
        == ""
    )


def test_regex_replace_folds_failures_to_original() -> None:
    def runner(pattern: str, text: str, op: str, repl: str) -> str | None:
        assert op == "replace"
        return text.replace("a", repl)

    assert (
        regex_replace(
            "aaa",
            "a",
            "b",
            runner,
            max_input_chars=10,
            has_nested_quantifier=_no_nested,
        )
        == "bbb"
    )
    # 守卫拒绝 / 执行失败时返回原文本，不是空串。
    assert (
        regex_replace(
            "aaa",
            "a",
            "b",
            runner,
            max_input_chars=10,
            has_nested_quantifier=_nested,
        )
        == "aaa"
    )
    assert (
        regex_replace(
            "aaa",
            "a",
            "b",
            lambda p, t, o, r: None,
            max_input_chars=10,
            has_nested_quantifier=_no_nested,
        )
        == "aaa"
    )


def test_regex_primitives_reject_non_str() -> None:
    with pytest.raises(DslValueError):
        regex_extract(
            123,
            "a",
            lambda p, t, o, r: "x",
            max_input_chars=10,
            has_nested_quantifier=_no_nested,
        )
    with pytest.raises(DslValueError):
        regex_replace(
            "abc",
            "a",
            5,
            lambda p, t, o, r: "x",
            max_input_chars=10,
            has_nested_quantifier=_no_nested,
        )
