"""ADR-492：分层门禁进 CI + 动态导入封口。

ADR-491 落地的门禁只在本地手动跑（或随全量测试间接跑）：有人顺手
写出跨层直引，CI 要等到重型多平台测试跑完才变红；且门禁只扫静态
``import``，``importlib.import_module("backend.…")`` / ``__import__`` 字面
量可以绕过 AST 导入扫描。本轮把两处口子封死：

- ``.github/workflows/ci.yml`` 新增无依赖的 ``layering`` job（只跑
  ``python3 scripts/check_layering.py``，与 ``docs-index`` job 同款），
  push / PR 到 main、develop、dev/overhaul 时先于重型测试跑。
- ``scripts/check_layering.py`` 新增动态导入规则：首参为字符串字面量
  的 ``import_module`` / ``__import__`` 按字面量指向的模块走与静态
  导入同一条判定；相对字面量按调用方所在包解析；变量名参数不拦截
  （沙箱 runner 的受限 ``__import__(name, ...)`` 只放行白名单模块）。

静态契约在改前 HEAD 上必红：本文件合成小树断言动态导入违规必抓、
变量名参数与第三方动态导入必放行；CI 契约以“去 job 文本必红”的
helper 负例锁死（真实 ci.yml 含 layering job，去掉即判 False）。
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_layering.py"
_spec = importlib.util.spec_from_file_location("check_layering", _SCRIPT)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
sys.modules["check_layering"] = _mod  # dataclasses 要经 sys.modules 解析字段类型
_spec.loader.exec_module(_mod)
check_tree = _mod.check_tree

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CI_YML = _REPO_ROOT / ".github" / "workflows" / "ci.yml"


def _write_tree(root: Path, files: dict[str, str]) -> Path:
    backend = root / "src" / "backend"
    for rel, text in files.items():
        path = backend / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def _ci_layering_job(text: str) -> str | None:
    """ci.yml 文本 -> layering job 块；无此 job 返回 None。

    按 job 名缩进解析：从 ``"  layering:"`` 行起，到下一个同级
    ``"  <name>:"`` 行为止（或文件尾）。不断言 YAML 语义，只断言
    job 在位且跑门禁脚本——与 docs-index job 同款的文本契约。
    """
    lines = text.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line == "  layering:"),
        None,
    )
    if start is None:
        return None
    end = next(
        (
            i
            for i, line in enumerate(lines[start + 1 :], start + 1)
            if line.startswith("  ")
            and not line.startswith("   ")
            and line.endswith(":")
        ),
        len(lines),
    )
    return "\n".join(lines[start:end])


def test_checker_flags_dynamic_import_module_literal(tmp_path: Path) -> None:
    """import_module("backend.integration.…") 字面量按静态导入同一规则判违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return importlib.import_module("backend.integration.b")
                """,
            "integration/b.py": "B = 1\n",
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert "integration.b" in str(violations[0])


def test_checker_flags_dunder_import_literal(tmp_path: Path) -> None:
    """__import__("src.backend.integration.…") 字面量同样判违规。"""
    root = _write_tree(
        tmp_path,
        {
            "workers/w.py": """
                def load():
                    return __import__("src.backend.integration.b")
                """,
            "integration/b.py": "B = 1\n",
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "workers -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])


def test_checker_flags_relative_dynamic_import(tmp_path: Path) -> None:
    """相对动态导入 "..integration.b" 按调用方所在包解析后判违规。"""
    root = _write_tree(
        tmp_path,
        {
            "workers/w.py": """
                import importlib
                def load():
                    return importlib.import_module("..integration.b", __package__)
                """,
            "integration/b.py": "B = 1\n",
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "workers -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])


def test_checker_ignores_variable_and_third_party_dynamic_imports(
    tmp_path: Path,
) -> None:
    """变量名参数与第三方动态导入不拦截：沙箱形态与标准库调用全过。"""
    root = _write_tree(
        tmp_path,
        {
            # 沙箱 runner 的受限 __import__(name, ...) 形态：只接受变量名。
            "integration/ott_script_runner.py": """
                def _make_safe_import():
                    def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
                        return __import__(name, globals, locals, fromlist, level)
                    return _safe_import
                """,
            "presentation/adapters/update_adapter.py": """
                from importlib.metadata import version as _pkg_version
                def _version():
                    return _pkg_version("typetype")
                """,
            "workers/w.py": """
                import importlib
                def load():
                    return importlib.import_module("httpx")
                """,
        },
    )
    assert check_tree(root) == []


def test_checker_allows_dynamic_import_of_port_and_leaf(tmp_path: Path) -> None:
    """动态导入 Port 与叶子模块是合法边（与静态导入同一口径）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    mod = importlib.import_module("backend.ports.x")
                    leaf = importlib.import_module("backend.config.runtime_config")
                    return mod, leaf
                """,
            "ports/x.py": "X = 1\n",
            "config/runtime_config.py": "R = 1\n",
        },
    )
    assert check_tree(root) == []


def test_real_tree_has_no_layering_violations_including_dynamic() -> None:
    """全量断言：真实 src/backend 树零违规（静态导入 + 动态导入同扫）。"""
    assert check_tree(_REPO_ROOT) == []


def test_ci_has_layering_job_running_gate_script() -> None:
    """CI 契约：layering job 在位、跑门禁脚本、且无依赖安装（快速门禁）。"""
    text = _CI_YML.read_text(encoding="utf-8")
    job = _ci_layering_job(text)
    assert job is not None
    assert "python3 scripts/check_layering.py" in job
    assert "uv sync" not in job
    assert "uv run" not in job


def test_ci_job_helper_rejects_text_without_layering_job() -> None:
    """helper 负例：去掉 layering job 的 ci.yml 文本必判无 job（防契约空转）。"""
    text = _CI_YML.read_text(encoding="utf-8")
    assert _ci_layering_job(text) is not None
    stripped = text.replace("  layering:\n", "  removed:\n")
    assert _ci_layering_job(stripped) is None
    assert _ci_layering_job("name: CI\n") is None


def test_checker_cli_exit_codes_real_tree_and_dynamic_dirty_tree(
    tmp_path: Path,
) -> None:
    """脚本入口：真实树 exit 0；含动态导入违规的合成树 exit 1 且报动态导入。"""
    script = _REPO_ROOT / "scripts" / "check_layering.py"
    ok = subprocess.run(
        [sys.executable, str(script), "--root", str(_REPO_ROOT)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert ok.returncode == 0, ok.stdout
    assert "分层规则通过" in ok.stdout
    dirty = _write_tree(
        tmp_path / "dirty",
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return importlib.import_module("backend.integration.b")
                """,
            "integration/b.py": "B = 1\n",
        },
    )
    bad = subprocess.run(
        [sys.executable, str(script), "--root", str(dirty)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert bad.returncode == 1
    assert "presentation -> integration" in bad.stdout
    assert "动态导入" in bad.stdout
