"""ADR-536：`src/` 四处 90%+ 模块剩余单点盲区目标测试。

覆盖缺口（全量 coverage --branch --source=src，ADR-535 轮实测）：
- generate_ai_text_usecase.py 95%：_trim_to_length 循环穷尽弧 71->75、77 行
- text_session_usecase.py 98%：78、118 行
- load_text_usecase.py 95%：138、148-149 行
- text_source_config.py 95%：57 行
生产代码一字未动。
"""

from unittest.mock import MagicMock

from src.backend.application.usecases.generate_ai_text_usecase import (
    GenerateAiTextUseCase,
)
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.application.usecases.text_session_usecase import (
    TextSessionUseCase,
    _FeistelPermutation,
    _ShuffledSegmentProvider,
)
from src.backend.config.text_source_config import TextSourceConfig, TextSourceEntry
from src.backend.integration.in_memory_segment_provider import InMemorySegmentProvider
from src.backend.models.dto.text_session import TextHandle, TextKind


# --- generate_ai_text_usecase._trim_to_length ---


def _build_ai_usecase(max_chars=200):
    llm = MagicMock()
    llm.max_chars = max_chars
    repo = MagicMock()
    stats = []
    for i in range(20):
        stat = MagicMock()
        stat.char = chr(0x4E00 + i)
        stats.append(stat)
    repo.get_chars_by_sort.return_value = stats
    return GenerateAiTextUseCase(llm_provider=llm, char_stats_repo=repo), llm


def test_trim_returns_hard_cut_when_no_punctuation_within_max_chars():
    """超长且前 max_chars 内无句末标点：循环穷尽、cut 保持 -1，走硬截断。"""
    usecase, llm = _build_ai_usecase(max_chars=10)
    llm.generate_text_stream.return_value = iter(["a" * 30])

    result = usecase.execute()

    assert result.success is True
    assert result.text == "a" * 10


def test_trim_cuts_at_last_punctuation_within_max_chars():
    """范围内有多个句末标点：截到最后一个（break 命中即停，不回扫到更早的）。"""
    usecase, llm = _build_ai_usecase(max_chars=10)
    llm.generate_text_stream.return_value = iter(["a。b。cdefghijklmnopqrstuvwxyz"])

    result = usecase.execute()

    assert result.success is True
    assert result.text == "a。b。"


def test_trim_returns_text_unchanged_when_within_max_chars():
    """未超长：原样返回，不进截断分支（对照）。"""
    usecase, llm = _build_ai_usecase(max_chars=200)
    llm.generate_text_stream.return_value = iter(["你好。世界"])

    result = usecase.execute()

    assert result.success is True
    assert result.text == "你好。世界"


# --- text_session_usecase ---


def _make_shuffled(text="abc"):
    provider = InMemorySegmentProvider(text)
    perm = _FeistelPermutation(len(text), seed=1)
    return _ShuffledSegmentProvider(provider, perm)


def test_shuffled_provider_segment_start_at_total_returns_empty():
    """start == total：越界起始返回空串（防卫分支）。"""
    assert _make_shuffled("abc").get_segment(3, 2) == ""


def test_shuffled_provider_segment_start_beyond_total_returns_empty():
    """start > total：越界起始返回空串（防卫分支）。"""
    assert _make_shuffled("abc").get_segment(5, 2) == ""


def test_usecase_handle_property_returns_injected_handle():
    """handle 属性返回构造时注入的同一 TextHandle。"""
    provider = InMemorySegmentProvider("abc")
    handle = TextHandle(
        kind=TextKind.LOCAL_ARTICLE,
        identifier="h1",
        title="T",
        char_count=3,
        version="1",
    )

    usecase = TextSessionUseCase(provider, handle)

    assert usecase.handle is handle


# --- load_text_usecase ---


class _StubClipboardReader:
    def __init__(self, text=""):
        self._text = text

    def text(self):
        return self._text


def test_extract_segment_no_returns_empty_when_marker_index_out_of_range():
    """marker_index 越界：防卫分支返回空串（公共路径上不可达，直接调用覆盖）。"""
    assert LoadTextUseCase._extract_segment_no(["a", "b"], 2) == ""


def test_extract_segment_no_returns_empty_when_marker_line_has_no_match():
    """marker 行不含段号标记：三元 else 弧返回空串（公共路径上不可达）。"""
    assert LoadTextUseCase._extract_segment_no(["abc"], 0) == ""


def test_extract_segment_no_returns_captured_group():
    """marker 行含段号标记：返回捕获组（对照）。"""
    assert LoadTextUseCase._extract_segment_no(["-----第12段"], 0) == "12"


def test_unicode_bias_keeps_nul_char_unchanged():
    """_unicode_bias：码点 0 的字符原样保留、不做 -1 偏移（其余字符照常偏移）。"""
    assert LoadTextUseCase._unicode_bias("\x00a") == "\x00`"


def test_clipboard_huangshu_body_with_nul_char_keeps_nul():
    """剪贴板端到端：皇叔体正文含 NUL 字符时照常解码、NUL 保留、段号照常提取。"""
    usecase = LoadTextUseCase(
        MagicMock(), _StubClipboardReader("皇叔 xx\n\x00ab\n-----第1段")
    )

    result = usecase.load_from_clipboard()

    assert result.success is True
    assert result.text == "\x00`a"
    assert result.segment_no == "1"


# --- text_source_config ---


def test_get_source_options_returns_key_label_is_local():
    """get_source_options：逐条返回 key/label/isLocal（v2 下 isLocal 恒 True）。"""
    config = TextSourceConfig(
        sources={
            "a": TextSourceEntry(key="a", label="A", local_path="/tmp/a.txt"),
            "b": TextSourceEntry(key="b", label="B"),
        },
        default_key="a",
    )

    assert config.get_source_options() == [
        {"key": "a", "label": "A", "isLocal": True},
        {"key": "b", "label": "B", "isLocal": True},
    ]


def test_get_source_options_empty_config_returns_empty_list():
    """get_source_options：空配置返回空列表。"""
    assert TextSourceConfig().get_source_options() == []
