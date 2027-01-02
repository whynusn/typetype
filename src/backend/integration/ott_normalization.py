"""OTT 通用归一化 / 脱敏工具（薄转发）。

实现已抽至 ``ott_sdk.normalize``（Phase 3b-part11），语义零改动；
本模块只转发，供旧调用方（ott_cached_fetcher / ott_client /
ott_federation_provider / ott_repo_manifest / ott_rule_interpreter /
ott_script_client / smart_router / update_checker）与旧测试继续导入。
"""

from __future__ import annotations

from ..ott_sdk.normalize import (
    DEFAULT_IPFS_GATEWAYS,
    _bridge_authority,
    _script_authority,
    ipfs_gateway_urls,
    ipfs_path_from_github_url,
    is_valid_ipfs_cid,
    local_path_from_file_uri,
    normalize_detail,
    normalize_segment,
    normalize_source,
    normalize_summary,
    redact_url,
    safe_int,
    to_jsdelivr_url,
)

__all__ = [
    "DEFAULT_IPFS_GATEWAYS",
    "_bridge_authority",
    "_script_authority",
    "ipfs_gateway_urls",
    "ipfs_path_from_github_url",
    "is_valid_ipfs_cid",
    "local_path_from_file_uri",
    "normalize_detail",
    "normalize_segment",
    "normalize_source",
    "normalize_summary",
    "redact_url",
    "safe_int",
    "to_jsdelivr_url",
]
