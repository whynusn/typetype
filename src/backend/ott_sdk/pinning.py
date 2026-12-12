"""OTT SDK：订阅 tag 钉扎纯核心（D2-part1，ADR-416）。

边界：纯 Python，无 Qt、无应用配置、无网络、无日志、无 I/O。
只做两件事：校验一个 git ref（tag / 分支 / commit SHA）是否可作
钉扎值，以及把一条 manifest URL 解析到该 ref。

钉扎语义（与设计文档 §二 R4 一致）：
- 订阅默认跟随 manifest URL 自带的 ref（通常是默认分支）；钉扎后
  客户端只拉取该 ref 的 manifest，hub 发布新 tag 不静默生效；
  用户在客户端点“更新到新 tag”即改 pinned_ref，可回滚到旧 tag。
- 钉扎只对 ``raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>``
  形态的 URL 可行：ref 是路径上的一段，可替换。Pages URL
  （``<owner>.github.io/...``）与其它 http(s) URL 的路径里没有 ref
  段，无法改写；``file://`` 本地文件没有 ref 概念。不可钉扎的 URL
  上 ``pinned_manifest_url`` 返回 None，``effective_manifest_url``
  原样返回原 URL（钉扎值 inert，不报错、不静默改写别的段）。
- ref 只收单段（不含 ``/``）：含斜杠的分支名（如 ``feature/x``）
  在 raw URL 上无法无歧义定位 ref 段边界；这类分支请直接把完整
  ref URL 作为订阅地址（订阅 URL 本身即 ref），不要用钉扎。
  单段 tag（如 ``v1.2.3``）与完整/短 commit SHA 是主要用例。
- 校验口径取 git check-ref-format 的子集：禁 ``..`` / ``~`` /
  ``^`` / ``:`` / ``?`` / ``*`` / ``[`` / ``\\`` / ``@{`` / 空白与
  控制字符；首字符禁 ``-`` / ``.``；尾部禁 ``.`` / ``.lock``；
  长度 1–128。40 hex commit SHA 与短 SHA 均满足该口径。

调用方（RepoManifestCache / RuntimeConfig）只消费这三个函数；
缓存键、回滚参照、etag 的钉扎作用域分治见 integration 层。
"""

from __future__ import annotations

from urllib.parse import urlparse

__all__ = [
    "effective_manifest_url",
    "extract_repo_ref",
    "is_valid_repo_ref",
    "pinned_manifest_url",
]

_RAW_HOST = "raw.githubusercontent.com"
_MAX_REF_LEN = 128
_MAX_URL_LEN = 65536
# ADR-724：``#`` 会把钉扎 URL 的后半截吞进 fragment、``%`` 形成
# percent 解码歧义（``%2e%2e`` / ``%2F`` 冒充路径段），ref 是要
# 原样拼进 URL 路径段的身份字段，两者整串拒绝；代理字符同拒
# （拼出的 URL 无法 utf-8 编码，下游抓取裸崩）。
_FORBIDDEN_SUBSTRINGS = ("..", "~", "^", ":", "?", "*", "[", "\\", "@{", "#", "%")


def _has_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def is_valid_repo_ref(ref: object) -> bool:
    """ref 是否可作钉扎值（单段 git ref：tag / 分支 / commit SHA）。"""
    if not isinstance(ref, str):
        return False
    if not 1 <= len(ref) <= _MAX_REF_LEN:
        return False
    if ref in (".", "..", "@"):
        return False
    if ref[0] in ("-", ".", "/"):
        return False
    if ref.endswith(".") or ref.endswith(".lock"):
        return False
    if "/" in ref:
        return False
    if _has_surrogate(ref):
        return False
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in ref):
        return False
    return not any(bad in ref for bad in _FORBIDDEN_SUBSTRINGS)


def _raw_parts(url: str) -> list[str] | None:
    """raw.githubusercontent.com URL 的路径段；非该形态返回 None。"""
    if not isinstance(url, str) or not url or len(url) > _MAX_URL_LEN:
        return None
    # ADR-724：代理/空白/控制字符 URL 不可钉扎（拼回的 URL 下游
    # 编码裸崩）；带 userinfo 的 URL 不改写（凭据不进钉扎产物）。
    if _has_surrogate(url) or any(
        ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in url
    ):
        return None
    try:
        parsed = urlparse(url)
    except (ValueError, OSError):
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    if (parsed.hostname or "").lower() != _RAW_HOST:
        return None
    parts = [p for p in parsed.path.split("/") if p != ""]
    # owner / repo / ref / path...：至少 4 段才含可替换的 ref 段
    if len(parts) < 4:
        return None
    return parts


def extract_repo_ref(url: str) -> str:
    """返回 raw URL 当前的 ref 段；非 raw 形态返回空串。"""
    parts = _raw_parts(url)
    if parts is None:
        return ""
    return parts[2]


def pinned_manifest_url(url: str, ref: str) -> str | None:
    """把 raw manifest URL 的 ref 段替换为给定 ref。

    ref 非法或 URL 不是 raw 形态 → 返回 None（调用方不得改写）。
    其余部分（scheme / host / owner / repo / path / query / fragment）
    原样保留；已钉扎到同一 ref 的 URL 返回等值 URL。
    """
    if not is_valid_repo_ref(ref):
        return None
    parts = _raw_parts(url)
    if parts is None:
        return None
    try:
        parsed = urlparse(url)
    except (ValueError, OSError):  # pragma: no cover - ADR-548 已证不可达
        return None
    parts[2] = ref
    path = "/" + "/".join(parts)
    return parsed._replace(path=path).geturl()


def effective_manifest_url(url: str, pinned_ref: str) -> str:
    """订阅实际拉取的 manifest URL：可钉扎且 ref 合法 → 钉扎后 URL，
    否则原 URL（无钉扎 / ref 非法 / URL 形态不支持时均不改写）。

    ADR-724：url 本身毒化（非 str / 代理字符）回空串，不原样透传
    给抓取层驻留；pinned_ref 非 str 按无钉扎计。
    """
    if not isinstance(url, str) or _has_surrogate(url):
        return ""
    if not isinstance(pinned_ref, str) or not pinned_ref:
        return url
    pinned = pinned_manifest_url(url, pinned_ref)
    return pinned if pinned is not None else url
