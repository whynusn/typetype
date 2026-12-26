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

import math
import re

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


_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")
# capped_tags 有界扫描：合法 tags 量级远小于此，毒化巨表
# 不全量扫（条数上限 64，扫描上限留 16 倍余量）。
_MAX_TAG_SCAN = 1024


def _clean_max_chars(max_chars: object, fallback: int) -> int:
    """上限清洗：只认真 int / 整数值 float，负数钳 0。

    bool / "5" / NaN / inf / 非整数 / 容器回 fallback
    （守卫照常生效，不裸崩、不绕过）；巨数原样保留作
    比较界（不物化）。
    """
    if isinstance(max_chars, bool):
        return fallback
    if isinstance(max_chars, int):
        return max(max_chars, 0)
    if (
        isinstance(max_chars, float)
        and math.isfinite(max_chars)
        and max_chars.is_integer()
    ):
        return max(int(max_chars), 0)
    return fallback


def _clean_text(value: object) -> str | None:
    """只认 str（子类按 str 本体取，不采信覆写）；孤立
    代理换 U+FFFD 不驻留（下游编码必崩）。"""
    if not isinstance(value, str):
        return None
    text = str.__getitem__(value, slice(None))
    if _LONE_SURROGATE_RE.search(text):
        text = _LONE_SURROGATE_RE.sub("\ufffd", text)
    return text


def truncate_text(value: str, max_chars: int) -> str:
    """展示文本截断到上限（恰达上限不截）。

    ADR-724：value 非 str 回空串（不强转 int/bytes 冒充
    展示文本）；max_chars 毒化回 0（fail-closed 不裸崩、
    负数不再反向切片）；孤立代理换 U+FFFD。
    """
    limit = _clean_max_chars(max_chars, 0)
    if not isinstance(value, str):
        return ""
    # 先按本体截断再清洗代理：巨串不整份拷贝/扫描。
    text = str.__getitem__(value, slice(0, limit))
    if _LONE_SURROGATE_RE.search(text):
        text = _LONE_SURROGATE_RE.sub("\ufffd", text)
    return text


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

    ADR-724：value 非 str 回空串；old/new 非 str 不替换
    原样回清洗后 value（不强转）；max_chars 毒化回默认
    上限（NaN 不再绕膨胀守卫）；孤立代理换 U+FFFD。
    """
    clean_value = _clean_text(value)
    if clean_value is None:
        return ""
    clean_old = _clean_text(old)
    clean_new = _clean_text(new)
    if clean_old is None or clean_new is None:
        return clean_value
    limit = _clean_max_chars(max_chars, MAX_TRANSFORM_VALUE_CHARS)
    occurrences = (
        len(clean_value) + 1 if not clean_old else clean_value.count(clean_old)
    )
    if occurrences == 0:
        return clean_value
    estimated = len(clean_value) + occurrences * (len(clean_new) - len(clean_old))
    if estimated > limit and estimated >= len(clean_value):
        return clean_value
    return clean_value.replace(clean_old, clean_new)


def capped_tags(value: object) -> list[str]:
    """tags 归一化：只留非空字符串，条数与单条长度双上限。

    ADR-724：只认 list（串/tuple/dict/generator 回空，
    不逐字/逐键误读）；有界扫描前 ``_MAX_TAG_SCAN`` 条
    （毒化巨表不全量扫，list 子类覆写不采信）；单条先
    截断再判空（巨串不整份 strip 扫描），孤立代理换
    U+FFFD。返回新 list，调用方改原表不回写。
    """
    if not isinstance(value, list):
        return []
    result: list[str] = []
    scan = min(list.__len__(value), _MAX_TAG_SCAN)
    for index in range(scan):
        item = list.__getitem__(value, index)
        if isinstance(item, str):
            text = truncate_text(item, MAX_TAG_CHARS)
            if text.strip():
                result.append(text)
                if len(result) >= MAX_TAGS:
                    break
    return result
