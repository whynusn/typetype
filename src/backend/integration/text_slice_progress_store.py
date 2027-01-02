"""JSON 文件实现的文本分片进度存储。

以文本内容 SHA-256 hash 为 key，持久化每篇文本的分片进度，
包括：总分段数、当前分段、达标次数、成绩快照、指标设置等。

落盘失败降级（ADR-683）：保存抛 OSError 时暂存待落盘进度、返回
False 不抛穿调用方；读路径含暂存，下次保存 / flush_pending 重试。
"""

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import merge_changed, sidecar_lock
from ..utils.file_read import FileTooLargeError, open_regular_file
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load
from ..utils.slice_snapshot import sanitize_progress_entry


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class TextSliceProgressStore:
    """以文本 hash 为 key 持久化分片进度。"""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._baseline: dict[str, Any] | None = None  # ADR-679
        self._pending: dict[str, Any] | None = None  # ADR-683 待落盘暂存

    def load(self) -> dict[str, Any]:
        if self._pending is not None:
            # ADR-683：读含暂存（save_progress 的读-改-写在暂存上
            # 累积）；baseline 保持落盘前快照，重试三方合并才
            # 不会把暂存改动误判为「没改过」
            return copy.deepcopy(self._pending)
        data = self._load_raw()
        self._baseline = copy.deepcopy(data)
        return data

    def _load_raw(self) -> dict[str, Any]:
        if not self._path.exists():
            return {}
        try:
            with open_regular_file(self._path, encoding="utf-8") as f:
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

    def save(self, data: dict[str, Any]) -> bool:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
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
                    resolved,
                    json.dumps(merged, ensure_ascii=False, indent=2),
                    mode=0o600,
                )
        except OSError:
            # ADR-683：暂存待重试，baseline 不推进（见 load）
            self._pending = copy.deepcopy(data)
            return False
        self._baseline = copy.deepcopy(data)
        self._pending = None
        return True

    def flush_pending(self) -> bool:
        """重试暂存落盘（ADR-683）；无暂存视为已落盘。"""
        if self._pending is None:
            return True
        return self.save(copy.deepcopy(self._pending))

    def get_progress(self, text: str) -> dict[str, Any] | None:
        # ADR-699：出存储即信封清洗（与 UseCase.find 同口径）
        return sanitize_progress_entry(self.load().get(_text_hash(text)))

    def delete_by_hash_key(self, hash_key: str) -> bool:
        """直接按 JSON 中的 hash key 删除（不经二次 hash）。"""
        data = self.load()
        if hash_key in data:
            del data[hash_key]
            return self.save(data)
        # 无此条目但有暂存时借机重试落盘（ADR-683）
        return self.flush_pending()

    def save_progress(self, text: str, title: str, progress: dict[str, Any]) -> bool:
        # ADR-699：落盘前信封清洗，毒化字段不写回文件永久驻留；
        # 合法条目形状与清洗前逐字一致
        progress = sanitize_progress_entry({**progress, "text_title": title}) or {}
        data = self.load()
        data[_text_hash(text)] = {
            "text_title": progress["text_title"],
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
        return self.save(data)
