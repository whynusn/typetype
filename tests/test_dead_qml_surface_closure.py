"""ADR-645：QML 死面收口——死属性/死信号链删除、全仓 QML 面盘点锁死。

ADR-640–644 锁死了 Python 侧桥接/适配器/模型/worker/监听五面；
QML 侧（115 个文件、912 个 property、427 个 function、209 个 signal）
此前没有盘点。本轮全仓盘点发现：4 个无读取方 property、1 条从未
发射的信号链（ToolLine.requestOpenSliceConfig，发射按钮早已删除，
转发 handler 与页面接线却一直保留）、1 个发射无人听的信号
（SliceProgressRestoreDialog.restoreRejected，取消只关窗）。
删除后以本文件锁死四条盘点：property 必须有读取方、非 handler
function 必须有调用方、signal 必须有发射点与承接、Connections
的 on* handler 必须对应真实信号（防信号删除后 handler 变成运行时
警告的孤儿）。
"""

import collections
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC = PROJECT_ROOT / "src"
QML_FILES = sorted(SRC.rglob("*.qml"))
JS_FILES = sorted(SRC.rglob("*.js"))
TEXTS = {p: p.read_text(encoding="utf-8", errors="ignore") for p in QML_FILES}
ALL_QML = "\n".join(TEXTS.values())
ALL_QML_JS = ALL_QML + "\n".join(
    p.read_text(encoding="utf-8", errors="ignore") for p in JS_FILES
)
TOKENS = collections.Counter(re.findall(r"[A-Za-z_$][\w$]*", ALL_QML_JS))

PROP_DECL = re.compile(
    r"^\s*(?:required\s+|readonly\s+)?property\s+(?:alias\s+)?[\w.]+\s+"
    r"([A-Za-z_$][\w$]*)",
    re.M,
)
FUNC_DECL = re.compile(r"^\s*function\s+([A-Za-z_$][\w$]*)\s*\(", re.M)
SIGNAL_DECL = re.compile(r"^\s*signal\s+([A-Za-z_$][\w$]*)", re.M)

# 名字像 handler、实为普通函数的两处（均有直接调用点，见下断言）：
# onNotificationDestroyed 由 Component.onDestruction.connect 的回调
# 直接调用；onFailText 是文案映射函数，模板里 root.onFailText(...) 调用。
PLAIN_ON_FUNCTIONS = {"onNotificationDestroyed", "onFailText"}


def test_every_qml_property_has_a_reader() -> None:
    declared = [
        (path, name) for path, text in TEXTS.items() for name in PROP_DECL.findall(text)
    ]
    assert len(declared) > 800, "QML property 盘点为空，盘点口径已失效"
    orphans = [
        f"{path.relative_to(PROJECT_ROOT)}:{name}"
        for path, name in declared
        if TOKENS[name] <= 1  # 只剩声明本身，无读取方
    ]
    assert orphans == [], f"无读取方的 QML property：{orphans}"


def test_every_qml_plain_function_has_a_caller() -> None:
    declared = [
        (path, name) for path, text in TEXTS.items() for name in FUNC_DECL.findall(text)
    ]
    assert len(declared) > 300, "QML function 盘点为空，盘点口径已失效"
    orphans = [
        f"{path.relative_to(PROJECT_ROOT)}:{name}"
        for path, name in declared
        if not re.match(r"on[A-Z]", name) and TOKENS[name] <= 1
    ]
    assert orphans == [], f"无调用方的 QML function：{orphans}"


def test_every_qml_signal_emits_and_is_handled() -> None:
    declared = [
        (path, name)
        for path, text in TEXTS.items()
        for name in SIGNAL_DECL.findall(text)
    ]
    assert len(declared) > 150, "QML signal 盘点为空，盘点口径已失效"
    orphans = []
    for path, name in declared:
        emits = len(re.findall(rf"\b{name}\s*\(", ALL_QML)) - len(
            re.findall(rf"signal\s+{name}\s*\(", ALL_QML)
        )
        handler = "on" + name[0].upper() + name[1:]
        connects = len(re.findall(rf"\.{name}\.connect\(", ALL_QML))
        if emits == 0 or (TOKENS[handler] == 0 and connects == 0):
            orphans.append(
                f"{path.relative_to(PROJECT_ROOT)}:{name} "
                f"emits={emits} handler={TOKENS[handler]} connects={connects}"
            )
    assert orphans == [], f"无发射点或无承接的 QML signal：{orphans}"


def test_every_connections_handler_maps_to_a_real_signal() -> None:
    known: set[str] = set()
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        known.update(re.findall(r"^\s{4}(\w+)\s*=\s*Signal\(", text, re.M))
        known.update(re.findall(r"notify=(\w+)", text))
    for text in TEXTS.values():
        known.update(SIGNAL_DECL.findall(text))
        known.update(f"{name}Changed" for name in PROP_DECL.findall(text))
    # RinUI 单例/组件属性的 Changed 同为真实信号（ADR-806 起
    # TypingBridgeSync 听 Theme.currentThemeChanged 同步深浅）。
    for path in (PROJECT_ROOT / "RinUI").rglob("*.qml"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        known.update(f"{name}Changed" for name in PROP_DECL.findall(text))
    orphans = []
    handlers = 0
    for path, text in TEXTS.items():
        for name in FUNC_DECL.findall(text):
            if not re.match(r"on[A-Z]", name) or name in PLAIN_ON_FUNCTIONS:
                continue
            handlers += 1
            signal = name[2].lower() + name[3:]
            if signal not in known:
                orphans.append(f"{path.relative_to(PROJECT_ROOT)}:{name}->{signal}")
    assert handlers > 100, "Connections handler 盘点为空，盘点口径已失效"
    assert orphans == [], f"对应信号不存在的孤儿 handler：{orphans}"
    # 两处普通 on* 函数必须仍有直接调用点，防例外名单掩盖真死面。
    for name in PLAIN_ON_FUNCTIONS:
        assert TOKENS[name] >= 2, f"{name} 已无调用点，应删除而非留在例外名单"


def test_dead_qml_surface_stays_removed() -> None:
    checks = [
        ("src/qml/pages/TextLoadHubPage.qml", "catalogLoading"),
        ("src/qml/settings/KeyboardDevicesSection.qml", "devPath"),
        ("src/qml/settings/KeyboardDevicesSection.qml", "devIsKeyboard"),
        ("src/qml/typing/LowerPane.qml", "isFocus"),
        ("src/qml/typing/ToolLine.qml", "requestOpenSliceConfig"),
        ("src/qml/typing/TypingToolRequests.qml", "onRequestOpenSliceConfig"),
        ("src/qml/typing/SliceProgressRestoreDialog.qml", "restoreRejected"),
    ]
    for rel, name in checks:
        text = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
        assert name not in text, f"{rel} 死面 {name} 复活"
    # 快捷键一路的 sliceConfigRequested 是活链（Ctrl+E 等），必须保留：
    # TypingPage 只剩 TypingShortcuts 一处接线。
    page = (PROJECT_ROOT / "src/qml/pages/TypingPage.qml").read_text(encoding="utf-8")
    assert page.count("onSliceConfigRequested:") == 1
