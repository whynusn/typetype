"""分片进度编排用例（Phase 3a，方案 B）。

原先散落在 Bridge 的进度序列化/恢复/存储编排收敛于此：
- 进度 key 解析（4 分支，collect 与 update-current 两处曾重复实现）
- collect 时的进度 dict 组装（下一片索引、advance_mode、shuffle_seed）
- 存储查找语义（hash 直查 + 标题前缀回退扫描，兼容旧格式 key）
- 存/取/删的薄转发

Bridge 只负责收集调用方输入（adapter 快照、coordinator 后端信息、
自身 shuffle_seed）并转发，QML Slot 保持不变。UseCase 为纯 Python，
不依赖 Qt，可直接单测。
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any

from ...ports.slice_progress_store import SliceProgressStore
from ...utils.logger import log_info, log_warning
from ...utils.slice_snapshot import (
    sanitize_advance_mode,
    sanitize_progress_entry,
    sanitize_shuffle_seed,
)


def compute_progress_key(key_type: str, identifier: str) -> str:
    """统一的进度 key 生成。key_type: "local_article" / "trainer" /
    "custom_text" / "ott"。原 bridge._compute_progress_key 原样迁移。"""
    if key_type == "local_article":
        return f"__local_article__:{identifier}"
    if key_type == "trainer":
        return f"__trainer__:{identifier}"
    if key_type == "ott":
        return f"ott:{identifier}"
    return (
        f"__custom_text__:{hashlib.sha256(identifier.encode('utf-8')).hexdigest()[:16]}"
    )


class SliceProgressUseCase:
    """分片进度存储编排：key 解析 + 组装 + 查找 + 存取删。"""

    def __init__(self, store: SliceProgressStore):
        self._store = store

    def resolve_key(
        self,
        *,
        backend: str | None,
        article_id: str | None,
        trainer_id: str | None,
        key_override: str | None,
        raw_text: str,
    ) -> str:
        """解析进度 key（原 collect / update-current 两处重复分支合一）。

        source-based 路径（本地文库、练单器）始终使用后端标识作为进度 key，
        不受全文乱序影响；其余走 custom_text（乱序前原文 hash）。
        """
        if key_override:
            return key_override
        if backend == "local_article":
            return compute_progress_key("local_article", article_id or "")
        if backend == "trainer":
            return compute_progress_key("trainer", trainer_id or "")
        return compute_progress_key("custom_text", raw_text)

    def collect(
        self,
        snapshot: dict[str, Any],
        *,
        key: str,
        title: str,
        advance_mode: str,
        shuffle_seed: int | None,
    ) -> bool:
        """保存一次分片完成进度。保存下一片索引（用户正在打的片），
        而非刚完成的片；slice_total 为 0 时保留原索引。"""
        slice_total = snapshot["slice_total"]
        next_slice = (
            (snapshot["slice_index"] % slice_total) + 1
            if slice_total > 0
            else snapshot["slice_index"]
        )
        progress = {
            "last_accessed": datetime.now().isoformat(),
            "total_slices": snapshot["slice_total"],
            "current_slice": next_slice,
            "slice_size": snapshot["slice_size"],
            "slice_pass_counts": snapshot["slice_pass_counts"],
            "slice_stats": snapshot["slice_stats"],
            "metrics": snapshot["metrics"],
            # ADR-699：落盘前信封字段同口径净化，毒化 pending
            # 参数（advance_mode/shuffle_seed）不写回文件驻留
            "advance_mode": sanitize_advance_mode(advance_mode) or "sequential",
            "slice_metrics": snapshot["slice_metrics"],
            "shuffle_seed": sanitize_shuffle_seed(shuffle_seed),
        }
        log_info(f"[SliceProgressUseCase] saving key={key[:40]}... title={title}")
        return self._saved(self._store.save_progress(key, title, progress))

    def update_current_slice(self, key: str, current_slice: int) -> bool:
        """片切换后，把已保存进度的 current_slice 更新为当前正在打的片。"""
        entry, _ = self.find(key)
        if entry:
            entry["current_slice"] = current_slice
            return self._saved(
                self._store.save_progress(key, entry.get("text_title", ""), entry)
            )
        return self.flush_pending()

    @staticmethod
    def _saved(result: bool) -> bool:
        # ADR-683：落盘失败已暂存待重试，记 warning 不抛穿槽函数
        if result is False:
            log_warning("分片进度暂未落盘，将在下次保存时重试")
            return False
        return True

    def flush_pending(self) -> bool:
        """重试暂存的待落盘进度（ADR-683，退出前调用）。"""
        flush = getattr(self._store, "flush_pending", None)
        return True if flush is None else flush() is not False

    def find(
        self, progress_key: str, title: str = ""
    ) -> tuple[dict[str, Any] | None, str]:
        """查找进度条目，返回 (entry, hash_key)。

        hash_key 是 JSON 文件中的 SHA-256 hex key，可直接用于
        delete_by_hash_key。优先按 progress_key 直接查找，找不到时按标题
        前缀回退扫描（兼容旧格式 key），多条匹配时取 last_accessed 最新。
        """
        data = self._store.load()
        hash_key = hashlib.sha256(progress_key.encode("utf-8")).hexdigest()
        # ADR-699：条目出存储即经信封清洗，消费者（bridge
        # 信息/设置/恢复/seed 复现）不再各自防毒化字段；
        # 标题扫描同样先清洗，text_title/last_accessed 非
        # 字符串不再在 startswith/比较处抛错。
        entry = sanitize_progress_entry(data.get(hash_key))
        if entry is not None:
            log_info(
                f"[SliceProgressUseCase] hash HIT: key={progress_key[:40]} "
                f"title={entry.get('text_title')} seed={entry.get('shuffle_seed')}"
            )
            return entry, hash_key
        if title:
            best: dict[str, Any] | None = None
            best_key = ""
            for key, raw_item in data.items():
                item = sanitize_progress_entry(raw_item)
                if item is None:
                    continue
                if not item["text_title"].startswith(title):
                    continue
                if best is None or item["last_accessed"] > best["last_accessed"]:
                    best = item
                    best_key = key
            if best is not None:
                log_info(
                    f"[SliceProgressUseCase] title SCAN: key={progress_key[:40]} "
                    f"found={best.get('text_title')} seed={best.get('shuffle_seed')} "
                    f"last_accessed={best.get('last_accessed')}"
                )
                return best, best_key
        log_info(f"[SliceProgressUseCase] MISS: key={progress_key[:40]} title={title}")
        return None, ""

    def delete_by_hash_key(self, hash_key: str) -> bool:
        return self._saved(self._store.delete_by_hash_key(hash_key))

    def get_progress(self, text: str) -> dict[str, Any] | None:
        return sanitize_progress_entry(self._store.get_progress(text))

    def save_progress(self, text: str, title: str, progress: dict[str, Any]) -> bool:
        clean = sanitize_progress_entry({**progress, "text_title": title}) or {}
        return self._saved(
            self._store.save_progress(text, clean.get("text_title", ""), clean)
        )
