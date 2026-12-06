"""ADR-584：bridge.py 分段十二上（行 3600–3890）剩余盲区目标测试。

范围：getTextSliceProgress / saveTextSliceProgress / getSliceStatus /
getSliceCriteria / getLastSliceStats / setRegistryPrimaryUrl /
setRegistryMirrorUrl / setPenalizedSpeedEnabled / setChordModeEnabled /
setScriptsEnabled / getRepos / previewRepoManifest / addRepo /
refreshRegistryIndex / getRegistryIndex / removeRepo / setRepoEnabled /
setRepoPinnedRef / confirmRepoTrust / rejectRepoTrust / refreshRepos /
refreshRepo / loadFederatedEntries / refreshFederatedRepo /
refreshFederatedSource / refreshFederatedAll / setSourceRefreshOverride /
clearSourceRefreshOverride / getFederatedSourceStatuses /
getSourceRefreshOverrides
（setSliceCriteria 3601-3629、loadSliceMetricsPrefs 3631-3634、
saveSliceMetricsPrefs 3637-3661、setRegistryUrls 3706-3712 已有覆盖，不补；
loginWenlai 起于 3891，属分段十二下，留待 ADR-585）。
缺口来源：全量 coverage（ADR-583 轮，
hidden_files/coverage_adr583_src.txt）：bridge.py 87%（2423 句 /
250 缺失），本段缺失 3664-3667, 3671-3672, 3677, 3682-3684, 3689,
3698, 3703, 3716-3726, 3731-3738, 3746-3749, 3758-3760, 3765-3767,
3772->exit, 3778-3779, 3784-3786, 3791->exit, 3797->exit, 3807->exit,
3813-3814, 3819-3820, 3825-3826, 3831-3832, 3837-3838, 3843-3844,
3849-3850, 3855-3856, 3863-3867, 3871-3875, 3880-3882, 3886-3889。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr583_src_gaps.py）；adapters 一律 MagicMock，行为属性逐则显式赋值
（MagicMock 默认返回值 truthy，不可依赖；_typing_adapter.is_slice_mode
缺省 False；_registry_adapter 缺省 None）；信号用 connect 抓取，只断言
状态 / 信号 / 行为，不断言文案。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._text_adapter = MagicMock()
    rc = MagicMock()
    rc.typing = SimpleNamespace(penalized_speed_enabled=False, chord_mode_enabled=False)
    rc.ott = SimpleNamespace(scripts_enabled=False)
    bridge._text_adapter.runtime_config = rc
    bridge._char_stats_adapter = MagicMock()
    bridge._coordinator = MagicMock()
    bridge._upload_text_adapter = None
    bridge._registry_adapter = None
    bridge._wenlai_adapter = None
    bridge._local_article_adapter = None
    bridge._trainer_adapter = None
    bridge._ziti_adapter = None
    bridge._ai_text_adapter = None
    bridge._font_adapter = None
    bridge._key_listener = None
    bridge._typing_history_gateway = None
    bridge._typing_totals_gateway = None
    bridge._is_special_platform = False
    bridge._text_id = 0
    bridge._lower_pane_focused = False
    bridge._progress_key_text = ""
    bridge._progress_key_override = ""
    bridge._current_shuffle_seed = None
    bridge._pending_restored_progress = None
    bridge._pending_restore_key = ""
    bridge._slice_progress_usecase = None
    bridge._slice_metrics_prefs_usecase = None
    bridge._ott_segment_provider_factory = None
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


def _capture(bridge, signal_name):
    emitted: list[int] = []
    getattr(bridge, signal_name).connect(lambda: emitted.append(1))
    return emitted


def _registry_bridge():
    bridge = _build_bridge()
    adapter = MagicMock()
    bridge._registry_adapter = adapter
    return bridge, adapter


def _plain_runtime_config(**typing):
    """无 update_* 方法的裸配置（SimpleNamespace）：updater 缺失分支用。"""
    return SimpleNamespace(
        typing=SimpleNamespace(
            penalized_speed_enabled=typing.get("penalized", False),
            chord_mode_enabled=typing.get("chord", False),
        ),
        ott=SimpleNamespace(scripts_enabled=typing.get("scripts", False)),
    )


# ============================================================
# A getTextSliceProgress ×3
# ============================================================


def test_a1_progress_usecase_none_returns_empty():
    bridge = _build_bridge()
    assert bridge.getTextSliceProgress("某文") == {}


def test_a2_progress_usecase_falsy_result_returns_empty():
    bridge = _build_bridge()
    usecase = MagicMock()
    usecase.get_progress.return_value = None
    bridge._slice_progress_usecase = usecase
    assert bridge.getTextSliceProgress("某文") == {}
    usecase.get_progress.return_value = {}
    assert bridge.getTextSliceProgress("某文") == {}
    assert usecase.get_progress.call_count == 2
    usecase.get_progress.assert_called_with("某文")


def test_a3_progress_usecase_result_returned_as_is():
    bridge = _build_bridge()
    usecase = MagicMock()
    progress = {"slice_index": 3, "passed": [1, 2]}
    usecase.get_progress.return_value = progress
    bridge._slice_progress_usecase = usecase
    assert bridge.getTextSliceProgress("某文") is progress


# ============================================================
# B saveTextSliceProgress ×2
# ============================================================


def test_b1_save_progress_usecase_none_is_noop():
    bridge = _build_bridge()
    bridge.saveTextSliceProgress("某文", "标题", {"slice_index": 1})


def test_b2_save_progress_usecase_called_with_args():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    progress = {"slice_index": 2}
    bridge.saveTextSliceProgress("某文", "标题", progress)
    usecase.save_progress.assert_called_once_with("某文", "标题", progress)


# ============================================================
# C getSliceStatus ×1
# ============================================================


def test_c1_slice_status_passthrough():
    bridge = _build_bridge()
    bridge._typing_adapter.get_slice_status.return_value = "第 2/5 片"
    assert bridge.getSliceStatus() == "第 2/5 片"
    bridge._typing_adapter.get_slice_status.assert_called_once_with()


# ============================================================
# D getSliceCriteria ×2
# ============================================================


def test_d1_criteria_not_slice_mode_returns_empty():
    bridge = _build_bridge()
    bridge._typing_adapter.is_slice_mode.return_value = False
    assert bridge.getSliceCriteria() == ""
    bridge._typing_adapter.get_slice_criteria_text.assert_not_called()


def test_d2_criteria_slice_mode_passthrough():
    bridge = _build_bridge()
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._typing_adapter.get_slice_criteria_text.return_value = "达标条件"
    assert bridge.getSliceCriteria() == "达标条件"


# ============================================================
# E getLastSliceStats ×1
# ============================================================


def test_e1_last_slice_stats_passthrough():
    bridge = _build_bridge()
    stats = {"speed": 60.0, "accuracy": 98}
    bridge._typing_adapter.get_last_slice_stats.return_value = stats
    assert bridge.getLastSliceStats() is stats


# ============================================================
# F setRegistryPrimaryUrl / setRegistryMirrorUrl ×2
# ============================================================


def test_f1_primary_url_persisted():
    bridge = _build_bridge()
    bridge.setRegistryPrimaryUrl("https://primary.example.invalid")
    rc = bridge._text_adapter.runtime_config
    rc.update_registry_url.assert_called_once_with(
        primary_url="https://primary.example.invalid"
    )


def test_f2_mirror_url_persisted():
    bridge = _build_bridge()
    bridge.setRegistryMirrorUrl("https://mirror.example.invalid")
    rc = bridge._text_adapter.runtime_config
    rc.update_registry_url.assert_called_once_with(
        mirror_url="https://mirror.example.invalid"
    )


# ============================================================
# G setPenalizedSpeedEnabled ×5
# ============================================================


def test_g1_penalized_same_value_early_return():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config.typing.penalized_speed_enabled = True
    emitted = _capture(bridge, "penalizedSpeedChanged")
    bridge.setPenalizedSpeedEnabled(True)
    rc = bridge._text_adapter.runtime_config
    rc.update_typing_config.assert_not_called()
    assert emitted == []


def test_g2_penalized_enabled_persists_syncs_and_emits():
    bridge = _build_bridge()
    emitted = _capture(bridge, "penalizedSpeedChanged")
    bridge.setPenalizedSpeedEnabled(True)
    rc = bridge._text_adapter.runtime_config
    rc.update_typing_config.assert_called_once_with(penalized_speed_enabled=True)
    bridge._typing_adapter.sync_penalized_speed.assert_called_once_with()
    assert emitted == [1]


def test_g3_penalized_updater_missing_returns_silently():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config = _plain_runtime_config()
    emitted = _capture(bridge, "penalizedSpeedChanged")
    bridge.setPenalizedSpeedEnabled(True)
    assert emitted == []


def test_g4_penalized_runtime_config_none_returns_silently():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config = None
    emitted = _capture(bridge, "penalizedSpeedChanged")
    bridge.setPenalizedSpeedEnabled(True)
    assert emitted == []


def test_g5_penalized_sync_missing_still_persists_and_emits():
    bridge = _build_bridge()
    bridge._typing_adapter.sync_penalized_speed = None
    emitted = _capture(bridge, "penalizedSpeedChanged")
    bridge.setPenalizedSpeedEnabled(True)
    rc = bridge._text_adapter.runtime_config
    rc.update_typing_config.assert_called_once_with(penalized_speed_enabled=True)
    assert emitted == [1]


# ============================================================
# H setChordModeEnabled ×4
# ============================================================


def test_h1_chord_same_value_early_return():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config.typing.chord_mode_enabled = True
    emitted = _capture(bridge, "chordModeChanged")
    bridge.setChordModeEnabled(True)
    rc = bridge._text_adapter.runtime_config
    rc.update_typing_config.assert_not_called()
    assert emitted == []


def test_h2_chord_enabled_persists_and_emits():
    bridge = _build_bridge()
    emitted = _capture(bridge, "chordModeChanged")
    bridge.setChordModeEnabled(True)
    rc = bridge._text_adapter.runtime_config
    rc.update_typing_config.assert_called_once_with(chord_mode_enabled=True)
    assert emitted == [1]


def test_h3_chord_updater_missing_returns_silently():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config = _plain_runtime_config()
    emitted = _capture(bridge, "chordModeChanged")
    bridge.setChordModeEnabled(True)
    assert emitted == []


def test_h4_chord_runtime_config_none_returns_silently():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config = None
    emitted = _capture(bridge, "chordModeChanged")
    bridge.setChordModeEnabled(True)
    assert emitted == []


# ============================================================
# I setScriptsEnabled ×3
# ============================================================


def test_i1_scripts_same_value_early_return():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config.ott.scripts_enabled = True
    emitted = _capture(bridge, "scriptsEnabledChanged")
    bridge.setScriptsEnabled(True)
    rc = bridge._text_adapter.runtime_config
    rc.update_scripts_enabled.assert_not_called()
    assert emitted == []


def test_i2_scripts_enabled_persists_and_emits():
    bridge = _build_bridge()
    emitted = _capture(bridge, "scriptsEnabledChanged")
    bridge.setScriptsEnabled(True)
    rc = bridge._text_adapter.runtime_config
    rc.update_scripts_enabled.assert_called_once_with(True)
    assert emitted == [1]


def test_i3_scripts_disabled_persists_and_emits():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config.ott.scripts_enabled = True
    emitted = _capture(bridge, "scriptsEnabledChanged")
    bridge.setScriptsEnabled(False)
    rc = bridge._text_adapter.runtime_config
    rc.update_scripts_enabled.assert_called_once_with(False)
    assert emitted == [1]


# ============================================================
# J getRepos ×2
# ============================================================


def test_j1_repos_adapter_none_returns_empty():
    bridge = _build_bridge()
    assert bridge.getRepos() == []


def test_j2_repos_adapter_passthrough():
    bridge, adapter = _registry_bridge()
    repos = [{"url": "https://repo.example.invalid"}]
    adapter.getRepos.return_value = repos
    assert bridge.getRepos() is repos


# ============================================================
# K previewRepoManifest ×2
# ============================================================


def test_k1_preview_adapter_none_returns_not_ready():
    bridge = _build_bridge()
    assert bridge.previewRepoManifest("https://repo.example.invalid") == {
        "url": "https://repo.example.invalid",
        "error": "注册表未就绪",
    }


def test_k2_preview_adapter_passthrough():
    bridge, adapter = _registry_bridge()
    manifest = {"url": "https://repo.example.invalid", "name": "某仓"}
    adapter.previewRepoManifest.return_value = manifest
    assert bridge.previewRepoManifest("https://repo.example.invalid") is manifest
    adapter.previewRepoManifest.assert_called_once_with("https://repo.example.invalid")


# ============================================================
# L addRepo ×1（仅 None 分支：3773 已有覆盖）
# ============================================================


def test_l1_add_repo_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.addRepo("https://repo.example.invalid")


# ============================================================
# M refreshRegistryIndex ×2
# ============================================================


def test_m1_refresh_index_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.refreshRegistryIndex(True)


def test_m2_refresh_index_adapter_called_with_force():
    bridge, adapter = _registry_bridge()
    bridge.refreshRegistryIndex(True)
    adapter.refreshRegistryIndex.assert_called_once_with(True)
    bridge.refreshRegistryIndex()
    assert adapter.refreshRegistryIndex.call_count == 2
    adapter.refreshRegistryIndex.assert_called_with(False)


# ============================================================
# N getRegistryIndex ×2
# ============================================================


def test_n1_registry_index_adapter_none_returns_empty():
    bridge = _build_bridge()
    assert bridge.getRegistryIndex() == {}


def test_n2_registry_index_adapter_passthrough():
    bridge, adapter = _registry_bridge()
    payload = {"repos": []}
    adapter.getRegistryIndex.return_value = payload
    assert bridge.getRegistryIndex() is payload


# ============================================================
# O removeRepo / setRepoEnabled / setRepoPinnedRef ×3（仅 None 分支）
# ============================================================


def test_o1_remove_repo_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.removeRepo("https://repo.example.invalid")


def test_o2_set_repo_enabled_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.setRepoEnabled("https://repo.example.invalid", False)


def test_o3_set_repo_pinned_ref_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.setRepoPinnedRef("https://repo.example.invalid", "v1.0")


# ============================================================
# P confirmRepoTrust / rejectRepoTrust ×4
# ============================================================


def test_p1_confirm_trust_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.confirmRepoTrust("https://repo.example.invalid")


def test_p2_confirm_trust_adapter_called():
    bridge, adapter = _registry_bridge()
    bridge.confirmRepoTrust("https://repo.example.invalid")
    adapter.confirmRepoTrust.assert_called_once_with("https://repo.example.invalid")


def test_p3_reject_trust_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.rejectRepoTrust("https://repo.example.invalid")


def test_p4_reject_trust_adapter_called():
    bridge, adapter = _registry_bridge()
    bridge.rejectRepoTrust("https://repo.example.invalid")
    adapter.rejectRepoTrust.assert_called_once_with("https://repo.example.invalid")


# ============================================================
# Q refreshRepos / refreshRepo / loadFederatedEntries ×6
# ============================================================


def test_q1_refresh_repos_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.refreshRepos()


def test_q2_refresh_repos_adapter_called():
    bridge, adapter = _registry_bridge()
    bridge.refreshRepos()
    adapter.refreshRepos.assert_called_once_with()


def test_q3_refresh_repo_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.refreshRepo("https://repo.example.invalid")


def test_q4_refresh_repo_adapter_called():
    bridge, adapter = _registry_bridge()
    bridge.refreshRepo("https://repo.example.invalid")
    adapter.refreshRepo.assert_called_once_with("https://repo.example.invalid")


def test_q5_load_federated_entries_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadFederatedEntries()


def test_q6_load_federated_entries_adapter_called():
    bridge, adapter = _registry_bridge()
    bridge.loadFederatedEntries()
    adapter.loadFederatedEntries.assert_called_once_with()


# ============================================================
# R refreshFederatedRepo / refreshFederatedSource / refreshFederatedAll ×6
# ============================================================


def test_r1_refresh_federated_repo_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.refreshFederatedRepo("repo-1")


def test_r2_refresh_federated_repo_delegates_to_repo_entries():
    bridge, adapter = _registry_bridge()
    bridge.refreshFederatedRepo("repo-1")
    adapter.refreshRepoEntries.assert_called_once_with("repo-1")


def test_r3_refresh_federated_source_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.refreshFederatedSource("auth-1")


def test_r4_refresh_federated_source_delegates_to_source_entries():
    bridge, adapter = _registry_bridge()
    bridge.refreshFederatedSource("auth-1")
    adapter.refreshSourceEntries.assert_called_once_with("auth-1")


def test_r5_refresh_federated_all_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.refreshFederatedAll()


def test_r6_refresh_federated_all_delegates_to_all_sources():
    bridge, adapter = _registry_bridge()
    bridge.refreshFederatedAll()
    adapter.refreshAllSources.assert_called_once_with()


# ============================================================
# S setSourceRefreshOverride ×4
# ============================================================


def test_s1_override_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.setSourceRefreshOverride("auth-1", "daily", 3600)


def test_s2_override_catalog_none_is_noop():
    bridge, adapter = _registry_bridge()
    adapter.catalog = None
    bridge.setSourceRefreshOverride("auth-1", "daily", 3600)


def test_s3_override_runtime_config_none_is_noop():
    bridge, adapter = _registry_bridge()
    adapter._runtime_config = None
    bridge.setSourceRefreshOverride("auth-1", "daily", 3600)


def test_s4_override_runtime_config_called_with_args():
    bridge, adapter = _registry_bridge()
    bridge.setSourceRefreshOverride("auth-1", "daily", 3600)
    adapter._runtime_config.set_source_refresh_override.assert_called_once_with(
        "auth-1", "daily", 3600
    )


# ============================================================
# T clearSourceRefreshOverride ×4
# ============================================================


def test_t1_clear_override_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.clearSourceRefreshOverride("auth-1")


def test_t2_clear_override_catalog_none_is_noop():
    bridge, adapter = _registry_bridge()
    adapter.catalog = None
    bridge.clearSourceRefreshOverride("auth-1")


def test_t3_clear_override_runtime_config_none_is_noop():
    bridge, adapter = _registry_bridge()
    adapter._runtime_config = None
    bridge.clearSourceRefreshOverride("auth-1")


def test_t4_clear_override_runtime_config_called_with_authority():
    bridge, adapter = _registry_bridge()
    bridge.clearSourceRefreshOverride("auth-1")
    adapter._runtime_config.clear_source_refresh_override.assert_called_once_with(
        "auth-1"
    )


# ============================================================
# U getFederatedSourceStatuses ×2
# ============================================================


def test_u1_source_statuses_adapter_none_returns_empty():
    bridge = _build_bridge()
    assert bridge.getFederatedSourceStatuses() == {}


def test_u2_source_statuses_adapter_passthrough():
    bridge, adapter = _registry_bridge()
    statuses = {"auth-1": {"ok": True}}
    adapter.source_statuses = statuses
    assert bridge.getFederatedSourceStatuses() is statuses


# ============================================================
# V getSourceRefreshOverrides ×4
# ============================================================


def test_v1_overrides_adapter_none_returns_empty():
    bridge = _build_bridge()
    assert bridge.getSourceRefreshOverrides() == {}


def test_v2_overrides_catalog_none_returns_empty():
    bridge, adapter = _registry_bridge()
    adapter.catalog = None
    assert bridge.getSourceRefreshOverrides() == {}


def test_v3_overrides_runtime_config_none_returns_empty():
    bridge, adapter = _registry_bridge()
    adapter._runtime_config = None
    assert bridge.getSourceRefreshOverrides() == {}


def test_v4_overrides_runtime_config_returned_as_dict():
    bridge, adapter = _registry_bridge()
    adapter._runtime_config.source_refresh_overrides = SimpleNamespace(
        overrides={"auth-1": {"mode": "daily", "interval_seconds": 3600}}
    )
    assert bridge.getSourceRefreshOverrides() == {
        "auth-1": {"mode": "daily", "interval_seconds": 3600}
    }
