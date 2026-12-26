"""ADR-591: ott_script_client.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 ott_script_client.py 的剩余分支。
缺口来源：ADR-589 轮全量覆盖报告（ott_script_client.py 79%，60 缺失 /
12 未走完弧）。分组：A get_script 缓存命中、B _fetch_and_cache 非法 URL、
C 智能路由选路（超限重抛 / 全部候选失败 / 零候选）、D _read_cache 磁盘异常、
E _write_cache 磁盘异常、F _is_expired 缺失与 stat 失败、G _is_owner 平台与
stat 失败、H execute_strict 临时目录失败、I execute_strict 属主与写失败、
J _resolve_secrets Windows、K _resolve_secrets 非法凭据名、L _resolve_secrets
超限凭据、M _execute_in_subprocess 管道失败、N Popen 启动失败、O Popen 成功
后关闭读端、P communicate 超时、Q communicate OSError、R stdout 超限、
S bad_json、T not_list。
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from src.backend.integration import ott_script_client as osc
from src.backend.integration.ott_script_client import (
    PIPE_SECRET_MAX_BYTES,
    STDOUT_MAX_BYTES,
    ScriptCache,
    ScriptSandbox,
    _ScriptTooLargeError,
    script_cache_key,
)

_SAFE_SOURCE = "def fetch_entries():\n    return []\n"


@pytest.fixture(autouse=True)
def _assume_linux(monkeypatch):
    """凭据 fd 注入是 POSIX 路径：钉 linux 三平台真走（ADR-893）。

    Windows 分支由 test_resolve_secrets_returns_none_on_win32
    显式改钉 win32 覆盖（后钉覆盖先钉）。
    """
    monkeypatch.setattr(sys, "platform", "linux")


_SCRIPT_URL = "https://example.com/s.py"


class _FakeTokenStore:
    def __init__(self, tokens: dict[str, str] | None = None) -> None:
        self._tokens = dict(tokens or {})

    def get_token(self, key: str) -> str | None:
        return self._tokens.get(key)


class _FakeRouter:
    """SmartRouteSelector 最小替身：固定候选顺序 + 记录每次选路结果。"""

    def __init__(self, candidates: list[str]) -> None:
        self._candidates = list(candidates)
        self.records: list[tuple[str, bool]] = []

    def ordered_candidates(self, url: str) -> list[str]:
        return list(self._candidates)

    def record(self, candidate: str, ok: bool, latency: float) -> None:
        self.records.append((candidate, ok))


def _write_cached_script(cache_dir: Path, url: str, source: str) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / f"{script_cache_key(url)}.py").write_text(
        source, encoding="utf-8", newline="\n"
    )


def _mock_http_client() -> MagicMock:
    return MagicMock(spec=httpx.Client)


class _CaptureStream(io.BytesIO):
    """close 后仍可 getvalue 的 stdin 捕获替身。"""

    def close(self) -> None:
        pass


class _ErrorStream(io.BytesIO):
    """read1 抛 OSError 的管道替身（通信失败剧本）。"""

    def read1(self, size: int = -1) -> bytes:
        raise OSError("boom")


class _FakePopen:
    """subprocess.Popen 替身（ADR-669 管道接口）：不启动真子进程。

    stdin 捕获写入的 config JSON；stdout/stderr 为 BytesIO。
    communicate_error=TimeoutExpired 时 stdout 是永不 EOF 的阻塞
    管道、wait 超时抛 TimeoutExpired，kill 后管道 EOF；
    communicate_error=OSError 时 stdout 读即抛错。
    """

    def __init__(
        self,
        args,
        *,
        stdout_text: str = "",
        stderr_text: str = "",
        returncode: int = 0,
        communicate_error: BaseException | None = None,
        communicate_error_once: bool = False,
        **kwargs,
    ) -> None:
        self.args = args
        self.kwargs = kwargs
        self.returncode = returncode
        self._communicate_error = communicate_error
        self.killed = False
        self.stdin = _CaptureStream()
        self.stderr = io.BytesIO(stderr_text.encode("utf-8"))
        self._block_w: int | None = None
        if isinstance(communicate_error, subprocess.TimeoutExpired):
            r, w = os.pipe()
            self._block_w = w
            self.stdout = os.fdopen(r, "rb")
        elif isinstance(communicate_error, OSError):
            self.stdout = _ErrorStream()
        else:
            self.stdout = io.BytesIO(stdout_text.encode("utf-8"))

    @property
    def communicate_inputs(self) -> list:
        return [self.stdin.getvalue().decode("utf-8")]

    def wait(self, timeout: float | None = None) -> int:
        if self._block_w is not None and not self.killed:
            raise subprocess.TimeoutExpired(self.args, timeout or 0)
        return self.returncode

    def poll(self) -> int | None:
        return self.returncode if self.killed or self._block_w is None else None

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9
        if self._block_w is not None:
            try:
                os.close(self._block_w)
            except OSError:
                pass
            self._block_w = None


# ---------------------------------------------------------------- A 缓存命中


def test_get_script_returns_fresh_cache_without_download(tmp_path) -> None:
    cache_dir = tmp_path / "scripts"
    _write_cached_script(cache_dir, _SCRIPT_URL, _SAFE_SOURCE)
    mock_http = _mock_http_client()

    cache = ScriptCache(cache_dir, mock_http)
    assert cache.get_script(_SCRIPT_URL) == _SAFE_SOURCE
    mock_http.stream.assert_not_called()


# ---------------------------------------------------------------- B 非法 URL


def test_fetch_and_cache_rejects_invalid_url_directly(tmp_path) -> None:
    cache = ScriptCache(tmp_path / "scripts", _mock_http_client())
    assert cache._fetch_and_cache("deadbeef", "file:///tmp/x.py") is None


# ---------------------------------------------------------------- C 智能路由


def test_router_too_large_reraises_without_trying_next_candidate(
    tmp_path, monkeypatch
) -> None:
    cache_dir = tmp_path / "scripts"
    router = _FakeRouter(["https://a.example/s.py", "https://b.example/s.py"])
    cache = ScriptCache(cache_dir, _mock_http_client(), router=router)
    calls: list[str] = []

    def _boom_once(url: str, max_bytes: int, **kwargs) -> str:
        calls.append(url)
        raise _ScriptTooLargeError("too big")

    monkeypatch.setattr(cache, "_download_once", _boom_once)
    assert cache.get_script("https://a.example/s.py") is None
    # 超限直接重抛：第二候选未尝试（207），record(ok=True) 之前已抛
    assert calls == ["https://a.example/s.py"]
    assert router.records == []


def test_router_first_candidate_success_records_ok(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "scripts"
    candidates = ["https://a.example/s.py", "https://b.example/s.py"]
    router = _FakeRouter(candidates)
    cache = ScriptCache(cache_dir, _mock_http_client(), router=router)

    def _ok(url: str, max_bytes: int, **kwargs) -> str:
        return _SAFE_SOURCE

    monkeypatch.setattr(cache, "_download_once", _ok)
    assert cache.get_script("https://a.example/s.py") == _SAFE_SOURCE
    # 首候选成功：记 ok=True 后直接返回（202-205），第二候选不尝试
    assert router.records == [(candidates[0], True)]


def test_router_all_candidates_fail_records_each(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "scripts"
    candidates = ["https://a.example/s.py", "https://b.example/s.py"]
    router = _FakeRouter(candidates)
    cache = ScriptCache(cache_dir, _mock_http_client(), router=router)

    def _fail(url: str, max_bytes: int, **kwargs) -> str:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(cache, "_download_once", _fail)
    assert cache.get_script("https://a.example/s.py") is None
    # 全部候选失败：逐个记 ok=False（210-211），最后抛 last_error（213）
    assert router.records == [(c, False) for c in candidates]


def test_router_empty_candidates_raises_connect_error(tmp_path) -> None:
    cache = ScriptCache(
        tmp_path / "scripts", _mock_http_client(), router=_FakeRouter([])
    )
    # 零候选：last_error 为 None，走 `or` 右侧兜底（213）
    with pytest.raises(httpx.ConnectError, match="所有候选路径均失败"):
        cache._download_limited("https://a.example/s.py", 1024)


# ---------------------------------------------------------------- D 读缓存异常


def test_read_cache_returns_none_when_read_raises_os_error(tmp_path) -> None:
    cache_dir = tmp_path / "scripts"
    cache_dir.mkdir(parents=True, exist_ok=True)
    # 缓存路径本身是个目录：exists() 为真，read_text() 抛 IsADirectoryError
    (cache_dir / f"{script_cache_key(_SCRIPT_URL)}.py").mkdir()
    cache = ScriptCache(cache_dir, _mock_http_client())
    assert cache._read_cache(script_cache_key(_SCRIPT_URL)) is None


# ---------------------------------------------------------------- E 写缓存异常


def test_write_cache_swallows_os_error(tmp_path, monkeypatch) -> None:
    # ADR-656 后写缓存走 atomic_write_text，失败点移到 os.replace
    cache = ScriptCache(tmp_path / "scripts", _mock_http_client())

    def _boom(*args):
        raise OSError("boom")

    monkeypatch.setattr("src.backend.utils.atomic_write.os.replace", _boom)
    cache._write_cache("deadbeef", _SAFE_SOURCE)  # 不抛
    assert not (tmp_path / "scripts" / "deadbeef.py").exists()
    assert not list((tmp_path / "scripts").glob(".*.tmp"))


# ---------------------------------------------------------------- F 过期判定


def test_is_expired_returns_true_when_cache_file_missing(tmp_path) -> None:
    cache = ScriptCache(tmp_path / "scripts", _mock_http_client())
    assert cache._is_expired("deadbeef", 3600) is True


def test_is_expired_returns_true_when_stat_raises(tmp_path, monkeypatch) -> None:
    cache_dir = tmp_path / "scripts"
    _write_cached_script(cache_dir, _SCRIPT_URL, _SAFE_SOURCE)
    cache = ScriptCache(cache_dir, _mock_http_client())
    key = script_cache_key(_SCRIPT_URL)

    orig_stat = Path.stat
    calls = {"n": 0}

    def _flaky_stat(self, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise OSError("boom")
        return orig_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", _flaky_stat)
    # exists() 走第一次 stat（成功），随后 stat() 抛错（269-270）
    assert cache._is_expired(key, 3600) is True
    assert calls["n"] == 2


# ---------------------------------------------------------------- G 属主判定


def test_is_owner_returns_true_without_getuid(monkeypatch) -> None:
    monkeypatch.delattr(os, "getuid", raising=False)
    assert osc._is_owner(Path("/tmp/anything.py")) is True  # 281：无 uid 概念


def test_is_owner_returns_false_when_stat_raises(monkeypatch) -> None:
    def _boom(self, *args, **kwargs):
        raise OSError("boom")

    # Windows os 无 getuid 会先行回 True；补上 uid 让 stat 分支真走
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setattr(Path, "stat", _boom)
    assert osc._is_owner(Path("/tmp/anything.py")) is False  # 284-285


# ---------------------------------------------------------------- H 临时目录失败


def test_execute_strict_returns_none_when_mkdtemp_fails(monkeypatch) -> None:
    def _boom(*args, **kwargs):
        raise OSError("boom")

    monkeypatch.setattr(tempfile, "mkdtemp", _boom)
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None  # 375-377


# ---------------------------------------------------------------- I 属主与写失败


def _fake_mkdtemp_under(tmp_path: Path):
    """mkdtemp 替身：在 pytest 临时目录下建沙箱目录，便于测试清理。"""

    def _mkdtemp(prefix: str = "ott-sandbox-") -> str:
        d = tmp_path / "sandbox-dir"
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    return _mkdtemp


def test_execute_strict_returns_none_when_owner_check_fails(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(tempfile, "mkdtemp", _fake_mkdtemp_under(tmp_path))
    monkeypatch.setattr(osc, "_is_owner", lambda p: False)
    sandbox = ScriptSandbox()
    try:
        assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None
    finally:
        # 生产代码在属主校验失败分支直接 return，未走 rmtree 清理
        # （已知局限，见 ADR-591）；测试自行清理，不把泄漏带出测试。
        shutil.rmtree(tmp_path / "sandbox-dir", ignore_errors=True)


def test_execute_strict_returns_none_when_script_write_fails(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(tempfile, "mkdtemp", _fake_mkdtemp_under(tmp_path))

    def _boom(self, data, encoding=None, errors=None, newline=None):
        raise OSError("boom")

    monkeypatch.setattr(Path, "write_text", _boom)
    sandbox = ScriptSandbox()
    try:
        assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None
    finally:
        shutil.rmtree(tmp_path / "sandbox-dir", ignore_errors=True)


# ---------------------------------------------------------------- J/K/L 凭据解析


def test_resolve_secrets_returns_none_on_win32(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"k": "v"}))
    assert (
        sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"]) is None
    )  # 411-412


def test_resolve_secrets_returns_none_for_illegal_name() -> None:
    # 空串与数字键在 store 里真实存在：守卫一旦失效就会解析成功、
    # 继续走真实子进程，测试据此抓获守卫变异。
    sandbox = ScriptSandbox(
        token_store=_FakeTokenStore({"k": "v", "": "empty-token", 123: "num-token"})
    )
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=[""]) is None
    assert (
        sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=[123])  # type: ignore[list-item]
        is None
    )  # 420-421：空串与非字符串各一


def test_resolve_secrets_returns_none_for_oversize_value() -> None:
    big = "x" * (PIPE_SECRET_MAX_BYTES + 1)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"big": big}))
    assert (
        sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["big"]) is None
    )  # 427-428


def test_resolve_secrets_returns_none_without_token_store() -> None:
    sandbox = ScriptSandbox()  # 未注入 token store
    assert (
        sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"]) is None
    )  # 415-416


# ---------------------------------------------------------------- M 管道失败


def test_execute_in_subprocess_returns_none_when_pipe_fails(monkeypatch) -> None:
    def _boom():
        raise OSError("boom")

    monkeypatch.setattr(os, "pipe", _boom)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"k": "v"}))
    assert (
        sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"]) is None
    )  # 475-482


def test_pipe_failure_close_error_is_swallowed(monkeypatch) -> None:
    """建管道失败后清理循环里 os.close 抛错也被吞掉（479-480）。"""
    orig_pipe = os.pipe
    orig_close = os.close
    read_fds: list[int] = []
    calls = {"n": 0}

    def _flaky_pipe():
        calls["n"] += 1
        if calls["n"] >= 2:
            raise OSError("boom")
        r, w = orig_pipe()
        read_fds.append(r)
        return r, w

    monkeypatch.setattr(os, "pipe", _flaky_pipe)

    def _flaky_close(fd: int) -> None:
        if read_fds and fd == read_fds[0]:
            raise OSError("boom")
        orig_close(fd)

    monkeypatch.setattr(os, "close", _flaky_close)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"a": "A", "b": "B"}))
    try:
        assert (
            sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["a", "b"])
            is None
        )
    finally:
        for fd in read_fds:
            try:
                orig_close(fd)
            except OSError:
                pass


def test_pipe_failure_after_first_secret_closes_created_fd(monkeypatch) -> None:
    """第二条凭据建管道失败：清理循环关掉已建的读端（477-480）。"""
    orig_pipe = os.pipe
    read_fds: list[int] = []
    calls = {"n": 0}

    def _flaky_pipe():
        calls["n"] += 1
        if calls["n"] >= 2:
            raise OSError("boom")
        r, w = orig_pipe()
        read_fds.append(r)
        return r, w

    monkeypatch.setattr(os, "pipe", _flaky_pipe)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"a": "A", "b": "B"}))
    assert (
        sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["a", "b"])
        is None
    )
    assert read_fds, "第一条凭据应已建管道"
    for fd in read_fds:
        with pytest.raises(OSError):
            os.fstat(fd)  # 清理循环已关闭读端


# ---------------------------------------------------------------- N Popen 启动失败


def test_popen_failure_closes_created_fds_and_returns_none(monkeypatch) -> None:
    pipes: list[int] = []
    orig_pipe = os.pipe

    def _recording_pipe():
        r, w = orig_pipe()
        pipes.append(r)
        return r, w

    monkeypatch.setattr(os, "pipe", _recording_pipe)

    def _boom_popen(*args, **kwargs):
        raise OSError("boom")

    monkeypatch.setattr(subprocess, "Popen", _boom_popen)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"k": "v"}))
    assert (
        sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"]) is None
    )  # 495-502
    assert pipes, "应至少创建一个凭据管道"
    for fd in pipes:
        with pytest.raises(OSError):
            os.fstat(fd)  # 清理循环已关闭读端


def test_popen_value_error_also_returns_none(monkeypatch) -> None:
    def _boom_popen(*args, **kwargs):
        raise ValueError("bad pass_fds")

    monkeypatch.setattr(subprocess, "Popen", _boom_popen)
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None


def test_popen_failure_close_error_is_swallowed(monkeypatch) -> None:
    """Popen 失败后清理循环里 os.close 抛错也被吞掉（499-500）。"""
    orig_pipe = os.pipe
    orig_close = os.close
    read_fds: list[int] = []

    def _recording_pipe():
        r, w = orig_pipe()
        read_fds.append(r)
        return r, w

    monkeypatch.setattr(os, "pipe", _recording_pipe)

    def _flaky_close(fd: int) -> None:
        if read_fds and fd == read_fds[0]:
            raise OSError("boom")
        orig_close(fd)

    monkeypatch.setattr(os, "close", _flaky_close)

    def _boom_popen(*args, **kwargs):
        raise OSError("boom")

    monkeypatch.setattr(subprocess, "Popen", _boom_popen)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"k": "v"}))
    try:
        assert (
            sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"])
            is None
        )
    finally:
        for fd in read_fds:
            try:
                orig_close(fd)
            except OSError:
                pass


# ---------------------------------------------------------------- O Popen 成功后关闭读端


def test_popen_success_closes_read_fds_and_returns_entries(monkeypatch) -> None:
    pipes: list[int] = []
    orig_pipe = os.pipe

    def _recording_pipe():
        r, w = orig_pipe()
        pipes.append(r)
        return r, w

    monkeypatch.setattr(os, "pipe", _recording_pipe)
    created: dict = {}

    def _fake_popen(args, **kwargs):
        proc = _FakePopen(
            args,
            stdout_text='[{"content": "hi"}]',
            returncode=0,
            **kwargs,
        )
        created["proc"] = proc
        return proc

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"k": "v"}))
    result = sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"])
    assert result is not None and len(result) == 1
    assert result[0]["content"] == "hi"
    proc = created["proc"]
    assert proc.kwargs.get("pass_fds"), "凭据读端须经 pass_fds 传给子进程"
    config = json.loads(proc.communicate_inputs[0])
    assert set(config["secrets"]) == {"k"}
    assert pipes, "应至少创建一个凭据管道"
    for fd in pipes:
        with pytest.raises(OSError):
            os.fstat(fd)  # 507-508：Popen 成功后立即关闭父进程读端


def test_popen_success_close_error_is_swallowed(monkeypatch) -> None:
    """Popen 成功后关闭读端时 os.close 抛错也被吞掉（507-508）。"""
    orig_pipe = os.pipe
    orig_close = os.close
    read_fds: list[int] = []

    def _recording_pipe():
        r, w = orig_pipe()
        read_fds.append(r)
        return r, w

    monkeypatch.setattr(os, "pipe", _recording_pipe)

    def _flaky_close(fd: int) -> None:
        if read_fds and fd == read_fds[0]:
            raise OSError("boom")
        orig_close(fd)

    monkeypatch.setattr(os, "close", _flaky_close)

    def _fake_popen(args, **kwargs):
        return _FakePopen(
            args, stdout_text='[{"content": "hi"}]', returncode=0, **kwargs
        )

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"k": "v"}))
    try:
        result = sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"])
        assert result is not None and len(result) == 1
        assert result[0]["content"] == "hi"
    finally:
        for fd in read_fds:
            try:
                orig_close(fd)
            except OSError:
                pass


def test_empty_secret_value_skips_pipe_write_loop(monkeypatch) -> None:
    """空串凭据：写循环零次迭代即退出（467 未走弧），仍正常执行。"""

    def _fake_popen(args, **kwargs):
        return _FakePopen(
            args, stdout_text='[{"content": "hi"}]', returncode=0, **kwargs
        )

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    sandbox = ScriptSandbox(token_store=_FakeTokenStore({"k": ""}))
    result = sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL, secret_names=["k"])
    assert result is not None and len(result) == 1
    assert result[0]["content"] == "hi"


# ---------------------------------------------------------------- P/Q 通信失败


def test_communicate_timeout_kills_and_returns_none(monkeypatch) -> None:
    created: dict = {}

    def _fake_popen(args, **kwargs):
        proc = _FakePopen(
            args,
            communicate_error=subprocess.TimeoutExpired(args, 30.0),
            communicate_error_once=True,
            **kwargs,
        )
        created["proc"] = proc
        return proc

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    monkeypatch.setattr(osc, "SCRIPT_EXEC_TIMEOUT_S", 0.2)
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None
    proc = created["proc"]
    assert proc.killed is True  # ADR-669：超时 kill 并收尸


def test_communicate_os_error_returns_none(monkeypatch) -> None:
    def _fake_popen(args, **kwargs):
        return _FakePopen(args, communicate_error=OSError("boom"), **kwargs)

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None  # 519-521


# ---------------------------------------------------------------- R/S/T 输出处理


def test_stdout_over_limit_returns_none(monkeypatch) -> None:
    def _fake_popen(args, **kwargs):
        return _FakePopen(
            args,
            stdout_text="x" * (STDOUT_MAX_BYTES + 1),
            returncode=0,
            **kwargs,
        )

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None  # 536-537


def test_bad_json_stdout_returns_none(monkeypatch) -> None:
    def _fake_popen(args, **kwargs):
        return _FakePopen(args, stdout_text="not json{", returncode=0, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None  # 542-543


def test_non_list_stdout_returns_none(monkeypatch) -> None:
    def _fake_popen(args, **kwargs):
        return _FakePopen(args, stdout_text='{"a": 1}', returncode=0, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(_SAFE_SOURCE, _SCRIPT_URL) is None  # 545
