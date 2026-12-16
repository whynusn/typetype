"""ADR-729：ui_probe 验收判定层假成功收口守卫。

ADR-726–728 收了场景同步点、交互落点与 DSL 形状；判定层
（build_ui_report 聚合 + suite 编排 + 各层 CLI 退出码）同类
假绿成组存在：什么都没跑判 PASS、空报告/零目标/零场景判
PASS、summary 说失败但明细为空判 PASS、步骤 skipped/error
状态判 PASS、子进程非零退出但写了干净报告判 PASS、全
--skip 判 PASS、lint 扫到 0 个文件判 PASS，各层 CLI 对
警告/绑定环/零目标/窗口不可见报 exit 0。

守卫口径：None = 显式跳过；提供了报告的层必须形状完整且
真的验收了东西；畸形形状记失败行不裸崩；退出码与判定层
同口径。合法子集（单层干净报告、lint 空表）仍判 PASS。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.app_run as app_run_mod  # noqa: E402
import ui_probe.scenario as scenario_mod  # noqa: E402
import ui_probe.smoke as smoke_mod  # noqa: E402
import ui_probe.snapshot as snapshot_mod  # noqa: E402
import ui_probe.suite as suite_mod  # noqa: E402
from ui_probe.lint import count_qml_files  # noqa: E402
from ui_probe.loader import LoadResult  # noqa: E402
from ui_probe.message_capture import CapturedMessage  # noqa: E402
from ui_probe.report import SmokeReport, build_report, build_ui_report  # noqa: E402

_OK_SMOKE = {
    "targets": [{"target": "a.qml", "ok": True, "load_errors": [], "messages": []}]
}
_OK_SNAPSHOT = {
    "targets": [{"target": "a.qml", "root": {"type": "Item"}, "load_errors": []}]
}
_OK_APP = {
    "window": {"visible": True, "width": 800, "height": 600},
    "tree": {"type": "Window"},
    "summary": {"errors": 0, "warnings": 0, "binding_loops": 0},
}
_OK_SCENARIOS = {
    "scenarios": [
        {
            "name": "s",
            "setup_error": None,
            "steps": [{"status": "pass", "name": "a"}],
            "summary": {"failed": 0, "errors": 0, "warnings": 0, "binding_loops": 0},
        }
    ],
    "summary": {"total": 1, "passed": 1, "failed": 0},
}


def _verdict(**kwargs):
    return build_ui_report(REPO_ROOT, **kwargs)["verdict"]


# ---------------------------------------------------------------- 合法子集仍过


@pytest.mark.parametrize(
    "kwargs",
    [
        {"smoke": _OK_SMOKE},
        {"snapshot": _OK_SNAPSHOT},
        {"app_run": _OK_APP},
        {"scenarios": _OK_SCENARIOS},
        {"lint": []},
        {
            "smoke": _OK_SMOKE,
            "snapshot": _OK_SNAPSHOT,
            "app_run": _OK_APP,
            "scenarios": _OK_SCENARIOS,
            "lint": [],
        },
        # stage_error 段由 suite 记 failures，判定层不重复报形状
        {"smoke": {"stage_error": "exit=1"}, "lint": []},
    ],
)
def test_clean_subset_passes(kwargs):
    if "stage_error" in str(kwargs):
        # stage_error 本身不由 build_ui_report 判失败（suite 负责）
        assert _verdict(**kwargs)["passed"] is True
    else:
        assert _verdict(**kwargs) == {"passed": True, "failures": []}


# ---------------------------------------------------------------- 假绿判 FAIL


@pytest.mark.parametrize(
    "kwargs",
    [
        {},  # 什么都没跑
        {"smoke": {}},
        {"smoke": {"targets": []}},
        {"smoke": {"targets": [], "summary": {"load_failed": 5, "warnings": 3}}},
        {"smoke": [{"targets": []}]},
        {"smoke": {"targets": {"a.qml": {}}}},
        {
            "smoke": {
                "targets": [
                    {"target": "a.qml", "ok": False, "load_errors": [], "messages": []}
                ]
            }
        },
        {"smoke": {"targets": [{"load_errors": [{"message": "x"}], "messages": []}]}},
        {
            "smoke": {
                "targets": [
                    {
                        "target": "a.qml",
                        "load_errors": [],
                        "messages": [
                            {"severity": "Warning", "message": "Binding loop"}
                        ],
                    }
                ]
            }
        },
        {
            "smoke": {
                "targets": [
                    {
                        "target": "a.qml",
                        "load_errors": [],
                        "messages": [{"severity": "shout", "message": "x"}],
                    }
                ]
            }
        },
        {
            "smoke": {
                "targets": [{"target": "a.qml", "load_errors": "boom", "messages": []}]
            }
        },
        {"snapshot": {"targets": []}},
        {"snapshot": {"targets": [], "summary": {"failed": 2}}},
        {
            "snapshot": {
                "targets": [
                    {
                        "target": "a.qml",
                        "root": {"type": "Item"},
                        "load_errors": [{"message": "x"}],
                    }
                ]
            }
        },
        {"snapshot": {"targets": [{"target": "a.qml", "root": False}]}},
        {"snapshot": {"targets": [{"target": "a.qml", "root": {}}]}},
        {"app_run": {}},
        {
            "app_run": {
                "window": {"visible": False, "width": 0, "height": 0},
                "tree": None,
                "summary": {"errors": 0, "warnings": 0, "binding_loops": 0},
            }
        },
        {
            "app_run": {
                "window": {"visible": True, "width": 800, "height": 600},
                "tree": {"type": "W"},
                "summary": {"errors": "0", "warnings": False, "binding_loops": None},
            }
        },
        {
            "app_run": {
                "window": {"visible": True, "width": 800, "height": 600},
                "tree": {"type": "W"},
                "summary": {},
            }
        },
        {"scenarios": {"scenarios": []}},
        {
            "scenarios": {
                "scenarios": [
                    {
                        "name": "s",
                        "setup_error": None,
                        "steps": [],
                        "summary": {"failed": 3},
                    }
                ]
            }
        },
        {
            "scenarios": {
                "scenarios": [
                    {
                        "name": "s",
                        "setup_error": None,
                        "steps": [
                            {"status": "skipped", "name": "a"},
                            {"status": "error", "name": "b"},
                        ],
                        "summary": {"failed": 0},
                    }
                ]
            }
        },
        {
            "scenarios": {
                "scenarios": [
                    {
                        "name": "s",
                        "setup_error": None,
                        "steps": [{"name": "a"}],
                        "summary": {},
                    }
                ]
            }
        },
        {
            "scenarios": {
                "scenarios": [_OK_SCENARIOS["scenarios"][0]],
                "summary": {"total": 5, "failed": 0},
            }
        },
        {
            "scenarios": {
                "scenarios": [_OK_SCENARIOS["scenarios"][0]],
                "summary": {"total": 1, "failed": 2},
            }
        },
        {"lint": [{"file": "a.qml"}]},
        {"lint": {"file": "a.qml"}},
        {"lint": ["boom"]},
    ],
)
def test_fake_green_fails(kwargs):
    verdict = _verdict(**kwargs)
    assert verdict["passed"] is False
    assert verdict["failures"]


def test_smoke_report_from_dict_shape():
    good = {
        "schema": "ui-probe/report@1",
        "repo_root": "/x",
        "targets": [],
        "summary": {},
    }
    assert SmokeReport.from_dict(good).targets == []
    for bad in [
        [],
        {},
        {**good, "schema": ""},
        {**good, "repo_root": None},
        {**good, "targets": {}},
        {**good, "targets": ["a.qml"]},
        {**good, "summary": []},
    ]:
        with pytest.raises(ValueError):
            SmokeReport.from_dict(bad)


def test_count_qml_files(tmp_path):
    assert count_qml_files(tmp_path) == 0
    qml = tmp_path / "src" / "qml" / "a.qml"
    qml.parent.mkdir(parents=True)
    qml.write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    assert count_qml_files(tmp_path) == 1


# ---------------------------------------------------------------- suite 编排


def _suite_repo(tmp_path: Path) -> Path:
    qml = tmp_path / "src" / "qml" / "a.qml"
    qml.parent.mkdir(parents=True)
    qml.write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    return tmp_path


def test_suite_unknown_skip_returns_2(tmp_path, capsys):
    rc = suite_mod.main(["--repo-root", str(_suite_repo(tmp_path)), "--skip", "smok"])
    assert rc == 2
    assert "未知的 --skip" in capsys.readouterr().err


def test_suite_all_skipped_fails(tmp_path):
    rc = suite_mod.main(
        [
            "--repo-root",
            str(_suite_repo(tmp_path)),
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
        ]
    )
    assert rc == 1
    payload = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert any("全部验收层被 --skip" in f for f in payload["verdict"]["failures"])


def test_suite_lint_zero_scanned_fails(tmp_path):
    rc = suite_mod.main(
        [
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
        ]
    )
    assert rc == 1
    payload = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert any("未扫描到任何 QML" in f for f in payload["verdict"]["failures"])


def _fake_stage_run(monkeypatch, *, report_text=None, returncode=0, stderr=""):
    def fake_run(argv, **kwargs):
        if report_text is not None:
            Path(argv[-3]).write_text(report_text, encoding="utf-8")
        return types.SimpleNamespace(returncode=returncode, stderr=stderr)

    monkeypatch.setattr(suite_mod.subprocess, "run", fake_run)


def test_run_stage_nonzero_exit_keeps_report_but_marks_error(monkeypatch, tmp_path):
    _fake_stage_run(
        monkeypatch,
        report_text=json.dumps(_OK_SMOKE),
        returncode=1,
        stderr="crashed after write",
    )
    got = suite_mod._run_stage("smoke", tmp_path, tmp_path)
    assert got["targets"] == _OK_SMOKE["targets"]
    assert "exit=1" in got["stage_error"]


@pytest.mark.parametrize("report_text", ["not json", "[1, 2]", '"text"'])
def test_run_stage_malformed_report_is_stage_error(monkeypatch, tmp_path, report_text):
    _fake_stage_run(monkeypatch, report_text=report_text)
    got = suite_mod._run_stage("smoke", tmp_path, tmp_path)
    assert "stage_error" in got


def test_run_stage_timeout_is_stage_error(monkeypatch, tmp_path):
    def fake_run(argv, **kwargs):
        raise subprocess.TimeoutExpired(cmd=argv, timeout=900)

    monkeypatch.setattr(suite_mod.subprocess, "run", fake_run)
    got = suite_mod._run_stage("smoke", tmp_path, tmp_path)
    assert got == {"stage_error": "timeout=900s"}


# ---------------------------------------------------------------- 各层 CLI 退出码


def _smoke_report_with(messages):
    return build_report(
        REPO_ROOT,
        [LoadResult(target="a.qml", ok=True, messages=messages)],
    )


def test_smoke_main_warnings_exit_1(monkeypatch):
    report = _smoke_report_with(
        [
            CapturedMessage(
                severity="warning", category="qml", message="w", file="", line=0
            )
        ]
    )
    monkeypatch.setattr(smoke_mod, "run_smoke", lambda *a, **k: (report, []))
    assert smoke_mod.main(["--repo-root", str(REPO_ROOT)]) == 1


def test_smoke_main_zero_targets_exit_1(monkeypatch):
    report = build_report(REPO_ROOT, [])
    monkeypatch.setattr(smoke_mod, "run_smoke", lambda *a, **k: (report, []))
    assert smoke_mod.main(["--repo-root", str(REPO_ROOT)]) == 1


def test_snapshot_main_bad_size_returns_2(tmp_path):
    assert (
        snapshot_mod.main(["--repo-root", str(tmp_path), "--all", "--root-width", "0"])
        == 2
    )


def test_app_run_main_negative_wait_returns_2():
    assert app_run_mod.main(["--wait-ms", "-1"]) == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"summary": {"errors": 0, "warnings": 1, "binding_loops": 0}},
        {"summary": {"errors": 0, "warnings": 0, "binding_loops": 1}},
        {"window": {"visible": False, "width": 800, "height": 600}},
        {"tree": None},
    ],
)
def test_app_run_main_exit_matches_verdict(monkeypatch, overrides):
    payload = {
        "window": {"visible": True, "width": 800, "height": 600},
        "tree": {"type": "Window"},
        "summary": {"errors": 0, "warnings": 0, "binding_loops": 0},
    }
    payload.update(overrides)
    seen = {}
    monkeypatch.setattr(app_run_mod, "run_app_probe", lambda *a, **k: payload)
    monkeypatch.setattr(app_run_mod, "dispose_owned_homes", lambda: None)
    monkeypatch.setattr(os, "_exit", lambda code: seen.setdefault("code", code))
    app_run_mod.main(["--repo-root", str(REPO_ROOT)])
    assert seen["code"] == 1


def test_scenario_main_noisy_summary_exit_1(monkeypatch, tmp_path):
    report = {
        "name": "s",
        "mode": "component",
        "setup_error": None,
        "steps": [{"status": "pass", "name": "a"}],
        "summary": {
            "steps": 1,
            "passed": 1,
            "failed": 0,
            "errors": 0,
            "warnings": 2,
            "binding_loops": 0,
        },
    }
    monkeypatch.setattr(scenario_mod, "run_scenario_file", lambda p, r: report)
    rc = scenario_mod.main(
        [
            "--repo-root",
            str(REPO_ROOT),
            "--scenario",
            str(tmp_path / "s.yaml"),
            "--in-process",
            "--out",
            str(tmp_path / "out.json"),
        ]
    )
    assert rc == 1


# ---------------------------------------------------------------- 场景隔离子进程


@pytest.fixture
def _isolated(monkeypatch, tmp_path):
    iso = tmp_path / "iso"
    iso.mkdir()
    monkeypatch.setattr(
        scenario_mod.tempfile
        if hasattr(scenario_mod, "tempfile")
        else __import__("tempfile"),
        "mkdtemp",
        lambda prefix, dir: str(iso),
    )
    import ui_probe.env as env_mod

    monkeypatch.setattr(env_mod, "create_isolated_home", lambda p: p / "home")
    monkeypatch.setattr(env_mod, "isolated_env", lambda home: {"HOME": str(home)})
    return iso


def _isolated_run(monkeypatch, tmp_path, *, payload_text, returncode=0, stderr=""):
    def fake_run(cmd, **kwargs):
        if payload_text is not None:
            Path(cmd[cmd.index("--out") + 1]).write_text(payload_text, encoding="utf-8")
        return types.SimpleNamespace(returncode=returncode, stderr=stderr)

    monkeypatch.setattr(subprocess, "run", fake_run)
    return scenario_mod.run_scenario_isolated(tmp_path / "demo.yaml", REPO_ROOT)


_PASS_REPORT = {
    "name": "demo",
    "mode": "component",
    "setup_error": None,
    "steps": [{"status": "pass", "name": "a"}],
    "messages": [],
    "summary": {
        "steps": 1,
        "passed": 1,
        "failed": 0,
        "errors": 0,
        "warnings": 0,
        "binding_loops": 0,
        "duration_ms": 0,
    },
}


def test_isolated_nonzero_exit_claiming_pass_is_setup_error(
    monkeypatch, _isolated, tmp_path
):
    got = _isolated_run(
        monkeypatch,
        tmp_path,
        payload_text=json.dumps({"scenarios": [_PASS_REPORT]}),
        returncode=1,
        stderr="segfault after write",
    )
    assert got["setup_error"]
    assert "非零退出" in got["setup_error"]


def test_isolated_nonzero_exit_with_failed_report_kept(
    monkeypatch, _isolated, tmp_path
):
    failed = {
        **_PASS_REPORT,
        "steps": [{"status": "fail", "name": "a"}],
        "summary": {**_PASS_REPORT["summary"], "passed": 0, "failed": 1},
    }
    got = _isolated_run(
        monkeypatch,
        tmp_path,
        payload_text=json.dumps({"scenarios": [failed]}),
        returncode=1,
    )
    assert got["setup_error"] is None
    assert got["summary"]["failed"] == 1


@pytest.mark.parametrize(
    "payload_text",
    [
        "not json",
        json.dumps({"scenarios": []}),
        json.dumps({"scenarios": [{"name": "x"}]}),
    ],
)
def test_isolated_malformed_report_is_setup_error(
    monkeypatch, _isolated, tmp_path, payload_text
):
    got = _isolated_run(monkeypatch, tmp_path, payload_text=payload_text)
    assert got["setup_error"]
    assert "报告不可读" in got["setup_error"]


def test_isolated_timeout_is_setup_error(monkeypatch, _isolated, tmp_path):
    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=180)

    monkeypatch.setattr(subprocess, "run", fake_run)
    got = scenario_mod.run_scenario_isolated(tmp_path / "demo.yaml", REPO_ROOT)
    assert got["setup_error"]
    assert "超时" in got["setup_error"]
