"""ADR-615：tools/ui_probe 四小文件目标测试收口。

范围：tools/ui_probe/lint.py + env.py + report.py + __init__.py
（全量 --source=tools,scripts 实测四者合计 236 句；__init__ 已由 ADR-614
的 reload 测试锁到 100%，本轮只补 lint / env / report 的剩余盲区）。

生产代码一字未动：只加测试锁定静态规则扫描、沙箱隔离与报告聚合。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ui_probe import env as env_mod  # noqa: E402
from ui_probe.env import (  # noqa: E402
    HOME_ENV,
    HOME_PREFIX,
    _ensure_atexit,
    create_isolated_home,
    dispose_owned_homes,
    enter_sandbox,
    isolated_env,
)
from ui_probe.lint import (  # noqa: E402
    _body_words,
    _parse_signal_defs,
    _strip_block_comments,
    scan_tree,
    scan_undeclared_signal_params,
    scan_undeclared_signal_params_tree,
    scan_window_attached_in_connections,
)
from ui_probe.loader import LoadResult  # noqa: E402
from ui_probe.message_capture import CapturedMessage  # noqa: E402
from ui_probe.report import (  # noqa: E402
    SmokeReport,
    build_report,
    build_ui_report,
    load_report,
)


# ------------------------------------------------------------------
# lint.py：Connections 内引用 Window 附加属性（正向发现）
# ------------------------------------------------------------------


def _write_qml(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


_CONNECTIONS_QML = """import QtQuick
Item {
    Connections {
        target: foo
        onClicked: {
            if (Window.window) console.log("x")
        }
    }
}
"""


def test_window_attached_in_connections_found(tmp_path):
    path = _write_qml(tmp_path, "a.qml", _CONNECTIONS_QML)
    findings = scan_window_attached_in_connections(path)
    assert len(findings) == 1
    f = findings[0]
    assert f["rule"] == "window-attached-in-connections"
    assert f["attached"] == "Window.window"
    assert f["file"] == str(path)
    assert "Window.window" in f["snippet"]


def test_window_attached_all_three_variants(tmp_path):
    text = """import QtQuick
Item {
    Connections {
        target: foo
        onClicked: {
            var a = Window.active
            var b = Window.visibility
            var c = Window.window
        }
    }
}
"""
    path = _write_qml(tmp_path, "b.qml", text)
    attached = [f["attached"] for f in scan_window_attached_in_connections(path)]
    assert attached == ["Window.active", "Window.visibility", "Window.window"]


def test_window_attached_qualified_connections_head(tmp_path):
    text = """import QtQuick
Item {
    QQC.Connections {
        target: foo
        onClicked: Window.window
    }
}
"""
    path = _write_qml(tmp_path, "c.qml", text)
    findings = scan_window_attached_in_connections(path)
    assert len(findings) == 1
    assert findings[0]["attached"] == "Window.window"


def test_window_attached_same_line_as_block_head(tmp_path):
    # 块头与引用同行、块未在本行闭合：处理完本行后栈内仍有 Connections，命中。
    text = """import QtQuick
Item {
    Connections { onClicked: Window.window
    }
}
"""
    path = _write_qml(tmp_path, "d.qml", text)
    assert len(scan_window_attached_in_connections(path)) == 1


def test_window_attached_fully_closed_single_line_not_flagged(tmp_path):
    # 已知局限：自包含单行 `Connections { ... }` 在本行处理完后栈已空，
    # 作用域判定取行处理之后的状态，故不命中（仓内无此写法，见 ADR-615）。
    text = """import QtQuick
Item {
    Connections { onClicked: Window.window }
}
"""
    path = _write_qml(tmp_path, "e.qml", text)
    assert scan_window_attached_in_connections(path) == []


def test_window_attached_outside_connections_not_flagged(tmp_path):
    text = """import QtQuick
Item {
    property var w: Window.window
    onClicked: Window.window
}
"""
    path = _write_qml(tmp_path, "f.qml", text)
    assert scan_window_attached_in_connections(path) == []


def test_window_attached_in_comment_not_flagged(tmp_path):
    text = """import QtQuick
Item {
    Connections {
        target: foo
        // onClicked: Window.window
        onClicked: console.log("ok")
    }
}
"""
    path = _write_qml(tmp_path, "g.qml", text)
    assert scan_window_attached_in_connections(path) == []


def test_window_attached_stray_close_brace_ignored(tmp_path):
    # 多余的 `}` 在栈空时不弹栈、不报错（`and stack` 的 False 弧）。
    text = """}
Item {
    Connections {
        target: foo
        onClicked: Window.window
    }
}
"""
    path = _write_qml(tmp_path, "h.qml", text)
    findings = scan_window_attached_in_connections(path)
    assert len(findings) == 1


def test_scan_tree_positive(tmp_path):
    (tmp_path / "src").mkdir()
    _write_qml(tmp_path / "src", "a.qml", _CONNECTIONS_QML)
    _write_qml(tmp_path / "src", "clean.qml", "import QtQuick\nItem {\n}\n")
    findings = scan_tree(tmp_path)
    assert len(findings) == 1
    assert findings[0]["attached"] == "Window.window"


# ------------------------------------------------------------------
# lint.py：未声明信号参数（正向发现 / 声明形式跳过 / 注释剔除）
# ------------------------------------------------------------------

_CLICKED_USES_MOUSE = """import QtQuick
Rectangle {
    onClicked: {
        console.log(mouse.x)
    }
}
"""


def test_undeclared_signal_param_found_via_qt_defaults(tmp_path):
    path = _write_qml(tmp_path, "r.qml", _CLICKED_USES_MOUSE)
    findings = scan_undeclared_signal_params(path, {})
    assert len(findings) == 1
    f = findings[0]
    assert f["rule"] == "undeclared-signal-param"
    assert f["signal"] == "onClicked"
    assert f["params"] == ["mouse"]
    assert f["line"] == 3


def test_undeclared_signal_param_found_via_custom_signal(tmp_path):
    text = """import QtQuick
MyComp {
    signal activated(string name)
    onActivated: {
        console.log(name)
    }
}
"""
    path = _write_qml(tmp_path, "MyComp.qml", text)
    type_signals = {"MyComp": _parse_signal_defs(path)}
    assert type_signals == {"MyComp": {"activated": ["name"]}}
    findings = scan_undeclared_signal_params(path, type_signals)
    assert len(findings) == 1
    assert findings[0]["params"] == ["name"]


def test_undeclared_signal_param_single_line_expression_body(tmp_path):
    path = _write_qml(
        tmp_path,
        "s.qml",
        "import QtQuick\nRectangle {\n    onClicked: console.log(mouse.x)\n}\n",
    )
    findings = scan_undeclared_signal_params(path, {})
    assert len(findings) == 1
    assert findings[0]["params"] == ["mouse"]


def test_undeclared_signal_param_unclosed_body_to_eof(tmp_path):
    # 处理函数体到文件尾仍未闭合：`while bal > 0 and j < len(lines)` 的
    # `j < len(lines)` False 弧，体照常收集、判定照常进行。
    text = (
        "import QtQuick\nRectangle {\n    onClicked: {\n        console.log(mouse.x)\n"
    )
    path = _write_qml(tmp_path, "t.qml", text)
    findings = scan_undeclared_signal_params(path, {})
    assert len(findings) == 1
    assert findings[0]["params"] == ["mouse"]


def test_undeclared_signal_param_declared_function_skipped(tmp_path):
    text = """import QtQuick
Rectangle {
    onClicked: function(mouse) { console.log(mouse.x) }
}
"""
    path = _write_qml(tmp_path, "u.qml", text)
    assert scan_undeclared_signal_params(path, {}) == []


def test_undeclared_signal_param_declared_arrow_skipped(tmp_path):
    text = """import QtQuick
Rectangle {
    onClicked: (mouse) => { console.log(mouse.x) }
}
"""
    path = _write_qml(tmp_path, "v.qml", text)
    assert scan_undeclared_signal_params(path, {}) == []


def test_undeclared_signal_param_unused_param_not_flagged(tmp_path):
    text = """import QtQuick
Rectangle {
    onClicked: {
        console.log("plain")
    }
}
"""
    path = _write_qml(tmp_path, "w.qml", text)
    assert scan_undeclared_signal_params(path, {}) == []


def test_undeclared_signal_param_handler_outside_type_block(tmp_path):
    # 处理函数不在任何类型块内：`hm and stack` 的 False 弧，直接跳过。
    text = "onClicked: {\n    console.log(mouse.x)\n}\n"
    path = _write_qml(tmp_path, "x.qml", text)
    assert scan_undeclared_signal_params(path, {}) == []


def test_body_words_block_comment_does_not_count(tmp_path):
    # 参数名只出现在块注释里：_strip_block_comments 把注释体置空，
    # 不得误报；同时覆盖 _blank 回调（单行与多行两种形态）。
    text = """import QtQuick
Rectangle {
    onClicked: {
        /* mouse.x is only mentioned here */
        console.log("plain")
    }
}
"""
    path = _write_qml(tmp_path, "y.qml", text)
    assert scan_undeclared_signal_params(path, {}) == []
    assert _strip_block_comments("a /* x\ny */ b") == "a     \n     b"
    assert _body_words("/* mouse */ console.log(1)") == {"console", "log"}


def test_scan_undeclared_signal_params_tree_positive(tmp_path):
    (tmp_path / "src").mkdir()
    _write_qml(tmp_path / "src", "r.qml", _CLICKED_USES_MOUSE)
    findings = scan_undeclared_signal_params_tree(tmp_path)
    assert len(findings) == 1
    assert findings[0]["signal"] == "onClicked"


# ------------------------------------------------------------------
# env.py：沙箱创建分支 / atexit / 清理
# ------------------------------------------------------------------


def test_ensure_atexit_registers_once(monkeypatch):
    # 与执行顺序无关：先把全局标志钉回 False，两次调用分别走
    # 注册分支与提前返回分支；多注册一次 atexit 无害（清理幂等）。
    monkeypatch.setattr(env_mod, "_ATEXIT_READY", False)
    _ensure_atexit()
    assert env_mod._ATEXIT_READY is True
    _ensure_atexit()
    assert env_mod._ATEXIT_READY is True


def test_enter_sandbox_creates_home_when_marker_points_nowhere(monkeypatch, tmp_path):
    """UI_PROBE_HOME 指到不存在的目录：不复用，走创建分支。

    同时覆盖 `existing and Path(existing).is_dir()` 的
    「存在但非目录」弧，以及创建分支对 HOME / XDG_* 的改写。
    """
    real = tmp_path / "real-user"
    real.mkdir()
    missing = tmp_path / "no-such-home"
    monkeypatch.setenv(HOME_ENV, str(missing))
    monkeypatch.setenv("HOME", str(real))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(real / ".config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(real / ".local" / "share"))

    home1 = home2 = None
    real_home = Path.home()  # enter_sandbox 会把 HOME 改写成新沙箱，先记下调用时的根
    try:
        home1 = enter_sandbox()
        assert home1.is_dir()
        assert home1.parent == real_home
        assert home1.name.startswith(HOME_PREFIX)
        assert os.environ["HOME"] == str(home1)
        assert os.environ[HOME_ENV] == str(home1)
        assert os.environ["XDG_CONFIG_HOME"] == str(home1 / ".config")
        assert os.environ["QML_DISABLE_DISK_CACHE"] == "1"

        # 再指一个不存在的目录：第二次创建走 _ensure_atexit 的提前返回分支。
        missing2 = tmp_path / "no-such-home-2"
        monkeypatch.setenv(HOME_ENV, str(missing2))
        home2 = enter_sandbox()
        assert home2 != home1
        assert home2.is_dir()
        # 第一次调用已把 HOME 改写成 home1，第二次创建的根就是 home1（嵌套）。
        assert home2.parent == home1
    finally:
        removed = dispose_owned_homes()
        assert removed == 2
        assert home1 is not None and not home1.exists()
        assert home2 is not None and not home2.exists()
    assert dispose_owned_homes() == 0


def test_enter_sandbox_reuse_returns_existing_dir(monkeypatch, tmp_path):
    """UI_PROBE_HOME 指向已存在的目录：直接复用，不创建、不登记清理。"""
    home = tmp_path / "given-home"
    home.mkdir()
    real = tmp_path / "real-user"
    real.mkdir()
    monkeypatch.setenv(HOME_ENV, str(home))
    monkeypatch.setenv("HOME", str(real))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(real / ".config"))

    assert enter_sandbox() == home
    assert os.environ["HOME"] == str(home)
    assert os.environ["XDG_CONFIG_HOME"] == str(home / ".config")
    assert os.environ["QML_DISABLE_DISK_CACHE"] == "1"
    assert dispose_owned_homes() == 0
    assert home.is_dir()


def test_create_isolated_home_explicit_base(tmp_path):
    home = create_isolated_home(tmp_path)
    try:
        assert home.parent == tmp_path
        assert home.name.startswith(HOME_PREFIX)
        assert home.is_dir()
    finally:
        shutil.rmtree(home, ignore_errors=True)


def test_create_isolated_home_default_base_under_home():
    home = create_isolated_home()
    try:
        assert home.parent == Path.home()
        assert home.is_dir()
    finally:
        shutil.rmtree(home, ignore_errors=True)


def test_isolated_env_does_not_touch_process_env(monkeypatch, tmp_path):
    home = tmp_path / "probe-home"
    before = dict(os.environ)
    env = isolated_env(home)
    assert env["HOME"] == str(home)
    assert env["QML_DISABLE_DISK_CACHE"] == "1"
    assert os.environ == before


# ------------------------------------------------------------------
# report.py：SmokeReport 往返 / build_ui_report 各分支 / build_report
# ------------------------------------------------------------------


def _smoke_report() -> SmokeReport:
    return SmokeReport(
        schema="ui-probe/report@1",
        repo_root=str(REPO_ROOT),
        targets=[
            {
                "target": "a.qml",
                "ok": False,
                "load_errors": [{"message": "boom"}],
                "fixtures": [],
                "messages": [
                    {
                        "severity": "warning",
                        "category": "qml",
                        "message": "Binding loop detected",
                        "file": "a.qml",
                        "line": 3,
                    }
                ],
            },
            {
                "target": "b.qml",
                "ok": True,
                "load_errors": [],
                "fixtures": ["x"],
                "messages": [
                    {
                        "severity": "info",
                        "category": "qml",
                        "message": "plain",
                        "file": "b.qml",
                        "line": 1,
                    }
                ],
            },
        ],
        summary={},
    )


def test_smoke_report_round_trip_and_properties(tmp_path):
    report = _smoke_report()
    data = json.loads(report.to_json())
    assert data["schema"] == "ui-probe/report@1"
    assert data["targets"][0]["target"] == "a.qml"

    path = tmp_path / "ui_report.json"
    report.write(path)
    restored = load_report(path)
    assert restored == report
    assert restored.targets[0]["load_errors"] == [{"message": "boom"}]

    assert [t["target"] for t in report.failed_targets] == ["a.qml"]
    assert [t["target"] for t in report.binding_loop_targets] == ["a.qml"]


def test_build_ui_report_smoke_load_errors_and_info_severity():
    # load_errors 非空 → 冒烟加载失败；severity 为 info 的消息不进失败，
    # 且 `if severity in (...)` 的 False 弧把消息循环带回下一轮。
    report = build_ui_report(
        REPO_ROOT,
        smoke={
            "targets": [
                {
                    "target": "a.qml",
                    "load_errors": [{"message": "boom"}],
                    "messages": [{"severity": "info", "message": "hi"}],
                },
                {
                    "target": "b.qml",
                    "load_errors": [],
                    "messages": [
                        {"severity": "warning", "message": "Binding loop detected"}
                    ],
                },
            ]
        },
    )
    failures = report["verdict"]["failures"]
    assert any("冒烟加载失败：a.qml" in f for f in failures)
    assert any("冒烟 warning：b.qml" in f for f in failures)
    assert not any("info" in f for f in failures)


def test_build_ui_report_snapshot_root_none_and_ok():
    report = build_ui_report(
        REPO_ROOT,
        snapshot={
            "targets": [
                {"target": "a.qml", "root": None},
                {"target": "b.qml", "root": {"type": "Item"}},
            ]
        },
    )
    failures = report["verdict"]["failures"]
    assert failures == ["快照失败：a.qml"]


def test_build_ui_report_scenarios_all_branches():
    report = build_ui_report(
        REPO_ROOT,
        scenarios={
            "scenarios": [
                {
                    "name": "s-setup",
                    "setup_error": "cannot start app",
                    "steps": [],
                    "summary": {},
                },
                {
                    "name": "s-steps",
                    "setup_error": None,
                    "steps": [
                        {"status": "pass", "name": "ok-step", "detail": {}},
                        {
                            "status": "fail",
                            "name": "bad-step",
                            "detail": {"got": 1},
                        },
                    ],
                    "summary": {"errors": 0, "warnings": 3, "binding_loops": 0},
                },
            ]
        },
    )
    failures = report["verdict"]["failures"]
    assert any("场景 s-setup 装配失败：cannot start app" in f for f in failures)
    assert any("场景 s-steps 步骤失败：bad-step" in f for f in failures)
    assert any("场景 s-steps warnings=3" in f for f in failures)
    assert not any("ok-step" in f for f in failures)


def test_build_ui_report_app_run_warnings_and_loops():
    report = build_ui_report(
        REPO_ROOT,
        app_run={
            "window": {"visible": True, "width": 800, "height": 600},
            "tree": {"type": "Window"},
            "summary": {"errors": 0, "warnings": 2, "binding_loops": 1},
        },
    )
    assert report["verdict"]["failures"] == ["真机 warnings=2", "真机 binding_loops=1"]


def test_build_report_aggregates_load_results():
    results = [
        LoadResult(
            target="a.qml",
            ok=False,
            load_errors=[{"message": "boom"}],
            messages=[
                CapturedMessage(
                    severity="warning",
                    category="qml",
                    message="Binding loop in X",
                    file="a.qml",
                    line=3,
                )
            ],
            fixtures=[],
        ),
        LoadResult(
            target="b.qml",
            ok=True,
            load_errors=[],
            messages=[
                CapturedMessage(
                    severity="info",
                    category="qml",
                    message="plain",
                    file="b.qml",
                    line=1,
                )
            ],
            fixtures=["x"],
        ),
    ]
    report = build_report(REPO_ROOT, results)
    assert report.schema == "ui-probe/report@1"
    assert report.repo_root == str(REPO_ROOT)
    assert len(report.targets) == 2
    assert report.targets[0]["messages"][0]["severity"] == "warning"
    assert report.targets[1]["fixtures"] == ["x"]
    assert report.summary == {
        "total": 2,
        "load_failed": 1,
        "binding_loops": 1,
        "warnings": 1,
    }


def test_build_report_empty_results():
    report = build_report(REPO_ROOT, [])
    assert report.targets == []
    assert report.summary == {
        "total": 0,
        "load_failed": 0,
        "binding_loops": 0,
        "warnings": 0,
    }
    assert report.failed_targets == []
    assert report.binding_loop_targets == []
