"""动态源刷新策略（兼容 re-export 薄垫片）。

规范位置已迁至 ``ott_sdk.refresh_policy``（ADR-485：RefreshPolicy 为
纯数据类 + 纯函数，无 I/O、无 Qt、无网络，属 ott_sdk 纯核心）。
本模块只转发，旧调用方（测试与集成代码）无需改动；新代码一律从
``ott_sdk.refresh_policy`` 导入。
"""

from __future__ import annotations

from ..ott_sdk.refresh_policy import (
    MODE_INTERVAL,
    MODE_ON_DEMAND,
    MODE_STATIC,
    RefreshPolicy,
    infer_policy,
    source_type_of,
)

__all__ = [
    "MODE_INTERVAL",
    "MODE_ON_DEMAND",
    "MODE_STATIC",
    "RefreshPolicy",
    "infer_policy",
    "source_type_of",
]
