"""ADR-727：场景 click/type 假成功收口静态守卫。

ADR-726 修了关窗假同步点与按键收件人；同类假成功还有三处：
- ``click`` 不核实落点：目标被未落定遮罩盖住 / 不可见 / 已禁用
  时事件照发、步骤照 pass，点击被吃掉要等后续断言才显形；
- ``type``（ime/key）不核实焦点落点：关窗焦点恢复抢走焦点时
  文本静默打进别的字段；
- ``type``/``call`` 的 ``expect`` 一次性求值：异步回包晚一帧
  落地时慢机器误报、快机器掩盖（assert 早已轮询，口径不一）。

守卫口径：
- click 前核实可见 + 使能 + 命中链含目标；同级 MouseArea
  合法覆盖须在步骤显式声明 ``allow_unreachable``，且全场景
  声明处必须带注释说明（防滥用成新假成功通道）；
- type app 模式核实 ``activeFocus``（组件模式无窗口跳过）；
- type/call expect 走轮询求值；
- 文本字段的 Return 必须声明收件人（焦点链类 Enter 除外，
  数量钉死，新增须评审）。
"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = REPO_ROOT / "tools" / "ui_probe" / "scenarios"


def _all_steps() -> list[tuple[str, dict]]:
    out = []
    for path in sorted(SCENARIOS.glob("*.yaml")):
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        out.extend((path.name, step) for step in spec.get("steps", []))
    return out


def test_click_engine_verifies_visibility_enabled_and_hit_chain():
    src = (REPO_ROOT / "tools" / "ui_probe" / "interact.py").read_text(encoding="utf-8")
    assert "def _mouse_blocker(" in src
    assert "目标不可见，点击落空" in src
    assert "目标已禁用，点击不会生效" in src
    assert "目标被覆盖，点击会被吃掉" in src
    assert "allow_unreachable" in src


def test_type_engine_verifies_focus_landing_in_app_mode():
    src = (REPO_ROOT / "tools" / "ui_probe" / "interact.py").read_text(encoding="utf-8")
    assert "焦点没落到输入目标上" in src


def test_type_and_call_expect_poll_like_assert():
    src = (REPO_ROOT / "tools" / "ui_probe" / "scenario.py").read_text(encoding="utf-8")
    assert src.count("self._evaluate_step_expect(step, selector, root)") == 2
    assert "def _evaluate_step_expect(" in src


def test_allow_unreachable_declarations_are_explicit_and_counted():
    declared = [
        (name, step.get("name") or "")
        for name, step in _all_steps()
        if step.get("action") == "click" and step.get("allow_unreachable")
    ]
    # 数量钉死：新增 allow_unreachable 须评审确属同级 MouseArea
    # 合法覆盖，并同步改这里（ADR-727 初始清单见 ADR 正文）。
    assert len(declared) == _ALLOW_UNREACHABLE_COUNT, declared


# ADR-727 全场景实跑后确认的合法覆盖清单长度（见 ADR 正文）。
_ALLOW_UNREACHABLE_COUNT = 3


def test_login_text_field_enters_declare_recipient():
    spec = yaml.safe_load(
        (SCENARIOS / "app-settings-login-entry.yaml").read_text(encoding="utf-8")
    )
    returns = [
        s
        for s in spec["steps"]
        if s.get("action") == "key" and s.get("key") == "Return"
    ]
    assert returns and all(s.get("find") for s in returns)


def test_focus_chain_return_count_is_pinned():
    """无收件人 Return 只剩焦点链类（列表行/历史区 Enter）。

    这类步骤测的正是当前焦点落点，预聚焦会掩盖焦点链回归；
    数量钉死，新增无收件人 Return 须评审是否应声明收件人。
    """
    bare = [
        (name, step.get("name") or "")
        for name, step in _all_steps()
        if step.get("action") == "key"
        and step.get("key") == "Return"
        and not step.get("find")
    ]
    assert len(bare) == 5, bare
