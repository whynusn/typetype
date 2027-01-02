"""ADR-728：场景 DSL 形状收口守卫。

ADR-726/727 修了同步点与交互落点的假成功；同类问题还在
DSL 形状层：步骤写错字段/类型时引擎靠 truthiness 与 int()
强转照样绿灯——click 步骤的 expect 不生效、
allow_unreachable: "false" 反而豁免、exists: "false" 判过、
set 无 props 空转、type 无 text 打空串、wait 的 expect 无
until 被忽略、选择器 index: -1 静默取最后一个命中。

守卫口径：未知/错位字段、错类型、空断言、空动作在执行前
报错；run() 装配前整场景预检一次性报全；47 条真实场景
形状不变、全部通过校验。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ui_probe.scenario import (  # noqa: E402
    ScenarioError,
    ScenarioRunner,
    evaluate_expect,
    expand_placeholders,
    validate_expect,
    validate_spec,
    validate_step,
)
from ui_probe.selector import Selector  # noqa: E402

FIND = {"objectName": "x"}


@pytest.mark.parametrize(
    "step",
    [
        # 错位/未知字段：写了不生效
        {"action": "click", "find": FIND, "expect": {"visible": False}},
        {"action": "click", "find": FIND, "timout_ms": 1},
        {"action": "key", "key": "Return", "expect": {"visible": False}},
        {"action": "wait", "expect": {"exists": False}},
        {"action": "wait", "until": {"find": FIND}, "ms": 1000},
        {"action": "wait", "ms": 100, "timeout_ms": 100},
        {"action": "key", "key": "Return", "timeout_ms": 100},
        # 假 bool / 强转
        {"action": "click", "find": FIND, "allow_unreachable": "false"},
        {"action": "assert", "find": FIND, "timeout_ms": "abc"},
        {"action": "assert", "find": FIND, "timeout_ms": 0.5},
        {"action": "wait", "ms": -5000},
        {"action": "pump", "ms": True},
        # 空动作
        {"action": "set", "find": FIND},
        {"action": "set", "find": FIND, "props": {}},
        {"action": "type", "find": FIND},
        {"action": "type", "find": FIND, "text": 123},
        {"action": "type", "find": FIND, "text": "x", "mode": "bogus"},
        {"action": "assert"},
        {"action": "assert", "find": {}},
        {"action": "assert", "find": FIND, "expect": {}},
        {"action": "call", "find": FIND, "method": "m", "args": "abc"},
        {"action": "call", "find": FIND, "args": []},
        {"action": "key", "modifiers": "ctrl"},
        {"action": "key", "key": "Return", "modifiers": "ctrl"},
        {"action": "snapshot", "max_nodes": 0},
        {"action": "snapshot", "find": {}},
        "not-a-step",
    ],
)
def test_validate_step_rejects_false_success_shapes(step):
    with pytest.raises(ScenarioError):
        validate_step(step)


@pytest.mark.parametrize(
    "step",
    [
        {"action": "wait", "ms": 100},
        {"action": "wait", "until": {"find": FIND}, "timeout_ms": 300},
        {"action": "pump"},
        {"action": "assert", "find": FIND},
        {"action": "assert", "find": FIND, "expect": {"exists": False}},
        {"action": "click", "find": FIND, "allow_unreachable": True},
        {"action": "type", "find": FIND, "text": ""},
        {"action": "key", "key": "Return"},
        {"action": "key", "key": "Return", "find": FIND, "timeout_ms": 300},
        {"action": "call", "find": FIND, "method": "m", "args": [1]},
        {"action": "set", "find": FIND, "props": {"visible": False}},
        {"action": "snapshot"},
        {"action": "snapshot", "find": FIND, "max_nodes": 10},
    ],
)
def test_validate_step_accepts_legit_shapes(step):
    validate_step(step)


@pytest.mark.parametrize(
    "expect",
    [
        {"exists": "false"},
        {"visible": "false"},
        {"enabled": 0},
        {"no_new_messages": "false"},
        {"exists": False, "visible": True},
        {"count": "2"},
        {"count_gte": -1},
        {"count": True},
        {"prop_true": "ready"},
        {"prop_true": []},
        {"prop_false": [123]},
        {"prop_equals": []},
        {"prop_equals": {}},
        {"prop_contains": {"hint": ""}},
        {"prop_gt": {"score": "80"}},
        {"prop_lt": {"score": float("inf")}},
        {"text_contains": ""},
        {"text_contains": 123},
        {"text_equals": 123},
        {"min_width": "10"},
        {"min_height": float("nan")},
        {"bogus": 1},
        "not-an-expect",
    ],
)
def test_validate_expect_rejects_false_success_shapes(expect):
    with pytest.raises(ScenarioError):
        validate_expect(expect)


def test_validate_expect_accepts_legit_shapes():
    validate_expect({})
    validate_expect({"exists": False, "no_new_messages": True})
    validate_expect({"visible": True, "count_gte": 0, "text_equals": ""})
    validate_expect({"prop_true": ["ready"], "prop_gt": {"score": 0}})


@pytest.mark.parametrize(
    "find",
    [
        {"index": -1},
        {"index": "1"},
        {"index": True},
        {"text": ""},
        {"objectName": ""},
        {"objectName": 123},
        {"role": "buton"},
        {"path": "0//1"},
        {"path": "a/b"},
        {"props": []},
        {"props": {}},
        {"context": "appBridge", "objectName": "x"},
        {"context": "appBridge", "index": 1},
        "not-a-selector",
    ],
)
def test_selector_from_dict_rejects_false_success_shapes(find):
    with pytest.raises(ValueError):
        Selector.from_dict(find)


def test_selector_from_dict_accepts_legit_shapes():
    assert Selector.from_dict(None).describe() == "*"
    assert Selector.from_dict({"context": "appBridge"}).context == "appBridge"
    assert Selector.from_dict({"role": "button", "index": 2}).index == 2
    assert Selector.from_dict({"text_equals": ""}).text_equals == ""


def _valid_spec(**overrides):
    spec = {
        "schema": "ui-probe/scenario@1",
        "name": "demo",
        "mode": "component",
        "target": "src/qml/typing/LowerPane.qml",
        "steps": [{"action": "assert", "find": FIND}],
    }
    spec.update(overrides)
    return spec


@pytest.mark.parametrize(
    "spec",
    [
        _valid_spec(mode="appp"),
        _valid_spec(target=None),
        _valid_spec(wait_ms="800"),
        _valid_spec(steps=[]),
        _valid_spec(steps=None),
        _valid_spec(bogus=1),
        _valid_spec(seed={"config": {}}),
        {**_valid_spec(mode="app", seed={"confg": {}}), "target": None},
        _valid_spec(mode="app", target="x.qml"),
        {
            **_valid_spec(
                mode="app",
                seed={"files": [{"path": "data:x.json", "json": {}, "text": "y"}]},
            ),
            "target": None,
        },
        "not-a-spec",
    ],
)
def test_validate_spec_rejects_false_success_shapes(spec):
    if isinstance(spec, dict) and spec.get("target") is None:
        spec = {k: v for k, v in spec.items() if k != "target"}
    assert validate_spec(spec)


def test_validate_spec_accepts_legit_shapes():
    assert validate_spec(_valid_spec()) == []
    app = _valid_spec(
        mode="app", seed={"config": {}, "files": [{"path": "data:x.json", "json": {}}]}
    )
    del app["target"]
    assert validate_spec(app) == []


def test_all_real_scenarios_pass_shape_validation():
    paths = sorted((TOOLS_DIR / "ui_probe" / "scenarios").glob("*.yaml"))
    assert len(paths) == 47
    for path in paths:
        spec = yaml.safe_load(
            expand_placeholders(path.read_text(encoding="utf-8"), REPO_ROOT)
        )
        assert validate_spec(spec) == [], path.name


def test_run_preflight_reports_shape_errors_without_setup(tmp_path, monkeypatch):
    runner = ScenarioRunner(
        _valid_spec(steps=[{"action": "set", "find": FIND}]), tmp_path
    )
    monkeypatch.setattr(runner, "setup", lambda: pytest.fail("形状错误不应装配"))
    report = runner.run()
    assert report["setup_error"].startswith("场景形状校验失败：")
    assert "props" in report["setup_error"]
    assert report["steps"] == []


def test_visible_false_on_node_without_visible_prop_fails(monkeypatch):
    """无 visible 属性的节点 visible:false 不再假成功。"""
    import ui_probe.scenario as scenario_mod

    class _Driver:
        def locate(self, selector):
            return object(), {}

    class _Runner:
        driver = _Driver()

        def new_messages(self):
            return []

    monkeypatch.setattr(scenario_mod, "read_prop", lambda obj, name: None)
    outcome = evaluate_expect(
        _Runner(), Selector.from_dict(FIND), {"visible": False}, None
    )
    assert outcome["failures"]
