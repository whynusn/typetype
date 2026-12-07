"""ADR-603：file_segment_provider.py 剩余单点盲区目标测试收口。

缺口来源：ADR-602 轮全量覆盖报告（src/backend/integration/
file_segment_provider.py 139 句 / 18 缺失 / 10 未走完弧，83%）——
定向覆盖跑（test_adr484 + test_adr489 + test_adr556 + test_ott_client +
test_ott_text_provider_segments/entries）复现完全一致：
42, 46, 99-106, 113, 117->119, 132, 135-136, 138-139, 158, 180-181, 184。

分类结论（本轮实测）：全部可测，无平台/网络残留。
- 42 get_segment 守卫、46 小文件越界：纯逻辑，直接断言。
- 99-106 _build_index 跨间隔：需 >= 10000 字符的大文件（阈值调小），
  ASCII 下字节偏移可精确断言；混合宽度内容锁定估计式当前输出
  （12000 字自然混合文本：估计 21666，真实 21674；估计漂移导致
  索引点之后取片内容平移，见 ADR 已知局限，另立修复轮次）。
- 113 _read_segment_from_file 空索引早退：公开路径到不了（_ensure_loaded
  总建出非空索引），直接调私有方法。
- 117->119 idx >= 0 弧：1 元组键 (start,) 在二分查找里恒排在同字符偏移
  的 2 元组索引点之前，start 恰在索引点上时 idx 恒为 -1（走钳制）；
  只有 start 严格大于某索引点才走本弧——25k 文件取 start=15000。
- 132 读到 EOF、135-136 整块跳过：start 取到/越过 total 时触发（剩余
  块短于剩余跳过量，下一读即 EOF）；138-139 部分跳过：start 在索引点
  之后、块内。
- 158 save 空索引早退、180-181 load 损坏 JSON、184 load 尺寸/时间
  不符：tmp_path + monkeypatch user_indexes_dir 驱动。
- 141 remaining_take 递减、137 部分跳过守卫：150k 文件多块带跳过
  读取锁定。

生产代码与 QML 一字未动。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.backend.integration.file_segment_provider import FileSegmentProvider


def _cycling_text(n: int) -> str:
    """可任意偏移校验的 ASCII 文本：位置 i 的字符由 i 决定。"""
    return "".join(chr(ord("a") + (i % 26)) for i in range(n))


def _write(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def _large(tmp_path: Path, name: str, n: int = 25_000) -> tuple[Path, str]:
    text = _cycling_text(n)
    return _write(tmp_path, name, text), text


def _seed_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, FileSegmentProvider, Path]:
    """在隔离索引目录里留一份有效缓存；返回（源文件，种子 provider，缓存文件）。"""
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


# ---------------------------------------------------------------- G：get_segment 守卫
def test_get_segment_negative_start_returns_empty(tmp_path):
    p = _write(tmp_path, "s.txt", "你好世界")
    provider = FileSegmentProvider(str(p))
    assert provider.get_segment(-1, 5) == ""


def test_get_segment_nonpositive_length_returns_empty(tmp_path):
    p = _write(tmp_path, "s.txt", "你好世界")
    provider = FileSegmentProvider(str(p))
    assert provider.get_segment(0, 0) == ""
    assert provider.get_segment(0, -3) == ""


def test_get_segment_start_at_or_beyond_small_file_end_returns_empty(tmp_path):
    p = _write(tmp_path, "s.txt", "你好世界")
    provider = FileSegmentProvider(str(p))
    assert provider.get_total_chars() == 4
    assert provider.get_segment(4, 5) == ""
    assert provider.get_segment(99, 5) == ""


def test_get_segment_small_file_truncates_at_end(tmp_path):
    """对照：守卫的假路（正常取片）——start 在文件内、length 越界只截断。"""
    p = _write(tmp_path, "s.txt", "你好世界")
    provider = FileSegmentProvider(str(p))
    assert provider.get_segment(2, 100) == "世界"


# ------------------------------------------------------- B：_build_index 跨间隔
def test_build_index_records_interval_points_single_chunk(tmp_path):
    p, text = _large(tmp_path, "a25k.txt", 25_000)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(0, 5) == text[:5]
    # ASCII 下估计式精确：单块内一次跨越两个间隔，各点字节偏移 == 字符偏移。
    assert provider._index == [(0, 0), (10000, 10000), (20000, 20000)]
    assert provider.get_segment(10000, 5) == text[10000:10005]


def test_build_index_records_interval_points_across_chunks(tmp_path):
    p, text = _large(tmp_path, "a150k.txt", 150_000)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_total_chars() == 150_000
    assert provider.get_segment(0, 1) == text[:1]  # 触发 _ensure_loaded 建索引
    assert [c for c, _ in provider._index] == list(range(0, 150_001, 10_000))
    assert [b for _, b in provider._index] == list(range(0, 150_001, 10_000))
    # 跨 64 KiB 原始块边界取片。
    assert provider.get_segment(65530, 20) == text[65530:65550]
    assert provider.get_segment(149999, 1) == text[149999:]


def test_build_index_mixed_width_records_interval_point(tmp_path):
    # 自然混合文本：两 venv 下 charset_normalizer 均判为 UTF-8（“a”*10000 +
    # “测”*2000 的合成文本在新版检测器下会被误判为 cp869，见 ADR 已知局限）。
    # ADR-604 起索引点字节偏移精确换算：12000 字/26000 字节，10000 字处
    # 真实字节偏移 21670（= len(text[:10000].encode("utf-8"))；ADR-603
    # 正文误写的 21674 已由 ADR-604 纠正），索引点之后取片内容精确。
    sent = "这是中文句子，带数字123和English单词。"
    text = sent * 500  # 12000 字
    p = _write(tmp_path, "mix.txt", text)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(0, 5) == text[:5]
    assert provider._index == [(0, 0), (10000, 21670)]
    # start 恰在索引点上时二分用 1 元组键取到前一点，从文件头跳过，
    # 内容正确；严格大于索引点的 start 亦精确（ADR-604 修复估计漂移）。
    assert provider.get_segment(10000, 5) == text[10000:10005]


# ------------------------------------------- R：_read_segment_from_file 各路
def test_read_segment_from_file_empty_index_returns_empty(tmp_path):
    p = _write(tmp_path, "s.txt", "你好世界")
    provider = FileSegmentProvider(str(p))
    assert provider._read_segment_from_file(0, 10) == ""


def test_read_segment_from_file_skips_to_index_point(tmp_path):
    """117->119 弧（idx >= 0）+ 138-139 部分跳过：start 严格大于索引点。"""
    p, text = _large(tmp_path, "a25k.txt", 25_000)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(15000, 10) == text[15000:15010]


def test_read_segment_from_file_stops_at_eof(tmp_path):
    """132：剩余不足一读时读到 EOF 即停，只返回尾部。"""
    p, text = _large(tmp_path, "a25k.txt", 25_000)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(24990, 100) == text[24990:]


def test_read_segment_from_file_start_at_or_beyond_total_returns_empty(tmp_path):
    """135-136 整块跳过 + 132：跳过量耗尽末块，下一读即 EOF。"""
    p, text = _large(tmp_path, "a25k.txt", 25_000)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_total_chars() == 25_000
    assert provider.get_segment(25000, 10) == ""
    assert provider.get_segment(30000, 10) == ""


def test_read_segment_from_file_multi_chunk_with_skip(tmp_path):
    """137/140/141：带跳过的多块读取——首块部分跳过后继续取后续块。

    取 70000 字（非 10000 字）：首块跳过后只给 60536 字，remaining_take
    仍大于 0，须再读一整块才取满——第二块开头若 remaining_skip 未清零
    会多跳一字（P22 的抓获点）；remaining_take 不递减则会多取一整块。
    """
    p, text = _large(tmp_path, "a150k.txt", 150_000)
    provider = FileSegmentProvider(str(p), small_file_threshold=100)
    assert provider.get_segment(75000, 70000) == text[75000:145000]


# ------------------------------------------------------------ C：索引缓存
def test_save_index_cache_empty_index_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.backend.integration.file_segment_provider.user_indexes_dir",
        lambda: tmp_path / "indexes",
    )
    p = _write(tmp_path, "s.txt", "你好世界")
    provider = FileSegmentProvider(str(p))
    provider.save_index_cache()
    assert not (tmp_path / "indexes").exists()


def test_load_index_cache_corrupt_json_returns_false(tmp_path, monkeypatch):
    p, seed, cache_file = _seed_cache(tmp_path, monkeypatch)
    cache_file.write_text("not json{{{", encoding="utf-8")
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is False
    assert fresh._index == []


def test_load_index_cache_size_mtime_mismatch_returns_false(tmp_path, monkeypatch):
    p, seed, cache_file = _seed_cache(tmp_path, monkeypatch)
    # 缓存文件名由（路径, 尺寸, mtime）哈希：只改源文件会换一个缓存路径、
    # 命中“不存在”早退而非尺寸比对。把旧缓存搬到新哈希路径上，才走到
    # 183-184 的尺寸/mtime 不符分支。
    p.write_text("测" * 251, encoding="utf-8")
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    new_cache_path = fresh._index_path()
    assert new_cache_path != cache_file
    new_cache_path.write_bytes(cache_file.read_bytes())
    assert fresh.load_index_cache() is False
    assert fresh._index == []


def test_load_index_cache_round_trip_restores_state(tmp_path, monkeypatch):
    """对照：有效缓存可载入，索引/编码/总字符数与取片均恢复。"""
    p, seed, cache_file = _seed_cache(tmp_path, monkeypatch)
    fresh = FileSegmentProvider(str(p), small_file_threshold=100)
    assert fresh.load_index_cache() is True
    assert fresh._index == seed._index
    assert fresh._encoding == seed._encoding
    assert fresh._total_chars == 250
    assert fresh.get_segment(0, 3) == "测" * 3
