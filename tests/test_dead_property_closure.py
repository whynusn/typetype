"""ADR-642：死属性收口。

桥接每个 Property 必须有 QML/JS 读取方；无人读的属性是假 API 面——
还要为它维护 notify 信号、适配器转发与测试 pin（ADR-640 信号盘点、
ADR-641 槽盘点的属性侧对应）。本轮删 8 个死属性，连同只为它们存在
的 6 个 notify 信号（桥接 + 适配器 + 转发）。
"""

import ast
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BRIDGE = PROJECT_ROOT / "src/backend/presentation/bridge.py"
ADAPTERS = PROJECT_ROOT / "src/backend/presentation/adapters"

DEAD_BRIDGE_PROPERTIES = [
    "textLoading",  # 载文忙碌由各来源面板自管，桥接属性无人读
    "defaultTextSourceKey",  # 启动来源走 startupTextSourceKey
    "textSourceOptions",  # 来源下拉早已由载文中心 tab 取代
    "backspace",  # 成绩区只显示速度/击键/码长/键准
    "correction",
    "reposLoading",  # 订阅列表忙碌由 federatedEntriesLoading 承接
    "refreshingFederatedRepo",  # 组头动画走源级 refreshingFederatedSources
    "typingHistoryTotalChars",  # 个人中心不显示总字数
]

# 只为上述死属性存在的 notify 信号（defaultTextSourceKeyChanged 仍是
# startupTextSourceKey 的 notify、typingHistorySummaryChanged 仍有多
# 个活属性共用，均保留）。
DEAD_BRIDGE_SIGNALS = [
    "textLoadingChanged",
    "textSourceOptionsChanged",
    "backspaceChanged",
    "correctionChanged",
    "reposLoadingChanged",
    "refreshingFederatedRepoChanged",
]


def _bridge_properties() -> list[str]:
    tree = ast.parse(BRIDGE.read_text(encoding="utf-8"))
    props = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Bridge":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and any(
                    ast.unparse(d).startswith("Property") for d in item.decorator_list
                ):
                    props.append(item.name)
    return props


def test_every_bridge_property_has_qml_reader() -> None:
    props = _bridge_properties()
    assert props, "桥接属性盘点为空，盘点口径已失效"
    ui = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for pattern in ("*.qml", "*.js")
        for p in (PROJECT_ROOT / "src").rglob(pattern)
    )
    orphans = [name for name in props if not re.search(rf"\b{name}\b", ui)]
    assert orphans == [], f"无 QML 读取方的桥接属性：{orphans}"


def test_dead_properties_and_signals_removed() -> None:
    props = set(_bridge_properties())
    for name in DEAD_BRIDGE_PROPERTIES:
        assert name not in props, name
    bridge = BRIDGE.read_text(encoding="utf-8")
    for name in DEAD_BRIDGE_SIGNALS:
        assert name not in bridge, name
    assert "textLoadingChanged" not in (ADAPTERS / "text_adapter.py").read_text(
        encoding="utf-8"
    )
    typing = (ADAPTERS / "typing_adapter.py").read_text(encoding="utf-8")
    assert "backspaceChanged" not in typing
    assert "correctionChanged" not in typing
    assert "_reset_signal_cache" not in typing
    registry = (ADAPTERS / "registry_adapter.py").read_text(encoding="utf-8")
    assert "reposLoadingChanged" not in registry
    assert "refreshingRepoChanged" not in registry


def test_downstream_state_still_tracked() -> None:
    """属性/信号删了，下游状态本身保留：置位/复位如实反映。"""
    from unittest.mock import MagicMock

    from src.backend.presentation.adapters.registry_adapter import RegistryAdapter
    from src.backend.presentation.adapters.text_adapter import TextAdapter

    registry = RegistryAdapter(MagicMock(), MagicMock())
    assert registry.repos_loading is False
    registry._set_repos_loading(True)
    assert registry.repos_loading is True
    registry._set_repos_loading(False)
    assert registry.repos_loading is False
    registry._set_refreshing_repo("repo-1")
    assert registry.refreshing_repo == "repo-1"
    registry._set_refreshing_repo("")
    assert registry.refreshing_repo == ""

    text = TextAdapter(MagicMock(), MagicMock())
    assert text.text_loading is False
    text._set_text_loading(True)
    assert text.text_loading is True
    text._set_text_loading(False)
    assert text.text_loading is False
