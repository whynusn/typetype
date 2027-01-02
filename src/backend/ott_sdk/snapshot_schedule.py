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


_MAX_TIMESTAMP = 253402300799.0
_MAX_INTERVAL_SECONDS = 366 * 86400
_MAX_IDENTITY_CHARS = 4096


def _finite_ts(value: object) -> float:
    """时间戳取有限值：非数值/非有限/超大 int 一律 0.0（ADR-660）。

    ADR-724：负数/超界（9999 年外）同样按缺失计，inf 时间戳
    不再让目录永不到期、负时间戳不再伪造“早已到期”。
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    try:
        result = float(value)
    except OverflowError:
        return 0.0
    if not math.isfinite(result) or not 0.0 <= result <= _MAX_TIMESTAMP:
        return 0.0
    return result


def _clean_interval(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        return 0
    return min(max(value, 0), _MAX_INTERVAL_SECONDS)


def _clean_identity(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    if len(value) > _MAX_IDENTITY_CHARS or "\x00" in value:
        return ""
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        return ""
    return value


def _dict_items(value: object, cap: int = 1_000_000) -> list[dict]:
    if isinstance(value, (str, bytes, dict)) or value is None:
        return []
    result: list[dict] = []
    try:
        iterator = iter(value)  # type: ignore[arg-type]
    except TypeError:
        return []
    for item in iterator:
        if len(result) >= cap:
            break
        if isinstance(item, dict):
            result.append(item)
    return result


def _identity_set(value: object, cap: int = 100_000) -> set[str]:
    if isinstance(value, (str, bytes, dict)) or value is None:
        return set()
    result: set[str] = set()
    try:
        iterator = iter(value)  # type: ignore[arg-type]
    except TypeError:
        return set()
    for item in iterator:
        if len(result) >= cap:
            break
        clean = _clean_identity(item)
        if clean:
            result.add(clean)
    return result


def _last_checked_at(snaps: list[dict], status: dict) -> float:
    """上次检查时间：状态存储数值优先，否则快照时间最大值。

    ADR-660：状态/快照里的 NaN 时间戳会让 ``checked + interval
    <= now`` 恒假、目录永不到期刷新；非有限一律按缺失（0.0）计。
    """
    if not isinstance(status, dict):
        status = {}
    checked = status.get("last_checked_at")
    if isinstance(checked, (int, float)) and not isinstance(checked, bool):
        result = _finite_ts(checked)
        if result:
            return result
        if checked == 0:
            return 0.0
    return max(
        (
            _finite_ts(s.get("last_checked_at")) or _finite_ts(s.get("captured_at"))
            for s in _dict_items(snaps)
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
    """后台 revalidate 是否该物化该源（纯决策）。

    ADR-724：容器冒充 snaps/status、字符串/bool/巨数 interval、
    NaN now 均不裸崩不绕守卫——毒化 now 视为到期（宁可刷新，
    不让 NaN 把目录钉死），interval 只认真 int 并钳一年。
    """
    clean_snaps = _dict_items(snaps)
    if not clean_snaps:
        return True
    if isinstance(status, dict) and status.get("state") == "failed":
        return True
    if policy_mode == MODE_ON_DEMAND:
        return False
    checked = _last_checked_at(clean_snaps, status)
    if policy_mode == MODE_INTERVAL:
        interval = _clean_interval(policy_interval_seconds)
    elif policy_mode == MODE_STATIC:
        interval = _clean_interval(static_recheck_seconds)
    else:  # pragma: no cover - 调用方 RefreshPolicy 已归一化非法模式
        return False
    clean_now = _finite_ts(now)
    if clean_now == 0.0 and now != 0:
        return True
    return checked + interval <= clean_now


def dropped_source_authorities(
    snapshots_by_authority: dict[str, list[dict]],
    current_authorities: set[str] | list[str],
    live_repo_urls: set[str],
) -> set[str]:
    """返回应清理快照的掉线源 authority 集（纯决策）。

    ADR-724：删除面 fail-safe——authority/url 只认有界 str，
    current/live 集合 str 不逐字冒充，形状非法一律不删。
    """
    if not isinstance(snapshots_by_authority, dict):
        return set()
    current = _identity_set(current_authorities)
    live = {url.rstrip("/") for url in _identity_set(live_repo_urls)}
    doomed: set[str] = set()
    for raw_authority, snaps in list(snapshots_by_authority.items())[:100_000]:
        authority = _clean_identity(raw_authority)
        if not authority or authority in current:
            continue
        clean_snaps = _dict_items(snaps)
        if not clean_snaps:
            continue
        repo_url = _clean_identity(clean_snaps[0].get("_repo_url")).rstrip("/")
        if repo_url and repo_url in live:
            doomed.add(authority)
    return doomed
