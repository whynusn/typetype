"""ADR-696 收口：合法 0 达标阈值不再被 ``||`` 默认值吞掉。

探针（旧口径）：偏好落盘 0/0/0 + 连达标 3 次，回读面板变
击键 0 / 速度 100 / 键准 95（loadSlicePrefs 的 ``||``）；
恢复进度全 0 + pass 3 + 不重打被 bridge 反推 condition_on
=False，连达标被强制回 1；关达标启动 save 路清零面板阈值
落盘，物化路径却把面板阈值写进进度 metrics、恢复时反推
成开。本文件锁死 QML pickDefined 单点（QJSEngine 实跑）、
后端 infer_condition_on 单点、偏好 condition_on 落盘与旧
文件推断、bridge 恢复推断补 pass，并静态锁死三处 QML 接线
不再出现 ``||`` 数值回退。
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

from src.backend.integration.slice_metrics_prefs_store import (
    SliceMetricsPrefsStore,
)
from src.backend.presentation.bridge import Bridge
from src.backend.utils.slice_criteria import infer_condition_on

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/SliceCriteria.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    yield eng
    del app


def _eval(engine, expr):
    result = engine.evaluate(expr)
    assert not result.isError(), result.toString()
    return result


def test_pick_defined_preserves_zero_false_empty(engine):
    assert _eval(engine, "pickDefined(0, 100)").toNumber() == 0
    assert _eval(engine, "pickDefined(0.0, 6.0)").toNumber() == 0
    assert _eval(engine, "pickDefined(false, true)").toBool() is False
    assert _eval(engine, 'pickDefined("", "retype")').toString() == ""


def test_pick_defined_falls_back_only_on_missing(engine):
    assert _eval(engine, "pickDefined(undefined, 100)").toNumber() == 100
    assert _eval(engine, "pickDefined(null, 95)").toNumber() == 95
    assert _eval(engine, "pickDefined(80, 100)").toNumber() == 80


def test_infer_condition_on_pass_count_counts():
    metrics = {
        "key_stroke_min": 0,
        "speed_min": 0,
        "accuracy_min": 0,
        "pass_count_min": 3,
        "on_fail_action": "none",
    }
    assert infer_condition_on(metrics, on_fail_counts=True) is True
    assert infer_condition_on(metrics, on_fail_counts=False) is True


def test_infer_condition_on_all_zero_pass_one_is_off():
    metrics = {
        "key_stroke_min": 0,
        "speed_min": 0,
        "accuracy_min": 0,
        "pass_count_min": 1,
        "on_fail_action": "none",
    }
    assert infer_condition_on(metrics, on_fail_counts=True) is False
    assert infer_condition_on({}, on_fail_counts=True) is False


def test_infer_condition_on_on_fail_only_counts_for_progress():
    metrics = {"pass_count_min": 1, "on_fail_action": "retype"}
    assert infer_condition_on(metrics, on_fail_counts=True) is True
    # 偏好旧文件：on_fail 是面板原值，关达标也照存，不计入
    assert infer_condition_on(metrics, on_fail_counts=False) is False


def test_prefs_roundtrip_zero_thresholds_and_condition_on(tmp_path):
    path = tmp_path / "prefs.json"
    store = SliceMetricsPrefsStore(path)
    prefs = {
        "condition_on": True,
        "key_stroke_min": 0.0,
        "speed_min": 0,
        "accuracy_min": 0,
        "pass_count_min": 3,
        "on_fail_action": "none",
        "auto_decrease_enabled": False,
        "key_stroke_decrease": 0.0,
        "speed_decrease": 0,
        "accuracy_decrease": 0,
    }
    assert store.save(prefs) is True
    assert SliceMetricsPrefsStore(path).load() == prefs


def test_prefs_legacy_file_without_condition_on_inferred(tmp_path):
    path = tmp_path / "prefs.json"
    path.write_text(
        json.dumps(
            {
                "key_stroke_min": 0.0,
                "speed_min": 0,
                "accuracy_min": 0,
                "pass_count_min": 3,
                "on_fail_action": "none",
            }
        ),
        encoding="utf-8",
    )
    loaded = SliceMetricsPrefsStore(path).load()
    assert loaded["condition_on"] is True
    assert loaded["speed_min"] == 0
    assert loaded["pass_count_min"] == 3


def test_prefs_legacy_off_save_not_revived_by_panel_on_fail(tmp_path):
    path = tmp_path / "prefs.json"
    # 旧 save 路关达标清零落盘、on_fail 存面板原值 retype
    path.write_text(
        json.dumps(
            {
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


def test_bridge_restored_settings_all_zero_pass_three_condition_on():
    bridge = Bridge(MagicMock(), MagicMock(), MagicMock())
    bridge._pending_restored_progress = {
        "slice_size": 100,
        "metrics": {
            "key_stroke_min": 0,
            "speed_min": 0,
            "accuracy_min": 0,
            "pass_count_min": 3,
            "on_fail_action": "none",
        },
    }
    settings = json.loads(bridge.getRestoredSliceSettings())
    assert settings["condition_on"] is True
    assert settings["pass_count_min"] == 3
    assert settings["speed_min"] == 0


def test_qml_criteria_paths_use_pick_defined_not_or_fallback():
    dispatcher = (ROOT / "src/qml/hub/HubLoadDispatcher.qml").read_text(
        encoding="utf-8"
    )
    launch = (ROOT / "src/qml/hub/HubLaunchHandler.qml").read_text(encoding="utf-8")
    page = (ROOT / "src/qml/pages/TextLoadHubPage.qml").read_text(encoding="utf-8")
    for code in (dispatcher, launch):
        assert 'import "../helpers/SliceCriteria.js" as SliceCriteria' in code
    for swallowed in (
        "prefs.speed_min ||",
        "prefs.accuracy_min ||",
        "s.key_stroke_min ||",
        "s.speed_min ||",
        "s.accuracy_min ||",
        "s.pass_count_min ||",
        "s.speed_decrease ||",
    ):
        assert swallowed not in dispatcher
        assert swallowed not in launch
    # save 路保留值 + 开关，set 路关达标清零
    assert "conditionOn: criteriaOn" in launch
    assert "keyStrokeMin: criteriaOn ? values.keyStrokeMin : 0" in launch
    # 物化路径走 set 生效值，不直取面板
    assert "keyStrokeMin: criteria.set.keyStrokeMin" in launch
    assert "onFailAction: criteria.set.onFailAction" in launch
    # 页面回读开关、保存带开关
    assert "hubRightPanel.conditionChecked = prefs.conditionOn" in page
    assert "saveCriteria.conditionOn" in page
