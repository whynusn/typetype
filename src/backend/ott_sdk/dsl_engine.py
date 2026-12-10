"""OTT SDK：L1.5 DSL 求值引擎纯核心（Phase 3b-part47）。

边界与 ott_sdk.dsl_value 相同：仅标准库，无 Qt、无应用配置、
无网络、无日志、无时间/随机、无子进程、无 bs4、无 cryptography。
本机原先在 ``integration/ott_dsl.py`` 的求值器（``_Budget`` /
``_evaluate`` / ``_resolve_refs`` / ``run_steps``），语义现收敛于此，
调用方只剩原语表装配（45 原语白名单）与时间/随机/正则子进程原语
本身；对外错误身份仍由调用方求值器包装层转为 ``DslError``。

有意保留的边界口径（改动任一条即改语义）：
- 字面量分支先判深度再判值大小：深度超限即报错，不先返回值。
- 字面量分支不计调用次数：只有含 ``fn`` 的节点才 ``spend``。
- ``spend`` 在原语名校验之前：未知原语名同样计一次调用。
- 参数先于原语体求值：参数求值失败时原语体不执行。
- 原语抛出的任何异常（含 ott_sdk 各模块的 ``DslValueError``）
  一律转为本机错误，不暴露细节；调用方再转为对外 ``DslError``。
- 结果值大小校验在原语体返回后：超限即报错，不返回超限值。
- ``run_steps`` 的传输量从 ``initial`` 计起（``None`` 计 0），
  每步结果累加，超限即报错；前置首参语义：含 ``{"ref": "body"}``
  的步不再前置，``initial`` 为 ``None`` 时亦不前置。
- ``resolve_refs`` 只替换顶层 args 中的 ``{"ref": "body"}`` 对象，
  不递归进嵌套表达式；其它 dict 原样直通。
- 步校验顺序：步形态 → args 为 list → ref 替换/前置 → 求值 →
  传输量校验；空 steps 与超步数在循环前拒绝。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .dsl_value import value_bytes


class DslEngineError(Exception):
    """DSL 求值失败（调用方求值器转为对外 DslError）。"""


@dataclass(frozen=True)
class EngineLimits:
    """求值器资源上限；缺省值与原 integration/ott_dsl.py 常量一致。"""

    max_value_bytes: int = 1_048_576
    max_depth: int = 32
    max_calls: int = 1000
    max_steps: int = 8
    max_step_transfer_bytes: int = 2 * 1_048_576
    # ADR-672：正则原语每次起子进程（1s 硬超时），与普通
    # 原语同计 1000 次调用预算时单次求值可占用约 1000s；
    # 合法签名 steps 用个位数次，32 留足余量。
    max_regex_calls: int = 32


# 走子进程的正则原语名（ADR-672 预算单独计）。
REGEX_PRIMITIVES = frozenset({"regex_extract", "regex_replace"})


DEFAULT_LIMITS = EngineLimits()


class CallBudget:
    """调用次数预算；超限即报错（原 ``_Budget``）。

    正则子进程调用另计 ``regex_calls``（ADR-672），上限由
    求值时传入的 ``EngineLimits.max_regex_calls`` 决定。
    """

    __slots__ = ("calls", "max_calls", "regex_calls")

    def __init__(self, max_calls: int = DEFAULT_LIMITS.max_calls) -> None:
        self.calls = 0
        self.max_calls = max_calls
        self.regex_calls = 0

    def spend(self) -> None:
        self.calls += 1
        if self.calls > self.max_calls:
            raise DslEngineError

    def spend_regex(self, max_regex_calls: int) -> None:
        self.regex_calls += 1
        if self.regex_calls > max_regex_calls:
            raise DslEngineError


def evaluate_with_budget(
    expr: Any,
    primitives: Mapping[str, Callable[..., Any]],
    budget: CallBudget,
    depth: int = 0,
    limits: EngineLimits = DEFAULT_LIMITS,
) -> Any:
    """带共享预算求值单个表达式树（原 ``_evaluate``）。

    字面量原样返回；含 ``fn`` 的节点按原语表求值，参数递归求值。
    """
    if depth > limits.max_depth:
        raise DslEngineError
    if not isinstance(expr, dict) or "fn" not in expr:
        if value_bytes(expr, limits.max_value_bytes) > limits.max_value_bytes:
            raise DslEngineError
        return expr
    budget.spend()
    fn = expr["fn"]
    if isinstance(fn, str) and fn in REGEX_PRIMITIVES:
        budget.spend_regex(limits.max_regex_calls)
    if not isinstance(fn, str) or fn not in primitives:
        raise DslEngineError
    args = expr.get("args", [])
    if not isinstance(args, list):
        raise DslEngineError
    values = [
        evaluate_with_budget(a, primitives, budget, depth + 1, limits) for a in args
    ]
    try:
        result = primitives[fn](*values)
        if value_bytes(result, limits.max_value_bytes) > limits.max_value_bytes:
            raise DslEngineError
    except DslEngineError:
        raise
    except Exception:  # noqa: BLE001 - 原语任何异常均须转为统一求值错误，不暴露细节
        raise DslEngineError from None
    return result


def evaluate_expression(
    expr: Any,
    primitives: Mapping[str, Callable[..., Any]],
    limits: EngineLimits = DEFAULT_LIMITS,
) -> Any:
    """以全新预算求值单个表达式树（原 ``evaluate``）。"""
    return evaluate_with_budget(
        expr, primitives, CallBudget(limits.max_calls), 0, limits
    )


def resolve_refs(args: list, ref_value: Any) -> list:
    """将 args 顶层中的 ``{"ref": "body"}`` 对象替换为 ref_value。

    原 ``_resolve_refs``：显式 ref 声明意图，替换后不再额外前置首参。
    """
    out: list = []
    for a in args:
        if isinstance(a, dict) and a.get("ref") == "body":
            out.append(ref_value)
        else:
            out.append(a)
    return out


def run_pipeline(
    steps: Any,
    primitives: Mapping[str, Callable[..., Any]],
    initial: Any = None,
    limits: EngineLimits = DEFAULT_LIMITS,
) -> Any:
    """顺序管道：前一步输出作为后一步首参（原 ``run_steps``）。

    args 中的 ``{"ref": "body"}`` 引用对象被替换为 initial；该步不再
    前置首参（ref 显式声明了数据来源）。
    """
    if not isinstance(steps, list) or not steps:
        raise DslEngineError
    if len(steps) > limits.max_steps:
        raise DslEngineError
    budget = CallBudget(limits.max_calls)
    result = initial
    transferred = value_bytes(initial) if initial is not None else 0
    for step in steps:
        if (
            not isinstance(step, dict)
            or "fn" not in step
            or not isinstance(step["fn"], str)
        ):
            raise DslEngineError
        args = step.get("args", [])
        if not isinstance(args, list):
            raise DslEngineError
        resolved = resolve_refs(args, initial)
        if not any(isinstance(a, dict) and a.get("ref") == "body" for a in args):
            resolved = [result] + resolved if result is not None else resolved
        result = evaluate_with_budget(
            {"fn": step["fn"], "args": resolved}, primitives, budget, 0, limits
        )
        transferred += value_bytes(result)
        if transferred > limits.max_step_transfer_bytes:
            raise DslEngineError
    return result
