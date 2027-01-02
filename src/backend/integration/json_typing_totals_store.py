import copy
import json
from pathlib import Path
from typing import Any

from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import sidecar_lock
from ..utils.file_read import FileTooLargeError, open_regular_file
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load
from ..utils.safe_numbers import MAX_SAFE_COUNT, clamp_count


class JsonTypingTotalsStore:
    """JSON 文件实现的打字字数汇总存储。"""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._baseline: dict[str, Any] | None = None  # ADR-679

    def load(self) -> dict[str, Any]:
        data = self._load_raw()
        self._baseline = copy.deepcopy(data)
        return data

    def _load_raw(self) -> dict[str, Any]:
        if not self._path.exists():
            return {"total_chars": 0, "daily": {}}
        try:
            with open_regular_file(self._path, encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (json.JSONDecodeError, FileTooLargeError):
            quarantine_corrupt_file(self._path)  # ADR-673
            return {"total_chars": 0, "daily": {}}
        except OSError:
            return {"total_chars": 0, "daily": {}}
        if not isinstance(data, dict):
            quarantine_corrupt_file(self._path)
            return {"total_chars": 0, "daily": {}}
        return data

    def save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with sidecar_lock(self._path) as resolved:
            merged = data
            if self._baseline is not None and resolved.exists():
                existing = self._load_raw()
                if existing or not self._baseline:
                    merged = _merge_totals(existing, self._baseline, data)
            atomic_write_text(
                resolved, json.dumps(merged, ensure_ascii=False, indent=2), mode=0o600
            )
            self._baseline = copy.deepcopy(data)


def _count(value: Any) -> int:
    # ADR-681：合并口径与 gateway 值域一致，毒化大数不经合并复活。
    return clamp_count(value)


def _merge_totals(
    existing: dict[str, Any], baseline: dict[str, Any], new: dict[str, Any]
) -> dict[str, Any]:
    """增量三方合并（ADR-679）：计数按本实例增量叠加到磁盘现值。

    整值覆盖会让陈旧快照回退他方已落盘字数（探针 110→105）；
    delta 口径下两进程各记一笔都保留。非计数字段走三方口径：
    本实例改过才覆盖，未改沿用磁盘现值。
    """
    merged = dict(existing)
    for key, value in new.items():
        if key not in ("total_chars", "daily") and value != baseline.get(key):
            merged[key] = value
    merged["total_chars"] = min(
        max(
            _count(existing.get("total_chars"))
            + _count(new.get("total_chars"))
            - _count(baseline.get("total_chars")),
            0,
        ),
        MAX_SAFE_COUNT,
    )
    existing_daily = existing.get("daily")
    baseline_daily = baseline.get("daily")
    new_daily = new.get("daily")
    daily: dict[str, int] = {}
    keys = set()
    for source in (existing_daily, baseline_daily, new_daily):
        if isinstance(source, dict):
            keys.update(str(k) for k in source)
    for key in keys:
        value = (
            (_count(existing_daily.get(key)) if isinstance(existing_daily, dict) else 0)
            + (_count(new_daily.get(key)) if isinstance(new_daily, dict) else 0)
            - (
                _count(baseline_daily.get(key))
                if isinstance(baseline_daily, dict)
                else 0
            )
        )
        if value > 0:
            daily[key] = min(value, MAX_SAFE_COUNT)
    merged["daily"] = daily
    return merged
