"""ADR-723: utils 文件/HTTP 直达面形状收口。

探针实证：atomic path=str/mode 毒化全权限、data 裸崩；
prune now=NaN 绕宽限删文件、recursive='false' 递归删、
suffixes 串逐字、maybe_prune 先打节流戳后崩；quarantine
非路径裸崩；scan suffixes 串误匹配、generator 多遍消费；
merge 别名/深递归/NaN 误判；sidecar str 裸崩、fileno 毒化；
Inflight unhashable 裸崩、毒化 key 驻留；file_read/http
上限毒化 inf 无界、encoding 毒化、stream 内层 TypeError
误当签名不符重读；http deadline 强转/NaN clock 绕守卫、
status/location/headers 毒化、fetch 毒化先派发、回包
content 强转假成功。口径：bool 只认真 bool、上限钳界、
校验在写/删/派发前、失败不写状态、别名拷贝、合法保留。
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import httpx
import pytest

from src.backend.utils import (
    atomic_write as aw,
    cache_quota as cq,
    file_lock as fl,
    file_read as fr,
    file_scan as fs,
    http_body as hb,
    packaging as pk,
    quarantine as qz,
)
from src.backend.utils.inflight import InflightKeys

HUGE = "x" * 100_000
NAN = float("nan")
INF = float("inf")


# --- atomic_write ---


def test_atomic_str_path_and_legal_mode(tmp_path: Path) -> None:
    target = tmp_path / "f.txt"
    aw.atomic_write_bytes(str(target), b"data", mode=0o600)
    assert target.read_bytes() == b"data"
    if os.name == "posix":  # Windows 权限位是合成的（0o666/0o444），ADR-739
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
    aw.atomic_write_text(str(target), "文本")
    assert target.read_text(encoding="utf-8") == "文本"
    assert aw.resolve_write_target(str(target)) == target


@pytest.mark.parametrize("mode", ["false", NAN, 10**30, True, -1, 0o7777, 0o1000])
def test_atomic_poison_mode_falls_back_not_full_perm(tmp_path: Path, mode) -> None:
    target = tmp_path / "m.bin"
    aw.atomic_write_bytes(target, b"x", mode=mode)
    if os.name == "posix":  # 同上：权限位口径仅 POSIX（ADR-739）
        assert stat.S_IMODE(target.stat().st_mode) == 0o644


@pytest.mark.parametrize("data", ["x", 5, None, {"a": 1}, (b"x" for _ in range(1))])
def test_atomic_poison_data_rejected_before_write(tmp_path: Path, data) -> None:
    target = tmp_path / "t.bin"
    with pytest.raises(ValueError):
        aw.atomic_write_bytes(target, data)
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []


def test_atomic_poison_path_and_text_and_discard(tmp_path: Path) -> None:
    for bad in (None, 123, {}, "", "a\x00b"):
        with pytest.raises(ValueError):
            aw.atomic_write_bytes(bad, b"x")
        aw.discard_staged(bad)  # 静默不崩、不按 fd 删
    with pytest.raises(ValueError):
        aw.atomic_write_text(tmp_path / "t", b"x")
    assert list(tmp_path.iterdir()) == []


# --- cache_quota ---


def _cache_files(root: Path, count: int = 3) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    files = []
    for i in range(count):
        f = root / f"f{i}.json"
        f.write_bytes(b"x" * 100)
        os.utime(f, (1000 + i, 1000 + i))
        files.append(f)
    return files


def test_prune_poison_now_and_grace_do_not_bypass(tmp_path: Path) -> None:
    files = _cache_files(tmp_path / "cache")
    result = cq.prune_cache(
        tmp_path / "cache",
        suffixes={".json"},
        max_bytes=10,
        max_files=10,
        grace_seconds=10**9,
        now=NAN,
    )
    assert result.deleted_files == 0
    assert all(f.exists() for f in files)
    result = cq.prune_cache(
        tmp_path / "cache",
        suffixes={".json"},
        max_bytes=10,
        max_files=10,
        grace_seconds="5",
        now=2000.0,
    )
    assert result.deleted_files == 0  # 毒化 grace 直接不删
    assert all(f.exists() for f in files)


def test_prune_recursive_false_string_and_suffix_string(tmp_path: Path) -> None:
    root = tmp_path / "cache"
    files = _cache_files(root / "sub", count=1)
    result = cq.prune_cache(
        root,
        suffixes={".json"},
        max_bytes=10,
        max_files=10,
        recursive="false",
        grace_seconds=0,
    )
    assert result.deleted_files == 0
    assert files[0].exists()
    for bad_suffixes in (".json", None, 123, {""}, {123}):
        result = cq.prune_cache(
            root, suffixes=bad_suffixes, max_bytes=10, max_files=10, grace_seconds=0
        )
        assert result.deleted_files == 0
    assert files[0].exists()
    # generator 一遍消费、合法递归仍删
    result = cq.prune_cache(
        root,
        suffixes=(s for s in [".json"]),
        max_bytes=10,
        max_files=10,
        recursive=True,
        grace_seconds=0,
    )
    assert result.deleted_files == 1
    assert not files[0].exists()


def test_prune_poison_root_protect_and_caps(tmp_path: Path) -> None:
    files = _cache_files(tmp_path / "cache")
    for kwargs in (
        dict(root=123),
        dict(root=tmp_path / "cache", protect=123),
    ):
        root = kwargs.pop("root")
        result = cq.prune_cache(
            root,
            suffixes={".json"},
            max_bytes=10,
            max_files=10,
            grace_seconds=0,
            **kwargs,
        )
        assert result.deleted_files == 0
    assert all(f.exists() for f in files)
    # inf / 巨数配额钳界回落默认，不无界也不误删
    result = cq.prune_cache(
        tmp_path / "cache",
        suffixes={".json"},
        max_bytes=INF,
        max_files=10**30,
        grace_seconds=0,
    )
    assert result.deleted_files == 0
    assert all(f.exists() for f in files)


def test_maybe_prune_poison_does_not_stamp_throttle(tmp_path: Path) -> None:
    root = tmp_path / "cache3"
    root.mkdir()
    result = cq.maybe_prune_cache(root, suffixes=None, max_bytes=10, max_files=10)
    assert result.deleted_files == 0
    assert str(root) not in cq._last_prune
    assert not any("cache3" in k for k in cq._last_prune)
    # 合法调用随后仍可真正执行（未被毒化占窗）
    files = _cache_files(root)
    result = cq.maybe_prune_cache(root, suffixes={".json"}, max_bytes=10, max_files=10)
    assert str(root) in cq._last_prune or any("cache3" in k for k in cq._last_prune)
    assert files  # 宽限内不删，节流戳已打


# --- quarantine ---


def test_quarantine_poison_path_and_legal(tmp_path: Path) -> None:
    for bad in (123, None, {}, "", "a\x00b", HUGE):
        assert qz.quarantine_corrupt_file(bad) is None
    target = tmp_path / "data.json"
    target.write_text("{bad", encoding="utf-8")
    dest = qz.quarantine_corrupt_file(str(target))
    assert dest is not None and dest.exists()
    assert not target.exists()


# --- file_scan ---


def test_paths_with_suffixes_poison_and_generator(tmp_path: Path) -> None:
    for name in ("a.txt", "b.t", "noext", "c.md", "D.TXT"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    assert fs.paths_with_suffixes(tmp_path, ".txt") == []
    assert fs.paths_with_suffixes(tmp_path, None) == []
    names = sorted(
        p.name for p in fs.paths_with_suffixes(tmp_path, (s for s in [".txt", ".md"]))
    )
    assert names == ["D.TXT", "a.txt", "c.md"]
    assert sorted(p.name for p in fs.paths_with_suffixes(str(tmp_path), {".txt"})) == [
        "D.TXT",
        "a.txt",
    ]
    assert fs.paths_with_suffixes(123, {".txt"}) == []
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "e.txt").write_text("x", encoding="utf-8")
    flat = fs.paths_with_suffixes(tmp_path, {".txt"}, recursive="false")
    assert all(p.parent == tmp_path for p in flat)


def test_dedupe_and_stem_poison() -> None:
    assert fs.dedupe_by_stem("abc") == []
    assert fs.dedupe_by_stem(None) == []
    assert fs.dedupe_by_stem([123, None, Path("A.txt"), Path("a.TXT")]) == [
        Path("A.txt")
    ]
    assert fs.stem_identity_key(None) == ""
    assert fs.stem_identity_key(123) == ""
    assert fs.stem_identity_key("Font") == "font"


# --- file_lock ---


def test_merge_changed_alias_deep_nan() -> None:
    existing = {"a": {"x": 1}, "lst": [1]}
    baseline = {"a": {"x": 1}, "lst": [1]}
    new = {"a": {"x": 1}, "lst": [1]}
    merged = fl.merge_changed(existing, baseline, new)
    merged["a"]["x"] = 99
    merged["lst"].append(2)
    assert existing == {"a": {"x": 1}, "lst": [1]}
    assert merged is not existing
    deep_e = deep_b = deep_n = {}
    for _ in range(2000):
        deep_e, deep_b, deep_n = {"a": deep_e}, {"a": deep_b}, {"a": deep_n}
    result = fl.merge_changed(deep_e, deep_b, deep_n)
    assert isinstance(result, dict)
    # NaN 未改不误判变更：沿用 existing
    assert fl.merge_changed({"a": 1}, {"a": NAN}, {"a": NAN}) == {"a": 1}
    # 本实例真改仍生效；bool 与 int 不判等
    assert fl.merge_changed({"a": 1}, {"a": 1}, {"a": 2}) == {"a": 2}
    assert fl.merge_changed({"a": 1}, {"a": 1}, {"a": True}) == {"a": True}
    # 删键 / 磁盘独有键保留
    assert fl.merge_changed(
        {"keep": 1, "drop": 2, "disk": 3}, {"keep": 1, "drop": 2}, {"keep": 1}
    ) == {"keep": 1, "disk": 3}


def test_sidecar_lock_str_and_poison(tmp_path: Path) -> None:
    target = tmp_path / "x.json"
    with fl.sidecar_lock(str(target)) as resolved:
        assert resolved == target
    for bad in (None, 123, {}, ""):
        with pytest.raises(ValueError):
            with fl.sidecar_lock(bad):
                pass


def test_lock_file_exclusive_poison_fileno() -> None:
    class BadF:
        def fileno(self):
            return "x"

    class RaisingF:
        def fileno(self):
            raise RuntimeError("boom")

    fl.lock_file_exclusive(BadF())
    fl.lock_file_exclusive(RaisingF())
    fl.lock_file_exclusive(None)


# --- inflight ---


def test_inflight_poison_keys_not_resident() -> None:
    keys = InflightKeys()
    for bad in (["a"], {"a": 1}, None, 123, "", HUGE, True):
        assert keys.try_acquire(bad) is False
        keys.release(bad)
        assert bad not in keys
    assert keys.try_acquire("k") is True
    assert keys.try_acquire("k") is False
    keys.release("k")
    assert keys.try_acquire("k") is True


# --- packaging ---


def test_packaging_escape_rejected_legal_kept() -> None:
    legal = pk.resource_path("resources", "texts")
    assert legal.parts[-2:] == ("resources", "texts")
    assert pk.resource_path(*Path("resources/texts").parts) == legal
    for bad in (
        ("/etc/passwd",),
        ("../escape",),
        ("resources", "..", "escape"),
        ("resources/../../escape",),
        (123,),
        (None,),
        ("",),
        ("a\x00b",),
        (HUGE,),
        ("C:\\Windows",),
    ):
        with pytest.raises(ValueError):
            pk.resource_path(*bad)
        with pytest.raises(ValueError):
            pk.bundled_root_for(*bad)


# --- file_read ---


@pytest.mark.parametrize("value", ["5", None, {}, NAN, INF, -INF, True, 2.5, [5]])
def test_resolve_max_bytes_poison_defaults(value) -> None:
    assert fr.resolve_max_bytes(value) == fr.DEFAULT_MAX_FILE_BYTES
    assert hb.resolve_max_bytes(value) == hb.DEFAULT_MAX_RESPONSE_BYTES


def test_resolve_max_bytes_clamped_and_legal() -> None:
    assert fr.resolve_max_bytes(7) == 7
    assert fr.resolve_max_bytes(0) == fr.DEFAULT_MAX_FILE_BYTES
    assert fr.resolve_max_bytes(10**30) == fr.DEFAULT_MAX_FILE_BYTES
    assert hb.resolve_max_bytes(7) == 7
    assert hb.resolve_max_bytes(10**30) == 64 * 1024 * 1024


def test_read_poison_limits_encoding_path(tmp_path: Path) -> None:
    target = tmp_path / "f.txt"
    target.write_text("hello world", encoding="utf-8")
    assert fr.read_text_prefix(target, INF) == "hello world"
    assert fr.read_text_prefix(target, 2.5) == "hello world"
    assert fr.read_text_prefix(target, "5") == "hello world"
    assert fr.read_text_prefix(target, 5) == "hello"
    assert fr.read_bytes_limited(target, INF) == b"hello world"
    assert fr.read_text_limited(target, encoding={}) == "hello world"
    assert fr.read_text_limited(target, encoding="no-such-codec") == "hello world"
    for bad in (0, None, {}, ""):
        with pytest.raises(ValueError):
            fr.read_bytes_limited(bad, 10)


def test_sniff_decode_poison() -> None:
    assert fr.sniff_bom_encoding("abc") is None
    assert fr.sniff_bom_encoding(None) is None
    assert fr.sniff_bom_encoding(b"\xef\xbb\xbfx") == "utf-8-sig"
    with pytest.raises(ValueError):
        fr.decode_local_text("abc")
    assert fr.decode_local_text(bytearray(b"abc")) == "abc"


def test_read_stream_inner_typeerror_not_reread() -> None:
    class BadStream:
        def __init__(self) -> None:
            self.calls = 0

        def read(self, n=-1):
            self.calls += 1
            raise TypeError("inner bug")

    stream = BadStream()
    with pytest.raises(TypeError, match="inner bug"):
        fr.read_stream_limited(stream)
    assert stream.calls == 1


def test_read_stream_chunk_poison_and_noarg() -> None:
    class IntStream:
        def read(self, n=-1):
            return 123

    class MixStream:
        def __init__(self) -> None:
            self.i = 0

        def read(self, n=-1):
            self.i += 1
            return b"ab" if self.i == 1 else ("cd" if self.i == 2 else "")

    class NoArgStream:
        def read(self):
            return "content"

    with pytest.raises(ValueError):
        fr.read_stream_limited(IntStream())
    with pytest.raises(ValueError):
        fr.read_stream_limited(MixStream())
    assert fr.read_stream_limited(NoArgStream()) == "content"
    with pytest.raises(ValueError):
        fr.read_stream_limited(object())


# --- http_body deadline ---


@pytest.mark.parametrize("value", ["5", "inf", [], {}, NAN, INF, True, None, -1])
def test_resolve_deadline_poison_defaults(value) -> None:
    assert hb.resolve_deadline_s(value) == hb.DEFAULT_FETCH_DEADLINE_S


def test_resolve_deadline_clamped() -> None:
    assert hb.resolve_deadline_s(10**30) == 3600.0
    assert hb.resolve_deadline_s(1e30) == 3600.0
    assert hb.resolve_deadline_s(5) == 5.0


def test_fetch_deadline_poison_clock_fail_closed() -> None:
    for clock in (lambda: NAN, lambda: "x", None, 123):
        deadline = hb.FetchDeadline(30, clock=clock)
        if clock is None or clock == 123:
            assert deadline.remaining() > 0  # 非可调用回落 monotonic
        else:
            assert deadline.remaining() == 0.0
            with pytest.raises(hb.FetchDeadlineError):
                deadline.check()


@pytest.mark.parametrize("base", ["5", "abc", {}, [], NAN, -1, True, INF])
def test_capped_timeout_poison(base) -> None:
    deadline = hb.FetchDeadline(30)
    timeout = deadline.capped_timeout(base)
    assert 0 < timeout.read <= 30
    assert deadline.capped_timeout(10**30).read <= 30
    assert deadline.capped_timeout(5).read == 5
    assert deadline.capped_timeout(None).read <= 30


def test_deadline_chunks_poison() -> None:
    deadline = hb.FetchDeadline(30)
    with pytest.raises(ValueError):
        list(hb.deadline_chunks({"a": 1}, deadline))
    with pytest.raises(ValueError):
        list(hb.deadline_chunks([b"x"], None))
    assert list(hb.deadline_chunks([b"x"], deadline)) == [b"x"]


# --- http_body response / redirect / headers ---


@pytest.mark.parametrize("status", ["404", None, True, 99, 600, NAN, {}])
def test_limited_response_poison_status_raises(status) -> None:
    response = hb.LimitedResponse(status, {}, b"")
    assert response.status_code == 599
    with pytest.raises(httpx.HTTPStatusError):
        response.raise_for_status()


def test_limited_response_alias_and_content() -> None:
    headers = {"X-A": "1", 2: "bad", "X-B": 3}
    response = hb.LimitedResponse(200, headers, bytearray(b"ok"), text=None)
    headers["X-A"] = "mutated"
    assert response.headers == {"X-A": "1"}
    assert response.content == b"ok"
    assert response.text == "ok"
    response.raise_for_status()
    assert hb.LimitedResponse(200, {}, 5).content == b""
    assert hb.LimitedResponse(200, {}, [65, 66]).content == b""


def test_resolve_redirect_poison() -> None:
    for location in (123, None, "", "/" + HUGE, "/a b", "/a\x00b"):
        with pytest.raises(hb.RedirectPolicyError):
            hb.resolve_redirect("https://a.com/", location, "https://a.com/")
    assert (
        hb.resolve_redirect("https://a.com/x", "/y", "https://a.com/")
        == "https://a.com/y"
    )
    with pytest.raises(hb.RedirectPolicyError):
        hb.resolve_redirect(None, "/y", "https://a.com/")


def test_strip_sensitive_headers_poison() -> None:
    headers = {1: "v", "Authorization": "s", "X-Keep": "1", "X-Bad": 5}
    stripped = hb.strip_sensitive_headers(headers, "https://a.com/", "https://b.com/")
    assert stripped == {"X-Keep": "1"}
    same = hb.strip_sensitive_headers(headers, "https://a.com/", "https://a.com/")
    assert same == {"Authorization": "s", "X-Keep": "1"}
    assert (
        hb.strip_sensitive_headers([("A", "1")], "https://a.com/", "https://a.com/")
        == {}
    )
    # URL 毒化按跨 origin 剥离
    assert "Authorization" not in hb.strip_sensitive_headers(
        {"Authorization": "s"}, None, None
    )


# --- fetch_limited ---


class _FakeResp:
    def __init__(self, status=200, content=b"ok", headers=None, text="ok"):
        self.status_code, self.content = status, content
        self.headers, self.text = headers or {}, text

    def raise_for_status(self):
        pass


class _FakeClient:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def get(self, url, **kw):
        self.calls.append(("get", url))
        return self.resp

    def request(self, method=None, url=None, **kw):
        self.calls.append((method, url))
        return self.resp


@pytest.mark.parametrize(
    "method,url,kwargs",
    [
        (None, "https://a.com/", {}),
        (123, "https://a.com/", {}),
        ("GET POST", "https://a.com/", {}),
        ("GET", {"u": 1}, {}),
        ("GET", "ftp://a.com/", {}),
        ("GET", "https://a.com/" + HUGE, {}),
        ("GET", "https://a.com/", {"headers": {1: "v"}}),
        ("GET", "https://a.com/", {"headers": [("A", "1")]}),
        ("GET", "https://a.com/", {"timeout": "5"}),
        ("GET", "https://a.com/", {"timeout": NAN}),
    ],
)
def test_fetch_poison_rejected_before_dispatch(method, url, kwargs) -> None:
    client = _FakeClient(_FakeResp())
    with pytest.raises(ValueError):
        hb.fetch_limited(client, method, url, **kwargs)
    assert client.calls == []


def test_fetch_request_style_false_string_not_dispatch_style() -> None:
    client = _FakeClient(_FakeResp())
    response = hb.fetch_limited(client, "GET", "https://a.com/", request_style="false")
    assert response.status_code == 200
    assert client.calls == [("get", "https://a.com/")]
    client2 = _FakeClient(_FakeResp())
    hb.fetch_limited(client2, "GET", "https://a.com/", request_style=True)
    assert client2.calls == [("GET", "https://a.com/")]


@pytest.mark.parametrize(
    "resp",
    [
        _FakeResp(status=None),
        _FakeResp(status="200"),
        _FakeResp(status=True),
        _FakeResp(content=5),
        _FakeResp(content=[65, 66]),
        _FakeResp(content="ok"),
        _FakeResp(content=None),
    ],
)
def test_fetch_poison_response_rejected(resp) -> None:
    client = _FakeClient(resp)
    with pytest.raises(ValueError):
        hb.fetch_limited(client, "GET", "https://a.com/")


def test_fetch_legal_and_max_bytes_poison() -> None:
    client = _FakeClient(_FakeResp(content=bytearray(b"ok"), text=None))
    response = hb.fetch_limited(client, "GET", "https://a.com/", max_bytes=INF)
    assert response.status_code == 200
    assert response.content == b"ok"
    assert response.text == "ok"
