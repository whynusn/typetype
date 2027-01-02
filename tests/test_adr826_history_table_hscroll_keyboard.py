"""ADR-826：跟打历史表键盘横滚收口。

盘点实证（真实 app 离屏探针，560×440 与 1024×700，
注入 8 行成绩）：历史表 11 列总宽 778–842 > 视口
505（560 窗）/ 809（1024 窗），右段列（键准/字数/
用时/日期）在窗外；滚动条虽在（RinUI TableView
AsNeeded），但键盘 Left/Right/Home/End 无人接，
contentX 恒为 0——键盘用户看不到右段列，只有拖
滚动条/横向 flick 的鼠标路径。个人中心历史列表
行宽 = 列表宽，无横向溢出，不在此列。

决策：FocusScroll 补横向口径（委托纵向钳制逻辑，
不复制）；历史表 Left/Right 单步 48px（与纵向同
口径）、Home/End 到行首/行尾列。文字不删。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

ROOT = Path(__file__).resolve().parents[1]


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


def test_key_scroll_x_steps_and_clamps(engine):
    # 探针实测几何：contentW 778.25 / 视口 505，max 273.25
    assert _call(engine, "maxContentX(778.25, 505)") == pytest.approx(273.25)
    assert _call(engine, "keyScrollX('right', 0, 505, 778.25)") == 48
    assert _call(engine, "keyScrollX('right', 96, 505, 778.25)") == 144
    assert _call(engine, "keyScrollX('left', 30, 505, 778.25)") == 0
    assert _call(engine, "keyScrollX('end', 0, 505, 778.25)") == pytest.approx(273.25)
    assert _call(engine, "keyScrollX('home', 273.25, 505, 778.25)") == 0
    # 内容装得下时不动
    assert _call(engine, "keyScrollX('right', 0, 900, 778.25)") == 0
    # 未知键返回钳制后的当前值（调用方不吞键）
    assert _call(engine, "keyScrollX('tab', 100, 505, 778.25)") == 100
    assert _call(engine, "clampContentX(9999, 778.25, 505)") == pytest.approx(273.25)


def test_key_scroll_x_poisoned_inputs(engine):
    for expr in (
        "keyScrollX('right', NaN, 505, 778)",
        "keyScrollX('right', 0, '505', 778)",
        "clampContentX('10', 778, 505)",
        "maxContentX(null, 505)",
    ):
        value = _call(engine, expr)
        assert isinstance(value, (int, float)), expr
        assert value == value, expr  # 非 NaN


def test_history_area_wires_horizontal_keys():
    code = (ROOT / "src/qml/typing/HistoryArea.qml").read_text(encoding="utf-8")
    assert 'import "../helpers/FocusScroll.js" as FocusScroll' in code
    assert "Keys.onLeftPressed" in code
    assert "Keys.onRightPressed" in code
    # Keys 无 onHomePressed/onEndPressed 专用信号，走通用入口
    assert "Qt.Key_Home" in code
    assert "Qt.Key_End" in code
    assert code.count("FocusScroll.keyScrollX(") == 3
    # 纵向行模型不回归
    assert "Keys.onUpPressed" in code
    assert "Keys.onDownPressed" in code
