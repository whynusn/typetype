"""Qt 环境变量预检单点（ADR-758）。

启动预检链（ADR-753–757）判定了参数、显示、单实例、
继承状态与资源，唯独 Qt 自己读的环境变量没人判定，
而其中两个实证会咬人：

- ``QT_SCALE_FACTOR`` 越界：实测 ``0`` 与 ``nan`` 启动
  后进程 100% CPU 空转、SIGTERM 都退不掉（只能
  SIGKILL）；``0.01`` 同款空转；``100``/``150``（把
  百分比当倍数是常见手误）能拉起但 QPainter 全线
  失效、界面画不出来；``1e9`` 播种都拖不完。
  ``abc`` 这类解析不了的值 Qt 自己忽略、正常启动。
- ``QT_QUICK_BACKEND`` 未知值：Qt 6 已没有 Qt 5 的
  ``opengl`` 后端，照旧教程设 ``opengl`` 或拼错名字，
  应用播种 114 个文件后 abort（退出 134），报错误导
  到「插件没装对」。Qt 6 合法值只有 ``rhi`` /
  ``software`` / ``openvg`` / ``d3d12``。

同轮探针排除（Qt 自己降级、不预检）：``abc`` 缩放、
``QT_SCREEN_SCALE_FACTORS=0;0``、``QT_FONT_DPI=0/-5``、
失效 ``DBUS_SESSION_BUS_ADDRESS``、未知
``QT_STYLE_OVERRIDE`` 均正常启动。未知
``QT_QPA_PLATFORM`` 维持 ADR-754 放行口径——平台
插件是真扩展点，且 Qt 报错会点名插件；场景图后端
名在 Qt 6 是固定集合，无此顾虑。

口径（main 入口、Qt 导入与播种之前，纯 stdlib）：
越界/未知值从环境里剔除并明说警告后以 Qt 默认值
继续启动，不退出；合法值逐字不动。显式设置
``TYPETYPE_KEEP_QT_ENV=1`` 时整段跳过（自备场景图
后端插件、确需极端缩放的用户自担）。``bootstrap()``
程序化调用不改宿主环境，同 ADR-756/757 口径。
"""

from __future__ import annotations

import math
import os
from collections.abc import MutableMapping

__all__ = ["sanitize_qt_env"]

# 缩放倍数合法区间：实测 0.01 空转、0.1 正常；
# 真实显示缩放最高约 4，10 以上只可能是百分比手误
# （100/150 实测 QPainter 全线失效）。
_MIN_SCALE_FACTOR = 0.1
_MAX_SCALE_FACTOR = 10.0

# Qt 6 场景图后端合法值（QT_QUICK_BACKEND）；
# Qt 5 的 opengl 不在其中，设了即 abort。
_KNOWN_QUICK_BACKENDS = frozenset({"rhi", "software", "openvg", "d3d12"})


def _clean(value: str) -> str:
    """回显清洗：剥控制字符、截断，防终端转义注入。"""
    cleaned = "".join(ch for ch in value if ch.isprintable())
    if len(cleaned) > 80:
        cleaned = cleaned[:80] + "…"
    return cleaned or "(空)"


def _scale_factor_problem(raw: str) -> bool:
    """缩放值是否越界：解析不了的 Qt 自己忽略，放行。"""
    if "_" in raw:  # Python float 认下划线，Qt 不认
        return False
    try:
        value = float(raw)
    except ValueError:
        return False
    return (
        not math.isfinite(value)
        or value < _MIN_SCALE_FACTOR
        or value > _MAX_SCALE_FACTOR
    )


def sanitize_qt_env(
    environ: MutableMapping[str, str] | None = None,
) -> tuple[str, ...]:
    """剔除越界/未知的 Qt 环境变量，返回警告清单。

    只动 ``QT_SCALE_FACTOR`` 与 ``QT_QUICK_BACKEND``
    两处实证咬人的变量；合法值、解析不了的值（Qt
    自己忽略）与无关变量逐字不动。
    """
    env: MutableMapping[str, str] = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_QT_ENV") == "1":
        return ()
    warnings: list[str] = []
    raw_scale = env.get("QT_SCALE_FACTOR")
    if raw_scale is not None and _scale_factor_problem(raw_scale):
        del env["QT_SCALE_FACTOR"]
        warnings.append(
            f"警告: QT_SCALE_FACTOR={_clean(raw_scale)} 不是可用的"
            "缩放倍数（须为 0.1–10 的有限数，如 1.25 表示 125%），"
            "已忽略并按默认缩放启动；确需原样保留可设置 "
            "TYPETYPE_KEEP_QT_ENV=1。\n"
        )
    raw_backend = env.get("QT_QUICK_BACKEND")
    if (
        raw_backend is not None
        and raw_backend.strip()
        and raw_backend.strip().lower() not in _KNOWN_QUICK_BACKENDS
    ):
        del env["QT_QUICK_BACKEND"]
        warnings.append(
            f"警告: QT_QUICK_BACKEND={_clean(raw_backend)} 不是 Qt 6 "
            "认识的渲染后端（rhi/software/openvg/d3d12），已忽略并按"
            "默认后端启动；确需原样保留可设置 "
            "TYPETYPE_KEEP_QT_ENV=1。\n"
        )
    return tuple(warnings)
