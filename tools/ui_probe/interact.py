"""离屏交互原语（ADR-015 P1.2）。

用 **Qt 事件注入**驱动界面，而不是直接改属性——交互链路（焦点、按键分发、
输入法提交、onTextChanged、Bridge 往返）都要走到，否则测的是"赋值"，
不是"打字"。

三类注入，语义分明：

- ``type(mode=ime)``：``QInputMethodEvent`` 提交串。中文输入的实际路径
  （拼音上屏），也是最稳的一条。
- ``type(mode=key)``：逐字符 ``QKeyEvent``（``Qt.Key_unknown`` + text）。
  英文/符号路径。
- ``type(mode=set)``：直接写 ``text`` 属性。**只用于构造前置状态**——
  它绕过了交互链路，场景里应显式标注，别拿它冒充打字。

``key`` 走特殊键（Return / Backspace / F2 / …），``click`` 走鼠标事件。

> 实测（PySide6 6.x）：``QTest.keyClicks`` **只绑了 QWidget 重载**，
> 传 QQuickWindow 直接 TypeError——必须自己造事件。
"""

from __future__ import annotations

import time

from PySide6.QtCore import (
    Q_ARG,
    Q_RETURN_ARG,
    QByteArray,
    QEvent,
    QEventLoop,
    QMetaObject,
    QObject,
    QPointF,
    Qt,
)
from PySide6.QtGui import QInputMethodEvent, QKeyEvent, QMouseEvent
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtWidgets import QApplication

from .selector import Selector, describe_node, has_prop, resolve_one

_QT_KEY_PREFIXES = ("Key_",)


def resolve_key(name: str) -> Qt.Key:
    """把场景里的键名解析成 Qt.Key（``Return`` / ``Key_Return`` 皆可）。"""
    if isinstance(name, int):
        return Qt.Key(name)
    for candidate in (name, *(p + name for p in _QT_KEY_PREFIXES)):
        key = getattr(Qt.Key, candidate, None)
        if key is not None:
            return key
    raise ValueError(
        f"未知键名 {name!r}（应为 Qt.Key_* 名，如 Return / F2 / Backspace）"
    )


def resolve_modifiers(names: list[str] | None) -> Qt.KeyboardModifier:
    result = Qt.KeyboardModifier.NoModifier
    for name in names or []:
        for candidate in (name, name + "Modifier"):
            mod = getattr(Qt.KeyboardModifier, candidate, None)
            if mod is not None:
                result |= mod
                break
        else:
            raise ValueError(f"未知修饰键 {name!r}")
    return result


def invoke_callable(obj: QObject, name: str, args: list):
    """调用对象上的方法：Python @Slot 走属性，QML JS 函数走 invokeMethod。

    两条路径是实测逼出来的：

    - Python 侧 QObject（Bridge）的方法就是 Python 方法，``getattr`` 直接调，
      返回值是原生类型，便于断言。
    - QML 定义的 JS 函数在 PySide6 里以 MetaFunction 属性暴露，``getattr``
      直接拿到，走上一条属性路径（ADR-618 探针实测；此前误以为只出现在
      metaObject 上）。metaObject 路径是兜底：只在方法未暴露为 Python
      属性时才走到——真实 QML 对象上探针未发现此类方法（ADR-625 探针 A3：
      全部 60 个 meta 方法均可经 getattr 拿到），保留作防御性兜底。
    - ``QMetaMethod.name()`` 返回 ``QByteArray``：``str()`` 得 ``"b'name'"``
      形式，与真实方法名永不相等（ADR-618 已知局限；ADR-625 修复为按
      ``bytes`` 解码，见 ``method_name``）。
    - ``Q_ARG``/``Q_RETURN_ARG`` 只吃**一个**参数（类型名），且没有 ``QVariant``
      类型对象，只能传字符串 ``"QVariant"``；返回值由 invokeMethod 直接给出。
    - Qt 信号（QML signal / Python Signal）不是可调用对象：PySide6 里
      ``callable(signal)`` 恒为真，但真调会抛 ``TypeError: native Qt signal
      instance ... is not callable``——须先判 ``.emit`` 走发射（HCI H1
      场景用 call 驱动 mock bridge 信号时实测）。
    """
    py_attr = getattr(obj, name, None)
    if py_attr is not None:
        emit = getattr(py_attr, "emit", None)
        if callable(emit):
            return emit(*args)
        if callable(py_attr):
            return py_attr(*args)

    def method_name(candidate) -> str:
        # ADR-625：QMetaMethod.name() 在 PySide6 下返回 QByteArray——
        # str(QByteArray(b"greet")) 得 "b'greet'"，与真实方法名永不相等；
        # 旧写法只认 bytes（name() 从不返回 bytes），等于把 QByteArray
        # 全推给 str() 分支。按字节解码才是归一化。
        raw = candidate.name()
        if isinstance(raw, QByteArray):
            return bytes(raw).decode()
        return raw.decode() if isinstance(raw, bytes) else str(raw)

    meta = obj.metaObject()
    candidates = [
        meta.method(i)
        for i in range(meta.methodCount())
        if method_name(meta.method(i)) == name
    ]
    if not candidates:
        raise AttributeError(f"{meta.className()} 上没有方法 {name}")
    method = next(
        (c for c in candidates if c.parameterCount() == len(args)), candidates[0]
    )
    args = args[: method.parameterCount()]
    generic_args = [Q_ARG("QVariant", value) for value in args]
    return QMetaObject.invokeMethod(
        obj,
        name,
        Qt.ConnectionType.DirectConnection,
        Q_RETURN_ARG("QVariant"),
        *generic_args,
    )


class Driver:
    """在活动对象树上执行交互。component / app 双模式共用。"""

    def __init__(
        self,
        app: QApplication,
        root: QObject,
        window: QQuickWindow | None = None,
        context_getter=None,
    ) -> None:
        self.app = app
        self.root = root
        self.window = window
        self._context_getter = context_getter

    # ---------- 基础 ----------

    def pump(self, ms: int = 100) -> None:
        """跑一段事件循环：定时器/异步 worker/延迟绑定都靠它落地。"""
        deadline = time.monotonic() + ms / 1000.0
        while time.monotonic() < deadline:
            self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
            time.sleep(0.005)

    def find(self, selector: Selector) -> QObject:
        """定位节点：context 选择器取上下文对象，否则在对象树里找。"""
        if selector.context:
            obj = (
                self._context_getter(selector.context) if self._context_getter else None
            )
            if obj is None:
                raise LookupError(f"上下文对象不存在：{selector.context}")
            return obj
        obj, _ = resolve_one(self.root, selector)
        return obj

    def locate(self, selector: Selector) -> tuple[QObject, dict]:
        obj = self.find(selector)
        _, path = (
            resolve_one(self.root, selector) if not selector.context else (obj, "")
        )
        return obj, describe_node(obj, path if path else "context")

    def find_until(self, selector: Selector, timeout_ms: int = 0) -> QObject:
        """定位节点，找不到时泵事件轮询到超时（ADR-644）。

        异步列表（本地文库等）在全量负载下可能晚于上一步断言才落地；
        交互动作一次性查找会把「还没到」误报成「不存在」。timeout_ms
        为 0 时与 find 同义（直测口径不变）。
        """
        deadline = time.monotonic() + max(0, timeout_ms) / 1000.0
        while True:
            try:
                return self.find(selector)
            except LookupError:
                if time.monotonic() >= deadline:
                    raise
                self.pump(50)

    def locate_until(
        self, selector: Selector, timeout_ms: int = 0
    ) -> tuple[QObject, dict]:
        obj = self.find_until(selector, timeout_ms)
        _, path = (
            resolve_one(self.root, selector) if not selector.context else (obj, "")
        )
        return obj, describe_node(obj, path if path else "context")

    def locate_clickable_until(
        self, selector: Selector, timeout_ms: int = 0
    ) -> tuple[QObject, dict]:
        """定位点击目标，并等它可见 + 使能（ADR-1125）。

        ``locate_until`` 只等节点存在：条件可见控件（信任行随摘要
        回包才出现一类）在回包落地前就已存在于对象树，慢机器上
        click 拿到的是不可见节点，直接报「目标不可见」假失败
        （2026-12-30 macOS CI 实测：同 head 另一事件全绿）。
        timeout_ms 是定位 + 等可见的总预算；每轮重新定位，节点
        被重建也不拿旧引用。超时仍不可见/禁用时照常返回，由
        click 的落点核实报出具体原因（ADR-727 口径不变）。
        """
        deadline = time.monotonic() + max(0, timeout_ms) / 1000.0
        while True:
            remaining_ms = max(0, int((deadline - time.monotonic()) * 1000))
            obj, info = self.locate_until(selector, remaining_ms)
            if not isinstance(obj, QQuickItem) or (obj.isVisible() and obj.isEnabled()):
                return obj, info
            if time.monotonic() >= deadline:
                return obj, info
            self.pump(50)

    # ---------- 交互 ----------

    def scroll_into_view(self, obj: QQuickItem, margin: float = 8.0) -> bool:
        """必要时把目标滚进视口（返回是否真的滚动了）。

        踩坑：设置页这类内容是 Flickable，目标在折叠区外时 `mapToScene` 给出的
        坐标落在窗口之外（或被裁掉），鼠标事件根本到不了它——开关点了没反应，
        看起来像"功能坏了"，其实是"没点到"。真机用户会先滚一下，自动化也得会。

        ADR-468：只取第一个带 contentY 的祖先不够——目标可能包在横向
        Flickable 里（如趋势图指标条：纵向不可滚，contentHeight == height），
        它对纵向越界无能为力，却把真正能滚的页面 Flickable 挡在身后，
        导致 800px 高窗口下标题行滚不出折叠区、合成点击落空。改为沿祖先
        链逐个判断：跳过纵向不可滚的，只滚第一个纵向可滚且目标在其视口
        外的；目标已在某层视口内时继续往上找外层（外层仍可能裁掉它）。

        ADR-478：滚完一层不立即返回——内层滚完、内层整体仍在外层折叠
        区下时外层也要滚，否则点击仍落空；横向与纵向同款处理（见
        `_scroll_flickable_into_view`）。“内层已含目标、外层仍裁掉”
        一项实测本就由逐层上找覆盖（ADR-478 回归测试锁定）。
        """
        scrolled = False
        node = obj.parentItem()
        while node is not None:
            if has_prop(node, "contentY") and has_prop(node, "contentHeight"):
                if self._scroll_flickable_into_view(node, obj, margin):
                    scrolled = True
            node = node.parentItem()
        return scrolled

    def _scroll_flickable_into_view(
        self, flickable: QQuickItem, obj: QQuickItem, margin: float
    ) -> bool:
        """若 flickable 在某轴可滚且目标在该轴视口外，滚进去并返回 True；
        两轴都不可滚或目标已在视口内时返回 False（调用方继续往上找外层可滚祖先）。

        ADR-478：横向与纵向同款处理——横向条（如趋势图指标条）此前因
        contentHeight == height 被当成“不可滚”直接跳过，远端条目点不到；
        双轴可滚时两轴各算各的，一次调用可同时滚两轴。
        """
        if not isinstance(flickable, QQuickItem):
            return False
        content_item = flickable.property("contentItem")
        if not isinstance(content_item, QQuickItem):
            return False

        origin = obj.mapToItem(content_item, QPointF(0, 0))
        moved = False
        for axis, view_size, content_size, content_pos in (
            ("x", flickable.width(), "contentWidth", "contentX"),
            ("y", flickable.height(), "contentHeight", "contentY"),
        ):
            view = float(view_size or 0)
            if view <= 0:
                continue
            content = float(flickable.property(content_size) or 0)
            if content <= view:
                continue  # 该轴不可滚，交给外层
            start = origin.x() if axis == "x" else origin.y()
            span = float(obj.width() if axis == "x" else obj.height())
            pos = float(flickable.property(content_pos) or 0)
            if start >= pos and start + span <= pos + view:
                continue  # 该轴已在视口内
            if start < pos:
                target = start - margin
            else:
                target = start + span - view + margin
            target = max(0.0, min(target, max(0.0, content - view)))
            flickable.setProperty(content_pos, target)
            moved = True
        if moved:
            self.pump(80)  # 让惯性/动画落地后再取坐标
        return moved

    def _mouse_blocker(self, scene_point: QPointF) -> QQuickItem | None:
        """场景坐标处最顶层真正吃鼠标左键的项（无则 None）。

        ``childAt`` 是纯几何命中：RinUI 的 ShaderEffectSource
        背景层盖满窗口却不吃鼠标，按它判覆盖全是误报（ADR-727
        首跑实测）。Qt 鼠标分发只落在接受左键的项上，故按
        堆叠序（z + 子项序）自上而下找第一个可见、使能、
        含该点且 ``acceptedMouseButtons`` 含左键的项——遮罩的
        MouseArea、弹窗 scrim 都在这一类。根不是 Item 时
        返回 None（判不了，不误报）。
        """
        root = self.root if isinstance(self.root, QQuickItem) else None
        if root is None:
            return None

        def search(item: QQuickItem) -> QQuickItem | None:
            if not item.isVisible() or not item.isEnabled():
                return None
            local = item.mapFromScene(scene_point)
            if not item.contains(local):
                return None
            # 子项序即堆叠序（后者上），z 大者上；自上而下找
            ordered = sorted(
                enumerate(item.childItems()),
                key=lambda pair: (pair[1].z(), pair[0]),
                reverse=True,
            )
            for _index, child in ordered:
                found = search(child)
                if found is not None:
                    return found
            buttons = item.acceptedMouseButtons()
            if buttons & Qt.MouseButton.LeftButton:
                return item
            return None

        return search(root)

    def _is_descendant(self, obj: QQuickItem) -> bool:
        return isinstance(self.root, QQuickItem) and self._is_ancestor(self.root, obj)

    @staticmethod
    def _is_ancestor(ancestor: QQuickItem, obj: QQuickItem) -> bool:
        node: QQuickItem | None = obj
        while node is not None:
            if node is ancestor:
                return True
            node = node.parentItem()
        return False

    def click(
        self, selector: Selector, timeout_ms: int = 0, allow_unreachable: bool = False
    ) -> dict:
        # ADR-1125：非豁免点击先等目标可见 + 使能（预算内轮询），
        # 豁免点击（allow_unreachable）保持一次性定位口径。
        if allow_unreachable:
            obj, info = self.locate_until(selector, timeout_ms)
        else:
            obj, info = self.locate_clickable_until(selector, timeout_ms)
        target: QObject = self.window if self.window is not None else obj
        if isinstance(obj, QQuickItem):
            self.scroll_into_view(obj)
            local = QPointF(obj.width() / 2, obj.height() / 2)
            scene = obj.mapToScene(local)
            # ADR-727：点击前核实落点——不可见 / 禁用 / 被遮罩盖住的
            # 点击发出去也只会被吃掉，步骤却报 pass，是假成功。
            # allow_unreachable 是显式豁免（有意点失能按钮验无事
            # 发生、组件模式对话框未打开按钮不可见、同级 MouseArea
            # 合法覆盖），场景须声明且数量由静态守卫钉死。
            if not allow_unreachable and not obj.isVisible():
                raise LookupError(
                    f"目标不可见，点击落空：{info.get('type')} "
                    f"{info.get('objectName') or ''}"
                )
            if not allow_unreachable and not obj.isEnabled():
                raise LookupError(
                    f"目标已禁用，点击不会生效：{info.get('type')} "
                    f"{info.get('objectName') or ''}"
                )
            if not allow_unreachable and self._is_descendant(obj):
                blocker = self._mouse_blocker(scene)
                if blocker is not None and not (
                    blocker is obj
                    or self._is_ancestor(blocker, obj)
                    or self._is_ancestor(obj, blocker)
                ):
                    raise LookupError(
                        f"目标被覆盖，点击会被吃掉：{info.get('type')} "
                        f"{info.get('objectName') or ''} 吃点击的是 "
                        f"{blocker.metaObject().className()}"
                        f"{'#' + blocker.objectName() if blocker.objectName() else ''}"
                        "（合法不可达时步骤声明 allow_unreachable）"
                    )
            obj.forceActiveFocus()
            if self.window is not None:
                # 坐标还在窗口外就别点了——静默点空比报错更坑（看着像功能坏了）
                if not (
                    0 <= scene.x() <= self.window.width()
                    and 0 <= scene.y() <= self.window.height()
                ):
                    raise LookupError(
                        f"目标不在视口内，点击会落空：{info.get('type')} "
                        f"{info.get('objectName') or ''} scene=({scene.x():.0f},"
                        f"{scene.y():.0f}) window={self.window.width():.0f}x"
                        f"{self.window.height():.0f}"
                    )
            for qtype in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
                event = QMouseEvent(
                    qtype,
                    scene,
                    scene,
                    scene,
                    Qt.MouseButton.LeftButton,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                )
                QApplication.sendEvent(target, event)
        self.pump(50)
        return info

    def type_text(
        self, selector: Selector, text: str, mode: str = "ime", timeout_ms: int = 0
    ) -> dict:
        """注入文本。ime=输入法提交 / key=按键事件 / set=直接赋值。"""
        obj, info = self.locate_until(selector, timeout_ms)
        if mode == "set":
            obj.setProperty("text", text)
            self.pump(30)
            return info

        if isinstance(obj, QQuickItem):
            obj.forceActiveFocus()
            self.pump(20)
            # ADR-727：与 key.find 同口径——app 模式核实焦点真落到
            # 目标再注入，关窗焦点恢复抢走时报错，不把文本静默
            # 打进别的字段。组件模式无窗口，activeFocus 恒 False。
            if self.window is not None and not obj.property("activeFocus"):
                raise LookupError(
                    f"焦点没落到输入目标上：{info.get('type')} "
                    f"{info.get('objectName') or ''} activeFocus=False"
                )
        target: QObject = self.window if self.window is not None else obj

        if mode == "ime":
            event = QInputMethodEvent()
            event.setCommitString(text)
            QApplication.sendEvent(target, event)
        elif mode == "key":
            for ch in text:
                for qtype in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                    event = QKeyEvent(
                        qtype,
                        Qt.Key.Key_unknown,
                        Qt.KeyboardModifier.NoModifier,
                        ch,
                    )
                    QApplication.sendEvent(target, event)
        else:
            raise ValueError(f"未知 type 模式 {mode!r}（可用：ime / key / set）")
        self.pump(50)
        return info

    def focus(self, selector: Selector, timeout_ms: int = 0) -> dict:
        """把键盘焦点显式送进目标并核实落点（ADR-726）。

        ``key`` 动作带 ``find`` 时先走这里：按键的收件人由场景声明，
        不靠「上一步点击应该已经聚焦了」的推测——对话框关闭的焦点
        恢复 / 未落定的遮罩会在点击与按键之间把焦点抢走（CI 实测：
        Esc 关登录对话框后点 AI 地址字段、Enter，Bridge 没收到新值，
        本地却全过）。聚焦后读回 ``activeFocus``，没落上就报错，
        不静默把键发给别人。
        """
        obj, info = self.locate_until(selector, timeout_ms)
        if not isinstance(obj, QQuickItem):
            raise LookupError(f"目标不是可聚焦 Item：{info.get('type')}")
        obj.forceActiveFocus()
        self.pump(30)
        # 组件模式无窗口，activeFocus 恒 False（窗口未激活），
        # 那里只能送焦点、无法核实；app 模式必须核实落点。
        if self.window is not None and not obj.property("activeFocus"):
            raise LookupError(
                f"焦点没落到目标上：{info.get('type')} "
                f"{info.get('objectName') or ''} activeFocus=False"
            )
        return info

    def press_key(self, key: str, modifiers: list[str] | None = None) -> dict:
        """按一个特殊键（Return / Backspace / F2 / …）。"""
        qt_key = resolve_key(key)
        mods = resolve_modifiers(modifiers)
        target: QObject = self.window if self.window is not None else self.root
        for qtype in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            event = QKeyEvent(qtype, qt_key, mods)
            QApplication.sendEvent(target, event)
        self.pump(50)
        return {"key": key, "modifiers": modifiers or []}

    def call(self, selector: Selector, method: str, args: list | None = None) -> object:
        obj = self.find(selector)
        result = invoke_callable(obj, method, list(args or []))
        self.pump(50)
        return result

    def set_prop(self, selector: Selector, name: str, value) -> None:
        obj = self.find(selector)
        if not obj.setProperty(name, value):
            raise AttributeError(f"属性 {name} 写入失败（{describe_node(obj, '')}）")
        self.pump(30)
