"""OTT SDK ott-script AST 安全检查纯核心测试（Phase 3b-part13，不引 integration、不做网络）。

覆盖 ott_sdk.script_safety 的公开入口与关键拦截分支；
旧测试套件（tests/test_ott_script_safety.py）仍走 integration 薄转发，
与本文件互补，不重复其全部用例。
"""

from __future__ import annotations

from src.backend.ott_sdk.script_safety import (
    ALLOWED_MODULES,
    BANNED_BUILTIN_CALLS,
    ValidationReport,
    validate_script_source,
)


def _script(body: str, prologue: str = "") -> str:
    return prologue + "def fetch_entries():\n    " + body + "\n"


class TestValidScripts:
    def test_allows_whitelisted_imports(self) -> None:
        source = _script(
            'return [{"title": "T", "content": "Hello"}]',
            prologue="import httpx\nimport json\n",
        )
        report = validate_script_source(source)
        assert report.valid, report.to_dict()

    def test_allows_pycryptodome_and_alias(self) -> None:
        source = _script(
            'return [{"title": "T", "content": "x"}]',
            prologue="from Crypto.Cipher import AES\nimport json as js\n",
        )
        report = validate_script_source(source)
        assert report.valid, report.to_dict()

    def test_allows_method_definition_dunder_names(self) -> None:
        # def __init__ 是 FunctionDef 的 name，不是 Attribute，不受拦截。
        source = (
            "class C:\n"
            "    def __init__(self):\n"
            "        self.x = 1\n"
            "def fetch_entries():\n"
            "    return []\n"
        )
        report = validate_script_source(source)
        assert report.valid, report.to_dict()


class TestBannedImportsAndCalls:
    def test_rejects_subprocess_import(self) -> None:
        report = validate_script_source(_script("return []", "import subprocess\n"))
        assert not report.valid
        assert any(i.code == "banned_import" for i in report.issues)

    def test_rejects_eval_call(self) -> None:
        report = validate_script_source(_script('return eval("[1]")'))
        assert not report.valid
        assert any(i.code == "banned_call" for i in report.issues)

    def test_rejects_eval_via_assignment_alias(self) -> None:
        # e = eval; e(...) 须经赋值别名解析拦截。
        source = "e = eval\ndef fetch_entries():\n    return e('[1]')\n"
        report = validate_script_source(source)
        assert not report.valid
        assert any(i.code == "banned_call" for i in report.issues)

    def test_rejects_os_system_via_deep_chain(self) -> None:
        source = _script("os.foo.bar.system('ls')", "import os\n")
        report = validate_script_source(source)
        assert not report.valid
        assert any(i.code == "banned_call" for i in report.issues)


class TestObjectModelAndDynamicImport:
    def test_rejects_dunder_attribute_access(self) -> None:
        report = validate_script_source(_script("return ().__class__"))
        assert not report.valid
        assert any(i.code == "banned_object_model_access" for i in report.issues)

    def test_rejects_builtins_reference(self) -> None:
        report = validate_script_source(_script("return __builtins__"))
        assert not report.valid
        assert any(i.code == "banned_builtins_ref" for i in report.issues)

    def test_rejects_non_literal_dynamic_import(self) -> None:
        source = (
            "import importlib\n"
            "def fetch_entries():\n"
            "    m = importlib.import_module(name)\n"
            "    return []\n"
        )
        report = validate_script_source(source)
        assert not report.valid
        assert any(i.code == "banned_dynamic_import" for i in report.issues)

    def test_rejects_high_risk_dynamic_import(self) -> None:
        source = (
            "import importlib\n"
            "def fetch_entries():\n"
            "    m = importlib.import_module('subprocess')\n"
            "    return []\n"
        )
        report = validate_script_source(source)
        assert not report.valid
        assert any(i.code == "banned_dynamic_import" for i in report.issues)

    def test_literal_whitelisted_dynamic_import_adds_no_dynamic_issue(self) -> None:
        # importlib 本身不在白名单内，故整体仍 invalid（banned_import）；
        # 但动态导入检查本身对字面量白名单模块不追加 banned_dynamic_import。
        source = (
            "import importlib\n"
            "def fetch_entries():\n"
            "    m = importlib.import_module('json')\n"
            "    return []\n"
        )
        report = validate_script_source(source)
        assert not report.valid
        assert any(i.code == "banned_import" for i in report.issues)
        assert not any(i.code == "banned_dynamic_import" for i in report.issues)


class TestReportShapeAndShimParity:
    def test_invalid_python_reports_single_issue(self) -> None:
        report = validate_script_source("def broken(:\n")
        assert not report.valid
        assert isinstance(report, ValidationReport)
        assert report.issues[0].code == "invalid_python"
        assert report.to_dict()["valid"] is False

    def test_lists_still_contain_expected_entries(self) -> None:
        assert "subprocess" not in ALLOWED_MODULES
        assert "eval" in BANNED_BUILTIN_CALLS
        assert "json" in ALLOWED_MODULES

    def test_integration_shim_returns_same_verdict(self) -> None:
        # 薄转发不得改语义：同一源码在两路入口下结论一致。
        from src.backend.integration.ott_script_safety import (
            validate_script_source as shim_validate,
        )

        for source in (
            _script('return [{"title": "T", "content": "x"}]', "import json\n"),
            _script('return eval("[1]")'),
        ):
            direct = validate_script_source(source)
            shim = shim_validate(source)
            assert direct.valid == shim.valid
            assert [i.code for i in direct.issues] == [i.code for i in shim.issues]
