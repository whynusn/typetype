"""OTT SDK DSL 容器与 URL 拼装原语测试（Phase 3b-part45）。

本测试只引 ott_sdk.dsl_collection（不引解释器、不做子进程/网络）：
dict_get / list_get / list_len / list_join / url_join / url_query
的口径必须与原 integration/ott_dsl.py 的 _p_* 逐项一致。
"""

import pytest

from src.backend.ott_sdk.dsl_collection import (
    dict_get,
    list_get,
    list_join,
    list_len,
    url_join,
    url_query,
)
from src.backend.ott_sdk.dsl_value import DslValueError


def test_dict_get_default_passthrough_and_strict_guard():
    assert dict_get({"a": 1}, "a") == 1
    assert dict_get({"a": 1}, "b") is None
    assert dict_get({"a": 1}, "b", "dflt") == "dflt"
    assert dict_get({"a": None}, "a", "dflt") is None  # 有键取 None，不回退
    with pytest.raises(DslValueError):
        dict_get("notdict", "k")
    with pytest.raises(DslValueError):
        dict_get({"a": 1}, 1)  # 键须为 str


def test_list_get_bounds_and_strict_guard():
    assert list_get([10, 20], 1) == 20
    assert list_get([10], 5, -1) == -1
    assert list_get([10], 5) is None
    assert list_get([10, 20], -1, "x") == "x"  # 负下标不走 Python 语义
    assert list_get([], 0, "x") == "x"
    with pytest.raises(DslValueError):
        list_get("notlist", 0)
    with pytest.raises(DslValueError):
        list_get([10], True)  # bool 不是 int
    with pytest.raises(DslValueError):
        list_get([10], "0")


def test_list_len_and_join_strict_items():
    assert list_len([]) == 0
    assert list_len(["a", "b"]) == 2
    assert list_join(["a", "b"], "-") == "a-b"
    assert list_join([], "-") == ""
    with pytest.raises(DslValueError):
        list_len("ab")
    with pytest.raises(DslValueError):
        list_join(["a", 1], "-")  # 项须为 str，不宽松归一化
    with pytest.raises(DslValueError):
        list_join(["a"], 1)


def test_url_join_and_query_stdlib_semantics():
    assert url_join("https://x.com/a", "b") == "https://x.com/b"
    assert url_join("https://x.com/a/", "b") == "https://x.com/a/b"
    assert url_query("https://x.com/?k=v", "k") == "v"
    assert url_query("https://x.com/?k=v&k=v2", "k") == "v"  # 多值取首个
    assert url_query("https://x.com/?k=v", "missing") == ""
    assert url_query("https://x.com/?k=", "k") == ""  # parse_qs 丢弃空值
    with pytest.raises(DslValueError):
        url_join(123, "b")
    with pytest.raises(DslValueError):
        url_query("https://x.com/?k=v", 1)
