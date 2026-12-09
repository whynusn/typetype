"""OTT 快照调度纯核心（Phase 3b-part26）。

仅标准库的纯决策：无 Qt、无网络、无磁盘 IO、无应用配置、
无日志。调用方（``application/services/snapshot_catalog_service.py``）
只剩联邦物化、快照读写、状态存储读写与策略解析薄壳，语义与
原实现一致。

覆盖原实现中“后台 revalidate 门控 + 掉线源清理”这一调度路径
的全部纯部分：

- ``is_catalog_due``：后台 revalidate 是否该物化该源（原
  ``SnapshotCatalogService._is_due`` 的纯段，策略解析与状态
  存储读仍在调用方，入参已归一化为策略模式/间隔与状态快照）：
  无快照 → 到期；上次状态为 failed → 到期（即使 on_demand
  也重试）；on_demand → 不到期（仅手动刷新）；interval →
  上次检查 + interval_seconds 到期；static → 上次检查 +
  调用方传入的静态复查间隔（``ott.cache_ttl_seconds``）到期；
  未知模式 → 不到期（调用方 ``RefreshPolicy`` 已归一化非法
  模式为 on_demand，本分支仅作防御，与原 else 分支一致）。
  上次检查时间口径与原实现逐行一致：状态存储的
  ``last_checked_at`` 为数值时取之，否则取全部快照
  ``last_checked_at`` / ``captured_at`` 的最大值（缺失按 0.0）；
  间隔钳制为 ``max(0, interval)``，到期条件为
  ``checked + interval <= now``（恰到期即到期）。
- ``dropped_source_authorities``：上游已移除源的快照清理集
  （原 ``SnapshotCatalogService._purge_dropped_sources`` 的纯
  段，实际删快照与删状态仍在调用方）：authority 非空、当前
  上游 authority 集之外、且其首条快照的 ``_repo_url``
  （去尾斜杠后）仍属于本次解析出的存活订阅 url 集时，判定
  为掉线源；manifest 拉取失败导致某订阅本次一个源都没解析
  出时，该订阅的 url 不在存活集内，故不误删其快照（原实现
  的“只在订阅确实解析出了其他源时判定”口径）。

不在本模块内：联邦物化、快照读写、prune、源状态记录、
刷新策略解析（用户覆盖 > 声明 > 推断）与静态复查间隔的
配置读取（调用方按 ``ott.cache_ttl_seconds`` 传入，缺省
3600 由调用方 ``_static_recheck_seconds`` 兜底）。
"""

from __future__ import annotations

import math

MODE_STATIC = "static"
MODE_INTERVAL = "interval"
MODE_ON_DEMAND = "on_demand"


def _finite_ts(value: object) -> float:
    """时间戳取有限值：非数值/非有限/超大 int 一律 0.0（ADR-660）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    try:
        result = float(value)
    except OverflowError:
        return 0.0
    return result if math.isfinite(result) else 0.0


def _last_checked_at(snaps: list[dict], status: dict) -> float:
    """上次检查时间：状态存储数值优先，否则快照时间最大值。

    ADR-660：状态/快照里的 NaN 时间戳会让 ``checked + interval
    <= now`` 恒假、目录永不到期刷新；非有限一律按缺失（0.0）计。
    """
    checked = status.get("last_checked_at")
    if isinstance(checked, (int, float)) and not isinstance(checked, bool):
        result = _finite_ts(checked)
        if result:
            return result
        if checked == 0:
            return 0.0
    return max(
        (
            _finite_ts(s.get("last_checked_at") or s.get("captured_at") or 0.0)
            for s in snaps
        ),
        default=0.0,
    )


def is_catalog_due(
    snaps: list[dict],
    status: dict,
    policy_mode: str,
    policy_interval_seconds: int,
    static_recheck_seconds: int,
    now: float,
) -> bool:
    """后台 revalidate 是否该物化该源（纯决策）。"""
    if not snaps:
        return True
    if status.get("state") == "failed":
        return True
    if policy_mode == MODE_ON_DEMAND:
        return False
    checked = _last_checked_at(snaps, status)
    if policy_mode == MODE_INTERVAL:
        interval = policy_interval_seconds
    elif policy_mode == MODE_STATIC:
        interval = static_recheck_seconds
    else:  # pragma: no cover - 调用方 RefreshPolicy 已归一化非法模式
        return False
    return checked + max(0, interval) <= now


def dropped_source_authorities(
    snapshots_by_authority: dict[str, list[dict]],
    current_authorities: set[str] | list[str],
    live_repo_urls: set[str],
) -> set[str]:
    """返回应清理快照的掉线源 authority 集（纯决策）。"""
    current = set(current_authorities)
    doomed: set[str] = set()
    for authority, snaps in snapshots_by_authority.items():
        if not authority or authority in current:
            continue
        if not snaps:
            continue
        repo_url = str(snaps[0].get("_repo_url") or "").rstrip("/")
        if repo_url and repo_url in live_repo_urls:
            doomed.add(authority)
    return doomed
