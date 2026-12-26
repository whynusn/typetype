"""联邦聚合端口（ADR-486，治 Application 直引 Integration 联邦类）。

SnapshotCatalogService 不再直接持有 OttFederationProvider（integration），
目录物化/载入/订阅级刷新收敛到本端口，调用方只调协议方法。
实现类：integration.ott_federation_provider.OttFederationProvider
（与本协议同名、不同模块；结构化类型，不必继承本协议）。

方法集 = 服务实际使用的 6 个成员（ADR-485 同款口径）：
- list_authorities / taken_down_authorities / authority_repo_urls /
  materialize / get_entry / authorities_of_repo。
RegistryAdapter 用的 preview_manifest / list_repos / list_all_entries /
refresh_source / repo_id_of_url + 最近一次物化统计已于 ADR-487 下沉到
ports/registry_federation_provider.py（RegistryFederationProvider 协议，
适配器视角；实现类为此补了 last_list_ok / last_list_failed 两个只读
属性，见该 ADR）。
"""

from __future__ import annotations

from typing import Protocol


class OttFederationProvider(Protocol):
    """联邦聚合协议（多 repo 联邦聚合，authority 命名空间隔离）。"""

    def list_authorities(self) -> list[str]:
        """当前全部已启用源的 authority（按构建顺序；taken-down 的源不在其中）。"""
        ...

    def taken_down_authorities(self) -> set[str]:
        """当前 manifest 中被标记 taken-down 的源 authority 集。"""
        ...

    def authority_repo_urls(self) -> dict[str, str]:
        """authority → 所属订阅 url（只含当前已启用、已成功解析的源）。"""
        ...

    def materialize(self, authority: str) -> list[dict] | None:
        """物化单个源：直连抓取 / 执行一次，返回装饰后的条目。

        返回 None 表示源不可用（未知 authority / 网络不可达 / 执行失败），
        区别于“成功但 0 条”。
        """
        ...

    def get_entry(self, authority: str, entry_id: str) -> dict | None:
        """取单条全文；不存在或被屏蔽返回 None。"""
        ...

    def authorities_of_repo(self, repo_id: str) -> list[str]:
        """该订阅源（repo_id）下的全部 authority（供 repo 级刷新/清理快照）。"""
        ...
