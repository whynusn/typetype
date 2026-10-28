"""OTT SDK DSL 值归一化与基础算术测试（Phase 3b-part42）。

本测试只引 ott_sdk.dsl_value（不引解释器，不做子进程/网络）：
类型守卫、宽松归一化、条件/比较/取反、整数运算与值字节估算的口径
必须与原 integration/ott_dsl.py 的 _t_* / _p_* / _value_bytes 逐项一致。
"""

import pytest

from src.backend.ott_sdk.dsl_value import (
    DslValueError,
    bit_shift,
    coerce_bool,
    coerce_int,
    coerce_str,
    div_int,
    eq_values,
    if_value,
    int_binop,
    mod_int,
    not_value,
    require_bool,
    require_bytes,
    require_int,
    require_str,
    value_bytes,
    value_len,
)


def test_require_strict_guards():
    assert require_str("a") == "a"
    assert require_bytes(b"a") == b"a"
    assert require_int(3) == 3
    assert require_bool(True) is True
    with pytest.raises(DslValueError):
        require_str(1)
    with pytest.raises(DslValueError):
        require_bytes("a")
    with pytest.raises(DslValueError):
        require_int(True)
    with pytest.raises(DslValueError):
        require_int(1.5)
    with pytest.raises(DslValueError):
        require_bool(1)


def test_coerce_str():
    assert coerce_str(b"\xe4\xb8\xad\xe6\x96\x87") == "中文"
    assert coerce_str(b"\xff") == "�"
    assert coerce_str(42) == "42"
    assert coerce_str(None) == "None"


def test_coerce_int():
    assert coerce_int(7) == 7
    assert coerce_int("42") == 42
    assert coerce_int("  -3 ") == -3
    with pytest.raises(DslValueError):
        coerce_int(True)
    with pytest.raises(DslValueError):
        coerce_int(1.5)
    with pytest.raises(DslValueError):
        coerce_int("x")


def test_coerce_bool_and_len():
    assert coerce_bool(0) is False
    assert coerce_bool("x") is True
    assert value_len("abc") == 3
    assert value_len(b"ab") == 2
    assert value_len([1, 2]) == 2
    assert value_len({"a": 1}) == 1
    with pytest.raises(DslValueError):
        value_len(5)


def test_if_eq_not():
    assert if_value(True, "a", "b") == "a"
    assert if_value(False, "a", "b") == "b"
    with pytest.raises(DslValueError):
        if_value(1, "a", "b")
    assert eq_values(1, 1) is True
    assert eq_values(1, "1") is False
    assert not_value(False) is True
    with pytest.raises(DslValueError):
        not_value(0)


def test_int_binop_div_mod():
    add = int_binop(lambda a, b: a + b)
    assert add(2, 3) == 5
    with pytest.raises(DslValueError):
        add(True, 1)
    assert div_int(7, 2) == 3
    assert div_int(-7, 2) == -4
    assert mod_int(-7, 2) == 1
    with pytest.raises(DslValueError):
        div_int(1, 0)
    with pytest.raises(DslValueError):
        mod_int(1, 0)


def test_bit_shift_bounds():
    assert bit_shift(1, 3, 8) == 8
    assert bit_shift(16, -2, 8) == 4
    with pytest.raises(DslValueError):
        bit_shift(1, 9, 8)
    with pytest.raises(DslValueError):
        bit_shift(1, -9, 8)


def test_value_bytes():
    assert value_bytes("a") == 1
    assert value_bytes("中") == 3
    assert value_bytes(b"ab") == 2
    assert value_bytes(0) == 1
    assert value_bytes(256) == 1
    assert value_bytes(65536) == 2
    assert value_bytes(-65536) == 2
    assert value_bytes([1, 2]) == len(b"[1, 2]")
    assert value_bytes({"a": 1}) == len(b'{"a": 1}')
    assert value_bytes(object()) == 0
    assert value_bytes(1.5) == 0
