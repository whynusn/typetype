"""JSON 文件实现的打字历史记录存储。"""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path
from typing import Any

from ..ports.typing_history_store import TypingHistoryStore
from ..utils.atomic_write import atomic_write_text
from ..utils.logger import log_error
from ..utils.file_lock import sidecar_lock
from ..utils.file_read import FileTooLargeError, open_regular_file
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load
from ..utils.safe_numbers import finite_int


class JsonTypingHistoryStore(TypingHistoryStore):
    """历史记录 JSON 文件存储。

    数据结构：
    {
        "version": 1,
        "records": [ { ... }, ... ]
    }
    """

    CURRENT_VERSION = 1

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        # ADR-679：加载/上次保存快照，save 时与磁盘现值三方合并
        self._baseline: list[Any] | None = None
        # ADR-750：磁盘 version 高于本版时只读——记录可看，save
        # 拒绝，绝不把新版历史降版本号覆盖（新字段语义本版不懂）。
        self._future_version: int | None = None

    @classmethod
    def _future_of(cls, data: Any) -> int | None:
        if not isinstance(data, dict):
            return None
        version = data.get("version")
        if type(version) is int and version > cls.CURRENT_VERSION:
            return version
        return None

    def load(self) -> dict[str, Any]:
        data = self._load_raw()
        self._baseline = copy.deepcopy(data["records"])
        return data

    def _load_raw(self) -> dict[str, Any]:
        if not self._path.exists():
            return self._empty()
        try:
            with open_regular_file(self._path, encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (json.JSONDecodeError, FileTooLargeError):
            # ADR-673：损坏先隔离再回空，下一次 save 不再销毁原文件
            quarantine_corrupt_file(self._path)
            return self._empty()
        except OSError:
            return self._empty()
        if not isinstance(data, dict):
            quarantine_corrupt_file(self._path)
            return self._empty()
        records = data.get("records")
        if not isinstance(records, list):
            quarantine_corrupt_file(self._path)
            return self._empty()
        self._future_version = self._future_of(data)
        return {
            "version": self._safe_int(data.get("version"), self.CURRENT_VERSION),
            "records": records,
        }

    def save(self, data: dict[str, Any]) -> None:
        records = data.get("records", [])
        if not isinstance(records, list):
            records = []
        self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with sidecar_lock(self._path) as resolved:
            # ADR-750：未 load 直接 save、或运行期文件被换成未来版，
            # 都先查磁盘 version——未来版拒绝覆盖，文件逐字不动。
            if self._future_version is None and resolved.exists():
                try:
                    with open_regular_file(resolved, encoding="utf-8") as f:
                        self._future_version = self._future_of(bounded_json_load(f))
                except (json.JSONDecodeError, FileTooLargeError, OSError):
                    pass  # 损坏/不可读维持既有隔离/覆盖口径
            if self._future_version is not None:
                log_error(
                    "[TypingHistory] 历史 version="
                    f"{self._future_version} 高于本版 {self.CURRENT_VERSION}，"
                    f"拒绝降级覆盖: {self._path}"
                )
                return
            merged = records
            if self._baseline is not None and resolved.exists():
                # ADR-679：记录级三方合并——本实例新增的记录保留、
                # 删掉的记录移除、他方期间新增的记录不被快照覆盖。
                # 无 baseline（未 load 直接 save）保持整份覆盖旧口径；
                # 磁盘损坏/不可读时 _load_raw 隔离后回空，此时整份
                # 写本实例数据，不让合并把未改记录一并丢掉。
                existing = self._load_raw()["records"]
                if existing or not self._baseline:
                    merged = _merge_records(existing, self._baseline, records)
            payload = {"version": self.CURRENT_VERSION, "records": merged}
            atomic_write_text(
                resolved, json.dumps(payload, ensure_ascii=False, indent=2), mode=0o600
            )
            self._baseline = copy.deepcopy(records)

    def _empty(self) -> dict[str, Any]:
        return {"version": self.CURRENT_VERSION, "records": []}

    @staticmethod
    def _safe_int(value: Any, default: int) -> int:
        return max(finite_int(value or 0, default), 0)


def _record_key(record: Any) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True, default=str)


def _merge_records(
    existing: list[Any], baseline: list[Any], new: list[Any]
) -> list[Any]:
    """记录级三方合并（ADR-679），多重集算术保重复记录。

    目标多重集 = new + existing - baseline：本实例新增与他方
    新增都保留，任一方删除（相对 baseline 缺失）都生效——只
    做并集会让陈旧快照复活他方已删记录。顺序：本实例顺序
    优先，他方新增按其磁盘顺序附后。
    """
    target = (
        Counter(_record_key(r) for r in new)
        + Counter(_record_key(r) for r in existing)
        - Counter(_record_key(r) for r in baseline)
    )
    kept: Counter[str] = Counter()
    result: list[Any] = []
    for record in [*new, *existing]:
        key = _record_key(record)
        if kept[key] < target.get(key, 0):
            kept[key] += 1
            result.append(record)
    return result
