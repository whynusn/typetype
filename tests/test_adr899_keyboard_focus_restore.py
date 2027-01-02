"""ADR-899：CI 收口（五）——开源文库键盘收起组后焦点行落回组头。

PR #55 head 3f6624f4 CI 十六项十五绿，macOS 一事件场景
app-open-library-keyboard 五步 assert 连环失败：Left 在条目行收起组
后 Right 没能重新展开（groupExpanded 仍 false），Down 卡在
currentIndex 0、classic_sentences 行不存在、Enter 落在组头把组
展开又收起、载入断言落空。另一事件同 head macOS 全过，Linux
本地零间隔连按 Left→Right 也全过——收起删掉当前条目行后，
ListView 的 currentIndex/currentItem 清理时序平台间不一致，
键盘判定读 delegate 的 expanded 角色缓存或依赖当前行存续都会
被吞。修复：展开态问模型真值（isExpanded 槽），切换后焦点行
按模型行号（groupRowIndex 槽）确定地落回组头/历史行。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from src.backend.presentation.models.open_library_model import OpenLibraryListModel

REPO_ROOT = Path(__file__).resolve().parents[1]
PANEL = REPO_ROOT / "src/qml/components/RepoEntriesPanel.qml"
SCENARIO = REPO_ROOT / "tools/ui_probe/scenarios/app_open_library_keyboard.yaml"
SCENARIO_TEST = REPO_ROOT / "tests/ui_probe/test_scenario.py"


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QCoreApplication.instance() or QCoreApplication([])
    yield app


def _e(authority, entry_id, *, stype="ott-instance"):
    return {
        "entry_id": entry_id,
        "_authority": authority,
        "_source_label": authority,
        "_source_type": stype,
        "_repo_url": "https://example.com/r1",
        "_repo_name": "r1",
        "title": entry_id,
    }


def test_is_expanded_slot_reads_model_truth():
    """isExpanded 与行结构同口径：默认展开、切换、搜索态都一致。"""
    m = OpenLibraryListModel()
    m.set_entries([_e("a", "1"), _e("b", "2")])
    assert m.isExpanded("a") is True
    assert m.isExpanded("b") is False
    m.toggleGroup("a")
    assert m.isExpanded("a") is False
    m.toggleGroup("a")
    assert m.isExpanded("a") is True
    # 未知组不冒充展开。
    assert m.isExpanded("missing") is False


def test_group_row_index_tracks_header_and_history():
    """groupRowIndex 给出切换后的当前行号，多组不落回首行。"""
    m = OpenLibraryListModel()
    m.set_entries(
        [_e("a", "1"), _e("a", "2")]
        + [_e("r", str(i), stype="ott-rule") for i in range(3)]
    )
    # a 组展开（H E E），r 组收起（H）：组头行号 0 / 3。
    assert m.groupRowIndex("a", "header") == 0
    assert m.groupRowIndex("r", "header") == 3
    assert m.groupRowIndex("r", "history") == -1  # 收起时无历史行
    m.toggleGroup("r")
    # r 展开：H E Y，历史行在 5。
    assert m.groupRowIndex("r", "header") == 3
    assert m.groupRowIndex("r", "history") == 5
    m.toggleHistory("r")
    # 历史展开：H E E E Y，历史行移到 7，组头不动。
    assert m.groupRowIndex("r", "history") == 7
    assert m.groupRowIndex("r", "header") == 3
    m.toggleGroup("a")
    # a 收起后 r 组头前移，行号随模型走。
    assert m.groupRowIndex("a", "header") == 0
    assert m.groupRowIndex("r", "header") == 1


def test_group_row_index_rejects_poison():
    """毒化键/种类一律 -1，不抛穿槽函数（ADR-716 同口径）。"""
    m = OpenLibraryListModel()
    m.set_entries([_e("a", "1")])
    assert m.groupRowIndex("missing", "header") == -1
    assert m.groupRowIndex("a", "entry") == -1
    assert m.groupRowIndex("a", "") == -1
    assert m.groupRowIndex("", "header") == -1
    assert m.groupRowIndex("x" * 5000, "header") == -1


def test_qml_keyboard_reads_model_truth_and_restores_row():
    """QML 键盘三处接线：问模型真值、切换后落回组头/历史行。"""
    code = PANEL.read_text(encoding="utf-8")
    assert "root.olModel.isExpanded(info.groupKey)" in code
    assert "root.olModel.groupRowIndex(key, kind)" in code
    assert 'root._restoreKeyboardRow(info.groupKey, "header")' in code
    assert 'root._restoreKeyboardRow(info.groupKey, "history")' in code
    # 恢复焦点行必须同时给列表键盘焦点，否则方向键无收件人。
    restore = code.split("function _restoreKeyboardRow", 1)[1].split(
        "function _activateCurrentRow", 1
    )[0]
    assert "groupList.currentIndex = idx" in restore
    assert "groupList.forceActiveFocus()" in restore


def test_scenario_asserts_focus_row_lands_on_header_after_collapse():
    """场景锁死契约：Left 收起后 currentIndex 回组头、组头 rowFocused。"""
    text = SCENARIO.read_text(encoding="utf-8")
    collapse = text.index("prop_false: [groupExpanded]")
    right = text.index("key: Right", collapse)
    between = text[collapse:right]
    assert "prop_equals: {currentIndex: 0}" in between
    assert "prop_true: [rowFocused]" in between


def test_scenario_failure_detail_puts_failures_first():
    """失败摘要 failures 前置，CI 日志看得到期望 vs 实际（ADR-899）。"""
    code = SCENARIO_TEST.read_text(encoding="utf-8")
    assert 'detail.get("failures")' in code
    assert "{head}" in code
