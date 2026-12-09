"""载文协调器 — 管理来源切换、分片导航和结果处理。

从 Bridge 提取的纯逻辑层，不依赖 Qt 信号机制。
Bridge 通过回调将信号发射委托给 QML。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..utils.safe_numbers import finite_int
from ..utils.text_normalize import normalize_text

if TYPE_CHECKING:
    from .adapters.local_article_adapter import LocalArticleAdapter
    from .adapters.text_adapter import TextAdapter
    from .adapters.trainer_adapter import TrainerAdapter
    from .adapters.typing_adapter import TypingAdapter
    from .adapters.wenlai_adapter import WenlaiAdapter
    from .bridge import Bridge


@dataclass(frozen=True, slots=True)
class TextSessionRequest:
    """当前载文意图的不可变快照。

    QML 只表达来源和参数，Bridge/Coordinator 负责把它变成内部请求身份。
    ``generation`` 用于区分同一来源、同一片段的连续请求。
    """

    generation: int
    source: str
    identifier: str
    segment_index: int = 0
    segment_size: int = 0


class TextLoadCoordinator:
    """载文协调器 — 管理来源切换、分片导航和结果处理。"""

    def __init__(
        self,
        typing_adapter: TypingAdapter,
        text_adapter: TextAdapter,
        wenlai_adapter: WenlaiAdapter | None,
        local_article_adapter: LocalArticleAdapter | None,
        trainer_adapter: TrainerAdapter | None,
    ) -> None:
        self._typing = typing_adapter
        self._text_adapter = text_adapter
        self._wenlai = wenlai_adapter
        self._local_article = local_article_adapter
        self._trainer = trainer_adapter

        # 来源切换状态
        self._pending_standard_source_key: str = ""
        self._pending_wenlai_score_text: str = ""

        # 分片后端状态
        self._source_slice_backend: str | None = None
        self._source_slice_article_id: str = ""
        self._source_slice_segment_size: int = 0
        self._source_slice_trainer_id: str = ""
        self._source_slice_group_size: int = 0
        self._source_slice_title: str = ""

        # 分片参数
        self._pending_slice_params: dict = {
            "key_stroke_min": 0.0,
            "speed_min": 0,
            "accuracy_min": 0,
            "pass_count_min": 1,
            "on_fail_action": "retype",
            "advance_mode": "sequential",
            "full_shuffle": False,
            "auto_decrease_enabled": False,
            "key_stroke_decrease": 0.0,
            "speed_decrease": 0,
            "accuracy_decrease": 0,
        }

        # 随机模式已访问片段集合
        self._visited_slices: set[int] = set()

        # 载文事务身份。Adapter 自身负责 worker generation；这里负责跨来源
        # 的会话意图，避免迟到结果继续改写当前打字会话。
        self._request_generation = 0
        self._active_request: TextSessionRequest | None = None
        self._request_state = "idle"

    # ==========================================
    # 载文请求身份
    # ==========================================

    def begin_request(
        self,
        source: str,
        identifier: str = "",
        segment_index: int = 0,
        segment_size: int = 0,
    ) -> TextSessionRequest:
        """登记新的载文意图，并使所有旧意图失效。"""
        self._request_generation += 1
        request = TextSessionRequest(
            generation=self._request_generation,
            source=str(source),
            identifier=str(identifier),
            segment_index=int(segment_index),
            segment_size=int(segment_size),
        )
        self._active_request = request
        self._request_state = "active"
        return request

    def invalidate_request(self) -> None:
        """使当前载文意图失效，供切页、退出分片和来源切换使用。"""
        self._request_generation += 1
        self._active_request = None
        self._request_state = "idle"

    @property
    def active_request(self) -> TextSessionRequest | None:
        return self._active_request

    @property
    def request_state(self) -> str:
        return self._request_state

    @property
    def current_request_source(self) -> str | None:
        return self._active_request.source if self._active_request else None

    def is_current_request(
        self,
        source: str,
        identifier: str = "",
        segment_index: int | None = None,
        segment_size: int | None = None,
    ) -> bool:
        """判断结果是否仍属于当前载文意图。"""
        request = self._active_request
        if request is None or self._request_state != "active":
            return False
        if request.source != str(source) or request.identifier != str(identifier):
            return False
        if segment_index is not None and request.segment_index != int(segment_index):
            return False
        if segment_size is not None and request.segment_size != int(segment_size):
            return False
        return True

    def is_active_request(self, request: TextSessionRequest) -> bool:
        """按完整代际身份校验异步结果是否仍可写入会话。"""
        return self._request_state == "active" and self._active_request == request

    def complete_request(self) -> None:
        if self._active_request is not None:
            self._request_state = "completed"

    def fail_request(self) -> None:
        if self._active_request is not None:
            self._request_state = "failed"

    # ==========================================
    # 来源清理（幂等，无需判断当前来源）
    # ==========================================

    def clear_text_id(self, bridge: "Bridge") -> None:
        """清空 text_id（分片/乱序/自定义文本不提交成绩）。"""
        self._text_adapter.clear_active()
        bridge.setTextId(0)

    def clear_all_sources(self) -> None:
        """统一清理所有来源状态（幂等）。"""
        self._text_adapter.clear_active()
        if self._wenlai:
            self._wenlai.clear_active()
        if self._local_article:
            self._local_article.clear_active()
        if self._trainer:
            self._trainer.clear_active()

    def reset_session_for_standard_load(self, bridge: "Bridge") -> None:
        """普通载文先清掉特殊来源会话。"""
        self.invalidate_request()
        self._typing.reset_session_context()
        bridge._text_id = 0
        bridge.textIdChanged.emit()

    # ==========================================
    # 来源切换准备
    # ==========================================

    def prepare_for_wenlai_load(self, bridge: "Bridge") -> None:
        self.invalidate_request()
        if self._typing.is_slice_mode():
            bridge.exitSliceMode()
        if self._local_article:
            self._local_article.clear_active()
        if self._trainer:
            self._trainer.clear_active()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)

    def prepare_for_trainer_load(self, bridge: "Bridge") -> None:
        self.invalidate_request()
        if self._typing.is_slice_mode():
            bridge.exitSliceMode()
        if self._wenlai:
            self._wenlai.clear_active()
        if self._trainer:
            self._trainer.clear_active()
        if self._local_article and self._local_article.local_article_loading:
            self._local_article.clear_active()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        self._typing.setup_trainer_session()

    def prepare_for_local_article_load(self, bridge: "Bridge") -> None:
        self.invalidate_request()
        if self._typing.is_slice_mode():
            bridge.exitSliceMode()
        if self._wenlai:
            self._wenlai.clear_active()
        if self._local_article:
            self._local_article.clear_active()
        if self._trainer:
            self._trainer.clear_active()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)

    # ==========================================
    # 结果处理（由 adapter 信号触发）
    # ==========================================

    def on_standard_text_loaded(
        self, text: str, text_id: int, source_label: str, bridge: "Bridge"
    ) -> None:
        source_key = self._pending_standard_source_key
        if text_id > 0:
            self._typing.setup_network_session(text_id, source_key)
        elif source_key:
            self._typing.setup_local_session(source_key, None)
        # 剪贴板来源不再回写剪贴板：否则回写会覆盖原始剪贴板段号标记，
        # 重复粘贴时段号丢失。其他来源仍按原逻辑回写。
        if source_label != "剪贴板":
            sender = self._build_local_sender_content(
                source_label,
                text,
                index=text_id if text_id > 0 else 0,
            )
            if sender:
                bridge._copy_text_to_clipboard(sender)
        bridge.textLoaded.emit(self._prepare_typing_text(text), text_id, source_label)

    def on_wenlai_text_loaded(self, text: str, title: str, bridge: "Bridge") -> None:
        if self._typing.is_slice_mode():
            bridge.exitSliceMode()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        self._typing.setup_wenlai_session()
        self._typing.setTextTitle(title)
        bridge.windowTitleChanged.emit()
        pending_score_text = self._pending_wenlai_score_text
        self._pending_wenlai_score_text = ""
        sender_content = ""
        if self._wenlai and self._wenlai.current_text:
            sender_content = self._wenlai.current_text.sender_content
        if sender_content:
            clipboard_text = sender_content
            if pending_score_text:
                clipboard_text = f"{pending_score_text}\n{sender_content}"
            bridge._copy_text_to_clipboard(clipboard_text)
        bridge.wenlaiSegmentLabelChanged.emit()
        bridge.textLoaded.emit(self._prepare_typing_text(text), -1, title)

    def on_trainer_segment_loaded(self, payload: dict, bridge: "Bridge") -> None:
        title = str(payload.get("title", "") or "")
        index = finite_int(payload.get("index", 0) or 0, 0)
        total = finite_int(payload.get("total", 0) or 0, 0)
        title_label = title
        if index > 0 and total > 0:
            title_label = f"{title} {index}/{total}" if title else f"{index}/{total}"
        self._typing.setTextTitle(title_label)
        bridge.windowTitleChanged.emit()
        content = str(payload.get("content", "") or "")
        self._cache_current_content(content)
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        if index > 0 and total > 0:
            is_initial = self._source_slice_backend != "trainer"
            prev_index = self._typing.slice_index if not is_initial else 0
            self._source_slice_backend = "trainer"
            self._source_slice_trainer_id = str(
                payload.get("trainerId", self._source_slice_trainer_id)
                or self._source_slice_trainer_id
            )
            self._source_slice_group_size = finite_int(
                payload.get("groupSize", self._source_slice_group_size)
                or self._source_slice_group_size,
                self._source_slice_group_size,
            )
            p = self._pending_slice_params
            self._typing.setup_sourced_slice_mode(
                index,
                total,
                slice_size=self._source_slice_group_size,
                on_fail_action=p["on_fail_action"],
                key_stroke_min=p["key_stroke_min"],
                speed_min=p["speed_min"],
                accuracy_min=p["accuracy_min"],
                pass_count_min=p["pass_count_min"],
                reset_counts=is_initial,
                auto_decrease_enabled=p.get("auto_decrease_enabled", False),
                key_stroke_decrease=p.get("key_stroke_decrease", 0.0),
                speed_decrease=p.get("speed_decrease", 0),
                accuracy_decrease=p.get("accuracy_decrease", 0),
            )
            if not is_initial and index != prev_index:
                self._typing.reset_slice_pass_count(index)
            bridge.sliceModeChanged.emit()
        sender = self._build_local_sender_content(title, content, index, total)
        if sender:
            bridge._copy_text_to_clipboard(sender)
        bridge.trainerSegmentLoaded.emit(payload)
        bridge.textLoaded.emit(self._prepare_typing_text(content), -1, title_label)

    def on_local_article_segment_loaded(self, payload: dict, bridge: "Bridge") -> None:
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        title = str(payload.get("title", "") or "")
        index = finite_int(payload.get("index", 0) or 0, 0)
        total = finite_int(payload.get("total", 0) or 0, 0)
        title_label = title
        if index > 0 and total > 0:
            title_label = f"{title} {index}/{total}" if title else f"{index}/{total}"
        self._typing.setTextTitle(title_label)
        bridge.windowTitleChanged.emit()
        content = str(payload.get("content", "") or "")
        self._cache_current_content(content)
        if index > 0 and total > 0:
            is_initial = self._source_slice_backend != "local_article"
            prev_index = self._typing.slice_index if not is_initial else 0
            self._source_slice_backend = "local_article"
            p = self._pending_slice_params
            self._typing.setup_sourced_slice_mode(
                index,
                total,
                slice_size=self._source_slice_segment_size,
                on_fail_action=p["on_fail_action"],
                key_stroke_min=p["key_stroke_min"],
                speed_min=p["speed_min"],
                accuracy_min=p["accuracy_min"],
                pass_count_min=p["pass_count_min"],
                reset_counts=is_initial,
                auto_decrease_enabled=p.get("auto_decrease_enabled", False),
                key_stroke_decrease=p.get("key_stroke_decrease", 0.0),
                speed_decrease=p.get("speed_decrease", 0),
                accuracy_decrease=p.get("accuracy_decrease", 0),
            )
            if not is_initial and index != prev_index:
                self._typing.reset_slice_pass_count(index)
            bridge.sliceModeChanged.emit()
        sender = self._build_local_sender_content(title, content, index, total)
        if sender:
            bridge._copy_text_to_clipboard(sender)
        bridge.localArticleSegmentLoaded.emit(payload)
        bridge.textLoaded.emit(self._prepare_typing_text(content), -1, title_label)

    # ==========================================
    # 分片导航
    # ==========================================

    def load_current_slice(self, bridge: "Bridge") -> None:
        idx = self._typing.slice_index
        total = self._typing.slice_total
        if idx <= 0 or idx > total:
            return
        slice_text = self._typing.get_current_slice_text()
        self._cache_current_content(slice_text)
        self._typing.set_slice_index(idx)
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        if self._source_slice_title:
            label = f"{self._source_slice_title} {idx}/{total}"
        else:
            label = f"载文 {idx}/{total}"
        self._typing.setTextTitle(label)
        bridge.windowTitleChanged.emit()
        bridge.sliceStatusChanged.emit(f"载文模式: 第 {idx}/{total} 段")
        bridge.textLoaded.emit(self._prepare_typing_text(slice_text), -1, label)

    def load_next_slice(self, bridge: "Bridge") -> None:
        if self._pending_slice_params.get("advance_mode") == "random":
            self.load_random_slice(bridge)
            return

        total = self._typing.slice_total
        current = self._typing.slice_index
        next_idx = (current % total) + 1 if total > 0 else 1

        backend = self._source_slice_backend
        if backend == "trainer" and self._source_slice_trainer_id:
            assert self._trainer is not None
            self.begin_request(
                "trainer",
                self._source_slice_trainer_id,
                next_idx,
                self._source_slice_group_size,
            )
            # 使用 next_segment() 而不是 loadTrainerSegment()
            # next_segment() 只更新 session 中的 index，不会重新加载词库
            # 这样可以保持打乱后的顺序
            self._trainer.loadNextTrainerSegment()
        elif backend == "ott":
            bridge.loadOttCurrentSessionSegment(next_idx)
        elif backend == "local_article":
            self._navigate_local_article(bridge, next_idx)
        else:
            self._typing.reset_slice_pass_count(next_idx)
            self._typing.set_slice_index(next_idx)
            self._typing.restore_slice_metrics(next_idx)
            bridge.sliceModeChanged.emit()
            self.load_current_slice(bridge)

    def load_random_slice(self, bridge: "Bridge") -> None:
        total = self._typing.slice_total
        if total <= 1:
            return
        current = self._typing.slice_index
        self._visited_slices.add(current)

        # 优先选择未访问的片段；全部访问过则重置
        unvisited = [i for i in range(1, total + 1) if i not in self._visited_slices]
        if not unvisited:
            self._visited_slices = {current}
            unvisited = [i for i in range(1, total + 1) if i != current]
        if not unvisited:  # pragma: no cover - ADR-548 已证不可达
            return

        import random

        next_idx = random.choice(unvisited)

        backend = self._source_slice_backend
        if backend == "trainer" and self._source_slice_trainer_id:
            assert self._trainer is not None
            self.begin_request(
                "trainer",
                self._source_slice_trainer_id,
                next_idx,
                self._source_slice_group_size,
            )
            # 使用 setTrainerSegment() 而不是 loadTrainerSegment()
            # setTrainerSegment() 只更新 session 中的 index，不会重新加载词库
            # 这样可以保持打乱后的顺序
            self._trainer.setTrainerSegment(next_idx)
        elif backend == "ott":
            bridge.loadOttCurrentSessionSegment(next_idx)
        elif backend == "local_article":
            self._navigate_local_article(bridge, next_idx)
        else:
            self._typing.reset_slice_pass_count(next_idx)
            self._typing.set_slice_index(next_idx)
            self._typing.restore_slice_metrics(next_idx)
            bridge.sliceModeChanged.emit()
            self.load_current_slice(bridge)

    def load_prev_slice(self, bridge: "Bridge") -> None:
        if self._typing.slice_index <= 1:
            return

        backend = self._source_slice_backend
        if backend == "trainer":
            assert self._trainer is not None
            self.begin_request(
                "trainer",
                self._source_slice_trainer_id,
                self._typing.slice_index - 1,
                self._source_slice_group_size,
            )
            self._trainer.loadPreviousTrainerSegment()
        elif backend == "ott":
            prev_idx = self._typing.slice_index - 1
            bridge.loadOttCurrentSessionSegment(prev_idx)
        elif backend == "local_article":
            prev_idx = self._typing.slice_index - 1
            self._navigate_local_article(bridge, prev_idx)
        else:
            prev_idx = self._typing.slice_index - 1
            self._typing.reset_slice_pass_count(prev_idx)
            self._typing.back_slice()
            self._typing.restore_slice_metrics(prev_idx)
            bridge.sliceModeChanged.emit()
            self.load_current_slice(bridge)

    def handle_slice_retype(self, bridge: "Bridge") -> None:
        backend = self._source_slice_backend
        current = self._typing.slice_index
        action = self._typing.on_fail_action

        if action == "shuffle":
            if backend == "trainer":
                assert self._trainer is not None
                self._trainer.shuffleCurrentTrainerGroup()
            else:
                self.shuffle_current_slice(bridge)
            return

        if action == "retype":
            if backend == "trainer":
                assert self._trainer is not None
                self.begin_request(
                    "trainer",
                    self._source_slice_trainer_id,
                    current,
                    self._source_slice_group_size,
                )
                self._trainer.loadCurrentTrainerSegment()
            elif backend == "ott":
                bridge.loadOttCurrentSessionSegment(current)
            elif backend == "local_article":
                self._navigate_local_article(bridge, current)
            else:
                self.load_current_slice(bridge)
            return

    def shuffle_current_slice(self, bridge: "Bridge") -> None:
        shuffled = self._typing.get_shuffled_slice_text()
        if not shuffled:
            return
        idx = self._typing.slice_index
        total = self._typing.slice_total
        self._typing.set_slice_index(idx)
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        bridge.textLoaded.emit(
            self._prepare_typing_text(shuffled), -1, f"载文 {idx}/{total}（乱序）"
        )

    def exit_slice_mode(self, bridge: "Bridge") -> None:
        self.invalidate_request()
        self._source_slice_backend = None
        self._source_slice_article_id = ""
        self._source_slice_segment_size = 0
        self._source_slice_trainer_id = ""
        self._source_slice_group_size = 0
        self._source_slice_title = ""
        self._visited_slices.clear()
        self._typing.exit_slice_mode()
        bridge.sliceModeChanged.emit()
        bridge.sliceStatusChanged.emit("")

    @staticmethod
    def _prepare_typing_text(text: str) -> str:
        """载文落地前统一口径：去换行 + NFC 规范化（ADR-657）。

        换行是文件格式而非打字目标；NFD 文本（macOS 剪贴板/文件、
        跨平台 OTT 贡献）与输入法上屏的 NFC 逐字比对会把视觉相同
        的字判错且总字数对不上，必须在进 QML 文档前统一。
        """
        return normalize_text(text.replace("\n", "").replace("\r", ""))

    @staticmethod
    def _build_local_sender_content(
        title: str,
        content: str,
        index: int = 0,
        total: int = 0,
    ) -> str:
        """渲染本地文本为行业标准发文格式（仅签名用 TypeType）。

        无段号时默认第1段/共1段，确保 QQ 机器人总能识别发文标记。
        """
        if not title or not content:
            return ""
        char_count = len(content)
        seg = index if index > 0 else 1
        total_seg = total if total > 0 else 1
        header = f"{title} [段 {seg}/{total_seg} {char_count}字]"
        footer = f"-----第{seg}段-TypeType"
        return f"{header}\n{content}\n{footer}"

    # ==========================================
    # 辅助方法
    # ==========================================

    def _navigate_local_article(self, bridge: "Bridge", index: int) -> None:
        """通过 TextSessionUseCase 导航本地文库段（保持乱序状态）。"""
        result = self._text_adapter.get_text_session_segment(index)
        if result is None:
            return
        title = self._source_slice_title or "本地文库"
        title_label = (
            f"{title} {result.index}/{result.total}"
            if title
            else f"{result.index}/{result.total}"
        )
        self._typing.setTextTitle(title_label)
        bridge.windowTitleChanged.emit()
        self._cache_current_content(result.content)
        self._typing.reset_slice_pass_count(result.index)
        self._typing.set_slice_index(result.index)
        self._typing.restore_slice_metrics(result.index)
        self._typing.set_session_slice_size(self._source_slice_segment_size)
        bridge.sliceModeChanged.emit()
        bridge.textLoaded.emit(
            self._prepare_typing_text(result.content), -1, title_label
        )

    def _cache_current_content(self, content: str) -> None:
        self._typing.set_current_slice_content(content)

    @property
    def pending_slice_params(self) -> dict:
        return self._pending_slice_params

    @pending_slice_params.setter
    def pending_slice_params(self, value: dict) -> None:
        self._pending_slice_params = value

    @property
    def pending_standard_source_key(self) -> str:
        return self._pending_standard_source_key

    @pending_standard_source_key.setter
    def pending_standard_source_key(self, value: str) -> None:
        self._pending_standard_source_key = value

    @property
    def pending_wenlai_score_text(self) -> str:
        return self._pending_wenlai_score_text

    @pending_wenlai_score_text.setter
    def pending_wenlai_score_text(self, value: str) -> None:
        self._pending_wenlai_score_text = value

    @property
    def source_slice_backend(self) -> str | None:
        return self._source_slice_backend

    @source_slice_backend.setter
    def source_slice_backend(self, value: str | None) -> None:
        self._source_slice_backend = value

    @property
    def source_slice_article_id(self) -> str:
        return self._source_slice_article_id

    @source_slice_article_id.setter
    def source_slice_article_id(self, value: str) -> None:
        self._source_slice_article_id = value

    @property
    def source_slice_segment_size(self) -> int:
        return self._source_slice_segment_size

    @source_slice_segment_size.setter
    def source_slice_segment_size(self, value: int) -> None:
        self._source_slice_segment_size = value

    @property
    def source_slice_trainer_id(self) -> str:
        return self._source_slice_trainer_id

    @source_slice_trainer_id.setter
    def source_slice_trainer_id(self, value: str) -> None:
        self._source_slice_trainer_id = value

    @property
    def source_slice_group_size(self) -> int:
        return self._source_slice_group_size

    @source_slice_group_size.setter
    def source_slice_group_size(self, value: int) -> None:
        self._source_slice_group_size = value
