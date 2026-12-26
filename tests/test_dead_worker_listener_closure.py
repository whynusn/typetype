"""ADR-644：worker 与键盘监听信号盘点锁死、全仓 Signal 声明面收口。

ADR-640/641/642/643 锁死了桥接信号/槽/属性、适配器信号与模型面；
ADR-643 已知局限留下「worker 与键盘监听信号仍无独立盘点」。本轮盘点
worker 三文件与两监听实现的全部信号：每个都必须在本文件有发射点、
且在 src 内有承接 connect（同名信号按声明数计 connect 数，防一处
承接冒充多处；keyPressed 例外——两实现经工厂二选一，Bridge 一处
connect 多态承接两者，断言改为恰一处且两实现同签名）。

盘点同时扫到一处反向假面：Bridge 承接的 keyPressed 不在
ports.KeyListener 协议里——协议没声明它实际依赖的信号，新实现照
协议写会漏掉按键通路。协议已补结构面声明（ports 不引 Qt），本文件
锁死。最后加全仓覆盖断言：src 内每个 Signal 声明文件必须落在五面
（桥接/适配器/模型/worker/监听）之一，新面出现必须先登记盘点。
"""

import collections
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC = PROJECT_ROOT / "src"
DECL = re.compile(r"^\s{4}(\w+)\s*=\s*Signal\(", re.M)

WORKER_LISTENER_FILES = [
    SRC / "backend/workers/base_worker.py",
    SRC / "backend/workers/ai_text_worker.py",
    SRC / "backend/workers/update_worker.py",
    SRC / "backend/integration/global_key_listener.py",
    SRC / "backend/integration/mac_key_listener.py",
]

COVERED_DIRS = [
    SRC / "backend/presentation/adapters",
    SRC / "backend/workers",
]
COVERED_FILES = {
    SRC / "backend/presentation/bridge.py",
    SRC / "backend/presentation/models/open_library_model.py",
    SRC / "backend/integration/global_key_listener.py",
    SRC / "backend/integration/mac_key_listener.py",
}


def _decls(path: Path) -> list[str]:
    return DECL.findall(path.read_text(encoding="utf-8"))


def test_every_worker_listener_signal_emits_and_is_connected() -> None:
    declared = collections.Counter(
        name for path in WORKER_LISTENER_FILES for name in _decls(path)
    )
    assert declared, "worker/监听信号盘点为空，盘点口径已失效"
    src_py = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore") for p in SRC.rglob("*.py")
    )
    orphans = []
    for path in WORKER_LISTENER_FILES:
        text = path.read_text(encoding="utf-8")
        for name in _decls(path):
            emits = len(re.findall(rf"\.{name}\.emit\b", text))
            connects = len(re.findall(rf"\.{name}\.connect\(", src_py))
            # keyPressed 两实现经工厂二选一，Bridge 一处 connect 多态
            # 承接两者，不按声明数计（同签名由下一测试锁死）。
            need = 1 if name == "keyPressed" else declared[name]
            if emits == 0 or connects < need:
                orphans.append(
                    f"{path.name}:{name} emits={emits} connects={connects}/{need}"
                )
    assert orphans == [], f"无发射点或无承接的 worker/监听信号：{orphans}"


def test_key_pressed_polymorphic_single_connect_same_signature() -> None:
    sigs = []
    for path in WORKER_LISTENER_FILES:
        if "key_listener" not in path.name:
            continue
        match = re.search(
            r"^\s{4}keyPressed\s*=\s*Signal\(([^)]*)\)",
            path.read_text(encoding="utf-8"),
            re.M,
        )
        assert match, f"{path.name} 未声明 keyPressed"
        sigs.append(match.group(1).strip())
    assert len(sigs) == 2 and len(set(sigs)) == 1, f"两实现签名不一致：{sigs}"
    bridge = (SRC / "backend/presentation/bridge.py").read_text(encoding="utf-8")
    connects = re.findall(r"\.keyPressed\.connect\(", bridge)
    assert len(connects) == 1, "Bridge 应恰一处多态承接 keyPressed"


def test_every_signal_declaring_file_is_in_a_covered_surface() -> None:
    uncovered = []
    for path in sorted(SRC.rglob("*.py")):
        if not _decls(path):
            continue
        if path in COVERED_FILES or any(d in path.parents for d in COVERED_DIRS):
            continue
        uncovered.append(path.relative_to(PROJECT_ROOT).as_posix())
    assert uncovered == [], (
        f"未登记盘点的 Signal 声明文件（新面须先补盘点断言）：{uncovered}"
    )


def test_key_listener_protocol_declares_key_pressed() -> None:
    proto = (SRC / "backend/ports/key_listener.py").read_text(encoding="utf-8")
    assert "keyPressed: KeyPressedSignal" in proto
    assert "def connect(self, slot: Callable[[int, str], None])" in proto
    # ports 层不引 Qt：结构面声明代替 Signal 本体。
    assert "PySide6" not in proto


def test_driver_find_until_polls_until_node_appears() -> None:
    """ADR-644 附带修复：交互定位轮询——异步列表晚到不误报不存在。

    全量负载下 app-load-text-chain 的 click 一次性查找落空（本地文库
    异步加载未落地）；单跑同场景 9 秒全过。find_until 泵事件重试到
    超时，timeout_ms=0 保持一次性查找口径。
    """
    import sys
    import time

    tools = str(PROJECT_ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from ui_probe.interact import Driver
    from ui_probe.selector import Selector

    driver = Driver.__new__(Driver)
    attempts = {"n": 0}
    pumps: list[int] = []

    def flaky_find(selector: Selector) -> object:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise LookupError("未找到节点")
        return "node"

    driver.find = flaky_find  # type: ignore[method-assign]
    driver.pump = lambda ms=100: pumps.append(ms)  # type: ignore[method-assign]
    assert driver.find_until(Selector(objectName="x"), timeout_ms=5000) == "node"
    assert attempts["n"] == 3 and pumps == [50, 50]

    # 超时后仍抛最后一次 LookupError，且确实等过。
    attempts["n"] = 0
    driver.find = lambda selector: (_ for _ in ()).throw(  # type: ignore[method-assign]
        LookupError("未找到节点")
    )
    driver.pump = lambda ms=100: time.sleep(ms / 1000)  # type: ignore[method-assign]
    started = time.monotonic()
    try:
        driver.find_until(Selector(objectName="x"), timeout_ms=200)
        raise AssertionError("应抛 LookupError")
    except LookupError:
        assert time.monotonic() - started >= 0.2

    # timeout_ms=0：一次性查找，不泵事件。
    pumps.clear()
    driver.pump = lambda ms=100: pumps.append(ms)  # type: ignore[method-assign]
    try:
        driver.find_until(Selector(objectName="x"), timeout_ms=0)
        raise AssertionError("应抛 LookupError")
    except LookupError:
        assert pumps == []
