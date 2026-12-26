"""ADR-622：tools/ui_probe suite.py 目标测试收口。

范围：suite.py（66 句）；定向基线 --source=tools 实测 0%
（66 缺失 + 14 未走完弧，本轮先重测新鲜基线确认）。

生产代码一字未动：只加测试锁定一键验收编排（_run_stage /
main / __main__ 守卫）的全部进程内可测分支。

四组测试、两种手段（探针实测，非推测）：
- _run_stage 组：subprocess.run 用替身钉住——成功写盘回传 JSON、
  缺报告返回 stage_error；PYTHONPATH 有/无两弧、argv 三层各异、
  kwargs（cwd/timeout/capture_output/text/encoding/errors）逐项锁定。
- main() 跳过与路径组：全部跳过返回 0、--pretty 缩进、--out 绝对/
  相对（嵌套）落盘位置、generated_at 可解析、临时 workdir 事后删除
  （mkdtemp 包装记录路径与 prefix/dir）。
- main() 阶段与场景组：_run_stage / discover_scenarios /
  run_scenario_isolated / scan_tree 全部钉住——三层全过返回 0、
  场景 3 条混合（通过/步骤失败/装配失败）summary 计数、冒烟加载失败
  与 lint 发现走真实 build_ui_report 判 FAIL、stage_error 被插到
  failures 首位且截断 200 字。
- 守卫组：runpy.run_module(..., run_name="__main__") 跑
  `if __name__ == "__main__"` 弧（argv 全跳过 + tmp 仓 → SystemExit(0)；
  tmp 仓无 QML，真实 scan_tree 返回空表）。
"""

from __future__ import annotations

import json
import os
import runpy
import sys
import tempfile
import warnings
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.scenario as scenario_mod  # noqa: E402
import ui_probe.suite as suite_mod  # noqa: E402
from ui_probe.suite import _run_stage, main  # noqa: E402

_STAGE_ARGV = {
    "smoke": ["-m", "ui_probe.smoke", "--report"],
    "snapshot": ["-m", "ui_probe.snapshot", "--all", "--out"],
    "app_run": ["-m", "ui_probe.app_run", "--out"],
}

_OK_STAGE = {
    "smoke": {"targets": [{"target": "a.qml", "load_errors": [], "messages": []}]},
    "snapshot": {"targets": [{"target": "b.qml", "root": {"type": "Item"}}]},
    "app_run": {
        "window": {"visible": True, "width": 800, "height": 600},
        "tree": {"type": "Window"},
        "summary": {"errors": 0, "warnings": 0, "binding_loops": 0},
    },
}


@pytest.fixture(autouse=True)
def _tmp_repo_has_qml(tmp_path):
    """ADR-729：lint 扫到 0 个 QML 判未验收，tmp 仓须有真文件。"""
    qml = tmp_path / "src" / "qml" / "a.qml"
    qml.parent.mkdir(parents=True, exist_ok=True)
    qml.write_text("import QtQuick\nItem {}\n", encoding="utf-8")


_PASS_REPORT = {
    "name": "s-pass",
    "summary": {"failed": 0, "errors": 0, "warnings": 0, "binding_loops": 0},
    "setup_error": None,
    "steps": [{"status": "pass", "name": "step1"}],
}


def _install_stage_fake(monkeypatch, mapping):
    """把 _run_stage 钉成按名回传 mapping 的替身，并记录调用。"""
    calls: list[tuple[str, Path, Path]] = []

    def fake(name, repo_root, workdir):
        calls.append((name, repo_root, workdir))
        return mapping[name]

    monkeypatch.setattr(suite_mod, "_run_stage", fake)
    return calls


def _install_scenario_fakes(monkeypatch, reports):
    """把场景发现与执行钉成回传 reports 的替身。

    ADR-729 起零场景判未验收：传空表时替成一条通过报告，
    保持各测试原意（路径/格式/阶段编排）。
    """
    if not reports:
        reports = [dict(_PASS_REPORT)]
    paths = [Path(f"scn-{i}.yaml") for i in range(len(reports))]
    monkeypatch.setattr(scenario_mod, "discover_scenarios", lambda root: list(paths))
    monkeypatch.setattr(
        scenario_mod,
        "run_scenario_isolated",
        lambda path, root: reports[paths.index(path)],
    )
    return paths


def _record_mkdtemp(monkeypatch):
    """包装 tempfile.mkdtemp：记录每次调用的路径与 kwargs，仍走真实创建。"""
    orig = tempfile.mkdtemp
    recorded: dict = {}

    def recording(*args, **kwargs):
        path = orig(*args, **kwargs)
        recorded["path"] = path
        recorded["kwargs"] = kwargs
        return path

    monkeypatch.setattr(tempfile, "mkdtemp", recording)
    return recorded


def _read_report(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- _run_stage


@pytest.mark.parametrize("name", ["smoke", "snapshot", "app_run"])
def test_run_stage_success_returns_report(monkeypatch, tmp_path, capsys, name):
    """成功层：替身子进程写盘，_run_stage 回传解析后的 JSON。"""
    report = {"stage": name, "ok": True}
    seen: dict = {}

    def fake_run(argv, **kwargs):
        seen["argv"] = argv
        seen["kwargs"] = kwargs
        # out 在 --repo-root 之前：[python, *stage, out, --repo-root, root]
        Path(argv[-3]).write_text(json.dumps(report), encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(suite_mod.subprocess, "run", fake_run)
    monkeypatch.setenv("PYTHONPATH", "/existing-py-path")
    workdir = tmp_path / "wd"
    workdir.mkdir()

    got = _run_stage(name, tmp_path, workdir)

    assert got == report
    argv = seen["argv"]
    assert argv[0] == sys.executable
    assert argv[1 : 1 + len(_STAGE_ARGV[name])] == _STAGE_ARGV[name]
    assert argv[-2:] == ["--repo-root", str(tmp_path)]
    assert argv[1 + len(_STAGE_ARGV[name])] == str(workdir / f"{name}.json")
    kwargs = seen["kwargs"]
    assert kwargs["capture_output"] is True
    assert kwargs["text"] is True
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["errors"] == "replace"
    assert kwargs["timeout"] == 900
    assert kwargs["cwd"] == str(tmp_path)
    assert kwargs["env"]["PYTHONPATH"].split(os.pathsep)[0] == str(tmp_path / "tools")
    assert kwargs["env"]["PYTHONPATH"].endswith("/existing-py-path")
    out, _ = capsys.readouterr()
    assert f"[{name}] ok -> {name}.json" in out


def test_run_stage_success_without_pythonpath(monkeypatch, tmp_path, capsys):
    """PYTHONPATH 未设置时 join 后 strip，不留尾部分隔符。"""
    seen: dict = {}

    def fake_run(argv, **kwargs):
        seen["env"] = kwargs["env"]
        Path(argv[-3]).write_text('{"ok": true}', encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(suite_mod.subprocess, "run", fake_run)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    workdir = tmp_path / "wd"
    workdir.mkdir()

    got = _run_stage("smoke", tmp_path, workdir)

    assert got == {"ok": True}
    assert seen["env"]["PYTHONPATH"] == str(tmp_path / "tools")


def test_run_stage_missing_report_returns_stage_error(monkeypatch, tmp_path, capsys):
    """无报告产出：stderr 打印 exit 与尾部，返回截断到 300 字的 stage_error。"""

    def fake_run(argv, **kwargs):
        return SimpleNamespace(returncode=3, stderr="E" * 4000)

    monkeypatch.setattr(suite_mod.subprocess, "run", fake_run)
    workdir = tmp_path / "wd"
    workdir.mkdir()

    got = _run_stage("smoke", tmp_path, workdir)

    assert got == {"stage_error": "exit=3: " + "E" * 300}
    _, err = capsys.readouterr()
    assert "无报告产出（exit=3）" in err
    assert err.count("E") == 1500


# ---------------------------------------------------------------- main：跳过与路径


def test_main_all_skipped_fails_verdict(monkeypatch, tmp_path, capsys):
    """全部跳过：三层与场景都不跑（ADR-729 起判未验收 FAIL），报告仍落盘。"""

    def strict_fake(name, repo_root, workdir):
        raise AssertionError(f"_run_stage 不应被调用：{name}")

    monkeypatch.setattr(suite_mod, "_run_stage", strict_fake)
    recorded = _record_mkdtemp(monkeypatch)

    rc = main(
        [
            "--repo-root",
            str(tmp_path),
            "--skip",
            "smoke",
            "--skip",
            "snapshot",
            "--skip",
            "app_run",
            "--skip",
            "scenarios",
        ]
    )

    assert rc == 1
    out = tmp_path / "ui_report.json"
    assert out.exists()
    # 非 --pretty：紧凑输出，单行、键后无空格。
    text = out.read_text(encoding="utf-8")
    assert text.count("\n") == 1
    assert '"schema":"ui-probe/report@1"' in text
    payload = _read_report(out)
    assert payload["schema"] == "ui-probe/report@1"
    assert payload["sections"] == {
        "smoke": None,
        "snapshot": None,
        "app_run": None,
        "scenarios": None,
        "lint": [],
    }
    assert payload["verdict"]["passed"] is False
    assert any("全部验收层被 --skip" in f for f in payload["verdict"]["failures"])
    datetime.fromisoformat(payload["generated_at"])
    assert recorded["kwargs"]["prefix"] == "ui-probe-suite-"
    assert recorded["kwargs"]["dir"] == str(Path.home())
    assert not Path(recorded["path"]).exists()
    captured = capsys.readouterr()
    assert "判定：FAIL（1 项问题）" in captured.out
    assert f"-> {out}" in captured.out


def test_main_pretty_indents_output(monkeypatch, tmp_path):
    """--pretty：输出 JSON 缩进 2 格。"""
    monkeypatch.setattr(suite_mod, "_run_stage", lambda *a: None)
    _install_scenario_fakes(monkeypatch, [])

    rc = main(
        [
            "--repo-root",
            str(tmp_path),
            "--skip",
            "smoke",
            "--skip",
            "snapshot",
            "--skip",
            "app_run",
            "--pretty",
        ]
    )

    assert rc == 0
    text = (tmp_path / "ui_report.json").read_text(encoding="utf-8")
    assert '\n  "schema": "ui-probe/report@1"' in text


def test_main_absolute_out_writes_there(monkeypatch, tmp_path):
    """--out 绝对路径：不拼 repo_root，直接落盘。"""
    monkeypatch.setattr(suite_mod, "_run_stage", lambda *a: None)
    _install_scenario_fakes(monkeypatch, [])
    target = tmp_path / "elsewhere" / "report.json"
    target.parent.mkdir()

    rc = main(
        [
            "--repo-root",
            str(tmp_path),
            "--skip",
            "smoke",
            "--skip",
            "snapshot",
            "--skip",
            "app_run",
            "--out",
            str(target),
        ]
    )

    assert rc == 0
    assert target.exists()
    assert not (tmp_path / "ui_report.json").exists()


def test_main_relative_out_under_repo_root(monkeypatch, tmp_path):
    """--out 相对路径：拼到 repo_root 下，不写当前工作目录。"""
    monkeypatch.setattr(suite_mod, "_run_stage", lambda *a: None)
    _install_scenario_fakes(monkeypatch, [])
    (tmp_path / "nested").mkdir()

    rc = main(
        [
            "--repo-root",
            str(tmp_path),
            "--skip",
            "smoke",
            "--skip",
            "snapshot",
            "--skip",
            "app_run",
            "--out",
            "nested/ui_report.json",
        ]
    )

    assert rc == 0
    assert (tmp_path / "nested" / "ui_report.json").exists()


# ---------------------------------------------------------------- main：阶段与场景


def test_main_all_stages_pass_returns_zero(monkeypatch, tmp_path, capsys):
    """三层全过 + 场景 1 条通过：返回 0，_run_stage 按 smoke/snapshot/app_run 顺序调用。"""
    calls = _install_stage_fake(monkeypatch, dict(_OK_STAGE))
    _install_scenario_fakes(monkeypatch, [])

    rc = main(["--repo-root", str(tmp_path)])

    assert rc == 0
    assert [c[0] for c in calls] == ["smoke", "snapshot", "app_run"]
    assert all(c[1] == tmp_path for c in calls)
    assert all(Path(c[2]).name.startswith("ui-probe-suite-") for c in calls)
    payload = _read_report(tmp_path / "ui_report.json")
    assert payload["sections"]["smoke"] == _OK_STAGE["smoke"]
    assert payload["sections"]["scenarios"]["summary"] == {
        "total": 1,
        "passed": 1,
        "failed": 0,
    }
    captured = capsys.readouterr()
    assert "[scenarios] ok -> 1/1 通过" in captured.out
    assert "[lint] 0 条（扫描 1 个 QML）" in captured.out


def test_main_scenarios_mixed_summary(monkeypatch, tmp_path, capsys):
    """场景 3 条混合：通过 1 / 步骤失败 1 / 装配失败 1，summary 计数与判 FAIL。"""
    _install_stage_fake(monkeypatch, dict(_OK_STAGE))
    reports = [
        {
            "name": "s-pass",
            "summary": {"failed": 0, "errors": 0, "warnings": 0, "binding_loops": 0},
            "setup_error": None,
            "steps": [{"status": "pass", "name": "step1"}],
        },
        {
            "name": "s-fail",
            "summary": {"failed": 1, "errors": 0, "warnings": 0, "binding_loops": 0},
            "setup_error": None,
            "steps": [{"status": "fail", "name": "step1", "detail": {}}],
        },
        {
            "name": "s-broken",
            "summary": {"failed": 0, "errors": 0, "warnings": 0, "binding_loops": 0},
            "setup_error": "装配炸了",
            "steps": [],
        },
    ]
    _install_scenario_fakes(monkeypatch, reports)

    rc = main(["--repo-root", str(tmp_path)])

    assert rc == 1
    payload = _read_report(tmp_path / "ui_report.json")
    assert payload["sections"]["scenarios"]["summary"] == {
        "total": 3,
        "passed": 1,
        "failed": 2,
    }
    assert any("场景 s-fail 步骤失败" in f for f in payload["verdict"]["failures"])
    assert any("场景 s-broken 装配失败" in f for f in payload["verdict"]["failures"])
    captured = capsys.readouterr()
    assert "[scenarios] ok -> 1/3 通过" in captured.out
    assert "判定：FAIL（2 项问题）" in captured.out
    assert "  - 场景 s-fail 步骤失败" in captured.out
    assert "  - 场景 s-broken 装配失败" in captured.out


def test_main_smoke_load_failure_fails_verdict(monkeypatch, tmp_path, capsys):
    """冒烟加载失败走真实 build_ui_report：failures 有冒烟行，返回 1。"""
    stages = dict(_OK_STAGE)
    stages["smoke"] = {
        "targets": [{"target": "a.qml", "load_errors": ["boom"], "messages": []}]
    }
    _install_stage_fake(monkeypatch, stages)
    _install_scenario_fakes(monkeypatch, [])

    rc = main(["--repo-root", str(tmp_path)])

    assert rc == 1
    payload = _read_report(tmp_path / "ui_report.json")
    assert payload["verdict"]["failures"] == ["冒烟加载失败：a.qml"]
    assert payload["verdict"]["passed"] is False
    captured = capsys.readouterr()
    assert "判定：FAIL（1 项问题）" in captured.out
    assert "  - 冒烟加载失败：a.qml" in captured.out


def test_main_stage_error_inserted_first(monkeypatch, tmp_path):
    """层未跑起来：stage_error 被插到 failures 首位，截断 200 字，返回 1。"""
    stages = dict(_OK_STAGE)
    stages["smoke"] = {"stage_error": "E" * 300}
    _install_stage_fake(monkeypatch, stages)
    _install_scenario_fakes(monkeypatch, [])

    rc = main(["--repo-root", str(tmp_path)])

    assert rc == 1
    payload = _read_report(tmp_path / "ui_report.json")
    assert payload["verdict"]["failures"][0] == "层 smoke 未跑起来：" + "E" * 200
    assert payload["verdict"]["passed"] is False


def test_main_lint_findings_fail_verdict(monkeypatch, tmp_path, capsys):
    """lint 发现走真实 build_ui_report：静态规则行进 failures，返回 1。"""
    _install_stage_fake(monkeypatch, dict(_OK_STAGE))
    _install_scenario_fakes(monkeypatch, [])
    monkeypatch.setattr(
        suite_mod,
        "scan_tree",
        lambda root: [
            {"file": "src/qml/x.qml", "line": 7, "message": "boom"},
        ],
    )

    rc = main(["--repo-root", str(tmp_path)])

    assert rc == 1
    payload = _read_report(tmp_path / "ui_report.json")
    assert payload["verdict"]["failures"] == ["静态规则：src/qml/x.qml:7 — boom"]
    captured = capsys.readouterr()
    assert "[lint] 1 条" in captured.out


# ---------------------------------------------------------------- __main__ 守卫


def test_main_guard_all_skipped_exits_one(monkeypatch, tmp_path):
    """__main__ 守卫：全跳过 argv → SystemExit(1)（ADR-729 未验收）。"""
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "suite",
            "--repo-root",
            str(tmp_path),
            "--out",
            str(tmp_path / "r.json"),
            "--skip",
            "smoke",
            "--skip",
            "snapshot",
            "--skip",
            "app_run",
            "--skip",
            "scenarios",
        ],
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_module("ui_probe.suite", run_name="__main__")
    assert excinfo.value.code == 1
    assert (tmp_path / "r.json").exists()
