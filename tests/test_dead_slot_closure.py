"""ADR-641：死槽收口。

桥接每个 Slot 必须有 QML/JS 调用方、桥接内部 ``self.`` 分派调用方，
或登记在程序化 API 白名单里；三者皆无的槽是假 API 面——没人能调到，
却要为它维护转发、失败路由与测试 pin（ADR-640 信号盘点的槽侧对应）。
"""

import ast
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BRIDGE = PROJECT_ROOT / "src/backend/presentation/bridge.py"

DEAD_BRIDGE_SLOTS = [
    "getScoreMessage",  # 成绩复制走 copyScoreMessage
    "getScorePlainText",
    "isLastSlice",  # 片导航走 loadNextSlice 等活槽
    "shouldRetype",  # 重打走 handleSliceRetype
    "buildAggregateScore",  # 聚合成绩无界面承接
    "copyAggregateScore",
    "getTextSliceProgress",  # 进度恢复走 prepare/applySliceProgressRestore
    "saveTextSliceProgress",
    "getLastSliceStats",
    "setRegistryPrimaryUrl",  # ADR-013 兼容占位，QML 引用早已清理
    "setRegistryMirrorUrl",
    "setRegistryUrls",
    "refreshFederatedRepo",  # 组头刷新走 refreshFederatedSource
    "loadTypingHistory",  # 历史刷新由 typingHistoryChanged 信号驱动
]

# 无 QML 直调、但保留的程序化 API：带无适配器失败守卫（ADR-634/636）
# 或统一入口语义，删改须连守卫测试一起评估，不在本轮口径。
PROGRAMMATIC_SLOTS = {
    "loadCurrentTrainerSegment",
    "loadNextTrainerSegment",
    "loadPreviousTrainerSegment",
    "shuffleCurrentTrainerGroup",
    "startFileTextSession",
    "getRegistryIndex",
    "refreshRepo",
}


def _bridge_slots() -> list[str]:
    tree = ast.parse(BRIDGE.read_text(encoding="utf-8"))
    slots = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Bridge":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and any(
                    ast.unparse(d).startswith("Slot") for d in item.decorator_list
                ):
                    slots.append(item.name)
    return slots


def test_every_bridge_slot_has_caller() -> None:
    slots = _bridge_slots()
    assert slots, "桥接槽盘点为空，盘点口径已失效"
    bridge = BRIDGE.read_text(encoding="utf-8")
    ui = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for pattern in ("*.qml", "*.js")
        for p in (PROJECT_ROOT / "src").rglob(pattern)
    )
    orphans = []
    for name in slots:
        if name in PROGRAMMATIC_SLOTS:
            continue
        if re.search(rf"\b{name}\b", ui):
            continue
        if re.search(rf"self\.{name}\s*\(", bridge):
            continue
        orphans.append(name)
    assert orphans == [], f"无调用方的桥接槽：{orphans}"


def test_dead_slots_removed() -> None:
    slots = set(_bridge_slots())
    for name in DEAD_BRIDGE_SLOTS:
        assert name not in slots, name


def test_programmatic_allowlist_still_exists() -> None:
    """白名单不许留已删槽名，否则盘点口径悄悄变宽。"""
    assert PROGRAMMATIC_SLOTS <= set(_bridge_slots())
