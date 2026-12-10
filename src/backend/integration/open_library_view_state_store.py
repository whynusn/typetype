"""开源文库视图状态（组展开/收起）的 JSON 持久化。

只记录用户**显式**切换过的组（authority → bool）；没记录的组走智能默认
（见 OpenLibraryListModel.default_expanded）。文件损坏或不存在时视为空。

落盘失败降级（ADR-683）：保存抛 OSError 时暂存待落盘状态、返回
False 不抛穿调用方；读路径含暂存，下次保存 / flush_pending 重试。
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import merge_changed, sidecar_lock
from ..utils.file_read import FileTooLargeError
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load

_MAX_KEYS = 500  # 防止长期使用后无界增长（删掉的源不会自动清理）


class OpenLibraryViewStateStore:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._baseline: dict[str, bool] | None = None  # ADR-679
        self._pending: dict[str, bool] | None = None  # ADR-683 待落盘暂存

    def load_expanded(self) -> dict[str, bool]:
        if self._pending is not None:
            # ADR-683：读含暂存；baseline 保持落盘前快照，
            # 重试时三方合并才不会把暂存改动误判为「没改过」
            return copy.deepcopy(self._pending)
        expanded = self._load_raw()
        self._baseline = copy.deepcopy(expanded)
        return expanded

    def _load_raw(self) -> dict[str, bool]:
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

    def save_expanded(self, expanded: dict[str, bool]) -> bool:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with sidecar_lock(self._path) as resolved:
                merged = expanded
                if self._baseline is not None and resolved.exists():
                    # ADR-679：逐组三方合并，他方切换的组不被快照覆盖
                    existing = self._load_raw()
                    if existing or not self._baseline:
                        result = merge_changed(existing, self._baseline, expanded)
                        assert isinstance(result, dict)
                        merged = result
                items = list(merged.items())[-_MAX_KEYS:]
                atomic_write_text(
                    resolved,
                    json.dumps({"expanded": dict(items)}, ensure_ascii=False, indent=2),
                )
        except OSError:
            # ADR-683：暂存待重试，baseline 不推进（见 load_expanded）
            self._pending = copy.deepcopy(expanded)
            return False
        self._baseline = copy.deepcopy(expanded)
        self._pending = None
        return True

    def flush_pending(self) -> bool:
        """重试暂存落盘（ADR-683）；无暂存视为已落盘。"""
        if self._pending is None:
            return True
        return self.save_expanded(copy.deepcopy(self._pending))
