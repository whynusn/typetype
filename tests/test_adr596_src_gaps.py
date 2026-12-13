"""ADR-596: regex_worker.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 src/backend/integration/regex_worker.py 的剩余分支。
缺口来源：ADR-595 轮全量覆盖报告（regex_worker.py 68%，121 句 /
37 缺失 / 9 未走完弧），为全仓 src/ 缺失最多。分类结论（本轮实测）：
全部可测，无平台/网络残留——缺失集中在 _has_nested_quantifier 的组外
分隔符/未闭合右括号/父组传播三路、_run 的超限/嵌套拒绝/replace/
re.error/TimeoutError/无匹配/命名组/group(1)/IndexError/无 alarm/
alarm 复位/搜索 DOTALL 各路、main() 整函数与 __main__ 接线行；子进程执行路径既有测试已覆盖，
但 coverage 只计量 pytest 进程内执行，故 main() 须在进程内驱动。
分组：A _has_nested_quantifier 盲区、 B _run 各路、 C main() 与 __main__。
"""

from __future__ import annotations

import io
import json
import runpy
import signal
import sys
import types
from pathlib import Path

import pytest

from src.backend.integration import regex_worker
from src.backend.integration.regex_worker import (
    _has_nested_quantifier,
    _run,
    _timeout_handler,
    main,
)


def _main_with_stdin(monkeypatch, capsys, payload: str) -> tuple[int, dict]:
    """以给定 stdin 文本跑 main()，返回（返回码，解析后的 stdout JSON）。"""
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
    code = main()
    out = capsys.readouterr().out
    return code, json.loads(out)


class _FailingStdin:
    """read(n) 恒抛 OSError 的 stdin 替身（ADR-664 有界读）。"""

    def read(self, size=-1) -> str:
        raise OSError("boom")


# ---------------------------------------------------------------- A: 静态拒绝器


def test_a1_pipe_outside_group_is_not_nested() -> None:
    assert _has_nested_quantifier("a|b") is False
    assert _has_nested_quantifier("a|b|c") is False


def test_a2_unmatched_close_paren_is_ignored() -> None:
    assert _has_nested_quantifier(")") is False
    assert _has_nested_quantifier("x)y") is False
    assert _has_nested_quantifier("a)b(c)+") is False


def test_a3_inner_quant_propagates_to_parent_group() -> None:
    # 内组 (a)+ 闭合时 quant_after 为真 → 外组 has_quant 置真（88-89 行）；
    # 外组闭合时其后无量词，故整体不拒绝。
    assert _has_nested_quantifier("((a)+b)") is False


def test_a4_inner_has_quant_propagates_to_parent_group() -> None:
    # 内组 (a+) 闭合时其后无量词、自身 has_quant 为真 → 外组 has_quant 置真
    # （90-91 行）；外组闭合时其后无量词，故整体不拒绝。
    assert _has_nested_quantifier("((a+)b)") is False


def test_a5_propagated_quant_plus_outer_quant_is_rejected() -> None:
    # A3 的传播结果 + 外组后量词 → 外组闭合时 has_quant 且 quant_after，
    # 拒绝（82-83 行经传播路径）。
    assert _has_nested_quantifier("((a)+b)+") is True
    assert _has_nested_quantifier("((a+)b)+") is True


def test_a6_multi_char_branch_is_ambiguous() -> None:
    # _safe_alternation：分支 "aa" 长度不为 1 → 歧义，拒绝。
    assert _has_nested_quantifier("(a|aa)+") is True
    assert _has_nested_quantifier("(a|ab)+") is True


def test_a7_special_char_branch_is_ambiguous() -> None:
    # _safe_alternation：分支 "." 在特殊字符集内 → 歧义，拒绝。
    assert _has_nested_quantifier("(a|.)+") is True


# ---------------------------------------------------------------- B: _run


def test_b1_pattern_over_limit_is_rejected() -> None:
    # 10_001 为字面量锁定值（模块常量上限为 10_000）：输入长度必须取
    # 字面量、不能由导入的常量推导，否则探针改大常量时测试输入会跟着
    # 变大、变异就抓不到了。
    assert _run("x" * 10_001, "") == {
        "ok": False,
        "error": "input_too_large",
    }


def test_b2_text_over_limit_is_rejected() -> None:
    assert _run("a", "x" * 10_001) == {
        "ok": False,
        "error": "input_too_large",
    }


def test_b3_nested_quantifier_rejected_directly() -> None:
    assert _run("(a+)+", "aaa") == {"ok": False, "error": "nested_quantifier"}


def test_b4_replace_returns_substituted_content() -> None:
    assert _run("a", "banana", op="replace", repl="X") == {
        "ok": True,
        "content": "bXnXnX",
    }


def test_b4b_replace_matches_dotall() -> None:
    assert _run("a.b", "a\nb", op="replace", repl="-") == {
        "ok": True,
        "content": "-",
    }


def test_b5_unbalanced_paren_is_regex_error() -> None:
    assert _run("(", "x") == {"ok": False, "error": "regex_error"}


def test_b6_dangling_quantifier_is_regex_error() -> None:
    assert _run("*", "x") == {"ok": False, "error": "regex_error"}


def test_b7_search_raising_timeout_error(monkeypatch) -> None:
    def _raising(*args, **kwargs):
        raise TimeoutError("boom")

    monkeypatch.setattr(regex_worker.re, "search", _raising)
    assert _run("hello", "world") == {"ok": False, "error": "timeout"}


def test_b8_no_match_returns_empty_groups() -> None:
    assert _run("zzz", "abc") == {"ok": True, "groups": {}}


def test_b9_named_groups_with_none_becomes_empty_string() -> None:
    assert _run(r"(?P<first>\w+)-(?P<second>\w+)", "ab-cd") == {
        "ok": True,
        "groups": {"first": "ab", "second": "cd"},
    }
    assert _run(r"(?P<a>x)?(?P<b>y)", "y") == {
        "ok": True,
        "groups": {"a": "", "b": "y"},
    }


def test_b10_unnamed_group_returns_content() -> None:
    assert _run(r"(\w+)", "abc") == {"ok": True, "content": "abc"}


def test_b11_match_without_groups_returns_empty_groups() -> None:
    # 无分组的匹配：group(1) 抛 IndexError → 空 groups。
    assert _run("abc", "abc") == {"ok": True, "groups": {}}


def test_b12_no_alarm_signal_skips_timer(monkeypatch) -> None:
    # 无 signal.alarm 的平台（Windows）：两处 hasattr 守卫均为假一侧，
    # 正则仍正常执行。
    monkeypatch.setattr(regex_worker, "signal", types.SimpleNamespace())
    assert _run("(a)", "a") == {"ok": True, "content": "a"}


def test_b13_timeout_handler_raises_timeout_error() -> None:
    # 处理器不看 signum；传字面量而非 signal.SIGALRM——Windows 无此
    # 常量，引用即 AttributeError（ADR-739）。
    with pytest.raises(TimeoutError, match="regex execution timeout"):
        _timeout_handler(14, None)


@pytest.mark.skipif(
    not hasattr(signal, "alarm"), reason="Windows 无 signal.alarm（ADR-739）"
)
def test_b14_alarm_is_reset_after_run() -> None:
    # _run 的 finally 以 alarm(0) 复位：跑完后不应残留待触发的 alarm。
    _run("a", "a")
    assert signal.alarm(0) == 0


def test_b15_search_matches_dotall() -> None:
    # 搜索同样走 DOTALL："." 须能跨换行匹配命名组。
    assert _run(r"a(?P<x>.)b", "a\nb") == {"ok": True, "groups": {"x": "\n"}}


# ---------------------------------------------------------------- C: main()


def test_c1_main_search_prints_named_groups(monkeypatch, capsys) -> None:
    payload = json.dumps({"pattern": r"<h1>(?P<title>.*?)</h1>", "text": "<h1>Hi</h1>"})
    code, out = _main_with_stdin(monkeypatch, capsys, payload)
    assert code == 0
    assert out == {"ok": True, "groups": {"title": "Hi"}}


def test_c2_main_replace_prints_content(monkeypatch, capsys) -> None:
    payload = json.dumps(
        {"pattern": "a", "text": "banana", "op": "replace", "repl": "X"}
    )
    code, out = _main_with_stdin(monkeypatch, capsys, payload)
    assert code == 0
    assert out == {"ok": True, "content": "bXnXnX"}


def test_c3_main_non_string_pattern_is_bad_input(monkeypatch, capsys) -> None:
    code, out = _main_with_stdin(monkeypatch, capsys, '{"pattern": 123, "text": "x"}')
    assert code == 0
    assert out == {"ok": False, "error": "bad_input"}


def test_c4_main_non_string_text_is_bad_input(monkeypatch, capsys) -> None:
    code, out = _main_with_stdin(monkeypatch, capsys, '{"pattern": "a", "text": 5}')
    assert code == 0
    assert out == {"ok": False, "error": "bad_input"}


def test_c5_main_unknown_op_is_bad_input(monkeypatch, capsys) -> None:
    payload = json.dumps({"pattern": "a", "text": "x", "op": "delete"})
    code, out = _main_with_stdin(monkeypatch, capsys, payload)
    assert code == 0
    assert out == {"ok": False, "error": "bad_input"}


def test_c6_main_non_string_repl_is_bad_input(monkeypatch, capsys) -> None:
    payload = json.dumps({"pattern": "a", "text": "x", "op": "replace", "repl": 3})
    code, out = _main_with_stdin(monkeypatch, capsys, payload)
    assert code == 0
    assert out == {"ok": False, "error": "bad_input"}


def test_c7_main_invalid_json_is_bad_input(monkeypatch, capsys) -> None:
    code, out = _main_with_stdin(monkeypatch, capsys, "{not json")
    assert code == 0
    assert out == {"ok": False, "error": "bad_input"}


def test_c8_main_stdin_os_error_is_bad_input(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "stdin", _FailingStdin())
    code = main()
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    assert out == {"ok": False, "error": "bad_input"}


def test_c9_main_empty_stdin_matches_empty_pattern(monkeypatch, capsys) -> None:
    code, out = _main_with_stdin(monkeypatch, capsys, "")
    assert code == 0
    assert out == {"ok": True, "groups": {}}


def test_c10_main_entry_runs_via_runpy(monkeypatch, capsys) -> None:
    # __main__ 接线行（171 行）：runpy 以 __main__ 之名就地执行本文件，
    # sys.exit(main()) 抛 SystemExit(0)，stdout 经 capsys 捕获。
    monkeypatch.setattr(
        sys, "stdin", io.StringIO(json.dumps({"pattern": r"(\w+)", "text": "hi"}))
    )
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(Path(regex_worker.__file__)), run_name="__main__")
    assert excinfo.value.code == 0
    out = json.loads(capsys.readouterr().out)
    assert out == {"ok": True, "content": "hi"}
