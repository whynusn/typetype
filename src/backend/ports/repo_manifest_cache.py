"""订阅 manifest 缓存端口（ADR-488，治 Presentation 直持 Integration 缓存类）。

RegistryAdapter 不再直接持有 RepoManifestCache（integration），
订阅删除时的缓存清理与启用/禁用时的 manifest 强制刷新收敛到本端口，
调用方只调协议方法。
实现类：integration.ott_repo_manifest.RepoManifestCache
（与本协议同名、不同模块；结构化类型，不必继承本协议）。

方法集 = 适配器实际使用的 2 个成员（ADR-482/483/484/485/486/487 同款口径）：
- clear_cache / refresh_manifest。
get_manifest / load_local_manifest 是联邦内部的拉取路径，不在适配器
路径上，仍由 integration 类自身提供。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..config.runtime_config import SourceRepoEntry


class RepoManifestCache(Protocol):
    """订阅 manifest 缓存协议（RegistryAdapter 视角：清理 + 强制刷新）。"""

    def clear_cache(self, url: str | None = None, pinned_ref: str = "") -> None:
        """清除缓存。url 为 None 全部清除，否则只清除指定 repo。

        钉扎订阅的缓存键按钉扎后地址派生：传 pinned_ref 时连同钉扎槽
        一并清除（删除订阅时 adapter 负责传入当前钉扎值）。
        """
        ...

    def refresh_manifest(self, repo: SourceRepoEntry) -> dict | None:
        """强制刷新 manifest（忽略缓存）。"""
        ...
