"""OTT SDK DSL 求值引擎测试（Phase 3b-part47）。

本测试只引 ott_sdk.dsl_engine（不引解释器、不做子进程/网络）：
求值引擎的口径必须与原 integration/ott_dsl.py 的 _Budget /
_evaluate / _resolve_refs / run_steps 逐项一致。原语以注入的
小字典代替真实 45 原语表，证明引擎与原语表解耦。
"""

import pytest

from src.backend.ott_sdk.dsl_engine import (
    CallBudget,
    DslEngineError,
    EngineLimits,
    evaluate_expression,
    evaluate_with_budget,
    resolve_refs,
    run_pipeline,
)


def _prims():
    return {
        "str": lambda v: str(v),
        "add": lambda a, b: a + b,
        "boom": lambda: (_ for _ in ()).throw(ValueError("hidden")),
    }


def test_literal_passthrough_and_unknown_fn():
    assert evaluate_expression(42, _prims()) == 42
    assert evaluate_expression({"no_fn": 1}, _prims()) == {"no_fn": 1}
    with pytest.raises(DslEngineError):
        evaluate_expression({"fn": "nope", "args": []}, _prims())
    with pytest.raises(DslEngineError):
        evaluate_expression({"fn": "add", "args": "notalist"}, _prims())


def test_nested_args_evaluated_before_primitive():
    expr = {"fn": "add", "args": [{"fn": "add", "args": [1, 2]}, 10]}
    assert evaluate_expression(expr, _prims()) == 13


def test_primitive_exception_is_converted_without_detail():
    with pytest.raises(DslEngineError):
        evaluate_expression({"fn": "boom", "args": []}, _prims())


def test_depth_and_call_limits_use_injected_limits():
    deep = 1
    for _ in range(5):
        deep = {"fn": "str", "args": [deep]}
    with pytest.raises(DslEngineError):
        evaluate_expression(deep, _prims(), EngineLimits(max_depth=2))
    # 预算在原语名校验前消耗：未知原语同样计调用。
    budget = CallBudget(max_calls=1)
    with pytest.raises(DslEngineError):
        evaluate_with_budget({"fn": "nope", "args": []}, _prims(), budget)
    with pytest.raises(DslEngineError):
        evaluate_with_budget({"fn": "str", "args": [1]}, _prims(), budget)


def test_result_size_limit():
    with pytest.raises(DslEngineError):
        evaluate_expression(
            {"fn": "str", "args": ["123456"]},
            _prims(),
            EngineLimits(max_value_bytes=5),
        )


def test_resolve_refs_only_top_level():
    assert resolve_refs([{"ref": "body"}, 1], "X") == ["X", 1]
    assert resolve_refs([{"ref": "other"}], "X") == [{"ref": "other"}]
    # 嵌套 dict 不递归替换。
    assert resolve_refs([{"inner": {"ref": "body"}}], "X") == [
        {"inner": {"ref": "body"}}
    ]


def test_run_pipeline_prepend_and_ref_semantics():
    # 前置语义：每步（无 ref 时）以前一步输出为首参。
    prims = {"add": lambda a, b: a + b, "id": lambda v: v}
    assert (
        run_pipeline(
            [{"fn": "add", "args": [10]}, {"fn": "add", "args": [1]}],
            prims,
            initial=5,
        )
        == 16
    )
    assert (
        run_pipeline(
            [{"fn": "add", "args": [{"ref": "body"}, 10]}],
            prims,
            initial=5,
        )
        == 15
    )
    # initial=None 时不前置：单步 add 需自带两参。
    assert run_pipeline([{"fn": "add", "args": [2, 3]}], prims) == 5


def test_run_pipeline_rejects_empty_and_too_many_steps():
    with pytest.raises(DslEngineError):
        run_pipeline([], _prims())
    with pytest.raises(DslEngineError):
        run_pipeline(
            [{"fn": "str", "args": ["x"]}] * 3,
            _prims(),
            EngineLimits(max_steps=2),
        )


def test_run_pipeline_transfer_limit_counts_initial():
    prims = {"id": lambda v: v}
    with pytest.raises(DslEngineError):
        run_pipeline(
            [{"fn": "id", "args": []}],
            prims,
            initial="12345",
            limits=EngineLimits(max_step_transfer_bytes=5),
        )
