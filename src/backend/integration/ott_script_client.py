"""OTT Repo ott-script 下载、缓存、沙箱执行。

脚本必须定义 fetch_entries() -> list[dict]，返回标准化 entry 列表。
沙箱限制：
- 仅允许白名单模块（httpx/json/Crypto/bs4 等）
- 在独立 Python 子进程中执行（subprocess.run + 资源限制）
- 子进程资源限制：256MB 内存 / 30s CPU / 禁止 fork / 10MB 文件写入
- AST 安全检查作为第一道关卡（拦截明显恶意，减少子进程启动开销）
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

from ..ott_sdk.cache_expiry import is_cache_expired
from .worker_command import worker_command
from ..ott_sdk.script_download import ScriptTooLargeError as _ScriptTooLargeError
from ..ott_sdk.script_download import accumulate_script_text, script_cache_key
from ..ott_sdk.script_download import checksum_matches as _checksum_matches
from ..ott_sdk.script_download import validate_script_url as _validate_script_url
from ..ott_sdk.script_entries import (
    normalize_script_entries as _normalize_script_entries,
)
from ..ott_sdk.script_gate import classify_script_api_level
from ..ott_sdk.script_output import (
    parse_script_stdout,
    stdout_within_limit,
    summarize_script_stderr,
)
from ..ott_sdk.script_safety import validate_script_source
from ..utils.atomic_write import atomic_write_text
from ..utils.cache_quota import (
    SCRIPT_CACHE_MAX_BYTES,
    SCRIPT_CACHE_MAX_FILES,
    maybe_prune_cache,
)
from ..utils.file_read import read_text_limited
from ..utils.http_body import (
    MAX_REDIRECTS,
    FetchDeadline,
    FetchDeadlineError,
    deadline_chunks,
    REDIRECT_STATUS_CODES,
    RedirectPolicyError,
    resolve_redirect,
)
from ..utils.logger import log_warning
from .ott_normalization import (
    _script_authority,
    redact_url,
    to_jsdelivr_url,
)
from .ott_rule_interpreter import CLIENT_API_LEVEL

if TYPE_CHECKING:
    from ..ports.token_store import TokenStore
    from .smart_router import SmartRouteSelector

# ── 常量 ────────────────────────────────────────────────────────────────

# 下载校验纯核心（缓存键 / URL 最小校验 / checksum 归一化与比对）
# 已抽至 ott_sdk.script_download（Phase 3b-part17），本模块只薄转发：
# script_cache_key 与 _validate_script_url / _normalize_expected_checksum /
# _checksum_matches 均为 ott_sdk 的导入别名，调用点零改动。
# 流式下载字节累计与超限拒绝亦已抽至同一模块（Phase 3b-part21）：
# _ScriptTooLargeError 为 ott_sdk 的导入别名，_download_once 的累计
# 循环改为调用 accumulate_script_text，httpx 流本身仍在本模块。

SCRIPT_MAX_BYTES = 256 * 1024  # 256 KB
SCRIPT_EXEC_TIMEOUT_S = 30.0
MAX_ENTRIES_PER_SCRIPT = 1000
# 一次性管道（os.pipe）缓冲上限：写入值须一次写完且不被父进程阻塞
PIPE_SECRET_MAX_BYTES = 64 * 1024
# 子进程 stdout JSON 上限：超出即拒绝（防子进程输出撑爆主进程内存）
STDOUT_MAX_BYTES = 10 * 1024 * 1024
# 单条 entry content 上限：超出拒绝该条
ENTRY_CONTENT_MAX_BYTES = 10 * 1024 * 1024

# ── 缓存 ────────────────────────────────────────────────────────────────


# _ScriptTooLargeError 见顶部导入别名（ott_sdk.script_download，
# Phase 3b-part21 上移的流式下载超限异常），此处不再重复定义。


class ScriptCache:
    """脚本下载与缓存。"""

    def __init__(
        self,
        cache_dir: Path,
        http_client: httpx.Client,
        enabled: bool = True,
        ttl_seconds: int = 3600,
        router: "SmartRouteSelector | None" = None,
    ) -> None:
        self._cache_dir = cache_dir
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._client = http_client
        self._enabled = enabled
        self._ttl_seconds = ttl_seconds
        # 智能路由：None = 保持固定降级（主 → jsDelivr），兼容旧调用
        self._router = router

    def get_script(
        self,
        url: str,
        ttl_seconds: int | None = None,
        *,
        expected_checksum: str = "",
    ) -> str | None:
        if not self._enabled:
            return None
        if not _validate_script_url(url):
            log_warning(f"[ScriptCache] 脚本 URL 非法: {redact_url(url)}")
            return None
        cache_key = script_cache_key(url)
        cached = self._read_cache(cache_key)
        ttl = self._ttl_seconds if ttl_seconds is None else ttl_seconds
        if cached is not None and expected_checksum:
            # 缓存内容同样要过 checksum（缓存可能来自旧版本未校验下载）
            if not _checksum_matches(cached, expected_checksum):
                log_warning(
                    f"[ScriptCache] 缓存脚本 checksum 不匹配，重新下载: "
                    f"{redact_url(url)}"
                )
                cached = None
        if cached is not None:
            if not self._is_expired(cache_key, ttl):
                return cached
        return self._fetch_and_cache(cache_key, url, expected_checksum)

    def _fetch_and_cache(
        self, cache_key: str, url: str, expected_checksum: str = ""
    ) -> str | None:
        if not _validate_script_url(url):
            log_warning(f"[ScriptCache] 脚本 URL 非法: {redact_url(url)}")
            return None
        try:
            source = self._download_limited(url, SCRIPT_MAX_BYTES)
        except _ScriptTooLargeError:
            log_warning(
                f"[ScriptCache] 脚本超过 {SCRIPT_MAX_BYTES} 字节上限: {redact_url(url)}"
            )
            return None
        except (httpx.HTTPError, httpx.InvalidURL, OSError) as e:
            log_warning(f"[ScriptCache] 下载失败: {redact_url(url)} — {e}")
            return self._read_cache(cache_key, expected_checksum)

        if expected_checksum and not _checksum_matches(source, expected_checksum):
            log_warning(
                f"[ScriptCache] 脚本 checksum 不匹配，拒绝缓存与执行: {redact_url(url)}"
            )
            return None

        # AST 安全检查
        report = validate_script_source(source, url)
        if not report.valid:
            codes = [i.code for i in report.issues]
            log_warning(f"[ScriptCache] AST 检查失败: {redact_url(url)} — {codes}")
            return None

        self._write_cache(cache_key, source)
        return source

    def _download_limited(self, url: str, max_bytes: int) -> str:
        """流式下载脚本，累计超过 max_bytes 立即中止（防主进程 OOM）。

        配置了智能路由时按实时延迟/连通性选路（原始 + jsDelivr + 前缀镜像）；
        否则保持固定降级（主地址 → jsDelivr CDN，GitHub raw 直连在国内网络
        常超时，2026-08-13 实测）；脚本超限/非 raw URL 不触发兜底。
        """
        # ADR-666：多候选共享操作总预算（单候选 30s 上限
        # 由 _download_once 的 deadline 保证），候选再多
        # 滴流总占用也有界。
        budget = FetchDeadline(90.0)
        if self._router is not None:
            last_error: BaseException | None = None
            for candidate in self._router.ordered_candidates(url):
                if budget.remaining() <= 0:
                    break
                t0 = time.monotonic()
                try:
                    source = self._download_once(candidate, max_bytes, budget=budget)
                    self._router.record(
                        candidate, ok=True, latency=time.monotonic() - t0
                    )
                    return source
                except _ScriptTooLargeError:
                    raise
                except (httpx.HTTPError, httpx.InvalidURL, OSError) as e:
                    last_error = e
                    self._router.record(
                        candidate, ok=False, latency=time.monotonic() - t0
                    )
            raise last_error or httpx.ConnectError("所有候选路径均失败")
        try:
            return self._download_once(url, max_bytes, budget=budget)
        except _ScriptTooLargeError:
            raise
        except (httpx.HTTPError, httpx.InvalidURL, OSError):
            fallback = to_jsdelivr_url(url)
            if fallback:
                log_warning(
                    f"[ScriptCache] 主地址失败，jsDelivr CDN 降级: "
                    f"{redact_url(url)} → {redact_url(fallback)}"
                )
                return self._download_once(fallback, max_bytes, budget=budget)
            raise

    def _download_once(
        self, url: str, max_bytes: int, budget: FetchDeadline | None = None
    ) -> str:
        """单地址流式下载；字节累计与超限拒绝已抽至
        ott_sdk.script_download.accumulate_script_text（Phase 3b-part21），
        本方法只保留 httpx 流式请求本身（iter_text() 返回 str，len() 是
        字符数而非 UTF-8 字节数，非 ASCII 内容必须按编码后字节数累计，
        该口径在纯核心内保留）。"""
        # ADR-665：受控跟随重定向（脚本托管常 302 到 CDN，此前
        # raise_for_status 对 3xx 直接失败）；策略同 fetch_limited，
        # checksum/AST 校验在下载后不变。替身不跟随重定向，
        # follow_redirects=False 只传真实 Client。
        # ADR-666：单候选总时长 ≤30s 且不超过操作预算剩余；
        # 每跳空闲超时收紧到剩余内，逐块检查。
        if budget is not None and budget.remaining() <= 0:
            raise FetchDeadlineError("脚本下载操作总预算耗尽")
        deadline = FetchDeadline(
            min(30.0, budget.remaining()) if budget is not None else 30.0
        )
        current_url = url
        visited = {url}
        for hop in range(MAX_REDIRECTS + 1):
            stream_kwargs: dict[str, Any] = {
                "timeout": deadline.capped_timeout(10.0)
                if type(self._client) is httpx.Client
                else 10.0
            }
            if type(self._client) is httpx.Client:
                stream_kwargs["follow_redirects"] = False
            with self._client.stream("GET", current_url, **stream_kwargs) as response:
                location = ""
                headers = getattr(response, "headers", None)
                if headers is not None:
                    try:
                        location = str(headers.get("location", "") or "")
                    except AttributeError:
                        location = ""
                status = int(getattr(response, "status_code", 200))
                if status in REDIRECT_STATUS_CODES and location:
                    if hop >= MAX_REDIRECTS:
                        raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")
                    target = resolve_redirect(current_url, location, url)
                    if target in visited:
                        raise RedirectPolicyError("重定向环路被拒绝")
                    visited.add(target)
                    current_url = target
                    continue
                response.raise_for_status()
                return accumulate_script_text(
                    deadline_chunks(response.iter_text(), deadline), max_bytes
                )
        raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")

    def cache_path(self, cache_key: str) -> Path:
        return self._cache_dir / f"{cache_key}.py"

    def _read_cache(self, cache_key: str, expected_checksum: str = "") -> str | None:
        path = self.cache_path(cache_key)
        try:
            if not path.exists():
                return None
            # ADR-664：缓存与下载同上限，超限缓存按无缓存处理
            # （此前超限源会被 runner 截断执行）。
            source = read_text_limited(path, SCRIPT_MAX_BYTES)
            if expected_checksum and not _checksum_matches(source, expected_checksum):
                log_warning("[ScriptCache] 回退缓存 checksum 不匹配")
                return None
            return source
        except OSError:
            return None

    def _write_cache(self, cache_key: str, source: str) -> None:
        path = self.cache_path(cache_key)
        try:
            atomic_write_text(path, source)
        except OSError:
            return
        # ADR-667：脚本缓存总量配额淘汰（单文件 256 KiB 上限之外）。
        maybe_prune_cache(
            self._cache_dir,
            suffixes={".py"},
            max_bytes=SCRIPT_CACHE_MAX_BYTES,
            max_files=SCRIPT_CACHE_MAX_FILES,
            protect=path,
        )

    def _is_expired(self, cache_key: str, ttl_seconds: int) -> bool:
        path = self.cache_path(cache_key)
        try:
            if not path.exists():
                return True
            mtime = path.stat().st_mtime
        except OSError:
            return True
        # TTL 过期判定已抽至 ott_sdk.cache_expiry（Phase 3b-part48）：
        # 本方法只剩缓存文件缺失 / stat 失败时视为过期的磁盘兜底；
        # inclusive=True 保留原 >= 口径：ttl=0 表示“总是刷新”，
        # Windows 时钟粒度粗，刚写入的文件 age 可能恰为 0。
        return is_cache_expired(mtime, time.time(), ttl_seconds, inclusive=True)


def _is_owner(path: Path) -> bool:
    """文件属主必须是当前用户，防其他用户预置替换脚本。"""
    if not hasattr(os, "getuid"):
        return True  # Windows 无 uid 概念，跳过
    try:
        return path.stat().st_uid == os.getuid()
    except OSError:
        return False


# ── 沙箱执行 ────────────────────────────────────────────────────────────


class ScriptSandbox:
    """受限的脚本执行环境（子进程隔离）。

    脚本在独立 Python 子进程中执行，通过 subprocess.Popen() 启动
    ott_script_runner.py。资源限制（内存/CPU/proc）由 runner 在子进程内设置。

    凭据注入（ADR-011 Phase 5.4）：``execute(secret_names=...)`` 时父进程
    从 token store 取值，经一次性 os.pipe() + pass_fds 传给子进程 ——
    不走环境变量（/proc/<pid>/environ 不可见）、不写入沙箱文件系统
    （Landlock 白名单之外）；子进程读取一次后 fd 即关闭。
    token store 只由构造注入（ADR-490：缺省装配在 container.py 组合根，
    本层不再懒构造 SecureTokenStore；未注入时声明凭据即整体失败）。
    """

    def __init__(
        self,
        enabled: bool = True,
        token_store: TokenStore | None = None,
    ) -> None:
        self._enabled = enabled
        self._token_store = token_store

    def execute(
        self,
        source: str,
        script_url: str,
        secret_names: list[str] | None = None,
        network_allowlist: list[str] | None = None,
        min_api_level: int | None = None,
    ) -> list[dict]:
        """执行脚本并返回 fetch_entries() 的结果（兼容便捷入口）。

        执行层失败（网络不可达、超时、非零退出、非法输出）折叠为空列表，
        保持既有调用方契约；需要区分「失败」与「成功但空」时用
        ``execute_strict``。
        """
        result = self.execute_strict(
            source,
            script_url,
            secret_names=secret_names,
            network_allowlist=network_allowlist,
            min_api_level=min_api_level,
        )
        return result if result is not None else []

    def execute_strict(
        self,
        source: str,
        script_url: str,
        secret_names: list[str] | None = None,
        network_allowlist: list[str] | None = None,
        min_api_level: int | None = None,
    ) -> list[dict] | None:
        """执行脚本并区分「失败（None）」与「成功但空（[]）」。

        None 仅表示执行层失败——联邦层据此把该 script 源计入刷新失败，
        断网时用户才能看到「刷新失败，当前显示缓存快照」，而不是把脚本
        静默当作空结果算成功。跳过型结果（脚本功能关闭 / API level 门槛
        不兼容）仍返回 []，因为那是主动跳过、不是网络失败。
        """
        if not self._enabled:
            return []
        # API level 门控已抽至 ott_sdk.script_gate（Phase 3b-part19）：
        # 本段只按纯核心返回的原因记原口径日志并跳过。
        gate = classify_script_api_level(min_api_level, CLIENT_API_LEVEL)
        if gate == "too_high":
            log_warning(
                f"[ScriptSandbox] 脚本要求 API level {min_api_level}，"
                f"客户端仅 {CLIENT_API_LEVEL}，跳过: {redact_url(script_url)}"
            )
            return []
        if gate == "invalid":
            log_warning(
                f"[ScriptSandbox] 非法 min_api_level，跳过: {redact_url(script_url)}"
            )
            return []
        secrets = self._resolve_secrets(secret_names)
        if secrets is None:
            return None
        # 私有临时目录（mkdtemp 默认 0700）+ 脚本文件 0600，防其他用户窥探或替换
        try:
            tmp_dir = Path(tempfile.mkdtemp(prefix="ott-sandbox-"))
        except OSError as e:
            log_warning(f"[ScriptSandbox] 创建临时目录失败: {e}")
            return None
        tmp_path = tmp_dir / (
            f"script-{hashlib.sha256(script_url.encode()).hexdigest()[:16]}.py"
        )
        try:
            tmp_path.write_text(source, encoding="utf-8")
            os.chmod(tmp_path, 0o600)
            if not _is_owner(tmp_path):
                log_warning("[ScriptSandbox] 临时脚本属主校验失败，拒绝执行")
                return None
        except OSError as e:
            log_warning(f"[ScriptSandbox] 写临时脚本失败: {e}")
            return None

        try:
            return self._execute_in_subprocess(
                tmp_path,
                _script_authority(script_url),
                secrets,
                network_allowlist,
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def _resolve_secrets(self, secret_names: list[str] | None) -> dict[str, str] | None:
        """按声明解析凭据；任一缺失/非法 → 返回 None（整体失败）。

        token store 必须由构造注入（ADR-490：本层不再懒构造
        SecureTokenStore——缺省装配只在 container.py 组合根做；
        未注入时凭据不可解析，整体失败，不静默继续）。
        """
        if not secret_names:
            return {}
        if sys.platform == "win32":
            log_warning("[ScriptSandbox] Windows 不支持凭据 fd 注入，拒绝执行")
            return None
        store = self._token_store
        if store is None:
            log_warning("[ScriptSandbox] 未注入 token store，无法解析凭据，拒绝执行")
            return None
        resolved: dict[str, str] = {}
        for name in dict.fromkeys(secret_names):  # 去重且保序
            if not isinstance(name, str) or not name:
                log_warning("[ScriptSandbox] 非法凭据名，拒绝执行")
                return None
            value = store.get_token(name)
            if value is None:
                log_warning(f"[ScriptSandbox] 凭据缺失，拒绝执行: {name}")
                return None
            if len(value.encode("utf-8")) > PIPE_SECRET_MAX_BYTES:
                log_warning(f"[ScriptSandbox] 凭据 {name} 超出一次性管道容量，拒绝执行")
                return None
            resolved[name] = value
        return resolved

    def _execute_in_subprocess(
        self,
        script_path: Path,
        authority: str,
        secrets: dict[str, str] | None = None,
        network_allowlist: list[str] | None = None,
    ) -> list[dict] | None:
        """在子进程中执行脚本。

        凭据注入：secrets 非空时，每个凭据创建一次性 pipe（os.pipe()），
        父进程写入值后立即关闭写端，读端经 pass_fds 继承给子进程；
        {name: fd} 映射经 stdin JSON 传给 runner。子进程读取一次后
        fd 即关闭，值不落盘、不进环境变量。

        网络白名单：network_allowlist 经同一 stdin JSON 传给 runner，
        runner 在沙箱内 deny-by-default 强制。
        """
        read_fds: list[int] = []
        created_fds: list[int] = []
        # stdin JSON 恒构造（即使无 secrets/allowlist），runner 非 TTY 时读取
        config: dict[str, Any] = {
            "secrets": {},
            "network_allowlist": list(network_allowlist or []),
        }
        if secrets:
            fd_map: dict[str, int] = {}
            try:
                for name, value in secrets.items():
                    r, w = os.pipe()
                    created_fds.extend([r, w])
                    try:
                        payload = value.encode("utf-8")
                        written = 0
                        # 循环写：os.write 可能部分写入，必须写完全部字节
                        while written < len(payload):
                            written += os.write(w, memoryview(payload)[written:])
                    finally:
                        os.close(w)
                        created_fds.remove(w)
                    read_fds.append(r)
                    fd_map[name] = r
                config["secrets"] = {n: {"fd": fd} for n, fd in fd_map.items()}
            except OSError as e:
                for fd in created_fds:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                log_warning(f"[ScriptSandbox] 创建凭据管道失败: {e}")
                return None
        config_json = json.dumps(config)

        try:
            proc = subprocess.Popen(
                worker_command("script-runner", str(script_path)),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                pass_fds=tuple(read_fds),
            )
        except (OSError, ValueError) as e:
            for fd in created_fds:
                try:
                    os.close(fd)
                except OSError:
                    pass
            log_warning(f"[ScriptSandbox] 子进程启动失败: {e}")
            return None
        # 子进程已继承读端；父进程读端立即关闭，防止 fd 泄漏
        for fd in created_fds:
            try:
                os.close(fd)
            except OSError:
                pass

        try:
            stdout, stderr = proc.communicate(
                input=config_json, timeout=SCRIPT_EXEC_TIMEOUT_S
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            log_warning(f"[ScriptSandbox] 脚本执行超时 ({SCRIPT_EXEC_TIMEOUT_S}s)")
            return None
        except OSError as e:
            log_warning(f"[ScriptSandbox] 子进程通信失败: {e}")
            return None

        if proc.returncode != 0:
            # 只取 stderr 最后一行（异常摘要）打一条单行日志：完整 traceback
            # 属于远端脚本内部错误，整段落盘会放大到 WARNING 里像客户端
            # 崩溃，且 DNS 失败这类高频场景日志滚得极快。摘要口径已抽至
            # ott_sdk.script_output（Phase 3b-part20），截断到 400 字符。
            summary = summarize_script_stderr(stderr)
            log_warning(f"[ScriptSandbox] 脚本退出码 {proc.returncode}: {summary}")
            return None

        # stdout 上限（防子进程输出撑爆主进程内存）；text=True 下 len() 是
        # 字符数，必须按 UTF-8 字节数对比，避免多字节文本绕过上限。
        # 上限判定与 JSON 解析已抽至 ott_sdk.script_output（Phase 3b-part20）。
        if not stdout_within_limit(stdout, STDOUT_MAX_BYTES):
            log_warning(f"[ScriptSandbox] 脚本 stdout 超过 {STDOUT_MAX_BYTES} 上限")
            return None

        # 解析 stdout JSON：仅 bad_json 记日志，not_list 静默返回 None。
        status, raw_entries = parse_script_stdout(stdout)
        if status == "bad_json":
            log_warning("[ScriptSandbox] 脚本 stdout 不是合法 JSON")
            return None
        if status != "ok":
            return None

        return self._normalize_entries(raw_entries, authority)

    def _normalize_entries(self, raw_entries: list, authority: str) -> list[dict]:
        """将脚本返回的原始数据标准化为 entry 格式。

        authority 按脚本 URL 指纹命名空间化（与 _ScriptClient 一致）；
        source_key 是稳定的分组键，保持脚本自报值，不做命名空间化。
        整形实现已抽至 ott_sdk.script_entries（Phase 3b-part18），
        本方法只薄转发，超限条目的日志口径经 on_oversize 回调保留。
        """
        return _normalize_script_entries(
            raw_entries,
            authority,
            max_entries=MAX_ENTRIES_PER_SCRIPT,
            max_content_bytes=ENTRY_CONTENT_MAX_BYTES,
            on_oversize=lambda: log_warning(
                f"[ScriptSandbox] 单条 entry 内容超过 "
                f"{ENTRY_CONTENT_MAX_BYTES} 上限，丢弃"
            ),
        )


# ── 便捷函数 ────────────────────────────────────────────────────────────


def execute_script(
    source: str,
    script_url: str,
    network_allowlist: list[str] | None = None,
    min_api_level: int | None = None,
) -> list[dict]:
    """一次性执行脚本并返回 entry 列表。"""
    sandbox = ScriptSandbox()
    return sandbox.execute(
        source,
        script_url,
        network_allowlist=network_allowlist,
        min_api_level=min_api_level,
    )
