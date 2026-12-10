"""OTT SDK：外部元数据集合上限单点（ADR-670）。

字节上限（manifest 8 MiB、注册表 1 MB、响应体 16 MiB）只决定
读多少，不决定物化多少对象：5.2 MiB 的 manifest 可塞 10 万条
source、单源 5 万个 endpoint；service 分页服务端无视 limit 时
20 页可回 100 万条 entry。集合条数与展示字段长度此前无上限，
下游模型/快照/去重全量承接。

口径（各调用方按语义取用）：
- 信任/安全相关集合超限整份拒绝（manifest sources / mirrors /
  revocations、注册表 hubs / claims）——截断会静默丢源、丢镜像
  或丢撤销，失败必须可见；
- 条目类集合截断并停抓（instance entries / sources、桥接
  entries，与规则/脚本 1000 条截断先例同口径，entries 上限
  放宽到 20000 容纳大型静态文库）；
- 背书超限部分计无效、不验签（伪造背书只拖累自己，不拒绝
  整份注册表，与既有背书哲学一致）；
- 展示字段（名称/标签/描述/tags 等）截断，身份字段
  （repo_id / authority / URL 等）不截断——截断身份会造碰撞，
  其长度由字节上限兜底。
"""

from __future__ import annotations

# manifest（ott_sdk.manifest）
MAX_MANIFEST_SOURCES = 10_000
MAX_MANIFEST_MIRRORS = 32
MAX_MANIFEST_REVOCATIONS = 10_000
MAX_SOURCE_ENDPOINTS = 16
MAX_CLIENT_FEATURES = 64
MAX_PERMISSION_ENTRIES = 256

# 注册表（ott_sdk.registry / endorsements）
MAX_REGISTRY_HUBS = 10_000
MAX_REGISTRY_CLAIMS = 20_000
MAX_HUB_MIRRORS = 32
MAX_ENDORSEMENTS_PER_HUB = 1_000

# 实例条目（ott_sdk.hub_client / federation 桥接）
MAX_INSTANCE_ENTRIES = 20_000
MAX_INSTANCE_SOURCES = 10_000
MAX_BRIDGE_ENTRIES = 1_000

# 展示字段
MAX_TAGS = 64
MAX_TAG_CHARS = 128
MAX_NAME_CHARS = 512
MAX_LABEL_CHARS = 512
MAX_DESCRIPTION_CHARS = 4_096
MAX_PREVIEW_CHARS = 512
MAX_CATEGORY_CHARS = 128


def truncate_text(value: str, max_chars: int) -> str:
    """展示文本截断到上限（恰达上限不截）。"""
    return value if len(value) <= max_chars else value[:max_chars]


def capped_tags(value: object) -> list[str]:
    """tags 归一化：只留非空字符串，条数与单条长度双上限。"""
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(truncate_text(item, MAX_TAG_CHARS))
            if len(result) >= MAX_TAGS:
                break
    return result
