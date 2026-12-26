"""OTT SDK 联邦本地分段切片纯核心测试（Phase 3b-part35）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
slice_local_segment 的首段 / 中段 / 末段残段、越界返回 None、
空内容返回 None、segment_size 小于 1 按 1 计、中文字符按字符
数计（非字节数）、分段内容哈希与 total_chars；原口径来自
_SourceClientBase.get_segment 的本地切片段。
"""

import hashlib

from src.backend.ott_sdk.federation import slice_local_segment


def test_slice_local_segment_first_and_middle():
    content = "ABCDEFGHIJ"
    first = slice_local_segment(content, "e1", "r1", 1, 4)
    assert first == {
        "entry_id": "e1",
        "revision_id": "r1",
        "index": 1,
        "start_char": 0,
        "end_char": 4,
        "char_count": 4,
        "content_hash": "sha256:" + hashlib.sha256(b"ABCD").hexdigest(),
        "content": "ABCD",
        "total_chars": 10,
    }
    middle = slice_local_segment(content, "e1", "r1", 2, 4)
    assert middle["content"] == "EFGH"
    assert middle["start_char"] == 4
    assert middle["end_char"] == 8
    assert middle["total_chars"] == 10


def test_slice_local_segment_last_partial():
    result = slice_local_segment("ABCDEFGHIJ", "e1", "r1", 3, 4)
    assert result is not None
    assert result["content"] == "IJ"
    assert result["start_char"] == 8
    assert result["end_char"] == 10
    assert result["char_count"] == 2
    assert result["total_chars"] == 10


def test_slice_local_segment_out_of_range_returns_none():
    assert slice_local_segment("ABC", "e1", "r1", 2, 4) is None
    assert slice_local_segment("ABC", "e1", "r1", 99, 4) is None


def test_slice_local_segment_empty_content_returns_none():
    assert slice_local_segment("", "e1", "r1", 1, 4) is None


def test_slice_local_segment_size_below_one_counts_as_one():
    result = slice_local_segment("ABC", "e1", "r1", 2, 0)
    assert result is not None
    assert result["content"] == "B"
    assert result["start_char"] == 1
    assert result["end_char"] == 2
    assert result["char_count"] == 1


def test_slice_local_segment_counts_chars_not_bytes():
    # 中文每字 3 字节：按字符数切片与计数，不按字节数。
    content = "中文测试文本"
    result = slice_local_segment(content, "e1", "r1", 2, 2)
    assert result is not None
    assert result["content"] == "测试"
    assert result["char_count"] == 2
    assert result["total_chars"] == 6
    assert (
        result["content_hash"]
        == "sha256:" + hashlib.sha256("测试".encode()).hexdigest()
    )
