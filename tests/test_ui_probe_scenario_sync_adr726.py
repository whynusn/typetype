"""ADR-726：场景关窗同步点与按键收件人静态守卫。

起因：PR #55 CI 三平台红，唯一可见失败是
``app-settings-login-entry`` 最后一步 Bridge 没收到 AI 新地址，
本地却全过。根因类是假同步点——「登录按钮 visible」在对话框
打开期间也为真，等待立即成立，紧跟的点击/Enter 与未落定的
遮罩、关窗焦点恢复竞态，慢机器上 Enter 没进字段。

守卫口径：
- 关窗同步必须等对话框内容消失（``exists: false``），不能用
  框外元素的 ``visible: true`` 冒充；
- 关键 Enter 用 ``key.find`` 声明收件人，引擎先聚焦并核实
  ``activeFocus`` 再发键（app 模式）；
- 全场景不得再出现「名字说已关、判据是 visible: true」的步骤。
"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = REPO_ROOT / "tools" / "ui_probe" / "scenarios"


def _steps(name: str) -> list[dict]:
    spec = yaml.safe_load((SCENARIOS / name).read_text(encoding="utf-8"))
    return spec["steps"]


def _index(steps: list[dict], predicate) -> int:
    for i, step in enumerate(steps):
        if predicate(step):
            return i
    raise AssertionError("未找到目标步骤")


def _is_exists_false(step: dict, object_name: str) -> bool:
    return (
        step.get("action") == "assert"
        and (step.get("find") or {}).get("objectName") == object_name
        and (step.get("expect") or {}).get("exists") is False
        and int(step.get("timeout_ms", 0)) > 0
    )


def test_login_entry_waits_for_dialog_content_gone_before_ai_field():
    steps = _steps("app-settings-login-entry.yaml")
    esc = _index(steps, lambda s: s.get("action") == "key" and s.get("key") == "Escape")
    gone = _index(steps, lambda s: _is_exists_false(s, "wenlaiUsernameField"))
    click_ai = _index(
        steps,
        lambda s: (
            s.get("action") == "click"
            and (s.get("find") or {}).get("objectName") == "aiBaseUrlField"
        ),
    )
    assert esc < gone < click_ai


def test_login_entry_enter_declares_recipient_and_focus_checked():
    steps = _steps("app-settings-login-entry.yaml")
    focus_wait = _index(
        steps,
        lambda s: (
            s.get("action") == "wait"
            and ((s.get("until") or {}).get("find") or {}).get("objectName")
            == "aiBaseUrlField"
            and "activeFocus"
            in (((s.get("until") or {}).get("expect") or {}).get("prop_true") or [])
        ),
    )
    enter = _index(
        steps,
        lambda s: (
            s.get("action") == "key"
            and s.get("key") == "Return"
            and (s.get("find") or {}).get("objectName") == "aiBaseUrlField"
        ),
    )
    assert focus_wait < enter


def test_hub_rename_and_delete_wait_for_dialog_content_gone():
    steps = _steps("app-hub-interaction-pass3.yaml")
    enter = _index(
        steps,
        lambda s: (
            s.get("action") == "key"
            and s.get("key") == "Return"
            and (s.get("find") or {}).get("objectName") == "renameTextField"
        ),
    )
    gone = _index(steps, lambda s: _is_exists_false(s, "renameTextField"))
    click_row = _index(
        steps,
        lambda s: (
            s.get("action") == "click"
            and (s.get("find") or {}).get("text_equals") == "改名后文章"
        ),
    )
    assert enter < gone < click_row

    confirm_gone = _index(
        steps,
        lambda s: (
            s.get("action") == "assert"
            and (s.get("find") or {}).get("text") == "确定要删除文章"
            and (s.get("expect") or {}).get("exists") is False
        ),
    )
    article = _index(
        steps,
        lambda s: (
            "未删" in (s.get("name") or "")
            and (s.get("expect") or {}).get("visible") is True
        ),
    )
    assert confirm_gone < article


def test_no_scenario_uses_visible_true_as_dialog_closed_proof():
    offenders = []
    for path in sorted(SCENARIOS.glob("*.yaml")):
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        for step in spec.get("steps", []):
            name = step.get("name") or ""
            expect = (step.get("until") or {}).get("expect") or step.get("expect") or {}
            if "已关" in name and expect.get("visible") is True:
                offenders.append(f"{path.name}: {name}")
    assert not offenders, f"假关窗同步点（visible 证明不了已关）：{offenders}"


def test_key_find_engine_wiring():
    scenario_src = (REPO_ROOT / "tools" / "ui_probe" / "scenario.py").read_text(
        encoding="utf-8"
    )
    interact_src = (REPO_ROOT / "tools" / "ui_probe" / "interact.py").read_text(
        encoding="utf-8"
    )
    assert "driver.focus(" in scenario_src
    assert "def focus(" in interact_src
    # app 模式必须核实 activeFocus 落点，组件模式无窗口才跳过
    assert 'self.window is not None and not obj.property("activeFocus")' in interact_src
