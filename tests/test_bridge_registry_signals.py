"""Bridge 联邦目录信号：QML 可读的 dict 声明 + adapter→bridge 转发。

ADR-436：repoManifestPreviewed / registryIndexLoaded /
federatedSourceStatusChanged 在 bridge 侧也必须是 Signal(dict) /
Signal(str, dict)——只修 adapter 不修 bridge 的转发声明，QML 侧照样
读不到（转发是 adapter 信号直连 bridge 信号的 emit，类型由两端各自
的声明决定）。声明用 staticMetaObject 断言；转发链用真实 adapter +
轻量拼装的 Bridge 验证（QObject.__init__ 补初始化，见下）。
"""

from __future__ import annotations

from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.adapters.registry_adapter import RegistryAdapter
from src.backend.presentation.bridge import Bridge


def _build_bridge_with_adapter(adapter: RegistryAdapter) -> Bridge:
    """拼装只接 registry 信号的 Bridge（不走完整 __init__）。

    Bridge.__new__ 不初始化 C++ 侧，信号连接会报 "Signal source has
    been deleted"；补一个 QObject.__init__ 即可连接信号（同
    test_bridge_injection.py 的 __new__ 用法，但那几处只调普通方法，
    不碰信号）。
    """
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._registry_adapter = adapter
    bridge._connect_registry_signals()
    return bridge


def test_bridge_registry_signals_declared_as_qvariantmap():
    """三路信号在 bridge 侧同样是 QVariantMap 声明（非 PyObject）。"""
    mo = Bridge.staticMetaObject
    assert mo.indexOfSignal("repoManifestPreviewed(QVariantMap)") >= 0
    assert mo.indexOfSignal("registryIndexLoaded(QVariantMap)") >= 0
    assert mo.indexOfSignal("federatedSourceStatusChanged(QString,QVariantMap)") >= 0
    assert mo.indexOfSignal("repoManifestPreviewed(PyObject)") < 0
    assert mo.indexOfSignal("registryIndexLoaded(PyObject)") < 0
    assert mo.indexOfSignal("federatedSourceStatusChanged(QString,PyObject)") < 0


def test_bridge_forwards_registry_signals_with_dict_payload():
    """adapter→bridge 转发不断言类型转换：dict 原样到达 QML 侧。"""
    adapter = RegistryAdapter(MagicMock(), MagicMock())
    bridge = _build_bridge_with_adapter(adapter)

    previews: list[dict] = []
    indexes: list[dict] = []
    statuses: list[tuple[str, dict]] = []
    bridge.repoManifestPreviewed.connect(previews.append)
    bridge.registryIndexLoaded.connect(indexes.append)
    bridge.federatedSourceStatusChanged.connect(
        lambda authority, status: statuses.append((authority, status))
    )

    adapter.repoManifestPreviewed.emit(
        {"type": "directory", "repositories": [{"url": "https://x.test/r.json"}]}
    )
    adapter.registryIndexLoaded.emit({"name": "测试注册表", "hubs": []})
    adapter.sourceStatusChanged.emit("a1", {"state": "failed", "message": "网络不可达"})

    assert previews == [
        {"type": "directory", "repositories": [{"url": "https://x.test/r.json"}]}
    ]
    assert indexes == [{"name": "测试注册表", "hubs": []}]
    assert statuses == [("a1", {"state": "failed", "message": "网络不可达"})]
