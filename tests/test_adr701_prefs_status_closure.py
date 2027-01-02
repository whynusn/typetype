"""ADR-701：分片指标偏好 / 源状态读回值域收口。

探针：两 store 读回原样透传——偏好 key_stroke_min=10**400、
speed_min 为字符串、accuracy_min=NaN、pass_count_min 为 list、
on_fail_action 为 list、condition_on 为字符串直达 QML，未知
嵌套键随保存写回；源状态 state/message 为容器、时间戳巨数/
字符串、consecutive_failures 为字符串、refresh_policy 毒化
直达 QML 且 update 后写回驻留，list_all 还认文件内冒充的
authority 串源。
"""

from __future__ import annotations

import json

from src.backend.integration.slice_metrics_prefs_store import (
    SliceMetricsPrefsStore,
)
from src.backend.integration.source_status_store import (
    SourceStatusStore,
    sanitize_source_status,
)
from src.backend.utils.slice_snapshot import sanitize_slice_metrics_prefs

_LEGAL_PREFS = {
    "condition_on": True,
    "key_stroke_min": 0.0,
    "speed_min": 0,
    "accuracy_min": 0,
    "pass_count_min": 3,
    "on_fail_action": "none",
    "auto_decrease_enabled": True,
    "key_stroke_decrease": 0.5,
    "speed_decrease": 5,
    "accuracy_decrease": 1,
}


def test_legal_prefs_verbatim(tmp_path) -> None:
    path = tmp_path / "prefs.json"
    path.write_text(json.dumps(_LEGAL_PREFS), encoding="utf-8")
    assert SliceMetricsPrefsStore(path).load() == _LEGAL_PREFS


def test_poisoned_prefs_sanitized(tmp_path) -> None:
    path = tmp_path / "prefs.json"
    path.write_text(
        json.dumps(
            {
                "condition_on": "yes",
                "key_stroke_min": 10**400,
                "speed_min": "fast",
                "accuracy_min": float("nan"),
                "pass_count_min": [],
                "on_fail_action": ["retype"],
                "auto_decrease_enabled": "yes",
                "evil": {"x": 1},
            }
        ),
        encoding="utf-8",
    )
    loaded = SliceMetricsPrefsStore(path).load()
    assert loaded == SliceMetricsPrefsStore._DEFAULTS | {"condition_on": True}
    assert "evil" not in loaded


def test_prefs_condition_on_inferred_from_cleaned(tmp_path) -> None:
    """全 0 阈值 + 非 bool 开关：推断为关，不被真值字符串误开。"""
    path = tmp_path / "prefs.json"
    path.write_text(
        json.dumps(
            {
                "condition_on": "yes",
                "key_stroke_min": 0.0,
                "speed_min": 0,
                "accuracy_min": 0,
                "pass_count_min": 1,
                "on_fail_action": "retype",
            }
        ),
        encoding="utf-8",
    )
    assert SliceMetricsPrefsStore(path).load()["condition_on"] is False


def test_prefs_save_sanitizes_poisoned_input(tmp_path) -> None:
    path = tmp_path / "prefs.json"
    store = SliceMetricsPrefsStore(path)
    store.save({**_LEGAL_PREFS, "speed_min": "fast", "evil": [1]})
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["speed_min"] == SliceMetricsPrefsStore._DEFAULTS["speed_min"]
    assert "evil" not in on_disk


def test_sanitize_prefs_non_dict_defaults() -> None:
    defaults = SliceMetricsPrefsStore._DEFAULTS
    assert sanitize_slice_metrics_prefs([1], defaults) == defaults | {
        "condition_on": True
    }


def _poison_status(store: SourceStatusStore, authority: str) -> None:
    path = store._path(authority)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "authority": "spoof",
                "state": ["ok"],
                "message": {"x": 1},
                "last_checked_at": 10**400,
                "last_success_at": "yesterday",
                "last_error_at": float("nan"),
                "last_error": 42,
                "consecutive_failures": "many",
                "source_label": ["x"],
                "repo_url": 123,
                "refresh_policy": {
                    "mode": ["interval"],
                    "interval_seconds": 10**400,
                },
                "evil": [1],
            }
        ),
        encoding="utf-8",
    )


def test_poisoned_status_sanitized_on_read(tmp_path) -> None:
    store = SourceStatusStore(tmp_path)
    _poison_status(store, "auth1")
    status = store.get("auth1")
    assert status["authority"] == "auth1"
    assert status["state"] == "unknown"
    assert status["message"] == "" and status["last_error"] == ""
    assert status["last_checked_at"] is None
    assert status["last_success_at"] is None
    assert status["last_error_at"] is None
    assert status["consecutive_failures"] == 0
    assert status["source_label"] == "" and status["repo_url"] == ""
    assert status["refresh_policy"] == {
        "mode": "on_demand",
        "interval_seconds": 366 * 86400,
    }
    assert "evil" not in status


def test_status_list_all_rejects_spoofed_authority(tmp_path) -> None:
    store = SourceStatusStore(tmp_path)
    _poison_status(store, "auth1")
    store.update("auth2", state="ok", checked_at=10.0)
    assert set(store.list_all()) == {"auth2"}


def test_status_update_does_not_write_back_poison(tmp_path) -> None:
    store = SourceStatusStore(tmp_path)
    _poison_status(store, "auth1")
    store.update("auth1", state="failed", message="boom", checked_at=20.0)
    status = store.get("auth1")
    assert status["state"] == "failed"
    assert status["consecutive_failures"] == 1
    assert status["last_success_at"] is None
    on_disk = json.loads(store._path("auth1").read_text(encoding="utf-8"))
    assert on_disk["authority"] == "auth1"
    assert "evil" not in on_disk
    assert set(store.list_all()) == {"auth1"}


def test_legal_status_verbatim() -> None:
    legal = {
        "authority": "a1",
        "state": "ok",
        "message": "",
        "last_checked_at": 30.0,
        "last_success_at": 30.0,
        "last_error_at": None,
        "last_error": "",
        "consecutive_failures": 0,
        "source_label": "一言",
        "source_type": "ott-rule",
        "repo_id": "r1",
        "repo_name": "Hub",
        "repo_url": "https://example.com",
        "refresh_policy": {"mode": "interval", "interval_seconds": 3600},
    }
    assert sanitize_source_status(legal, "a1") == legal
