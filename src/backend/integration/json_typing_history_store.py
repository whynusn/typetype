"""JSON 文件实现的打字历史记录存储。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..ports.typing_history_store import TypingHistoryStore
from ..utils.atomic_write import atomic_write_text
from ..utils.file_read import FileTooLargeError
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

    def load(self) -> dict[str, Any]:
        if not self._path.exists():
            return self._empty()
        try:
            with self._path.open(encoding="utf-8") as f:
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
        return {
            "version": self._safe_int(data.get("version"), self.CURRENT_VERSION),
            "records": records,
        }

    def save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.CURRENT_VERSION,
            "records": data.get("records", []),
        }
        atomic_write_text(self._path, json.dumps(payload, ensure_ascii=False, indent=2))

    def _empty(self) -> dict[str, Any]:
        return {"version": self.CURRENT_VERSION, "records": []}

    @staticmethod
    def _safe_int(value: Any, default: int) -> int:
        return max(finite_int(value or 0, default), 0)
