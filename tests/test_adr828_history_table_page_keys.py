"""ADR-828：跟打历史表翻页键收口（PageUp/PageDown + Ctrl+Home/End）。

盘点实证（真实 app 离屏探针，560×440 注入 60 行）：历史表
键盘模型只有上下单步（ADR-449）与左右/Home/End 横滚
（ADR-826/827），PageUp/PageDown 无人接（焦点行与 contentY
纹丝不动），Ctrl+End 被当普通 End 只横滚到行尾列、不移行。
长历史键盘用户只能逐行下移。

决策：PageUp/PageDown 按视口整行数翻页移焦点行（页步
口径归 FocusScroll 单点，与纵向翻页 PAGE_RATIO 一致），
Ctrl+Home/End 到首/末行，普通 Home/End 横滚不变；移行
播报走既有 on_CurrentRowChanged。文字不删。
"""

import json
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

ROOT = Path(__file__).resolve().parents[1]
CODE = (ROOT / "src/qml/typing/HistoryArea.qml").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/FocusScroll.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    yield eng
    del app


def _call(engine, expr):
    result = engine.evaluate(f"JSON.stringify({expr})")
    assert not result.isError(), result.toString()
    return json.loads(result.toString())


def test_page_row_step(engine):
    # 视口 90% 整行数：300px 视口、30px 行高 -> 9 行
    assert _call(engine, "pageRowStep(300, 30)") == 9
    # 只露一行多时至少 1 行，翻页不退化为不动
    assert _call(engine, "pageRowStep(42, 30)") == 1
    assert _call(engine, "pageRowStep(29, 30)") == 1
    # 毒化值回 1，不产 NaN
    assert _call(engine, "pageRowStep(NaN, 30)") == 1
    assert _call(engine, "pageRowStep(300, 0)") == 1
    assert _call(engine, "pageRowStep('300', 30)") == 1
    assert _call(engine, "pageRowStep(Infinity, 30)") == 1


def test_page_row_target(engine):
    assert _call(engine, "pageRowTarget(0, 60, 9, 1)") == 9
    assert _call(engine, "pageRowTarget(9, 60, 9, -1)") == 0
    # 两端钳制
    assert _call(engine, "pageRowTarget(55, 60, 9, 1)") == 59
    assert _call(engine, "pageRowTarget(3, 60, 9, -1)") == 0
    # 空表无行可落
    assert _call(engine, "pageRowTarget(0, 0, 9, 1)") == -1
    assert _call(engine, "pageRowTarget(0, NaN, 9, 1)") == -1
    # 方向毒化返回钳制后的当前行；步长毒化按 1 行
    assert _call(engine, "pageRowTarget(5, 60, 9, 0)") == 5
    assert _call(engine, "pageRowTarget(5, 60, NaN, 1)") == 6
    # 当前行毒化按首行起算
    assert _call(engine, "pageRowTarget(NaN, 60, 9, 1)") == 9


def test_page_keys_wired():
    assert "Qt.Key_PageUp" in CODE
    assert "Qt.Key_PageDown" in CODE
    assert "FocusScroll.pageRowTarget(" in CODE
    assert "FocusScroll.pageRowStep(tableView.height," in CODE
    # Ctrl+Home/End 到首/末行，普通 Home/End 横滚不变
    assert "ctrl && event.key === Qt.Key_Home" in CODE
    assert "ctrl && event.key === Qt.Key_End" in CODE
    assert CODE.count("FocusScroll.keyScrollX(") == 3
    # 翻页后滚入视口、空表不移行
    assert "positionViewAtRow(root._currentRow, TableView.Visible)" in CODE
