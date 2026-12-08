"""ADR-636：注册表簇无适配器/无配置失败信号收口。

ADR-635 已知局限点名本轮：容器未就绪（注册表适配器为 None）时桥接
静默返回——添加弹窗 _awaitingAdd 永久停留、发现页 _loading 永转、
钉扎 _pinApplying 永久禁用、启停开关停在假状态、联邦条目空列表
冒充「没有条目」、联邦载文 busy 无回包；适配器内部配置为 None 或
移除返回 False 时刷新冒充成功。断言状态不断言文案（R5），失败
文案只断言非空。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from tests.test_registry_adapter import _build_adapter

URL = "https://raw.githubusercontent.com/a/b/main/m.json"


def _bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._registry_adapter = None
    bridge._text_adapter = None
    return bridge


def test_subscription_ops_without_adapter_report_failures():
    bridge = _bridge()
    failures = []
    bridge.reposLoadFailed.connect(failures.append)
    bridge.addRepo(URL)
    bridge.removeRepo(URL)
    bridge.setRepoEnabled(URL, True)
    bridge.setRepoPinnedRef(URL, "v1.0.0")
    bridge.confirmRepoTrust(URL)
    bridge.rejectRepoTrust(URL)
    bridge.refreshRepos()
    bridge.refreshRepo(URL)
    assert len(failures) == 8
    assert all(m != "" for m in failures)


def test_registry_index_without_adapter_reports_failure():
    bridge = _bridge()
    failures = []
    bridge.registryIndexFailed.connect(failures.append)
    bridge.refreshRegistryIndex(False)
    assert len(failures) == 1 and failures[0] != ""


def test_federated_entries_without_adapter_report_failures():
    bridge = _bridge()
    failures, statuses = [], []
    bridge.registryFederatedEntriesLoadFailed.connect(failures.append)
    bridge.federatedSourceStatusChanged.connect(
        lambda authority, status: statuses.append((authority, status))
    )
    bridge.loadFederatedEntries()
    bridge.refreshFederatedRepo("repo-1")
    bridge.refreshFederatedAll()
    bridge.refreshFederatedSource("authority-1")
    assert len(failures) == 3
    assert all(m != "" for m in failures)
    # 源级失败只发源状态，不盖整列表
    assert len(statuses) == 1
    assert statuses[0][0] == "authority-1"
    assert statuses[0][1]["state"] == "failed"
    assert statuses[0][1]["message"] != ""


def test_federated_load_without_adapter_reports_failure():
    bridge = _bridge()
    failures = []
    bridge.textLoadFailed.connect(failures.append)
    bridge.loadFederatedEntrySegment("a", "e", "r", 1, 100, 1000, 100, "标题")
    bridge.loadFederatedInlineEntry("a", "e", "r", "标题", {})
    assert len(failures) == 2
    assert all(m != "" for m in failures)


def test_with_adapter_still_delegates():
    bridge = _bridge()
    adapter = MagicMock()
    bridge._registry_adapter = adapter
    failures = []
    bridge.reposLoadFailed.connect(failures.append)
    bridge.registryIndexFailed.connect(failures.append)
    bridge.registryFederatedEntriesLoadFailed.connect(failures.append)
    bridge.addRepo(URL)
    bridge.removeRepo(URL)
    bridge.setRepoEnabled(URL, False)
    bridge.setRepoPinnedRef(URL, "")
    bridge.confirmRepoTrust(URL)
    bridge.rejectRepoTrust(URL)
    bridge.refreshRepos()
    bridge.refreshRepo(URL)
    bridge.refreshRegistryIndex(True)
    bridge.loadFederatedEntries()
    bridge.refreshFederatedRepo("repo-1")
    bridge.refreshFederatedSource("authority-1")
    bridge.refreshFederatedAll()
    adapter.addRepo.assert_called_once_with(URL)
    adapter.removeRepo.assert_called_once_with(URL)
    adapter.setRepoEnabled.assert_called_once_with(URL, False)
    adapter.setRepoPinnedRef.assert_called_once_with(URL, "")
    adapter.confirmRepoTrust.assert_called_once_with(URL)
    adapter.rejectRepoTrust.assert_called_once_with(URL)
    adapter.refreshRepos.assert_called_once_with()
    adapter.refreshRepo.assert_called_once_with(URL)
    adapter.refreshRegistryIndex.assert_called_once_with(True)
    adapter.loadFederatedEntries.assert_called_once_with()
    adapter.refreshRepoEntries.assert_called_once_with("repo-1")
    adapter.refreshSourceEntries.assert_called_once_with("authority-1")
    adapter.refreshAllSources.assert_called_once_with()
    assert failures == []


def test_adapter_missing_repo_reports_failure_without_refresh():
    """配置里没有该订阅：启停/信任报失败，不写配置、不刷新冒充成功。"""
    adapter, pool = _build_adapter()
    config = MagicMock()
    config.source_repos.repos = [SimpleNamespace(url="https://other.example/m.json")]
    adapter._runtime_config = config
    failures = []
    adapter.reposLoadFailed.connect(failures.append)
    adapter.setRepoEnabled(URL, True)
    adapter.confirmRepoTrust(URL)
    adapter.rejectRepoTrust(URL)
    assert len(failures) == 3
    assert all(m != "" for m in failures)
    config.set_source_repo_enabled.assert_not_called()
    config.confirm_source_repo_trust.assert_not_called()
    config.reject_source_repo_trust.assert_not_called()
    assert pool.started_workers == []


def test_qml_failure_wiring():
    root = Path(__file__).resolve().parents[1] / "src" / "qml"
    subs = (root / "components" / "SubscriptionsDialog.qml").read_text(encoding="utf-8")
    assert "function onReposLoadFailed(message)" in subs
    assert 'objectName: "subscriptionsErrorText"' in subs
    assert "root._setRepos(root._repos.slice())" in subs
    config = (root / "components" / "RepoConfigDialog.qml").read_text(encoding="utf-8")
    assert 'objectName: "repoConfigErrorText"' in config
    assert "if (root._pinApplying)" in config
    assert "enableRepoSwitch.checked = root._repo" in config
    add = (root / "hub" / "HubAddRepoDialog.qml").read_text(encoding="utf-8")
    assert "if (!root._awaitingAdd && !subscribing) return" in add
