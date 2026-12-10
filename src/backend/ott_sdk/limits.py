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

# L1 规则内嵌对象（ADR-671：ADR-670 留下的 rule 执行面）。
# 规则随 manifest 下发（字节上限 8 MiB），但执行放大与字节数
# 不成比例：extract 字段数 × 条目数决定正则子进程/CSS 解析
# 次数，transform replace 可指数膨胀（a->aa 连做 20 次，
# 1000 字变 10 亿字）。超限整条规则拒绝（check_rule_shape），
# 不静默截断字段——丢字段会产出残缺 entry 且无从察觉。
MAX_RULE_EXTRACT_FIELDS = 64
MAX_EXTRACT_SPEC_CHARS = 10_000
MAX_CSS_SELECTOR_CHARS = 1_024
MAX_RULE_TRANSFORMS = 32
MAX_RULE_REPLACE_ENTRIES = 256
MAX_REPLACE_CHARS = 16_384
MAX_RULE_HEADERS = 64
MAX_HEADER_CHARS = 8_192
MAX_JSON_PATH_PARTS = 64
MAX_JSON_PATH_WILDCARDS = 8
# 单次 list_entries 执行的提取调用预算：条目上限 1000，
# 合法规则每条目个位数字段；正则每次起子进程，预算防
# 64 字段 × 1000 条目 = 6.4 万次子进程。超预算字段回空串。
MAX_RULE_REGEX_CALLS = 4_000
MAX_RULE_CSS_CALLS = 20_000
# replace 膨胀守卫：单字段变换后上限。抓取上限 1 MiB，
# 合法 replace 扩写留一倍余量；预估超限跳过该次替换，
# 不截断正文（截断会静默丢内容）。
MAX_TRANSFORM_VALUE_CHARS = 2_000_000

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


def replace_bounded(
    value: str, old: str, new: str, max_chars: int = MAX_TRANSFORM_VALUE_CHARS
) -> str:
    """``value.replace(old, new)`` 的膨胀守卫版（ADR-671）。

    先按出现次数预估结果长度，超上限且不缩短时跳过本次
    替换原样返回——``str.replace`` 本身先物化整个结果，
    事后查长度挡不住指数膨胀（a->aa 连做）。空 ``old``
    在每个间隙插入，出现次数为 ``len(value) + 1``。
    已超上限的值允许缩短型替换（结果比原值短即放行），
    否则超长正文连清理型 replace 都做不了。
    """
    occurrences = len(value) + 1 if not old else value.count(old)
    if occurrences == 0:
        return value
    estimated = len(value) + occurrences * (len(new) - len(old))
    if estimated > max_chars and estimated >= len(value):
        return value
    return value.replace(old, new)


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
