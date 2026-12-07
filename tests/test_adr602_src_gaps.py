"""ADR-602：smart_router.py 剩余单点盲区目标测试收口。

缺口来源：ADR-601 轮全量覆盖报告（src/backend/integration/smart_router.py
140 句 / 20 缺失 / 6 未走完弧，84%）——定向覆盖跑复现完全一致：
61-62, 98-100, 152, 199->202, 228, 236, 249-264, 283。

分类结论（本轮实测）：全部可测，无平台/网络残留。
- 61-62 `_host_of` 的 except：`urlparse("http://[::1").hostname` 抛
  ValueError（实测），直接断言即可。
- 98-100 `__init__` 的 config is None：直接无参构造。
- 152 `record` 无 host 早退：无 host 的相对 URL。
- 199->202 IPFS 路径 None 弧：非 GitHub URL + ipfs_cid，
  `ipfs_path_from_github_url` 返回 None（实测）。
- 228 `_record_probe` 无 host 早退、236 `_probe_due_locked` 空 host：
  直接调私有方法。
- 249-264 `_probe_url` 整方法：既有测试一律 monkeypatch 掉它，从未
  驱动真身；以假 httpx.Client（HEAD/GET 脚本 + 假时钟）驱动。
- 283 `_sort_key` 延迟 None 路：直接断言四组排序键 + 假时钟公开
  行为（失败冷却过期后排在未知候选之后）。

生产代码与 QML 一字未动。
"""

from __future__ import annotations

import httpx
import pytest

from src.backend.config.runtime_config import OttConfig
from src.backend.integration import smart_router as smart_router_module
from src.backend.integration.smart_router import (
    SmartRouteSelector,
    _HostStat,
    _host_of,
)

RAW_URL = "https://raw.githubusercontent.com/owner/repo/main/ott-repo.json"
JSDELIVR_URL = "https://cdn.jsdelivr.net/gh/owner/repo@main/ott-repo.json"


def _make_router(**kwargs) -> SmartRouteSelector:
    return SmartRouteSelector(OttConfig(**kwargs))


class _FakeClock:
    """按序返回预设时刻的时钟；耗尽后停在最后一个值。"""

    def __init__(self, values: list[float]) -> None:
        self._values = list(values)
        self._i = 0

    def __call__(self) -> float:
        value = self._values[min(self._i, len(self._values) - 1)]
        self._i += 1
        return value


class _FakeStreamContext:
    """client.stream() 返回的上下文管理器（不抛错即视为可达）。"""

    def __enter__(self) -> "_FakeStreamContext":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


def _make_fake_probe_client(script, calls, inits):
    """httpx.Client 替身：按脚本逐次返回 stream 结果。

    script 元素为 None（stream 成功）或待抛异常实例；每次
    `httpx.Client(...)` 构造都记录 kwargs，每次 stream() 记录
    (method, url)。
    """

    class _FakeProbeClient:
        def __init__(self, **kwargs) -> None:
            inits.append(kwargs)

        def __enter__(self) -> "_FakeProbeClient":
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

        def stream(self, method: str, url: str) -> _FakeStreamContext:
            calls.append((method, url))
            outcome = script.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return _FakeStreamContext()

    return _FakeProbeClient


@pytest.fixture
def probe_env(monkeypatch):
    """装配假 httpx.Client + 警告记录器，返回 (script, calls, inits, warnings)。"""
    script: list = []
    calls: list = []
    inits: list = []
    warnings: list = []
    monkeypatch.setattr(httpx, "Client", _make_fake_probe_client(script, calls, inits))
    monkeypatch.setattr(
        smart_router_module, "log_warning", lambda msg: warnings.append(msg)
    )
    return script, calls, inits, warnings


# ----------------------------------------------------------------------
# host 解析与 record / _record_probe / _probe_due_locked 的无 host 守卫
# ----------------------------------------------------------------------


def test_host_of_invalid_ipv6_returns_empty():
    """H1：61-62 —— urlparse().hostname 抛 ValueError 时返回空串。"""
    assert _host_of("http://[::1") == ""


def test_host_of_normal_and_hostless():
    """H2：对照 —— 正常 host 与无 host（相对 URL）各走一行。"""
    assert _host_of("https://example.com/x.json") == "example.com"
    assert _host_of("relative/path") == ""


def test_record_hostless_url_creates_no_stat():
    """H3：152 —— record 无 host 的 URL 时早退，不建统计、不抛错。"""
    router = _make_router()
    router.record("relative/path", ok=True, latency=0.5)
    router.record("relative/path", ok=False)
    assert router._stats == {}


def test_record_invalid_ipv6_url_creates_no_stat():
    """H4：61-62 + 152 联动 —— 非法 IPv6 URL 经 _host_of 异常路返回空串，
    record 随之早退。"""
    router = _make_router()
    router.record("http://[::1/x", ok=True, latency=0.5)
    assert router._stats == {}


def test_record_probe_hostless_url_creates_no_stat():
    """P1：228 —— _record_probe 无 host 的 URL 时早退，不建统计。"""
    router = _make_router()
    router._record_probe("relative/path", True, 0.1)
    assert router._stats == {}


def test_probe_due_locked_empty_host_is_false():
    """P0：236 —— _probe_due_locked 空 host 返回 False（不探测）。"""
    router = _make_router()
    assert router._probe_due_locked("", 1000.0) is False


def test_probe_due_locked_unknown_and_never_probed():
    """P2：对照 —— 未知 host 应探测；已有统计但 last_probe<=0（初值）也应探测。"""
    router = _make_router()
    assert router._probe_due_locked("new.example.com", 1000.0) is True
    router._stats["old.example.com"] = _HostStat()
    assert router._probe_due_locked("old.example.com", 1000.0) is True


# ----------------------------------------------------------------------
# __init__ 默认构造
# ----------------------------------------------------------------------


def test_default_constructor_builds_own_config():
    """C1：98-100 —— 无参构造时内部新建 OttConfig，取默认路由参数。"""
    router = SmartRouteSelector()
    assert router._prefix_mirrors == []
    assert router._probe_ttl == 300.0
    assert router._probe_timeout == 2.0
    assert router._probe_workers == 4


# ----------------------------------------------------------------------
# _sort_key 四组排序键
# ----------------------------------------------------------------------


def test_sort_key_unknown_host_uses_derivation_order():
    """K1：278-279 —— 无统计（stat is None）→ 组 1，按派生序号。"""
    router = _make_router()
    assert router._sort_key("https://a.example.com/x", None, 3, 1000.0) == (
        1,
        3.0,
        3,
    )


def test_sort_key_cooling_host_uses_remaining_cooldown():
    """K2：280-281 —— 冷却中 → 组 2，按剩余冷却时间。"""
    router = _make_router()
    stat = _HostStat(cooldown_until=1010.0)
    assert router._sort_key("https://a.example.com/x", stat, 2, 1000.0) == (
        2,
        10.0,
        2,
    )


def test_sort_key_no_latency_no_cooldown_sorts_last_group():
    """K3：282-283 —— 有统计、无冷却、延迟未知 → 组 2，组内值 0.0。"""
    router = _make_router()
    stat = _HostStat(cooldown_until=0.0, latency_ewma=None)
    assert router._sort_key("https://a.example.com/x", stat, 1, 1000.0) == (
        2,
        0.0,
        1,
    )


def test_sort_key_known_latency_sorts_first_group():
    """K4：284 —— 已知延迟 → 组 0，按延迟升序。"""
    router = _make_router()
    stat = _HostStat(latency_ewma=0.5)
    assert router._sort_key("https://a.example.com/x", stat, 2, 1000.0) == (
        0,
        0.5,
        2,
    )


def test_expired_cooldown_sorts_after_unknown(monkeypatch):
    """K5：283 公开行为 —— 失败冷却过期（延迟仍未知）后，该 host 排在
    未知候选之后；探测抛错时静默退化，未知 host 保持无统计（组 1）。"""
    now = [1000.0]

    def clock() -> float:
        return now[0]

    router = SmartRouteSelector(OttConfig(), clock=clock)
    router.record(RAW_URL, ok=False)  # raw 失败：冷却至 1030，延迟未知

    def boom(url: str):
        raise RuntimeError("probe offline")

    monkeypatch.setattr(router, "_probe_url", boom)
    # 冷却过期 + 探测结果新鲜：raw 不重新探测；jsDelivr 探测抛错后退化。
    now[0] = 2000.0
    with router._lock:
        router._stats["raw.githubusercontent.com"].last_probe = 2000.0
    cands = router.ordered_candidates(RAW_URL)
    assert cands == [JSDELIVR_URL, RAW_URL]


# ----------------------------------------------------------------------
# IPFS：仓内路径派生不出时不追加网关
# ----------------------------------------------------------------------


def test_ipfs_cid_with_unmappable_url_adds_no_gateway(monkeypatch):
    """I1：199->202 —— 非 GitHub URL + ipfs_cid 时路径为 None，
    不追加任何网关候选。CID 须用合法值（非法 CID 时
    ipfs_gateway_urls 本就返回 []，`if True:` 变异将不可观测）。"""
    router = _make_router()
    monkeypatch.setattr(SmartRouteSelector, "_probe_url", lambda url: (True, 0.1))
    cands = router.ordered_candidates(
        "https://texts.example.org/ott-repo.json",
        ipfs_cid="bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi",
    )
    assert cands == ["https://texts.example.org/ott-repo.json"]


# ----------------------------------------------------------------------
# _probe_url：假 httpx.Client 驱动 HEAD/GET 两路
# ----------------------------------------------------------------------


def test_probe_url_head_success(probe_env):
    """D1：249-258 —— HEAD 即成功，返回 (True, 耗时)；client 入参透传
    探测超时 / trust_env=False / 不跟随跳转。"""
    script, calls, inits, warnings = probe_env
    script.append(None)
    router = SmartRouteSelector(OttConfig(), clock=_FakeClock([100.0, 100.25]))
    ok, latency = router._probe_url("https://a.example.com/x.json")
    assert (ok, latency) == (True, 0.25)
    assert calls == [("HEAD", "https://a.example.com/x.json")]
    assert inits == [{"timeout": 2.0, "trust_env": False, "follow_redirects": False}]
    assert warnings == []


def test_probe_url_head_error_falls_back_to_get_success(probe_env):
    """D2：259-261（HEAD 路）—— HEAD 网络错误后 GET 成功；HEAD 的失败
    不记警告（只在 GET 失败时记）。"""
    script, calls, inits, warnings = probe_env
    script.extend([httpx.ConnectError("head refused"), None])
    router = SmartRouteSelector(OttConfig(), clock=_FakeClock([100.0, 100.5, 100.75]))
    ok, latency = router._probe_url("https://a.example.com/x.json")
    assert (ok, latency) == (True, 0.25)
    assert calls == [
        ("HEAD", "https://a.example.com/x.json"),
        ("GET", "https://a.example.com/x.json"),
    ]
    assert warnings == []


def test_probe_url_both_methods_http_error_returns_false(probe_env):
    """D3：259-261（GET 路）—— HEAD 与 GET 均网络错误，返回 (False, 0.0)，
    只在 GET 失败时记一条警告。"""
    script, calls, inits, warnings = probe_env
    script.extend(
        [httpx.ConnectError("head refused"), httpx.ConnectError("get refused")]
    )
    router = _make_router()
    assert router._probe_url("https://a.example.com/x.json") == (False, 0.0)
    assert [m for m, _ in calls] == ["HEAD", "GET"]
    assert len(warnings) == 1
    assert "a.example.com" in warnings[0]


def test_probe_url_os_error_on_both_methods_returns_false(probe_env):
    """D4：262-263 —— HEAD 与 GET 均抛 OSError，返回 (False, 0.0)，
    两路各记一条警告。"""
    script, calls, inits, warnings = probe_env
    script.extend([OSError("head os fail"), OSError("get os fail")])
    router = _make_router()
    assert router._probe_url("https://a.example.com/x.json") == (False, 0.0)
    assert [m for m, _ in calls] == ["HEAD", "GET"]
    assert len(warnings) == 2
    assert all("a.example.com" in w for w in warnings)


def test_probe_url_head_os_error_falls_back_to_get_success(probe_env):
    """D5：262-263（HEAD 路）—— HEAD 抛 OSError 后 GET 成功；HEAD 的
    OSError 记一条警告，仍返回成功。"""
    script, calls, inits, warnings = probe_env
    script.extend([OSError("head os fail"), None])
    router = SmartRouteSelector(OttConfig(), clock=_FakeClock([100.0, 100.5, 100.75]))
    ok, latency = router._probe_url("https://a.example.com/x.json")
    assert (ok, latency) == (True, 0.25)
    assert [m for m, _ in calls] == ["HEAD", "GET"]
    assert len(warnings) == 1
    assert "a.example.com" in warnings[0]
