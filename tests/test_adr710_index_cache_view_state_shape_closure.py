"""ADR-710：本地文件索引缓存 / 开源文库展开状态读回形状收口。

探针：索引缓存只验 version/size/mtime，encoding/total_chars/index
原样灌入——容器编码、未知 codec、巨数总字数、字符串/负数/浮点
偏移让取片崩或静默错位，工厂命中后还回写同一份毒化索引驻留；
展开状态读回只滤 bool 值，十万字键与五千条幽灵组写回驻留，
写入侧非 bool/容器值照单落盘。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.backend.integration.file_segment_provider import FileSegmentProvider
from src.backend.integration.open_library_view_state_store import (
    OpenLibraryViewStateStore,
    clean_expanded_state,
)
from src.backend.integration.segment_provider_factory import SegmentProviderFactory

_TEXT = "".join(chr(0x4E00 + (i % 500)) for i in range(25_000))


def _seed_cache(tmp_path: Path, monkeypatch) -> tuple[Path, Path, dict]:
    monkeypatch.setattr(
        "src.backend.integration.file_segment_provider.user_indexes_dir",
        lambda: tmp_path / "indexes",
    )
    p = tmp_path / "big.txt"
    p.write_text(_TEXT, encoding="utf-8")
    seed = FileSegmentProvider(str(p), small_file_threshold=100)
    assert seed.get_segment(10_000, 5) == _TEXT[10_000:10_005]
    seed.save_index_cache()
    cache_file = next((tmp_path / "indexes").glob("*.json"))
    return p, cache_file, json.loads(cache_file.read_text(encoding="utf-8"))


def _load_poisoned(tmp_path, monkeypatch, mutate) -> FileSegmentProvider:
    p, cache_file, data = _seed_cache(tmp_path, monkeypatch)
    mutate(data)
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is False
    # 全有全无：拒载不污染状态，随后现场重建取片正确
    assert fresh._index == [] and fresh._encoding is None
    assert fresh.get_total_chars() == len(_TEXT)
    assert fresh.get_segment(10_000, 5) == _TEXT[10_000:10_005]
    assert fresh.get_segment(24_995, 5) == _TEXT[24_995:]
    return fresh


def test_valid_cache_round_trip_unchanged(tmp_path, monkeypatch):
    p, _cache, data = _seed_cache(tmp_path, monkeypatch)
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is True
    assert fresh._encoding == data["encoding"]
    assert fresh._total_chars == len(_TEXT)
    assert fresh._index == [tuple(pair) for pair in data["index"]]
    assert fresh.get_segment(20_000, 5) == _TEXT[20_000:20_005]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(encoding=["utf-8"]),
        lambda d: d.update(encoding="no-such-codec-xyz"),
        lambda d: d.update(encoding="x" * 100_000),
        lambda d: d.update(encoding="base64_codec"),
        lambda d: d.update(encoding=""),
        lambda d: d.update(encoding=None),
    ],
)
def test_poisoned_encoding_rejected(tmp_path, monkeypatch, mutate):
    _load_poisoned(tmp_path, monkeypatch, mutate)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(total_chars={"a": 1}),
        lambda d: d.update(total_chars=-5),
        lambda d: d.update(total_chars=10**400),
        lambda d: d.update(total_chars="25000"),
        lambda d: d.update(total_chars=True),
        lambda d: d.update(total_chars=None),
        # 总字数超过字节数（每字至少一字节）不可能为真
        lambda d: d.update(total_chars=d["size"] + 1),
    ],
)
def test_poisoned_total_chars_rejected(tmp_path, monkeypatch, mutate):
    _load_poisoned(tmp_path, monkeypatch, mutate)


@pytest.mark.parametrize(
    "index",
    [
        [123],
        ["ab"],
        [{"a": 1, "b": 2}],
        [[0, 0, 999]],
        [[0]],
        [[[], {}]],
        [["0", "0"], ["10000", "10000"], ["20000", "20000"]],
        [[0, -100], [10_000, -50], [20_000, 60_000]],
        [[0, 0], [10_000, 10**12], [20_000, 60_000]],
        [[0, 0], [20_000, 60_000], [10_000, 30_000]],
        [[10_000, 30_000]],
        [],
        {"0": 0},
        [[True, True]],
        [[0.5, 0.5], [10_000.5, 30_000.5], [20_000.5, 60_000.5]],
        # 字节偏移不严格递增 / 首点非 (0, 0)
        [[0, 0], [10_000, 0], [20_000, 60_000]],
        [[0, 3], [10_000, 30_003], [20_000, 60_003]],
        # 与 total_chars 不匹配的生产者序列（缺 20000 点）
        [[0, 0], [10_000, 30_000]],
    ],
)
def test_poisoned_index_rejected(tmp_path, monkeypatch, index):
    _load_poisoned(tmp_path, monkeypatch, lambda d: d.update(index=index))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(version=3.0),
        lambda d: d.update(version=True),
        lambda d: d.update(path="/etc/passwd"),
        lambda d: d.update(path=None),
        lambda d: d.update(size=str(d["size"])),
        lambda d: d.update(mtime="now"),
        lambda d: d.pop("encoding"),
        lambda d: d.pop("total_chars"),
        lambda d: d.pop("index"),
    ],
)
def test_poisoned_envelope_rejected(tmp_path, monkeypatch, mutate):
    _load_poisoned(tmp_path, monkeypatch, mutate)


def test_factory_rebuilds_and_rewrites_clean_cache(tmp_path, monkeypatch):
    p, cache_file, data = _seed_cache(tmp_path, monkeypatch)
    data["index"] = [[0, 0], [10_000, -1], [20_000, 60_000]]
    cache_file.write_text(json.dumps(data), encoding="utf-8")
    fresh = SegmentProviderFactory().create_file(str(p), small_file_threshold=100)
    assert fresh.get_segment(10_000, 5) == _TEXT[10_000:10_005]
    # 工厂回写的是重建后的干净索引，不再驻留毒化偏移
    rewritten = json.loads(cache_file.read_text(encoding="utf-8"))
    assert rewritten["index"][1][1] > 0


def test_save_fills_missing_total_and_encoding(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.backend.integration.file_segment_provider.user_indexes_dir",
        lambda: tmp_path / "indexes",
    )
    p = tmp_path / "big.txt"
    p.write_text(_TEXT, encoding="utf-8")
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    provider._build_index()  # 只建索引，总字数尚未物化
    assert provider._total_chars is None
    provider.save_index_cache()
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is True
    assert fresh._total_chars == len(_TEXT)


def test_save_refuses_poisoned_own_state(tmp_path, monkeypatch):
    p, cache_file, _data = _seed_cache(tmp_path, monkeypatch)
    before = cache_file.read_bytes()
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.load_index_cache() is True
    provider._index = [(0, 0), (10_000, -5), (20_000, 60_000)]
    provider.save_index_cache()
    assert cache_file.read_bytes() == before


def test_view_state_load_cleans_keys_and_caps(tmp_path):
    path = tmp_path / "view.json"
    expanded = {"k" * 100_000: True, "": True, "bad": "yes", "n": 1}
    expanded.update({f"a{i}": i % 2 == 0 for i in range(5_000)})
    path.write_text(json.dumps({"expanded": expanded}), encoding="utf-8")
    loaded = OpenLibraryViewStateStore(path).load_expanded()
    assert len(loaded) == 500
    assert max(len(k) for k in loaded) <= 4096
    assert "bad" not in loaded and "n" not in loaded
    # 封顶保最后写入的（与旧 save 截尾口径一致）
    assert "a4999" in loaded and "a0" not in loaded


def test_view_state_save_cleans_poison_and_self_heals(tmp_path):
    path = tmp_path / "view.json"
    path.write_text(
        json.dumps({"expanded": {"x" * 100_000: True, "keep": True}}),
        encoding="utf-8",
    )
    store = OpenLibraryViewStateStore(path)
    assert store.load_expanded() == {"keep": True}
    assert store.save_expanded({"keep": False, "y": [1, 2], "z": "yes"}) is True  # type: ignore[dict-item]
    on_disk = json.loads(path.read_text(encoding="utf-8"))["expanded"]
    assert on_disk == {"keep": False}
    assert OpenLibraryViewStateStore(path).load_expanded() == {"keep": False}


def test_view_state_non_dict_expanded_quarantined(tmp_path):
    path = tmp_path / "view.json"
    path.write_text(json.dumps({"expanded": [1, 2, 3]}), encoding="utf-8")
    assert OpenLibraryViewStateStore(path).load_expanded() == {}
    assert not path.exists()
    assert list(tmp_path.glob("view.json.corrupt-*"))


def test_clean_expanded_state_legal_unchanged():
    legal = {"a": True, "b": False}
    assert clean_expanded_state(legal) == legal
    assert clean_expanded_state(None) == {}
    assert clean_expanded_state([("a", True)]) == {}
