"""ADR-829：六个键盘 ListView 翻页/首末键收口。

盘点实证（真实 app 离屏探针，个人中心历史列表注入 60 行，
视口高 240、行高 36）：Qt ListView 的 keyNavigationEnabled
只接上下单步，PageUp/PageDown/Home/End/Ctrl+Home/End
全部无人接，焦点行与 contentY 纹丝不动。开源条目、我的
订阅、Hub 发现、历史成绩、字体、文本源六个键盘列表同款
——长列表键盘用户只能逐行走（ADR-828 历史表同类缺口）。

决策：FocusScroll 补 listNavTarget 纯落点（复用 ADR-828
pageRowStep/pageRowTarget 单点口径，列表与宽表翻页手感
一致）+ handleListNavKey 接线单点（平均行高定页步、
Alt/Meta 组合不吞、移行播报走各列表既有
onCurrentIndexChanged）；六列表各一行 Keys.onPressed
接入，既有 R/I、Ctrl+C 处理不变。文字不删。
"""

import json
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

ROOT = Path(__file__).resolve().parents[1]

LISTS = {
    "src/qml/components/RepoEntriesPanel.qml": "groupList",
    "src/qml/components/SubscriptionsDialog.qml": "repoList",
    "src/qml/hub/HubRegistryDiscoveryDialog.qml": "discoveryList",
    "src/qml/profile/ProfileRecentResults.qml": "historyList",
    "src/qml/settings/FontManagerDialog.qml": "fontListView",
    "src/qml/typing/TextSourceListPanel.qml": "listView",
}


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/FocusScroll.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    # handleListNavKey 引用 Qt 全局（QML 运行时提供），裸
    # QJSEngine 没有，注入同名常量替身（值任意、互不相同）。
    result = eng.evaluate(
        "var Qt = {Key_PageUp: 1, Key_PageDown: 2, Key_Home: 3, Key_End: 4,"
        " AltModifier: 8, MetaModifier: 16, ControlModifier: 32};"
    )
    assert not result.isError(), result.toString()
    yield eng
    del app


def _call(engine, expr):
    result = engine.evaluate(f"JSON.stringify({expr})")
    assert not result.isError(), result.toString()
    return json.loads(result.toString())


def test_list_nav_target(engine):
    # 视口 240、行高 36 -> 页步 floor(240*0.9/36)=6 行
    assert _call(engine, "listNavTarget('pageDown', 0, 60, 240, 36)") == 6
    assert _call(engine, "listNavTarget('pageDown', 6, 60, 240, 36)") == 12
    assert _call(engine, "listNavTarget('pageUp', 12, 60, 240, 36)") == 6
    # 两端钳制；Home/End 首末行
    assert _call(engine, "listNavTarget('pageDown', 58, 60, 240, 36)") == 59
    assert _call(engine, "listNavTarget('pageUp', 3, 60, 240, 36)") == 0
    assert _call(engine, "listNavTarget('home', 30, 60, 240, 36)") == 0
    assert _call(engine, "listNavTarget('end', 30, 60, 240, 36)") == 59
    # 未选（-1）翻页按首行起算；空列表无行可落
    assert _call(engine, "listNavTarget('pageDown', -1, 60, 240, 36)") == 6
    assert _call(engine, "listNavTarget('pageDown', 0, 0, 240, 36)") == -1
    assert _call(engine, "listNavTarget('end', 0, 0, 240, 36)") == -1
    # 未知 action 返回 -2（调用方不吞键）；毒化行高页步回 1
    assert _call(engine, "listNavTarget('down', 0, 60, 240, 36)") == -2
    assert _call(engine, "listNavTarget(null, 0, 60, 240, 36)") == -2
    assert _call(engine, "listNavTarget('pageDown', 0, 60, 240, NaN)") == 1


def test_handle_list_nav_key(engine):
    setup = (
        "var list = {count: 60, contentHeight: 2160, height: 240,"
        " currentIndex: 0, currentItem: {height: 36}, positioned: [],"
        " positionViewAtIndex: function(i, m) {"
        "   this.positioned.push([i, m]); }};"
        "function press(key, modifiers) {"
        "  var ev = {key: key, modifiers: modifiers || 0, accepted: false};"
        "  var handled = handleListNavKey(list, ev, 4);"
        "  return [handled, ev.accepted, list.currentIndex]; }"
    )
    result = engine.evaluate(setup)
    assert not result.isError(), result.toString()
    # PageDown 按平均行高（2160/60=36）翻 6 行并吞键
    assert _call(engine, "press(Qt.Key_PageDown)") == [True, True, 6]
    assert _call(engine, "press(Qt.Key_PageDown)") == [True, True, 12]
    assert _call(engine, "press(Qt.Key_PageUp)") == [True, True, 6]
    assert _call(engine, "press(Qt.Key_End)") == [True, True, 59]
    # 已在末行再 PageDown：不动但仍吞键（不漏给外层滚动区）
    assert _call(engine, "press(Qt.Key_PageDown)") == [True, True, 59]
    # Ctrl+Home 与普通 Home 同义（列表无横滚）
    assert _call(engine, "press(Qt.Key_Home, Qt.ControlModifier)") == [
        True,
        True,
        0,
    ]
    # 移行立即 positionViewAtIndex(Contain)：只设 currentIndex
    # 时 highlight 恒速滚动，长跳焦点行数秒不在视口内
    assert _call(engine, "list.positioned") == [
        [6, 4],
        [12, 4],
        [6, 4],
        [59, 4],
        [59, 4],
        [0, 4],
    ]
    # Alt/Meta 组合不吞；无关键不吞
    assert _call(engine, "press(Qt.Key_PageDown, Qt.AltModifier)") == [
        False,
        False,
        0,
    ]
    assert _call(engine, "press(999)") == [False, False, 0]
    # 空列表：吞键但无行可落，currentIndex 不被写坏
    result = engine.evaluate("list.count = 0; list.currentIndex = -1;")
    assert not result.isError(), result.toString()
    assert _call(engine, "press(Qt.Key_PageDown)") == [True, True, -1]


def test_six_lists_wired():
    for rel, list_id in LISTS.items():
        code = (ROOT / rel).read_text(encoding="utf-8")
        assert 'import "../helpers/FocusScroll.js" as FocusScroll' in code, rel
        assert (
            f"FocusScroll.handleListNavKey({list_id}, event, ListView.Contain)" in code
        ), rel
        # 上下单步仍归 keyNavigationEnabled，不被翻页键接管
        assert "keyNavigationEnabled: true" in code, rel
