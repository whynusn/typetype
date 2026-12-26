"""TextSessionUseCase 和 Feistel permutation 测试。"""

from src.backend.application.usecases.text_session_usecase import (
    TextSessionUseCase,
    _FeistelPermutation,
    _ShuffledSegmentProvider,
)
from src.backend.integration.in_memory_segment_provider import InMemorySegmentProvider
from src.backend.models.dto.text_session import TextHandle, TextKind


def _make_handle(char_count: int = 0) -> TextHandle:
    return TextHandle(
        kind=TextKind.LOCAL_ARTICLE,
        identifier="test-id",
        title="Test",
        char_count=char_count,
        version="1",
    )


def _make_usecase(
    text: str, full_shuffle_threshold: int = 1_000_000
) -> TextSessionUseCase:
    from src.backend.integration.segment_provider_factory import (
        SegmentProviderFactory,
    )

    provider = InMemorySegmentProvider(text)
    handle = _make_handle(len(text))
    return TextSessionUseCase(
        provider,
        handle,
        full_shuffle_threshold,
        segment_provider_factory=SegmentProviderFactory(),
    )


class TestFeistelPermutation:
    def test_bijection_various_ranges(self):
        for n in [3, 7, 13, 97, 100, 127, 128, 129, 1000, 12345]:
            perm = _FeistelPermutation(n, seed=42)
            results = [perm.encode(i) for i in range(n)]
            assert sorted(results) == list(range(n)), f"Failed for n={n}"

    def test_different_seeds_give_different_permutations(self):
        n = 100
        perm1 = _FeistelPermutation(n, seed=1)
        perm2 = _FeistelPermutation(n, seed=2)
        results1 = [perm1.encode(i) for i in range(n)]
        results2 = [perm2.encode(i) for i in range(n)]
        assert results1 != results2

    def test_same_seed_gives_same_permutation(self):
        n = 100
        perm1 = _FeistelPermutation(n, seed=42)
        perm2 = _FeistelPermutation(n, seed=42)
        for i in range(n):
            assert perm1.encode(i) == perm2.encode(i)

    def test_single_element(self):
        perm = _FeistelPermutation(1, seed=42)
        assert perm.encode(0) == 0

    def test_two_elements(self):
        perm = _FeistelPermutation(2, seed=42)
        results = [perm.encode(i) for i in range(2)]
        assert sorted(results) == [0, 1]


class TestShuffledSegmentProvider:
    def test_preserves_all_characters(self):
        text = "Hello, World! 你好世界"
        provider = InMemorySegmentProvider(text)
        perm = _FeistelPermutation(len(text), seed=42)
        shuffled = _ShuffledSegmentProvider(provider, perm)
        result = shuffled.get_segment(0, len(text))
        assert sorted(result) == sorted(text)

    def test_length_preserved(self):
        text = "abcdef"
        provider = InMemorySegmentProvider(text)
        perm = _FeistelPermutation(len(text), seed=42)
        shuffled = _ShuffledSegmentProvider(provider, perm)
        for start in range(len(text)):
            for length in range(1, len(text) - start + 1):
                result = shuffled.get_segment(start, length)
                assert len(result) == length

    def test_empty_segment(self):
        provider = InMemorySegmentProvider("abc")
        perm = _FeistelPermutation(3, seed=1)
        shuffled = _ShuffledSegmentProvider(provider, perm)
        assert shuffled.get_segment(0, 0) == ""
        assert shuffled.get_segment(-1, 5) == ""

    def test_get_total_chars(self):
        text = "abcdef"
        provider = InMemorySegmentProvider(text)
        perm = _FeistelPermutation(len(text), seed=42)
        shuffled = _ShuffledSegmentProvider(provider, perm)
        assert shuffled.get_total_chars() == len(text)


class TestShuffleAllVirtual:
    def test_small_text_full_shuffle(self):
        text = "Hello"
        usecase = _make_usecase(text)
        shuffled = usecase.shuffle_all_virtual(seed=42)
        result = shuffled.get_segment(1, len(text))
        assert sorted(result.content) == sorted(text)

    def test_shuffle_full_uses_injected_factory(self):
        """container 注入的工厂应被 _shuffle_full 使用（新建内存 provider）。"""
        created: list[str] = []

        class TrackingFactory:
            def create_file(self, file_path, *, small_file_threshold=100_000):
                raise AssertionError("本测试不应创建文件 provider")

            def create_in_memory(self, text: str):
                created.append(text)
                return InMemorySegmentProvider(text)

        handle = _make_handle(len("Hello"))
        usecase = TextSessionUseCase(
            InMemorySegmentProvider("Hello"),
            handle,
            1_000_000,
            segment_provider_factory=TrackingFactory(),
        )

        shuffled = usecase.shuffle_all_virtual(seed=1)

        assert len(created) == 1
        assert sorted(created[0]) == sorted("Hello")
        assert shuffled is not usecase

    def test_shuffle_full_without_factory_returns_self(self):
        """未注入工厂时 _shuffle_full 无法新建 provider，返回未乱序的自身。"""
        usecase = TextSessionUseCase(
            InMemorySegmentProvider("Hello"),
            _make_handle(len("Hello")),
            1_000_000,
        )

        shuffled = usecase.shuffle_all_virtual(seed=1)

        assert shuffled is usecase
        assert shuffled.get_segment(1, 5).content == "Hello"

    def test_returns_new_usecase(self):
        usecase = _make_usecase("abc")
        shuffled = usecase.shuffle_all_virtual(seed=1)
        assert shuffled is not usecase

    def test_empty_text(self):
        usecase = _make_usecase("")
        shuffled = usecase.shuffle_all_virtual(seed=1)
        assert shuffled is usecase

    def test_deterministic_with_seed(self):
        text = "Hello, World!"
        usecase1 = _make_usecase(text)
        usecase2 = _make_usecase(text)
        r1 = usecase1.shuffle_all_virtual(seed=42).get_segment(1, len(text))
        r2 = usecase2.shuffle_all_virtual(seed=42).get_segment(1, len(text))
        assert r1.content == r2.content

    def test_feistel_path_preserves_characters(self):
        text = "ABC" * 100  # 300 chars
        usecase = _make_usecase(text, full_shuffle_threshold=100)
        shuffled = usecase.shuffle_all_virtual(seed=42)
        result = shuffled.get_segment(1, 50)
        assert len(result.content) == 50
        for ch in result.content:
            assert ch in text

    def test_feistel_path_all_segments_cover_all_chars(self):
        text = "ABCDE" * 20  # 100 chars
        usecase = _make_usecase(text, full_shuffle_threshold=10)
        shuffled = usecase.shuffle_all_virtual(seed=42)
        all_chars = ""
        for i in range(1, shuffled.total_chars + 1):
            seg = shuffled.get_segment(i, 1)
            all_chars += seg.content
        assert sorted(all_chars) == sorted(text)
