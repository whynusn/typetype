"""ADR-892：Windows CI 收口（一）——失败不再被超时掩盖。

2026-12-20 PR #55 head de66b73 Windows 双事件被取消：
测试本体 34 分钟跑完（14348 passed / 242 failed /
5 error），失败摘要却逐例倾倒整份 QML 源码 repr，
日志 85MB 以约 0.6MB/分钟刷出，58 分钟未刷完即撞
90 分钟 job 超时。另有 103 例 setup/teardown ERROR：
参数化把整份 QML 源码当参数，nodeid 数万字符，
pytest 写 PYTEST_CURRENT_TEST 环境变量时超 Windows
32767 字符上限。本轮先收口掩盖层与最大两类根因：
CI 摘要改 --tb=short、超长参数 id 短化、分层检查器
路径 POSIX 化、导入测试 file URL 转换走单点。
其余 Windows 失败（路径分隔符断言、CRLF、POSIX
专属功能未门控等）留待后续轮次逐类收口。
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_check_layering():
    spec = importlib.util.spec_from_file_location(
        "check_layering_adr892", ROOT / "scripts" / "check_layering.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_long_parametrize_ids_are_shortened() -> None:
    tree = ast.parse((ROOT / "tests" / "conftest.py").read_text(encoding="utf-8"))
    func = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "pytest_make_parametrize_id"
    )
    namespace: dict = {}
    exec(
        compile(ast.Module(body=[func], type_ignores=[]), "conftest", "exec"), namespace
    )
    hook = namespace["pytest_make_parametrize_id"]
    long_id = hook(None, "x" * 100_000, "source")
    assert long_id is not None and len(long_id) < 64
    assert hook(None, "x" * 100_000, "source") == long_id
    assert hook(None, "y" * 100_000, "source") != long_id
    assert hook(None, b"z" * 1000, "blob") is not None
    assert hook(None, "short", "name") is None
    assert hook(None, 42, "n") is None


def test_layering_sites_use_posix_relative_paths() -> None:
    module = _load_check_layering()
    sites = module.list_dynamic_import_sites(ROOT)
    assert sites, "真实树应有已登记的非字面量动态导入站点"
    for rel, _qualname, _lineno, _literal in sites:
        assert "\\" not in rel, rel
    assert module.check_dynamic_import_sites(ROOT) == []


def test_layering_violation_display_uses_posix(tmp_path: Path) -> None:
    module = _load_check_layering()
    backend = tmp_path / "src" / "backend"
    dirty = backend / "presentation" / "adapters" / "a.py"
    dirty.parent.mkdir(parents=True)
    dirty.write_text(
        "import importlib\nimportlib.import_module(name)\n", encoding="utf-8"
    )
    violations = module.check_dynamic_import_sites(tmp_path)
    assert len(violations) == 1
    assert "src/backend/presentation/adapters/a.py" in str(violations[0])
    assert "\\" not in violations[0].file


def test_no_naive_file_url_strip_in_tests() -> None:
    naive = ('replace("file://"', 'removeprefix("file://"')
    offenders = []
    for path in sorted((ROOT / "tests").glob("*.py")):
        if path.name == Path(__file__).name:
            continue
        text = path.read_text(encoding="utf-8")
        if any(pattern in text for pattern in naive):
            offenders.append(path.name)
    assert offenders == []


def test_file_url_to_path_windows_drive() -> None:
    from src.backend.utils.import_expand import file_url_to_path

    assert file_url_to_path("file:///C:/a%20b/c.txt") == "C:/a b/c.txt"
    assert file_url_to_path("file:///tmp/a.txt") == "/tmp/a.txt"
