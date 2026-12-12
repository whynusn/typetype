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

ADR-724：直达面形状收口——URL/身份字段只认有界 str（容器不
冒充、十万字不驻留），segment_index/size_hint 只认真 int 并
钳界（字符串/bool/巨数不再裸崩或算出负 start），content 非
str 按空计、孤立代理换 U+FFFD 后再哈希。
"""

from __future__ import annotations

import hashlib

from .normalize import clean_identity, ipfs_gateway_urls, ipfs_path_from_github_url

DEFAULT_STATIC_SEGMENT_SIZE = 1000

# 分段量级封顶（防巨数 index/size 算出天文 start_char 驻留；
# 合法分段数/段长远在界内）。
_MAX_SEGMENT_INDEX = 10**9
_MAX_SEGMENT_SIZE = 16 * 1024 * 1024


def _clean_content(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.encode("utf-8", errors="replace").decode("utf-8")


def _clean_index(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        return 1
    return min(max(value, 1), _MAX_SEGMENT_INDEX)


def _clean_size_hint(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        return DEFAULT_STATIC_SEGMENT_SIZE
    return min(max(value, 1), _MAX_SEGMENT_SIZE)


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
    不追加（不猜映射）；非法 CID 同样不追加。URL 只认有界 str，
    容器/十万字整串拒绝不入列（ADR-724）。
    """
    primary = clean_identity(primary_url)
    mirror = clean_identity(mirror_url)
    urls = [primary] if primary else []
    if mirror and mirror not in urls:
        urls.append(mirror)
    cid = clean_identity(ipfs_cid)
    if cid and primary:
        path = ipfs_path_from_github_url(primary)
        if path is not None:
            for gateway_url in ipfs_gateway_urls(cid, path):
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
    index/size_hint 毒化按缺省/钳界计，身份字段非法回空串，
    content 非 str 按空计（ADR-724）。
    """
    index = _clean_index(segment_index)
    segment_size = _clean_size_hint(segment_size_hint)
    clean_content = _clean_content(content)
    start = (index - 1) * segment_size
    return {
        "entry_id": clean_identity(entry_id),
        "revision_id": clean_identity(revision_id),
        "index": index,
        "start_char": start,
        "end_char": start + len(clean_content),
        "char_count": len(clean_content),
        "content_hash": "sha256:"
        + hashlib.sha256(clean_content.encode("utf-8")).hexdigest(),
        "content": clean_content,
    }


__all__ = [
    "DEFAULT_STATIC_SEGMENT_SIZE",
    "build_static_segment",
    "profile_base_urls",
    "profiles_to_try",
]
