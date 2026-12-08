"""ADR-478：ui_probe `scroll_into_view` 横向收口 + 嵌套纵向收口。

收口 ADR-468 的已知局限两项（`tools/ui_probe/interact.py`）：

1. 横向：此前只处理纵向——横向条（contentHeight == height，如趋势图
   指标条）被当成“不可滚”直接跳过，远端条目 `scroll_into_view` 返回
   False，`click()` 随后在视口守卫处报“目标不在视口内”。本轮横向与
   纵向同款处理，双轴可滚时两轴各算各的。
2. 嵌套纵向：此前滚完一层立即返回——内层滚完、内层整体仍在外层折叠区
   下时外层不再滚，点击仍落空。本轮滚完一层继续往上找外层，逐层都滚
   到位才返回。附带核实：ADR-468 另一句“内层已含目标、外层仍裁掉”实
   测本就由逐层上找覆盖（`test_nested_target_in_inner_viewport_outer_still_scrolls`
   锁定，不改行为）。

测试用合成 QML 树（纯 QtQuick，不依赖 RinUI/真实客户端）：进程内
`QGuiApplication`（offscreen）+ `QQmlEngine` + `setData` 加载；断言
`contentX`/`contentY` 的移动量与目标中心点的 scene 坐标（与 `click()`
的视口守卫同一口径）。另有一则 `QQuickView` 真窗口端到端：横向远端
条目 `click()` 落点且 `MouseArea` 真收到点击。
"""

import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickView

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from ui_probe.interact import Driver  # noqa: E402
from ui_probe.selector import Selector  # noqa: E402


def _ensure_app() -> QGuiApplication:
    # 必须是 QGuiApplication 而非 QCoreApplication：纯 QCoreApplication
    # 下 QGuiApplication.clipboard() 返回非空但 setText() 会段错误
    # （offscreen 平台无 core 应用的剪贴板集成），见 ADR-459。
    # 已有实例时沿用（不重复创建）；新建时 argv 指定 offscreen，
    # 不依赖调用方是否预置 QT_QPA_PLATFORM（见 OffscreenHarness）。
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(["test", "-platform", "offscreen"])
    return app


def _pump(app: QGuiApplication, rounds: int = 10) -> None:
    for _ in range(rounds):
        app.processEvents()
        time.sleep(0.005)


class _Tree:
    """合成 QML 树：engine/component 与实例同生命周期（见 loader.py）。"""

    def __init__(self, app: QGuiApplication, qml: str) -> None:
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(qml.encode(), QUrl("qrc:/adr478.qml"))
        assert not self.component.errors(), [
            str(e.description()) for e in self.component.errors()
        ]
        self.root = self.component.create()
        assert self.root is not None
        QQmlEngine.setObjectOwnership(self.root, QQmlEngine.CppOwnership)
        _pump(app)

    def find(self, name: str) -> QQuickItem:
        # Repeater 产物是可视子项而非 QObject 子项：findChild 找不到，
        # 走 childItems 遍历（与 selector.iter_tree 同款）。
        stack = [self.root]
        while stack:
            obj = stack.pop()
            if isinstance(obj, QQuickItem) and obj.objectName() == name:
                return obj
            if isinstance(obj, QQuickItem):
                stack.extend(list(obj.childItems() or []))
            else:
                stack.extend(list(obj.children() or []))
        raise AssertionError(f"找不到 {name}")


def _center_scene(item: QQuickItem) -> QPointF:
    return item.mapToScene(QPointF(item.width() / 2, item.height() / 2))


def _assert_center_in_root(item: QQuickItem, width: float, height: float) -> None:
    # 与 Driver.click() 的视口守卫同一口径：中心点须落在窗口内。
    scene = _center_scene(item)
    assert 0 <= scene.x() <= width, (
        f"中心点 x={scene.x():.0f} 在窗口外（宽 {width:.0f}）"
    )
    assert 0 <= scene.y() <= height, (
        f"中心点 y={scene.y():.0f} 在窗口外（高 {height:.0f}）"
    )


_QML_HORIZONTAL = """
import QtQuick 2.15
Item {
    width: 400; height: 100
    Flickable {
        objectName: "bar"
        width: 400; height: 100
        contentWidth: 1600; contentHeight: 100
        Row {
            Repeater {
                model: 16
                Rectangle { width: 100; height: 100; color: "blue"; objectName: "cell" + index }
            }
        }
    }
}
"""

_QML_VERTICAL = """
import QtQuick 2.15
Item {
    width: 400; height: 300
    Flickable {
        objectName: "page"
        width: 400; height: 300
        contentWidth: 400; contentHeight: 1500
        Column {
            width: 400
            Rectangle { width: 400; height: 1200; color: "red" }
            Rectangle { width: 400; height: 100; color: "yellow"; objectName: "deepTarget" }
        }
    }
}
"""

_QML_NESTED = """
import QtQuick 2.15
Item {
    width: 400; height: 300
    Flickable {
        objectName: "outer"
        width: 400; height: 300
        contentWidth: 400; contentHeight: 1500
        Column {
            width: 400
            Rectangle { width: 400; height: 500; color: "red" }
            Flickable {
                objectName: "inner"
                width: 400; height: 200
                contentWidth: 400; contentHeight: 800
                Column {
                    width: 400
                    Rectangle { width: 400; height: 700; color: "green" }
                    Rectangle { width: 400; height: 100; color: "yellow"; objectName: "deepTarget" }
                }
            }
            Rectangle { width: 400; height: 100; color: "gray"; objectName: "shallowTarget" }
        }
    }
}
"""

_QML_CLICK = """
import QtQuick 2.15
Item {
    width: 400; height: 100
    Flickable {
        objectName: "bar"
        width: 400; height: 100
        contentWidth: 1600; contentHeight: 100
        Row {
            Repeater {
                model: 16
                Rectangle {
                    width: 100; height: 100; color: "blue"
                    objectName: "cell" + index
                    property bool wasClicked: false
                    MouseArea {
                        anchors.fill: parent
                        onClicked: parent.wasClicked = true
                    }
                }
            }
        }
    }
}
"""


def test_horizontal_far_cell_scrolls_content_x():
    """横向远端条目：contentX 滚到钳制上限，目标中心进视口。"""
    app = _ensure_app()
    tree = _Tree(app, _QML_HORIZONTAL)
    driver = Driver(app, tree.root, window=None)
    bar = tree.find("bar")
    cell15 = tree.find("cell15")

    assert driver.scroll_into_view(cell15) is True
    # 目标 1500..1600，视口 400：理想值 1208，钳制到 contentWidth-width=1200
    assert float(bar.property("contentX")) == pytest.approx(1200.0)
    _assert_center_in_root(cell15, 400, 100)


def test_horizontal_visible_cell_no_scroll():
    """横向已在视口内的条目：不滚、不动 contentX。"""
    app = _ensure_app()
    tree = _Tree(app, _QML_HORIZONTAL)
    driver = Driver(app, tree.root, window=None)
    bar = tree.find("bar")

    assert driver.scroll_into_view(tree.find("cell2")) is False
    assert float(bar.property("contentX")) == pytest.approx(0.0)


def test_vertical_far_target_still_scrolls():
    """纵向回归：单层纵向 Flickable 远端目标仍按老口径滚。"""
    app = _ensure_app()
    tree = _Tree(app, _QML_VERTICAL)
    driver = Driver(app, tree.root, window=None)
    page = tree.find("page")
    target = tree.find("deepTarget")

    assert driver.scroll_into_view(target) is True
    # 目标 1200..1300，视口 300：1200+100-300+8=1008
    assert float(page.property("contentY")) == pytest.approx(1008.0)
    _assert_center_in_root(target, 400, 300)


def test_nested_deep_target_scrolls_both_levels():
    """嵌套深层目标：内层滚完继续滚外层，两层都到位才进视口。"""
    app = _ensure_app()
    tree = _Tree(app, _QML_NESTED)
    driver = Driver(app, tree.root, window=None)
    outer = tree.find("outer")
    inner = tree.find("inner")
    target = tree.find("deepTarget")

    assert driver.scroll_into_view(target) is True
    # 内层：目标在内层内容 700..800，内层视口 200 → 700+100-200+8=608，
    # 钳制到 contentHeight-height=600
    assert float(inner.property("contentY")) == pytest.approx(600.0)
    # 外层：滚完内层后目标在外层内容 600..700，外层视口 300 → 600+100-300+8=408
    assert float(outer.property("contentY")) == pytest.approx(408.0)
    _assert_center_in_root(target, 400, 300)


def test_nested_target_in_inner_viewport_outer_still_scrolls():
    """内层已含目标、外层仍裁掉：内层不动，外层滚（ADR-468 已覆盖，锁死）。"""
    app = _ensure_app()
    tree = _Tree(app, _QML_NESTED)
    driver = Driver(app, tree.root, window=None)
    outer = tree.find("outer")
    inner = tree.find("inner")
    target = tree.find("shallowTarget")

    assert driver.scroll_into_view(target) is True
    assert float(inner.property("contentY")) == pytest.approx(0.0)
    # 目标在外层内容 700..800，外层视口 300 → 700+100-300+8=508
    assert float(outer.property("contentY")) == pytest.approx(508.0)
    _assert_center_in_root(target, 400, 300)


def test_click_far_horizontal_cell_lands(tmp_path: Path):
    """真窗口端到端：横向远端条目 click() 不报视口外，MouseArea 真收到点击。"""
    app = _ensure_app()
    qml_path = tmp_path / "view.qml"
    qml_path.write_text(_QML_CLICK, encoding="utf-8")
    view = QQuickView()
    try:
        view.setSource(QUrl.fromLocalFile(str(qml_path)))
        assert not view.errors(), [str(e.description()) for e in view.errors()]
        view.resize(400, 100)
        view.show()
        _pump(app)
        root = view.rootObject()
        assert root is not None
        driver = Driver(app, root, window=view)
        info = driver.click(Selector(objectName="cell15"))
        assert info.get("objectName") == "cell15"

        stack = [root]
        cell15 = None
        while stack:
            obj = stack.pop()
            if isinstance(obj, QQuickItem) and obj.objectName() == "cell15":
                cell15 = obj
                break
            if isinstance(obj, QQuickItem):
                stack.extend(list(obj.childItems() or []))
        assert cell15 is not None
        assert cell15.property("wasClicked") is True
    finally:
        view.close()
