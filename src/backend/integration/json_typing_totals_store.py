import json
from pathlib import Path
from typing import Any

from ..utils.atomic_write import atomic_write_text
from ..utils.safe_json import bounded_json_load


class JsonTypingTotalsStore:
    """JSON 文件实现的打字字数汇总存储。"""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {"total_chars": 0, "daily": {}}
        try:
            with self._path.open(encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (OSError, json.JSONDecodeError):
            return {"total_chars": 0, "daily": {}}
        return data if isinstance(data, dict) else {"total_chars": 0, "daily": {}}

    def save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(self._path, json.dumps(data, ensure_ascii=False, indent=2))
