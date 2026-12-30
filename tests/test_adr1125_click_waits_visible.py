"""ADR-1125：场景 click 等可见 + 弹窗摘要条件等待守卫。

2026-12-30 macOS CI（PR 事件）失败：app-open-library-dialogs-keyboard
的 J2 步 click trustConfirmButton 报「目标不可见」；同 head 的 push
事件 macOS 全绿、此前多轮全绿。根因是同步点太弱：

- 引擎 ``click`` 的 timeout 只等节点存在（locate_until），条件可见
  控件（信任行随摘要回包才出现）在回包前已在对象树里，慢机器上
  拿到不可见节点直接假失败；
- 场景在打开管理弹窗后用固定 ``wait ms: 1000`` 等摘要刷新，固定
  时长在慢 runner 上不够，且没有可观测的完成信号。

修复口径：非豁免 click 在 timeout 预算内轮询到可见 + 使能（每轮
重新定位，超时仍由 ADR-727 落点核实报具体原因）；豁免点击
（allow_unreachable）保持一次性定位。场景三处摘要等待改条件等待
（信任行 / 钉扎区 visible），不再靠固定时长猜回包落地。
"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCENARIO = (
    REPO_ROOT
    / "tools"
    / "ui_probe"
    / "scenarios"
    / "app-open-library-dialogs-keyboard.yaml"
)


def test_click_waits_until_visible_and_enabled_within_budget():
    src = (REPO_ROOT / "tools" / "ui_probe" / "interact.py").read_text(encoding="utf-8")
    assert "def locate_clickable_until(" in src
    body = src[src.index("def locate_clickable_until(") :]
    body = body[: body.index("\n    def ", 10)]
    # 总预算口径：定位与等可见共用一个 deadline，每轮重新定位。
    assert "deadline = time.monotonic()" in body
    assert "self.locate_until(selector, remaining_ms)" in body
    assert "obj.isVisible() and obj.isEnabled()" in body
    # 超时不吞错：返回节点交给 click 的 ADR-727 落点核实报错。
    assert "目标不可见，点击落空" in src
    assert "目标已禁用，点击不会生效" in src


def test_allow_unreachable_click_keeps_one_shot_locate():
    src = (REPO_ROOT / "tools" / "ui_probe" / "interact.py").read_text(encoding="utf-8")
    click = src[src.index("    def click(") :]
    click = click[: click.index("\n    def ", 10)]
    assert "if allow_unreachable:" in click
    assert "self.locate_until(selector, timeout_ms)" in click
    assert "self.locate_clickable_until(selector, timeout_ms)" in click


def test_dialog_scenario_waits_on_summary_visibility_not_fixed_sleep():
    spec = yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))
    steps = spec["steps"]
    waits = [
        s
        for s in steps
        if s.get("action") == "wait"
        and (s.get("until") or {}).get("expect", {}).get("visible") is True
    ]
    targets = [(s["until"]["find"] or {}).get("objectName") for s in waits]
    # 两次打开待确认订阅等信任行、raw 坏订阅等钉扎区。
    assert targets.count("trustConfirmButton") == 2, targets
    assert targets.count("pinRefField") == 1, targets
    for step in waits:
        if (step["until"]["find"] or {}).get("objectName") in (
            "trustConfirmButton",
            "pinRefField",
        ):
            assert step.get("timeout_ms", 0) >= 10000, step
    # 固定时长等摘要的旧同步点不得回来。
    assert not any(
        s.get("action") == "wait" and s.get("ms") and "摘要" in (s.get("name") or "")
        for s in steps
    )


def test_trust_click_is_preceded_by_visibility_wait():
    spec = yaml.safe_load(SCENARIO.read_text(encoding="utf-8"))
    steps = spec["steps"]
    for idx, step in enumerate(steps):
        if (
            step.get("action") == "click"
            and (step.get("find") or {}).get("objectName") == "trustConfirmButton"
            and "J2：" in (step.get("name") or "")
        ):
            prev = steps[idx - 1]
            assert prev.get("action") == "wait", prev
            assert (prev.get("until") or {}).get("find", {}).get(
                "objectName"
            ) == "trustConfirmButton"
            return
    raise AssertionError("没找到 J2 点信任步")
