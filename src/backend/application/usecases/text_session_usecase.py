from __future__ import annotations

import hashlib
import random
from array import array
from typing import TYPE_CHECKING

from ...models.dto.text_session import SegmentResult, TextHandle
from ...ports.text_segment_provider import TextSegmentProvider
from ...utils.safe_numbers import MAX_QT_INT, clamp_count, clamp_integral
from ...utils.slice_snapshot import sanitize_shuffle_seed
from ...utils.text_normalize import (
    cluster_offsets,
    has_cluster_forming,
    normalize_text,
    shuffle_text_clusters,
    snap_boundary,
)

if TYPE_CHECKING:
    from ...ports.segment_provider_factory import SegmentProviderFactory


class _FeistelPermutation:
    """基于平衡 Feistel 网络的可逆伪随机排列。

    对 [0, range) 内的整数建立双射映射，只需 O(1) 内存。
    使用平衡 Feistel（等宽左右半部分）+ cycle walking 确保输出在 [0, range) 内。
    F 函数使用 SHA-256 混淆，保证 cycle walking 快速收敛（期望 2 轮以内）。
    """

    _ROUNDS = 8

    def __init__(self, range_: int, seed: int) -> None:
        self._range = range_
        total_bits = max(2, (range_ - 1).bit_length() + 1)
        if total_bits % 2:
            total_bits += 1
        self._half_bits = total_bits // 2
        self._half_mask = (1 << self._half_bits) - 1
        self._round_keys = self._derive_round_keys(seed)

    @staticmethod
    def _derive_round_keys(seed: int) -> list[int]:
        keys = []
        current = seed
        for _ in range(_FeistelPermutation._ROUNDS):
            h = hashlib.sha256(current.to_bytes(32, "big"))
            current = int.from_bytes(h.digest(), "big")
            keys.append(current)
        return keys

    def _F(self, value: int, round_key: int) -> int:
        data = (value ^ round_key).to_bytes(32, "big")
        h = hashlib.sha256(data).digest()
        return int.from_bytes(h[:8], "big") & self._half_mask

    def _feistel(self, value: int) -> int:
        left = value >> self._half_bits
        right = value & self._half_mask
        for rk in self._round_keys:
            left, right = right, (left ^ self._F(right, rk)) & self._half_mask
        return (left << self._half_bits) | right

    def encode(self, index: int) -> int:
        if self._range <= 1:
            return index
        result = self._feistel(index)
        while result >= self._range:
            result = self._feistel(result)
        return result


class _ShuffledSegmentProvider:
    """通过虚拟 permutation 从原始 provider 逐字符构造乱序段。"""

    def __init__(
        self, original: TextSegmentProvider, perm: _FeistelPermutation
    ) -> None:
        self._original = original
        self._perm = perm

    def get_segment(self, start: int, length: int) -> str:
        if start < 0 or length <= 0:
            return ""
        total = self._original.get_total_chars()
        if start >= total:
            return ""
        actual_length = min(length, total - start)
        indices = [self._perm.encode(start + i) for i in range(actual_length)]
        sorted_pairs = sorted(enumerate(indices), key=lambda p: p[1])
        result = [""] * actual_length
        for dest_idx, orig_idx in sorted_pairs:
            result[dest_idx] = self._original.get_segment(orig_idx, 1)
        return "".join(result)

    def get_total_chars(self) -> int:
        return self._original.get_total_chars()


class TextSessionUseCase:
    """统一载文会话业务编排。

    所有来源共享同一套逻辑：分片、导航、乱序、进度。
    差异仅在于 provider 的数据获取方式。
    """

    def __init__(
        self,
        provider: TextSegmentProvider,
        handle: TextHandle,
        full_shuffle_threshold: int = 1_000_000,
        segment_provider_factory: "SegmentProviderFactory | None" = None,
    ) -> None:
        # NOTE: full_shuffle_threshold 的默认值由 RuntimeConfig.text_session.full_shuffle_threshold
        # 覆盖，text_adapter.startFileTextSession 显式传入。此处默认值仅作 fallback。
        # segment_provider_factory 由 container.py 装配注入（use case 只依赖 Port 协议）；
        # None 时 _shuffle_full 无法新建内存 provider，返回未乱序的自身（ADR-484：
        # 懒加载默认实现兜底已删除，直接构造不再自动获得默认实现；生产装配恒注入）。
        self._provider = provider
        self._handle = handle
        # ADR-719：provider 回包计数钳界，阈值只认整数。
        self._total_chars = clamp_count(provider.get_total_chars())
        self._full_shuffle_threshold = clamp_integral(
            full_shuffle_threshold, 0, MAX_QT_INT, 1_000_000
        )
        self._segment_provider_factory = segment_provider_factory

    @property
    def handle(self) -> TextHandle:
        return self._handle

    @property
    def total_chars(self) -> int:
        return self._total_chars

    def get_segment(self, index: int, slice_size: int) -> SegmentResult:
        """按 1-based 段索引取段内容。

        ADR-659：段界向后吸附到字素簇界（上限 ``slice_size - 1``），
        组合符/ZWJ 序列不被切散到两段；吸附函数只看边界附近窗口，
        段 k 终点与段 k+1 起点恒一致，各段恰好拼回全文且恒非空。
        无成簇字符的文本吸附恒为恒等，行为与旧口径一致。
        """
        # ADR-719：段号/片大小只认整数钳 Qt 界，毒化不裸崩/不除零。
        slice_size = clamp_integral(slice_size, 1, MAX_QT_INT, 100)
        index = clamp_integral(index, 1, MAX_QT_INT, 1)
        total = max(1, (self._total_chars + slice_size - 1) // slice_size)
        clamped = max(1, min(index, total))
        start = (clamped - 1) * slice_size
        end = min(start + slice_size, self._total_chars)
        cap = slice_size - 1
        if cap <= 0 or start >= end:
            content = self._provider.get_segment(start, end - start)
            return SegmentResult(
                content=content if isinstance(content, str) else "",
                index=clamped,
                total=total,
            )
        # 一次窗口读覆盖吸附所需的左右邻字：[start-1, end+cap]
        win_start = max(0, start - 1)
        win_end = min(self._total_chars, end + cap + 1)
        window = self._provider.get_segment(win_start, win_end - win_start)
        if not isinstance(window, str):
            window = ""
        snapped_start = (
            snap_boundary(window, start - win_start, cap) + win_start
            if start > 0
            else 0
        )
        snapped_end = (
            snap_boundary(window, end - win_start, cap) + win_start
            if end < self._total_chars
            else self._total_chars
        )
        content = window[snapped_start - win_start : snapped_end - win_start]
        return SegmentResult(content=content, index=clamped, total=total)

    def shuffle_all_virtual(self, seed: int) -> "TextSessionUseCase":
        """全文虚拟乱序：小文本全量 shuffle，大文本用 Feistel permutation。

        返回新的 TextSessionUseCase，后续分片操作在乱序后的序列上进行。
        """
        # ADR-719：seed 只认生成口径（sanitize_shuffle_seed），
        # 毒化 seed 不在 Feistel to_bytes / Random 处裸崩，回退 0
        # 仍完成乱序（与无保存 seed 重新生成同为可用会话）。
        seed = sanitize_shuffle_seed(seed) or 0
        if self._total_chars <= 0:
            return self

        if self._total_chars <= self._full_shuffle_threshold:
            return self._shuffle_full(seed)

        return self._shuffle_feistel(seed)

    def _shuffle_full(self, seed: int) -> "TextSessionUseCase":
        """小文本：全量读入内存 shuffle，创建新的 InMemory provider。"""
        factory = self._segment_provider_factory
        if factory is None:
            # 无工厂时无法新建内存 provider：返回未乱序的自身，会话本身仍可用
            # （生产装配恒注入，此分支只出现在直接构造时）。
            return self
        # ADR-657/659/689：NFC + 簇级乱序单点，不可组合的
        # 组合符/ZWJ 序列不被拆散到不同位置
        text = self._provider.get_segment(0, self._total_chars)
        shuffled = shuffle_text_clusters(text, random.Random(seed))
        return self._spawn(factory.create_in_memory(shuffled), len(shuffled))

    # ADR-659：含成簇字符的大文本物化簇乱序的上限（码点数）。
    # offsets/order 双 array('i') 各 4 字节/簇，8M 簇约 64MB 瞬态；
    # 超限的巨型 NFD 文件仍走 Feistel 码点置换（已知局限）。
    _CLUSTER_MATERIALIZE_CAP = 8_388_608

    def _shuffle_feistel(self, seed: int) -> "TextSessionUseCase":
        """大文本：用 Feistel permutation 做虚拟乱序。

        ADR-659：Feistel 按码点置换，含组合符/ZWJ 等成簇字符时
        会把簇拆散。先分块扫描：无成簇字符（中文等常态）Feistel
        即簇安全；有成簇字符且未超物化上限时改走簇级物化乱序；
        无工厂或超限时维持 Feistel（无工厂时物化无处安放，
        码点乱序优于不乱序）。
        """
        factory = self._segment_provider_factory
        if (
            factory is not None
            and self._total_chars <= self._CLUSTER_MATERIALIZE_CAP
            and self._has_cluster_forming()
        ):
            return self._shuffle_materialized(seed)
        perm = _FeistelPermutation(self._total_chars, seed)
        new_provider = _ShuffledSegmentProvider(self._provider, perm)
        return self._spawn(new_provider, self._total_chars)

    def _has_cluster_forming(self) -> bool:
        """分块扫描全文是否含成簇字符（逐字判定，分块界无关）。"""
        pos = 0
        while pos < self._total_chars:
            chunk = self._provider.get_segment(pos, 65_536)
            if not chunk:
                break
            if has_cluster_forming(chunk):
                return True
            pos += len(chunk)
        return False

    def _shuffle_materialized(self, seed: int) -> "TextSessionUseCase":
        """大文本簇级乱序：偏移数组 + 索引置换，避免簇字符串列表膨胀。"""
        factory = self._segment_provider_factory
        assert factory is not None  # 调用方已保证
        text = normalize_text(self._provider.get_segment(0, self._total_chars))
        offsets = cluster_offsets(text)
        order = array("i", range(len(offsets) - 1))
        random.Random(seed).shuffle(order)
        shuffled = "".join(text[offsets[i] : offsets[i + 1]] for i in order)
        return self._spawn(factory.create_in_memory(shuffled), len(shuffled))

    def _spawn(
        self, provider: TextSegmentProvider, char_count: int
    ) -> "TextSessionUseCase":
        new_handle = TextHandle(
            kind=self._handle.kind,
            identifier=self._handle.identifier,
            title=self._handle.title,
            char_count=char_count,
            version=self._handle.version,
            source_key=self._handle.source_key,
            server_text_id=self._handle.server_text_id,
        )
        return TextSessionUseCase(
            provider,
            new_handle,
            self._full_shuffle_threshold,
            segment_provider_factory=self._segment_provider_factory,
        )
