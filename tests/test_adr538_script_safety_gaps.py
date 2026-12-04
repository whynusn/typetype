"""ADR-538：`ott_sdk/script_safety.py` 剩余盲区目标测试收口（96% → 100%）。

前置：ADR-537 已知局限点名的下一处缺口（`hidden_files/coverage_adr537_src.txt`：
`src/backend/ott_sdk/script_safety.py` 96%，142 句 / 78 分支，缺失行 206 / 263 / 328，
未走完弧 373->375 / 376->388）。生产代码一字未动，只加测试锁定。
"""

from __future__ import annotations

from src.backend.ott_sdk.script_safety import validate_script_source


def _script(body: str, prologue: str = "") -> str:
    return prologue + "def fetch_entries():\n    " + body + "\n"


class TestBuiltinsStringLiteral:
    def test_rejects_builtins_string_literal(self) -> None:
        # `"__builtins__"` 字符串字面量同样是沙箱逃逸信号（204->206 弧）；
        # 既有 test_rejects_builtins_reference 只覆盖 Name 形态。
        report = validate_script_source(_script('x = "__builtins__"\n    return []'))
        assert not report.valid
        assert any(i.code == "banned_builtins_ref" for i in report.issues)

    def test_other_string_literal_is_not_builtins_ref(self) -> None:
        # 对照：只差两个下划线的普通字符串不触发。
        report = validate_script_source(_script('x = "builtins"\n    return []'))
        assert report.valid, report.to_dict()


class TestBannedFromImports:
    def test_rejects_from_os_import_system(self) -> None:
        # `from os import system` 在 BANNED_FROM_IMPORTS 内（262->263 弧）。
        report = validate_script_source(_script("return []", "from os import system\n"))
        assert not report.valid
        assert any(i.code == "banned_import" for i in report.issues)
        assert any("os.system" in i.message for i in report.issues)

    def test_rejects_from_subprocess_import_run(self) -> None:
        report = validate_script_source(
            _script("return []", "from subprocess import run\n")
        )
        assert not report.valid
        assert any(i.code == "banned_import" for i in report.issues)
        assert any("subprocess.run" in i.message for i in report.issues)

    def test_allows_from_json_import_loads(self) -> None:
        # 对照：白名单模块 + 非高危名字不追加 banned_import。
        report = validate_script_source(
            _script('return loads("{}")', "from json import loads\n")
        )
        assert report.valid, report.to_dict()


class TestAnnotatedAssignmentCollection:
    def test_rejects_eval_via_annotated_assignment_alias(self) -> None:
        # 带注解赋值同样要进 assignments 表（323->328 弧），否则
        # `e: object = eval` 的别名解析不到，e(...) 就漏网。
        source = "e: object = eval\ndef fetch_entries():\n    return e('[1]')\n"
        report = validate_script_source(source)
        assert not report.valid
        assert any(i.code == "banned_call" for i in report.issues)

    def test_allows_annotated_assignment_of_plain_value(self) -> None:
        # 对照：带注解的普通值赋值不产生任何问题。
        source = "x: int = 1\ndef fetch_entries():\n    return x\n"
        report = validate_script_source(source)
        assert report.valid, report.to_dict()


class TestAssignmentAliasFalsePath:
    def test_allows_call_via_assignment_alias_to_benign_builtin(self) -> None:
        # `f = len`：赋值别名是 Name 但不是高危内置（373->375 弧，
        # 第二条件为假），解析回 ("builtins", "len")，不拦截。
        source = 'f = len\ndef fetch_entries():\n    return f("x")\n'
        report = validate_script_source(source)
        assert report.valid, report.to_dict()

    def test_allows_call_via_assignment_alias_to_plain_value(self) -> None:
        # `x = 1`：赋值别名不是 Name（373->375 弧，第一条件为假），
        # 同样回落到 ("builtins", "x")，不拦截。
        source = "x = 1\ndef fetch_entries():\n    return x()\n"
        report = validate_script_source(source)
        assert report.valid, report.to_dict()


class TestNonNameNonAttributeCallTarget:
    def test_allows_subscript_dispatched_call(self) -> None:
        # `d["f"](...)`：调用目标既不是 Name 也不是 Attribute
        # （376->388 弧），解析为 ("", "")，不拦截。
        source = 'd = {"f": len}\ndef fetch_entries():\n    return d["f"]("x")\n'
        report = validate_script_source(source)
        assert report.valid, report.to_dict()

    def test_allows_chained_call_result_call(self) -> None:
        # `f()()`：外层调用的目标本身是一次调用（376->388 弧的另一形态），
        # 同样解析为 ("", "")，不拦截。
        report = validate_script_source(_script("return f()()"))
        assert report.valid, report.to_dict()
