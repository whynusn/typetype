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
from ..utils.file_read import FileTooLargeError, open_regular_file
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load

_MAX_KEYS = 500  # 防止长期使用后无界增长（删掉的源不会自动清理）
_MAX_KEY_CHARS = 4096  # ADR-710：authority 键长上限（与身份键同口径）


def clean_expanded_state(raw: object) -> dict[str, bool]:
    """ADR-710：展开状态清洗单点，读回与写入侧同口径。

    只留 {有界非空 str 键: bool}，条数封顶 _MAX_KEYS（保
    最后写入的，与旧 save 截尾口径一致）。旧实现读回只滤
    bool 值：十万字键、五千条幽灵组原样返回并在每次保存
    时写回驻留；写入侧更照单全收，非 bool 值/容器/超长键
    直接落盘，下次读回才被滤掉、期间 baseline 与落盘不一致。
    """
    if not isinstance(raw, dict):
        return {}
    cleaned = {
        k: v
        for k, v in raw.items()
        if isinstance(k, str) and 0 < len(k) <= _MAX_KEY_CHARS and isinstance(v, bool)
    }
    if len(cleaned) > _MAX_KEYS:
        cleaned = dict(list(cleaned.items())[-_MAX_KEYS:])
    return cleaned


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
        raw = data.get("expanded")
        if not isinstance(raw, dict):
            if "expanded" in data:
                quarantine_corrupt_file(self._path)  # ADR-710：形状非法隔离
            return {}
        return clean_expanded_state(raw)

    def save_expanded(self, expanded: dict[str, bool]) -> bool:
        expanded = clean_expanded_state(expanded)  # ADR-710：写入侧同口径
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with sidecar_lock(self._path) as resolved:
                merged = expanded
                if self._baseline is not None and resolved.exists():
                    # ADR-679：逐组三方合并，他方切换的组不被快照覆盖
                    existing = self._load_raw()
                    if existing or not self._baseline:
                        result = merge_changed(existing, self._baseline, expanded)
                        assert isinstance(result, dict)
                        merged = result
                merged = clean_expanded_state(merged)
                atomic_write_text(
                    resolved,
                    json.dumps({"expanded": merged}, ensure_ascii=False, indent=2),
                    mode=0o600,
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
