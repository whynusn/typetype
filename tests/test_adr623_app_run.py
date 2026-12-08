"""ADR-623：tools/ui_probe app_run.py 目标测试收口。

范围：app_run.py（66 句）；定向基线 --source=tools 实测 0%
（66 缺失 / 8 分支，本轮先重测新鲜基线确认）。

生产代码一字未动：只加测试锁定真机验收（run_app_probe / main /
__main__ 守卫）的全部进程内可测分支。真实客户端启动本身由
tests/ui_probe/test_app_run.py 在子进程里锁定，本轮只锁编排分支。

四组测试、两种手段（探针实测，非推测）：
- 替身组：run_app_probe 直调——假 main 模块（bootstrap/shutdown）、
  假 MessageCollector（消息可控、调用顺序可断言）、假 snapshot_node、
  假沙箱；覆盖 sys.path 两弧、隔离开/关、contentItem 有/无、事件循环
  零次/多次、bootstrap 抛错时 finally 卸载、消息汇总五计数。
- CLI 组：main() 直调——run_app_probe 钉住回传定型 payload；覆盖
  --out/--pretty/紧凑输出、打印/写盘两路、--no-isolate 与 --wait-ms /
  --platform 透传、错误 0/非 0 时 os._exit 码 0/1、退出前清理沙箱。
- 守卫组：runpy.run_module(..., run_name="__main__") 跑
  `if __name__ == "__main__"` 弧（argv 带 --no-isolate --wait-ms 0
  --out；假 main + 源模块级替身 + os._exit 钉住，免真机启动）。
"""

from __future__ import annotations

import json
import os
import runpy
import sys
import types
import warnings
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.app_run as app_run_mod  # noqa: E402
from ui_probe.app_run import main, run_app_probe  # noqa: E402
from ui_probe.message_capture import CapturedMessage  # noqa: E402


def _msg(severity: str, text: str) -> CapturedMessage:
    return CapturedMessage(
        severity=severity, category="qml", message=text, file="a.qml", line=1
    )


# ---------------------------------------------------------------------------
# 替身
# ---------------------------------------------------------------------------


class _FakeCollector:
    """替身 MessageCollector：消息可控，调用顺序可断言。"""

    instances: list["_FakeCollector"] = []

    def __init__(self) -> None:
        self.messages: list[CapturedMessage] = []
        self.calls: list[str] = []
        _FakeCollector.instances.append(self)

    def install(self) -> None:
        self.calls.append("install")

    def attach_log_sink(self) -> None:
        self.calls.append("attach_log_sink")

    def detach_log_sink(self) -> None:
        self.calls.append("detach_log_sink")

    def reinstall(self) -> None:
        self.calls.append("reinstall")

    def uninstall(self) -> None:
        self.calls.append("uninstall")


class _FakeApp:
    def __init__(self) -> None:
        self.process_events_calls: list[tuple] = []

    def processEvents(self, flags, ms: int) -> None:  # noqa: N802
        self.process_events_calls.append((flags, ms))


class _FakeWindow:
    """带 contentItem 的窗口（根节点是 contentItem 返回的子项）。"""

    def __init__(self, *, title="Typetype", width=1280.0, height=800.0) -> None:
        self._title = title
        self._width = width
        self._height = height
        self.child = object()

    def property(self, name: str):
        return self._title if name == "title" else None

    def width(self) -> float:
        return self._width

    def height(self) -> float:
        return self._height

    def isVisible(self) -> bool:  # noqa: N802
        return True

    def contentItem(self):
        return self.child


class _FakeWindowNoContent:
    """无 contentItem 的窗口（根节点就是窗口本身）。"""

    def __init__(self) -> None:
        self._title = None

    def property(self, name: str):
        return self._title if name == "title" else None

    def width(self) -> float:
        return 640.0

    def height(self) -> float:
        return 480.0

    def isVisible(self) -> bool:  # noqa: N802
        return False


class _FakeRuntime:
    def __init__(self, window) -> None:
        self.app = _FakeApp()
        self.window = types.SimpleNamespace(root_window=window)


class _FakeMain(types.ModuleType):
    """替身 main 模块：bootstrap/shutdown 可控，消息分两期注入。"""

    def __init__(
        self,
        *,
        window=None,
        bootstrap_messages=(),
        shutdown_messages=(),
        boom: bool = False,
    ) -> None:
        super().__init__("main")
        self._window = window if window is not None else _FakeWindow()
        self._bootstrap_messages = list(bootstrap_messages)
        self._shutdown_messages = list(shutdown_messages)
        self._boom = boom
        self.bootstrap_argv: list[str] | None = None
        self.shutdown_runtime = None
        self.runtime = _FakeRuntime(self._window)

    def bootstrap(self, argv=None):
        self.bootstrap_argv = list(argv) if argv is not None else None
        if self._boom:
            raise RuntimeError("boot boom")
        # bootstrap 期消息：采集器已装好，消息由此进（与真实行为同款）。
        _FakeCollector.instances[-1].messages.extend(self._bootstrap_messages)
        return self.runtime

    def shutdown(self, runtime) -> None:
        self.shutdown_runtime = runtime
        collector = _FakeCollector.instances[-1]
        collector.messages.extend(self._shutdown_messages)


@pytest.fixture
def fake_env(monkeypatch, tmp_path):
    """钉住 app_run 的外部依赖：采集器 / 快照 / 沙箱。返回记录字典。"""
    seen: dict = {"sandbox_calls": [], "snapshot_calls": [], "dispose_calls": 0}

    def _fake_snapshot(node, node_id, depth, options):
        seen["snapshot_calls"].append((node, node_id, depth, options.max_nodes))
        return {"type": "FakeRoot", "children": []}

    def _fake_sandbox(base=None):
        home = tmp_path / "fake-home"
        home.mkdir(exist_ok=True)
        seen["sandbox_calls"].append(home)
        return home

    def _fake_dispose():
        seen["dispose_calls"] += 1
        return 0

    monkeypatch.setattr(app_run_mod, "MessageCollector", _FakeCollector)
    monkeypatch.setattr(app_run_mod, "snapshot_node", _fake_snapshot)
    monkeypatch.setattr(app_run_mod, "enter_sandbox", _fake_sandbox)
    monkeypatch.setattr(app_run_mod, "dispose_owned_homes", _fake_dispose)
    return seen


def _install_fake_main(monkeypatch, fake_main: _FakeMain) -> None:
    monkeypatch.setitem(sys.modules, "main", fake_main)


# ---------------------------------------------------------------------------
# A 组：run_app_probe（替身运行时）
# ---------------------------------------------------------------------------


def test_run_app_probe_full_payload(monkeypatch, fake_env, tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    fake_main = _FakeMain(
        bootstrap_messages=[
            _msg("critical", "boom before shutdown"),
            _msg("warning", "Binding loop detected in X"),
            _msg("info", "just info"),
        ],
        shutdown_messages=[
            _msg("fatal", "QThread: Destroyed while thread is still running"),
            _msg("warning", "late warning"),
        ],
    )
    _install_fake_main(monkeypatch, fake_main)
    _FakeCollector.instances.clear()
    payload = run_app_probe(repo, wait_ms=0, platform="offscreen", max_nodes=6000)
    assert payload["schema"] == "ui-probe/app-run@1"
    assert payload["repo_root"] == str(repo.resolve())
    assert payload["platform"] == "offscreen"
    assert payload["wait_ms"] == 0
    assert payload["window"] == {
        "title": "Typetype",
        "width": 1280.0,
        "height": 800.0,
        "visible": True,
    }
    assert payload["isolation"] == {
        "isolated": True,
        "home": str(tmp_path / "fake-home"),
    }
    assert payload["tree"] == {"type": "FakeRoot", "children": []}
    assert [m["severity"] for m in payload["messages"]] == [
        "critical",
        "warning",
        "info",
        "fatal",
        "warning",
    ]
    assert payload["messages"][0]["message"] == "boom before shutdown"
    assert payload["summary"] == {
        "duration_ms": payload["summary"]["duration_ms"],
        "errors": 2,
        "warnings": 2,
        "binding_loops": 1,
        "errors_during_shutdown": 1,
        "warnings_during_shutdown": 1,
    }
    assert isinstance(payload["summary"]["duration_ms"], int)
    assert payload["summary"]["duration_ms"] >= 0
    # bootstrap 实参：argv[0] + -platform + 平台名。
    assert fake_main.bootstrap_argv == [sys.argv[0], "-platform", "offscreen"]
    assert fake_main.shutdown_runtime is fake_main.runtime
    # 快照拍的是 contentItem 返回的子项，不是窗口本身。
    node, node_id, depth, max_nodes = fake_env["snapshot_calls"][0]
    assert node is fake_main._window.child
    assert (node_id, depth, max_nodes) == ("0", 0, 6000)
    # 采集器调用顺序：装→挂 sink→（bootstrap）→摘 sink→重装→（退出）卸载。
    collector = _FakeCollector.instances[-1]
    assert collector.calls == [
        "install",
        "attach_log_sink",
        "detach_log_sink",
        "reinstall",
        "uninstall",
    ]
    assert len(fake_env["sandbox_calls"]) == 1
    # wait_ms=0：事件循环一次也不跑。
    assert fake_main.runtime.app.process_events_calls == []


def test_run_app_probe_wait_ms_runs_event_loop(monkeypatch, fake_env, tmp_path) -> None:
    fake_main = _FakeMain()
    _install_fake_main(monkeypatch, fake_main)
    payload = run_app_probe(tmp_path, wait_ms=60)
    assert payload["summary"]["errors"] == 0
    calls = fake_main.runtime.app.process_events_calls
    assert len(calls) >= 1
    for flags, ms in calls:
        assert flags == QEventLoop.ProcessEventsFlag.AllEvents
        assert ms == 50


def test_run_app_probe_no_isolate_skips_sandbox(
    monkeypatch, fake_env, tmp_path
) -> None:
    _install_fake_main(monkeypatch, _FakeMain())
    payload = run_app_probe(tmp_path, wait_ms=0, isolated=False)
    assert payload["isolation"] == {"isolated": False, "home": None}
    assert fake_env["sandbox_calls"] == []


def test_run_app_probe_window_without_content_item(
    monkeypatch, fake_env, tmp_path
) -> None:
    window = _FakeWindowNoContent()
    _install_fake_main(monkeypatch, _FakeMain(window=window))
    payload = run_app_probe(tmp_path, wait_ms=0)
    # title 为 None → ""；visible False；根节点就是窗口本身。
    assert payload["window"] == {
        "title": "",
        "width": 640.0,
        "height": 480.0,
        "visible": False,
    }
    node, _, _, _ = fake_env["snapshot_calls"][0]
    assert node is window


def test_run_app_probe_repo_root_already_on_syspath(
    monkeypatch, fake_env, tmp_path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.syspath_prepend(str(repo.resolve()))
    assert sys.path.count(str(repo.resolve())) == 1
    _install_fake_main(monkeypatch, _FakeMain())
    payload = run_app_probe(repo, wait_ms=0)
    assert payload["repo_root"] == str(repo.resolve())
    # 已在 sys.path 上：不再重复插入。
    assert sys.path.count(str(repo.resolve())) == 1


def test_run_app_probe_inserts_repo_root_on_syspath(
    monkeypatch, fake_env, tmp_path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    assert str(repo.resolve()) not in sys.path
    _install_fake_main(monkeypatch, _FakeMain())
    try:
        run_app_probe(repo, wait_ms=0)
        # 已插入 repo_root（且在首位）。
        assert sys.path[0] == str(repo.resolve())
    finally:
        if str(repo.resolve()) in sys.path:
            sys.path.remove(str(repo.resolve()))
    assert str(repo.resolve()) not in sys.path


def test_run_app_probe_bootstrap_failure_still_uninstalls(
    monkeypatch, fake_env, tmp_path
) -> None:
    _install_fake_main(monkeypatch, _FakeMain(boom=True))
    with pytest.raises(RuntimeError, match="boot boom"):
        run_app_probe(tmp_path, wait_ms=0)
    collector = _FakeCollector.instances[-1]
    # bootstrap 抛错：detach/reinstall 没跑到，finally 仍卸载。
    assert collector.calls == ["install", "attach_log_sink", "uninstall"]


def test_run_app_probe_shutdown_messages_slice(monkeypatch, fake_env, tmp_path) -> None:
    _install_fake_main(
        monkeypatch,
        _FakeMain(
            bootstrap_messages=[
                _msg("critical", "boom before shutdown"),
                _msg("warning", "Binding loop detected in X"),
                _msg("info", "just info"),
            ],
            shutdown_messages=[],
        ),
    )
    # shutdown 期不再追加：shutdown_messages 为空切片。
    payload = run_app_probe(tmp_path, wait_ms=0)
    assert payload["summary"] == {
        "duration_ms": payload["summary"]["duration_ms"],
        "errors": 1,
        "warnings": 1,
        "binding_loops": 1,
        "errors_during_shutdown": 0,
        "warnings_during_shutdown": 0,
    }


# ---------------------------------------------------------------------------
# B 组：main() CLI（run_app_probe 钉住）
# ---------------------------------------------------------------------------


def _canned_payload(*, errors: int) -> dict:
    return {
        "schema": "ui-probe/app-run@1",
        "repo_root": str(REPO_ROOT),
        "platform": "offscreen",
        "wait_ms": 0,
        "window": {"title": "T", "width": 1.0, "height": 1.0, "visible": True},
        "isolation": {"isolated": False, "home": None},
        "tree": {"type": "FakeRoot", "children": []},
        "messages": [],
        "summary": {
            "duration_ms": 12,
            "errors": errors,
            "warnings": 1,
            "binding_loops": 0,
            "errors_during_shutdown": 0,
            "warnings_during_shutdown": 0,
        },
    }


@pytest.fixture
def stub_exit(monkeypatch):
    seen: dict = {}
    monkeypatch.setattr(os, "_exit", lambda code: seen.setdefault("code", code))
    return seen


def test_main_out_pretty_writes_file_and_exits_0(
    monkeypatch, fake_env, stub_exit, tmp_path, capsys
) -> None:
    seen: dict = {}

    def _fake_run(*a, **k):
        seen["args"] = (a, k)
        return _canned_payload(errors=0)

    monkeypatch.setattr(app_run_mod, "run_app_probe", _fake_run)
    out = tmp_path / "app_report.json"
    main(
        [
            "--repo-root",
            str(tmp_path),
            "--out",
            str(out),
            "--wait-ms",
            "250",
            "--platform",
            "minimal",
            "--pretty",
        ]
    )
    assert stub_exit["code"] == 0
    assert fake_env["dispose_calls"] == 1
    text = out.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert '\n  "schema": "ui-probe/app-run@1"' in text
    assert json.loads(text)["summary"]["errors"] == 0
    assert (
        "真机验收：错误 0，警告 1，绑定环 0，耗时 12ms -> " in capsys.readouterr().out
    )
    args, kwargs = seen["args"]
    assert args[0] == tmp_path.resolve()
    assert kwargs == {"wait_ms": 250, "platform": "minimal", "isolated": True}


def test_main_out_compact_single_line_and_exits_1(
    monkeypatch, fake_env, stub_exit, tmp_path
) -> None:
    monkeypatch.setattr(
        app_run_mod, "run_app_probe", lambda *a, **k: _canned_payload(errors=2)
    )
    out = tmp_path / "app_report.json"
    main(["--repo-root", str(tmp_path), "--out", str(out)])
    assert stub_exit["code"] == 1
    assert fake_env["dispose_calls"] == 1
    text = out.read_text(encoding="utf-8")
    # 紧凑输出恰好一个换行（文末），且键后无空格。
    assert text.count("\n") == 1
    assert '"schema":"ui-probe/app-run@1"' in text
    assert json.loads(text)["summary"]["errors"] == 2


def test_main_prints_json_without_out(monkeypatch, fake_env, stub_exit, capsys) -> None:
    monkeypatch.setattr(
        app_run_mod, "run_app_probe", lambda *a, **k: _canned_payload(errors=0)
    )
    main(["--repo-root", str(REPO_ROOT)])
    assert stub_exit["code"] == 0
    printed = capsys.readouterr().out
    assert json.loads(printed)["schema"] == "ui-probe/app-run@1"
    assert "真机验收" not in printed


def test_main_no_isolate_passes_through(monkeypatch, fake_env, stub_exit) -> None:
    seen: dict = {}

    def _fake_run(*a, **k):
        seen["kwargs"] = k
        return _canned_payload(errors=0)

    monkeypatch.setattr(app_run_mod, "run_app_probe", _fake_run)
    main(["--repo-root", str(REPO_ROOT), "--no-isolate"])
    assert seen["kwargs"]["isolated"] is False
    assert stub_exit["code"] == 0


def test_main_default_repo_root_is_cwd(
    monkeypatch, fake_env, stub_exit, tmp_path
) -> None:
    seen: dict = {}

    def _fake_run(*a, **k):
        seen["args"] = a
        seen["kwargs"] = k
        return _canned_payload(errors=0)

    monkeypatch.setattr(app_run_mod, "run_app_probe", _fake_run)
    monkeypatch.chdir(tmp_path)
    main([])
    assert seen["args"][0] == tmp_path.resolve()
    assert seen["kwargs"] == {
        "wait_ms": 1500,
        "platform": "offscreen",
        "isolated": True,
    }
    assert stub_exit["code"] == 0


# ---------------------------------------------------------------------------
# C 组：__main__ 守卫
# ---------------------------------------------------------------------------


def test_module_main_guard_runs_app_run(monkeypatch, tmp_path) -> None:
    import ui_probe.env as env_mod
    import ui_probe.message_capture as mc_mod
    import ui_probe.snapshot as snap_mod

    fake_main = _FakeMain()
    _install_fake_main(monkeypatch, fake_main)
    monkeypatch.setattr(mc_mod, "MessageCollector", _FakeCollector)
    monkeypatch.setattr(
        snap_mod, "snapshot_node", lambda node, nid, depth, options: {"type": "G"}
    )
    home = tmp_path / "guard-home"
    monkeypatch.setattr(env_mod, "enter_sandbox", lambda base=None: home)
    dispose_seen: dict = {"n": 0}
    monkeypatch.setattr(
        env_mod, "dispose_owned_homes", lambda: dispose_seen.__setitem__("n", 1) or 0
    )
    exit_seen: dict = {}
    monkeypatch.setattr(os, "_exit", lambda code: exit_seen.setdefault("code", code))
    out = tmp_path / "app_report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "app_run",
            "--repo-root",
            str(tmp_path),
            "--no-isolate",
            "--wait-ms",
            "0",
            "--out",
            str(out),
        ],
    )
    # runpy 以 __main__ 重跑已导入的模块时 CPython 会发 RuntimeWarning
    # （sys.modules 里已有 ui_probe.app_run）：行为本身就是被测对象，
    # 警告无信息量，在此屏蔽，免得全量跑多一条新警告（ADR-621 同款）。
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        runpy.run_module("ui_probe.app_run", run_name="__main__")
    assert exit_seen["code"] == 0
    assert dispose_seen["n"] == 1
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema"] == "ui-probe/app-run@1"
    assert data["isolation"] == {"isolated": False, "home": None}
    assert data["tree"] == {"type": "G"}
    assert data["summary"]["errors"] == 0
