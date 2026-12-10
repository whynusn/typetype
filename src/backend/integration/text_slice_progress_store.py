"""JSON 文件实现的文本分片进度存储。

以文本内容 SHA-256 hash 为 key，持久化每篇文本的分片进度，
包括：总分段数、当前分段、达标次数、成绩快照、指标设置等。
"""

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import merge_changed, sidecar_lock
from ..utils.file_read import FileTooLargeError
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class TextSliceProgressStore:
    """以文本 hash 为 key 持久化分片进度。"""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._baseline: dict[str, Any] | None = None  # ADR-679

    def load(self) -> dict[str, Any]:
        data = self._load_raw()
        self._baseline = copy.deepcopy(data)
        return data

    def _load_raw(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        try:
            with self._path.open(encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (json.JSONDecodeError, FileTooLargeError):
            quarantine_corrupt_file(self._path)  # ADR-673
            return {}
        except OSError:
            return {}
        if not isinstance(data, dict):
            quarantine_corrupt_file(self._path)
            return {}
        return data

    def save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sidecar_lock(self._path) as resolved:
            merged: dict[str, Any] = data
            if self._baseline is not None and resolved.exists():
                # ADR-679：逐 hash 三方合并，他方文本的进度保留、
                # 本实例删除（delete_by_hash_key）不复活
                existing = self._load_raw()
                if existing or not self._baseline:
                    result = merge_changed(existing, self._baseline, data)
                    assert isinstance(result, dict)
                    merged = result
            atomic_write_text(
                resolved, json.dumps(merged, ensure_ascii=False, indent=2)
            )
            self._baseline = copy.deepcopy(data)

    def get_progress(self, text: str) -> dict[str, Any] | None:
        entry = self.load().get(_text_hash(text))
        return entry if isinstance(entry, dict) else None

    def delete_by_hash_key(self, hash_key: str) -> None:
        """直接按 JSON 中的 hash key 删除（不经二次 hash）。"""
        data = self.load()
        if hash_key in data:
            del data[hash_key]
            self.save(data)

    def save_progress(self, text: str, title: str, progress: dict[str, Any]) -> None:
        data = self.load()
        data[_text_hash(text)] = {
            "text_title": title,
            "text_preview": text[:80],
            "last_accessed": progress.get("last_accessed", ""),
            "total_slices": progress.get("total_slices", 0),
            "current_slice": progress.get("current_slice", 0),
            "slice_size": progress.get("slice_size", 0),
            "slice_pass_counts": progress.get("slice_pass_counts", []),
            "slice_stats": progress.get("slice_stats", []),
            "metrics": progress.get("metrics", {}),
            "slice_metrics": progress.get("slice_metrics", []),
            "advance_mode": progress.get("advance_mode", "sequential"),
            "shuffle_seed": progress.get("shuffle_seed"),
        }
        self.save(data)
