"""ADR-613：src/ 剩余 9 处已证不可达 / 平台分支 pragma 收口的行为锁定测试。

缺口来源：全量 coverage（ADR-612 轮，hidden_files/coverage_adr612_src.txt）：
src/ 整体 99%（19802 句 / 10 缺失 / 7 未走完弧），仅余 9 处——
全部已在 ADR-548 / ADR-550 / ADR-551 中按同一标准定性为严格不可达
（前置条件在同一执行流内排除了该分支）或平台分支（runtime_config
fcntl，行为已由 ADR-558 子进程测试证明）：
- pinning.py 106-107（ADR-548）、session_context.py 212（ADR-551）、
  ott_rule_interpreter.py 396（ADR-548）、manifest.py 382（ADR-550）、
  normalize.py 155（ADR-550）、open_library_model.py 179（ADR-551）、
  text_load_coordinator.py 436（ADR-548）、char_stats_service.py
  1164->1162 弧（ADR-550）、runtime_config.py 10-11（Windows 分支）。
本轮生产代码只加 ``# pragma: no cover`` 注释（零行为变化），把上述
定性落到覆盖率计量里；本文件只加行为锁定测试——锁住各 pragma 邻域的
可达行为，使未来改动破坏不变式时测试先失败（探针见
hidden_files/probe_adr613_src_gaps.py）。
"""

from __future__ import annotations

import base64
import socket
from unittest.mock import MagicMock

import httpx
import pytest
from PySide6.QtCore import QCoreApplication, Qt

from src.backend.application.session_context import TypingSessionContext
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.ott_rule_interpreter import OttRuleInterpreter
from src.backend.models.entity.char_stat import CharStat
from src.backend.ott_sdk.manifest import _normalize_source
from src.backend.ott_sdk.normalize import is_valid_ipfs_cid
from src.backend.ott_sdk.pinning import pinned_manifest_url
from src.backend.presentation.models.open_library_model import (
    OpenLibraryListModel,
)
from src.backend.presentation.text_load_coordinator import TextLoadCoordinator


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


@pytest.fixture(autouse=True)
def _mock_dns(monkeypatch):
    """域名解析固定为公网 IP，保证 _pin_url 测试离线且确定（ADR-548 同款）。"""
    monkeypatch.setattr(
        "src.backend.integration.ott_rule_interpreter.socket.getaddrinfo",
        lambda _host, _port: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))
        ],
    )


# ---------------------------------------------------------------------------
# A. pinning.pinned_manifest_url：钉扎替换行为（106-107 行 pragma 邻域）
# ---------------------------------------------------------------------------


def test_pinned_manifest_url_replaces_ref_and_keeps_query_fragment() -> None:
    """ref 段替换、其余部分原样保留（query / fragment 不动）。"""
    url = "https://raw.githubusercontent.com/o/r/main/manifest.json?x=1#frag"
    assert pinned_manifest_url(url, "v2.0.0") == (
        "https://raw.githubusercontent.com/o/r/v2.0.0/manifest.json?x=1#frag"
    )


def test_pinned_manifest_url_invalid_ref_or_non_raw_is_none() -> None:
    """非法 ref 与非 raw 形态回 None（_raw_parts 守卫口径）。"""
    raw = "https://raw.githubusercontent.com/o/r/main/manifest.json"
    assert pinned_manifest_url(raw, "bad ref") is None
    assert pinned_manifest_url("https://example.com/x.json", "v1") is None


# ---------------------------------------------------------------------------
# B. session_context.setup_slice_mode：向上取整（212 行 pragma 邻域）
# ---------------------------------------------------------------------------


def test_setup_slice_mode_total_is_ceiling() -> None:
    """片总数 = ceil(len(text) / slice_size)，非整除时向上取整。"""
    ctx = TypingSessionContext()
    assert ctx.setup_slice_mode("abcde", 2, 1, 0, 0, 0, 1, "retype") == 3
    assert ctx.slice_total == 3
    ctx2 = TypingSessionContext()
    assert ctx2.setup_slice_mode("abcd", 2, 1, 0, 0, 0, 1, "retype") == 2
    assert ctx2.slice_total == 2


# ---------------------------------------------------------------------------
# C. ott_rule_interpreter._pin_url：pin 成功路（396 行 pragma 邻域）
# ---------------------------------------------------------------------------


def test_pin_url_pinned_returns_ip_url_and_host_header() -> None:
    """HTTP + 可解析域名 → IP 直连 URL + 原 Host 头，原请求头保留。"""
    interp = OttRuleInterpreter(MagicMock(spec=httpx.Client))
    url, headers = interp._pin_url(
        "http://example.com/manifest.json", {"Accept": "application/json"}
    )
    assert url == "http://93.184.216.34:80/manifest.json"
    assert headers == {"Accept": "application/json", "Host": "example.com"}


# ---------------------------------------------------------------------------
# D. manifest._normalize_source：五种 kind 均归一化（382 行 pragma 邻域）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "kind"),
    [
        (
            {"type": "repository-ref", "url": "https://example.com/repo"},
            "repository-ref",
        ),
        (
            {"type": "ott-script", "url": "https://example.com/s.py"},
            "ott-script",
        ),
        (
            {
                "type": "ott-instance",
                "authority": "example.com",
                "endpoints": [{"url": "https://example.com"}],
            },
            "ott-instance",
        ),
        ({"type": "ott-rule", "rule_id": "r1"}, "ott-rule"),
        (
            {
                "type": "ott-bridge",
                "bridge_kind": "http",
                "endpoint": "https://example.com",
            },
            "ott-bridge",
        ),
    ],
)
def test_normalize_source_all_five_kinds_return_dict(source, kind) -> None:
    """五种 kind 各自归一化为含正确 type 的 dict（382 行前五个分支穷尽）。"""
    result = _normalize_source(source)
    assert isinstance(result, dict)
    assert result["type"] == kind


# ---------------------------------------------------------------------------
# E. normalize.is_valid_ipfs_cid：codec / multihash 阳性口径（155 行 pragma 邻域）
# ---------------------------------------------------------------------------


def _cid(raw: bytes) -> str:
    """手工拼 CIDv1：multibase base32 无 padding（ADR-547 同款）。"""
    return "b" + base64.b32encode(raw).decode().rstrip("=").lower()


def test_cid_raw_codec_is_valid() -> None:
    """codec raw（0x55）+ sha2-256 的合法 CIDv1 回 True。"""
    raw = b"\x01\x55\x12\x20" + bytes(range(32))
    assert is_valid_ipfs_cid(_cid(raw)) is True


def test_cid_sha2_512_is_valid() -> None:
    """multihash sha2-512（0x13）+ 64 字节摘要的合法 CIDv1 回 True。"""
    raw = b"\x01\x70\x13\x40" + bytes(range(64))
    assert is_valid_ipfs_cid(_cid(raw)) is True


# ---------------------------------------------------------------------------
# F. open_library_model.data()：18 个 role 全量（179 行 pragma 邻域）
# ---------------------------------------------------------------------------


def _e(authority, entry_id, *, label=None, stype="ott-instance", repo="r1"):
    return {
        "entry_id": entry_id,
        "_authority": authority,
        "_source_label": label or authority,
        "_source_type": stype,
        "_repo_url": f"https://example.com/{repo}",
        "_repo_name": repo,
        "title": entry_id,
    }


def test_data_all_roles_header_and_entry_rows() -> None:
    """同一组两条目：表头行与条目行的 18 个 role 各回确定值。"""
    m = OpenLibraryListModel()
    m.set_entries([_e("a", "1"), _e("a", "2")])
    role = {v.data().decode(): k for k, v in m.roleNames().items()}
    assert len(role) == 18

    header = {
        "kind": "header",
        "groupKey": "a",
        "name": "a",
        "subtitle": "",
        "repoId": "",
        "repoUrl": "https://example.com/r1",
        "sourceType": "ott-instance",
        "trustState": "",
        "onDemand": False,
        "count": 2,
        "maxEntries": 0,
        "expanded": True,
        "entry": {},
        "entryId": "",
        "historyCount": 1,
        "historyExpanded": False,
        "rightsStatus": "active",
        "claimedBy": "",
    }
    for name, expected in header.items():
        assert m.data(m.index(0), role[name]) == expected, name

    entry = dict(header)
    entry.update({"kind": "entry", "entry": _e("a", "1"), "entryId": "1"})
    for name, expected in entry.items():
        assert m.data(m.index(1), role[name]) == expected, name


def test_data_unknown_role_is_none() -> None:
    """未注册的 role 回 None（name is None 早退，与 179 行末尾回 None 同值不同路）。"""
    m = OpenLibraryListModel()
    m.set_entries([_e("a", "1")])
    assert m.data(m.index(0), Qt.ItemDataRole.UserRole + 999) is None


# ---------------------------------------------------------------------------
# G. text_load_coordinator.load_random_slice：重置后确定性选片（436 行 pragma 邻域）
# ---------------------------------------------------------------------------


def _make_bridge() -> MagicMock:
    bridge = MagicMock()
    bridge.sliceModeChanged = MagicMock()
    bridge.loadOttCurrentSessionSegment = MagicMock()
    return bridge


def _make_coordinator():
    typing = MagicMock()
    return TextLoadCoordinator(
        typing_adapter=typing,
        text_adapter=MagicMock(),
        wenlai_adapter=MagicMock(),
        local_article_adapter=MagicMock(),
        trainer_adapter=MagicMock(),
    ), typing


def test_load_random_slice_all_visited_resets_and_picks_other() -> None:
    """total=2、全部访问过时重置已访问集，只剩当前片之外的 1 个可选项。"""
    coord, typing = _make_coordinator()
    bridge = _make_bridge()
    typing.slice_total = 2
    typing.slice_index = 1
    coord.source_slice_backend = "ott"
    coord._visited_slices = {1, 2}

    coord.load_random_slice(bridge)

    bridge.loadOttCurrentSessionSegment.assert_called_once_with(2)


# ---------------------------------------------------------------------------
# H. char_stats_service.get_slow_entries：词组外慢字逐条入列（1164 行 pragma 邻域）
# ---------------------------------------------------------------------------


def test_get_slow_entries_phrase_and_remaining_singles() -> None:
    """词组内慢字合并为词组条目，词组外慢字逐条入列。"""
    service = CharStatsService(repository=NoopCharStatsRepository())
    service._session_cache["慢"] = CharStat(char="慢", total_ms=1200, char_count=1)
    service._session_cache["字"] = CharStat(char="字", total_ms=1500, char_count=1)
    service._session_dirty.update({"慢", "字"})

    result = service.get_slow_entries("慢字好", phrase_positions={0}, threshold_ms=500)

    # 词组条目（慢，1.2）与逐条条目（字，1.5）都在；返回按耗时降序。
    assert result == [("字", 1.5), ("慢", 1.2)]
