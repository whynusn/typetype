"""ADR-604：修复 file_segment_provider.py 混合宽度索引估计漂移。

ADR-603 已知局限：_build_index 按块内均匀密度估算间隔点字节偏移，
混合宽度文本下估计值与真实值有偏差——索引点之后取片内容平移，
极端时尾部近千字不可达。本轮把估计式换成精确换算：块内前缀重编码
的字节长度（逐字编码长度求和的等价实现，C 层批量编码）+ 跨块未完成
字符的待决字节修正（getstate）+ 流首 BOM 扣除；索引缓存加 version=2，
旧格式缓存一律拒载重建。生产代码改动只在 file_segment_provider.py；
QML 一字未动。

用文要求：全部夹具取两版 charset_normalizer（3.4.7 / 3.5.2）均判为
UTF-8 的自然文本；高度均匀的合成文本（如 "a"*10000 + "测"*2000）
在 3.5.2 下会被误判为 cp869（ADR-603 B3 教训），不用。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.backend.integration.file_segment_provider import FileSegmentProvider
from src.backend.integration.segment_provider_factory import SegmentProviderFactory

_SENT = "这是中文句子，带数字123和English单词。"
_EN = "The quick brown fox jumps over the lazy dog near the river bank. "
_PARAS = [
    "春风又绿江南岸，明月何时照我还。江边的芦苇轻轻摇曳，远处传来汽笛声123。",
    "The quick brown fox jumps over the lazy dog 456, while 北京的胡同里飘着豆汁的香气。",
    "数据结构与算法是程序员的基本功，复杂度分析要分清最好、最坏和平均三种情况 789。",
    "雨后初晴，山色空蒙，湖面泛起一层薄雾；远山如黛，近水含烟，好一幅水墨画卷。",
    "To be or not to be, that is the question — 哈姆雷特的独白跨越四百年依然发人深省。",
]


def _write(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def _mixed_12k() -> str:
    return _SENT * 500  # 12000 字，26000 字节


def _two_region() -> tuple[str, int]:
    """ASCII 英文区 + 中文区：间隔点 10000 落在 ASCII 区，尾部在中文区。"""
    text = _EN * 160 + _SENT * 84
    return text, len(_EN * 160)


def _big_mixed() -> str:
    return "".join(_PARAS[i % len(_PARAS)] for i in range(3000))  # 约 147600 字


def _seed_cache_v2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, FileSegmentProvider, Path]:
    monkeypatch.setattr(
        "src.backend.integration.file_segment_provider.user_indexes_dir",
        lambda: tmp_path / "indexes",
    )
    p = tmp_path / "big.txt"
    p.write_text("测" * 250, encoding="utf-8")
    seed = FileSegmentProvider(str(p), small_file_threshold=100)
    assert seed.get_segment(0, 250) == "测" * 250
    seed.save_index_cache()
    cache_files = list((tmp_path / "indexes").glob("*.json"))
    assert len(cache_files) == 1
    return p, seed, cache_files[0]


# ------------------------------------------------------- M：混合宽度精确取片
def test_mixed_width_index_point_is_exact(tmp_path):
    """M1：ADR-603 B3 语料——索引点由估计 21666 纠为精确 21670。

    21670 = len(text[:10000].encode("utf-8"))；ADR-603 正文写的“真实
    21674”系笔误，本轮以实测为准。索引点之后取片不再平移。
    """
    text = _mixed_12k()
    assert len(text[:10000].encode("utf-8")) == 21670
    p = _write(tmp_path, "mix.txt", text)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(0, 5) == text[:5]
    assert provider._index == [(0, 0), (10000, 21670)]
    assert provider.get_segment(10500, 5) == text[10500:10505]
    assert provider.get_segment(11995, 5) == text[11995:12000]


def test_two_region_tail_is_reachable(tmp_path):
    """M2：双区文本——旧估计 11894 使尾部不可达（get_segment(11995,5) == ""）。

    间隔点 10000 落在 ASCII 区，真实字节偏移即 10000；修复后尾部可达。
    """
    text, ascii_len = _two_region()
    p = _write(tmp_path, "two.txt", text)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(0, 5) == text[:5]
    assert provider._index == [(0, 0), (10000, 10000)]
    assert provider.get_segment(10500, 5) == text[10500:10505]
    assert provider.get_segment(11000, 5) == text[11000:11005]
    assert provider.get_segment(ascii_len, 5) == text[ascii_len : ascii_len + 5]
    assert provider.get_segment(len(text) - 5, 5) == text[-5:]


def test_large_mixed_index_points_exact_and_probes(tmp_path):
    """M3：约 147600 字自然混合大文本——全部索引点精确，多点取片正确。

    语料跨 5 个 64 KiB 原始块，CJK 字符恒跨块边界（待决字节修正的覆盖面）；
    逐点断言字节偏移 == len(text[:c].encode("utf-8"))。
    """
    text = _big_mixed()
    p = _write(tmp_path, "big.txt", text)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(0, 1) == text[:1]  # 触发 _ensure_loaded 建索引
    assert [c for c, _ in provider._index] == list(range(0, len(text), 10_000))
    assert all(b == len(text[:c].encode("utf-8")) for c, b in provider._index)
    for start, length in [
        (10000, 5),
        (10001, 5),
        (20000, 7),
        (65530, 20),
        (65536, 9),
        (100000, 100),
        (131072, 9),
        (140000, 33),
        (147590, 10),
    ]:
        assert provider.get_segment(start, length) == text[start : start + length]


def test_ascii_index_unchanged(tmp_path):
    """M4：回归——纯 ASCII 下精确换算与旧估计一致，索引点 == 字符偏移。"""
    text = "".join(chr(ord("a") + (i % 26)) for i in range(150_000))
    p = _write(tmp_path, "a150k.txt", text)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(0, 1) == text[:1]
    assert [c for c, _ in provider._index] == list(range(0, 150_001, 10_000))
    assert [b for _, b in provider._index] == list(range(0, 150_001, 10_000))
    assert provider.get_segment(65530, 20) == text[65530:65550]


def test_utf16_index_points_exact(tmp_path):
    """U1：UTF-16 文件——建索引精确（含 BOM 扣除；不走取片）。

    检测器判为 utf_16；_read_segment_from_file 另有中途 seek 的 BOM 崩溃
    （既有局限，见 ADR），本轮只锁建索引一侧：(10000, 20002)。
    ADR-605 纠正：ADR-604 本轮初版断言 (10000, 20000) 为错值——首块解码
    文本的字节跨度自流首 BOM（2 字节）之后起，旧公式漏补该偏移；
    正确值 = 2（BOM）+ 10000 字 × 2 字节 = 20002。
    """
    text = _SENT * 500
    p = tmp_path / "u16.txt"
    p.write_bytes(text.encode("utf-16"))
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider._detect_encoding() == "utf_16"
    provider._ensure_loaded()
    assert provider._index == [(0, 0), (10000, 20002)]


# ------------------------------------------------------------ V：索引缓存版本
def test_save_index_cache_writes_version_3(tmp_path, monkeypatch):
    """V1：新缓存带 version=3（ADR-605 升版：v2 存的首块 BOM 文件索引点
    偏小 bom_len 字节，见 ADR-605；旧版一律拒载重建）。"""
    _, _, cache_file = _seed_cache_v2(tmp_path, monkeypatch)
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    assert data["version"] == 3


def test_load_index_cache_rejects_legacy_format(tmp_path, monkeypatch):
    """V2：无 version 键的旧格式缓存拒载，索引不恢复。"""
    p, seed, cache_file = _seed_cache_v2(tmp_path, monkeypatch)
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    data.pop("version")
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is False
    assert fresh._index == []


def test_load_index_cache_rejects_version_mismatch(tmp_path, monkeypatch):
    """V3：version != 2 拒载。"""
    p, seed, cache_file = _seed_cache_v2(tmp_path, monkeypatch)
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    data["version"] = 1
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is False
    assert fresh._index == []


def test_load_index_cache_rejects_non_dict_json(tmp_path, monkeypatch):
    """V4：合法 JSON 但非 dict（如列表）拒载且不抛异常。"""
    p, seed, cache_file = _seed_cache_v2(tmp_path, monkeypatch)
    cache_file.write_text("[1, 2, 3]", encoding="utf-8")
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is False
    assert fresh._index == []


def test_factory_with_legacy_cache_builds_exact_index(tmp_path, monkeypatch):
    """V5：工厂遇旧缓存——拒载后现场重建精确索引，取片正确。"""
    monkeypatch.setattr(
        "src.backend.integration.file_segment_provider.user_indexes_dir",
        lambda: tmp_path / "indexes",
    )
    text = _mixed_12k()
    p = _write(tmp_path, "mix.txt", text)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    provider.get_segment(0, 1)
    provider.save_index_cache()
    cache_file = next((tmp_path / "indexes").glob("*.json"))
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    data.pop("version")
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    fresh = SegmentProviderFactory().create_file(str(p), small_file_threshold=100)
    assert fresh.get_segment(10500, 5) == text[10500:10505]
    assert fresh.get_segment(11995, 5) == text[11995:12000]
