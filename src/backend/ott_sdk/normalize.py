"""OTT SDK：通用归一化 / 脱敏纯核心（Phase 3b-part11）。

边界与 ott_sdk 其余模块相同：仅标准库（hashlib / pathlib /
urllib.parse），无 Qt、无应用配置、无网络（含 DNS 解析）、无日志、
无 httpx、无 bs4、无子进程。

本机原先在 ``integration/ott_normalization.py``，语义现收敛于此，
原文件只剩薄转发；调用方（ott_cached_fetcher / ott_client /
ott_federation_provider / ott_repo_manifest / ott_rule_interpreter /
ott_script_client / smart_router / update_checker）行为零改动。

有意保留的边界口径（仅边缘输入，勿“修正”）：
- ``_script_authority`` / ``_bridge_authority``：指纹取 sha256 前 12 hex，
  命名空间前缀分别为 ``script:`` / ``bridge:``。
- ``local_path_from_file_uri``：仅处理 ``/C:...`` 形 Windows 盘符前缀，
  其余路径原样转 Path（含 ``file://host/path`` 时 host 被丢弃，与原实现一致）；
  路径段做百分号解码（ADR-743：``Path.as_uri()`` 生成的空格/CJK/#
  编码必须能原样读回，否则空格/CJK 安装目录下内置源读不到文件）。
- ``to_jsdelivr_url``：仅当 URL 以 ``https://raw.githubusercontent.com/``
  开头且剩余段 ≥4 段（owner/repo/ref/path）时映射，否则返回 None。
- ``is_valid_ipfs_cid`` / ``ipfs_gateway_urls`` / ``ipfs_path_from_github_url``
  （ADR-463，第四镜像通道）：CIDv0 须为 46 字符 base58btc、解码后 34 字节
  且为 sha2-256 multihash（``0x12 0x20`` + 32 字节摘要）；CIDv1 须为
  multibase base32（``b`` 开头）、解码后首字节 ``0x01``、codec 仅接受
  dag-pb（``0x70``）/ raw（``0x55``）、multihash 仅接受 sha2-256（``0x12``）/
  sha2-512（``0x13``）且摘要长度与声明一致、全长恰好耗尽。网关只用公开只读
  网关（ipfs.io / dweb.link / cf-ipfs.com），不引入账号与付费服务；
  仓内路径只从 GitHub raw / jsDelivr 形 URL 派生，其余 URL 不映射。
- ``normalize_repo_subscription_url``（ADR-850/851）：GitHub 仓库
  主页/clone/blob/tree、Gitee/GitLab blob/tree 地址确定性转
  raw manifest 地址，其余原样。
- ``classify_repo_subscription_url``（ADR-853）：拖入/粘贴分流
  判定——可转的仓库地址或已是 manifest 形回规范形，其余回空。
- ``redact_url``：仅保留 scheme://hostname，端口、路径、查询、片段一律
  丢弃；无 scheme 或无 hostname 时返回 ``<invalid-url>``。
- ``safe_int``：bool 一律回 default（``int(True)==1`` 属于意外接受）；
  str 经 ``int()`` 直转，抛错回 default；其余类型回 default；结果钳
  ±10^15（ADR-705：巨数/超长数字串不透传下游）。
- ``normalize_summary`` / ``normalize_source`` 远端形状（ADR-705）：
  文本只认 str（容器不 ``str()`` 垃圾化），身份字段超 4096 回空不
  截断（防碰撞），计数钳 [0, 10^15]，content_mode 只认
  inline/segmented 其余回 inline，authority 非法回调用方 authority。
- ``normalize_detail`` / ``normalize_segment``（ADR-706）：详情/分段
  不再远端原样透传——只留协议已知字段并逐字段清洗（与 summary
  同口径），error 信封 / content 非 str / 正文超 16M 字按候选
  失败回 None（调用方继续试下一 profile/端点）；合法详情/分段
  字段逐字不变，未知字段丢弃（防未知嵌套对象无界透传下游）。
- ``clean_identity`` / ``clean_text``（ADR-707）：身份/展示清洗
  单点公开化，脚本/桥接/规则条目生产者拼装期共用，非法回
  调用方 fallback（内容 hash / 协议缺省），不 str() 垃圾化。
- ``normalize_summary`` / ``normalize_source``：字段形状固定，char_count
  与 charCount 双写同值，tags 非 list 时回 []，缺失字段回空串/0。
  摘要另透传 ``author`` / ``license`` / ``source``（D4-part2，ADR-421）：
  hub texts/ 的静态 profile 摘要自带三字段，旧源缺失时回空串，不影响
  既有形状；权利展示只读，不参与信任判定。
"""

from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

from .limits import (
    MAX_CATEGORY_CHARS,
    MAX_DESCRIPTION_CHARS,
    MAX_LABEL_CHARS,
    MAX_NAME_CHARS,
    MAX_PREVIEW_CHARS,
    capped_tags,
    truncate_text,
)


def _authority_fingerprint(value: object) -> str:
    """authority 指纹：非 str/孤立代理按空串计，不裸崩（ADR-724）。"""
    text = value if isinstance(value, str) else ""
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:12]


def _script_authority(url: str) -> str:
    """脚本 authority：``script:{sha256(url)[:12]}``。

    以脚本 URL 指纹做命名空间，防不同脚本产出同 entry_id 被 dedupe 吞掉。
    与 ott-instance / ott-rule 命名空间隔离。
    """
    return f"script:{_authority_fingerprint(url)}"


def _bridge_authority(endpoint: str) -> str:
    """桥接 authority：``bridge:{sha256(endpoint)[:12]}``。

    以 bridge endpoint 指纹做命名空间，防不同桥接源产出同 entry_id 被 dedupe
    吞掉。与 ott-instance / ott-rule / ott-script 命名空间隔离。
    """
    return f"bridge:{_authority_fingerprint(endpoint)}"


def local_path_from_file_uri(url: str) -> Path:
    """将 file:// URI 转为本地路径（兼容 Windows 盘符）。

    ADR-724：非 str/含 NUL 回 Path(".")，不裸崩、不驻留毒路径。
    ADR-743：路径段百分号解码——``Path.as_uri()`` 把空格/CJK/#/%/?
    全部编码，不解码则空格/CJK 目录下的文件永远读不到（解码后
    含 NUL 同样回 Path(".")，防 %00 毒路径）。
    """
    if not isinstance(url, str) or "\x00" in url:
        return Path(".")
    try:
        path = unquote(urlparse(url).path)
    except (ValueError, OSError):
        return Path(".")
    if "\x00" in path:
        return Path(".")
    if len(path) >= 3 and path[0] == "/" and path[1].isalpha() and path[2] == ":":
        path = path[1:]
    return Path(path)


def to_jsdelivr_url(url: str) -> str | None:
    """raw.githubusercontent.com/{owner}/{repo}/{ref}/{path} → cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{path}。

    用于主地址请求失败时的 CDN 降级：GitHub raw 直连在国内网络常超时
    （2026-08-13 实测 HTTP 000），jsDelivr 实测稳定可达。非 GitHub raw URL
    返回 None（不降级）。
    """
    prefix = "https://raw.githubusercontent.com/"
    if not isinstance(url, str) or not url.startswith(prefix):
        return None
    parts = url[len(prefix) :].split("/", 3)
    if len(parts) < 4:
        return None
    owner, repo, ref, path = parts
    # ADR-724：空段/穿越段/控制字符不映射，防拼出畸形 CDN URL。
    if not owner or not repo or not ref or not path:
        return None
    if _has_unsafe_url_chars(url) or ".." in path.split("/"):
        return None
    return f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{path}"


# GitHub 仓库地址 → manifest raw 地址（ADR-850）：用户从浏览器/
# git clone 处复制到的多是仓库主页/clone/blob 地址，此前添加
# 订阅只认以 ott-repo.json 结尾的地址，主页地址被拒并反问
# 「是不是仓库主页地址」——能确定性转换的形态直接转，不让
# 用户自己拼 raw 地址。主页/clone 形默认分支未知，用 HEAD
# （GitHub API download_url 同形，服务端解析默认分支）；
# blob/tree 形带显式 ref，原样保留。转换结果是
# raw.githubusercontent.com 形，jsDelivr 降级与 tag 钉扎
# （ADR-416）随之可用。非 GitHub/形态不确定（releases 等
# 子页、保留路径、查询串带路径语义）一律原样返回，交
# 调用方既有校验拒绝，不猜。
# Gitee/GitLab（ADR-851）：只转带显式 ref 的 blob/tree 形——
# Gitee raw 没有 HEAD 写法（须写分支名，2026-12-19 查证），
# 主页/clone 形默认分支未知不猜 master；GitLab 项目可嵌套
# 子组，主页形分不清组与项目，只认 /-/ 标记后的 blob/tree。
# blob 形以 ott-repo.json 结尾、旧校验会放行，但抓回的是
# HTML 文件页不是 raw JSON，转换后才真能订阅。
_GITHUB_RESERVED_OWNERS = frozenset(
    {
        "about",
        "account",
        "collections",
        "contact",
        "customer-stories",
        "dashboard",
        "enterprise",
        "events",
        "explore",
        "features",
        "gist",
        "import",
        "issues",
        "join",
        "login",
        "logout",
        "marketplace",
        "new",
        "notifications",
        "orgs",
        "pricing",
        "pulls",
        "readme",
        "search",
        "security",
        "settings",
        "signup",
        "site",
        "sponsors",
        "team",
        "topics",
        "trending",
        "users",
    }
)
_GITHUB_OWNER_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?")
_GITHUB_REPO_RE = re.compile(r"[A-Za-z0-9._-]+")
_GITHUB_REF_RE = re.compile(r"[A-Za-z0-9._~+@-]+")
_GITHUB_PATH_SEG_RE = re.compile(r"[A-Za-z0-9._~+@%()-]+")
_GITEE_RESERVED_OWNERS = frozenset(
    {"about", "api", "explore", "help", "login", "search", "signup"}
)
_GITEE_OWNER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_GITLAB_QUERY_RE = re.compile(r"ref_type=(?:heads|tags)")
_GITLAB_FRAGMENT_RE = re.compile(r"L[0-9]+(?:-L[0-9]+)?")


def _github_owner_repo(owner: str, repo: str) -> tuple[str, str] | None:
    if repo.endswith(".git"):
        repo = repo[:-4]
    if owner.lower() in _GITHUB_RESERVED_OWNERS:
        return None
    if not _GITHUB_OWNER_RE.fullmatch(owner) or len(owner) > 39:
        return None
    if repo in ("", ".", "..") or not _GITHUB_REPO_RE.fullmatch(repo):
        return None
    if len(repo) > 100:
        return None
    return owner, repo


def _blob_tree_raw(raw: str, kind: str, rest: list[str]) -> str | None:
    """blob/tree 段 → raw manifest 地址，形态不对回 None。

    blob 须以 ott-repo.json 结尾（ref + 路径原样保留）；tree
    在 ref[/子目录] 后补 ott-repo.json。ref/路径段字符口径与
    ADR-850 一致：穿越段与非常规字符不转。
    """
    if kind == "blob" and len(rest) >= 2 and rest[-1] == "ott-repo.json":
        ref, path = rest[0], rest[1:]
        if not _GITHUB_REF_RE.fullmatch(ref) or ref in (".", ".."):
            return None
        if any(
            seg in (".", "..") or not _GITHUB_PATH_SEG_RE.fullmatch(seg) for seg in path
        ):
            return None
        return f"{raw}/{ref}/" + "/".join(path)
    if kind == "tree" and rest:
        ref, subdir = rest[0], rest[1:]
        if not _GITHUB_REF_RE.fullmatch(ref) or ref in (".", ".."):
            return None
        if any(
            seg in (".", "..") or not _GITHUB_PATH_SEG_RE.fullmatch(seg)
            for seg in subdir
        ):
            return None
        suffix = ("/" + "/".join(subdir)) if subdir else ""
        return f"{raw}/{ref}{suffix}/ott-repo.json"
    return None


def normalize_repo_subscription_url(url: object) -> str:
    """仓库主页/clone/blob/tree 地址 → raw manifest 地址。

    认的形态：GitHub（ADR-850）
    ``https://github.com/{owner}/{repo}``
    （www/http/.git/尾斜杠/``?tab=``/``#`` 锚点同认）、
    ``git@github.com:{owner}/{repo}[.git]``、
    ``ssh://git@github.com/{owner}/{repo}[.git]``、
    ``.../blob/{ref}/{path}/ott-repo.json``、
    ``.../tree/{ref}[/{subdir}]``；Gitee/GitLab（ADR-851）
    只认带显式 ref 的 blob/tree 形（主页/clone 默认分支
    未知不猜），GitLab 项目路径可嵌套子组、认 ``/-/``
    标记，``?ref_type=heads|tags`` 与行号锚点丢弃。其余
    输入原样返回（非 str 回空串），不抛异常。
    """
    if not isinstance(url, str) or not url or len(url) > 4096:
        return url if isinstance(url, str) else ""
    if _has_unsafe_url_chars(url):
        return url
    text = url.strip()
    # clone 形：git@github.com:owner/repo[.git]
    if text.startswith("git@github.com:"):
        parts = text[len("git@github.com:") :].strip("/").split("/")
        if len(parts) == 2:
            pair = _github_owner_repo(parts[0], parts[1])
            if pair:
                owner, repo = pair
                return (
                    f"https://raw.githubusercontent.com/{owner}/{repo}"
                    "/HEAD/ott-repo.json"
                )
        return url
    try:
        parsed = urlparse(text)
    except ValueError:
        return url
    host = (parsed.hostname or "").lower()
    if host not in ("github.com", "www.github.com", "gitee.com", "gitlab.com"):
        return url
    if parsed.password or (
        parsed.username and not (parsed.scheme == "ssh" and parsed.username == "git")
    ):
        return url
    try:
        if parsed.port is not None:
            return url
    except ValueError:
        return url
    segments = [seg for seg in parsed.path.split("/") if seg]
    if host in ("gitee.com", "gitlab.com"):
        if parsed.scheme not in ("http", "https"):
            return url
        if host == "gitee.com":
            if parsed.query or parsed.fragment or len(segments) < 4:
                return url
            owner, repo = segments[0], segments[1]
            if (
                owner.lower() in _GITEE_RESERVED_OWNERS
                or not _GITEE_OWNER_RE.fullmatch(owner)
                or len(owner) > 64
                or repo in ("", ".", "..")
                or not _GITHUB_REPO_RE.fullmatch(repo)
                or len(repo) > 100
            ):
                return url
            raw = f"https://gitee.com/{owner}/{repo}/raw"
            return _blob_tree_raw(raw, segments[2], segments[3:]) or url
        # GitLab：/-/ 之前是项目路径（可嵌套子组，至少两段），
        # 之后是 blob/tree + ref + 路径。
        if "-" not in segments:
            return url
        mark = segments.index("-")
        project, tail = segments[:mark], segments[mark + 1 :]
        if len(project) < 2 or len(tail) < 2:
            return url
        if any(
            seg in (".", "..") or not _GITHUB_REPO_RE.fullmatch(seg) or len(seg) > 255
            for seg in project
        ):
            return url
        if parsed.query and not _GITLAB_QUERY_RE.fullmatch(parsed.query):
            return url
        if parsed.fragment and not _GITLAB_FRAGMENT_RE.fullmatch(parsed.fragment):
            return url
        raw = "https://gitlab.com/" + "/".join(project) + "/-/raw"
        return _blob_tree_raw(raw, tail[0], tail[1:]) or url
    if parsed.scheme == "ssh":
        if parsed.username not in (None, "git") or len(segments) != 2:
            return url
        pair = _github_owner_repo(segments[0], segments[1])
        if not pair:
            return url
        owner, repo = pair
        return f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/ott-repo.json"
    if parsed.scheme not in ("http", "https") or len(segments) < 2:
        return url
    pair = _github_owner_repo(segments[0], segments[1])
    if not pair:
        return url
    owner, repo = pair
    raw = f"https://raw.githubusercontent.com/{owner}/{repo}"
    if len(segments) == 2:
        # 主页形：?tab=readme / #readme 之类展示参数直接丢弃。
        return f"{raw}/HEAD/ott-repo.json"
    if parsed.query or parsed.fragment:
        return url
    return _blob_tree_raw(raw, segments[2], segments[3:]) or url


# 已是 manifest 形的订阅地址（ADR-853）：与添加订阅对话框
# _urlValidationError 同口径——https 须有主机段、file 可无
# 主机段，路径以 ott-repo.json 结尾（尾斜杠先去掉）。
_MANIFEST_URL_RE = re.compile(
    r"^(?:https://[^/]+/(?:.*/)?ott-repo\.json"
    r"|file://(?:[^/]+)?/(?:.*/)?ott-repo\.json)$"
)


def classify_repo_subscription_url(url: object) -> str:
    """文本是不是可订阅的仓库/manifest 地址（ADR-853）。

    拖入/粘贴分流的判定口径：能被
    ``normalize_repo_subscription_url`` 确定性转成 manifest
    地址的仓库主页/clone/blob/tree 形，或本身已是 manifest
    形（https/file 以 ott-repo.json 结尾），返回规范形；
    其余（普通链接、图片地址、任意文本）回空串。整串判定：
    前后空白先去掉，串内空白/控制字符/超长一律不认——
    一段正文里夹着仓库链接不冒充订阅意图。
    """
    if not isinstance(url, str):
        return ""
    text = url.strip()
    if not text or len(text) > 4096 or _has_unsafe_url_chars(text):
        return ""
    normalized = normalize_repo_subscription_url(text)
    if normalized != text and normalized.endswith("/ott-repo.json"):
        return normalized
    candidate = text.rstrip("/")
    if _MANIFEST_URL_RE.fullmatch(candidate):
        return candidate
    return ""


# IPFS 第四镜像通道（ADR-463）：公开只读网关，不引入账号与付费服务。
# CID 指向仓库树的目录快照；网关 URL 形如
# ``https://<gateway>/ipfs/<cid>/<仓内相对路径>``，与 jsDelivr 映射同款
# ——由 URL 派生、不走配置，遵循 to_jsdelivr_url 的先例。
DEFAULT_IPFS_GATEWAYS: tuple[str, ...] = (
    "https://ipfs.io",
    "https://dweb.link",
    "https://cf-ipfs.com",
)

_UNSAFE_URL_CHARS = re.compile(r"[\s\\\x00-\x1f\x7f\ud800-\udfff]")


def _has_unsafe_url_chars(value: str) -> bool:
    return bool(_UNSAFE_URL_CHARS.search(value))


_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B32_ALPHABET = set("abcdefghijklmnopqrstuvwxyz234567")


def _b58_decode(value: str) -> bytes | None:
    """base58btc 解码；非法字符返回 None（前导 '1' 计零字节）。"""
    number = 0
    for ch in value:
        digit = _B58_ALPHABET.find(ch)
        if digit < 0:
            return None
        number = number * 58 + digit
    pad = len(value) - len(value.lstrip("1"))
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    return b"\x00" * pad + raw


def _read_varint(data: bytes, offset: int) -> tuple[int, int] | None:
    """读一个 unsigned varint；截断/超长返回 None。"""
    value = 0
    shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
        if shift > 63:
            return None
    return None


def is_valid_ipfs_cid(cid: object) -> bool:
    """校验一个 IPFS CID（CIDv0 / CIDv1）。

    CIDv0：46 字符 base58btc，解码后恰为 34 字节 sha2-256 multihash
    （``0x12 0x20`` + 32 字节摘要）。CIDv1：multibase base32（``b`` 开头），
    解码后首字节 ``0x01``、codec 仅 dag-pb（``0x70``）/ raw（``0x55``）、
    multihash 仅 sha2-256（``0x12``）/ sha2-512（``0x13``），且摘要长度与
    声明一致、全长恰好耗尽。非法输入一律返回 False，不抛异常。
    """
    # ADR-724：合法 CID 长度有界（sha2-512 CIDv1 约 113 字），
    # 巨串在 base32 解码物化前拒绝。
    if not isinstance(cid, str) or not cid or len(cid) > 128:
        return False
    if cid.startswith("Qm") and len(cid) == 46:
        raw = _b58_decode(cid)
        return raw is not None and len(raw) == 34 and raw[0] == 0x12 and raw[1] == 0x20
    if cid.startswith("baf"):
        body = cid[1:]
        if any(ch not in _B32_ALPHABET for ch in body):
            return False
        try:
            raw = base64.b32decode(body + "=" * (-len(body) % 8), casefold=True)
        except Exception:
            return False
        if not raw or raw[0] != 0x01:  # pragma: no cover - ADR-550 已证不可达
            return False
        parsed = _read_varint(raw, 1)
        if parsed is None:
            return False
        codec, offset = parsed
        if codec not in (0x70, 0x55):
            return False
        parsed = _read_varint(raw, offset)
        if parsed is None:
            return False
        mh_code, offset = parsed
        if mh_code not in (0x12, 0x13):
            return False
        parsed = _read_varint(raw, offset)
        if parsed is None:
            return False
        mh_len, offset = parsed
        digest_ok = (mh_code == 0x12 and mh_len == 32) or (
            mh_code == 0x13 and mh_len == 64
        )
        return digest_ok and offset + mh_len == len(raw)
    return False


def ipfs_gateway_urls(cid: str, path: str = "") -> list[str]:
    """CID + 仓内相对路径 → 各公开网关的候选 URL（非法 CID 返回 []）。

    ``path`` 为空即仓库树根（目录 CID 本身）；非空时拼到 CID 之后。
    顺序即 ``DEFAULT_IPFS_GATEWAYS`` 顺序，调用方按序尝试。
    """
    if not is_valid_ipfs_cid(cid):
        return []
    # ADR-724：path 只认有界相对路径，穿越/查询/片段注入拒绝。
    if not isinstance(path, str) or len(path) > 4096:
        return []
    if path and (
        _has_unsafe_url_chars(path)
        or "?" in path
        or "#" in path
        or ".." in path.strip("/").split("/")
    ):
        return []
    suffix = f"/ipfs/{cid}"
    if path.strip("/"):
        suffix += "/" + path.strip("/")
    return [gateway + suffix for gateway in DEFAULT_IPFS_GATEWAYS]


def ipfs_path_from_github_url(url: str) -> str | None:
    """从 GitHub raw / jsDelivr 形 URL 取仓内相对路径。

    ``https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}`` 或
    ``https://cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{path}`` → ``{path}``；
    恰到 ref 根（无 path 段）返回 ``""``；其余 URL 返回 None（无法映射到
    仓库树，不走 IPFS 通道）。与 ``to_jsdelivr_url`` 同款前缀解析。
    """
    if not isinstance(url, str):
        return None
    raw_prefix = "https://raw.githubusercontent.com/"
    if _has_unsafe_url_chars(url):
        return None
    if url.startswith(raw_prefix):
        parts = url[len(raw_prefix) :].split("/", 3)
        if len(parts) < 3 or not all(parts[:3]):
            return None
        result = parts[3] if len(parts) == 4 else ""
    elif url.startswith("https://cdn.jsdelivr.net/gh/"):
        parts = url[len("https://cdn.jsdelivr.net/gh/") :].split("/", 2)
        if len(parts) < 2 or "@" not in parts[1] or not parts[0]:
            return None
        repo, _, ref = parts[1].partition("@")
        if not repo or not ref:
            return None
        result = parts[2] if len(parts) == 3 else ""
    else:
        return None
    # ADR-724：仓内路径不含穿越段，防调用方拼本地路径逃逸。
    if ".." in result.split("/"):
        return None
    return result


def redact_url(url: str) -> str:
    """日志脱敏：仅保留 scheme://host，丢弃路径与查询参数。

    ADR-724：非 str/超长 scheme/host 回 invalid，异常回显有界。
    """
    if not isinstance(url, str):
        return "<invalid-url>"
    try:
        parsed = urlparse(url)
    except (ValueError, OSError):
        return "<invalid-url>"
    if (
        not parsed.scheme
        or len(parsed.scheme) > 32
        or not parsed.hostname
        or len(parsed.hostname) > 253
    ):
        return "<invalid-url>"
    return f"{parsed.scheme}://{parsed.hostname}"


# ADR-705：远端形状值域（防毒化封顶，非业务配额；与 ADR-704 同口径）。
MAX_COUNT = 10**15
MAX_IDENTITY_CHARS = 4096


def _clean_default(default: object) -> int:
    """safe_int 的 default 本身清洗：真 int 钳界，其余回 0（ADR-724）。"""
    if isinstance(default, bool) or not isinstance(default, int):
        return 0
    return min(max(default, -MAX_COUNT), MAX_COUNT)


def safe_int(value: str | int | bool | None, default: int = 0) -> int:
    fallback = _clean_default(default)
    if isinstance(value, bool):
        return fallback
    if isinstance(value, int):
        return min(max(value, -MAX_COUNT), MAX_COUNT)
    if isinstance(value, str):
        # ADR-724：只认 ASCII 十进制（容忍首尾空白/正负号）；
        # 下划线/非 ASCII 数字不冒充，长零串按数值 0 计
        # （此前超 16 位一律贴界，长零串误报 MAX_COUNT）。
        text = value.strip()
        if not re.fullmatch(r"[+-]?[0-9]+", text):
            return fallback
        digits = text.lstrip("+-").lstrip("0") or "0"
        if len(digits) > 16:
            return -MAX_COUNT if text.startswith("-") else MAX_COUNT
        return min(max(int(text), -MAX_COUNT), MAX_COUNT)
    return fallback


def _count(value: object) -> int:
    """计数字段：safe_int 后钳 [0, MAX_COUNT]（负字数/段数无意义）。"""
    return min(max(safe_int(value), 0), MAX_COUNT)  # type: ignore[arg-type]


_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")


def _replace_surrogates(value: str) -> str:
    """孤立代理换 U+FFFD，防下游 utf-8 编码裸崩（ADR-724）。"""
    if _LONE_SURROGATE_RE.search(value):
        return _LONE_SURROGATE_RE.sub("\ufffd", value)
    return value


def _clean_max_chars(max_chars: object) -> int | None:
    if isinstance(max_chars, bool) or not isinstance(max_chars, int):
        return None
    return min(max(max_chars, 0), 1024 * 1024)


def _text(value: object, max_chars: int, fallback: str = "") -> str:
    """展示文本只认 str（容器不 str() 垃圾化），截断到上限。

    ADR-724：上限毒化回 fallback；fallback 本身清洗；
    孤立代理换 U+FFFD。
    """
    clean_fallback = _replace_surrogates(fallback) if isinstance(fallback, str) else ""
    cap = _clean_max_chars(max_chars)
    if cap is None:
        return clean_fallback
    if not isinstance(value, str) or not value:
        return truncate_text(clean_fallback, cap)
    return truncate_text(_replace_surrogates(value), cap)


def _identity(value: object) -> str:
    """身份字段：非空 str 且不超界才保留原样（超界回空，不截断防碰撞）。

    ADR-724：含 NUL/孤立代理的身份整串拒绝。
    """
    if not isinstance(value, str) or not value.strip():
        return ""
    if "\x00" in value or _LONE_SURROGATE_RE.search(value):
        return ""
    return value if len(value) <= MAX_IDENTITY_CHARS else ""


def clean_identity(value: object, fallback: str = "") -> str:
    """身份字段清洗单点（ADR-707）：非法/超界回 fallback，不 str() 垃圾化。

    脚本/桥接等条目生产者在拼装期共用：entry_id 非法时回内容 hash
    派生值、source_key/revision 非法时回协议缺省，而不是先 str()
    成垃圾串再让 normalize_summary 清成空串丢身份。
    ADR-724：fallback 本身同样清洗，毒化 fallback 不驻留。
    """
    return _identity(value) or _identity(fallback)


def clean_text(value: object, max_chars: int, fallback: str = "") -> str:
    """展示文本清洗单点（ADR-707）：只认 str，容器/数字回 fallback。"""
    return _text(value, max_chars, fallback)


def normalize_summary(entry: dict, authority: str) -> dict:
    # ADR-724：entry/authority 毒化不裸崩、不驻留容器身份。
    if not isinstance(entry, dict):
        entry = {}
    authority = _identity(authority)
    char_count = _count(entry.get("char_count", entry.get("charCount", 0)))
    content_mode = entry.get("content_mode")
    return {
        "entry_id": _identity(entry.get("entry_id")),
        "title": _text(entry.get("title"), MAX_NAME_CHARS),
        "preview": _text(entry.get("preview"), MAX_PREVIEW_CHARS),
        "source_key": _identity(entry.get("source_key")),
        "source_label": _text(entry.get("source_label"), MAX_LABEL_CHARS),
        "charCount": char_count,
        "char_count": char_count,
        "fetched_at": _text(entry.get("fetched_at", entry.get("updated_at")), 128),
        "category": _text(entry.get("category"), MAX_CATEGORY_CHARS),
        "tags": capped_tags(entry.get("tags")),
        "content_mode": content_mode
        if content_mode in ("inline", "segmented")
        else "inline",
        "current_revision_id": _identity(entry.get("current_revision_id")),
        "segment_count": _count(entry.get("segment_count")),
        "segment_size_hint": _count(entry.get("segment_size_hint")),
        "authority": _identity(entry.get("authority")) or authority,
        # 权利字段透传（D4-part2，ADR-421）：hub texts/ 摘要自带，旧源缺失回空串。
        "author": _text(entry.get("author"), MAX_NAME_CHARS),
        "license": _text(entry.get("license"), MAX_LABEL_CHARS),
        "source": _text(entry.get("source"), MAX_DESCRIPTION_CHARS),
    }


def normalize_source(source: dict) -> dict:
    if not isinstance(source, dict):
        source = {}
    char_count = _count(source.get("char_count", source.get("charCount", 0)))
    source_key = _identity(source.get("source_key"))
    return {
        "id": safe_int(source.get("id")),
        "source_key": source_key,
        "label": _text(source.get("label"), MAX_LABEL_CHARS, source_key),
        "description": _text(source.get("description"), MAX_DESCRIPTION_CHARS),
        "char_count": char_count,
        "charCount": char_count,
        "category": _text(source.get("category"), MAX_CATEGORY_CHARS),
        "entry_count": _count(source.get("entry_count")),
        "tags": capped_tags(source.get("tags")),
        "rights_summary": _text(source.get("rights_summary"), MAX_DESCRIPTION_CHARS),
        "updated_at": _text(source.get("updated_at"), 128),
    }


# ADR-706：详情/分段正文封顶（与响应体 16 MiB 上限同量级，
# 防毒化口径非业务配额；segmented 长文走分段不走 inline 全文）。
MAX_CONTENT_CHARS = 16 * 1024 * 1024

_DETAIL_TEXT_FIELDS = {
    "title": MAX_NAME_CHARS,
    "author": MAX_NAME_CHARS,
    "preview": MAX_PREVIEW_CHARS,
    "source_label": MAX_LABEL_CHARS,
    "license": MAX_LABEL_CHARS,
    "category": MAX_CATEGORY_CHARS,
    "source": MAX_DESCRIPTION_CHARS,
    "rights_summary": MAX_DESCRIPTION_CHARS,
    "fetched_at": 128,
    "updated_at": 128,
}
_DETAIL_IDENTITY_FIELDS = (
    "entry_id",
    "source_key",
    "current_revision_id",
    "revision_id",
    "content_hash",
)
_DETAIL_COUNT_FIELDS = ("segment_count", "segment_size_hint")


def _is_error_envelope(data: dict) -> bool:
    """Service Profile error 信封：有 error 且无 str 正文即失败候选。"""
    return "error" in data and not isinstance(data.get("content"), str)


def normalize_detail(data: object, authority: str = "") -> dict | None:
    """条目详情归一：已知字段清洗，未知字段丢弃，非法候选回 None。

    segmented 详情合法地省略 content，故缺 content 不判失败；
    content 在场却非 str / 超上限、error 信封、非 dict 才回
    None 让调用方试下一候选（此前 error 信封被当详情返回，
    上层只报「条目无内容」且不再试 static/镜像）。
    """
    if not isinstance(data, dict) or _is_error_envelope(data):
        return None
    if "content" in data:
        content = data["content"]
        if not isinstance(content, str) or len(content) > MAX_CONTENT_CHARS:
            return None
    result: dict = {}
    for field in _DETAIL_IDENTITY_FIELDS:
        if field in data:
            result[field] = _identity(data[field])
    for field, cap in _DETAIL_TEXT_FIELDS.items():
        if field in data:
            result[field] = _text(data[field], cap)
    if "char_count" in data or "charCount" in data:
        char_count = _count(data.get("char_count", data.get("charCount", 0)))
        result["char_count"] = char_count
        result["charCount"] = char_count
    for field in _DETAIL_COUNT_FIELDS:
        if field in data:
            result[field] = _count(data[field])
    if "tags" in data:
        result["tags"] = capped_tags(data["tags"])
    if "content_mode" in data:
        mode = data["content_mode"]
        result["content_mode"] = mode if mode in ("inline", "segmented") else "inline"
    if "authority" in data:
        result["authority"] = _identity(data["authority"]) or _identity(authority)
    if "content" in data:
        result["content"] = _replace_surrogates(data["content"])
    return result


def normalize_segment(
    data: object,
    entry_id: str = "",
    revision_id: str = "",
    segment_index: int = 0,
) -> dict | None:
    """分段归一：content 必须为有界 str，其余已知字段清洗。

    身份/index 缺失或非法时回请求方给出的值（与静态分段本地
    拼装 build_static_segment 同口径）；计数钳 [0, 10^15]，
    end_char 小于 start_char 时按 start+len(content) 修正。
    """
    if not isinstance(data, dict) or _is_error_envelope(data):
        return None
    content = data.get("content")
    if not isinstance(content, str) or len(content) > MAX_CONTENT_CHARS:
        return None
    content = _replace_surrogates(content)
    # ADR-724：请求方回落身份/index 同样清洗，毒化不驻留。
    entry_id = _identity(entry_id)
    revision_id = _identity(revision_id)
    segment_index = (
        min(max(segment_index, 0), MAX_COUNT)
        if isinstance(segment_index, int) and not isinstance(segment_index, bool)
        else 0
    )
    index = _count(data.get("index", segment_index))
    if index <= 0:
        index = segment_index if segment_index > 0 else index
    start = _count(data.get("start_char"))
    end = _count(data.get("end_char", start + len(content)))
    if end <= start and content:
        end = start + len(content)
    result: dict = {
        "entry_id": _identity(data.get("entry_id")) or entry_id,
        "revision_id": _identity(data.get("revision_id")) or revision_id,
        "index": index,
        "start_char": start,
        "end_char": end,
        "char_count": _count(data["char_count"])
        if "char_count" in data
        else len(content),
        "content_hash": _identity(data.get("content_hash")),
        "content": content,
    }
    if "total_chars" in data:
        result["total_chars"] = _count(data["total_chars"])
    return result
