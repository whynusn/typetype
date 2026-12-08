"""ADR-605：修复 file_segment_provider.py UTF-16/32 大文件取片崩溃与首块 BOM 索引偏移。

ADR-604 已知局限：`_read_segment_from_file` 对检测为 utf-16 的大文件做中途
seek 后用 `utf-16` 流解码器解码，流首无 BOM 即抛
`UnicodeError: UTF-16 stream does not start with BOM`；本轮复现确认
`get_segment(10500, 5)` 在旧代码上必崩（`get_segment(0, 5)` 因 seek(0)
从 BOM 起解而不崩）。修法：按文件首字节 BOM 定 endianness，用显式端序
变体（utf-16-le/be、utf-32-le/be）解码；byte_offset == 0 时手动跳过首 BOM，
否则首字符多一个 U+FEFF。

同轮另修一处同根问题：`_build_index` 首块索引点偏小 bom_len 字节——
首块解码文本的字节跨度自流首 BOM 之后起，旧公式按 byte_pos - pending_len
起算，utf-16 下索引点 (10000, 20000) 实为错值，正确值 20002（取片平移
1 字）；ADR-604 的 U1 断言锁的正是该错值，本轮随行为修正同步更新。
utf-32 同款（正确值 40004）。后续块的跨度起点不受流首 BOM 影响，公式不变。

用文要求：全部夹具取两版 charset_normalizer 均判为对应编码的自然文本；
UTF-16/32 夹具一律带 BOM（检测器对无 BOM 的显式端序文件报 utf_16_le/be，
走直通分支，另有单测锁定）。
"""

from __future__ import annotations

import json

from src.backend.integration.file_segment_provider import FileSegmentProvider
from src.backend.integration.segment_provider_factory import SegmentProviderFactory

_SENT = "这是中文句子，带数字123和English单词。"
_PARAS = [
    "春风又绿江南岸，明月何时照我还。江边的芦苇轻轻摇曳，远处传来汽笛声123。😀",
    "The quick brown fox jumps over the lazy dog 456, while 北京的胡同里飘着豆汁的香气。",
    "数据结构与算法是程序员的基本功，复杂度分析要分清最好、最坏和平均三种情况 789。🎉",
]


def _mixed_12k() -> str:
    return _SENT * 500  # 12000 字


def _big_mixed() -> str:
    return "".join(_PARAS[i % len(_PARAS)] for i in range(3000))  # 约 149000 字


def _expected_index(text: str, codec: str, bom_len: int) -> list[tuple[int, int]]:
    """除 (0, 0) 哨兵点外，索引点字节偏移 == BOM 长度 + 前缀显式端序编码长度。"""
    return [
        (c, bom_len + len(text[:c].encode(codec)))
        for c in range(10_000, len(text), 10_000)
    ]


# ------------------------------------------------------- L：UTF-16 LE + BOM
def test_utf16_le_segments_correct(tmp_path):
    """L1：UTF-16 LE 大文件——旧代码 get_segment(10500, 5) 必崩
    （UnicodeError: UTF-16 stream does not start with BOM）。

    索引点 (10000, 20002)：2 字节 BOM + 10000 字 × 2 字节；ADR-604 的 U1
    断言 (10000, 20000) 为错值（首块 BOM 偏移未补），本轮已纠正。
    """
    text = _mixed_12k()
    p = tmp_path / "u16le.txt"
    p.write_bytes(text.encode("utf-16"))
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider._detect_encoding() == "utf_16"
    assert provider.get_segment(0, 5) == text[:5]
    assert provider._index == [(0, 0), (10000, 20002)]
    assert provider.get_segment(10500, 5) == text[10500:10505]
    assert provider.get_segment(11995, 5) == text[11995:12000]
    assert provider.get_segment(9999, 3) == text[9999:10002]
    assert provider.get_segment(10000, 10) == text[10000:10010]


def test_utf16_le_large_index_exact_and_probes(tmp_path):
    """L2：约 149000 字自然混合大文本（含 astral 字符 😀🎉）——全部索引点
    精确，多点取片正确（含 64 KiB 原始块边界 32767/32768 字处与跨块取片）。"""
    text = _big_mixed()
    p = tmp_path / "u16big.txt"
    p.write_bytes(text.encode("utf-16"))
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(0, 1) == text[:1]  # 触发 _ensure_loaded 建索引
    assert provider._index[1:] == _expected_index(text, "utf-16-le", 2)
    for start, length in [
        (10000, 5),
        (32767, 9),
        (32768, 9),
        (65530, 20),
        (65536, 9),
        (100000, 100),
        (140000, 33),
        (len(text) - 10, 10),
    ]:
        assert provider.get_segment(start, length) == text[start : start + length]


# ------------------------------------------------------- B：UTF-16 BE + BOM
def test_utf16_be_with_bom_segments_correct(tmp_path):
    """B1：UTF-16 BE + BOM——BOM 定端序为 utf-16-be，索引点同样 (10000, 20002)，
    首段与中段取片正确。"""
    text = _mixed_12k()
    p = tmp_path / "u16be.txt"
    p.write_bytes(b"\xfe\xff" + text.encode("utf-16-be"))
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider._detect_encoding() == "utf_16"
    assert provider._midstream_codec() == ("utf-16-be", 2)
    assert provider.get_segment(0, 5) == text[:5]
    assert provider._index == [(0, 0), (10000, 20002)]
    assert provider.get_segment(10500, 5) == text[10500:10505]
    assert provider.get_segment(11995, 5) == text[11995:12000]


# ------------------------------------------- E：无 BOM 显式端序（直通分支）
def test_utf16_explicit_endian_no_bom_passthrough(tmp_path):
    """E1/E2：无 BOM 的 utf-16-be/le 文件——检测器报显式端序编码，
    解码器本就不依赖 BOM，直通原编码、bom_len 0，取片正确。"""
    text = _mixed_12k()
    for name, data, encoding in [
        ("u16be-nobom.txt", text.encode("utf-16-be"), "utf_16_be"),
        ("u16le-nobom.txt", text.encode("utf-16-le"), "utf_16_le"),
    ]:
        p = tmp_path / name
        p.write_bytes(data)
        provider = FileSegmentProvider(str(p), small_file_threshold=100)
        assert provider._detect_encoding() == encoding
        assert provider._midstream_codec() == (encoding, 0)
        assert provider.get_segment(0, 5) == text[:5]
        assert provider._index == [(0, 0), (10000, 20000)]
        assert provider.get_segment(10500, 5) == text[10500:10505]
        assert provider.get_segment(11995, 5) == text[11995:12000]


# ------------------------------------------------------- T：UTF-32 + BOM
def test_utf32_le_with_bom_segments_correct(tmp_path):
    """T1：UTF-32 LE + BOM——同款中途 seek 崩溃（utf-32 流解码器同样要求 BOM），
    索引点 (10000, 40004)：4 字节 BOM + 10000 字 × 4 字节。"""
    text = _mixed_12k()
    p = tmp_path / "u32le.txt"
    p.write_bytes(text.encode("utf-32"))
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider._detect_encoding() == "utf_32"
    assert provider._midstream_codec() == ("utf-32-le", 4)
    assert provider.get_segment(0, 5) == text[:5]
    assert provider._index == [(0, 0), (10000, 40004)]
    assert provider.get_segment(10500, 5) == text[10500:10505]
    assert provider.get_segment(11995, 5) == text[11995:12000]


def test_utf32_be_with_bom_segments_correct(tmp_path):
    """T2：UTF-32 BE + BOM——BOM 定端序为 utf-32-be，索引点同样 (10000, 40004)。"""
    text = _mixed_12k()
    p = tmp_path / "u32be.txt"
    p.write_bytes(b"\x00\x00\xfe\xff" + text.encode("utf-32-be"))
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider._detect_encoding() == "utf_32"
    assert provider._midstream_codec() == ("utf-32-be", 4)
    assert provider.get_segment(0, 5) == text[:5]
    assert provider._index == [(0, 0), (10000, 40004)]
    assert provider.get_segment(10500, 5) == text[10500:10505]


# ------------------------------------------------------- C：_midstream_codec
def test_midstream_codec_variants(tmp_path):
    """C1：_midstream_codec 按 BOM 定端序；非 BOM 编码返回原编码与 0。"""
    text = _mixed_12k()
    cases = [
        ("le16.txt", text.encode("utf-16"), ("utf-16-le", 2)),
        ("be16.txt", b"\xfe\xff" + text.encode("utf-16-be"), ("utf-16-be", 2)),
        ("le32.txt", text.encode("utf-32"), ("utf-32-le", 4)),
        ("be32.txt", b"\x00\x00\xfe\xff" + text.encode("utf-32-be"), ("utf-32-be", 4)),
        ("u8.txt", text.encode("utf-8"), ("utf_8", 0)),
    ]
    for name, data, expected in cases:
        p = tmp_path / name
        p.write_bytes(data)
        provider = FileSegmentProvider(str(p), small_file_threshold=100)
        assert provider._midstream_codec() == expected, name


def test_midstream_codec_no_bom_falls_back_to_little_endian(tmp_path, monkeypatch):
    """C2：检测为裸 utf-16 但文件无 BOM（防御分支）——默认小端、bom_len 0。

    实际检测器对无 BOM 文件报显式端序编码；裸 utf-16 无 BOM 的文件在
    _count_chars 一侧就会因流解码器要求 BOM 而失败，到不了取片侧——
    此处只锁 _midstream_codec 本身的回退值（不走 get_segment）。"""
    text = _mixed_12k()
    p = tmp_path / "nobom.txt"
    p.write_bytes(text.encode("utf-16-le"))
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    monkeypatch.setattr(provider, "_detect_encoding", lambda: "utf-16")
    assert provider._midstream_codec() == ("utf-16-le", 0)


# ------------------------------------------------------- V：索引缓存升版 v3
def _seed_cache_v3(tmp_path, monkeypatch, text: str):
    """在 tmp 索引目录为 UTF-16 文件种一份 v3 缓存，返回 (文件, 缓存文件)。"""
    monkeypatch.setattr(
        "src.backend.integration.file_segment_provider.user_indexes_dir",
        lambda: tmp_path / "indexes",
    )
    p = tmp_path / "u16.txt"
    p.write_bytes(text.encode("utf-16"))
    seed = FileSegmentProvider(str(p), small_file_threshold=100)
    assert seed.get_segment(0, 5) == text[:5]
    seed.save_index_cache()
    cache_files = list((tmp_path / "indexes").glob("*.json"))
    assert len(cache_files) == 1
    data = json.loads(cache_files[0].read_text(encoding="utf-8"))
    assert data["version"] == 3
    assert data["index"] == [[0, 0], [10000, 20002]]
    return p, cache_files[0]


def test_load_index_cache_rejects_version_2(tmp_path, monkeypatch):
    """V1：v2 缓存拒载——v2 存的首块 BOM 文件索引点偏小 2 字节
    （(10000, 20000) 错值），载入会静默取错片；拒载后索引不恢复。"""
    _, cache_file = _seed_cache_v3(tmp_path, monkeypatch, _mixed_12k())
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    data["version"] = 2
    data["index"] = [[0, 0], [10000, 20000]]
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    fresh = FileSegmentProvider(str(tmp_path / "u16.txt"), small_file_threshold=100)
    assert fresh.load_index_cache() is False
    assert fresh._index == []


def test_factory_with_version_2_cache_rebuilds_exact_index(tmp_path, monkeypatch):
    """V2：工厂遇 v2 缓存——拒载后现场重建精确索引，取片正确。"""
    text = _mixed_12k()
    p, cache_file = _seed_cache_v3(tmp_path, monkeypatch, text)
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    data["version"] = 2
    data["index"] = [[0, 0], [10000, 20000]]
    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    fresh = SegmentProviderFactory().create_file(str(p), small_file_threshold=100)
    assert fresh.get_segment(10500, 5) == text[10500:10505]
    assert fresh.get_segment(11995, 5) == text[11995:12000]
    assert fresh._index == [(0, 0), (10000, 20002)]
