"""注册表索引抓取端口（ADR-488，治 Presentation 直持 Integration 抓取类）。

RegistryAdapter 不再直接持有 OttCachedFetcher（integration），
发现页注册表索引的缓存抓取收敛到本端口，调用方只调协议方法。
实现类：integration.ott_cached_fetcher.OttCachedFetcher
（结构化类型，不必继承本协议；适配器视角只用 fetch_json_with_cache
一个方法——fetch_text_with_cache 与 read/write_cache 是联邦与脚本
客户端的路径，不在本端口）。
"""

from __future__ import annotations

from typing import Protocol


class RegistryFetcher(Protocol):
    """注册表索引抓取协议（RegistryAdapter 视角：带缓存的 JSON 抓取）。"""

    def fetch_json_with_cache(
        self,
        cache_key: str,
        url: str,
        mirror_url: str | None = None,
        max_bytes: int = 0,
        force: bool = False,
        # ADR-463：仓库树目录 CID；有值时 IPFS 公开网关作为最后的候选。
        ipfs_cid: str | None = None,
    ) -> dict | None:
        """带缓存的 JSON 抓取：命中直接返回、过期先给旧值后台刷新、
        force 才绕过缓存读；失败返回 None，不读旧缓存。"""
        ...
