"""外部数值转换单点：非有限数一律回退默认值（ADR-660）。

JSON / QML / 远端响应里的数值不可信：Python 的 ``json`` 默认接受
非标准的 ``NaN`` / ``Infinity`` 常量，合法 JSON 数字 ``1e999`` 也会
溢出成 ``inf``；QML 侧 JS 数字同样能算出 ``Infinity`` / ``NaN``。
此前各处 ``_safe_int`` / ``_safe_float`` 只捕 ``(TypeError,
ValueError)``：``int(inf)`` 抛的是 ``OverflowError``，不在捕获内，
配置含 ``1e999`` 时启动即崩；``float`` 路径则把 NaN/inf 原样放行，
毒化后续比较（NaN 比较恒假、钳制失效）、排序、求和，并经
``json.dumps`` 写回非标准 JSON（其他解析器拒绝），在文件里永久
驻留。

收敛到本叶子模块，任何层可导入（``ott_sdk`` 零依赖纯核心除外，
其内部同口径内联，见 ADR-660）：

- ``finite_int`` / ``finite_float``：``None`` / 空串回 default；
  bool 按既有口径转 1/0（需要排除 bool 的调用方先行排除，与
  ``ott_sdk.normalize.safe_int`` 的 bool 回 default 口径不同，
  各自保留）；字符串走 ``int()`` / ``float()`` 解析（``"inf"`` /
  ``"nan"`` 解析成功但非有限，回 default）；float 非有限回
  default；超大 int 转 float 溢出回 default。``finite_int`` 不钳制
  任意精度 int 本身（如弱练习种子上限不钳制的既有语义）。
- ``is_finite_number``：数值类型（排除 bool）且有限；超大 int
  转 float 溢出视为非有限，不抛异常。
"""

from __future__ import annotations

import math
from typing import Any

__all__ = [
    "MAX_QT_INT",
    "MAX_SAFE_COUNT",
    "MAX_SAFE_METRIC",
    "clamp_count",
    "clamp_finite_int",
    "clamp_metric",
    "clamp_integral",
    "clean_bounded_text",
    "clean_identity_text",
    "is_valid_identity_text",
    "clean_cursor_position",
    "clean_text_id",
    "finite_float",
    "finite_int",
    "is_finite_number",
]

# ADR-681：持久化计数/指标的值域上限（防毒化饱和封顶，非业务配额）。
# 计数 10**15 与 ADR-680 字符统计同口径：2000 条历史记录求和仍在
# float 精确整数范围（2**53）与 Qt int64 内。指标 10**12：单场速度/
# 耗时/比率远不及此，2000 条求和不溢出 float。
MAX_SAFE_COUNT = 10**15
# ADR-715：Qt int 属性/信号（textId / cursorPosChanged 等）是
# 32 位有符号，超界值 emit 时 OverflowError / 静默截断。
MAX_QT_INT = 2**31 - 1
MAX_SAFE_METRIC = 10.0**12


def _clean_default_int(default: Any) -> int:
    """default 本身清洗（ADR-723）：毒化 default 不透传。

    只认非 bool int / 有限 float（截断同 finite_int 口径）；
    容器/字符串/bool/非有限一律回 0——default 是调用方给的
    兜底值，字符串数字不解析（那是 value 的口径）。
    """
    if isinstance(default, bool):
        return 0
    if isinstance(default, int):
        return default
    if isinstance(default, float) and math.isfinite(default):
        return int(default)
    return 0


def _clean_default_float(default: Any) -> float:
    """default 本身清洗（ADR-723）：毒化 default 不透传回 0.0。"""
    if isinstance(default, bool) or not isinstance(default, (int, float)):
        return 0.0
    try:
        result = float(default)
    except OverflowError:
        return 0.0
    return result if math.isfinite(result) else 0.0


def finite_int(value: Any, default: int = 0) -> int:
    """外部值转有限 int：非法 / 非有限回 default，不抛异常。

    ADR-723：default 本身先清洗，毒化 default（容器/字符串/
    bool）回 0 不透传；value 的既有口径不变（bool 转 1/0、
    字符串数字解析、任意精度 int 不钳制，ADR-660）。
    """
    clean_default = _clean_default_int(default)
    if value is None or (isinstance(value, str) and value == ""):
        return clean_default
    if isinstance(value, float) and not math.isfinite(value):
        return clean_default
    try:
        return int(value)
    except Exception:  # 毒化 __int__/__index__ 抛任意异常也不裸崩
        return clean_default


def finite_float(value: Any, default: float = 0.0) -> float:
    """外部值转有限 float：非法 / 非有限回 default，不抛异常。

    ADR-723：default 本身先清洗，毒化 default 回 0.0 不透传。
    """
    clean_default = _clean_default_float(default)
    if value is None or (isinstance(value, str) and value == ""):
        return clean_default
    try:
        result = float(value)
    except Exception:  # 毒化 __float__ 抛任意异常也不裸崩
        return clean_default
    return result if math.isfinite(result) else clean_default


def _clean_bounds(low: Any, high: Any) -> tuple[int, int]:
    """界限参数清洗（ADR-723）：毒化界限不裸崩、不变无界。

    只认真 int / 整数值 float；毒化界（字符串/容器/bool/
    非有限/非整数）回 0，low>high 时交换为有序区间——旧
    口径 low>high 结果随 min/max 顺序漂移成 high 本身。
    """
    clean_low = _integral(low)
    clean_high = _integral(high)
    lo = clean_low if clean_low is not None else 0
    hi = clean_high if clean_high is not None else 0
    return (lo, hi) if lo <= hi else (hi, lo)


def clamp_finite_int(value: Any, low: int, high: int, default: int) -> int:
    """外部值钳制到 [low, high]：±inf 贴最近边界，NaN/非法回 default。

    与 ``min(high, max(low, value))`` 的旧钳制口径一致地保留有限值
    与无穷的贴边行为，只把 NaN（比较恒假、旧钳制结果随参数顺序
    漂移）与非法类型收敛到 default。ADR-723：界限与 default
    本身先清洗——毒化界不裸崩、low>high 交换、巨数/毒化
    default 钳回区间不透传；bool value 不算数值回 default
    （配置里的 true 不是 1，与 clamp_count 同口径）。
    """
    lo, hi = _clean_bounds(low, high)
    clean_default = min(max(_clean_default_int(default), lo), hi)
    if isinstance(value, bool):
        return clean_default
    if isinstance(value, float):
        if math.isnan(value):
            return clean_default
        if math.isinf(value):
            return hi if value > 0 else lo
    return min(hi, max(lo, finite_int(value, clean_default)))


def clamp_count(value: Any) -> int:
    """外部计数钳制到 [0, MAX_SAFE_COUNT]：非法/非有限/负数回 0。

    ADR-681：只有下限的钳制挡不住 10**400 这类合法 JSON 整数——
    落盘后聚合 float() 转换 OverflowError 崩溃且永不自愈。
    ADR-723：bool 不算计数（True 不是 1 次），回 0。
    """
    if isinstance(value, bool):
        return 0
    return min(max(finite_int(value, 0), 0), MAX_SAFE_COUNT)


def clamp_metric(value: Any) -> float:
    """外部指标钳制到 [-MAX_SAFE_METRIC, MAX_SAFE_METRIC]。

    非有限/非法回 0.0；负值保留（ADR-379 显示侧兜底口径），
    只封顶绝对值，防 1e308 求和溢出 inf 毒化聚合。
    ADR-723：bool 不算指标，回 0.0。
    """
    if isinstance(value, bool):
        return 0.0
    return min(max(finite_float(value, 0.0), -MAX_SAFE_METRIC), MAX_SAFE_METRIC)


def is_finite_number(value: Any) -> bool:
    """是否为有限数值（bool 不算；超大 int 溢出 float 视为非有限）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _integral(value: Any) -> int | None:
    """真 int 或整数值 float → int；bool/非整数/非有限 → None。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    return None


def clean_text_id(value: Any) -> int:
    """文本身份清洗（ADR-715）：正 int 且不超 Qt int 界才认。

    身份不截断、不钳制——10**30 钳到上限会冒充另一篇文本，
    3.7 截成 3 同理；非法一律回 0（无身份，与 QML setTextId(0)
    同义）。整数值 float（JS 数字直达）认。
    """
    number = _integral(value)
    if number is None or not 0 < number <= MAX_QT_INT:
        return 0
    return number


def clean_cursor_position(value: Any) -> int:
    """光标位置清洗（ADR-715）：非法/负数回 0，超 Qt int 界饱和。

    位置是量不是身份，饱和与既有钳制口径一致；bool 不算位置。
    """
    number = _integral(value)
    if number is None or number < 0:
        return 0
    return min(number, MAX_QT_INT)


# ADR-723：max_len 本身的封顶。合法调用方上限 ≤8192
# （token），封顶 10^6 留百倍余量；毒化 max_len（inf/巨数）
# 不再把有界清洗变成无界驻留。
_MAX_TEXT_LEN_CAP = 1_000_000


def _clean_max_len(max_len: Any) -> int:
    """max_len 清洗（ADR-723）：毒化界回 0（全拒绝/全截断）。

    只认非负真 int / 整数值 float 并封顶；字符串/容器/bool/
    负数/非整数/非有限一律 0——界限毒化时宁可拒绝，不裸崩、
    不变无界（旧口径 max_len=-1 切片反而保留几乎全文）。
    """
    number = _integral(max_len)
    if number is None or number < 0:
        return 0
    return min(number, _MAX_TEXT_LEN_CAP)


def _has_lone_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def clean_identity_text(value: Any, max_len: int) -> str:
    """身份字符串清洗（ADR-716）：非 str / 空 / 超长整串拒绝回空串。

    URL / authority / repo_id / group key 等身份不截断——截断即
    冒充另一身份（与 clean_text_id 同口径）；空串 = 无身份，
    调用方据此拒绝动作。strip 等规整由调用方在清洗前做。
    ADR-723：max_len 先清洗封顶；含 NUL / 孤立代理的身份
    整串拒绝（下游编码/落盘必崩，不驻留）。
    """
    if not isinstance(value, str) or not value:
        return ""
    if len(value) > _clean_max_len(max_len):
        return ""
    if "\x00" in value or _has_lone_surrogate(value):
        return ""
    return value


def clean_bounded_text(value: Any, max_len: int) -> str:
    """有界展示文本清洗（ADR-715）：非 str 回空串，超长截断。

    只用于标题等展示文本；版本/身份类字符串不得用截断清洗
    （截断即冒充），调用方应整串拒绝。ADR-723：max_len 先
    清洗封顶，孤立代理换 U+FFFD 不驻留。
    """
    if not isinstance(value, str):
        return ""
    truncated = value[: _clean_max_len(max_len)]
    if _has_lone_surrogate(truncated):
        return "".join(
            "\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in truncated
        )
    return truncated


def is_valid_identity_text(value: Any, max_len: int) -> bool:
    """身份字符串是否可直达（ADR-719）：真 str、非空、无 NUL、不超长。

    gateway/usecase 程序化直达面与 adapter 层（ADR-718）同口径：
    身份整串拒绝不截断，容器 str() 不冒充身份。ADR-723：
    max_len 毒化（None/字符串/inf）回 False 不裸崩。
    """
    return (
        isinstance(value, str)
        and bool(value)
        and clean_identity_text(value, max_len) == value
    )


def clamp_integral(value: Any, low: int, high: int, default: int) -> int:
    """整数量清洗（ADR-719）：只认真 int / 整数值 float，钳 [low, high]。

    bool / 字符串数字 / 非整数 float / 容器一律回 default——计数、
    段号、尺寸类参数不认 "5"、True、3.7 这类冒充（与 clean_text_id
    的 _integral 口径一致）；巨数钳到 high 不溢出 Qt int。
    ADR-723：界限毒化回 0 并交换有序，default 毒化（非整数
    类型）回 0 不透传；但整数 default 不钳回区间——界外
    哨兵（-1 / -(10**30)）是既有合法语义，保留。
    """
    lo, hi = _clean_bounds(low, high)
    number = _integral(value)
    if number is None:
        clean_default = _integral(default)
        return clean_default if clean_default is not None else 0
    return min(max(number, lo), hi)
