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


def finite_int(value: Any, default: int = 0) -> int:
    """外部值转有限 int：非法 / 非有限回 default，不抛异常。"""
    if value is None or value == "":
        return default
    if isinstance(value, float) and not math.isfinite(value):
        return default
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def finite_float(value: Any, default: float = 0.0) -> float:
    """外部值转有限 float：非法 / 非有限回 default，不抛异常。"""
    if value is None or value == "":
        return default
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return result if math.isfinite(result) else default


def clamp_finite_int(value: Any, low: int, high: int, default: int) -> int:
    """外部值钳制到 [low, high]：±inf 贴最近边界，NaN/非法回 default。

    与 ``min(high, max(low, value))`` 的旧钳制口径一致地保留有限值
    与无穷的贴边行为，只把 NaN（比较恒假、旧钳制结果随参数顺序
    漂移）与非法类型收敛到 default。
    """
    if isinstance(value, float):
        if math.isnan(value):
            return default
        if math.isinf(value):
            return high if value > 0 else low
    return min(high, max(low, finite_int(value, default)))


def clamp_count(value: Any) -> int:
    """外部计数钳制到 [0, MAX_SAFE_COUNT]：非法/非有限/负数回 0。

    ADR-681：只有下限的钳制挡不住 10**400 这类合法 JSON 整数——
    落盘后聚合 float() 转换 OverflowError 崩溃且永不自愈。
    """
    return min(max(finite_int(value or 0, 0), 0), MAX_SAFE_COUNT)


def clamp_metric(value: Any) -> float:
    """外部指标钳制到 [-MAX_SAFE_METRIC, MAX_SAFE_METRIC]。

    非有限/非法回 0.0；负值保留（ADR-379 显示侧兜底口径），
    只封顶绝对值，防 1e308 求和溢出 inf 毒化聚合。
    """
    return min(max(finite_float(value or 0, 0.0), -MAX_SAFE_METRIC), MAX_SAFE_METRIC)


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


def clean_identity_text(value: Any, max_len: int) -> str:
    """身份字符串清洗（ADR-716）：非 str / 空 / 超长整串拒绝回空串。

    URL / authority / repo_id / group key 等身份不截断——截断即
    冒充另一身份（与 clean_text_id 同口径）；空串 = 无身份，
    调用方据此拒绝动作。strip 等规整由调用方在清洗前做。
    """
    if not isinstance(value, str) or not value or len(value) > max_len:
        return ""
    return value


def clean_bounded_text(value: Any, max_len: int) -> str:
    """有界展示文本清洗（ADR-715）：非 str 回空串，超长截断。

    只用于标题等展示文本；版本/身份类字符串不得用截断清洗
    （截断即冒充），调用方应整串拒绝。
    """
    if not isinstance(value, str):
        return ""
    return value[:max_len]


def is_valid_identity_text(value: Any, max_len: int) -> bool:
    """身份字符串是否可直达（ADR-719）：真 str、非空、无 NUL、不超长。

    gateway/usecase 程序化直达面与 adapter 层（ADR-718）同口径：
    身份整串拒绝不截断，容器 str() 不冒充身份。
    """
    return (
        isinstance(value, str)
        and bool(value)
        and "\x00" not in value
        and clean_identity_text(value, max_len) == value
    )


def clamp_integral(value: Any, low: int, high: int, default: int) -> int:
    """整数量清洗（ADR-719）：只认真 int / 整数值 float，钳 [low, high]。

    bool / 字符串数字 / 非整数 float / 容器一律回 default——计数、
    段号、尺寸类参数不认 "5"、True、3.7 这类冒充（与 clean_text_id
    的 _integral 口径一致）；巨数钳到 high 不溢出 Qt int。
    """
    number = _integral(value)
    if number is None:
        return default
    return min(max(number, low), high)
