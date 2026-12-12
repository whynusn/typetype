"""ott-script 执行前 API level 门控纯核心（Phase 3b-part19）。

原属 ``integration/ott_script_client.py`` 的
``ScriptSandbox.execute_strict`` 开头的门控段。ADR-724
直达面收口后口径（安全门 fail-closed）：

- ``min_api_level`` 为 None → 无门槛，放行；
- 只认真 int（bool/浮点截断/数字字符串不冒充，与
  federation.declared_script_api_level 的提取口径一致），
  负数或非 int → 跳过（``"invalid"``）；
- 高于客户端 level → 跳过（``"too_high"``）；
- ``client_level`` 本身毒化（NaN 比较恒假曾整门放行、
  字符串裸崩）→ ``"invalid"`` 跳过，不放行。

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
    表示门槛值或客户端 level 形状非法。两者在调用方均为
    “跳过执行、返回空列表”，仅日志文案不同。
    """
    if min_api_level is None:
        return None
    if (
        isinstance(client_level, bool)
        or not isinstance(client_level, int)
        or client_level < 0
    ):
        return "invalid"
    if (
        isinstance(min_api_level, bool)
        or not isinstance(min_api_level, int)
        or min_api_level < 0
    ):
        return "invalid"
    if min_api_level > client_level:
        return "too_high"
    return None


__all__ = ["classify_script_api_level"]
