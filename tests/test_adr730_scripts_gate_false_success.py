"""ADR-730：scripts/ 门禁层假成功收口守卫。

探针实证（改前）：check_layering / check_dynamic_exec /
layering_runtime_guard 对空根、不存在根、文件当根全 exit 0 报通过，
语法错误文件静默跳过；packaging_inventory 零任务报「三任务一致」
exit 0、缺 Qt 翻译排除不查；regen_adr_index 无参数/拼错 exit 0、
--repo 缺值与零 ADR 裸崩、文件名与 H1 不一致和 2026-99-99 照收；
gen_version_manifest 空白版本 + 零资产签出空清单 exit 0；
debug_rule 两来源同给静默取文件、负上限照跑、未抓到 exit 0、
坏 JSON 裸抛；verify-framework.sh 根不存在继续跑、grep -P 在
BSD grep 上静默漏检断链。
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


layering = _load("check_layering_730", "scripts/check_layering.py")
dynamic = _load("check_dynamic_exec_730", "scripts/check_dynamic_exec.py")
guard = _load("layering_runtime_guard_730", "scripts/layering_runtime_guard.py")
inventory = _load("packaging_inventory_730", "scripts/packaging_inventory.py")
regen = _load("regen_adr_index_730", "scripts/regen_adr_index.py")
gen = _load("gen_version_manifest_730", "scripts/gen_version_manifest.py")
debug = _load("debug_rule_730", "scripts/debug_rule.py")


def _tree(tmp_path: Path, files: dict[str, str]) -> Path:
    backend = tmp_path / "src" / "backend"
    backend.mkdir(parents=True)
    for rel, text in files.items():
        path = backend / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


# ---- 静态/运行时门禁：零扫描与解析失败 ----


@pytest.mark.parametrize("mod", [layering, dynamic])
@pytest.mark.parametrize("kind", ["empty", "missing", "file"])
def test_gate_zero_scan_is_violation(mod, tmp_path, kind):
    root = {
        "empty": tmp_path,
        "missing": tmp_path / "nope",
        "file": REPO / "README.md",
    }[kind]
    violations = mod.check_tree(root)
    assert len(violations) == 1
    assert "未扫描到" in violations[0].message
    assert mod.main(["--root", str(root)]) == 1


@pytest.mark.parametrize("mod", [layering, dynamic])
def test_gate_syntax_error_file_is_violation(mod, tmp_path):
    root = _tree(tmp_path, {"presentation/broken.py": "def broken(:\n"})
    violations = mod.check_tree(root)
    assert any("无法解析" in v.message for v in violations)


def test_gate_clean_tree_still_passes(tmp_path):
    root = _tree(tmp_path, {"domain/ok.py": "x = 1\n"})
    assert layering.check_tree(root) == []
    assert dynamic.check_tree(root) == []


def test_runtime_guard_zero_modules_is_failure(tmp_path):
    violations, failures = guard.check_tree_imports(tmp_path)
    assert violations == []
    assert len(failures) == 1
    assert "未枚举到" in failures[0]
    assert guard.main(["--root", str(tmp_path)]) == 2


# ---- packaging_inventory ----


def _pack_root(tmp_path: Path, workflow: str) -> Path:
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "build-release.yml").write_text(
        workflow, encoding="utf-8"
    )
    (tmp_path / "resources").mkdir()
    (tmp_path / "resources" / "a.txt").write_text("a", encoding="utf-8")
    return tmp_path


_JOB = """  {name}:
    steps:
      - run: nuitka --include-data-dir=resources=resources {extra}
"""


def _workflow(*names: str, extra: str = "--noinclude-qt-translations") -> str:
    return "jobs:\n" + "".join(_JOB.format(name=n, extra=extra) for n in names)


def test_packaging_no_jobs_problems(tmp_path):
    report = inventory.build_inventory(_pack_root(tmp_path, "jobs:\n"))
    assert len(report["problems"]) == 3
    assert inventory.main(["--root", str(tmp_path)]) == 1


def test_packaging_missing_qt_translations_problem(tmp_path):
    wf = _workflow("build-linux", "build-windows", "build-macos", extra="")
    report = inventory.build_inventory(_pack_root(tmp_path, wf))
    assert sum("qt-translations" in p for p in report["problems"]) == 3
    assert inventory.main(["--root", str(tmp_path)]) == 1


def test_packaging_duplicate_job_problem(tmp_path):
    wf = _workflow("build-linux", "build-windows", "build-macos", "build-linux")
    report = inventory.build_inventory(_pack_root(tmp_path, wf))
    assert any("重名" in p for p in report["problems"])


def test_packaging_unknown_and_escape_problems(tmp_path):
    wf = _workflow("build-linux", "build-windows", "build-macos", "build-plan9")
    wf = wf.replace("resources=resources", "../outside=resources", 1)
    report = inventory.build_inventory(_pack_root(tmp_path, wf))
    assert any("未知打包任务" in p for p in report["problems"])
    assert any("逃逸" in p for p in report["problems"])


def test_packaging_clean_three_jobs_passes(tmp_path):
    wf = _workflow("build-linux", "build-windows", "build-macos")
    report = inventory.build_inventory(_pack_root(tmp_path, wf))
    assert report["problems"] == []
    assert inventory.main(["--root", str(tmp_path)]) == 0
    assert "三任务数据包含项一致" in inventory.format_report(report)


def test_packaging_missing_root_exit_2(tmp_path):
    assert inventory.main(["--root", str(tmp_path / "nope")]) == 2


# ---- regen_adr_index ----


@pytest.mark.parametrize(
    "argv", [[], ["--chek"], ["--check", "--apply"], ["--repo"], ["--check", "x"]]
)
def test_regen_strict_argv(argv):
    with pytest.raises(SystemExit) as excinfo:
        regen._parse_argv(argv)
    assert excinfo.value.code == 2


def test_regen_parse_argv_modes():
    assert regen._parse_argv(["--check"]) == "check"
    assert regen._parse_argv(["--apply"]) == "apply"


@pytest.mark.parametrize(
    "name,body,match",
    [
        (
            "999-foo.md",
            "# ADR-001: 标题\n<!-- 状态: accepted | 决策日期: 2026-01-01 -->\n",
            "mismatch",
        ),
        (
            "001-foo.md",
            "# ADR-001: 标题\n<!-- 状态: accepted | 决策日期: 2026-99-99 -->\n",
            "invalid date",
        ),
        (
            "001-foo.md",
            "# ADR-001: 标题 [x]\n<!-- 状态: accepted | 决策日期: 2026-01-01 -->\n",
            "contains",
        ),
    ],
)
def test_regen_parse_adr_rejects(tmp_path, name, body, match):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    with pytest.raises(AssertionError, match=match):
        regen.parse_adr(path)


def test_regen_collect_empty_rejected(tmp_path, monkeypatch):
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    monkeypatch.setattr(regen, "DECISIONS", decisions)
    with pytest.raises(AssertionError, match="no ADR files"):
        regen.collect()


# ---- gen_version_manifest ----


def _gen_env(monkeypatch):
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", "01" * 32)
    for key in ("UPDATE_VERSION", "UPDATE_ASSETS", "UPDATE_SHA256", "UPDATE_OUT"):
        monkeypatch.delenv(key, raising=False)


@pytest.mark.parametrize(
    "argv",
    [
        ["--version", " ", "--assets", ",", "--sha256", ","],
        [
            "--version",
            "v 1",
            "--assets",
            "a.zip=https://e.com/a.zip",
            "--sha256",
            "a.zip=" + "0" * 64,
        ],
        [
            "--version",
            "v1",
            "--assets",
            "../a.zip=https://e.com/a.zip",
            "--sha256",
            "../a.zip=" + "0" * 64,
        ],
        [
            "--version",
            "v1",
            "--assets",
            "a.zip=https://u:p@e.com/a.zip",
            "--sha256",
            "a.zip=" + "0" * 64,
        ],
        [
            "--version",
            "v1",
            "--assets",
            "a.zip=https://e.com/a.zip#frag",
            "--sha256",
            "a.zip=" + "0" * 64,
        ],
        [
            "--version",
            "v1",
            "--assets",
            "a.zip=https://e.com:99999/a.zip",
            "--sha256",
            "a.zip=" + "0" * 64,
        ],
    ],
)
def test_gen_rejects_false_success_inputs(monkeypatch, tmp_path, argv):
    _gen_env(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["gen", *argv, "--out", str(tmp_path / "v.json")])
    with pytest.raises(SystemExit) as excinfo:
        gen.main()
    assert excinfo.value.code == 1
    assert not (tmp_path / "v.json").exists()


def test_gen_rejects_wrong_key_prefix(monkeypatch):
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", "rsa:" + "01" * 32)
    with pytest.raises(SystemExit) as excinfo:
        gen._load_private_key()
    assert excinfo.value.code == 1


def test_gen_clean_input_still_signs(monkeypatch, tmp_path):
    _gen_env(monkeypatch)
    out = tmp_path / "v.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "gen",
            "--version",
            "v1.0.0",
            "--assets",
            "a.zip=https://e.com/a.zip",
            "--sha256",
            "a.zip=" + "0" * 64,
            "--out",
            str(out),
        ],
    )
    gen.main()
    assert out.is_file()


# ---- debug_rule ----


def _args(rule_file=None, rule_json=None):
    return argparse.Namespace(rule_file=rule_file, rule_json=rule_json)


def test_debug_both_sources_rejected(tmp_path):
    path = tmp_path / "r.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(str(path), "{}"))
    assert excinfo.value.code == 1


@pytest.mark.parametrize(
    "rule_json", ["{bad", '{"rule": {}, "rule_id": 5}', '{"rule": {}, "rule_id": " "}']
)
def test_debug_bad_rule_json_clean_exit(rule_json):
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_json=rule_json))
    assert excinfo.value.code == 1


@pytest.mark.parametrize("value", ["0", "-1", "x"])
def test_debug_positive_int(value):
    with pytest.raises(argparse.ArgumentTypeError):
        debug._positive_int(value)
    assert debug._positive_int("3") == 3


def test_debug_directory_as_rule_file_rejected(tmp_path):
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_file=str(tmp_path)))
    assert excinfo.value.code == 1


# ---- verify-framework.sh ----


@pytest.mark.parametrize("argv", [["/nonexistent-730"], [".", "extra"]])
def test_verify_framework_bad_root(argv):
    if sys.platform.startswith("win"):
        # Windows 的 bash 是 WSL 启动器、无发行版时直接报错，
        # verify-framework.sh 是 POSIX 开发门禁脚本（ADR-893）
        pytest.skip("Windows 无 POSIX bash，跳过 shell 门禁实跑")
    proc = subprocess.run(
        ["bash", "scripts/verify-framework.sh", *argv],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        env={**os.environ},
    )
    assert proc.returncode == 2


def test_verify_framework_no_grep_p():
    text = (REPO / "scripts/verify-framework.sh").read_text(encoding="utf-8")
    assert "grep -oP" not in text
