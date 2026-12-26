"""定时刷新接收端端口（ADR-491）。

``RefreshScheduler``（integration）只调用接收端一个方法
``scheduled_tick``，不再以 ``TYPE_CHECKING`` 导入 application 层的
``SnapshotCatalogService`` 具体类：调度器依赖本协议，服务实现它，
装配仍在 ``config/container.py`` 组合根完成（结构化类型，调用点不动）。
"""

from __future__ import annotations

from typing import Protocol


class ScheduledRefreshSink(Protocol):
    """接受定时刷新 tick 的接收端。"""

    def scheduled_tick(self, now: float | None = None) -> None: ...
