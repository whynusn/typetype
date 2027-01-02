"""JSON 文件实现的分片指标偏好存储。

持久化用户最后一次使用的分片指标设置，
使每次载文时自动继承上次的指标配置。

落盘失败降级（ADR-683）：保存抛 OSError 时暂存待落盘偏好、返回
False 不抛穿调用方；读路径含暂存，下次保存 / flush_pending 重试。
"""

import copy
import json
from pathlib import Path
from typing import Any

from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import merge_changed, sidecar_lock
from ..utils.file_read import FileTooLargeError, open_regular_file
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_load
from ..utils.slice_snapshot import sanitize_slice_metrics_prefs


class SliceMetricsPrefsStore:
    """持久化用户最后一次使用的分片指标设置。"""

    _DEFAULTS = {
        # ADR-696：达标开关显式落盘（默认关，与面板一致）
        "condition_on": False,
        "key_stroke_min": 6.0,
        "speed_min": 100,
        "accuracy_min": 95,
        "pass_count_min": 1,
        "on_fail_action": "retype",
        "auto_decrease_enabled": False,
        "key_stroke_decrease": 0.0,
        "speed_decrease": 0,
        "accuracy_decrease": 0,
    }

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._baseline: dict[str, Any] | None = None  # ADR-679
        self._pending: dict[str, Any] | None = None  # ADR-683 待落盘暂存

    def load(self) -> dict[str, Any]:
        if self._pending is not None:
            # ADR-683：读含暂存（缺键补默认同 _load_raw 口径）；
            # baseline 保持落盘前快照，重试三方合并才不会把
            # 暂存改动误判为「没改过」
            return sanitize_slice_metrics_prefs(
                copy.deepcopy(self._pending), self._DEFAULTS
            )
        prefs = self._load_raw()
        self._baseline = copy.deepcopy(prefs)
        return prefs

    def _load_raw(self) -> dict[str, Any]:
        """加载上次保存的指标偏好。

        Returns:
            包含指标设置的字典。文件不存在或解析失败时返回默认值。
        """
        if not self._path.exists():
            return dict(self._DEFAULTS)
        try:
            with open_regular_file(self._path, encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (json.JSONDecodeError, FileTooLargeError):
            quarantine_corrupt_file(self._path)  # ADR-673
            return dict(self._DEFAULTS)
        except OSError:
            return dict(self._DEFAULTS)

        if not isinstance(data, dict):
            quarantine_corrupt_file(self._path)
            return dict(self._DEFAULTS)

        # ADR-701：读回清洗单点（合并默认值 + 值域 + 旧文件
        # condition_on 推断，见 slice_snapshot）
        return sanitize_slice_metrics_prefs(data, self._DEFAULTS)

    def save(self, prefs: dict[str, Any]) -> bool:
        """保存指标偏好到 JSON 文件，落盘失败暂存待重试（ADR-683）。

        Args:
            prefs: 包含指标设置的字典。

        Returns:
            True 已落盘；False 落盘失败已暂存，下次保存 /
            flush_pending 重试。
        """
        # ADR-701：写入口同口径清洗，毒化入参不落盘/不暂存驻留
        prefs = sanitize_slice_metrics_prefs(prefs, self._DEFAULTS)
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with sidecar_lock(self._path) as resolved:
                merged: dict[str, Any] = prefs
                if self._baseline is not None and resolved.exists():
                    # ADR-679：逐字段三方合并，他方改的字段不被覆盖；
                    # baseline 是含默认值的加载结果，磁盘缺键由本实例补齐
                    existing = self._load_raw()
                    # 磁盘损坏被隔离后 _load_raw 回默认值：baseline 非
                    # 默认而 existing 恰为默认时整份写本实例，不误合并
                    if existing != self._DEFAULTS or self._baseline == self._DEFAULTS:
                        result = merge_changed(existing, self._baseline, prefs)
                        assert isinstance(result, dict)
                        merged = result
                atomic_write_text(
                    resolved,
                    json.dumps(merged, ensure_ascii=False, indent=2),
                    mode=0o600,
                )
        except OSError:
            # ADR-683：暂存待重试，baseline 不推进（见 load）
            self._pending = copy.deepcopy(prefs)
            return False
        self._baseline = copy.deepcopy(prefs)
        self._pending = None
        return True

    def flush_pending(self) -> bool:
        """重试暂存落盘（ADR-683）；无暂存视为已落盘。"""
        if self._pending is None:
            return True
        return self.save(copy.deepcopy(self._pending))
