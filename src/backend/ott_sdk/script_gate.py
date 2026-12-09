"""ott-script 执行前 API level 门控纯核心（Phase 3b-part19）。

原属 ``integration/ott_script_client.py`` 的
``ScriptSandbox.execute_strict`` 开头的门控段，原样迁移，
判定逻辑、容错口径与返回形状零改动：

- ``min_api_level`` 为 None → 无门槛，放行；
- ``int(min_api_level)`` 高于客户端 level → 跳过（``"too_high"``）；
- ``int()`` 抛 ``TypeError`` / ``ValueError`` → 跳过（``"invalid"``）。

纯核心不写日志：两种跳过原因以返回值区分，调用方按原
文案记日志，日志口径不变。

不含子进程执行、凭据注入、下载与缓存：沙箱临时脚本落盘、
凭据 pipe 注入、stdout JSON 解析与退出码判定仍在调用方。
"""

from __future__ import annotations

from typing import Any


def classify_script_api_level(min_api_level: Any, client_level: int) -> str | None:
    """判定脚本 API level 门控：放行返回 None，否则返回跳过原因。

    ``"too_high"`` 表示声明门槛高于客户端能力；``"invalid"``
    表示门槛值无法转为整数。两者在调用方均为“跳过执行、
    返回空列表”，仅日志文案不同。
    """
    if min_api_level is None:
        return None
    try:
        required = int(min_api_level)
    except (TypeError, ValueError, OverflowError):
        return "invalid"
    if required > client_level:
        return "too_high"
    return None


__all__ = ["classify_script_api_level"]
