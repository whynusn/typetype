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

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .dsl_value import value_bytes

# ADR-724：限额字段各自的硬顶（合法调用方远在界内）。限额
# 毒化（NaN/inf/bool/字符串/巨数）时比较恒假会整组绕过
# 深度/步数/值大小守卫，故构造与使用两处都清洗。
_LIMIT_CAPS = {
    "max_value_bytes": 64 * 1024 * 1024,
    "max_depth": 256,
    "max_calls": 1_000_000,
    "max_steps": 1024,
    "max_step_transfer_bytes": 1024 * 1024 * 1024,
    "max_regex_calls": 10_000,
}
_LIMIT_DEFAULTS = {
    "max_value_bytes": 1_048_576,
    "max_depth": 32,
    "max_calls": 1000,
    "max_steps": 8,
    "max_step_transfer_bytes": 2 * 1_048_576,
    "max_regex_calls": 32,
}
# 单节点参数个数上限：字面量参数不计调用预算，巨 args 列表
# 此前可无界求值；合法原语参数个位数。
MAX_NODE_ARGS = 1024
# 字面量/回包容器嵌套深度上限（与 JSON 深度守卫同量级）。
MAX_VALUE_DEPTH = 256


def _clean_limit(name: str, value: Any) -> int:
    """限额清洗：真 int 钳 [0, 硬顶]，其余回缺省（ADR-724）。"""
    if isinstance(value, bool) or not isinstance(value, int):
        return _LIMIT_DEFAULTS[name]
    return min(max(value, 0), _LIMIT_CAPS[name])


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

    def __post_init__(self) -> None:
        # ADR-724：构造期清洗全部限额，毒化不驻留。
        for name in _LIMIT_CAPS:
            object.__setattr__(self, name, _clean_limit(name, getattr(self, name)))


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
        # ADR-724：预算上限毒化 fail-closed 为 0（首次 spend
        # 即拒绝），不回落到可能放行的缺省；巨数钳硬顶。
        self.max_calls = (
            min(max(max_calls, 0), _LIMIT_CAPS["max_calls"])
            if isinstance(max_calls, int) and not isinstance(max_calls, bool)
            else 0
        )
        self.regex_calls = 0

    def _check_counters(self) -> None:
        # 直写毒化计数器（NaN/字符串）时比较恒假绕过预算。
        for value in (self.calls, self.max_calls, self.regex_calls):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise DslEngineError

    def spend(self) -> None:
        self._check_counters()
        self.calls += 1
        if self.calls > self.max_calls:
            raise DslEngineError

    def spend_regex(self, max_regex_calls: int) -> None:
        self._check_counters()
        if (
            isinstance(max_regex_calls, bool)
            or not isinstance(max_regex_calls, int)
            or max_regex_calls < 0
        ):
            raise DslEngineError
        self.regex_calls += 1
        if self.regex_calls > min(max_regex_calls, _LIMIT_CAPS["max_regex_calls"]):
            raise DslEngineError


def _clean_limits(limits: Any) -> EngineLimits:
    """使用期再清洗限额（防 object.__setattr__ 直写毒化）。

    非 EngineLimits 一律拒绝，不鸭子读取假限额对象。
    """
    if not isinstance(limits, EngineLimits):
        raise DslEngineError
    return EngineLimits(
        **{name: _clean_limit(name, getattr(limits, name)) for name in _LIMIT_CAPS}
    )


def _validate_and_copy(value: Any, max_value_bytes: int) -> Any:
    """字面量/原语回包形状校验 + 深拷贝断别名（ADR-724）。

    只认 DSL 值域：str/bytes/bool/None/有限 float/int/list/
    str 键 dict；set/对象/元组/NaN/inf/环/超深嵌套一律拒绝
    （此前 value_bytes 对它们计 0，毒化值直接驻留求值结果）。
    大小先行（超限早停），结构校验迭代进行不递归。
    """
    if value_bytes(value, max_value_bytes) > max_value_bytes:
        raise DslEngineError
    if not isinstance(value, (list, dict)):
        if isinstance(value, float) and not math.isfinite(value):
            raise DslEngineError
        if value is None or isinstance(value, (str, bytes, bool, int, float)):
            return value
        raise DslEngineError
    # 迭代深拷贝：帧 = (源容器, 目标容器, 成员迭代器, 深度)。
    root: Any = [] if isinstance(value, list) else {}
    active: set[int] = {id(value)}
    frames: list[tuple[Any, Any, Any, int]] = [
        (value, root, iter(value.items() if isinstance(value, dict) else value), 1)
    ]
    while frames:
        src, dst, it, depth = frames[-1]
        advanced = False
        for item in it:
            advanced = True
            if isinstance(src, dict):
                key, item = item
                if not isinstance(key, str):
                    raise DslEngineError
            else:
                key = None
            if isinstance(item, (list, dict)):
                if depth >= MAX_VALUE_DEPTH or id(item) in active:
                    raise DslEngineError
                child: Any = [] if isinstance(item, list) else {}
                if key is None:
                    dst.append(child)
                else:
                    dst[key] = child
                active.add(id(item))
                frames.append(
                    (
                        item,
                        child,
                        iter(item.items() if isinstance(item, dict) else item),
                        depth + 1,
                    )
                )
            elif item is None or isinstance(item, (str, bytes, bool, int)):
                if key is None:
                    dst.append(item)
                else:
                    dst[key] = item
            elif isinstance(item, float) and math.isfinite(item):
                if key is None:
                    dst.append(item)
                else:
                    dst[key] = item
            else:
                raise DslEngineError
            break
        if not advanced:
            active.discard(id(src))
            frames.pop()
    return root


def evaluate_with_budget(
    expr: Any,
    primitives: Mapping[str, Callable[..., Any]],
    budget: CallBudget,
    depth: int = 0,
    limits: EngineLimits = DEFAULT_LIMITS,
) -> Any:
    """带共享预算求值单个表达式树（原 ``_evaluate``）。

    字面量原样返回；含 ``fn`` 的节点按原语表求值，参数递归求值。
    ADR-724：depth/预算/原语表/限额先校验再派发；字面量与
    回包经形状校验并深拷贝，毒化值不驻留、别名断开。
    """
    limits = _clean_limits(limits)
    if (
        isinstance(depth, bool)
        or not isinstance(depth, int)
        or depth < 0
        or not isinstance(budget, CallBudget)
        or not isinstance(primitives, Mapping)
    ):
        raise DslEngineError
    if depth > limits.max_depth:
        raise DslEngineError
    if not isinstance(expr, dict) or "fn" not in expr:
        return _validate_and_copy(expr, limits.max_value_bytes)
    budget.spend()
    fn = expr["fn"]
    if isinstance(fn, str) and fn in REGEX_PRIMITIVES:
        budget.spend_regex(limits.max_regex_calls)
    if not isinstance(fn, str) or fn not in primitives:
        raise DslEngineError
    args = expr.get("args", [])
    if not isinstance(args, list) or len(args) > MAX_NODE_ARGS:
        raise DslEngineError
    # 快照 args：原语回调期间调用方改动原列表不影响本节点。
    values = [
        evaluate_with_budget(a, primitives, budget, depth + 1, limits)
        for a in list(args)
    ]
    try:
        result = primitives[fn](*values)
    except DslEngineError:
        raise
    except Exception:  # noqa: BLE001 - 原语任何异常均须转为统一求值错误，不暴露细节
        raise DslEngineError from None
    return _validate_and_copy(result, limits.max_value_bytes)


def evaluate_expression(
    expr: Any,
    primitives: Mapping[str, Callable[..., Any]],
    limits: EngineLimits = DEFAULT_LIMITS,
) -> Any:
    """以全新预算求值单个表达式树（原 ``evaluate``）。"""
    clean = _clean_limits(limits)
    return evaluate_with_budget(expr, primitives, CallBudget(clean.max_calls), 0, clean)


def resolve_refs(args: list, ref_value: Any) -> list:
    """将 args 顶层中的 ``{"ref": "body"}`` 对象替换为 ref_value。

    原 ``_resolve_refs``：显式 ref 声明意图，替换后不再额外前置首参。
    ADR-724：args 只认 list，字符串/dict 不逐字/逐键冒充参数表。
    """
    if not isinstance(args, list):
        raise DslEngineError
    out: list = []
    for a in list(args):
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
    ADR-724：全部步形态与 initial 先校验、传输量先判，再派发
    第一步——此前第一步已执行（正则子进程等副作用）后才发现
    后续步畸形。steps 快照防回调期间改动。
    """
    limits = _clean_limits(limits)
    if not isinstance(primitives, Mapping):
        raise DslEngineError
    if not isinstance(steps, list) or not steps:
        raise DslEngineError
    if len(steps) > limits.max_steps:
        raise DslEngineError
    snapshot: list[tuple[str, list]] = []
    for step in list(steps):
        if (
            not isinstance(step, dict)
            or "fn" not in step
            or not isinstance(step["fn"], str)
            or step["fn"] not in primitives
        ):
            raise DslEngineError
        args = step.get("args", [])
        if not isinstance(args, list) or len(args) > MAX_NODE_ARGS:
            raise DslEngineError
        snapshot.append((step["fn"], list(args)))
    if initial is not None:
        _validate_and_copy(initial, limits.max_value_bytes)
    transferred = value_bytes(initial) if initial is not None else 0
    if transferred > limits.max_step_transfer_bytes:
        raise DslEngineError
    budget = CallBudget(limits.max_calls)
    result = initial
    for fn, args in snapshot:
        resolved = resolve_refs(args, initial)
        if not any(isinstance(a, dict) and a.get("ref") == "body" for a in args):
            resolved = [result] + resolved if result is not None else resolved
        result = evaluate_with_budget(
            {"fn": fn, "args": resolved}, primitives, budget, 0, limits
        )
        transferred += value_bytes(result)
        if transferred > limits.max_step_transfer_bytes:
            raise DslEngineError
    return result
