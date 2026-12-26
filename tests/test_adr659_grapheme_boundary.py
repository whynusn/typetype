"""ADR-659 收口：字素簇段界——切段吸附与簇级乱序。

ADR-657 的已知局限：大文本 Feistel 虚拟乱序按码点置换、文件
分段按码点切段，NFD 组合符仍被拆散（段首孤立组合符无法
输入）；且 NFC 后不可组合的序列（q + U+0301）、ZWJ emoji、
国旗、肤色修饰符在一切按码点切段/乱序处同样解体。本文件
锁死 ``utils.text_normalize`` 字素簇口径与五处切段/乱序面：
session 分片、session 片内乱序、TextSessionUseCase 取段、
全文乱序（小文本/Feistel/物化）、OTT 本地分段切片。
"""

import unicodedata

from src.backend.application.session_context import TypingSessionContext
from src.backend.application.usecases.text_session_usecase import (
    TextSessionUseCase,
)
from src.backend.integration.file_segment_provider import FileSegmentProvider
from src.backend.integration.in_memory_segment_provider import (
    InMemorySegmentProvider,
)
from src.backend.models.dto.text_session import TextHandle, TextKind
from src.backend.ott_sdk.federation import slice_local_segment
from src.backend.utils.text_normalize import (
    cluster_offsets,
    grapheme_clusters,
    has_cluster_forming,
    snap_boundary,
)

# 不可组合序列（NFC 后仍是 2 码点）+ ZWJ 家族 + 国旗串 + 肤色
Q_ACUTE = "q\u0301"
FAMILY = "👨‍👩‍👧‍👦"
FLAGS = "🇨🇳🇯🇵"
THUMB = "👍🏽"
MIXED = f"中文{Q_ACUTE}打字{FAMILY}练习{FLAGS}{THUMB}结束"


def _is_extender_start(text: str) -> bool:
    return bool(text) and unicodedata.combining(text[0]) != 0


# ── 字素簇口径 ────────────────────────────────────────────────


def test_clusters_keep_combining_and_zwj_together():
    assert grapheme_clusters(Q_ACUTE + "x") == [Q_ACUTE, "x"]
    assert grapheme_clusters(FAMILY + "!") == [FAMILY, "!"]
    assert grapheme_clusters(THUMB + "a") == [THUMB, "a"]
    assert grapheme_clusters("1️⃣2") == ["1️⃣", "2"]  # 键帽
    assert grapheme_clusters("किx") == ["कि", "x"]  # Mc 间距标记
    assert grapheme_clusters("각x") == ["각", "x"]  # 韩文字母
    assert grapheme_clusters("a\r\nb") == ["a", "\r\n", "b"]
    assert grapheme_clusters("") == []


def test_clusters_regional_indicators_whole_run():
    # 有意简化：区域指示符整串一簇（段界判定只需局部上下文）
    assert grapheme_clusters(FLAGS) == [FLAGS]
    assert grapheme_clusters(f"a{FLAGS}b") == ["a", FLAGS, "b"]


def test_clusters_plain_text_singletons_and_roundtrip():
    assert grapheme_clusters("中文 café") == list("中文 café")
    assert "".join(grapheme_clusters(MIXED)) == MIXED
    offsets = cluster_offsets(MIXED)
    rebuilt = [MIXED[offsets[i] : offsets[i + 1]] for i in range(len(offsets) - 1)]
    assert rebuilt == grapheme_clusters(MIXED)
    assert list(cluster_offsets("")) == [0]


def test_has_cluster_forming():
    assert not has_cluster_forming("中文打字 café 123")
    assert has_cluster_forming(Q_ACUTE)
    assert has_cluster_forming(FAMILY)
    assert has_cluster_forming(FLAGS)
    assert has_cluster_forming("가")
    assert has_cluster_forming("a\r\nb")


def test_snap_boundary_advances_to_cluster_end():
    text = f"ab{Q_ACUTE}cd"
    assert snap_boundary(text, 3, 10) == 4  # 切在基字/组合符之间
    assert snap_boundary(text, 2, 10) == 2  # 已是簇界
    assert snap_boundary(text, 0, 10) == 0
    assert snap_boundary(text, len(text), 10) == len(text)
    assert snap_boundary(text, 99, 10) == len(text)


def test_snap_boundary_cap_falls_back_to_raw_cut():
    zalgo = "a" + "\u0301" * 20 + "b"
    # 簇长超上限：返回原切分点（旧口径硬切），不吞掉整段
    assert snap_boundary(zalgo, 5, 3) == 5
    assert snap_boundary(zalgo, 5, 0) == 5


# ── session 分片与片内乱序 ────────────────────────────────────


def _slice_all(text: str, slice_size: int) -> list[str]:
    ctx = TypingSessionContext()
    total = ctx.setup_slice_mode(
        text,
        slice_size,
        1,
        key_stroke_min=0,
        speed_min=0,
        accuracy_min=0,
        pass_count_min=1,
        on_fail_action="none",
    )
    slices = []
    for i in range(1, total + 1):
        ctx._slice_index = i
        slices.append(ctx.get_current_slice_text())
    return slices


def test_slice_mode_partitions_without_splitting_clusters():
    for slice_size in (2, 3, 5, 7):
        slices = _slice_all(MIXED, slice_size)
        assert "".join(slices) == MIXED
        assert all(slices)  # 吸附上限保证恒非空
        for s in slices[1:]:
            assert not _is_extender_start(s)


def test_slice_mode_size_one_keeps_raw_codepoints():
    slices = _slice_all(Q_ACUTE + "ab", 1)
    assert slices == ["q", "\u0301", "a", "b"]


def test_shuffled_slice_text_keeps_clusters_intact():
    ctx = TypingSessionContext()
    ctx.current_slice_content = MIXED
    for _ in range(20):
        shuffled = ctx.get_shuffled_slice_text()
        assert sorted(grapheme_clusters(shuffled)) == sorted(grapheme_clusters(MIXED))


# ── TextSessionUseCase 取段 ───────────────────────────────────


class _Factory:
    def create_file(self, file_path, *, small_file_threshold=100_000):
        return FileSegmentProvider(file_path, small_file_threshold)

    def create_in_memory(self, text: str):
        return InMemorySegmentProvider(text)


def _make_usecase(provider, total: int, threshold: int = 1_000_000):
    handle = TextHandle(
        kind=TextKind.LOCAL_ARTICLE,
        identifier="t",
        title="t",
        char_count=total,
        version="1",
    )
    return TextSessionUseCase(
        provider, handle, threshold, segment_provider_factory=_Factory()
    )


def _segments(usecase: TextSessionUseCase, slice_size: int) -> list[str]:
    first = usecase.get_segment(1, slice_size)
    return [
        usecase.get_segment(i, slice_size).content for i in range(1, first.total + 1)
    ]


def test_get_segment_partitions_in_memory_text():
    text = MIXED * 3
    usecase = _make_usecase(InMemorySegmentProvider(text), len(text))
    for slice_size in (2, 4, 9):
        segments = _segments(usecase, slice_size)
        assert "".join(segments) == text
        assert all(segments)
        for s in segments[1:]:
            assert not _is_extender_start(s)


def test_get_segment_partitions_large_file_text(tmp_path):
    # 大文件路径（稀疏索引 seek 读窗口）与内存路径吸附口径一致
    text = (MIXED + "。") * 50
    path = tmp_path / "nfd.txt"
    path.write_text(text, encoding="utf-8")
    provider = FileSegmentProvider(path, small_file_threshold=0)
    usecase = _make_usecase(provider, provider.get_total_chars())
    segments = _segments(usecase, 7)
    assert "".join(segments) == text
    assert all(segments)


def test_get_segment_plain_text_unchanged():
    text = "中文打字练习文本"
    usecase = _make_usecase(InMemorySegmentProvider(text), len(text))
    assert _segments(usecase, 3) == ["中文打", "字练习", "文本"]


# ── 全文乱序 ──────────────────────────────────────────────────


def test_shuffle_full_keeps_clusters_intact():
    text = MIXED * 5
    usecase = _make_usecase(InMemorySegmentProvider(text), len(text))
    shuffled = usecase.shuffle_all_virtual(seed=42)
    content = shuffled.get_segment(1, len(text)).content
    assert sorted(content) == sorted(text)
    # 相邻国旗串乱序后可能并成一串（码点不变、仍可打），故国旗
    # 以子串计数断言，其余簇按多重集断言
    assert content.count(FLAGS) == 5
    assert sorted(grapheme_clusters(content.replace(FLAGS, ""))) == sorted(
        grapheme_clusters(text.replace(FLAGS, ""))
    )


def test_shuffle_feistel_clean_text_stays_virtual():
    text = "中文打字练习" * 100
    usecase = _make_usecase(InMemorySegmentProvider(text), len(text), threshold=10)
    shuffled = usecase.shuffle_all_virtual(seed=42)
    segments = _segments(shuffled, 50)
    assert sorted("".join(segments)) == sorted(text)
    # 虚拟置换：总字数口径不变
    assert shuffled.total_chars == len(text)


def test_shuffle_feistel_cluster_text_materializes():
    # 超阈值 + 含成簇字符：物化簇乱序，簇不解体且种子确定
    text = MIXED * 20
    usecase = _make_usecase(InMemorySegmentProvider(text), len(text), threshold=10)
    shuffled = usecase.shuffle_all_virtual(seed=7)
    content = shuffled.get_segment(1, len(text)).content
    assert sorted(content) == sorted(text)
    assert content.count(FLAGS) == 20
    assert content.count(FAMILY) == 20
    assert content.count(Q_ACUTE) == 20
    again = _make_usecase(
        InMemorySegmentProvider(text), len(text), threshold=10
    ).shuffle_all_virtual(seed=7)
    assert again.get_segment(1, len(text)).content == content


def test_shuffle_feistel_nfd_text_normalizes_and_keeps_clusters():
    nfd = unicodedata.normalize("NFD", "café résumé " * 30)
    usecase = _make_usecase(InMemorySegmentProvider(nfd), len(nfd), threshold=10)
    shuffled = usecase.shuffle_all_virtual(seed=3)
    content = shuffled.get_segment(1, len(nfd)).content
    assert unicodedata.is_normalized("NFC", content)
    assert sorted(content) == sorted(unicodedata.normalize("NFC", nfd))


def test_shuffle_feistel_without_factory_stays_codepoint():
    # 无工厂时物化无处安放：维持 Feistel 码点置换（优于不乱序）
    text = MIXED * 20
    handle = TextHandle(
        kind=TextKind.LOCAL_ARTICLE,
        identifier="t",
        title="t",
        char_count=len(text),
        version="1",
    )
    usecase = TextSessionUseCase(InMemorySegmentProvider(text), handle, 10)
    shuffled = usecase.shuffle_all_virtual(seed=7)
    assert shuffled is not usecase
    assert shuffled.total_chars == len(text)


def test_shuffle_feistel_over_materialize_cap_stays_virtual(monkeypatch):
    text = MIXED * 20
    monkeypatch.setattr(TextSessionUseCase, "_CLUSTER_MATERIALIZE_CAP", 10)
    usecase = _make_usecase(InMemorySegmentProvider(text), len(text), threshold=5)
    shuffled = usecase.shuffle_all_virtual(seed=7)
    assert shuffled.total_chars == len(text)
    segments = _segments(shuffled, 30)
    assert sorted("".join(segments)) == sorted(text)


# ── OTT 本地分段切片 ──────────────────────────────────────────


def test_slice_local_segment_with_snap_partitions():
    text = MIXED * 3
    segments = []
    index = 1
    while True:
        seg = slice_local_segment(
            text, "e1", "r1", index, 5, snap_boundary=snap_boundary
        )
        if seg is None:
            break
        # start_char/end_char/char_count 与实际切片如实一致
        assert text[seg["start_char"] : seg["end_char"]] == seg["content"]
        assert seg["char_count"] == len(seg["content"])
        segments.append(seg["content"])
        index += 1
    assert "".join(segments) == text
    for s in segments[1:]:
        assert not _is_extender_start(s)


def test_slice_local_segment_without_snap_unchanged():
    text = f"ab{Q_ACUTE}cd"
    seg = slice_local_segment(text, "e1", "r1", 2, 3)
    assert seg is not None
    assert seg["content"] == text[3:6]
    assert seg["start_char"] == 3
