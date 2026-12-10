"""ADR-672：L1.5 DSL 执行成本收口测试。

值大小上限（1 MiB）不等于执行成本：list_join 结果是乘积、
稠密大整数 mul/div 超线性、正则原语每次起子进程、容器
value_bytes 整份序列化。探针数值见 ADR-672。
"""

import json
import time

import pytest

from src.backend.integration.ott_dsl import MAX_REGEX_CALLS, DslError, evaluate
from src.backend.ott_sdk.dsl_collection import (
    MAX_LIST_JOIN_CHARS,
    MAX_URL_QUERY_FIELDS,
    list_join,
    url_query,
)
from src.backend.ott_sdk.dsl_engine import EngineLimits, evaluate_expression
from src.backend.ott_sdk.dsl_hash import xor
from src.backend.ott_sdk.dsl_value import (
    MAX_MULDIV_OPERAND_BITS,
    DslValueError,
    div_int,
    mod_int,
    mul_int,
    value_bytes,
)


def test_list_join_product_rejected_before_materializing():
    # 5 万项 × 2 万字分隔符旧实现物化 10 亿字（1.8s）后才被拒。
    start = time.monotonic()
    with pytest.raises(DslValueError):
        list_join(["a"] * 50_000, "x" * 20_000)
    assert time.monotonic() - start < 0.5


def test_list_join_at_limit_and_strict_items():
    assert list_join(["a", "b"], "-") == "a-b"
    assert list_join([], "x" * 10) == ""
    exact = ["a" * (MAX_LIST_JOIN_CHARS - 1), "b"]
    assert len(list_join(exact, "")) == MAX_LIST_JOIN_CHARS
    with pytest.raises(DslValueError):
        list_join(["a", 1], "-")
    with pytest.raises(DslError):
        evaluate({"fn": "list_join", "args": [["a"] * 5000, "x" * 20000]})


def test_muldiv_operand_bit_cap():
    cap = MAX_MULDIV_OPERAND_BITS
    assert mul_int(3, 4) == 12
    assert mul_int(1 << (cap - 1), 2) == 1 << cap
    assert div_int(-7, 2) == -4
    assert mod_int(-7, 2) == 1
    for fn in (mul_int, div_int, mod_int):
        with pytest.raises(DslValueError):
            fn(1 << cap, 2)
        with pytest.raises(DslValueError):
            fn(2, 1 << cap)
    with pytest.raises(DslValueError):
        div_int(1, 0)


def test_dense_huge_int_mul_rejected_fast_via_dsl():
    # random_int 可造稠密 8388608 位整数，旧 mul 单次 4.8s。
    dense = {"fn": "random_int", "args": [0, {"fn": "bit_shift", "args": [1, 8388608]}]}
    start = time.monotonic()
    with pytest.raises(DslError):
        evaluate({"fn": "mul", "args": [dense, dense]})
    assert time.monotonic() - start < 1.0
    # 线性成本的加法/位运算不受乘除上限影响。
    assert evaluate({"fn": "add", "args": [1 << 20000, 1]}) == (1 << 20000) + 1


def test_regex_call_budget_per_evaluation():
    calls = {"n": 0}

    def fake_regex(text, pattern):
        calls["n"] += 1
        return "x"

    prims = {"regex_extract": fake_regex, "concat": lambda a, b: a + b}
    expr = {"fn": "regex_extract", "args": ["a", "a"]}
    for _ in range(3):
        expr = {
            "fn": "concat",
            "args": [expr, {"fn": "regex_extract", "args": ["a", "a"]}],
        }
    limits = EngineLimits(max_regex_calls=3)
    with pytest.raises(Exception):
        evaluate_expression(expr, prims, limits)
    assert calls["n"] == 3
    assert MAX_REGEX_CALLS == 32


def test_url_query_field_cap():
    assert url_query("https://e.com/?a=1&a=2&b=", "a") == "1"
    assert url_query("https://e.com/?a=1", "missing") == ""
    many = "https://e.com/?" + "&".join(
        f"k{i}=v" for i in range(MAX_URL_QUERY_FIELDS + 1)
    )
    with pytest.raises(DslValueError):
        url_query(many, "k0")


def test_xor_truncation_and_leading_zeros():
    assert xor(b"\x00\xff\x0f", b"\x00\x0f") == b"\x00\xf0"
    assert xor(b"", b"abc") == b""
    assert xor(b"abc", b"") == b""
    a = bytes(range(256)) * 64
    assert xor(a, a) == b"\x00" * len(a)


def test_value_bytes_matches_json_dumps_and_early_stops():
    samples = [
        [1, 2],
        {"a": 1},
        ["中", "\U0001f600", 'a"b\\c', "\x00\x1f\x7f\n"],
        {"k": [True, False, None, 1.5, -0.0, 10**30]},
        [[[[["deep"]]]]],
        [],
        {},
    ]
    for v in samples:
        assert value_bytes(v) == len(json.dumps(v).encode("utf-8"))
    big = {"k": ["x" * 100] * 10_000}
    assert value_bytes(big) == len(json.dumps(big).encode("utf-8"))
    assert value_bytes(big, limit=1000) > 1000
    exact = value_bytes(big)
    assert value_bytes(big, limit=exact) == exact
    # 不可序列化成员保持旧口径（dumps 失败计 0 / 非 str 键回退）。
    assert value_bytes([b"x"]) == 0
    circular: list = []
    circular.append(circular)
    assert value_bytes(circular) == 0
    assert value_bytes(circular, limit=100) == 0
    assert value_bytes({1: "a"}) == len(json.dumps({1: "a"}).encode("utf-8"))
