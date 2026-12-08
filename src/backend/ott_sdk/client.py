"""OTT Core v1 客户端路由纯核心（Phase 3b-part16）。

原属 ``integration/ott_client.py`` 的纯计算段，原样迁移，
判定逻辑、容错口径与返回形状零改动：

- profile 试探顺序：``profiles_to_try``（manifest
  ``endpoints[].profile`` 声明只探测对应 profile，未声明/
  非法声明两者都试）；
- 候选 base URL 列表：``profile_base_urls``（primary 在前，
  mirror 去重追加；ADR-463 起可选 ``ipfs_cid``：该 CID 为仓库树
  目录 CID 时，公开网关 base 去重追加在最后；调用方已做
  ``rstrip("/")``，本函数不再改写 URL 形态）；
- 静态分段拼装：``build_static_segment``（``start_char`` /
  ``end_char`` / ``char_count`` / ``sha256:`` 内容哈希）。

不含网络抓取、缓存读写与分页循环：Service Profile 分页
（``safe_int`` 页数判定与半截列表拒绝）与 ``normalize_*``
归一化仍在调用方，fetch 回调仍由 ``OttClient`` 注入。
"""

from __future__ import annotations

import hashlib

from .normalize import ipfs_gateway_urls, ipfs_path_from_github_url

DEFAULT_STATIC_SEGMENT_SIZE = 1000


def profiles_to_try(endpoint_profile: str | None) -> tuple[str, ...]:
    """profile 试探顺序：声明 service/static 只试其一，否则两者都试。

    调用方构造时已把非法声明归一为 None；本函数对非法输入
    同样返回两者都试，与原构造 + 方法组合语义一致。
    """
    if endpoint_profile == "service":
        return ("service",)
    if endpoint_profile == "static":
        return ("static",)
    return ("service", "static")


def profile_base_urls(
    primary_url: str, mirror_url: str, ipfs_cid: str | None = None
) -> list[str]:
    """候选 base URL 列表：primary 在前，mirror 去重追加。

    空 primary 不入列；mirror 为空或与 primary 重复时不追加。
    ADR-463：``ipfs_cid`` 为仓库树目录 CID 时，公开网关 base
    （``https://<网关>/ipfs/<cid>/<仓内相对路径>``）去重追加在最后——
    primary 不是 GitHub raw / jsDelivr 形 URL 时无法派生仓内路径，
    不追加（不猜映射）；非法 CID 同样不追加。
    """
    urls = [primary_url] if primary_url else []
    if mirror_url and mirror_url not in urls:
        urls.append(mirror_url)
    if ipfs_cid and primary_url:
        path = ipfs_path_from_github_url(primary_url)
        if path is not None:
            for gateway_url in ipfs_gateway_urls(ipfs_cid, path):
                if gateway_url not in urls:
                    urls.append(gateway_url)
    return urls


def build_static_segment(
    entry_id: str,
    revision_id: str,
    segment_index: int,
    segment_size_hint: int,
    content: str,
) -> dict:
    """由已抓到的静态分段文本拼装分段 dict（原 ``_get_static_segment`` 纯段）。

    ``segment_size_hint`` 小于 1 时按 1 计；``char_count`` 与
    ``start_char``/``end_char`` 按 Python 字符数（非字节数）计；
    内容哈希为 UTF-8 编码的 sha256，带 ``sha256:`` 前缀。
    """
    segment_size = max(1, segment_size_hint)
    start = (segment_index - 1) * segment_size
    return {
        "entry_id": entry_id,
        "revision_id": revision_id,
        "index": segment_index,
        "start_char": start,
        "end_char": start + len(content),
        "char_count": len(content),
        "content_hash": "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "content": content,
    }


__all__ = [
    "DEFAULT_STATIC_SEGMENT_SIZE",
    "build_static_segment",
    "profile_base_urls",
    "profiles_to_try",
]
