"""ADR-640：死信号与死路径收口。

桥接每个 Signal 必须有 QML 承接（Connections handler）或作 Property
notify；无承接的信号是假 API 面——发射了没人听、读代码的人误以为有
反馈。本地预览批量读取（requestLocalTextContents）全仓无调用方，
整链删除。
"""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BRIDGE = PROJECT_ROOT / "src/backend/presentation/bridge.py"

DEAD_BRIDGE_SIGNALS = [
    "aiTextGenerated",  # 从不发射（AI 走 aiTextPartial 流式 + 载文）
    "localTextContentsLoaded",  # 无调用方的本地预览死路径
    "localTextContentsLoadFailed",
    "zitiSchemeImported",  # 导入成功由 schemesLoaded/schemeLoaded 回包承接
    "readerFontUrlChanged",  # QML 只读 readerFontPath 属性
    "registryIndexLoadingChanged",  # 发现页自管 _loading
]


def test_every_bridge_signal_has_qml_handler_or_notify() -> None:
    source = BRIDGE.read_text(encoding="utf-8")
    signals = re.findall(r"^\s{4}(\w+)\s*=\s*Signal\(", source, re.M)
    assert signals, "桥接信号盘点为空，盘点口径已失效"
    notify = set(re.findall(r"notify\s*=\s*(\w+)", source))
    qml = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in (PROJECT_ROOT / "src/qml").rglob("*.qml")
    )
    orphans = []
    for name in signals:
        handler = "on" + name[0].upper() + name[1:]
        has_handler = re.search(rf"function\s+{handler}\s*\(", qml) or re.search(
            rf"^\s*{handler}\s*:", qml, re.M
        )
        if not has_handler and name not in notify:
            orphans.append(name)
    assert orphans == [], f"无 QML 承接的桥接信号：{orphans}"


def test_dead_signals_and_path_removed() -> None:
    bridge = BRIDGE.read_text(encoding="utf-8")
    for name in DEAD_BRIDGE_SIGNALS:
        assert name not in bridge, name
    assert "requestLocalTextContents" not in bridge
    adapters = PROJECT_ROOT / "src/backend/presentation/adapters"
    text_adapter = (adapters / "text_adapter.py").read_text(encoding="utf-8")
    assert "requestLocalTextContents" not in text_adapter
    assert "localTextContents" not in text_adapter
    assert "_preview_generation" not in text_adapter
    ziti_adapter = (adapters / "ziti_adapter.py").read_text(encoding="utf-8")
    assert "schemeImported" not in ziti_adapter
    registry_adapter = (adapters / "registry_adapter.py").read_text(encoding="utf-8")
    assert "registryIndexLoadingChanged" not in registry_adapter


def test_registry_loading_flag_still_guards_reentry() -> None:
    """信号删了，防重入标志本身保留：置位/复位如实反映。"""
    from unittest.mock import MagicMock

    from src.backend.presentation.adapters.registry_adapter import RegistryAdapter

    adapter = RegistryAdapter(MagicMock(), MagicMock())
    assert adapter.registry_loading is False
    adapter._set_registry_loading(True)
    assert adapter.registry_loading is True
    adapter._set_registry_loading(False)
    assert adapter.registry_loading is False
