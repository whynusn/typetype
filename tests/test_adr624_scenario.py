"""ADR-624：tools/ui_probe scenario.py 目标测试收口。

范围：scenario.py（399 句）；定向基线 --source=tools 实测 9%
（349 缺失 / 162 分支，本轮先重测新鲜基线确认）。

生产代码一字未动：只加测试锁定场景 DSL 引擎（evaluate_expect /
evaluate_until / ScenarioRunner 编排 / apply_seed / setup-teardown /
run_step / run / 占位符 / 场景文件 / 隔离子进程 / 自检 / CLI /
__main__ 守卫）的全部进程内可测分支。真实客户端启动与真实 QML
场景执行由 tests/ui_probe/test_scenario.py 在子进程里锁定，本轮只锁
编排与断言分支。

手段（探针实测，非推测）：
- 替身组：假 driver（locate/find/click/type/press_key/set_prop/pump
  全可录）、假 resolve_all/node_text/read_prop、假 harness / 假 main
  模块（bootstrap/shutdown）、假 sys.modules（app_paths /
  RuntimeConfig）、假 subprocess/tempfile/env（隔离子进程两路）。
- CLI 组：main() 直调——run_selfcheck / discover_scenarios /
  run_scenario_file / run_scenario_isolated 全钉住。
- 守卫组：runpy.run_module(..., run_name="__main__") 跑
  `if __name__ == "__main__"` 弧（无场景 argv → 退出码 2）。
"""

from __future__ import annotations

import json
import runpy
import subprocess
import sys
import tempfile
import types
import warnings
from datetime import date
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.env as env_mod  # noqa: E402
import ui_probe.scenario as scenario_mod  # noqa: E402
from ui_probe.message_capture import CapturedMessage  # noqa: E402
from ui_probe.scenario import (  # noqa: E402
    ScenarioError,
    ScenarioRunner,
    StepResult,
    discover_scenarios,
    evaluate_expect,
    evaluate_until,
    expand_placeholders,
    main,
    run_scenario_file,
    run_scenario_isolated,
    run_selfcheck,
)
from ui_probe.selector import Selector  # noqa: E402

ROOT = object()


# ---------------------------------------------------------------------------
# 替身
# ---------------------------------------------------------------------------


class _FakeDriver:
    """替身 Driver：所有交互可录、可脚本化。"""

    def __init__(self, locate_result=None, locate_error=None) -> None:
        self.locate_result = locate_result
        self.locate_error = locate_error
        self.locate_calls: list[Selector] = []
        self.pump_calls: list[int] = []
        self.click_calls: list[Selector] = []
        self.type_calls: list[tuple] = []
        self.key_calls: list[tuple] = []
        self.set_calls: list[tuple] = []
        self.find_calls: list[Selector] = []
        self.find_result = object()
        self.click_error: Exception | None = None

    def pump(self, ms: int = 100) -> None:
        self.pump_calls.append(ms)

    def locate(self, selector: Selector):
        self.locate_calls.append(selector)
        if self.locate_error is not None:
            raise self.locate_error
        return self.locate_result

    def find(self, selector: Selector):
        self.find_calls.append(selector)
        return self.find_result

    def find_until(self, selector: Selector, timeout_ms: int = 0):
        return self.find(selector)

    def click(
        self, selector: Selector, timeout_ms: int = 0, allow_unreachable: bool = False
    ):
        self.click_calls.append(selector)
        if self.click_error is not None:
            raise self.click_error
        return {"node": "clicked"}

    def type_text(
        self, selector: Selector, text: str, mode: str = "ime", timeout_ms: int = 0
    ):
        self.type_calls.append((selector, text, mode))
        return {"node": "typed"}

    def press_key(self, key: str, modifiers=None):
        self.key_calls.append((key, modifiers))
        return key

    def set_prop(self, selector: Selector, name: str, value) -> None:
        self.set_calls.append((selector, name, value))


class _FakeRunner:
    """evaluate_expect / evaluate_until 用的最小 runner。"""

    def __init__(self, driver=None, new=None) -> None:
        self.driver = driver if driver is not None else _FakeDriver()
        self._new = new if new is not None else []

    def new_messages(self) -> list[dict]:
        return self._new


def _locator(obj=None, info=None) -> _FakeDriver:
    return _FakeDriver(
        locate_result=(obj if obj is not None else object(), info or {"path": "0/1"})
    )


@pytest.fixture
def _expect_fakes(monkeypatch):
    """evaluate_expect 的三处模块级求值函数替身。"""
    state: dict = {"hits": [], "text": "hello world", "props": {}}
    monkeypatch.setattr(
        scenario_mod, "resolve_all", lambda root, sel: list(state["hits"])
    )
    monkeypatch.setattr(scenario_mod, "node_text", lambda obj: state["text"])
    monkeypatch.setattr(
        scenario_mod, "read_prop", lambda obj, name: state["props"].get(name)
    )
    return state


def _sel(**kwargs) -> Selector:
    return Selector.from_dict(kwargs or {"objectName": "typingInput"})


# ---------------------------------------------------------------------------
# StepResult
# ---------------------------------------------------------------------------


def test_step_result_to_dict_round_trip():
    result = StepResult(
        name="打完一段",
        action="type",
        status="fail",
        detail={"text": "你好"},
        duration_ms=42,
    )
    assert result.to_dict() == {
        "name": "打完一段",
        "action": "type",
        "status": "fail",
        "detail": {"text": "你好"},
        "duration_ms": 42,
    }
    assert StepResult(name="n", action="wait").to_dict()["status"] == "pass"


# ---------------------------------------------------------------------------
# evaluate_expect
# ---------------------------------------------------------------------------


def test_evaluate_expect_unknown_key_raises(_expect_fakes):
    runner = _FakeRunner(driver=_locator())
    with pytest.raises(ScenarioError, match="断言含未知字段"):
        evaluate_expect(runner, _sel(), {"bogus": 1}, ROOT)


def test_evaluate_expect_no_new_messages_pass(_expect_fakes):
    runner = _FakeRunner(driver=_locator(), new=[])
    outcome = evaluate_expect(runner, _sel(), {"no_new_messages": True}, ROOT)
    assert outcome["failures"] == []
    assert outcome["actual"]["new_messages"] == []
    assert outcome["actual"]["node"] == {"path": "0/1"}


def test_evaluate_expect_no_new_messages_fail(_expect_fakes):
    new = [{"severity": "warning", "message": "boom", "file": "a.qml", "line": 3}]
    runner = _FakeRunner(driver=_locator(), new=new)
    outcome = evaluate_expect(runner, _sel(), {"no_new_messages": True}, ROOT)
    assert len(outcome["failures"]) == 1
    assert "新增 1 条" in outcome["failures"][0]
    assert outcome["actual"]["new_messages"] == new


def test_evaluate_expect_no_new_messages_disabled_ignores_new(_expect_fakes):
    runner = _FakeRunner(driver=_locator(), new=[{"message": "x"}])
    outcome = evaluate_expect(runner, _sel(), {"no_new_messages": False}, ROOT)
    assert outcome["failures"] == []


def test_evaluate_expect_exists_false_no_hits(_expect_fakes):
    driver = _locator()
    runner = _FakeRunner(driver=driver)
    outcome = evaluate_expect(runner, _sel(), {"exists": False}, ROOT)
    assert outcome == {"actual": {"count": 0}, "failures": []}
    assert driver.locate_calls == []  # exists False 提前返回，不定位


def test_evaluate_expect_exists_false_with_hits(_expect_fakes):
    _expect_fakes["hits"] = [object(), object()]
    runner = _FakeRunner(driver=_locator())
    outcome = evaluate_expect(runner, _sel(), {"exists": False}, ROOT)
    assert outcome["actual"]["count"] == 2
    assert outcome["failures"] == ["期望不存在，实际命中 2 个"]


def test_evaluate_expect_exists_false_context_selector_skips_resolve(monkeypatch):
    calls: list = []

    def _boom(root, sel):  # noqa: ARG001
        calls.append(sel)
        raise AssertionError("context 选择器不应调 resolve_all")

    monkeypatch.setattr(scenario_mod, "resolve_all", _boom)
    runner = _FakeRunner(driver=_locator())
    outcome = evaluate_expect(
        runner, _sel(context="appBridge"), {"exists": False}, ROOT
    )
    assert outcome["failures"] == []
    assert outcome["actual"]["count"] == 0
    assert calls == []


def test_evaluate_expect_locate_lookup_error_wrapped(_expect_fakes):
    driver = _FakeDriver(locate_error=LookupError("no node"))
    runner = _FakeRunner(driver=driver)
    with pytest.raises(ScenarioError, match="断言定位失败：no node"):
        evaluate_expect(runner, _sel(), {"text_contains": "x"}, ROOT)


def test_evaluate_expect_locate_lookup_error_with_count_reraised(_expect_fakes):
    driver = _FakeDriver(locate_error=LookupError("no node"))
    runner = _FakeRunner(driver=driver)
    with pytest.raises(ScenarioError, match="^no node$"):
        evaluate_expect(runner, _sel(), {"count": 1}, ROOT)


def test_evaluate_expect_count_exact_and_gte(_expect_fakes):
    _expect_fakes["hits"] = [object(), object()]
    runner = _FakeRunner(driver=_locator())
    assert evaluate_expect(runner, _sel(), {"count": 2}, ROOT)["failures"] == []
    assert evaluate_expect(runner, _sel(), {"count_gte": 2}, ROOT)["failures"] == []
    outcome = evaluate_expect(runner, _sel(), {"count": 3}, ROOT)
    assert outcome["actual"]["count"] == 2
    assert outcome["failures"] == ["count 期望 3，实际 2"]
    outcome = evaluate_expect(runner, _sel(), {"count_gte": 3}, ROOT)
    assert outcome["failures"] == ["count_gte 期望 ≥3，实际 2"]


def test_evaluate_expect_text_contains_and_equals(_expect_fakes):
    runner = _FakeRunner(driver=_locator())
    assert (
        evaluate_expect(runner, _sel(), {"text_contains": "hello"}, ROOT)["failures"]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"text_contains": "bye"}, ROOT)
    assert outcome["actual"]["text"] == "hello world"
    assert outcome["failures"] == ["文本不包含 'bye'，实际 'hello world'"]
    assert (
        evaluate_expect(runner, _sel(), {"text_equals": "hello world"}, ROOT)[
            "failures"
        ]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"text_equals": "other"}, ROOT)
    assert outcome["failures"] == ["文本期望 'other'，实际 'hello world'"]


def test_evaluate_expect_prop_equals_and_contains(_expect_fakes):
    _expect_fakes["props"] = {"charNum": "6/6", "hint": "hello world"}
    runner = _FakeRunner(driver=_locator())
    outcome = evaluate_expect(runner, _sel(), {"prop_equals": {"charNum": "6/6"}}, ROOT)
    assert outcome["failures"] == []
    assert outcome["actual"]["props"] == {"charNum": "6/6"}
    outcome = evaluate_expect(runner, _sel(), {"prop_equals": {"charNum": "0/6"}}, ROOT)
    assert outcome["failures"] == ["属性 charNum 期望 '0/6'，实际 '6/6'"]
    assert (
        evaluate_expect(runner, _sel(), {"prop_contains": {"hint": "world"}}, ROOT)[
            "failures"
        ]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"prop_contains": {"hint": "bye"}}, ROOT)
    assert outcome["failures"] == ["属性 hint 期望包含 'bye'，实际 'hello world'"]
    _expect_fakes["props"] = {"score": 90}
    outcome = evaluate_expect(runner, _sel(), {"prop_contains": {"score": "9"}}, ROOT)
    assert outcome["failures"] == [
        "属性 score 期望包含 '9'，实际 90"
    ]  # 非字符串属性值必失败


def test_evaluate_expect_prop_true_false(_expect_fakes):
    _expect_fakes["props"] = {"ready": True, "busy": False, "count": 1}
    runner = _FakeRunner(driver=_locator())
    assert (
        evaluate_expect(runner, _sel(), {"prop_true": ["ready"]}, ROOT)["failures"]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"prop_true": ["busy"]}, ROOT)
    assert outcome["failures"] == ["属性 busy 期望 true，实际 False"]
    outcome = evaluate_expect(runner, _sel(), {"prop_true": ["count"]}, ROOT)
    assert outcome["failures"] == ["属性 count 期望 true，实际 1"]
    assert (
        evaluate_expect(runner, _sel(), {"prop_false": ["busy"]}, ROOT)["failures"]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"prop_false": ["ready"]}, ROOT)
    assert outcome["failures"] == ["属性 ready 期望 false，实际 True"]


def test_evaluate_expect_prop_gt_lt(_expect_fakes):
    _expect_fakes["props"] = {"score": 90, "label": "x"}
    runner = _FakeRunner(driver=_locator())
    assert (
        evaluate_expect(runner, _sel(), {"prop_gt": {"score": 80}}, ROOT)["failures"]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"prop_gt": {"score": 90}}, ROOT)
    assert outcome["failures"] == ["属性 score 期望 >90，实际 90"]
    outcome = evaluate_expect(runner, _sel(), {"prop_gt": {"label": 1}}, ROOT)
    assert outcome["failures"] == ["属性 label 期望 >1，实际 'x'"]
    assert (
        evaluate_expect(runner, _sel(), {"prop_lt": {"score": 100}}, ROOT)["failures"]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"prop_lt": {"score": 90}}, ROOT)
    assert outcome["failures"] == ["属性 score 期望 <90，实际 90"]
    outcome = evaluate_expect(runner, _sel(), {"prop_lt": {"label": 1}}, ROOT)
    assert outcome["failures"] == ["属性 label 期望 <1，实际 'x'"]


def test_evaluate_expect_visible_enabled(_expect_fakes):
    # ADR-728：读回必须是真 bool，1/0 不再强转判过
    _expect_fakes["props"] = {"visible": True, "enabled": False}
    runner = _FakeRunner(driver=_locator())
    assert (
        evaluate_expect(runner, _sel(), {"visible": True, "enabled": False}, ROOT)[
            "failures"
        ]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"visible": False}, ROOT)
    assert outcome["actual"]["visible"] is True
    assert outcome["failures"] == ["visible 期望 False，实际 True"]
    outcome = evaluate_expect(runner, _sel(), {"enabled": True}, ROOT)
    assert outcome["failures"] == ["enabled 期望 True，实际 False"]


def test_evaluate_expect_min_width_height(_expect_fakes):
    _expect_fakes["props"] = {"width": 800, "height": 600}
    runner = _FakeRunner(driver=_locator())
    assert (
        evaluate_expect(runner, _sel(), {"min_width": 800, "min_height": 600}, ROOT)[
            "failures"
        ]
        == []
    )
    outcome = evaluate_expect(runner, _sel(), {"min_width": 801}, ROOT)
    assert outcome["actual"]["width"] == 800
    assert outcome["failures"] == ["width 期望 ≥801，实际 800"]
    outcome = evaluate_expect(runner, _sel(), {"min_height": 601}, ROOT)
    assert outcome["failures"] == ["height 期望 ≥601，实际 600"]
    _expect_fakes["props"] = {"width": "wide", "height": None}
    outcome = evaluate_expect(runner, _sel(), {"min_width": 10, "min_height": 10}, ROOT)
    assert len(outcome["failures"]) == 2


def test_evaluate_expect_combined_all_pass(_expect_fakes):
    _expect_fakes["hits"] = [object()]
    _expect_fakes["props"] = {
        "charNum": "6/6",
        "visible": True,
        "enabled": True,
        "width": 1280,
        "height": 800,
    }
    runner = _FakeRunner(driver=_locator())
    outcome = evaluate_expect(
        runner,
        _sel(),
        {
            "count": 1,
            "text_contains": "hello",
            "prop_equals": {"charNum": "6/6"},
            "visible": True,
            "enabled": True,
            "min_width": 100,
            "min_height": 100,
        },
        ROOT,
    )
    assert outcome["failures"] == []
    assert outcome["actual"]["count"] == 1
    assert outcome["actual"]["props"]["charNum"] == "6/6"


# ---------------------------------------------------------------------------
# evaluate_until
# ---------------------------------------------------------------------------


def _scripted_evaluate(monkeypatch, outcomes):
    """把 evaluate_expect 换成按序返回 outcome 或抛错的脚本替身。"""
    calls: list[dict] = []

    def fake(runner, selector, expect, root):  # noqa: ARG001
        calls.append(dict(expect))
        nxt = outcomes.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    monkeypatch.setattr(scenario_mod, "evaluate_expect", fake)
    return calls


def _pass_outcome(**extra):
    actual = {"node": {"path": "0"}}
    actual.update(extra)
    return {"actual": actual, "failures": []}


def test_evaluate_until_empty_rest_no_message():
    runner = _FakeRunner()
    outcome = evaluate_until(runner, _sel(), {}, ROOT, 5000)
    assert outcome == {"actual": {"attempts": 0}, "failures": []}
    assert runner.driver.pump_calls == []


def test_evaluate_until_message_only_evaluated_once(monkeypatch):
    calls = _scripted_evaluate(monkeypatch, [_pass_outcome(new_messages=[{"m": 1}])])
    runner = _FakeRunner()
    outcome = evaluate_until(runner, _sel(), {"no_new_messages": True}, ROOT, 5000)
    assert len(calls) == 1
    assert calls[0] == {"no_new_messages": True}
    assert outcome["actual"]["attempts"] == 0
    assert outcome["actual"]["new_messages"] == [{"m": 1}]
    assert runner.driver.pump_calls == []


def test_evaluate_until_immediate_pass(monkeypatch):
    _scripted_evaluate(monkeypatch, [_pass_outcome()])
    runner = _FakeRunner()
    outcome = evaluate_until(runner, _sel(), {"text_equals": "x"}, ROOT, 5000)
    assert outcome["actual"]["attempts"] == 1
    assert outcome["failures"] == []
    assert runner.driver.pump_calls == []


def test_evaluate_until_fail_then_pass_pumps_once(monkeypatch):
    _scripted_evaluate(
        monkeypatch,
        [{"actual": {}, "failures": ["文本不符"]}, _pass_outcome()],
    )
    runner = _FakeRunner()
    outcome = evaluate_until(runner, _sel(), {"text_equals": "x"}, ROOT, 5000)
    assert outcome["actual"]["attempts"] == 2
    assert outcome["failures"] == []
    assert runner.driver.pump_calls == [50]


def test_evaluate_until_timeout_with_failures_breaks(monkeypatch):
    _scripted_evaluate(
        monkeypatch, [{"actual": {"text": "a"}, "failures": ["文本不符"]}]
    )
    runner = _FakeRunner()
    outcome = evaluate_until(runner, _sel(), {"text_equals": "x"}, ROOT, 0)
    assert outcome["actual"]["attempts"] == 1
    assert outcome["failures"] == ["文本不符"]
    assert runner.driver.pump_calls == []


def test_evaluate_until_timeout_with_error_raises(monkeypatch):
    _scripted_evaluate(monkeypatch, [ScenarioError("断言定位失败：no node")])
    runner = _FakeRunner()
    with pytest.raises(ScenarioError, match="等待 0ms、1 次后仍失败"):
        evaluate_until(runner, _sel(), {"text_equals": "x"}, ROOT, 0)
    assert runner.driver.pump_calls == []


def test_evaluate_until_message_merged_after_rest_pass(monkeypatch):
    _scripted_evaluate(
        monkeypatch,
        [
            _pass_outcome(),
            {"actual": {"new_messages": [{"m": 1}]}, "failures": ["新增 1 条"]},
        ],
    )
    runner = _FakeRunner()
    outcome = evaluate_until(
        runner, _sel(), {"text_equals": "x", "no_new_messages": True}, ROOT, 5000
    )
    assert outcome["actual"]["attempts"] == 1
    assert outcome["actual"]["new_messages"] == [{"m": 1}]
    assert outcome["failures"] == ["新增 1 条"]


def test_evaluate_until_timeout_then_message_still_checked_once(monkeypatch):
    _scripted_evaluate(
        monkeypatch,
        [
            {"actual": {}, "failures": ["文本不符"]},
            {"actual": {"new_messages": []}, "failures": []},
        ],
    )
    runner = _FakeRunner()
    outcome = evaluate_until(
        runner, _sel(), {"text_equals": "x", "no_new_messages": True}, ROOT, 0
    )
    assert outcome["actual"]["attempts"] == 1
    assert outcome["failures"] == ["文本不符"]
    assert runner.driver.pump_calls == []


# ---------------------------------------------------------------------------
# ScenarioRunner：构造 / 消息窗口 / 隔离信息
# ---------------------------------------------------------------------------


def test_runner_init_defaults(tmp_path):
    runner = ScenarioRunner({"mode": "component"}, tmp_path)
    assert runner.spec == {"mode": "component"}
    assert runner.repo_root == tmp_path
    assert runner.collector.messages == []
    assert runner._seen_messages == 0
    assert runner.driver is None
    assert runner.root is None
    assert runner._sandbox_home is None


def _captured(severity, message):
    return CapturedMessage(
        severity=severity, category="qml", message=message, file="a.qml", line=1
    )


def test_runner_new_messages_window_and_truncation(tmp_path):
    runner = ScenarioRunner({}, tmp_path)
    runner.collector.messages.append(_captured("warning", "first"))
    runner.collector.messages.append(_captured("critical", "x" * 250))
    items = runner.new_messages()
    assert len(items) == 2
    assert items[0] == {
        "severity": "warning",
        "message": "first",
        "file": "a.qml",
        "line": 1,
    }
    assert items[1]["message"] == "x" * 200  # 截断到 200 字符
    assert runner.new_messages() == []  # 窗口已推进，第二次为空
    runner.collector.messages.append(_captured("info", "third"))
    assert [m["message"] for m in runner.new_messages()] == ["third"]


def test_runner_isolation_info_both(tmp_path):
    runner = ScenarioRunner({}, tmp_path)
    assert runner.isolation_info() == {"isolated": False, "home": None}
    runner._sandbox_home = tmp_path / "home"
    assert runner.isolation_info() == {"isolated": True, "home": str(tmp_path / "home")}


# ---------------------------------------------------------------------------
# apply_seed
# ---------------------------------------------------------------------------


@pytest.fixture
def _seed_fakes(monkeypatch, tmp_path):
    config_dir = tmp_path / "config"
    data_dir = tmp_path / "data"
    config_dir.mkdir()
    data_dir.mkdir()
    config_path = config_dir / "config.json"
    app_paths = types.SimpleNamespace(
        user_config_dir=lambda: config_dir,
        user_data_dir=lambda: data_dir,
        user_config_path=lambda: config_path,
    )
    fake_config = types.ModuleType("src.backend.config")
    fake_config.app_paths = app_paths
    fake_rt = types.ModuleType("src.backend.config.runtime_config")
    fake_rt.RuntimeConfig = types.SimpleNamespace(SCHEMA_VERSION=99)
    fake_pkg = types.ModuleType("src.backend")
    fake_pkg.__path__ = []
    monkeypatch.setitem(sys.modules, "src.backend", fake_pkg)
    monkeypatch.setitem(sys.modules, "src.backend.config", fake_config)
    monkeypatch.setitem(sys.modules, "src.backend.config.runtime_config", fake_rt)
    return config_dir, data_dir, config_path


def test_apply_seed_no_seed(tmp_path):
    runner = ScenarioRunner({"mode": "app"}, tmp_path)
    assert runner.apply_seed() == []


def test_apply_seed_component_mode_rejected(tmp_path):
    runner = ScenarioRunner({"mode": "component", "seed": {"config": {}}}, tmp_path)
    with pytest.raises(ScenarioError, match="seed 只在 mode: app 下有效"):
        runner.apply_seed()


def test_apply_seed_config_defaults_schema_version(_seed_fakes, tmp_path):
    config_dir, _data_dir, config_path = _seed_fakes
    runner = ScenarioRunner({"mode": "app", "seed": {"config": {"ui": {}}}}, tmp_path)
    written = runner.apply_seed()
    assert written == [str(config_path)]
    assert json.loads(config_path.read_text(encoding="utf-8")) == {
        "ui": {},
        "schema_version": 99,
    }
    assert runner._seeded == [str(config_path)]
    assert config_dir.exists()


def test_apply_seed_config_keeps_explicit_schema_version(_seed_fakes, tmp_path):
    _config_dir, _data_dir, config_path = _seed_fakes
    runner = ScenarioRunner(
        {"mode": "app", "seed": {"config": {"schema_version": 2}}}, tmp_path
    )
    runner.apply_seed()
    assert json.loads(config_path.read_text(encoding="utf-8"))["schema_version"] == 2


def test_apply_seed_files_json_and_text(_seed_fakes, tmp_path):
    _config_dir, data_dir, _config_path = _seed_fakes
    runner = ScenarioRunner(
        {
            "mode": "app",
            "seed": {
                "files": [
                    {"path": "data:registry_cache/foo.json", "json": {"a": 1}},
                    {"path": "config:notes.txt", "text": "hello"},
                ]
            },
        },
        tmp_path,
    )
    written = runner.apply_seed()
    assert len(written) == 2
    assert json.loads(
        (data_dir / "registry_cache/foo.json").read_text(encoding="utf-8")
    ) == {"a": 1}
    assert (_seed_fakes[0] / "notes.txt").read_text(encoding="utf-8") == "hello"


def test_apply_seed_files_bad_prefix_rejected(_seed_fakes, tmp_path):
    runner = ScenarioRunner(
        {"mode": "app", "seed": {"files": [{"path": "other:foo.json", "json": {}}]}},
        tmp_path,
    )
    with pytest.raises(ScenarioError, match="须为 config:/data: 前缀"):
        runner.apply_seed()


def test_apply_seed_files_empty_rel_rejected(_seed_fakes, tmp_path):
    runner = ScenarioRunner(
        {"mode": "app", "seed": {"files": [{"path": "data:", "json": {}}]}}, tmp_path
    )
    with pytest.raises(ScenarioError, match="须为 config:/data: 前缀"):
        runner.apply_seed()


def test_apply_seed_files_escape_rejected(_seed_fakes, tmp_path):
    runner = ScenarioRunner(
        {
            "mode": "app",
            "seed": {"files": [{"path": "data:../escape.json", "json": {}}]},
        },
        tmp_path,
    )
    with pytest.raises(ScenarioError, match="路径越界"):
        runner.apply_seed()


def test_apply_seed_files_missing_payload_rejected(_seed_fakes, tmp_path):
    runner = ScenarioRunner(
        {"mode": "app", "seed": {"files": [{"path": "data:foo.json"}]}}, tmp_path
    )
    with pytest.raises(ScenarioError, match="缺 json/text"):
        runner.apply_seed()


# ---------------------------------------------------------------------------
# setup / teardown
# ---------------------------------------------------------------------------


class _FakeApp:
    def __init__(self) -> None:
        self.process_events_calls: list[tuple] = []

    def processEvents(self, flags, ms: int) -> None:  # noqa: N802
        self.process_events_calls.append((flags, ms))


class _FakeLoadResult:
    def __init__(self, ok=True, errors=None) -> None:
        self.ok = ok
        self.load_errors = errors or []


class _FakeContext:
    def contextProperty(self, name: str):  # noqa: N802
        return {"bridge": "BRIDGE"}.get(name)


class _FakeEngine:
    def rootContext(self):  # noqa: N802
        return _FakeContext()


class _FakeQQuickItem:
    def __init__(self) -> None:
        self.width_calls: list[int] = []
        self.height_calls: list[int] = []

    def setWidth(self, width: int) -> None:  # noqa: N802
        self.width_calls.append(width)

    def setHeight(self, height: int) -> None:  # noqa: N802
        self.height_calls.append(height)


class _FakeHarness:
    def __init__(self, repo_root, root=None, result=None) -> None:
        self.repo_root = repo_root
        self.app = _FakeApp()
        self._instances = [root if root is not None else object()]
        self.engine = _FakeEngine()
        self.result = result if result is not None else _FakeLoadResult(ok=True)
        self.load_calls: list[tuple] = []
        self.closed = False

    def load(self, target, fixture_specs=None):
        self.load_calls.append((target, fixture_specs))
        return self.result

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def _harness_fake(monkeypatch):
    created: list[_FakeHarness] = []

    def factory(repo_root):
        harness = _FakeHarness(repo_root)
        created.append(harness)
        return harness

    monkeypatch.setattr(scenario_mod, "OffscreenHarness", factory)
    return created


def test_setup_component_ok(_harness_fake, tmp_path):
    spec = {"mode": "component", "target": "src/qml/typing/LowerPane.qml", "wait_ms": 0}
    runner = ScenarioRunner(spec, tmp_path)
    try:
        runner.setup()
    finally:
        runner.collector.uninstall()
    harness = _harness_fake[0]
    assert harness.load_calls == [(tmp_path / "src/qml/typing/LowerPane.qml", None)]
    assert runner.root is harness._instances[-1]
    assert runner.driver is not None
    assert runner.driver.root is runner.root
    assert runner.driver.app is harness.app
    assert harness.app.process_events_calls == []  # wait_ms=0 不跑事件循环


def test_setup_component_root_sized_when_qml_item(monkeypatch, _harness_fake, tmp_path):
    root = _FakeQQuickItem()
    monkeypatch.setattr(scenario_mod, "QQuickItem", _FakeQQuickItem)

    def factory(repo_root):
        return _FakeHarness(repo_root, root=root)

    monkeypatch.setattr(scenario_mod, "OffscreenHarness", factory)
    spec = {
        "mode": "component",
        "target": "x.qml",
        "wait_ms": 0,
        "root_width": 640,
        "root_height": 480,
    }
    runner = ScenarioRunner(spec, tmp_path)
    try:
        runner.setup()
    finally:
        runner.collector.uninstall()
    assert root.width_calls == [640]
    assert root.height_calls == [480]


def test_setup_component_load_failure_raises(monkeypatch, _harness_fake, tmp_path):
    def factory(repo_root):
        return _FakeHarness(
            repo_root, result=_FakeLoadResult(ok=False, errors=[{"message": "boom"}])
        )

    monkeypatch.setattr(scenario_mod, "OffscreenHarness", factory)
    spec = {"mode": "component", "target": "bad.qml", "wait_ms": 0}
    runner = ScenarioRunner(spec, tmp_path)
    try:
        with pytest.raises(ScenarioError, match="组件加载失败：bad.qml —— .*boom"):
            runner.setup()
    finally:
        runner.collector.uninstall()


def _fake_main_module(monkeypatch):
    calls: dict = {"bootstrap": [], "shutdown": []}

    class _FakeWindow:
        def __init__(self) -> None:
            self.root_window = self
            self.child = object()

        def contentItem(self):
            return self.child

    class _FakeRuntime:
        def __init__(self) -> None:
            self.app = _FakeApp()
            self.bridge = object()
            self.window = _FakeWindow()

    runtime = _FakeRuntime()
    fake_main = types.ModuleType("main")

    def bootstrap(argv):
        calls["bootstrap"].append(list(argv))
        return runtime

    def shutdown(rt):
        calls["shutdown"].append(rt)

    fake_main.bootstrap = bootstrap
    fake_main.shutdown = shutdown
    monkeypatch.setitem(sys.modules, "main", fake_main)
    return calls, runtime


def test_setup_app_mode(_seed_fakes, monkeypatch, tmp_path):
    calls, runtime = _fake_main_module(monkeypatch)
    monkeypatch.setattr(scenario_mod, "enter_sandbox", lambda: tmp_path / "home")
    spec = {"mode": "app", "wait_ms": 0}
    runner = ScenarioRunner(spec, tmp_path)
    inserted = str(tmp_path) not in sys.path
    try:
        runner.setup()
        assert calls["bootstrap"] == [[sys.argv[0], "-platform", "offscreen"]]
        assert runner._sandbox_home == tmp_path / "home"
        assert runner.root is runtime.window.root_window.child
        assert runner.driver is not None
        assert runner.driver.app is runtime.app
        assert runner.isolation_info() == {
            "isolated": True,
            "home": str(tmp_path / "home"),
        }
        if inserted:
            assert str(tmp_path) in sys.path
    finally:
        runner.teardown()
        if inserted and str(tmp_path) in sys.path:
            sys.path.remove(str(tmp_path))


def test_setup_app_mode_repo_root_already_on_path(monkeypatch, tmp_path):
    calls, _runtime = _fake_main_module(monkeypatch)
    monkeypatch.setattr(scenario_mod, "enter_sandbox", lambda: tmp_path / "home")
    sys.path.insert(0, str(tmp_path))
    try:
        runner = ScenarioRunner({"mode": "app", "wait_ms": 0}, tmp_path)
        try:
            runner.setup()
        finally:
            runner.teardown()
        assert sys.path.count(str(tmp_path)) == 1  # 已在路径上不再重复插入
    finally:
        sys.path.remove(str(tmp_path))
    assert len(calls["bootstrap"]) == 1


def test_teardown_runtime_and_harness(monkeypatch, tmp_path):
    calls, runtime = _fake_main_module(monkeypatch)
    runner = ScenarioRunner({}, tmp_path)
    runner._runtime = runtime
    harness = _FakeHarness(tmp_path)
    runner._harness = harness
    runner.teardown()
    assert calls["shutdown"] == [runtime]
    assert harness.closed is True


def test_teardown_without_runtime_or_harness(tmp_path):
    runner = ScenarioRunner({}, tmp_path)
    runner.collector.install()
    runner.teardown()  # 只卸载采集器，不抛错


# ---------------------------------------------------------------------------
# run_step
# ---------------------------------------------------------------------------


@pytest.fixture
def _step_runner(tmp_path):
    runner = ScenarioRunner({}, tmp_path)
    runner.driver = _FakeDriver(locate_result=(object(), {"path": "0"}))
    runner.root = ROOT
    return runner


def _fake_outcome(monkeypatch, actual=None, failures=None):
    calls: list[tuple] = []

    def fake(runner, selector, expect, root):  # noqa: ARG001
        calls.append((selector, expect, root))
        return {"actual": dict(actual or {}), "failures": list(failures or [])}

    monkeypatch.setattr(scenario_mod, "evaluate_expect", fake)
    return calls


def _fake_until(monkeypatch, actual=None, failures=None):
    calls: list[tuple] = []

    def fake(runner, selector, expect, root, timeout_ms):  # noqa: ARG001
        calls.append((selector, expect, root, timeout_ms))
        return {"actual": dict(actual or {}), "failures": list(failures or [])}

    monkeypatch.setattr(scenario_mod, "evaluate_until", fake)
    return calls


def test_run_step_unknown_action_raises(_step_runner):
    with pytest.raises(ScenarioError, match="未知动作 'dance'"):
        _step_runner.run_step({"action": "dance"})


def test_run_step_wait_until(_step_runner, monkeypatch):
    calls = _fake_until(monkeypatch, actual={"node": {"path": "0"}})
    result = _step_runner.run_step(
        {"action": "wait", "until": {"find": {"objectName": "x"}}, "timeout_ms": 300}
    )
    assert result.status == "pass"
    assert result.name == "wait"
    assert result.detail == {"node": {"path": "0"}}
    assert len(calls) == 1
    assert calls[0][1] == {"exists": True}  # until 无 expect 时默认 exists
    assert calls[0][3] == 300
    assert isinstance(result.duration_ms, int) and result.duration_ms >= 0


def test_run_step_wait_until_failures_mark_fail(_step_runner, monkeypatch):
    _fake_until(monkeypatch, failures=["文本不符"])
    result = _step_runner.run_step(
        {"action": "wait", "until": {"find": {"objectName": "x"}}}
    )
    assert result.status == "fail"
    assert result.detail["failures"] == ["文本不符"]


def test_run_step_wait_and_pump(_step_runner):
    result = _step_runner.run_step({"action": "wait", "name": "等一等", "ms": 250})
    assert result.status == "pass"
    assert result.name == "等一等"
    assert _step_runner.driver.pump_calls == [250]
    result = _step_runner.run_step({"action": "pump"})
    assert _step_runner.driver.pump_calls == [250, 100]  # pump 默认 100ms


def test_run_step_assert_without_timeout_defaults_to_polling(_step_runner, monkeypatch):
    # ADR-644：assert 默认轮询 5s（异步落地晚到不误报），与交互定位同口径。
    calls = _fake_until(monkeypatch, actual={"text": "hi"})
    result = _step_runner.run_step(
        {
            "action": "assert",
            "find": {"objectName": "x"},
            "expect": {"text_contains": "hi"},
        }
    )
    assert result.status == "pass"
    assert result.detail == {"text": "hi"}
    assert calls[0][1] == {"text_contains": "hi"}
    assert calls[0][2] is ROOT
    assert calls[0][3] == 5000


def test_run_step_assert_zero_timeout_is_one_shot(_step_runner, monkeypatch):
    calls = _fake_outcome(monkeypatch, actual={"text": "hi"})
    result = _step_runner.run_step(
        {
            "action": "assert",
            "find": {"objectName": "x"},
            "timeout_ms": 0,
            "expect": {"text_contains": "hi"},
        }
    )
    assert result.status == "pass"
    assert calls[0][1] == {"text_contains": "hi"}


def test_run_step_assert_with_timeout_uses_until(_step_runner, monkeypatch):
    calls = _fake_until(monkeypatch, actual={"text": "hi"})
    result = _step_runner.run_step(
        {
            "action": "assert",
            "find": {"objectName": "x"},
            "timeout_ms": 500,
            "expect": {"text_contains": "hi"},
        }
    )
    assert result.status == "pass"
    assert calls[0][3] == 500


def test_run_step_assert_failures_mark_fail(_step_runner, monkeypatch):
    _fake_until(monkeypatch, failures=["count 期望 2，实际 1"])
    result = _step_runner.run_step(
        {"action": "assert", "find": {"objectName": "x"}, "expect": {"count": 2}}
    )
    assert result.status == "fail"
    assert result.detail["failures"] == ["count 期望 2，实际 1"]


def test_run_step_click(_step_runner):
    result = _step_runner.run_step({"action": "click", "find": {"objectName": "btn"}})
    assert result.status == "pass"
    assert result.detail == {"node": {"node": "clicked"}}
    assert len(_step_runner.driver.click_calls) == 1


def test_run_step_type_with_expect(_step_runner, monkeypatch):
    calls = _fake_outcome(monkeypatch, actual={"text": "你好"})
    result = _step_runner.run_step(
        {
            "action": "type",
            "find": {"role": "text-input"},
            "text": "你好",
            "mode": "ime",
            "expect": {"text_contains": "你好"},
        }
    )
    assert result.status == "pass"
    assert result.detail["text"] == "你好"
    assert result.detail["mode"] == "ime"
    assert result.detail["node"] == {"node": "typed"}
    assert _step_runner.driver.type_calls == [(_sel(role="text-input"), "你好", "ime")]
    assert len(calls) == 1


def test_run_step_type_defaults_and_expect_fail(_step_runner, monkeypatch):
    _fake_outcome(monkeypatch, failures=["文本不符"])
    result = _step_runner.run_step(
        {
            "action": "type",
            "find": {"role": "text-input"},
            "text": "",
            "expect": {"text_equals": "x"},
        }
    )
    assert result.status == "fail"
    assert result.detail["text"] == ""  # text 显式空串（ADR-728 起必填）
    assert result.detail["mode"] == "ime"  # mode 默认 ime


def test_run_step_key(_step_runner):
    result = _step_runner.run_step(
        {"action": "key", "key": "Return", "modifiers": ["ctrl"]}
    )
    assert result.status == "pass"
    assert result.detail == {"pressed": "Return"}
    assert _step_runner.driver.key_calls == [("Return", ["ctrl"])]


def test_run_step_call_scalar_and_object_return(monkeypatch, _step_runner):
    seen: list[tuple] = []
    sentinel = object()

    def fake_invoke(obj, method, args):
        seen.append((obj, method, args))
        return sentinel if method == "obj_method" else 42

    monkeypatch.setattr(scenario_mod, "invoke_callable", fake_invoke)
    result = _step_runner.run_step(
        {
            "action": "call",
            "find": {"objectName": "b"},
            "method": "obj_method",
            "args": [1],
        }
    )
    assert result.detail["returned"] == str(sentinel)  # 非标量返回值转 str
    assert seen[0][1] == "obj_method"
    assert seen[0][2] == [1]
    result = _step_runner.run_step(
        {"action": "call", "find": {"objectName": "b"}, "method": "num"}
    )
    assert result.detail["returned"] == 42


def test_run_step_call_with_expect_fail(monkeypatch, _step_runner):
    monkeypatch.setattr(scenario_mod, "invoke_callable", lambda obj, method, args: "ok")
    _fake_outcome(monkeypatch, failures=["属性不符"])
    result = _step_runner.run_step(
        {
            "action": "call",
            "find": {"objectName": "b"},
            "method": "m",
            "expect": {"prop_true": ["ready"]},
        }
    )
    assert result.status == "fail"
    assert result.detail["failures"] == ["属性不符"]
    assert result.detail["returned"] == "ok"


def test_run_step_set(_step_runner):
    result = _step_runner.run_step(
        {
            "action": "set",
            "find": {"objectName": "x"},
            "props": {"visible": False, "width": 100},
        }
    )
    assert result.status == "pass"
    assert result.detail == {"props": {"visible": False, "width": 100}}
    assert len(_step_runner.driver.set_calls) == 2
    # ADR-728：set 无 props 是空转假成功，形状校验直接报错
    with pytest.raises(ScenarioError, match="props"):
        _step_runner.run_step({"action": "set", "find": {"objectName": "x"}})
    assert len(_step_runner.driver.set_calls) == 2


def test_run_step_snapshot_root_and_found(monkeypatch, _step_runner):
    seen: list[tuple] = []

    def fake_snapshot(target, prefix, depth, options):
        seen.append((target, prefix, depth, options.max_nodes))
        return {"tree": "T"}

    monkeypatch.setattr(scenario_mod, "snapshot_node", fake_snapshot)
    result = _step_runner.run_step({"action": "snapshot", "max_nodes": 10})
    assert result.status == "pass"
    assert result.detail == {"tree": {"tree": "T"}}
    assert seen[0][0] is ROOT  # 无 find 时拍根节点
    assert seen[0][3] == 10
    result = _step_runner.run_step(
        {"action": "snapshot", "find": {"objectName": "panel"}}
    )
    assert seen[1][0] is _step_runner.driver.find_result  # 有 find 时拍定位到的节点
    assert seen[1][3] == 500  # max_nodes 默认 500


def test_run_step_action_exception_marks_fail(_step_runner):
    _step_runner.driver.click_error = RuntimeError("boom")
    result = _step_runner.run_step({"action": "click", "find": {"objectName": "btn"}})
    assert result.status == "fail"
    assert result.detail["error"] == "RuntimeError: boom"


# ---------------------------------------------------------------------------
# run()
# ---------------------------------------------------------------------------


def _report_runner(tmp_path, steps_spec=None):
    spec = {
        "name": "demo",
        "description": "d",
        "mode": "component",
        "target": "x.qml",
        "steps": steps_spec or [],
    }
    return ScenarioRunner(spec, tmp_path)


def test_run_setup_error_skips_steps_but_still_teardowns(monkeypatch, tmp_path):
    runner = _report_runner(tmp_path, steps_spec=[{"action": "wait"}])
    teardown_calls: list[str] = []

    def _setup():
        raise RuntimeError("boom")

    def _teardown():
        teardown_calls.append("teardown")

    monkeypatch.setattr(runner, "setup", _setup)
    monkeypatch.setattr(runner, "teardown", _teardown)
    report = runner.run()
    assert report["setup_error"] == "RuntimeError: boom"
    assert report["steps"] == []
    assert report["summary"]["steps"] == 0
    assert teardown_calls == ["teardown"]
    assert report["name"] == "demo"
    assert report["isolation"] == {"isolated": False, "home": None}
    assert report["seeded"] == []


def test_run_happy_path_summary_counts(monkeypatch, tmp_path):
    runner = _report_runner(
        tmp_path,
        steps_spec=[
            {"action": "wait"},
            {"action": "assert", "find": {"objectName": "x"}},
        ],
    )
    runner.collector.messages.append(_captured("warning", "w1"))
    runner.collector.messages.append(_captured("critical", "Binding loop detected"))
    runner.collector.messages.append(_captured("warning", "w2"))
    monkeypatch.setattr(runner, "setup", lambda: None)
    monkeypatch.setattr(runner, "teardown", lambda: None)
    steps = [
        StepResult(name="s1", action="wait", status="pass", duration_ms=5),
        StepResult(
            name="s2",
            action="assert",
            status="fail",
            detail={"error": "x"},
            duration_ms=7,
        ),
    ]
    it = iter(steps)
    monkeypatch.setattr(runner, "run_step", lambda raw: next(it))  # noqa: ARG005
    runner._seeded = ["seeded.json"]
    report = runner.run()
    assert report["setup_error"] is None
    assert report["seeded"] == ["seeded.json"]
    assert [s["name"] for s in report["steps"]] == ["s1", "s2"]
    summary = report["summary"]
    assert summary["steps"] == 2
    assert summary["passed"] == 1
    assert summary["failed"] == 1
    assert summary["errors"] == 1  # critical 1 条
    assert summary["warnings"] == 2
    assert summary["binding_loops"] == 1
    assert summary["duration_ms"] >= 0
    assert len(report["messages"]) == 3
    assert report["messages"][1]["message"] == "Binding loop detected"


def test_run_teardown_error_swallowed(monkeypatch, tmp_path):
    runner = _report_runner(tmp_path)
    monkeypatch.setattr(runner, "setup", lambda: None)

    def _teardown():
        raise RuntimeError("teardown boom")

    monkeypatch.setattr(runner, "teardown", _teardown)
    monkeypatch.setattr(
        runner, "run_step", lambda raw: StepResult(name="s", action="wait")
    )  # noqa: ARG005
    report = runner.run()  # 不抛错
    assert report["summary"]["steps"] == 0  # steps 为空（spec 无 steps）


# ---------------------------------------------------------------------------
# expand_placeholders / run_scenario_file / discover_scenarios
# ---------------------------------------------------------------------------


def test_expand_placeholders_all_three():
    raw = "today={{today}} root={{repo_root}} url={{builtin_repo_url}}"
    out = expand_placeholders(raw, REPO_ROOT)
    assert f"today={date.today().isoformat()}" in out
    assert f"root={REPO_ROOT.resolve().as_posix()}" in out
    assert out.endswith(
        (REPO_ROOT / "resources/ott-repo/ott-repo.json").resolve().as_uri()
    )
    assert "{{" not in out


def test_run_scenario_file_schema_ok_and_none(monkeypatch, tmp_path):
    seen: list[dict] = []

    class _FakeScenarioRunner:
        def __init__(self, spec, repo_root):  # noqa: ARG002
            seen.append(spec)

        def run(self):
            return {"ran": True}

    monkeypatch.setattr(scenario_mod, "ScenarioRunner", _FakeScenarioRunner)
    path = tmp_path / "demo.yaml"
    path.write_text(
        "schema: ui-probe/scenario@1\nname: demo\nmode: component\n", encoding="utf-8"
    )
    assert run_scenario_file(path, tmp_path) == {"ran": True}
    assert seen[0]["name"] == "demo"
    path.write_text("name: no-schema\n", encoding="utf-8")  # schema 缺省也接受
    assert run_scenario_file(path, tmp_path) == {"ran": True}
    assert seen[1]["name"] == "no-schema"


def test_run_scenario_file_wrong_schema_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(scenario_mod, "ScenarioRunner", lambda spec, root: None)  # noqa: ARG005
    path = tmp_path / "bad.yaml"
    path.write_text("schema: ui-probe/other@9\nname: bad\n", encoding="utf-8")
    with pytest.raises(ScenarioError, match="场景 schema 应为 ui-probe/scenario@1"):
        run_scenario_file(path, tmp_path)


def test_discover_scenarios_sorted_yaml_only(tmp_path):
    base = tmp_path / "tools/ui_probe/scenarios"
    base.mkdir(parents=True)
    (base / "b.yaml").write_text("x", encoding="utf-8")
    (base / "a.yaml").write_text("x", encoding="utf-8")
    (base / "c.txt").write_text("x", encoding="utf-8")
    assert discover_scenarios(tmp_path) == [base / "a.yaml", base / "b.yaml"]


# ---------------------------------------------------------------------------
# run_scenario_isolated
# ---------------------------------------------------------------------------


@pytest.fixture
def _isolated_fakes(monkeypatch, tmp_path):
    iso = tmp_path / "iso"
    iso.mkdir()
    monkeypatch.setattr(tempfile, "mkdtemp", lambda prefix, dir: str(iso))  # noqa: ARG005
    monkeypatch.setattr(env_mod, "create_isolated_home", lambda p: p / "home")
    monkeypatch.setattr(env_mod, "isolated_env", lambda home: {"HOME": str(home)})
    return iso


def _base_report(**overrides):
    report = {
        "schema": "ui-probe/scenario@1",
        "name": "demo",
        "mode": "component",
        "target": "x.qml",
        "setup_error": None,
        "steps": [],
        "messages": [],
        "summary": {
            "steps": 0,
            "passed": 0,
            "failed": 0,
            "errors": 0,
            "warnings": 0,
            "binding_loops": 0,
            "duration_ms": 0,
        },
    }
    report.update(overrides)
    return report


def test_run_scenario_isolated_report_with_late_messages(
    monkeypatch, _isolated_fakes, tmp_path
):
    iso = _isolated_fakes
    report = _base_report()
    report["messages"] = [
        {
            "severity": "info",
            "category": "qml",
            "message": "early",
            "file": "a.qml",
            "line": 1,
        }
    ]
    seen_env: list[dict] = []

    def fake_run(cmd, capture_output, text, encoding, errors, timeout, cwd, env):  # noqa: ARG001
        seen_env.append(dict(env))
        out = Path(cmd[cmd.index("--out") + 1])
        out.write_text(
            json.dumps({"scenarios": [report]}, ensure_ascii=False), encoding="utf-8"
        )
        return types.SimpleNamespace(
            returncode=0,
            stderr=(
                "12:00:00 [WARNING] [Qt:qml] late boom\n"
                "QThread: Destroyed while thread is still running\n"
            ),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    got = run_scenario_isolated(tmp_path / "demo.yaml", REPO_ROOT)
    assert got["name"] == "demo"
    assert len(got["messages"]) == 3  # 既有 1 条 + 退出期 2 条
    assert got["messages"][0]["message"] == "early"
    assert got["messages"][1]["message"] == "late boom"
    assert got["messages"][1]["severity"] == "warning"
    assert got["messages"][2]["severity"] == "critical"  # _RAW_FATAL 行
    assert got["summary"]["warnings"] == 1
    assert got["summary"]["errors"] == 1
    assert got["summary"]["exit_phase_messages"] == 2
    assert seen_env[0]["HOME"] == str(iso / "home")
    assert str(REPO_ROOT / "tools") in seen_env[0]["PYTHONPATH"]
    assert not iso.exists()  # 收尾删除隔离目录


def test_run_scenario_isolated_no_report(monkeypatch, _isolated_fakes, tmp_path):
    iso = _isolated_fakes
    seen_cmd: list[list] = []

    def fake_run(cmd, capture_output, text, encoding, errors, timeout, cwd, env):  # noqa: ARG001
        seen_cmd.append(list(cmd))
        return types.SimpleNamespace(returncode=3, stderr="boom\n" * 500)

    monkeypatch.setattr(subprocess, "run", fake_run)
    got = run_scenario_isolated(tmp_path / "demo.yaml", REPO_ROOT)
    assert got["name"] == "demo"
    assert got["mode"] == "unknown"
    assert "子进程无报告产出（exit=3）" in got["setup_error"]
    assert got["setup_error"].endswith("boom\n")  # 只取 stderr 末尾 1500 字符
    assert len(got["setup_error"]) == len("子进程无报告产出（exit=3）：") + 1500
    assert got["summary"] == {
        "steps": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "warnings": 0,
        "binding_loops": 0,
        "duration_ms": 0,
    }
    assert seen_cmd[0][:3] == [sys.executable, "-m", "ui_probe.scenario"]
    assert "--in-process" in seen_cmd[0]  # 防无限递归的关键参数
    assert not iso.exists()


# ---------------------------------------------------------------------------
# run_selfcheck
# ---------------------------------------------------------------------------


def _selfcheck_report(failed_names, must_pass_status="pass", must_pass_present=True):
    steps = [
        {"name": name, "status": "fail", "duration_ms": 300} for name in failed_names
    ]
    if must_pass_present:
        # ADR-726：必过步两条（轮询等待 + key.find 按键）
        for must_pass_name in (
            "轮询等待应立即成立",
            "带收件人的按键应成立（key.find 先聚焦）",
        ):
            steps.append(
                {
                    "name": must_pass_name,
                    "status": must_pass_status,
                    "duration_ms": 10,
                }
            )
    return {
        "steps": steps,
        "summary": {"failed": sum(1 for s in steps if s["status"] == "fail")},
    }


def _install_selfcheck_runner(monkeypatch, report):
    class _FakeScenarioRunner:
        def __init__(self, spec, repo_root):  # noqa: ARG002
            pass

        def run(self):
            return report

    monkeypatch.setattr(scenario_mod, "ScenarioRunner", _FakeScenarioRunner)


def test_run_selfcheck_ok(monkeypatch, tmp_path):
    _install_selfcheck_runner(
        monkeypatch,
        _selfcheck_report(
            [
                "必然失败的断言",
                "必然定位不到的节点",
                "轮询等待必然超时（wait.until）",
                "轮询断言必然超时（assert.timeout_ms）",
                "轮询点击必然超时（click.timeout_ms）",
                "轮询按键定位必然超时（key.find）",
                "轮询 type expect 必然超时（type.expect）",
                "轮询 call expect 必然超时（call.expect）",
            ]
        ),
    )
    result = run_selfcheck(tmp_path)
    assert result["ok"] is True
    assert result["expected_failures"] == 8
    assert result["actual_failures"] == 8
    assert len(result["detail"]) == 10


def test_run_selfcheck_wrong_failure_count(monkeypatch, tmp_path):
    _install_selfcheck_runner(monkeypatch, _selfcheck_report(["必然失败的断言"]))
    assert run_selfcheck(tmp_path)["ok"] is False


def test_run_selfcheck_polled_too_fast(monkeypatch, tmp_path):
    report = _selfcheck_report(
        [
            "必然失败的断言",
            "必然定位不到的节点",
            "轮询等待必然超时（wait.until）",
            "轮询断言必然超时（assert.timeout_ms）",
            "轮询点击必然超时（click.timeout_ms）",
            "轮询按键定位必然超时（key.find）",
            "轮询 type expect 必然超时（type.expect）",
            "轮询 call expect 必然超时（call.expect）",
        ]
    )
    report["steps"][2]["duration_ms"] = 100  # 轮询失败没等够 250ms
    _install_selfcheck_runner(monkeypatch, report)
    assert run_selfcheck(tmp_path)["ok"] is False


def test_run_selfcheck_must_pass_missing(monkeypatch, tmp_path):
    _install_selfcheck_runner(
        monkeypatch,
        _selfcheck_report(
            [
                "必然失败的断言",
                "必然定位不到的节点",
                "轮询等待必然超时（wait.until）",
                "轮询断言必然超时（assert.timeout_ms）",
                "轮询点击必然超时（click.timeout_ms）",
                "轮询按键定位必然超时（key.find）",
                "轮询 type expect 必然超时（type.expect）",
                "轮询 call expect 必然超时（call.expect）",
            ],
            must_pass_present=False,
        ),
    )
    assert run_selfcheck(tmp_path)["ok"] is False


def test_run_selfcheck_must_pass_failed(monkeypatch, tmp_path):
    _install_selfcheck_runner(
        monkeypatch,
        _selfcheck_report(
            [
                "必然失败的断言",
                "必然定位不到的节点",
                "轮询等待必然超时（wait.until）",
                "轮询断言必然超时（assert.timeout_ms）",
                "轮询点击必然超时（click.timeout_ms）",
                "轮询按键定位必然超时（key.find）",
                "轮询 type expect 必然超时（type.expect）",
                "轮询 call expect 必然超时（call.expect）",
            ],
            must_pass_status="fail",
        ),
    )
    result = run_selfcheck(tmp_path)
    assert result["ok"] is False
    assert result["actual_failures"] == 10


# ---------------------------------------------------------------------------
# main() CLI
# ---------------------------------------------------------------------------


def _cli_report(name="demo", failed=0, setup_error=None):
    return _base_report(
        name=name,
        setup_error=setup_error,
        summary={
            "steps": 1,
            "passed": 1 - failed,
            "failed": failed,
            "errors": 0,
            "warnings": 0,
            "binding_loops": 0,
            "duration_ms": 5,
        },
    )


def test_main_selfcheck_ok_and_fail(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        scenario_mod, "run_selfcheck", lambda root: {"ok": True, "detail": []}
    )
    assert main(["--repo-root", str(tmp_path), "--selfcheck"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    monkeypatch.setattr(
        scenario_mod, "run_selfcheck", lambda root: {"ok": False, "detail": []}
    )
    assert main(["--repo-root", str(tmp_path), "--selfcheck"]) == 1


def test_main_no_paths_returns_2(capsys):
    assert main([]) == 2
    assert "未指定场景" in capsys.readouterr().err


def test_main_in_process_prints_compact_json(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        scenario_mod,
        "run_scenario_file",
        lambda p, root: _cli_report(name=Path(p).stem),
    )
    rc = main(
        [
            "--repo-root",
            str(tmp_path),
            "--scenario",
            "a.yaml",
            "--scenario",
            "b.yaml",
            "--in-process",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "ui-probe/scenario@1"
    assert payload["repo_root"] == str(tmp_path)
    assert [r["name"] for r in payload["scenarios"]] == ["a", "b"]
    assert payload["summary"] == {"total": 2, "passed": 2, "failed": 0}


def test_main_failed_scenario_returns_1(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        scenario_mod, "run_scenario_file", lambda p, root: _cli_report(failed=1)
    )
    assert main(["--scenario", "a.yaml", "--in-process"]) == 1


def test_main_all_uses_isolated_runner(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        scenario_mod, "discover_scenarios", lambda root: [tmp_path / "a.yaml"]
    )
    monkeypatch.setattr(
        scenario_mod,
        "run_scenario_isolated",
        lambda p, root, timeout=180: _cli_report(name="a"),
    )

    def _must_not_run(p, root):  # noqa: ARG001
        raise AssertionError("--all 不应走进程内")

    monkeypatch.setattr(scenario_mod, "run_scenario_file", _must_not_run)
    assert main(["--repo-root", str(tmp_path), "--all"]) == 0


def test_main_out_pretty_writes_file_and_flag_lines(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        scenario_mod, "run_scenario_file", lambda p, root: _cli_report()
    )
    out = tmp_path / "report.json"
    rc = main(["--scenario", "a.yaml", "--in-process", "--out", str(out), "--pretty"])
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert text.endswith("\n")
    payload = json.loads(text)
    assert payload["summary"]["passed"] == 1
    assert '"scenarios": [\n' in text  # pretty 缩进 2 格
    printed = capsys.readouterr().out
    assert "[PASS] demo（component）：步骤 1/1，错误 0，警告 0，绑定环 0" in printed
    assert f"-> {out}" in printed


def test_main_out_compact_and_fail_flag(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        scenario_mod, "run_scenario_file", lambda p, root: _cli_report(failed=1)
    )
    out = tmp_path / "report.json"
    rc = main(["--scenario", "a.yaml", "--in-process", "--out", str(out)])
    assert rc == 1
    text = out.read_text(encoding="utf-8")
    assert text.count("\n") == 1  # 紧凑输出恰好一个换行（文末）
    assert '": ' not in text  # 紧凑分隔符：键后无空格
    assert "[FAIL] demo" in capsys.readouterr().out


def test_main_setup_error_counts_as_failed(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        scenario_mod,
        "run_scenario_file",
        lambda p, root: _cli_report(setup_error="boom"),
    )
    assert main(["--scenario", "a.yaml", "--in-process"]) == 1


# ---------------------------------------------------------------------------
# __main__ 守卫
# ---------------------------------------------------------------------------


def test_main_guard(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["scenario"])
    # runpy 重跑已导入的模块会报 RuntimeWarning（模块已在 sys.modules），预期内、消掉。
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as exc:
            runpy.run_module("ui_probe.scenario", run_name="__main__")
    assert exc.value.code == 2  # 无场景 argv → main() 返回 2


def test_run_step_type_without_expect(_step_runner):
    result = _step_runner.run_step(
        {"action": "type", "find": {"role": "text-input"}, "text": "ab"}
    )
    assert result.status == "pass"
    assert result.detail["text"] == "ab"
    assert "failures" not in result.detail


def test_run_step_call_with_expect_no_failures(monkeypatch, _step_runner):
    monkeypatch.setattr(scenario_mod, "invoke_callable", lambda obj, method, args: "ok")
    calls = _fake_outcome(monkeypatch, actual={"props": {"ready": True}})
    result = _step_runner.run_step(
        {
            "action": "call",
            "find": {"objectName": "b"},
            "method": "m",
            "expect": {"prop_true": ["ready"]},
        }
    )
    assert result.status == "pass"
    assert result.detail["returned"] == "ok"
    assert result.detail["props"] == {"ready": True}
    assert len(calls) == 1


def test_run_scenario_isolated_report_without_late_messages(
    monkeypatch, _isolated_fakes, tmp_path
):
    report = _base_report()
    report["messages"] = [{"severity": "info", "message": "hi"}]

    def fake_run(cmd, capture_output, text, encoding, errors, timeout, cwd, env):  # noqa: ARG001
        out = Path(cmd[cmd.index("--out") + 1])
        out.write_text(
            json.dumps({"scenarios": [report]}, ensure_ascii=False), encoding="utf-8"
        )
        return types.SimpleNamespace(returncode=0, stderr="plain stdout noise\n")

    monkeypatch.setattr(subprocess, "run", fake_run)
    got = run_scenario_isolated(tmp_path / "demo.yaml", REPO_ROOT)
    assert got["messages"] == [
        {"severity": "info", "message": "hi"}
    ]  # 无退出期消息，不追加
    assert "exit_phase_messages" not in got["summary"]
    assert got["summary"]["warnings"] == 0
