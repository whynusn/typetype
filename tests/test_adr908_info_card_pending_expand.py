"""ADR-908：CI 收口（六）——信息卡预览未到时展开意图不被吞。

PR #55 head 368d04c7（ADR-907 推送后）CI 十六项十五绿，
macOS 一事件失败（另一事件同 head macOS 全过），唯一失败
``test_every_scenario_passes``：场景 app-typing-keyboard-nav
在信息卡 Space 后断言 ``_expanded`` 期望 true、实际 False
（断言默认轮询 5 秒仍为 false，不是时序抖动）。

根因：选中条目先同步写标题、预览内容经 bridge 信号异步
到达（TextLoadHubPage onPreviewLoadedRequested），而
TextInfoCard._toggleExpanded 带 ``content.length > 0`` 守卫
——预览未到时 Space/Enter/点击/读屏 Press 全部被吞，内容
到达后也不展开。慢机器上真人同样中招：选中后立刻按
Space 毫无反应。修复：展开意图先记下，高度/内容区/复制
钮的可见绑定本就自带 content 守卫，内容到达即按意图
展开；内容永不到达时无视觉变化，chevron 与
Accessible.checkable 仍只在有内容时出现。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QMetaObject

REPO_ROOT = Path(__file__).resolve().parents[1]
CARD = REPO_ROOT / "src/qml/typing/TextInfoCard.qml"
sys.path.insert(0, str(REPO_ROOT / "tools"))

from ui_probe.loader import OffscreenHarness  # noqa: E402


@pytest.fixture(scope="module")
def card():
    harness = OffscreenHarness(REPO_ROOT)
    result = harness.load(CARD)
    assert result.ok, [e["message"] for e in result.load_errors]
    item = harness._instances[-1]
    yield item
    harness.close()


def _reset(item) -> None:
    item.setProperty("title", "中五百")
    item.setProperty("content", "")
    item.setProperty("_expanded", False)


def test_toggle_before_preview_arrives_is_remembered(card):
    """预览未到先按展开：意图记下，内容到达即展开。"""
    _reset(card)
    QMetaObject.invokeMethod(card, "_toggleExpanded")
    assert card.property("_expanded") is True
    card.setProperty("content", "正文预览")
    assert card.property("_expanded") is True


def test_toggle_twice_before_preview_cancels_intent(card):
    """预览未到连按两次：意图抵消，内容到达保持折叠。"""
    _reset(card)
    QMetaObject.invokeMethod(card, "_toggleExpanded")
    QMetaObject.invokeMethod(card, "_toggleExpanded")
    assert card.property("_expanded") is False
    card.setProperty("content", "正文预览")
    assert card.property("_expanded") is False


def test_toggle_with_content_still_flips(card):
    """有内容时行为不变：翻开再翻收。"""
    _reset(card)
    card.setProperty("content", "正文预览")
    QMetaObject.invokeMethod(card, "_toggleExpanded")
    assert card.property("_expanded") is True
    QMetaObject.invokeMethod(card, "_toggleExpanded")
    assert card.property("_expanded") is False


def test_no_content_never_promises_expandable():
    """无内容不宣告 checkable/chevron，可见绑定自带守卫。"""
    s = CARD.read_text(encoding="utf-8")
    assert "Accessible.checkable: root.content.length > 0" in s
    assert "Accessible.checked: root.content.length > 0 && root._expanded" in s
    assert "visible: root._expanded && root.content.length > 0" in s
    # 翻转入口不再带 content 守卫（旧守卫只剩复制钮一处）。
    toggle = s.split("function _toggleExpanded()")[1].split("}")[0]
    code = "\n".join(
        line for line in toggle.splitlines() if not line.strip().startswith("//")
    )
    assert "content.length" not in code
