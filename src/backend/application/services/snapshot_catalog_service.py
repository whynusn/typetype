"""动态源快照目录编排层。

- 联邦物化 → 逐条写快照 → prune → 返回带 freshness 的摘要列表
- load_entry：快照命中直接返回（不重新执行规则/脚本），miss 兜底 federation
- 调度：scheduled_tick 只刷新 interval 模式到期源（on_demand 仅手动）
- 用户 per-source 覆盖（config.source_refresh_overrides）> 推断
- captured_at 语义（2026-08-14 修正）：表示「最近一次内容变化」；
  last_checked_at 表示「最近一次检查成功」。内容未变只推进后者。
- 缓存收敛（ADR-016 B1）：条目只在快照层持久化；联邦层无状态抓取。
  "何时该抓"只在本层判定（``_is_due``）：
    * 无快照 / 上次失败 → 抓
    * on_demand → 只在手动刷新时抓（进入文库不换新随机源）
    * interval → 上次检查 + interval 到期
    * static → 上次检查 + ``ott.cache_ttl_seconds`` 到期（后台复查上游变化）
- 联邦依赖只走 ports/federation_provider.py 协议（ADR-486）：服务构造
  持 OttFederationProvider 协议（materialize / get_entry /
  list_authorities / taken_down_authorities / authority_repo_urls /
  authorities_of_repo），联邦实现类由 container.py 装配（配置层，不改）。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from ...utils.inflight import InflightKeys
from ...utils.safe_numbers import (
    clamp_integral,
    is_finite_number,
    is_valid_identity_text,
)
from ...ott_sdk.refresh_policy import (
    RefreshPolicy,
    infer_policy,
    source_type_of,
)
from ...ott_sdk.snapshot import (
    decorate_snapshot,
    is_snapshot_visible,
    relative_time,
    unsubscribed_authorities,
)
from ...ott_sdk.snapshot_materialize import (
    content_fingerprint,
    next_captured_at,
    snapshot_unchanged,
)
from ...ott_sdk.snapshot_schedule import (
    dropped_source_authorities,
    is_catalog_due,
)

if TYPE_CHECKING:
    from ...config.runtime_config import RuntimeConfig
    from ...ports.async_executor import AsyncExecutor
    from ...ports.entry_snapshot_store import EntrySnapshotStore
    from ...ports.federation_provider import OttFederationProvider
    from ...ports.source_status_store import SourceStatusStore


# ADR-719：authority/entry_id/repo_id 是身份（整串拒绝不截断，
# 界限与开源文库 adapter ADR-716 同口径），url 同 URL 界限；
# now 只认有限数值时间戳，force 只认真 bool——毒化入参不派发
# federation/store、不驻留 last_refresh 状态。
_MAX_ID_CHARS = 512
_MAX_URL_CHARS = 4096
_MAX_TIMESTAMP = 253402300799.0  # 9999-12-31


def _clean_now(now: object) -> float:
    if now is None or not is_finite_number(now):
        return time.time()
    return min(max(float(now), 0.0), _MAX_TIMESTAMP)  # type: ignore[arg-type]


# 兼容别名：物化指纹实现已抽至 ott_sdk.snapshot_materialize
# （Phase 3b-part25）；本模块只剩联邦物化与快照读写编排。
_content_fingerprint = content_fingerprint


class SnapshotCatalogService:
    def __init__(
        self,
        federation: "OttFederationProvider",
        store: EntrySnapshotStore,
        runtime_config: "RuntimeConfig | None",
        async_executor: "AsyncExecutor | None" = None,
        max_per_source: int = 5,
        status_store: "SourceStatusStore | None" = None,
    ) -> None:
        self._federation = federation
        self._store = store
        self._runtime_config = runtime_config
        self._async_executor = async_executor
        self._max_per_source = clamp_integral(max_per_source, 1, 1000, 5)
        self._status_store = status_store
        # 最近一次物化的成功/失败 authority（federation 统计透传；供上层
        # 区分「刷新真的成功」与「失败回退缓存快照」）
        # ADR-675：调度刷新在途去重（tick 60s < 单次刷新预算
        # 120s，到期判定在成功前不变，无去重会同源排队多份）
        self._scheduled_inflight = InflightKeys()
        self._last_refresh_ok: list[str] = []
        self._last_refresh_failed: list[str] = []

    @property
    def last_refresh_ok(self) -> list[str]:
        return list(self._last_refresh_ok)

    @property
    def last_refresh_failed(self) -> list[str]:
        return list(self._last_refresh_failed)

    # ------------------------------------------------------------------
    # 策略解析（用户覆盖 > 推断）
    # ------------------------------------------------------------------

    def _policy_for(self, entry: dict) -> RefreshPolicy:
        authority = entry.get("_authority", "")
        if self._runtime_config is not None:
            override = self._runtime_config.get_source_refresh_override(authority)
            if isinstance(override, dict):
                return RefreshPolicy.from_dict(override)
        declared = entry.get("_refresh_policy")
        if isinstance(declared, dict) and declared.get("mode"):
            return RefreshPolicy.from_dict(declared)
        return infer_policy(source_type_of(entry))

    # ------------------------------------------------------------------
    # 列表 / 载入
    # ------------------------------------------------------------------

    def list_cached(self) -> list[dict]:
        """只读已落盘快照列表（零网络），供进入开源文库渲染。

        不触发任何物化/刷新；进入 tab 先展示已存快照，后台由
        RefreshScheduler / 手动刷新换新，避免每次进入都白屏等网络。

        生命周期过滤（2026-10-18 review）：视图 = 快照 ∩ 当前订阅状态——
        已禁用订阅的快照隐藏（保留，重新启用即恢复）；屏蔽清单命中的条目
        隐藏；已不在配置中的订阅留下的孤儿快照直接清理。
        """
        now = time.time()
        snaps = self._store.list_all()
        self._purge_unsubscribed(snaps)
        return [self._decorate(snap, now) for snap in snaps if self._is_visible(snap)]

    # ------------------------------------------------------------------
    # 订阅生命周期过滤
    # ------------------------------------------------------------------

    def _repo_states(self) -> dict[str, tuple[bool, str]] | None:
        """配置中的订阅 url → (enabled, trust_state)；无配置时 None（不过滤）。"""
        if self._runtime_config is None:
            return None
        repos = getattr(
            getattr(self._runtime_config, "source_repos", None), "repos", None
        )
        if not isinstance(repos, list):
            return None
        return {
            r.url.rstrip("/"): (bool(r.enabled), str(getattr(r, "trust_state", "")))
            for r in repos
            if r.url
        }

    def _blocked_hashes(self) -> set[str]:
        raw = getattr(self._runtime_config, "blocked_content_hashes", None)
        if not isinstance(raw, list):
            return set()
        return {h for h in raw if isinstance(h, str) and h}

    def _is_visible(self, snap: dict) -> bool:
        # 薄壳：可见性纯决策见 ott_sdk.snapshot.is_snapshot_visible
        # （屏蔽清单 / 订阅禁用 / L3 脚本源仅 verified 可见 /
        # D6 taken-down 隐藏但保留）。
        return is_snapshot_visible(
            snap,
            self._blocked_hashes(),
            self._repo_states(),
            self._taken_down_authorities(),
        )

    def _taken_down_authorities(self) -> set[str]:
        """联邦层当前标记 taken-down 的源 authority 集。

        联邦替身（测试）未实现该方法时返回空集（不过滤），与旧
        _FakeFederation 契约兼容。
        """
        getter = getattr(self._federation, "taken_down_authorities", None)
        if not callable(getter):
            return set()
        return set(getter() or set())

    def _purge_unsubscribed(self, snaps: list[dict]) -> None:
        """清理已不在配置中的订阅留下的快照（删订阅时漏清 / 旧版本残留）。"""
        states = self._repo_states()
        if states is None:
            return
        doomed = unsubscribed_authorities(snaps, states)
        for authority in doomed - {""}:
            self._store.clear_authority(authority)
        if doomed:
            snaps[:] = [s for s in snaps if s.get("_authority") not in doomed]

    def list_source_statuses(self) -> dict[str, dict]:
        """返回 per-authority 健康状态（零网络；未配置 store 时为空）。"""
        if self._status_store is None:
            return {}
        result = self._status_store.list_all()
        return result if isinstance(result, dict) else {}

    def flush_pending_status(self) -> bool:
        """退出前重试暂存的源状态落盘（ADR-685）。"""
        if self._status_store is None:
            return True
        flush = getattr(self._status_store, "flush_pending", None)
        return True if flush is None else flush() is not False

    def _record_source_ok(
        self, authority: str, entries: list[dict], now: float
    ) -> None:
        if self._status_store is None:
            return
        first = next((e for e in entries if isinstance(e, dict)), {})
        policy_entry = dict(first)
        policy_entry["_authority"] = authority
        policy = self._policy_for(policy_entry)
        self._status_store.update(
            authority,
            state="ok",
            checked_at=now,
            source_label=str(first.get("_source_label", first.get("source_label", ""))),
            source_type=str(first.get("_source_type", "")),
            repo_id=str(first.get("_repo_id", "")),
            repo_name=str(first.get("_repo_name", "")),
            repo_url=str(first.get("_repo_url", "")),
            refresh_policy=policy.to_dict(),
        )

    def _record_source_failed(
        self, authority: str, now: float, message: str = "网络不可达或源不可用"
    ) -> None:
        if self._status_store is None:
            return
        self._status_store.update(
            authority,
            state="failed",
            message=message,
            checked_at=now,
        )

    def refresh_and_list_all(
        self, force: bool = False, now: float | None = None
    ) -> list[dict]:
        """物化到期源 → 落盘 → 返回**当前全部已存快照**（视图 = 存储）。

        force=True（手动总刷新）：全部源重新物化。
        force=False（进入文库的后台 revalidate）：只物化 ``_is_due`` 的源。

        部分源失败不使视图收缩：失败源保留旧快照，仍可载入。
        内容未变的快照保留原 captured_at，只推进 last_checked_at（不虚刷）。
        """
        # ADR-719：force="false" 不冒充手动总刷新。
        force = force is True
        now = _clean_now(now)
        authorities = self._federation.list_authorities()
        self._purge_dropped_sources(authorities)
        if not force:
            snapshots = self._snapshots_by_authority()
            authorities = [a for a in authorities if self._is_due(a, snapshots, now)]
        ok: list[str] = []
        failed: list[str] = []
        for authority in authorities:
            if self._materialize_authority(authority, now):
                ok.append(authority)
            else:
                failed.append(authority)
        self._last_refresh_ok, self._last_refresh_failed = ok, failed
        return self.list_cached()

    def _purge_dropped_sources(self, authorities: list[str]) -> None:
        """清理上游 manifest 已移除的源的快照。

        只在该订阅本次确实解析出了其他源时判定（manifest 拉取失败时订阅下
        一个源都没有，不能据此误删）。D6：taken-down 的源不算掉线——其快照
        本地保留备审计，只在视图隐藏，不清理。
        """
        current = set(authorities) | self._taken_down_authorities()
        live_repo_urls = {
            str(u).rstrip("/")
            for u in self._federation.authority_repo_urls().values()
            if u
        }
        # 薄壳：掉线源判定纯决策见 ott_sdk.snapshot_schedule
        # （Phase 3b-part26）；本方法只剩删快照与删状态的执行。
        for authority in dropped_source_authorities(
            self._snapshots_by_authority(), current, live_repo_urls
        ):
            self._store.clear_authority(authority)
            if self._status_store is not None:
                self._status_store.remove(authority)

    def _snapshots_by_authority(self) -> dict[str, list[dict]]:
        grouped: dict[str, list[dict]] = {}
        for snap in self._store.list_all():
            grouped.setdefault(str(snap.get("_authority", "")), []).append(snap)
        return grouped

    def _is_due(
        self, authority: str, snapshots: dict[str, list[dict]], now: float
    ) -> bool:
        """后台 revalidate 是否该物化该源（策略判定的唯一位置）。

        薄壳：到期纯决策见 ott_sdk.snapshot_schedule.is_catalog_due
        （Phase 3b-part26）；本方法只剩状态存储读与策略解析。
        """
        snaps = snapshots.get(authority) or []
        if not snaps:
            return True
        status = (
            self._status_store.get(authority) if self._status_store is not None else {}
        )
        policy_entry = dict(snaps[0])
        policy_entry["_authority"] = authority
        policy = self._policy_for(policy_entry)
        return is_catalog_due(
            snaps,
            status,
            policy.mode,
            policy.interval_seconds,
            self._static_recheck_seconds(),
            now,
        )

    def _static_recheck_seconds(self) -> int:
        if self._runtime_config is None:
            return 3600
        return int(getattr(self._runtime_config.ott, "cache_ttl_seconds", 3600))

    def _materialize_authority(self, authority: str, now: float) -> bool:
        """物化单源并落盘；返回是否成功。失败保留旧快照并记失败状态。"""
        entries = self._federation.materialize(authority)
        if entries is None:
            message = (
                "网络不可达或源不可用"
                if authority in self._federation.list_authorities()
                else "该源已不在启用的订阅中（订阅已禁用、未信任或上游已移除）"
            )
            self._record_source_failed(authority, now, message)
            return False
        live_ids: set[str] = set()
        save_failed = False
        for e in entries:
            if not isinstance(e, dict):
                continue
            e.setdefault("_authority", authority)
            entry_id = str(e.get("entry_id", ""))
            if entry_id:
                live_ids.add(entry_id)
            policy = self._policy_for(e)
            fingerprint = _content_fingerprint(e)
            existing = self._store.get(authority, entry_id)
            captured_at = self._next_captured_at(
                e, authority, existing, fingerprint, now
            )
            saved = self._store.save(
                e,
                captured_at=captured_at,
                policy=policy,
                fingerprint=fingerprint,
                last_checked_at=now,
            )
            # ADR-685：显式 False 才算落盘失败（旧替身回 None
            # 按成功，与 ADR-683 用例同口径）；无 entry_id 的
            # 条目本就不落盘，不计失败
            if saved is False and entry_id:
                save_failed = True
        if save_failed:
            # 不 prune（旧快照是此时唯一可打的内容）、不记 ok；
            # 记 failed 使下轮 revalidate 必重试物化
            self._record_source_failed(
                authority,
                now,
                "本地保存失败（磁盘空间不足或目录不可写），当前显示的是缓存快照",
            )
            return False
        self._store.prune_stale(authority, live_ids, self._max_per_source)
        self._record_source_ok(authority, entries, now)
        return True

    def _next_captured_at(
        self,
        entry: dict,
        authority: str,
        existing: dict | None,
        fingerprint: str,
        now: float,
    ) -> float:
        """计算本次物化的 captured_at：内容真正变化才推进时间。

        内容与归属元数据都未变 → 保留旧 captured_at；仅归属元数据变化
        （旧快照补 _repo_*/_source_* 字段）→ 同样保留；内容指纹变化或
        全新条目 → now。
        """
        # 薄壳：captured_at 推进判定见
        # ott_sdk.snapshot_materialize.next_captured_at（Phase 3b-part25）。
        return next_captured_at(entry, existing, fingerprint, now)

    def _snapshot_unchanged(
        self, entry: dict, authority: str, existing: dict | None = None
    ) -> bool:
        """非 force 物化时的「内容未变」判定（快照指纹 + 归属元数据比对）。

        现有快照缺指纹（旧版本落盘）→ 视为已变（本次 save 补写指纹，一次性）；
        指纹相同 → 内容未变。但归属元数据（_repo_id/_repo_name/_repo_url/
        _repo_max_entries，federation 按 manifest 注入）缺失或变化时仍视为已变
        （2026-08-15：旧构建物化的快照缺 _repo_id，若只比指纹会被永远跳过，
        前端只能按 authority 回退分组，同一订阅源的条目被拆成多个假源组；
        manifest 调整 max_entries 后同样需要补写，否则卡片上限展示不更新）。
        """
        if existing is None:
            # 调用方补读分支保留：existing 未传入时从存储取旧快照。
            existing = self._store.get(authority, str(entry.get("entry_id", "")))
        # 薄壳：纯判定见 ott_sdk.snapshot_materialize.snapshot_unchanged
        # （Phase 3b-part25）。
        return snapshot_unchanged(entry, existing)

    def load_entry(self, authority: str, entry_id: str) -> dict | None:
        """快照命中且含正文直接返回（不重抽）；否则 federation.get_entry 兜底。

        instance 源的列表物化是摘要（normalize_summary，无 content 字段），
        快照只有预览；选中载入必须拉全文（静态端点按条目文件缓存，重复点击
        不重复打网络）。rule/script/bridge 快照含 content，快照命中零重抽。
        """
        if not is_valid_identity_text(
            authority, _MAX_ID_CHARS
        ) or not is_valid_identity_text(entry_id, _MAX_ID_CHARS):
            return None
        snap = self._store.get(authority, entry_id)
        if snap is not None and not self._is_visible(snap):
            return None  # 已屏蔽 / 订阅已禁用：不可载入
        if snap is not None and snap.get("content"):
            return snap
        return self._federation.get_entry(authority, entry_id)

    def refresh_source(self, authority: str, now: float | None = None) -> None:
        """单源强制刷新（手动；随机源换新）：只物化该 authority 并落盘。"""
        if not is_valid_identity_text(authority, _MAX_ID_CHARS):
            return
        now = _clean_now(now)
        if self._materialize_authority(authority, now):
            self._last_refresh_ok, self._last_refresh_failed = [authority], []
        else:
            self._last_refresh_ok, self._last_refresh_failed = [], [authority]

    def refresh_repo(self, repo_id: str, now: float | None = None) -> list[dict]:
        """订阅源（repo）级强制刷新：只重新物化该 repo 下的全部 authority。

        组头刷新按订阅源粒度；其他 repo 零调用。
        返回当前全部已存快照（视图 = 存储）。
        """
        if not is_valid_identity_text(repo_id, _MAX_ID_CHARS):
            return self.list_cached()
        now = _clean_now(now)
        ok: list[str] = []
        failed: list[str] = []
        for authority in self._federation.authorities_of_repo(repo_id):
            self.refresh_source(authority, now=now)
            ok += self._last_refresh_ok
            failed += self._last_refresh_failed
        self._last_refresh_ok, self._last_refresh_failed = ok, failed
        return self.list_cached()

    def refresh_repo_url(self, url: str, now: float | None = None) -> list[dict]:
        """按订阅 url 物化（添加 / 重新启用 / 确认信任后立即出现条目）。"""
        if not is_valid_identity_text(url, _MAX_URL_CHARS):
            return self.list_cached()
        url = url.rstrip("/")
        now = _clean_now(now)
        ok: list[str] = []
        failed: list[str] = []
        for authority, repo_url in self._federation.authority_repo_urls().items():
            if str(repo_url).rstrip("/") != url:
                continue
            (ok if self._materialize_authority(authority, now) else failed).append(
                authority
            )
        self._last_refresh_ok, self._last_refresh_failed = ok, failed
        return self.list_cached()

    def remove_repo(self, repo_id: str, repo_url: str = "") -> None:
        """删除订阅时清理该 repo 下全部 authority 的快照残留。

        以快照自身的归属字段为准（_repo_id / _repo_url），不依赖联邦当前
        构建的客户端——后者只含**已启用**订阅，先禁用再删除时会反查为空，
        留下删不掉的僵尸组（2026-10-18 review）。
        """
        # ADR-719：repo_id/repo_url 任一毒化只忽略该路匹配，
        # 不派发 federation、不误删快照。
        clean_repo_id = (
            repo_id if is_valid_identity_text(repo_id, _MAX_ID_CHARS) else ""
        )
        clean_repo_url = (
            repo_url.rstrip("/")
            if is_valid_identity_text(repo_url, _MAX_URL_CHARS)
            else ""
        )
        repo_id, repo_url = clean_repo_id, clean_repo_url
        doomed = (
            set(self._federation.authorities_of_repo(repo_id)) if repo_id else set()
        )
        for authority, snaps in self._snapshots_by_authority().items():
            first = snaps[0]
            if (repo_id and first.get("_repo_id") == repo_id) or (
                repo_url and str(first.get("_repo_url") or "").rstrip("/") == repo_url
            ):
                doomed.add(authority)
        for authority in doomed - {""}:
            self._store.clear_authority(authority)
            if self._status_store is not None:
                self._status_store.remove(authority)

    # ------------------------------------------------------------------
    # 调度
    # ------------------------------------------------------------------

    def scheduled_tick(self, now: float | None = None) -> None:
        """扫描 interval 到期源，后台刷新（async_executor 不可用时同步）。

        按 authority 去重：同源多条到期快照只刷新一次（refresh_source 是
        全源物化，重复调用会对同一源做 N 次全量刷新）。
        """
        now = now if now is not None else time.time()
        now = _clean_now(now)
        due = self._store.due_for_refresh(now)
        for authority in {a for a, _entry_id in due}:
            if not self._scheduled_inflight.try_acquire(authority):
                continue  # 上一轮调度刷新还在途，不重复排队

            def run(a: str = authority) -> None:
                try:
                    self.refresh_source(a, now=now)
                finally:
                    self._scheduled_inflight.release(a)

            if self._async_executor is not None:
                try:
                    self._async_executor.submit(run)
                except Exception:
                    # 提交失败摘除登记，下个 tick 可重试；不穿透 tick
                    self._scheduled_inflight.release(authority)
            else:
                run()

    # ------------------------------------------------------------------
    # freshness 装饰
    # ------------------------------------------------------------------

    @staticmethod
    def _decorate(entry: dict, now: float) -> dict:
        # 薄壳：freshness 装饰纯变换见 ott_sdk.snapshot.decorate_snapshot。
        return decorate_snapshot(entry, now)


def _relative_time(seconds: float) -> str:
    """秒差 → 相对时间文案（UI 展示用，中英双语由 qsTr 在 QML 侧）。

    薄壳转发：纯实现见 ott_sdk.snapshot.relative_time。
    """
    return relative_time(seconds)
