"""ADR-699: 分片进度条目信封值域收口。

承接 ADR-698 已知局限：进度条目其余字段（text_title/
last_accessed/current_slice/total_slices/slice_size/
advance_mode/shuffle_seed 及 metrics 形状）此前各消费面
直用——字符串片号在本地长文/练单器恢复比较抛 TypeError、
非 dict metrics 在信息/设置面 .get 抛 AttributeError、
非字符串标题让标题回退扫描 startswith 抛错、字符串/负数/
巨数 shuffle_seed 在大文本 Feistel 路径抛 AttributeError/
OverflowError，毒化值还随保存写回永久驻留。信封清洗单点
sanitize_progress_entry 统一收口，合法条目逐字不变。
"""

from __future__ import annotations

import hashlib
import json
import math

from src.backend.application.usecases.slice_progress_usecase import (
    SliceProgressUseCase,
)
from src.backend.integration.text_slice_progress_store import (
    TextSliceProgressStore,
)
from src.backend.utils.slice_snapshot import (
    sanitize_advance_mode,
    sanitize_progress_entry,
    sanitize_shuffle_seed,
)


def _legit_entry() -> dict:
    return {
        "text_title": "长文",
        "text_preview": "预览",
        "last_accessed": "2026-12-11T18:00:00",
        "total_slices": 5,
        "current_slice": 3,
        "slice_size": 100,
        "slice_pass_counts": [1, 0, 0, 0, 0],
        "slice_stats": [None, None],
        "metrics": {"speed_min": 60, "on_fail_action": "retype"},
        "slice_metrics": [{"speed_min": 60}],
        "advance_mode": "random",
        "shuffle_seed": 42,
    }


def test_legit_entry_round_trips_unchanged() -> None:
    entry = _legit_entry()
    clean = sanitize_progress_entry(entry)
    assert clean == entry
    assert list(clean) == list(entry)


def test_poisoned_envelope_becomes_safe_shape() -> None:
    clean = sanitize_progress_entry(
        {
            "text_title": 123,
            "text_preview": ["x"],
            "last_accessed": 20261211,
            "total_slices": float("nan"),
            "current_slice": "3",
            "slice_size": -100,
            "slice_pass_counts": 5,
            "slice_stats": "junk",
            "metrics": ["not", "dict"],
            "slice_metrics": {"speed_min": 60},
            "advance_mode": "evil",
            "shuffle_seed": "42",
            "future_blob": {"nested": [1, 2, 3]},
        }
    )
    assert clean is not None
    assert clean["text_title"] == ""
    assert clean["text_preview"] == ""
    assert clean["last_accessed"] == ""
    assert clean["total_slices"] == 0
    assert clean["current_slice"] == 3  # 数字字符串恢复（同 ADR-698 口径）
    assert clean["slice_size"] == 0
    assert clean["slice_pass_counts"] == []
    assert clean["slice_stats"] == []
    assert clean["metrics"] == {}
    assert clean["slice_metrics"] == []
    # advance_mode 非法省略键：消费者回退语义保留，不冒充顺序推进
    assert "advance_mode" not in clean
    assert clean["shuffle_seed"] is None
    assert "future_blob" not in clean
    assert all(math.isfinite(v) for v in clean.values() if isinstance(v, float))


def test_non_dict_entry_is_absent() -> None:
    assert sanitize_progress_entry("junk") is None
    assert sanitize_progress_entry(None) is None
    assert sanitize_progress_entry([1, 2]) is None


def test_shuffle_seed_only_generated_domain() -> None:
    assert sanitize_shuffle_seed(0) == 0
    assert sanitize_shuffle_seed(2**31 - 1) == 2**31 - 1
    for poison in (-1, 2**31, "42", 1.5, True, None, float("nan"), [42]):
        assert sanitize_shuffle_seed(poison) is None


def test_advance_mode_only_enum() -> None:
    assert sanitize_advance_mode("sequential") == "sequential"
    assert sanitize_advance_mode("random") == "random"
    for poison in ("evil", "", None, 1, ["random"]):
        assert sanitize_advance_mode(poison) is None


def test_metrics_partial_semantics_preserved() -> None:
    """metrics 只留合法已知键：缺键不补全，消费者回退不被覆盖。"""
    clean = sanitize_progress_entry(
        {
            "metrics": {
                "speed_min": "fast",
                "accuracy_min": 95,
                "pass_count_min": 0,
                "on_fail_action": "retry",
                "auto_decrease_enabled": "false",
                "unknown_key": 1,
            },
            "slice_metrics": ["junk", {"speed_min": 130}],
        }
    )
    assert clean is not None
    assert clean["metrics"] == {"accuracy_min": 95, "pass_count_min": 1}
    assert clean["slice_metrics"] == [{}, {"speed_min": 130}]


class _FakeStore:
    def __init__(self, data: dict) -> None:
        self.data = data

    def load(self) -> dict:
        return dict(self.data)

    def save_progress(self, text: str, title: str, progress: dict) -> bool:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.data[key] = {"text_title": title, **progress}
        return True

    def get_progress(self, text: str) -> dict | None:
        entry = self.data.get(hashlib.sha256(text.encode("utf-8")).hexdigest())
        return entry if isinstance(entry, dict) else None

    def delete_by_hash_key(self, hash_key: str) -> bool:
        self.data.pop(hash_key, None)
        return True


def test_find_cleans_hash_hit_and_title_scan() -> None:
    key = "__local_article__:a1"
    hash_key = hashlib.sha256(key.encode("utf-8")).hexdigest()
    store = _FakeStore(
        {
            hash_key: {
                "text_title": 123,
                "current_slice": "3",
                "shuffle_seed": -1,
                "advance_mode": "evil",
            },
            "other": {
                "text_title": "长文标题",
                "last_accessed": 999,
                "current_slice": 2,
            },
            "junk": "not-a-dict",
        }
    )
    uc = SliceProgressUseCase(store)
    entry, found_key = uc.find(key)
    assert found_key == hash_key
    assert entry is not None
    assert entry["text_title"] == ""
    assert entry["current_slice"] == 3
    assert entry["shuffle_seed"] is None
    assert "advance_mode" not in entry
    # 标题回退扫描：非字符串标题/时间不再抛错，毒化条目跳过
    scanned, scanned_key = uc.find("old-key", "长文")
    assert scanned_key == "other"
    assert scanned is not None and scanned["current_slice"] == 2
    assert uc.get_progress(key) == entry


def test_store_save_and_get_clean_poison(tmp_path) -> None:
    store = TextSliceProgressStore(tmp_path / "progress.json")
    store.save_progress(
        "key-1",
        "标题",
        {
            "current_slice": "3",
            "total_slices": float("inf"),
            "advance_mode": "evil",
            "shuffle_seed": "42",
            "metrics": "junk",
        },
    )
    entry = store.get_progress("key-1")
    assert entry is not None
    assert entry["text_title"] == "标题"
    assert entry["current_slice"] == 3
    assert entry["total_slices"] == 0
    assert entry["advance_mode"] == "sequential"  # 落盘形状恒有枚举值
    assert entry["shuffle_seed"] is None
    assert entry["metrics"] == {}
    # 落盘文件本身已清洗，下次保存不写回毒化值
    raw = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    (saved,) = raw.values()
    assert saved["shuffle_seed"] is None
    assert saved["advance_mode"] == "sequential"
