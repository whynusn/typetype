"""ADR-661 JSON 深度收口测试。

深嵌套 JSON 使 ``json`` 抛 ``RecursionError`` 而非
``JSONDecodeError``：此前配置含深嵌套启动即崩、远端深嵌套
注册表打崩发现页，各处 ``except (JSONDecodeError, OSError)``
/ ``except ValueError`` 全捕不住。本文件锁死单点口径
（``utils.safe_json`` + ``ott_sdk.json_guard`` 同口径内联）、
各迁移面，并以 AST 盘点锁死裸 ``json.load/loads`` 与
``response.json()`` 回潮。
"""

from __future__ import annotations

import ast
import io
import json
from pathlib import Path

import pytest

from src.backend.ott_sdk import json_guard
from src.backend.utils import safe_json
from src.backend.utils.safe_json import (
    MAX_JSON_DEPTH,
    bounded_json_load,
    bounded_json_loads,
    json_depth_exceeds,
)

ROOT = Path(__file__).resolve().parent.parent
DEEP_OBJ = '{"a":' * 20_000 + "1" + "}" * 20_000
DEEP_ARR = "[" * 20_000 + "]" * 20_000


class TestBoundedLoads:
    def test_depth_limit_boundary(self) -> None:
        assert MAX_JSON_DEPTH == 256
        ok = "[" * 256 + "]" * 256
        assert bounded_json_loads(ok) is not None
        with pytest.raises(json.JSONDecodeError):
            bounded_json_loads("[" * 257 + "]" * 257)

    def test_deep_nesting_raises_json_decode_error_not_recursion(self) -> None:
        for text in (DEEP_OBJ, DEEP_ARR):
            with pytest.raises(json.JSONDecodeError):
                bounded_json_loads(text)
            with pytest.raises(json.JSONDecodeError):
                bounded_json_load(io.StringIO(text))

    def test_brackets_inside_strings_do_not_count(self) -> None:
        text = json.dumps({"a": "[" * 5_000, "b": '"]' * 100})
        assert bounded_json_loads(text)["a"] == "[" * 5_000
        assert json_depth_exceeds('"' + "[" * 300 + '"') is False
        assert json_depth_exceeds('"' + '\\"' + "[" * 300) is True

    def test_many_sibling_objects_not_deep(self) -> None:
        text = json.dumps([{"a": i} for i in range(5_000)])
        assert len(bounded_json_loads(text)) == 5_000

    def test_bytes_and_type_error_semantics_preserved(self) -> None:
        assert bounded_json_loads(b'{"a": [1, 2]}') == {"a": [1, 2]}
        assert bounded_json_load(io.BytesIO(b'{"a": 1}')) == {"a": 1}
        with pytest.raises(TypeError):
            bounded_json_loads(123)  # type: ignore[arg-type]
        with pytest.raises(json.JSONDecodeError):
            bounded_json_loads("{oops")

    def test_parse_hooks_passthrough(self) -> None:
        assert bounded_json_loads('{"a": 1}', parse_int=lambda s: int(s) + 1) == {
            "a": 2
        }


class TestSdkGuardParity:
    def test_same_limit_and_behavior(self) -> None:
        assert json_guard.MAX_JSON_DEPTH == safe_json.MAX_JSON_DEPTH
        for text in (DEEP_ARR, "[" * 256 + "]" * 256, '{"a": "[[["}'):
            assert json_guard.json_depth_exceeds(text) == json_depth_exceeds(text)
        with pytest.raises(json.JSONDecodeError):
            json_guard.bounded_json_loads(DEEP_OBJ)

    def test_rule_reexports_guard(self) -> None:
        from src.backend.ott_sdk import rule

        assert rule.MAX_JSON_DEPTH == json_guard.MAX_JSON_DEPTH
        assert rule.json_depth_exceeds is json_guard.json_depth_exceeds


class TestMigratedSurfaces:
    def test_config_deep_nesting_falls_back_to_default(self, tmp_path: Path) -> None:
        from src.backend.config.runtime_config import RuntimeConfig

        path = tmp_path / "config.json"
        path.write_text(DEEP_OBJ, encoding="utf-8")
        config = RuntimeConfig.load_from_file(str(path))
        assert isinstance(config, RuntimeConfig)

    def test_config_reload_deep_nesting_keeps_current(self, tmp_path: Path) -> None:
        from src.backend.config.runtime_config import RuntimeConfig

        path = tmp_path / "config.json"
        path.write_text(DEEP_OBJ, encoding="utf-8")
        config = RuntimeConfig(_config_path=str(path))
        before = config.typing_history_max_records
        config.reload()  # 不抛 RecursionError / JSONDecodeError
        assert config.typing_history_max_records == before

    def test_history_store_deep_nesting_empty(self, tmp_path: Path) -> None:
        from src.backend.integration.json_typing_history_store import (
            JsonTypingHistoryStore,
        )

        path = tmp_path / "history.json"
        path.write_text(DEEP_ARR, encoding="utf-8")
        assert JsonTypingHistoryStore(path).load() == {"version": 1, "records": []}

    def test_registry_fetch_deep_nesting_none(self, monkeypatch) -> None:
        from src.backend.ott_sdk import registry

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return DEEP_OBJ.encode()

        monkeypatch.setattr(
            registry, "urlopen_with_redirect_policy", lambda url, timeout=0: _Resp()
        )
        assert (
            registry.default_fetch_registry_json("https://example.invalid/r.json")
            is None
        )

    def test_hub_fetch_json_deep_nesting_none(self, monkeypatch) -> None:
        from src.backend.ott_sdk import hub_client

        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return DEEP_ARR.encode()

        monkeypatch.setattr(
            hub_client, "urlopen_with_redirect_policy", lambda url, timeout=0: _Resp()
        )
        assert hub_client.default_fetch_json()("https://example.invalid/m.json") is None

    def test_script_output_and_pipeline_and_dsl(self) -> None:
        from src.backend.ott_sdk.dsl_encode import json_decode
        from src.backend.ott_sdk.dsl_value import DslValueError
        from src.backend.ott_sdk.pipeline import parse_response_items
        from src.backend.ott_sdk.script_output import parse_script_stdout

        assert parse_script_stdout(DEEP_ARR) == ("bad_json", None)
        assert parse_response_items(DEEP_ARR) == []
        with pytest.raises(DslValueError):
            json_decode(DEEP_ARR)

    def test_standalone_workers_absorb_recursion(self) -> None:
        from src.backend.integration import ott_script_runner, regex_worker

        assert ott_script_runner._parse_runner_config(DEEP_OBJ) == ({}, [])
        # regex_worker.main 经 stdin：深嵌套回 bad_input 而非崩
        import sys

        old_stdin, old_stdout = sys.stdin, sys.stdout
        try:
            sys.stdin = io.StringIO(DEEP_OBJ)
            sys.stdout = io.StringIO()
            assert regex_worker.main() == 0
            assert json.loads(sys.stdout.getvalue()) == {
                "ok": False,
                "error": "bad_input",
            }
        finally:
            sys.stdin, sys.stdout = old_stdin, old_stdout


# 裸解析允许名单：两个单点实现本身 + 两个 standalone worker
# （不 import 包内模块，靠 except RecursionError 吸收，见 ADR-661）。
_ALLOWED_BARE = {
    "src/backend/utils/safe_json.py",
    "src/backend/ott_sdk/json_guard.py",
    "src/backend/integration/regex_worker.py",
    "src/backend/integration/ott_script_runner.py",
}


def test_no_bare_json_parse_outside_single_point() -> None:
    """AST 盘点：src + scripts 不得裸调 json.load/loads / *.json()。"""
    violations: list[str] = []
    for base in ("src", "scripts"):
        for path in sorted((ROOT / base).rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if rel in _ALLOWED_BARE:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not isinstance(
                    node.func, ast.Attribute
                ):
                    continue
                attr = node.func.attr
                owner = node.func.value
                if (
                    attr in ("load", "loads")
                    and isinstance(owner, ast.Name)
                    and (owner.id in ("json", "_json"))
                ):
                    violations.append(f"{rel}:{node.lineno} {owner.id}.{attr}()")
                elif attr == "json" and not node.args and not node.keywords:
                    violations.append(f"{rel}:{node.lineno} *.json()")
    assert violations == []


def test_standalone_workers_catch_recursion_error() -> None:
    for rel in (
        "src/backend/integration/regex_worker.py",
        "src/backend/integration/ott_script_runner.py",
    ):
        assert "RecursionError" in (ROOT / rel).read_text(encoding="utf-8"), rel
