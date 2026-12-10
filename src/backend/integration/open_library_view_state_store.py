"""开源文库视图状态（组展开/收起）的 JSON 持久化。

只记录用户**显式**切换过的组（authority → bool）；没记录的组走智能默认
（见 OpenLibraryListModel.default_expanded）。文件损坏或不存在时视为空。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..utils.atomic_write import atomic_write_text
from ..utils.file_read import FileTooLargeError
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load

_MAX_KEYS = 500  # 防止长期使用后无界增长（删掉的源不会自动清理）


class OpenLibraryViewStateStore:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def load_expanded(self) -> dict[str, bool]:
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
        raw = data.get("expanded")
        if not isinstance(raw, dict):
            return {}
        return {
            k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, bool)
        }

    def save_expanded(self, expanded: dict[str, bool]) -> None:
        items = list(expanded.items())[-_MAX_KEYS:]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(
            self._path,
            json.dumps({"expanded": dict(items)}, ensure_ascii=False, indent=2),
        )
