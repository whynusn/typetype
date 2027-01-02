"""联邦聚合端口（ADR-487，治 Presentation 直持联邦实现类）。

RegistryAdapter 不再直接持有 OttFederationProvider（integration），
订阅预览/列表/条目加载/源级刷新收敛到本端口，调用方只调协议方法。
实现类：integration.ott_federation_provider.OttFederationProvider
（结构化类型，不必继承本协议；同名协议见 ports/federation_provider.py，
那是服务视角的 6 方法协议，本端口是适配器视角）。

方法集 = 适配器实际使用的 5 个方法 + 最近一次物化统计（ADR-486 同款口径）：
- preview_manifest / list_repos / list_all_entries / refresh_source /
  repo_id_of_url；last_list_ok / last_list_failed（只读属性，最近一次
  list_all_entries / refresh_source 更新的成功/失败 authority，供无
  catalog 兜底分支上报刷新统计）。
服务路径用的 list_authorities / taken_down_authorities /
authority_repo_urls / materialize / get_entry / authorities_of_repo
不在适配器路径上，仍在 ports/federation_provider.py（ADR-486）。
"""

from __future__ import annotations

from typing import Protocol


class RegistryFederationProvider(Protocol):
    """联邦聚合协议（RegistryAdapter 视角：订阅管理 + 条目加载）。"""

    def preview_manifest(self, url: str) -> dict:
        """拉取并预览一个 manifest（不加入订阅）。

        供「添加订阅」弹窗识别 repository / directory：directory 返回
        repository-ref 列表供用户显式选择添加；失败返回带 error 的摘要。
        """
        ...

    def list_repos(self) -> list[dict]:
        """返回订阅及其 manifest 摘要（供 UI 订阅管理使用）。

        disabled 订阅不拉取 manifest（零网络），仅用本地 repo 元数据
        标注 enabled=false。
        """
        ...

    def list_all_entries(self) -> list[dict]:
        """物化全部源并聚合（无 catalog 装配时的兜底路径）。

        每次调用后更新 last_list_ok / last_list_failed。
        """
        ...

    def refresh_source(self, authority: str) -> list[dict]:
        """单源物化（兼容入口）：同 materialize，并更新 last_list_ok/failed。

        单源时聚合结果即 materialize 的条目（None 时为空列表）。
        """
        ...

    def repo_id_of_url(self, url: str) -> str:
        """订阅 url → repo_id（删除订阅时定位其快照归属）。"""
        ...

    @property
    def last_list_ok(self) -> list[str]:
        """最近一次 list_all_entries / refresh_source 成功的 authority。"""
        ...

    @property
    def last_list_failed(self) -> list[str]:
        """最近一次 list_all_entries / refresh_source 失败的 authority。"""
        ...
