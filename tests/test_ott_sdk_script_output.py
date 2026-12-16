"""OTT SDK ott-script 子进程输出整形纯核心测试（Phase 3b-part20）。

只引 ott_sdk.script_output，不引 integration、不做网络：覆盖
stderr 摘要选取与截断口径、stdout UTF-8 字节上限边界、stdout
JSON 解析三态（ok / bad_json / not_list）。
"""

from src.backend.ott_sdk.script_output import (
    parse_script_stdout,
    stdout_within_limit,
    summarize_script_stderr,
)


def test_stderr_summary_takes_last_non_empty_stripped_line():
    stderr = "Traceback (most recent call last):\n  File x\nValueError: boom\n\n"
    assert summarize_script_stderr(stderr) == "ValueError: boom"


def test_stderr_summary_empty_and_whitespace_only():
    assert summarize_script_stderr("") == "stderr 空（0 字节）"
    assert summarize_script_stderr(None) == "stderr 空（0 字节）"
    assert summarize_script_stderr("  \n\t\n") == "stderr 空（5 字节）"


def test_stderr_summary_truncation_boundary():
    assert summarize_script_stderr("x" * 400) == "x" * 400
    assert summarize_script_stderr("y" * 401) == "y" * 400 + "…"


def test_stdout_limit_counts_utf8_bytes_not_chars():
    assert stdout_within_limit("a" * 10, 10)
    assert not stdout_within_limit("a" * 11, 10)
    # “中”占 3 字节：3 个字符即 9 字节，10 字节上限下放行、11 字节拒绝。
    assert stdout_within_limit("中" * 3, 9)
    assert not stdout_within_limit("中" * 3, 8)


def test_parse_stdout_ok_bad_json_not_list():
    assert parse_script_stdout('[{"a": 1}]') == ("ok", [{"a": 1}])
    assert parse_script_stdout("[]") == ("ok", [])
    assert parse_script_stdout("not json")[0] == "bad_json"
    assert parse_script_stdout("not json")[1] is None
    assert parse_script_stdout('{"a": 1}') == ("not_list", None)
    assert parse_script_stdout("null") == ("not_list", None)
