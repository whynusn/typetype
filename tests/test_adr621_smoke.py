"""ADR-621：tools/ui_probe smoke.py 目标测试收口。

范围：smoke.py（96 句）；定向基线 --source=tools 实测 28%
（67 缺失 + 3 未走完弧，本轮先重测新鲜基线确认）。

生产代码一字未动：只加测试锁定冒烟运行器（_singleton_files /
discover_targets / run_smoke / run_selfcheck / main / __main__ 守卫）
的全部进程内可测分支。

六组测试、三种手段（探针实测，非推测）：
- 纯单元组：_singleton_files / discover_targets 直测——真仓 singleton
  命中与排除、tmp 假仓 qmldir 匹配与不匹配行、空仓。
- 真实组：run_smoke / run_selfcheck / main() 直调真实 OffscreenHarness
  （ADR-619/620 同款）：discover_targets 用 monkeypatch 钉住，只跑
  仓库根临时小 QML（tiny / 绑定环 / 坏 QML），免得全量扫仓；fixture
  注入、stale key 警告、verbose 三档打印（ok/FAIL/错误/警告消息）、
  自检真环捕获、main() 端到端写报告。
- 替身组：run_smoke / run_selfcheck 的分支逻辑用替身 harness 覆盖——
  verbose 的 fixture 备注与 severity 过滤、load 抛错时 finally 关
  harness、自检两条失败弧（加载失败 / 无环），确定性且不碰 Qt。
- CLI 组：main() 直调——--selfcheck-loop 委托、--fixtures 透传、
  --report 写盘、失败返回 1 / 全过返回 0。
- 守卫组：runpy.run_module(..., run_name="__main__") 跑
  `if __name__ == "__main__"` 弧（argv 带 --selfcheck-loop → SystemExit(0)；
  无目标 argv 在 smoke 上不可行：run_smoke 会对 tmp 仓构造 harness
  解析不存在的 bridge.py，见决策记录）。
"""

from __future__ import annotations

import json
import runpy
import sys
import warnings
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.smoke as smoke_mod  # noqa: E402
from ui_probe.loader import LoadResult  # noqa: E402
from ui_probe.message_capture import CapturedMessage  # noqa: E402
from ui_probe.report import build_report  # noqa: E402
from ui_probe.smoke import (  # noqa: E402
    _singleton_files,
    discover_targets,
    main,
    run_selfcheck,
    run_smoke,
)

_TINY_QML = (
    'import QtQuick\nItem { property string label: "d"; width: 10; height: 10 }\n'
)
_LOOP_QML = (
    "import QtQuick 2.15\nQtObject {\n"
    "    property int a: b + 1\n"
    "    property int b: a + 1\n"
    "}\n"
)
_BAD_QML = "import QtQuick\nItem { property string label: }\n"

_TINY_NAME = "ui-probe-adr621-tiny.qml"
_LOOP_NAME = "ui-probe-adr621-loop.qml"
_BAD_NAME = "ui-probe-adr621-bad.qml"


@pytest.fixture(scope="module")
def repo_qmls():
    """仓库根临时小 QML（tiny / 绑定环 / 坏 QML），用后删除。"""
    paths = {}
    for name, text in (
        (_TINY_NAME, _TINY_QML),
        (_LOOP_NAME, _LOOP_QML),
        (_BAD_NAME, _BAD_QML),
    ):
        p = REPO_ROOT / name
        p.write_text(text, encoding="utf-8")
        paths[name] = p
    yield paths
    for p in paths.values():
        p.unlink(missing_ok=True)


def _write_fixtures(tmp_path: Path, mapping: dict) -> Path:
    path = tmp_path / "fixtures.json"
    path.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
    return path


def _msg(severity: str, text: str) -> CapturedMessage:
    return CapturedMessage(
        severity=severity, category="qml", message=text, file="a.qml", line=1
    )


# ---------------------------------------------------------------------------
# A 组：_singleton_files / discover_targets（纯单元，无需 Qt 应用）
# ---------------------------------------------------------------------------


def test_singleton_files_finds_declared_singletons(tmp_path) -> None:
    qml_dir = tmp_path / "src/qml"
    qml_dir.mkdir(parents=True)
    (qml_dir / "qmldir").write_text(
        "module X\n"
        "singleton Foo 1.0 Sing.qml\n"
        "singleton OnlyTwo\n"
        "  singleton   Spaced  2.0  Spaced.qml  \n"
        "Type Bar 1.0 Bar.qml\n",
        encoding="utf-8",
    )
    sub = qml_dir / "sub"
    sub.mkdir()
    (sub / "qmldir").write_text("singleton Deep 1.0 Deep.qml\n", encoding="utf-8")
    assert _singleton_files(tmp_path) == {
        (qml_dir / "Sing.qml").resolve(),
        (qml_dir / "Spaced.qml").resolve(),
        (sub / "Deep.qml").resolve(),
    }


def test_singleton_files_empty_without_qmldir(tmp_path) -> None:
    assert _singleton_files(tmp_path) == set()
    qml_dir = tmp_path / "src/qml"
    qml_dir.mkdir(parents=True)
    (qml_dir / "qmldir").write_text(
        "module X\nType Bar 1.0 Bar.qml\n", encoding="utf-8"
    )
    assert _singleton_files(tmp_path) == set()


def test_discover_targets_real_repo_excludes_singletons() -> None:
    targets = discover_targets(REPO_ROOT)
    assert len(targets) > 100
    assert targets == sorted(targets)
    assert all(p.suffix == ".qml" for p in targets)
    # 实测：真仓目前没有任何 singleton 声明（全部 qmldir 均无 singleton
    # 行），故 discover 应返回 src/qml 下全部 .qml；排除逻辑本身由
    # test_discover_targets_tmp_tree_skips_singleton 的假仓锁定。
    assert _singleton_files(REPO_ROOT) == set()
    assert targets == sorted((REPO_ROOT / "src/qml").rglob("*.qml"))


def test_discover_targets_tmp_tree_skips_singleton(tmp_path) -> None:
    qml_dir = tmp_path / "src/qml"
    (qml_dir / "sub").mkdir(parents=True)
    for rel in ("a.qml", "sub/b.qml", "Sing.qml"):
        (qml_dir / rel).write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    (qml_dir / "qmldir").write_text(
        "module X\nsingleton Sing 1.0 Sing.qml\n", encoding="utf-8"
    )
    assert discover_targets(tmp_path) == [
        qml_dir / "a.qml",
        qml_dir / "sub/b.qml",
    ]
    assert discover_targets(tmp_path / "no-such-dir") == []


# ---------------------------------------------------------------------------
# B 组：run_smoke（真实 harness，discover_targets 钉住免全量扫仓）
# ---------------------------------------------------------------------------


def test_run_smoke_real_ok_and_bad_with_fixtures(
    monkeypatch, repo_qmls, tmp_path
) -> None:
    monkeypatch.setattr(
        smoke_mod,
        "discover_targets",
        lambda root: [repo_qmls[_TINY_NAME], repo_qmls[_BAD_NAME]],
    )
    fixtures = _write_fixtures(tmp_path, {_TINY_NAME: {"label": "from-fixture"}})
    report, results = run_smoke(REPO_ROOT, fixtures_path=fixtures)
    assert len(results) == 2
    tiny, bad = results
    assert tiny.ok is True
    assert tiny.fixtures == ["label"]
    assert tiny.target == _TINY_NAME
    assert bad.ok is False
    assert bad.load_errors
    assert bad.load_errors[0]["message"].startswith("Expected token")
    assert report.summary == {
        "total": 2,
        "load_failed": 1,
        "binding_loops": 0,
        "warnings": 0,
    }
    assert report.targets[0]["fixtures"] == ["label"]


def test_run_smoke_real_verbose_prints_all_branches(
    monkeypatch, repo_qmls, tmp_path, capsys
) -> None:
    monkeypatch.setattr(
        smoke_mod,
        "discover_targets",
        lambda root: [
            repo_qmls[_TINY_NAME],
            repo_qmls[_LOOP_NAME],
            repo_qmls[_BAD_NAME],
        ],
    )
    fixtures = _write_fixtures(tmp_path, {_TINY_NAME: {"label": "from-fixture"}})
    report, results = run_smoke(REPO_ROOT, verbose=True, fixtures_path=fixtures)
    err = capsys.readouterr().err
    assert f"[ok] {_TINY_NAME} [fixtures: label]" in err
    assert f"[ok] {_LOOP_NAME}" in err
    assert "warning: " in err and "Binding loop" in err
    assert f"[FAIL] {_BAD_NAME}" in err
    assert "error: Expected token" in err
    assert "警告：以下 fixture key" not in err
    assert report.summary["total"] == 3
    assert report.summary["load_failed"] == 1
    assert report.summary["binding_loops"] == 1
    assert report.summary["warnings"] == 1


def test_run_smoke_stale_fixture_key_warns(
    monkeypatch, repo_qmls, tmp_path, capsys
) -> None:
    monkeypatch.setattr(
        smoke_mod, "discover_targets", lambda root: [repo_qmls[_TINY_NAME]]
    )
    fixtures = _write_fixtures(
        tmp_path,
        {_TINY_NAME: {"label": "from-fixture"}, "src/qml/gone-adr621.qml": {}},
    )
    report, _ = run_smoke(REPO_ROOT, fixtures_path=fixtures)
    err = capsys.readouterr().err
    assert "警告：以下 fixture key" in err
    assert "src/qml/gone-adr621.qml" in err
    assert report.summary["total"] == 1


def test_run_smoke_real_default_fixtures_path_warns_stale(
    monkeypatch, repo_qmls, capsys
) -> None:
    # fixtures_path=None 时走默认 tools/ui_probe/fixtures.json（真仓文件，
    # 只有 src/qml/settings/FontManagerDialog.qml 一个 key）；钉住的
    # discover 只返回 tiny 目标，该 key 全 stale，应报警告。
    monkeypatch.setattr(
        smoke_mod, "discover_targets", lambda root: [repo_qmls[_TINY_NAME]]
    )
    report, _ = run_smoke(REPO_ROOT)
    err = capsys.readouterr().err
    assert "警告：以下 fixture key" in err
    assert "src/qml/settings/FontManagerDialog.qml" in err
    assert report.summary["total"] == 1


# ---------------------------------------------------------------------------
# C 组：run_smoke（替身 harness，确定性分支覆盖，不碰 Qt）
# ---------------------------------------------------------------------------


class _FakeHarness:
    """替身 OffscreenHarness：按目标名返回预制结果，记录 close。"""

    instances: list["_FakeHarness"] = []

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.closed = False
        self.loaded: list[Path] = []
        _FakeHarness.instances.append(self)

    def load(self, qml_path: Path, fixture_specs: dict | None = None) -> LoadResult:
        self.loaded.append(qml_path)
        if qml_path.name == "a.qml":
            return LoadResult(
                target="src/qml/a.qml",
                ok=True,
                fixtures=["label"],
                messages=[_msg("warning", "fake warning here")],
            )
        return LoadResult(
            target="src/qml/b.qml",
            ok=False,
            load_errors=[{"message": "boom", "line": 3, "column": 0}],
            messages=[_msg("info", "fake info must not print")],
        )

    def close(self) -> None:
        self.closed = True


def _tmp_repo_with_two_targets(tmp_path: Path) -> Path:
    qml_dir = tmp_path / "src/qml"
    qml_dir.mkdir(parents=True)
    for name in ("a.qml", "b.qml"):
        (qml_dir / name).write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    return tmp_path


def test_run_smoke_fake_harness_verbose_covers_prints(
    monkeypatch, tmp_path, capsys
) -> None:
    repo_root = _tmp_repo_with_two_targets(tmp_path)
    monkeypatch.setattr(smoke_mod, "OffscreenHarness", _FakeHarness)
    fixtures = _write_fixtures(tmp_path, {})
    report, results = run_smoke(repo_root, verbose=True, fixtures_path=fixtures)
    err = capsys.readouterr().err
    assert "[ok] src/qml/a.qml [fixtures: label]" in err
    assert "warning: fake warning here" in err
    assert "[FAIL] src/qml/b.qml" in err
    assert "error: boom (:3)" in err
    assert "fake info must not print" not in err
    assert report.summary == {
        "total": 2,
        "load_failed": 1,
        "binding_loops": 0,
        "warnings": 1,
    }
    harness = _FakeHarness.instances[-1]
    assert harness.closed is True
    assert harness.repo_root == repo_root.resolve()
    assert [p.name for p in harness.loaded] == ["a.qml", "b.qml"]


class _BoomHarness(_FakeHarness):
    def load(self, qml_path: Path, fixture_specs: dict | None = None) -> LoadResult:
        raise RuntimeError("load boom")


def test_run_smoke_fake_harness_close_on_load_error(monkeypatch, tmp_path) -> None:
    repo_root = _tmp_repo_with_two_targets(tmp_path)
    monkeypatch.setattr(smoke_mod, "OffscreenHarness", _BoomHarness)
    fixtures = _write_fixtures(tmp_path, {})
    with pytest.raises(RuntimeError, match="load boom"):
        run_smoke(repo_root, fixtures_path=fixtures)
    assert _BoomHarness.instances[-1].closed is True


def test_run_smoke_default_fixtures_path_uses_repo_default(
    monkeypatch, tmp_path
) -> None:
    repo_root = _tmp_repo_with_two_targets(tmp_path)
    monkeypatch.setattr(smoke_mod, "OffscreenHarness", _FakeHarness)
    report, _ = run_smoke(repo_root)
    assert report.summary["total"] == 2
    assert _FakeHarness.instances[-1].closed is True


# ---------------------------------------------------------------------------
# D 组：run_selfcheck
# ---------------------------------------------------------------------------


def test_run_selfcheck_real_detects_loop(capsys) -> None:
    assert run_selfcheck(REPO_ROOT) == 0
    assert "自检通过" in capsys.readouterr().out


class _SelfcheckFailHarness(_FakeHarness):
    def load(self, qml_path: Path, fixture_specs: dict | None = None) -> LoadResult:
        return LoadResult(
            target="loop_probe.qml",
            ok=False,
            load_errors=[{"message": "boom", "line": 1, "column": 0}],
        )


def test_run_selfcheck_load_failure_returns_1(monkeypatch, capsys) -> None:
    monkeypatch.setattr(smoke_mod, "OffscreenHarness", _SelfcheckFailHarness)
    assert run_selfcheck(REPO_ROOT) == 1
    assert "自检组件加载失败" in capsys.readouterr().err


class _SelfcheckNoLoopHarness(_FakeHarness):
    def load(self, qml_path: Path, fixture_specs: dict | None = None) -> LoadResult:
        return LoadResult(target="loop_probe.qml", ok=True, messages=[])


def test_run_selfcheck_no_loop_returns_1(monkeypatch, capsys) -> None:
    monkeypatch.setattr(smoke_mod, "OffscreenHarness", _SelfcheckNoLoopHarness)
    assert run_selfcheck(REPO_ROOT) == 1
    assert "已知绑定环未被检测到" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# E 组：main() CLI（run_smoke / run_selfcheck 钉住，免真仓扫仓）
# ---------------------------------------------------------------------------


def _canned_report(*, failed: bool) -> object:
    results = [
        LoadResult(
            target="a.qml",
            ok=False,
            load_errors=[{"message": "boom", "line": 2, "column": 5}],
        ),
        LoadResult(target="b.qml", ok=True),
    ]
    if not failed:
        results[0] = LoadResult(target="a.qml", ok=True)
    return build_report(REPO_ROOT, results)


def test_main_selfcheck_loop_delegates(monkeypatch) -> None:
    seen: dict = {}

    def _fake_selfcheck(root: Path) -> int:
        seen["root"] = root
        return 3

    monkeypatch.setattr(smoke_mod, "run_selfcheck", _fake_selfcheck)
    assert main(["--repo-root", str(REPO_ROOT), "--selfcheck-loop"]) == 3
    assert seen["root"] == REPO_ROOT.resolve()


def test_main_reports_and_returns_1_on_failures(monkeypatch, tmp_path, capsys) -> None:
    report = _canned_report(failed=True)
    monkeypatch.setattr(smoke_mod, "run_smoke", lambda *a, **k: (report, []))
    out = tmp_path / "ui_report.json"
    assert main(["--repo-root", str(REPO_ROOT), "--report", str(out)]) == 1
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema"] == "ui-probe/report@1"
    assert data["summary"]["total"] == 2
    assert data["summary"]["load_failed"] == 1
    printed = capsys.readouterr().out
    assert "ui-probe 冒烟：2 个目标，加载失败 1，绑定环 0，警告 0" in printed
    assert "  FAIL a.qml" in printed
    assert "boom (:2:5)" in printed


def test_main_returns_0_when_all_ok(monkeypatch, capsys) -> None:
    report = _canned_report(failed=False)
    monkeypatch.setattr(smoke_mod, "run_smoke", lambda *a, **k: (report, []))
    assert main(["--repo-root", str(REPO_ROOT)]) == 0
    printed = capsys.readouterr().out
    assert "ui-probe 冒烟：2 个目标，加载失败 0" in printed
    assert "FAIL" not in printed


def test_main_fixtures_arg_passed_through(monkeypatch, tmp_path) -> None:
    report = _canned_report(failed=False)
    seen: dict = {}

    def _fake_run_smoke(root, verbose=False, fixtures_path=None):
        seen["fixtures_path"] = fixtures_path
        return report, []

    monkeypatch.setattr(smoke_mod, "run_smoke", _fake_run_smoke)
    fx = tmp_path / "fx.json"
    fx.write_text("{}", encoding="utf-8")
    assert main(["--repo-root", str(REPO_ROOT), "--fixtures", str(fx)]) == 0
    assert seen["fixtures_path"] == fx.resolve()


def test_main_real_end_to_end(monkeypatch, repo_qmls, tmp_path, capsys) -> None:
    monkeypatch.setattr(
        smoke_mod, "discover_targets", lambda root: [repo_qmls[_TINY_NAME]]
    )
    out = tmp_path / "ui_report.json"
    assert main(["--repo-root", str(REPO_ROOT), "--report", str(out), "-v"]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["summary"] == {
        "total": 1,
        "load_failed": 0,
        "binding_loops": 0,
        "warnings": 0,
    }
    captured = capsys.readouterr()
    assert "ui-probe 冒烟：1 个目标" in captured.out
    assert f"[ok] {_TINY_NAME}" in captured.err


# ---------------------------------------------------------------------------
# F 组：__main__ 守卫
# ---------------------------------------------------------------------------


def test_module_main_guard_runs_selfcheck(monkeypatch) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["smoke", "--repo-root", str(REPO_ROOT), "--selfcheck-loop"],
    )
    # runpy 以 __main__ 重跑已导入的模块时 CPython 会发 RuntimeWarning
    # （sys.modules 里已有 ui_probe.smoke）：行为本身就是被测对象，
    # 警告无信息量，在此屏蔽，免得全量跑多一条新警告。
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as exc:
            runpy.run_module("ui_probe.smoke", run_name="__main__")
    assert exc.value.code == 0
