"""OTT 联邦层纯决策核心（Phase 3b-part15）。

原属 ``integration/ott_federation_provider.py`` 的纯计算段，原样迁移，
判定逻辑、容错口径与返回文案零改动：

- 客户端能力协商：OTT Core 版本约束满足判定（``satisfies_ott_core``）
  与 repo ``requires`` 不兼容原因（``repo_incompatibility``）；
- manifest 脚本源声明提取：``permissions.secrets`` / ``permissions.network`` /
  ``rights.min_api_level``（容错，缺省为空 / None）；
- 源刷新策略映射：source 公共 ``refresh`` 优先，``rule.schedule`` 兼容；
- 桥接源响应归一化（Phase 3b-part22）：
  ``normalize_bridge_response``（generic-http 单条 / ``entries`` 列表
  契约、空内容丢弃、UTF-8 字节截断、entry_id 缺省时 content hash
  派生、字段缺省值与固定形状）；
- 联邦 endpoint 排序与声明（Phase 3b-part23）：
  ``sort_endpoints_by_priority``（priority 升序，缺省 1）、
  ``endpoint_profiles``（首现 url 的 profile 声明，非法声明归
  None，空 url 跳过）与 ``order_endpoint_urls``（健康度失败
  次数优先、同失败次数按 priority，空 url 跳过、重复 url 保留）。
- 条目装饰与终态过滤（Phase 3b-part27）：
  ``decorate_entries``（原地补 ``_authority`` / ``_source_type`` /
  ``authority``）与 ``finalize_entries``（屏蔽 content_hash 过滤
  + ``authority:entry_id`` 首次胜出去重，顺序不变）。
- 订阅归属注入（Phase 3b-part28）：
  ``apply_repo_meta``（原地补 ``_repo_*`` / ``_source_label`` /
  ``_source_type`` 回退 / ``_refresh_policy`` 条件注入）。
- manifest 源 authority 收集（Phase 3b-part29）：
  ``manifest_source_authorities``（ott-instance / ott-rule /
  ott-script / ott-bridge 四类源的 authority 列表，含
  ``rule_authority`` 的 repo 命名空间口径）。
- authority 元信息查询（Phase 3b-part30）：
  ``authorities_of_repo``（按 repo_id 过滤 authority，顺序
  不变）、``authority_repo_urls``（authority → 所属订阅 url，
  缺省空串）与 ``repo_id_of_url``（订阅 url → 首个匹配的
  repo_id，无匹配为空串）；三者只读传入的 ``_authority_meta``
  快照，客户端构建与缓存失效仍在调用方。
- 屏蔽 content_hash 集（Phase 3b-part31）：
  ``blocked_content_hashes``（配置值非 list 时为空集，只收
  非空字符串，重复去重；``_finalize`` / ``get_entry`` /
  ``get_segment`` 的屏蔽口径共用此函数）。
- 预览 repository-ref 提取（Phase 3b-part32）：
  ``preview_repository_refs``（directory manifest 的
  ``repository-ref`` 源摘要列表：url / label 回退 / tags
  列表；非 dict 源与非 repository-ref 类型跳过）。
- 预览摘要组装（Phase 3b-part33）：
  ``preview_manifest_summary``（``preview_manifest`` 的
  返回 dict 原样组装：url / error 空串 / type 缺省
  ``"repository"`` / name / description / license /
  maintainer / repo_id / dict 源计数 / repositories）。
- 本地分段切片（Phase 3b-part35）：
  ``slice_local_segment``（``_SourceClientBase.get_segment``
  的本地切片段原样上移：按字符数切片、空内容 / 空分段
  返回 None、``total_chars`` 为全文字符数）。
- 动态源条目装饰（Phase 3b-part36）：
  ``decorate_source_entries``（``_ScriptClient`` /
  ``_BridgeClient`` 的 ``list_entries`` 装饰循环原样上移：
  ``authority`` / ``_authority`` 恒覆盖、``source_label``
  按 label → 条目已有值 → 缺省回退）。
- 实例端点合并（Phase 3b-part37）：
  ``merge_instance_endpoints``（``_build_instance_client``
  的同 authority 合并分支原样上移：已有 url 跳过、新 url
  追加并补 profile 声明、合并后按 priority 重排）。
- 物化结果聚合（Phase 3b-part38）：
  ``aggregate_materialized``（``list_all_entries`` 循环与
  ``refresh_source`` 单源分支原样上移：None 计失败、空列表
  计成功、条目按结果顺序拼接）。
- 详情屏蔽判定（Phase 3b-part39）：
  ``is_blocked_detail``（``get_entry`` / ``get_segment`` 的
  屏蔽分支原样上移：详情非空且其 ``content_hash`` 在屏蔽
  集中 → 视为不存在）。
- 按 entry_id 查找条目（Phase 3b-part40）：
  ``find_entry_by_id``（``_SourceClientBase.get_entry`` 的
  查找循环原样上移：None 产出 → None、首个
  ``entry_id`` 命中胜出、未命中 → None）。
- 实例缓存目录后缀（Phase 3b-part41）：
  ``instance_cache_suffix``（``OttFederationProvider.
  _instance_cache_dir`` 的指纹段原样上移：authority
  UTF-8 编码的 sha256 hexdigest 前 12 位；目录拼接
  与 ``registry_cache_dir()`` 读取仍在调用方）。

不含网络、缓存读写、客户端构造与失败计数状态：失败次数的
累积 / 清零（``_record_success`` / ``_record_failure``）仍在调用方，
本模块只算“给定失败计数下”的排序结果；``_authority_meta``
的读取仍在调用方，本模块只算“给定 meta 下”的注入结果。
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Callable, Container, Iterable

from .limits import (
    MAX_BRIDGE_ENTRIES,
    MAX_CATEGORY_CHARS,
    MAX_CLIENT_FEATURES,
    MAX_DESCRIPTION_CHARS,
    MAX_LABEL_CHARS,
    MAX_MANIFEST_SOURCES,
    MAX_NAME_CHARS,
    MAX_PERMISSION_ENTRIES,
    MAX_PREVIEW_CHARS,
    capped_tags,
)
from .normalize import _bridge_authority, _script_authority, clean_identity, clean_text

CLIENT_OTT_CORE_VERSION = "1.0"
CLIENT_FEATURES = frozenset({"entry_summary", "inline_content", "segmented_content"})

_VERSION_CONSTRAINT_RE = re.compile(r"^(>=|<=|>|<|==|=)?\s*(\d+(?:\.\d+)*)$")
_VERSION_OPERATIONS: dict[str, Callable[[int], bool]] = {
    "": lambda c: c == 0,
    "=": lambda c: c == 0,
    "==": lambda c: c == 0,
    ">": lambda c: c > 0,
    ">=": lambda c: c >= 0,
    "<": lambda c: c < 0,
    "<=": lambda c: c <= 0,
}


# ADR-724：直达面形状口径（身份整串拒绝不截断、展示截断、
# bool 只认真 bool、计数/优先级钳界、容器不 str() 冒充、
# generator 只消费一遍且扫描有界、校验在原地写之前）。
_MAX_SCAN_ITEMS = 100_000
_MAX_ENDPOINTS = 10_000
_MAX_PRIORITY = 10**6
_MAX_COUNT = 10**15


def _identity(value: object) -> str:
    clean = clean_identity(value)
    if "\x00" in clean or any(0xD800 <= ord(ch) <= 0xDFFF for ch in clean):
        return ""
    return clean


def _display(value: object, max_chars: int, fallback: str = "") -> str:
    return clean_text(value, max_chars, fallback)


def _count(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        return 0
    return min(max(value, 0), _MAX_COUNT)


def _priority(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 1.0
    try:
        number = float(value)
    except OverflowError:
        return 1.0
    if not math.isfinite(number):
        return 1.0
    return min(max(number, -_MAX_PRIORITY), _MAX_PRIORITY)


def _dict_items(value: object, cap: int = _MAX_SCAN_ITEMS) -> list[dict]:
    """容器入参物化为 dict 列表（str/dict 不冒充、扫描有界）。"""
    if isinstance(value, (str, bytes, dict)) or value is None:
        return []
    result: list[dict] = []
    try:
        iterator = iter(value)  # type: ignore[arg-type]
    except TypeError:
        return []
    for item in iterator:
        if len(result) >= cap:
            break
        if isinstance(item, dict):
            result.append(item)
    return result


def _bounded_copy(value: object, depth: int = 0) -> object:
    """有界深拷贝断别名（maintainer/policy 等嵌套字段）。"""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return _display(value, 4096)
    if isinstance(value, int):
        return value if abs(value) <= 10**18 else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if depth >= 8:
        return None
    if isinstance(value, dict):
        result: dict[str, object] = {}
        for key, item in value.items():
            if len(result) >= 1000:
                break
            if isinstance(key, str) and len(key) <= 4096:
                result[key] = _bounded_copy(item, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_bounded_copy(item, depth + 1) for item in value[:1000]]
    return None


def _clean_policy(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    mode = value.get("mode")
    clean_mode = mode if mode in ("static", "interval", "on_demand") else "on_demand"
    copied = _bounded_copy(value)
    policy: dict = copied if isinstance(copied, dict) else {}
    policy["mode"] = clean_mode
    if "interval_seconds" in value:
        interval = value.get("interval_seconds")
        policy["interval_seconds"] = (
            min(max(interval, 0), 366 * 86400)
            if isinstance(interval, int) and not isinstance(interval, bool)
            else 0
        )
    return policy


def _version_parts(value: object) -> tuple[tuple[int, str], ...] | None:
    """dotted 版本号解析：每段纯数字，按（位数，字典序）比大小。

    不进 int()——6000 位段不再撞转换上限裸崩；段数/总长有界，
    空段/负号/非数字/非 str 一律非法（None）。
    """
    if not isinstance(value, str) or not value or len(value) > 4096:
        return None
    segments = value.split(".")
    if len(segments) > 64:
        return None
    parts: list[tuple[int, str]] = []
    for segment in segments:
        if not segment or not all("0" <= ch <= "9" for ch in segment):
            return None
        digits = segment.lstrip("0") or "0"
        parts.append((len(digits), digits))
    return tuple(parts)


def compare_versions(a: str, b: str) -> int:
    """比较 dotted 版本号：a > b 返回 1，a < b 返回 -1，相等返回 0。

    非法版本号（非 str/空段/非数字/超界）按最小计，两者皆
    非法相等，不裸崩（ADR-724）。
    """
    a_parts = _version_parts(a) or ()
    b_parts = _version_parts(b) or ()
    if a_parts > b_parts:
        return 1
    if a_parts < b_parts:
        return -1
    return 0


def satisfies_ott_core(constraint: str, version: str) -> bool:
    """版本约束是否满足：非法约束一律 False（不抛异常）。"""
    if not isinstance(constraint, str) or len(constraint) > 4096:
        return False
    if _version_parts(version) is None:
        return False
    match = _VERSION_CONSTRAINT_RE.match(constraint.strip())
    if match is None:
        return False
    op, required = match.groups()
    if _version_parts(required) is None:
        return False
    cmp_result = compare_versions(version, required)
    return _VERSION_OPERATIONS[op or ""](cmp_result)


def repo_incompatibility(manifest: dict) -> str | None:
    """repo manifest 与本客户端的不兼容原因；兼容返回 None。

    只看 ``requires.ott_core``（版本约束）与 ``requires.client_features``
    （缺失能力列表）；``requires`` 非 dict 时视为无声明，直接兼容。
    """
    if not isinstance(manifest, dict):
        return None
    requires = manifest.get("requires")
    if not isinstance(requires, dict):
        return None
    ott_core = requires.get("ott_core")
    if isinstance(ott_core, str) and ott_core:
        if not _identity(ott_core):
            return f"需要 OTT Core（声明非法），客户端为 {CLIENT_OTT_CORE_VERSION}"
        if not satisfies_ott_core(ott_core, CLIENT_OTT_CORE_VERSION):
            return f"需要 OTT Core {ott_core}，客户端为 {CLIENT_OTT_CORE_VERSION}"
    features = requires.get("client_features")
    if isinstance(features, list):
        missing = sorted(
            {
                _display(f, 128)
                for f in features[:MAX_CLIENT_FEATURES]
                if _identity(f) and f not in CLIENT_FEATURES
            }
        )
        if missing:
            return f"缺少客户端能力: {', '.join(missing)}"
    return None


def declared_script_secrets(source: dict) -> list[str]:
    """提取 manifest 脚本源声明的 permissions.secrets（容错，缺省为空）。

    信任边界：仅 manifest 声明的凭据名会传给沙箱，脚本无法自行请求任意凭据。
    ADR-724：source 非 dict 回空、条数封顶、凭据名只认有界身份串。
    """
    if not isinstance(source, dict):
        return []
    permissions = source.get("permissions")
    if not isinstance(permissions, dict):
        return []
    raw = permissions.get("secrets")
    if not isinstance(raw, list):
        return []
    return [
        clean for item in raw[:MAX_PERMISSION_ENTRIES] if (clean := _identity(item))
    ]


def declared_script_network(source: dict) -> list[str]:
    """提取 manifest 脚本源声明的 permissions.network 域名白名单（容错，缺省为空）。

    空 → 沙箱内一切 http(s) 请求被拒（deny-by-default）。
    """
    if not isinstance(source, dict):
        return []
    permissions = source.get("permissions")
    if not isinstance(permissions, dict):
        return []
    raw = permissions.get("network")
    if not isinstance(raw, list):
        return []
    return [
        clean
        for item in raw[:MAX_PERMISSION_ENTRIES]
        if (clean := _identity(item)) and clean.strip()
    ]


def declared_script_api_level(source: dict) -> int | None:
    """提取 manifest 脚本源声明的 rights.min_api_level（容错，缺省 None）。

    None → 无版本门槛；高于客户端 CLIENT_API_LEVEL 的脚本被跳过。
    巨数钳界不驻留（ADR-724）。
    """
    if not isinstance(source, dict):
        return None
    rights = source.get("rights")
    if not isinstance(rights, dict):
        return None
    level = rights.get("min_api_level")
    if isinstance(level, int) and not isinstance(level, bool) and level > 0:
        return min(level, 10**6)
    return None


# rule 的 schedule.mode → 客户端 RefreshPolicy（manual=on_demand；hourly/daily/
# weekly 映射 interval_seconds）。v1.2 提案会把该字段提升为 source 公共 refresh。
_REFRESH_MODE_INTERVALS = {
    "manual": ("on_demand", 0),
    "hourly": ("interval", 3600),
    "daily": ("interval", 86400),
    "weekly": ("interval", 604800),
}


def declared_refresh_policy(source: dict) -> dict | None:
    """提取 source 声明的刷新策略（公共 refresh 优先，rule.schedule 兼容）。

    未知/非法 mode 返回 None（走客户端推断）；只接受正整数 interval 的
    hourly/daily/weekly 与 manual。
    """
    if not isinstance(source, dict):
        return None
    raw = source.get("refresh")
    if not isinstance(raw, dict):
        rule = source.get("rule")
        if isinstance(rule, dict):
            raw = rule.get("schedule")
    if not isinstance(raw, dict):
        return None
    mode = raw.get("mode")
    if not isinstance(mode, str) or mode not in _REFRESH_MODE_INTERVALS:
        return None
    policy_mode, interval_seconds = _REFRESH_MODE_INTERVALS[mode]
    # cache_ttl_seconds 不是源声明的刷新间隔：它是 catalog 对 static 源的后台
    # 复查间隔（ADR-016 B1），不映射进 RefreshPolicy。
    return {"mode": policy_mode, "interval_seconds": interval_seconds}


def normalize_bridge_response(data: dict, max_content_bytes: int = 0) -> list[dict]:
    """按 generic-http 契约把桥接响应归一化为 entry 列表。

    单条：``{title, content, ...}``；列表：``{"entries": [{...}, ...]}``。
    entry_id 缺省时从 content hash 派生稳定 id（重复内容去重）。
    只做 dict/字符串/字节运算，不碰网络与日志；authority 注入仍在
    调用方（``_BridgeClient.list_entries``）。

    有意保留的边界口径（仅边缘输入，勿“修正”）：
    - 非 dict 条目与空/空白 content 条目直接丢弃，不产出占位 entry；
    - content 先 strip 再截断；``max_content_bytes`` 为 0 表示不限；
    - 超限截断按 UTF-8 字节切、``errors="ignore"`` 解码，避免切片
      落在多字节字符中间；entry_id hash 与 char_count 均按截断后
      的 content 算，preview 回退取截断后 content 的前 80 字符；
    - title / source_key 缺省文案分别为“桥接文本”/“bridge”；
      preview 缺省为 content 前 80 字符；tags 非 list 时为空 list。
    """
    if not isinstance(data, dict):
        return []
    # ADR-724：max_content_bytes 只认真 int（"false"/bool/float/
    # 负数不冒充上限），非法按 0（不限）计；扫描条数有界。
    clean_max = (
        min(max_content_bytes, 64 * 1024 * 1024)
        if isinstance(max_content_bytes, int)
        and not isinstance(max_content_bytes, bool)
        and max_content_bytes > 0
        else 0
    )
    if isinstance(data.get("entries"), list):
        raw_items = data["entries"][:_MAX_SCAN_ITEMS]
    else:
        raw_items = [data]
    entries: list[dict] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        content = content.strip().encode("utf-8", errors="replace").decode("utf-8")
        if clean_max:
            # 按 UTF-8 字节数安全截断（避免切片落在多字节字符中间）
            encoded = content.encode("utf-8")
            if len(encoded) > clean_max:
                content = encoded[:clean_max].decode("utf-8", errors="ignore")
        # ADR-707：身份/展示字段只认 str——容器此前 str() 垃圾化
        # （"{'i': 1}" 当 entry_id），entry_id/source_key 十万字
        # 无界直达下游；非法 entry_id 回内容 hash、source_key
        # 回 "bridge"，展示字段回缺省文案/正文前 80 字。
        entry_id = clean_identity(
            item.get("entry_id"),
            "bridge:" + hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
        )
        entries.append(
            {
                "entry_id": entry_id,
                "title": clean_text(item.get("title"), MAX_NAME_CHARS, "桥接文本"),
                "content": content,
                "preview": clean_text(
                    item.get("preview"), MAX_PREVIEW_CHARS, content[:80]
                ),
                "source_key": clean_identity(item.get("source_key"), "bridge"),
                "char_count": len(content),
                "content_mode": "inline",
                "current_revision_id": "v1",
                "tags": capped_tags(item.get("tags")),
                "category": clean_text(item.get("category"), MAX_CATEGORY_CHARS),
            }
        )
        # ADR-670：桥接条目截断（与规则/脚本 1000 条同口径），
        # 不再全量物化服务端任意长的 entries 列表。
        if len(entries) >= MAX_BRIDGE_ENTRIES:
            break
    return entries


_ENDPOINT_PROFILES = frozenset({"service", "static"})


def normalize_endpoint_profile(profile: object) -> str | None:
    """归一化单个 endpoint 的 profile 声明。

    仅 ``"service"`` / ``"static"`` 原样保留，其余（含缺省、非法值）
    一律归 None（调用方按“未声明 profile”处理，只探测对应 profile
    的语义不变）。
    """
    if isinstance(profile, str) and profile in _ENDPOINT_PROFILES:
        return profile
    return None


def sort_endpoints_by_priority(endpoints: list[dict]) -> list[dict]:
    """按 priority 升序返回 endpoint 列表副本（缺省 priority 为 1）。

    原 ``_InstanceClient.__init__`` 与 ``_build_instance_client``
    合并分支的 ``sorted(..., key=priority)`` 原样上移；返回新列表，
    不改动入参顺序（合并分支见 ``merge_instance_endpoints``，
    调用方以切片赋值把返回列表写回自有列表）。

    ADR-724：非 dict 条目丢弃、priority 只认真数值并钳界
    （字符串/NaN/bool 不再让排序裸崩或乱序）、返回 dict 拷贝
    断别名（外部改入参不再串改客户端端点）。
    """
    clean = [dict(ep) for ep in _dict_items(endpoints, _MAX_ENDPOINTS)]
    return sorted(clean, key=lambda e: _priority(e.get("priority", 1)))


def endpoint_profiles(endpoints: list[dict]) -> dict[str, str | None]:
    """从 endpoint 列表构建 url → profile 声明映射。

    原 ``_InstanceClient.__init__`` 的 profiles 循环原样上移：空 url
    跳过、同 url 只取首次出现（调用方传入的已是 priority 排序后
    的列表，故首现即最高 priority 的声明）。url 只认有界身份串，
    容器/十万字不入映射驻留（ADR-724）。
    """
    profiles: dict[str, str | None] = {}
    for ep in _dict_items(endpoints, _MAX_ENDPOINTS):
        url = _identity(ep.get("url", ""))
        if not url or url in profiles:
            continue
        profiles[url] = normalize_endpoint_profile(ep.get("profile"))
    return profiles


def merge_instance_endpoints(
    existing_endpoints: list[dict], incoming_endpoints: list[dict]
) -> tuple[list[dict], dict[object, str | None]]:
    """合并同 authority 的实例端点：已有 url 跳过、新 url 追加并重排。

    原 ``OttFederationProvider._build_instance_client`` 的合并分支
    原样上移：返回（合并后按 priority 升序、缺省 1 的新列表，
    仅新追加 url 的 ``url → profile`` 声明映射）；入参列表本身
    不改动，调用方以切片赋值写回自有列表并用返回映射更新
    ``_profiles``，客户端构造与缓存读写仍在调用方。

    有意保留的边界口径（仅边缘输入，勿“修正”）：
    - ``seen`` 只按合并前已有的 url 建表，循环内不补：incoming
      内重复出现的新 url 会两次追加，profile 以后一次为准；
    - 已有 url 的 incoming 条目整体跳过，其 profile 声明不覆盖
      已有映射；
    - url 缺失时按 None 取键保留（ADR-724：容器/超界 url 同样
      归 None，不再 unhashable 裸崩；返回 dict 为拷贝断别名）。
    """
    existing = _dict_items(existing_endpoints, _MAX_ENDPOINTS)
    merged = [dict(ep) for ep in existing]
    seen = {_identity(e.get("url")) or None for e in existing}
    new_profiles: dict[object, str | None] = {}
    for ep in _dict_items(incoming_endpoints, _MAX_ENDPOINTS):
        url = _identity(ep.get("url")) or None
        if url not in seen:
            merged.append(dict(ep))
            new_profiles[url] = normalize_endpoint_profile(ep.get("profile"))
    return (
        sorted(merged, key=lambda e: _priority(e.get("priority", 1))),
        new_profiles,
    )


def order_endpoint_urls(
    endpoints: list[dict], failure_counts: dict[str, int]
) -> list[str]:
    """按健康度排序的端点 URL：失败次数少的优先，同次数按 priority。

    原 ``_InstanceClient._ordered_urls`` 的排序段原样上移：空 url
    跳过、未记录失败的 url 按 0 次计、重复 url 按原样保留（与原
    pairs 列表一致）；失败计数本身仍由调用方在锁内维护，本函数
    只读传入的快照。失败次数/priority 只认真数值钳界，url 只认
    有界身份串（ADR-724）。
    """
    failures = failure_counts if isinstance(failure_counts, dict) else {}
    pairs = []
    for ep in _dict_items(endpoints, _MAX_ENDPOINTS):
        url = _identity(ep.get("url", ""))
        if not url:
            continue
        pairs.append(
            (_count(failures.get(url, 0)), _priority(ep.get("priority", 1)), url)
        )
    pairs.sort(key=lambda x: (x[0], x[1]))
    return [p[2] for p in pairs]


def decorate_entries(
    entries: list[dict], authority: str, source_type: str | None
) -> None:
    """为单个 client 产出的条目补 authority / _source_type（原地修改）。

    原 ``OttFederationProvider._decorate_entries`` 原样上移：非 dict
    条目跳过；``_authority`` 恒覆盖，``_source_type`` 仅当调用方传入
    非空且条目未声明时补写，``authority`` 仅当条目未声明时补写。
    ``_repo_*`` 归属字段不在此函数内（见模块说明，仍在调用方）。

    ADR-724：校验在原地写之前——authority 非法整动作不写；
    entries 先物化（generator 中途抛错不留半截装饰）；条目
    已有毒化 authority/_source_type 不驻留、被清洗覆盖。
    """
    clean_authority = _identity(authority)
    if not clean_authority:
        return
    clean_source_type = _identity(source_type)
    for e in _dict_items(entries):
        e["_authority"] = clean_authority
        existing_type = _identity(e.get("_source_type"))
        if clean_source_type and not existing_type:
            e["_source_type"] = clean_source_type
        elif existing_type:
            e["_source_type"] = existing_type
        elif "_source_type" in e:
            del e["_source_type"]
        existing_authority = _identity(e.get("authority"))
        e["authority"] = existing_authority or clean_authority


def apply_repo_meta(entries: list[dict], meta: dict) -> None:
    """为条目注入所属订阅源 / 源元信息（原地修改）。

    原 ``OttFederationProvider._decorate_with_repo_meta`` 的归属注入段
    原样上移：meta 为空时不做任何事；非 dict 条目跳过；``_repo_*``
    恒按 meta 缺省值覆盖（``repo_id`` / ``repo_name`` / ``repo_url`` /
    ``repo_trust_state`` 缺省 ``""``，``repo_max_entries`` 缺省 ``0``）；
    ``_source_label`` 按 meta ``source_label`` → 条目 ``source_label`` →
    条目 ``source_key`` → ``""`` 回退；``_source_type`` 按 meta
    ``source_type`` → 条目已有 ``_source_type`` → ``""`` 回退；
    ``_refresh_policy`` 仅当 meta 值为非 None 时写入（None 时保留
    条目已有值，不清除）；``_rights_license`` / ``_rights_provenance`` /
    ``_rights_status`` 仅当 meta 含 ``rights`` dict 时写入（D6，缺失键按
    license ``"unknown"`` / provenance ``""`` / status ``"active"`` 回退；
    meta 无 rights 时条目原值不动，保持旧调用兼容）。``_source_id`` 按 meta
    ``source_id`` → ``""`` 回退（ADR-465：hub 内源稳定 id，认领匹配键；
    旧快照无该字段时按无认领计）。
    """
    if not isinstance(meta, dict) or not meta:
        return
    # ADR-724：meta 全字段先清洗再原地写（容器/巨数/十万字不
    # 驻留、refresh_policy 拷贝断别名），entries 先物化防半截写。
    clean_meta = {
        "_repo_id": _identity(meta.get("repo_id", "")),
        "_repo_name": _display(meta.get("repo_name", ""), MAX_NAME_CHARS),
        "_repo_url": _identity(meta.get("repo_url", "")),
        "_repo_max_entries": _count(meta.get("repo_max_entries", 0)),
        "_repo_trust_state": _identity(meta.get("repo_trust_state", "")),
        "_source_id": _identity(meta.get("source_id")),
    }
    meta_label = _display(meta.get("source_label"), MAX_LABEL_CHARS)
    meta_source_type = _identity(meta.get("source_type"))
    clean_policy = _clean_policy(meta.get("refresh_policy"))
    rights = meta.get("rights")
    clean_rights = None
    if isinstance(rights, dict):
        clean_rights = {
            "_rights_license": _identity(rights.get("license")) or "unknown",
            "_rights_provenance": _display(
                rights.get("provenance"), MAX_DESCRIPTION_CHARS
            ),
            "_rights_status": _identity(rights.get("status")) or "active",
        }
    for e in _dict_items(entries):
        e.update(clean_meta)
        e["_source_label"] = (
            meta_label
            or _display(e.get("source_label"), MAX_LABEL_CHARS)
            or _display(e.get("source_key"), MAX_LABEL_CHARS)
        )
        e["_source_type"] = meta_source_type or _identity(e.get("_source_type"))
        if clean_policy is not None:
            e["_refresh_policy"] = dict(clean_policy)
        elif "_refresh_policy" in e:
            existing_policy = _clean_policy(e.get("_refresh_policy"))
            if existing_policy is None:
                del e["_refresh_policy"]
            else:
                e["_refresh_policy"] = existing_policy
        if clean_rights is not None:
            e.update(clean_rights)


def decorate_source_entries(
    entries: list[dict],
    authority: str,
    label: str,
    default_label: str,
) -> None:
    """为动态源客户端产出的条目补 authority 与 source_label（原地修改）。

    原 ``_ScriptClient.list_entries`` 与 ``_BridgeClient.list_entries``
    的装饰循环原样上移（两处此前逐字重复）：``authority`` 与
    ``_authority`` 恒覆盖；``source_label`` 按
    ``label or e.get("source_label", default_label)`` 口径——label
    非空时覆盖条目已有值，label 为空时保留条目已有值、缺失时
    回退 ``default_label``（脚本源为 ``"脚本源"``、桥接源为
    ``"桥接源"``）。与 ``decorate_entries`` 不同：后者仅在条目
    未声明时补写 ``authority``，且不写 ``source_label``，两者
    不得互相替代；下载 / 执行 / 网络与 ``_repo_*`` 归属注入
    仍在调用方。

    ADR-724：authority 非法整动作不写；非 dict 条目跳过不留
    半截装饰；label/default 只认有界展示串。
    """
    clean_authority = _identity(authority)
    if not clean_authority:
        return
    clean_label = _display(label, MAX_LABEL_CHARS)
    clean_default = _display(default_label, MAX_LABEL_CHARS)
    for e in _dict_items(entries):
        e["authority"] = clean_authority
        e["_authority"] = clean_authority
        e["source_label"] = (
            clean_label
            or _display(e.get("source_label"), MAX_LABEL_CHARS)
            or clean_default
        )


def rule_authority(repo_id: str, rule_id: str) -> str:
    """rule 源 authority：``rule:{repo_id}:{rule_id}``。

    原 ``OttFederationProvider._build_rule_client`` 与
    ``list_repos`` 的拼装口径原样上移：repo_id 为空时回退
    ``rule:{rule_id}``（含 repo_id 命名空间，防跨 repo 冲突）。
    身份字段非法（容器/超界）整串拒绝：rule_id 非法回空串、
    repo_id 非法按空计（ADR-724）。
    """
    clean_rule = _identity(rule_id)
    if not clean_rule:
        return ""
    clean_repo = _identity(repo_id)
    return f"rule:{clean_repo}:{clean_rule}" if clean_repo else f"rule:{clean_rule}"


def _manifest_source_authority(source: dict, repo_id: str) -> str:
    """单个 manifest 源的 authority（与 manifest_source_authorities 同口径）。

    ott-instance 取非空 authority；ott-rule 经 ``rule_authority`` 拼装；
    ott-script 按 URL 指纹（空 URL 回退 ``"script"``）；ott-bridge 按
    endpoint 指纹（空 endpoint 回退 ``"bridge"``）；未知类型与
    repository-ref 等无 authority 的源返回 ``""``（调用方据此跳过或
    仅用 label 展示）。供 ``manifest_source_authorities`` 与
    ``taken_down_sources`` 共用，口径改动只改这里。
    """
    if not isinstance(source, dict):
        return ""
    source_type = source.get("type")
    if source_type == "ott-instance":
        return _identity(source.get("authority", ""))
    if source_type == "ott-rule":
        return rule_authority(repo_id, source.get("rule_id", ""))
    if source_type == "ott-script":
        url = _identity(source.get("url", ""))
        return _script_authority(url) if url else "script"
    if source_type == "ott-bridge":
        endpoint = _identity(source.get("endpoint", ""))
        return _bridge_authority(endpoint) if endpoint else "bridge"
    return ""


def manifest_source_authorities(manifest: dict | None) -> list[str]:
    """manifest 中所有源的 authority 列表（按 sources 顺序）。

    原 ``OttFederationProvider.list_repos`` 的收集循环原样上移：
    manifest 为空时返回 []；ott-instance 只收非空 authority；
    ott-rule 只收非空 rule_id（经 ``rule_authority`` 拼装）；
    ott-script 按 URL 指纹（空 URL 时回退 ``"script"``）；
    ott-bridge 按 endpoint 指纹（空 endpoint 时回退 ``"bridge"``）；
    未知类型跳过。调用方传入的 manifest 须为已校验的 dict
    （与原调用点一致，sources 元素按 dict 计）。单源推导见
    ``_manifest_source_authority``（与 ``taken_down_sources`` 共用）。
    """
    if not isinstance(manifest, dict) or not manifest:
        return []
    authorities: list[str] = []
    repo_id = _identity(manifest.get("repo_id", ""))
    sources = manifest.get("sources", [])
    if not isinstance(sources, list):
        return []
    for source in sources[:MAX_MANIFEST_SOURCES]:
        if not isinstance(source, dict):
            continue
        auth = _manifest_source_authority(source, repo_id)
        if auth:
            authorities.append(auth)
    return authorities


def taken_down_sources(manifest: dict | None) -> list[dict]:
    """manifest 中被标记 taken-down 的源（按 sources 顺序，供订阅摘要展示）。

    D6 后续（ADR-424）：已下架源不建客户端、不服务条目，但订阅摘要
    的 ``authorities`` 仍按 manifest 全量计数——订阅行若无此字段，
    用户只看到条目组消失、看不到原因。每项 ``{"label", "authority"}``：
    只收 ``rights`` 为 dict 且 ``rights.status == "taken-down"`` 的源
    （缺 rights / 非 dict / 非法 status 一律按 active 计，与
    ``_build_clients`` 的防御口径一致）；label 回退链为 manifest
    ``label`` → authority → type；无 authority 的源（repository-ref /
    未知类型）仍列出，authority 为 ``""``。manifest 为空时返回 []；
    本函数不改动入参 manifest。
    """
    if not isinstance(manifest, dict) or not manifest:
        return []
    repo_id = _identity(manifest.get("repo_id", ""))
    result: list[dict] = []
    sources = manifest.get("sources", [])
    if not isinstance(sources, list):
        return []
    for source in sources[:MAX_MANIFEST_SOURCES]:
        if not isinstance(source, dict):
            continue
        rights = source.get("rights")
        if not isinstance(rights, dict) or rights.get("status") != "taken-down":
            continue
        authority = _manifest_source_authority(source, repo_id)
        label = (
            _display(source.get("label"), MAX_LABEL_CHARS)
            or authority
            or _display(source.get("type"), MAX_LABEL_CHARS)
        )
        result.append({"label": label, "authority": authority})
    return result


def authorities_of_repo(authority_meta: dict[str, dict], repo_id: str) -> list[str]:
    """该订阅源（repo_id）下的全部 authority（顺序与 meta 一致）。

    原 ``OttFederationProvider.authorities_of_repo`` 的过滤段原样上移：
    只比对 meta 的 ``repo_id`` 字段，缺省（无该键）按 ``None`` 计，
    与传入 repo_id 不等即跳过；客户端构建仍在调用方（调用方须
    先 ``_build_clients()`` 再传入本快照）。meta/值形状毒化不
    裸崩、authority 只认有界身份串（ADR-724）。
    """
    if not isinstance(authority_meta, dict):
        return []
    clean_repo = _identity(repo_id)
    return [
        authority
        for raw_authority, meta in list(authority_meta.items())[:_MAX_SCAN_ITEMS]
        if isinstance(meta, dict)
        and (authority := _identity(raw_authority))
        and _identity(meta.get("repo_id")) == clean_repo
        and clean_repo
    ]


def authority_repo_urls(authority_meta: dict[str, dict]) -> dict[str, str]:
    """authority → 所属订阅 url（只含传入 meta 中的条目）。

    原 ``OttFederationProvider.authority_repo_urls`` 原样上移；
    客户端构建仍在调用方。repo_url 只认有界身份串，容器不再
    str() 垃圾化（ADR-724）。
    """
    if not isinstance(authority_meta, dict):
        return {}
    return {
        authority: _identity(meta.get("repo_url", ""))
        for raw_authority, meta in list(authority_meta.items())[:_MAX_SCAN_ITEMS]
        if isinstance(meta, dict) and (authority := _identity(raw_authority))
    }


def repo_id_of_url(authority_meta: dict[str, dict], url: str) -> str:
    """订阅 url → repo_id（首个 ``repo_url`` 相等的 meta 胜出）。

    原 ``OttFederationProvider.repo_id_of_url`` 原样上移：无匹配
    返回 ``""``；匹配 meta 的 ``repo_id`` 缺省为空串；客户端构建
    仍在调用方。url/repo_id 只认有界身份串（ADR-724）。
    """
    if not isinstance(authority_meta, dict):
        return ""
    clean_url = _identity(url)
    if not clean_url:
        return ""
    for meta in list(authority_meta.values())[:_MAX_SCAN_ITEMS]:
        if isinstance(meta, dict) and _identity(meta.get("repo_url")) == clean_url:
            return _identity(meta.get("repo_id", ""))
    return ""


def blocked_content_hashes(raw: object) -> set[str]:
    """配置的屏蔽 content_hash 集。

    原 ``OttFederationProvider._blocked_content_hashes`` 原样上移：
    配置值非 list 时为空集；只收非空字符串（空串、非字符串一律
    丢弃），重复值经 set 去重。配置读取仍在调用方，本函数只算
    “给定配置值下”的集合。hash 只认有界身份串、扫描有界
    （ADR-724）。
    """
    if not isinstance(raw, list):
        return set()
    return {clean for item in raw[:_MAX_SCAN_ITEMS] if (clean := _identity(item))}


def preview_repository_refs(manifest: dict | None) -> list[dict]:
    """directory manifest 的 repository-ref 源摘要列表（供添加订阅预览）。

    原 ``OttFederationProvider.preview_manifest`` 的 refs 推导原样上移：
    只收 ``type == "repository-ref"`` 的 dict 源；``label`` 为空时
    回退 url。manifest 为空或 sources 非 list 时返回 []。
    ADR-724：url 只认有界身份串、label 展示截断、tags 走
    capped_tags（字符串 tags 不再逐字展开冒充标签列表）。
    """
    if not isinstance(manifest, dict) or not manifest:
        return []
    sources = manifest.get("sources", [])
    if not isinstance(sources, list):
        return []
    refs: list[dict] = []
    for source in sources[:MAX_MANIFEST_SOURCES]:
        if not isinstance(source, dict) or source.get("type") != "repository-ref":
            continue
        url = _identity(source.get("url", ""))
        refs.append(
            {
                "url": url,
                "label": _display(source.get("label"), MAX_LABEL_CHARS) or url,
                "tags": capped_tags(source.get("tags")),
            }
        )
    return refs


def preview_manifest_summary(
    manifest: dict, url: str, repositories: list[dict]
) -> dict:
    """预览 manifest 的返回摘要 dict（供添加订阅预览）。

    原 ``OttFederationProvider.preview_manifest`` 的返回组装原样上移：
    ``error`` 恒为空串（失败路径仍在调用方，调用方须先确认
    manifest 非空再调本函数）；``type`` 缺省 ``"repository"``；
    ``source_count`` 只计 dict 源。ADR-724：字段形状清洗、
    maintainer/repositories 有界拷贝断别名，manifest 非 dict
    按空摘要计不裸崩。
    """
    clean_manifest = manifest if isinstance(manifest, dict) else {}
    raw_sources = clean_manifest.get("sources", [])
    sources = (
        [s for s in raw_sources[:MAX_MANIFEST_SOURCES] if isinstance(s, dict)]
        if isinstance(raw_sources, list)
        else []
    )
    maintainer = clean_manifest.get("maintainer", {})
    return {
        "url": _identity(url),
        "error": "",
        "type": _identity(clean_manifest.get("type")) or "repository",
        "name": _display(clean_manifest.get("name"), MAX_NAME_CHARS),
        "description": _display(
            clean_manifest.get("description"), MAX_DESCRIPTION_CHARS
        ),
        "license": _display(clean_manifest.get("license"), MAX_LABEL_CHARS),
        "maintainer": _bounded_copy(maintainer) if isinstance(maintainer, dict) else {},
        "repo_id": _identity(clean_manifest.get("repo_id", "")),
        "source_count": len(sources),
        "repositories": [
            _bounded_copy(repo)
            for repo in _dict_items(repositories, MAX_MANIFEST_SOURCES)
        ],
    }


def repo_summary(
    url: str,
    enabled: bool,
    trust_state: str,
    added_at: str,
    manifest: dict | None,
    pinned_ref: str = "",
) -> dict:
    """单个订阅源的 list_repos 摘要 dict（供 UI 订阅管理使用）。

    原 ``OttFederationProvider.list_repos`` 的逐订阅组装原样上移：
    disabled 订阅不拉取 manifest（调用方须在 enabled 为 False 时
    传 manifest=None，本函数直接按禁用分支组装，不读 manifest）；
    启用订阅先算不兼容原因（manifest 为空时原因恒为 None）：
    manifest 非空且不兼容 → 不兼容分支（loaded True、authorities
    与 instance_count 恒空/零，且不含 maintainer / license /
    updated_at / unsupported_sources 键，与原分支键集一致）；
    其余走正常分支（loaded 标志 manifest 是否非空、拉取失败时
    error 为“加载失败”、unsupported_sources 只收非 generic-http
    的 ott-bridge 源的 label / bridge_kind 回退、instance_count
    只计 ott-instance 源）。``taken_down_sources`` 四分支恒在
    （禁用 / 不兼容 / 拉取失败分支为空 list；正常分支按
    ``taken_down_sources(manifest)`` 计，供「我的订阅」展示已下架
    源，见 ADR-424）。本函数不改动入参 manifest。
    """
    # ADR-724：enabled 只认真 True（"false" 不冒充启用）、字段
    # 形状清洗、maintainer 拷贝断别名、sources 非 dict 不裸崩。
    clean_url = _identity(url)
    clean_trust = _identity(trust_state)
    clean_added = _display(added_at, 128)
    clean_pinned = _identity(pinned_ref)
    clean_manifest = manifest if isinstance(manifest, dict) and manifest else None
    if enabled is not True:
        return {
            "url": clean_url,
            "enabled": False,
            "trust_state": clean_trust,
            "added_at": clean_added,
            "pinned_ref": clean_pinned,
            "loaded": False,
            "name": "",
            "description": "",
            "maintainer": {},
            "license": "",
            "updated_at": "",
            "repo_id": "",
            "authorities": [],
            "taken_down_sources": [],
            "instance_count": 0,
            "error": None,
            "incompatible_reason": None,
            "unsupported_sources": [],
        }
    reason = repo_incompatibility(clean_manifest) if clean_manifest else None
    if clean_manifest is not None and reason is not None:
        return {
            "url": clean_url,
            "enabled": True,
            "trust_state": clean_trust,
            "added_at": clean_added,
            "pinned_ref": clean_pinned,
            "loaded": True,
            "name": _display(clean_manifest.get("name"), MAX_NAME_CHARS),
            "description": _display(
                clean_manifest.get("description"), MAX_DESCRIPTION_CHARS
            ),
            "repo_id": _identity(clean_manifest.get("repo_id", "")),
            "authorities": [],
            "taken_down_sources": [],
            "instance_count": 0,
            "error": None,
            "incompatible_reason": reason,
        }
    raw_sources = clean_manifest.get("sources", []) if clean_manifest else []
    sources = (
        [src for src in raw_sources[:MAX_MANIFEST_SOURCES] if isinstance(src, dict)]
        if isinstance(raw_sources, list)
        else []
    )
    unsupported_sources = [
        _display(source.get("label"), MAX_LABEL_CHARS)
        or _display(source.get("bridge_kind"), MAX_LABEL_CHARS)
        for source in sources
        if source.get("type") == "ott-bridge"
        and source.get("bridge_kind") != "generic-http"
    ]
    maintainer = clean_manifest.get("maintainer", {}) if clean_manifest else {}
    return {
        "url": clean_url,
        "enabled": True,
        "trust_state": clean_trust,
        "added_at": clean_added,
        "pinned_ref": clean_pinned,
        "loaded": clean_manifest is not None,
        "name": _display(clean_manifest.get("name"), MAX_NAME_CHARS)
        if clean_manifest
        else "",
        "description": _display(
            clean_manifest.get("description"), MAX_DESCRIPTION_CHARS
        )
        if clean_manifest
        else "",
        "maintainer": _bounded_copy(maintainer) if isinstance(maintainer, dict) else {},
        "license": _display(clean_manifest.get("license"), MAX_LABEL_CHARS)
        if clean_manifest
        else "",
        "updated_at": _display(clean_manifest.get("updated_at"), 128)
        if clean_manifest
        else "",
        "repo_id": _identity(clean_manifest.get("repo_id", ""))
        if clean_manifest
        else "",
        "authorities": manifest_source_authorities(clean_manifest),
        "taken_down_sources": taken_down_sources(clean_manifest),
        "instance_count": sum(
            1 for src in sources if src.get("type") == "ott-instance"
        ),
        "error": None if clean_manifest else "加载失败",
        "incompatible_reason": reason,
        "unsupported_sources": unsupported_sources,
    }


def slice_local_segment(
    content: str,
    entry_id: str,
    revision_id: str,
    segment_index: int,
    segment_size: int = 1000,
    snap_boundary: Callable[[str, int, int], int] | None = None,
) -> dict | None:
    """对已取到的全文做本地分段切片（rule / script / bridge 源共用）。

    原 ``_SourceClientBase.get_segment`` 的切片段原样上移：
    ``segment_size`` 小于 1 时按 1 计；``start`` 按
    ``(segment_index - 1) * segment_size`` 计；``char_count`` /
    ``start_char`` / ``end_char`` 按 Python 字符数（非字节数）计；
    内容哈希为分段内容 UTF-8 编码的 sha256，带 ``sha256:`` 前缀；
    ``total_chars`` 为全文字符数。空内容或切片为空时返回 None
    （区别于“成功但 0 条”的空列表语义，调用方据此视为无此分段）。

    ADR-659：调用方可注入 ``snap_boundary(content, pos, cap)``
    把段界吸附到字素簇界（``cap = segment_size - 1`` 保段非空、
    各段拼回全文）；``start_char`` / ``end_char`` 随实际切片
    如实报告。ott_sdk 零依赖，吸附口径由调用方注入。不注入时
    与旧口径逐字一致。

    ADR-724：content 只认 str（孤立代理换 U+FFFD）、index/size
    只认真 int 并钳界（字符串/bool 不裸崩、巨数不物化天文
    start）、snap 回包只认真 int 且钳回 [0, 全长]、snap 抛错
    按未吸附计。segment_index ≤0 的 Python 切片口径保留。
    """
    if not isinstance(content, str) or not content:
        return None
    clean_content = content.encode("utf-8", errors="replace").decode("utf-8")
    if not isinstance(segment_index, int) or isinstance(segment_index, bool):
        return None
    index = min(max(segment_index, -(10**9)), 10**9)
    seg_size = (
        min(max(segment_size, 1), 16 * 1024 * 1024)
        if isinstance(segment_size, int) and not isinstance(segment_size, bool)
        else 1000
    )
    start = (index - 1) * seg_size
    end = start + seg_size
    if callable(snap_boundary) and seg_size > 1:
        for is_start, pos in ((True, start), (False, end)):
            if pos <= 0:
                continue
            try:
                snapped = snap_boundary(clean_content, pos, seg_size - 1)
            except Exception:  # noqa: BLE001 - 吸附回调毒化按未吸附计
                continue
            if isinstance(snapped, int) and not isinstance(snapped, bool):
                clamped = min(max(snapped, 0), len(clean_content))
                if is_start:
                    start = clamped
                else:
                    end = clamped
    segment_content = clean_content[start:end]
    if not segment_content:
        return None
    return {
        "entry_id": _identity(entry_id),
        "revision_id": _identity(revision_id),
        "index": index,
        "start_char": start,
        "end_char": start + len(segment_content),
        "char_count": len(segment_content),
        "content_hash": "sha256:"
        + hashlib.sha256(segment_content.encode("utf-8")).hexdigest(),
        "content": segment_content,
        "total_chars": len(clean_content),
    }


def aggregate_materialized(
    results: Iterable[tuple[str, list[dict] | None]],
) -> tuple[list[str], list[str], list[dict]]:
    """多源物化结果分类与聚合（list_all_entries / refresh_source 共用）。

    原 ``OttFederationProvider.list_all_entries`` 循环与
    ``refresh_source`` 单源分支原样上移：结果为 None 的源计入
    失败（区别于“成功但 0 条”，空列表仍计入成功）；其余源的
    条目按结果顺序依次拼接，返回（成功 authority、失败
    authority、聚合条目）三元组。去重与屏蔽过滤仍由调用方的
    ``finalize_entries`` 在聚合后统一做。

    ADR-724：results/条目容器冒充不逐字展开——entries 非
    list/tuple（含 str/dict）计失败、非 dict 条目丢弃、
    authority 只认有界身份串、畸形结果项跳过、扫描有界。
    """
    ok_authorities: list[str] = []
    failed_authorities: list[str] = []
    all_entries: list[dict] = []
    if isinstance(results, (str, bytes, dict)) or results is None:
        return ok_authorities, failed_authorities, all_entries
    try:
        iterator = iter(results)
    except TypeError:
        return ok_authorities, failed_authorities, all_entries
    scanned = 0
    for item in iterator:
        scanned += 1
        if scanned > _MAX_SCAN_ITEMS:
            break
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            continue
        authority = _identity(item[0])
        if not authority:
            continue
        entries = item[1]
        if entries is None or not isinstance(entries, (list, tuple)):
            failed_authorities.append(authority)
            continue
        ok_authorities.append(authority)
        all_entries.extend(
            entry for entry in entries[:_MAX_SCAN_ITEMS] if isinstance(entry, dict)
        )
    return ok_authorities, failed_authorities, all_entries


def _blocked_set(blocked: Container[str]) -> set[str]:
    """屏蔽集清洗：str 不逐字/子串冒充集合（ADR-724）。"""
    if isinstance(blocked, (str, bytes)) or blocked is None:
        return set()
    if isinstance(blocked, dict):
        items = list(blocked)[:_MAX_SCAN_ITEMS]
    else:
        try:
            items = list(blocked)[:_MAX_SCAN_ITEMS]  # type: ignore[arg-type]
        except TypeError:
            return set()
    return {clean for item in items if (clean := _identity(item))}


def is_blocked_detail(detail: dict | None, blocked: Container[str]) -> bool:
    """详情是否被屏蔽：非空详情且其 content_hash 在屏蔽集中。

    原 ``OttFederationProvider.get_entry`` 与 ``get_segment`` 的
    屏蔽分支原样上移（两处此前逐字重复）：None 详情不计屏蔽
    （调用方先按“无此条目 / 无此分段”返回 None，本函数只答
    “命中屏蔽清单否”）；屏蔽集读取仍在调用方。detail 非 dict、
    content_hash 非有界身份串、blocked 为 str 均不命中
    （ADR-724）。
    """
    if not isinstance(detail, dict):
        return False
    content_hash = _identity(detail.get("content_hash"))
    return bool(content_hash) and content_hash in _blocked_set(blocked)


def finalize_entries(entries: list[dict], blocked: Container[str]) -> list[dict]:
    """去重 + 屏蔽 content_hash 过滤（list_all_entries / 物化共用）。

    原 ``OttFederationProvider._finalize`` 原样上移：content_hash
    在屏蔽集中的条目丢弃；其余按 ``_authority:entry_id`` 首次胜出
    去重，顺序不变，返回新列表（入参条目本身不复制、不改动）。
    ADR-724：非 dict 条目丢弃、去重键只认有界身份串、blocked
    为 str 不子串冒充、entries 容器冒充不逐字展开。
    """
    blocked_set = _blocked_set(blocked)
    seen: dict[str, dict] = {}
    for e in _dict_items(entries):
        content_hash = _identity(e.get("content_hash"))
        if content_hash and content_hash in blocked_set:
            continue
        key = f"{_identity(e.get('_authority'))}:{_identity(e.get('entry_id'))}"
        if key in seen:
            continue
        seen[key] = e
    return list(seen.values())


def find_entry_by_id(entries: list[dict] | None, entry_id: str) -> dict | None:
    """按 entry_id 从客户端产出中查找单条。

    原 ``_SourceClientBase.get_entry`` 查找循环原样上移
    （rule / script / bridge 三类客户端共用同一基类方法）：
    产出为 None（源不可用）→ None；按顺序首个
    ``entry_id`` 相等者胜出；无命中 → None。只读查找，
    入参条目本身不复制、不改动。非 dict 条目跳过、entry_id
    只认有界身份串（ADR-724）。
    """
    clean_id = _identity(entry_id)
    if not clean_id:
        return None
    for e in _dict_items(entries):
        if _identity(e.get("entry_id")) == clean_id:
            return e
    return None


def instance_cache_suffix(authority: str) -> str:
    """实例缓存目录后缀：authority 的 sha256 指纹前 12 位。

    原 ``OttFederationProvider._instance_cache_dir`` 的指纹段
    原样上移：authority 按 UTF-8 编码取 sha256 hexdigest
    前 12 位（与快照存储 ``authority_dir_name`` 的口径数值
    相同，但命名空间不同：此处只服务 ``instances/`` 下的
    instance 缓存目录，不复用快照目录名函数，避免两类
    目录的命名空间在语义上耦合）。目录拼接与
    ``registry_cache_dir()`` 读取仍在调用方。非 str/超界
    authority 按空串计（ADR-724，空串旧口径保留）。
    """
    clean = authority if isinstance(authority, str) else ""
    if len(clean) > 4096:
        clean = ""
    return hashlib.sha256(clean.encode("utf-8", errors="replace")).hexdigest()[:12]


__all__ = [
    "CLIENT_FEATURES",
    "CLIENT_OTT_CORE_VERSION",
    "aggregate_materialized",
    "apply_repo_meta",
    "authorities_of_repo",
    "blocked_content_hashes",
    "authority_repo_urls",
    "compare_versions",
    "declared_refresh_policy",
    "declared_script_api_level",
    "declared_script_network",
    "declared_script_secrets",
    "decorate_entries",
    "decorate_source_entries",
    "endpoint_profiles",
    "finalize_entries",
    "find_entry_by_id",
    "instance_cache_suffix",
    "is_blocked_detail",
    "manifest_source_authorities",
    "merge_instance_endpoints",
    "normalize_bridge_response",
    "normalize_endpoint_profile",
    "order_endpoint_urls",
    "preview_manifest_summary",
    "preview_repository_refs",
    "repo_id_of_url",
    "repo_incompatibility",
    "repo_summary",
    "rule_authority",
    "satisfies_ott_core",
    "slice_local_segment",
    "sort_endpoints_by_priority",
    "taken_down_sources",
]
