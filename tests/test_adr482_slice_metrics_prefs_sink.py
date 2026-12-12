"""ADR-482：分片指标偏好存储下沉到 Port + UseCase。

- 9 参数 → dict 组装收敛在 SliceMetricsPrefsUseCase，Bridge 只转发 Slot
- Bridge 不再直持 SliceMetricsPrefsStore（全仓 grep 级静态契约）
- main.py 装配处构造 UseCase 注入 Bridge；QML Slot 签名不变
"""

from pathlib import Path
from unittest.mock import MagicMock

from src.backend.application.usecases.slice_metrics_prefs_usecase import (
    SliceMetricsPrefsUseCase,
)
from src.backend.integration.slice_metrics_prefs_store import SliceMetricsPrefsStore
from src.backend.presentation.bridge import Bridge

REPO_ROOT = Path(__file__).resolve().parents[1]


class FakePrefsStore:
    """内存版偏好存储端口：load/save 按 Protocol 形态实现。"""

    def __init__(self) -> None:
        self.saved: dict | None = None

    def load(self) -> dict:
        return dict(self.saved) if self.saved is not None else {}

    def save(self, prefs: dict) -> None:
        self.saved = dict(prefs)


def _nine_args() -> dict:
    # ADR-696：保存组装多 condition_on 一键（缺省 False）
    return {
        "condition_on": False,
        "key_stroke_min": 6.0,
        "speed_min": 100,
        "accuracy_min": 95,
        "pass_count_min": 1,
        "on_fail_action": "retype",
        "auto_decrease_enabled": False,
        "key_stroke_decrease": 0.0,
        "speed_decrease": 0,
        "accuracy_decrease": 0,
    }


def test_usecase_save_assembles_nine_key_dict():
    store = FakePrefsStore()
    uc = SliceMetricsPrefsUseCase(store)
    uc.save_prefs(**_nine_args())
    assert store.saved == _nine_args()


def test_usecase_save_then_load_roundtrip():
    store = FakePrefsStore()
    uc = SliceMetricsPrefsUseCase(store)
    prefs = _nine_args()
    prefs["speed_min"] = 120
    # ADR-719：on_fail_action 只认枚举（retype/none/shuffle），
    # 旧 "skip" 非法值整包拒绝，改用合法枚举值。
    prefs["on_fail_action"] = "shuffle"
    uc.save_prefs(**prefs)
    assert uc.load_prefs() == prefs


def test_usecase_load_returns_store_contents_verbatim():
    store = FakePrefsStore()
    store.saved = {"speed_min": 80, "extra_future_key": True}
    uc = SliceMetricsPrefsUseCase(store)
    assert uc.load_prefs() == {"speed_min": 80, "extra_future_key": True}


def test_real_store_roundtrip_and_defaults(tmp_path: Path):
    path = tmp_path / "slice_metrics_prefs.json"
    store = SliceMetricsPrefsStore(path)
    # 缺文件 → 默认值
    assert store.load() == SliceMetricsPrefsStore._DEFAULTS
    prefs = _nine_args()
    prefs["accuracy_min"] = 90
    store.save(prefs)
    assert store.load() == prefs
    # 损坏文件 → 默认值
    path.write_text("{ not json", encoding="utf-8")
    assert store.load() == SliceMetricsPrefsStore._DEFAULTS


def _bridge_with_usecase(store: FakePrefsStore) -> Bridge:
    return Bridge(
        MagicMock(),
        MagicMock(),
        MagicMock(),
        slice_metrics_prefs_usecase=SliceMetricsPrefsUseCase(store),
    )


def test_bridge_slots_delegate_to_usecase():
    store = FakePrefsStore()
    bridge = _bridge_with_usecase(store)
    assert bridge.loadSliceMetricsPrefs() == {}
    bridge.saveSliceMetricsPrefs(
        6.0,
        100,
        95,
        1,
        "retype",
        False,
        0.0,
        0,
        0,
    )
    assert store.saved == _nine_args()
    assert bridge.loadSliceMetricsPrefs() == _nine_args()


def test_bridge_without_usecase_is_noop():
    bridge = Bridge(MagicMock(), MagicMock(), MagicMock())
    assert bridge.loadSliceMetricsPrefs() == {}
    # 无存储时保存不抛错、不写盘
    bridge.saveSliceMetricsPrefs(6.0, 100, 95, 1, "retype", False, 0.0, 0, 0)


def test_bridge_no_longer_holds_prefs_store():
    """静态契约：Bridge 不再引用 SliceMetricsPrefsStore（ADR-020 同款收口）。"""
    bridge_src = (REPO_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    assert "slice_metrics_prefs_store" not in bridge_src
    assert "integration.slice_metrics_prefs_store" not in bridge_src
    assert "SliceMetricsPrefsStore" not in bridge_src
    assert "slice_metrics_prefs_usecase" in bridge_src


def test_main_assembles_usecase_not_store():
    """静态契约：装配处构造 UseCase 注入 Bridge，不再直传存储。"""
    main_src = (REPO_ROOT / "main.py").read_text(encoding="utf-8")
    assert "SliceMetricsPrefsUseCase(slice_metrics_store)" in main_src
    assert "slice_metrics_prefs_usecase=" in main_src
    assert "slice_metrics_prefs_store=slice_metrics_store" not in main_src
