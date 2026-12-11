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
import re
from collections.abc import Callable, Container, Iterable

from .limits import (
    MAX_BRIDGE_ENTRIES,
    MAX_CATEGORY_CHARS,
    MAX_NAME_CHARS,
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


def compare_versions(a: str, b: str) -> int:
    """比较 dotted 版本号：a > b 返回 1，a < b 返回 -1，相等返回 0。"""
    a_parts = tuple(int(p) for p in a.split("."))
    b_parts = tuple(int(p) for p in b.split("."))
    if a_parts > b_parts:
        return 1
    if a_parts < b_parts:
        return -1
    return 0


def satisfies_ott_core(constraint: str, version: str) -> bool:
    """版本约束是否满足：非法约束一律 False（不抛异常）。"""
    match = _VERSION_CONSTRAINT_RE.match(constraint.strip())
    if match is None:
        return False
    op, required = match.groups()
    cmp_result = compare_versions(version, required)
    return _VERSION_OPERATIONS[op or ""](cmp_result)


def repo_incompatibility(manifest: dict) -> str | None:
    """repo manifest 与本客户端的不兼容原因；兼容返回 None。

    只看 ``requires.ott_core``（版本约束）与 ``requires.client_features``
    （缺失能力列表）；``requires`` 非 dict 时视为无声明，直接兼容。
    """
    requires = manifest.get("requires")
    if not isinstance(requires, dict):
        return None
    ott_core = requires.get("ott_core")
    if (
        isinstance(ott_core, str)
        and ott_core
        and not satisfies_ott_core(ott_core, CLIENT_OTT_CORE_VERSION)
    ):
        return f"需要 OTT Core {ott_core}，客户端为 {CLIENT_OTT_CORE_VERSION}"
    features = requires.get("client_features")
    if isinstance(features, list):
        missing = sorted(
            f for f in features if isinstance(f, str) and f and f not in CLIENT_FEATURES
        )
        if missing:
            return f"缺少客户端能力: {', '.join(missing)}"
    return None


def declared_script_secrets(source: dict) -> list[str]:
    """提取 manifest 脚本源声明的 permissions.secrets（容错，缺省为空）。

    信任边界：仅 manifest 声明的凭据名会传给沙箱，脚本无法自行请求任意凭据。
    """
    permissions = source.get("permissions")
    if not isinstance(permissions, dict):
        return []
    raw = permissions.get("secrets")
    if not isinstance(raw, list):
        return []
    return [s for s in raw if isinstance(s, str) and s]


def declared_script_network(source: dict) -> list[str]:
    """提取 manifest 脚本源声明的 permissions.network 域名白名单（容错，缺省为空）。

    空 → 沙箱内一切 http(s) 请求被拒（deny-by-default）。
    """
    permissions = source.get("permissions")
    if not isinstance(permissions, dict):
        return []
    raw = permissions.get("network")
    if not isinstance(raw, list):
        return []
    return [h for h in raw if isinstance(h, str) and h.strip()]


def declared_script_api_level(source: dict) -> int | None:
    """提取 manifest 脚本源声明的 rights.min_api_level（容错，缺省 None）。

    None → 无版本门槛；高于客户端 CLIENT_API_LEVEL 的脚本被跳过。
    """
    rights = source.get("rights")
    if not isinstance(rights, dict):
        return None
    level = rights.get("min_api_level")
    if isinstance(level, int) and not isinstance(level, bool) and level > 0:
        return level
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
    raw = source.get("refresh")
    if not isinstance(raw, dict):
        rule = source.get("rule")
        if isinstance(rule, dict):
            raw = rule.get("schedule")
    if not isinstance(raw, dict):
        return None
    mode = raw.get("mode")
    if mode not in _REFRESH_MODE_INTERVALS:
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
    if isinstance(data.get("entries"), list):
        raw_items = data["entries"]
    else:
        raw_items = [data]
    entries: list[dict] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        content = content.strip()
        if max_content_bytes:
            # 按 UTF-8 字节数安全截断（避免切片落在多字节字符中间）
            encoded = content.encode("utf-8")
            if len(encoded) > max_content_bytes:
                content = encoded[:max_content_bytes].decode("utf-8", errors="ignore")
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
    """
    return sorted(endpoints, key=lambda e: e.get("priority", 1))


def endpoint_profiles(endpoints: list[dict]) -> dict[str, str | None]:
    """从 endpoint 列表构建 url → profile 声明映射。

    原 ``_InstanceClient.__init__`` 的 profiles 循环原样上移：空 url
    跳过、同 url 只取首次出现（调用方传入的已是 priority 排序后
    的列表，故首现即最高 priority 的声明）。
    """
    profiles: dict[str, str | None] = {}
    for ep in endpoints:
        url = ep.get("url", "")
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
    不改动（端点 dict 对象共用），调用方以切片赋值写回自有列表
    并用返回映射更新 ``_profiles``，客户端构造与缓存读写仍在
    调用方。

    有意保留的边界口径（仅边缘输入，勿“修正”）：
    - ``seen`` 只按合并前已有的 url 建表，循环内不补：incoming
      内重复出现的新 url 会两次追加，profile 以后一次为准；
    - 已有 url 的 incoming 条目整体跳过，其 profile 声明不覆盖
      已有映射；
    - url 按 ``ep.get("url")`` 原样取键（缺失时为 None），与原
      分支一致，不在此处跳过空 url。
    """
    merged = list(existing_endpoints)
    seen = {e.get("url") for e in existing_endpoints}
    new_profiles: dict[object, str | None] = {}
    for ep in incoming_endpoints:
        url = ep.get("url")
        if url not in seen:
            merged.append(ep)
            new_profiles[url] = normalize_endpoint_profile(ep.get("profile"))
    return sorted(merged, key=lambda e: e.get("priority", 1)), new_profiles


def order_endpoint_urls(
    endpoints: list[dict], failure_counts: dict[str, int]
) -> list[str]:
    """按健康度排序的端点 URL：失败次数少的优先，同次数按 priority。

    原 ``_InstanceClient._ordered_urls`` 的排序段原样上移：空 url
    跳过、未记录失败的 url 按 0 次计、重复 url 按原样保留（与原
    pairs 列表一致）；失败计数本身仍由调用方在锁内维护，本函数
    只读传入的快照。
    """
    pairs = []
    for ep in endpoints:
        url = ep.get("url", "")
        if not url:
            continue
        pairs.append((failure_counts.get(url, 0), ep.get("priority", 1), url))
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
    """
    for e in entries:
        if isinstance(e, dict):
            e["_authority"] = authority
            if source_type and not e.get("_source_type"):
                e["_source_type"] = source_type
            if not e.get("authority"):
                e["authority"] = authority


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
    if not meta:
        return
    for e in entries:
        if isinstance(e, dict):
            e["_repo_id"] = meta.get("repo_id", "")
            e["_repo_name"] = meta.get("repo_name", "")
            e["_repo_url"] = meta.get("repo_url", "")
            e["_repo_max_entries"] = meta.get("repo_max_entries", 0)
            e["_repo_trust_state"] = meta.get("repo_trust_state", "")
            e["_source_label"] = (
                meta.get("source_label")
                or e.get("source_label")
                or e.get("source_key")
                or ""
            )
            e["_source_type"] = meta.get("source_type") or e.get("_source_type", "")
            # ADR-465：hub 内源稳定 id（认领匹配键），缺失即 ""（无认领）。
            e["_source_id"] = meta.get("source_id") or ""
            if meta.get("refresh_policy") is not None:
                e["_refresh_policy"] = meta.get("refresh_policy")
            rights = meta.get("rights")
            if isinstance(rights, dict):
                license_ = rights.get("license")
                e["_rights_license"] = (
                    license_ if isinstance(license_, str) and license_ else "unknown"
                )
                provenance = rights.get("provenance")
                e["_rights_provenance"] = (
                    provenance if isinstance(provenance, str) and provenance else ""
                )
                status = rights.get("status")
                e["_rights_status"] = (
                    status if isinstance(status, str) and status else "active"
                )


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
    """
    for e in entries:
        e["authority"] = authority
        e["_authority"] = authority
        e["source_label"] = label or e.get("source_label", default_label)


def rule_authority(repo_id: str, rule_id: str) -> str:
    """rule 源 authority：``rule:{repo_id}:{rule_id}``。

    原 ``OttFederationProvider._build_rule_client`` 与
    ``list_repos`` 的拼装口径原样上移：repo_id 为空时回退
    ``rule:{rule_id}``（含 repo_id 命名空间，防跨 repo 冲突）。
    """
    return f"rule:{repo_id}:{rule_id}" if repo_id else f"rule:{rule_id}"


def _manifest_source_authority(source: dict, repo_id: str) -> str:
    """单个 manifest 源的 authority（与 manifest_source_authorities 同口径）。

    ott-instance 取非空 authority；ott-rule 经 ``rule_authority`` 拼装；
    ott-script 按 URL 指纹（空 URL 回退 ``"script"``）；ott-bridge 按
    endpoint 指纹（空 endpoint 回退 ``"bridge"``）；未知类型与
    repository-ref 等无 authority 的源返回 ``""``（调用方据此跳过或
    仅用 label 展示）。供 ``manifest_source_authorities`` 与
    ``taken_down_sources`` 共用，口径改动只改这里。
    """
    source_type = source.get("type")
    if source_type == "ott-instance":
        auth = source.get("authority", "")
        return auth if isinstance(auth, str) else ""
    if source_type == "ott-rule":
        rule_id = source.get("rule_id", "")
        return rule_authority(repo_id, rule_id) if rule_id else ""
    if source_type == "ott-script":
        url = source.get("url", "")
        return _script_authority(url) if url else "script"
    if source_type == "ott-bridge":
        endpoint = source.get("endpoint", "")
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
    if not manifest:
        return []
    authorities: list[str] = []
    repo_id = manifest.get("repo_id", "")
    for source in manifest.get("sources", []):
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
    if not manifest:
        return []
    repo_id = manifest.get("repo_id", "")
    result: list[dict] = []
    for source in manifest.get("sources", []):
        if not isinstance(source, dict):
            continue
        rights = source.get("rights")
        if not isinstance(rights, dict) or rights.get("status") != "taken-down":
            continue
        authority = _manifest_source_authority(source, repo_id)
        label = source.get("label") or authority or source.get("type") or ""
        result.append({"label": str(label), "authority": authority})
    return result


def authorities_of_repo(authority_meta: dict[str, dict], repo_id: str) -> list[str]:
    """该订阅源（repo_id）下的全部 authority（顺序与 meta 一致）。

    原 ``OttFederationProvider.authorities_of_repo`` 的过滤段原样上移：
    只比对 meta 的 ``repo_id`` 字段，缺省（无该键）按 ``None`` 计，
    与传入 repo_id 不等即跳过；客户端构建仍在调用方（调用方须
    先 ``_build_clients()`` 再传入本快照）。
    """
    return [a for a, m in authority_meta.items() if m.get("repo_id") == repo_id]


def authority_repo_urls(authority_meta: dict[str, dict]) -> dict[str, str]:
    """authority → 所属订阅 url（只含传入 meta 中的条目）。

    原 ``OttFederationProvider.authority_repo_urls`` 原样上移：
    ``repo_url`` 缺省为空串并经 ``str()`` 转换（与原 ``str(m.get(...))``
    口径一致）；客户端构建仍在调用方。
    """
    return {a: str(m.get("repo_url", "")) for a, m in authority_meta.items()}


def repo_id_of_url(authority_meta: dict[str, dict], url: str) -> str:
    """订阅 url → repo_id（首个 ``repo_url`` 相等的 meta 胜出）。

    原 ``OttFederationProvider.repo_id_of_url`` 原样上移：无匹配
    返回 ``""``；匹配 meta 的 ``repo_id`` 缺省为空串；客户端构建
    仍在调用方。
    """
    for m in authority_meta.values():
        if m.get("repo_url") == url:
            return m.get("repo_id", "")
    return ""


def blocked_content_hashes(raw: object) -> set[str]:
    """配置的屏蔽 content_hash 集。

    原 ``OttFederationProvider._blocked_content_hashes`` 原样上移：
    配置值非 list 时为空集；只收非空字符串（空串、非字符串一律
    丢弃），重复值经 set 去重。配置读取仍在调用方，本函数只算
    “给定配置值下”的集合。
    """
    if not isinstance(raw, list):
        return set()
    return {h for h in raw if isinstance(h, str) and h}


def preview_repository_refs(manifest: dict | None) -> list[dict]:
    """directory manifest 的 repository-ref 源摘要列表（供添加订阅预览）。

    原 ``OttFederationProvider.preview_manifest`` 的 refs 推导原样上移：
    只收 ``type == "repository-ref"`` 的 dict 源；``url`` 经 ``str()``
    转换（缺省空串），``label`` 为空时回退 url，``tags`` 非 list
    时为空 list（原 ``list(s.get("tags", []) or [])`` 口径：None 与
    空值均为空 list；字符串 tags 按字符展开的原口径保留——调用方
    传入的 manifest 须为已校验的 dict，与原调用点一致）。manifest
    为空或 sources 非 list 时返回 []（原调用点 sources 恒为校验后
    的 list，此分支仅为纯函数容错）。
    """
    if not manifest:
        return []
    sources = manifest.get("sources", [])
    if not isinstance(sources, list):
        return []
    return [
        {
            "url": str(s.get("url", "")),
            "label": str(s.get("label", "") or s.get("url", "")),
            "tags": list(s.get("tags", []) or []),
        }
        for s in sources
        if isinstance(s, dict) and s.get("type") == "repository-ref"
    ]


def preview_manifest_summary(
    manifest: dict, url: str, repositories: list[dict]
) -> dict:
    """预览 manifest 的返回摘要 dict（供添加订阅预览）。

    原 ``OttFederationProvider.preview_manifest`` 的返回组装原样上移：
    ``error`` 恒为空串（失败路径仍在调用方，调用方须先确认
    manifest 非空再调本函数）；``type`` 缺省 ``"repository"``；
    ``source_count`` 只计 dict 源（与原
    ``[s for s in manifest.get("sources", []) if isinstance(s, dict)]``
    口径一致，非 dict 源不计）；``repositories`` 按传入原样贴回
    （通常为 ``preview_repository_refs(manifest)`` 的结果）。
    本函数不改动入参 manifest 与 repositories。
    """
    sources = [s for s in manifest.get("sources", []) if isinstance(s, dict)]
    return {
        "url": url,
        "error": "",
        "type": manifest.get("type", "repository"),
        "name": manifest.get("name", ""),
        "description": manifest.get("description", ""),
        "license": manifest.get("license", ""),
        "maintainer": manifest.get("maintainer", {}),
        "repo_id": manifest.get("repo_id", ""),
        "source_count": len(sources),
        "repositories": repositories,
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
    if not enabled:
        return {
            "url": url,
            "enabled": False,
            "trust_state": trust_state,
            "added_at": added_at,
            "pinned_ref": pinned_ref,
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
    reason = repo_incompatibility(manifest) if manifest else None
    if manifest is not None and reason is not None:
        return {
            "url": url,
            "enabled": enabled,
            "trust_state": trust_state,
            "added_at": added_at,
            "pinned_ref": pinned_ref,
            "loaded": True,
            "name": manifest.get("name", ""),
            "description": manifest.get("description", ""),
            "repo_id": manifest.get("repo_id", ""),
            "authorities": [],
            "taken_down_sources": [],
            "instance_count": 0,
            "error": None,
            "incompatible_reason": reason,
        }
    unsupported_sources = [
        str(source.get("label") or source.get("bridge_kind") or "")
        for source in (manifest or {}).get("sources", [])
        if source.get("type") == "ott-bridge"
        and source.get("bridge_kind") != "generic-http"
    ]
    return {
        "url": url,
        "enabled": enabled,
        "trust_state": trust_state,
        "added_at": added_at,
        "pinned_ref": pinned_ref,
        "loaded": manifest is not None,
        "name": manifest.get("name", "") if manifest else "",
        "description": manifest.get("description", "") if manifest else "",
        "maintainer": manifest.get("maintainer", {}) if manifest else {},
        "license": manifest.get("license", "") if manifest else "",
        "updated_at": manifest.get("updated_at", "") if manifest else "",
        "repo_id": manifest.get("repo_id", "") if manifest else "",
        "authorities": manifest_source_authorities(manifest),
        "taken_down_sources": taken_down_sources(manifest),
        "instance_count": (
            sum(
                1
                for s in manifest.get("sources", [])
                if s.get("type") == "ott-instance"
            )
            if manifest
            else 0
        ),
        "error": None if manifest else "加载失败",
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

    有意保留的边界口径（仅边缘输入，勿“修正”）：
    - ``segment_index`` 不做下限校验：小于等于 1 以外的取值按
      Python 切片原语义走（可能切出空分段并返回 None）；吸附
      只作用于正的 ``start`` / ``end``，不改变这一口径；
    - 入参 ``content`` 非空但非字符串时不做类型归一化，与原
      调用点（``entry.get("content", "")`` 的返回值）口径一致。
    """
    if not content:
        return None
    seg_size = max(1, segment_size)
    start = (segment_index - 1) * seg_size
    end = start + seg_size
    if snap_boundary is not None and seg_size > 1:
        if start > 0:
            start = snap_boundary(content, start, seg_size - 1)
        if end > 0:
            end = snap_boundary(content, end, seg_size - 1)
    segment_content = content[start:end]
    if not segment_content:
        return None
    return {
        "entry_id": entry_id,
        "revision_id": revision_id,
        "index": segment_index,
        "start_char": start,
        "end_char": start + len(segment_content),
        "char_count": len(segment_content),
        "content_hash": "sha256:"
        + hashlib.sha256(segment_content.encode("utf-8")).hexdigest(),
        "content": segment_content,
        "total_chars": len(content),
    }


def aggregate_materialized(
    results: Iterable[tuple[str, list[dict] | None]],
) -> tuple[list[str], list[str], list[dict]]:
    """多源物化结果分类与聚合（list_all_entries / refresh_source 共用）。

    原 ``OttFederationProvider.list_all_entries`` 循环与
    ``refresh_source`` 单源分支原样上移：结果为 None 的源计入
    失败（区别于“成功但 0 条”，空列表仍计入成功）；其余源的
    条目按结果顺序依次拼接，返回（成功 authority、失败
    authority、聚合条目）三元组。入参条目本身不复制、不改动，
    返回的新列表只含原条目对象引用；去重与屏蔽过滤仍由调用方
    的 ``finalize_entries`` 在聚合后统一做（与原顺序一致：
    refresh_source 的单源结果已在 materialize 内 finalize 过，
    聚合本身不再重复 finalize）。
    """
    ok_authorities: list[str] = []
    failed_authorities: list[str] = []
    all_entries: list[dict] = []
    for authority, entries in results:
        if entries is None:
            failed_authorities.append(authority)
            continue
        ok_authorities.append(authority)
        all_entries.extend(entries)
    return ok_authorities, failed_authorities, all_entries


def is_blocked_detail(detail: dict | None, blocked: Container[str]) -> bool:
    """详情是否被屏蔽：非空详情且其 content_hash 在屏蔽集中。

    原 ``OttFederationProvider.get_entry`` 与 ``get_segment`` 的
    屏蔽分支原样上移（两处此前逐字重复）：None 详情不计屏蔽
    （调用方先按“无此条目 / 无此分段”返回 None，本函数只答
    “命中屏蔽清单否”）；缺失 content_hash 时取 None，不命中
    字符串屏蔽集；屏蔽集读取仍在调用方。

    有意保留的边界口径（仅边缘输入，勿“修正”）：
    - 本函数不做 None 详情的“视为不存在”合并：调用方仍先
      判 None 再判屏蔽，与原两分支顺序一致；
    - detail 非 dict 时沿用原 ``.get`` 口径（调用方传入的
      详情恒为 dict，此处不另加容错分支）。
    """
    # ADR-706：content_hash 容器对 set 做 in 判定抛 TypeError
    # （unhashable）；只认 str，非 str 不命中屏蔽集。
    if detail is None:
        return False
    content_hash = detail.get("content_hash")
    return isinstance(content_hash, str) and content_hash in blocked


def finalize_entries(entries: list[dict], blocked: Container[str]) -> list[dict]:
    """去重 + 屏蔽 content_hash 过滤（list_all_entries / 物化共用）。

    原 ``OttFederationProvider._finalize`` 原样上移：content_hash
    在屏蔽集中的条目丢弃；其余按 ``_authority:entry_id`` 首次胜出
    去重，顺序不变，返回新列表（入参条目本身不复制、不改动）。
    """
    seen: dict[str, dict] = {}
    for e in entries:
        content_hash = e.get("content_hash")
        if isinstance(content_hash, str) and content_hash in blocked:
            continue
        key = f"{e.get('_authority', '')}:{e.get('entry_id', '')}"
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
    入参条目本身不复制、不改动；条目非 dict 时沿用原
    ``.get`` 口径（调用方产出的条目恒为 dict，此处不另
    加容错分支）。
    """
    if entries is None:
        return None
    for e in entries:
        if e.get("entry_id") == entry_id:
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
    ``registry_cache_dir()`` 读取仍在调用方。
    """
    return hashlib.sha256(authority.encode("utf-8")).hexdigest()[:12]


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
