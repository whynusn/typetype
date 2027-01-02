"""载文协调器 — 管理来源切换、分片导航和结果处理。

从 Bridge 提取的纯逻辑层，不依赖 Qt 信号机制。
Bridge 通过回调将信号发射委托给 QML。

ADR-722：本层是程序化直达面——身份整串拒绝不截断、展示文本
截断 512、bool 只认真 bool、计数 clamp_integral 钳 Qt 界；
校验在清状态/派发/写字段之前，失败不写状态；pending 参数读时
过 clean_pending_slice_params 单点自愈（直写私有字段绕 setter
的毒化不驻留），getter 返回拷贝断别名。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..utils.safe_numbers import (
    MAX_QT_INT,
    clamp_integral,
    clamp_metric,
    clean_bounded_text,
    clean_text_id,
    is_valid_identity_text,
)
from ..utils.slice_snapshot import clean_pending_slice_params
from ..utils.text_normalize import prepare_typing_text

if TYPE_CHECKING:
    from .adapters.local_article_adapter import LocalArticleAdapter
    from .adapters.text_adapter import TextAdapter
    from .adapters.trainer_adapter import TrainerAdapter
    from .adapters.typing_adapter import TypingAdapter
    from .adapters.wenlai_adapter import WenlaiAdapter
    from .bridge import Bridge

_MAX_SOURCE_CHARS = 512
_MAX_IDENTIFIER_CHARS = 4096
_MAX_ID_CHARS = 512
_MAX_LABEL_CHARS = 512
_MAX_SCORE_CHARS = 4096
_BACKENDS = frozenset({"trainer", "local_article", "ott"})
_REQUEST_STATES = frozenset({"idle", "active", "completed", "failed"})
_NON_BRIDGE_TYPES = (
    str,
    bytes,
    bytearray,
    list,
    tuple,
    dict,
    set,
    frozenset,
    int,
    float,
    bool,
)


def _clamp_or_none(value: Any, low: int = 0, high: int = MAX_QT_INT) -> int | None:
    """整数量清洗：非法类型回 None（与钳到边界区分），巨数钳界。"""
    result = clamp_integral(value, low, high, low - 1)
    return None if result == low - 1 else result


def _valid_identity(value: Any, max_len: int, *, allow_empty: bool = False) -> bool:
    if allow_empty and value == "":
        return True
    return is_valid_identity_text(value, max_len)


def _identity_or(value: Any, max_len: int, fallback: str = "") -> str:
    """身份清洗：合法（含空串）保留，非法回清洗后的 fallback。"""
    if _valid_identity(value, max_len, allow_empty=True):
        return value
    return fallback if _valid_identity(fallback, max_len, allow_empty=True) else ""


def _display_text(value: Any, max_len: int = _MAX_LABEL_CHARS) -> str:
    """展示文本清洗：非 str 回空串，超长截断，孤立代理替换。"""
    text = clean_bounded_text(value, max_len)
    return "".join("\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text)


def _bridge_ok(
    bridge: Any, methods: tuple[str, ...] = (), signals: tuple[str, ...] = ()
) -> bool:
    """bridge 鸭子校验：None/容器/标量直接拒绝，所需属性须可调用。

    在清状态/派发之前调用——bridge=None 不再先写状态后在
    ``bridge.xxx`` 上裸崩。
    """
    if bridge is None or isinstance(bridge, _NON_BRIDGE_TYPES):
        return False
    try:
        for name in methods:
            if not callable(getattr(bridge, name, None)):
                return False
        for name in signals:
            if not callable(getattr(getattr(bridge, name, None), "emit", None)):
                return False
    except Exception:
        return False
    return True


def _callable_attr(obj: Any, name: str) -> bool:
    if obj is None or isinstance(obj, _NON_BRIDGE_TYPES):
        return False
    try:
        return callable(getattr(obj, name, None))
    except Exception:
        return False


@dataclass(frozen=True, slots=True)
class TextSessionRequest:
    """当前载文意图的不可变快照。

    QML 只表达来源和参数，Bridge/Coordinator 负责把它变成内部请求身份。
    ``generation`` 用于区分同一来源、同一片段的连续请求。

    直接构造同样清洗（ADR-722）：身份整串拒绝回空串、计数钳
    Qt 界、非法类型回 0，不裸崩也不冒充。
    """

    generation: int
    source: str
    identifier: str
    segment_index: int = 0
    segment_size: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "generation", clamp_integral(self.generation, 0, MAX_QT_INT, 0)
        )
        object.__setattr__(self, "source", _identity_or(self.source, _MAX_SOURCE_CHARS))
        object.__setattr__(
            self,
            "identifier",
            _identity_or(self.identifier, _MAX_IDENTIFIER_CHARS),
        )
        object.__setattr__(
            self,
            "segment_index",
            clamp_integral(self.segment_index, 0, MAX_QT_INT, 0),
        )
        object.__setattr__(
            self,
            "segment_size",
            clamp_integral(self.segment_size, 0, MAX_QT_INT, 0),
        )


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

        # 分片参数（默认形状单点在 slice_snapshot，ADR-722）
        self._pending_slice_params: dict = clean_pending_slice_params(None)

        # 随机模式已访问片段集合
        self._visited_slices: set[int] = set()

        # 载文事务身份。Adapter 自身负责 worker generation；这里负责跨来源
        # 的会话意图，避免迟到结果继续改写当前打字会话。
        self._request_generation = 0
        self._active_request: TextSessionRequest | None = None
        self._request_state = "idle"

    # ==========================================
    # 内部清洗读（直写私有字段的毒化读时自愈）
    # ==========================================

    def _generation(self) -> int:
        return clamp_integral(self._request_generation, 0, MAX_QT_INT, 0)

    def _pending_params(self) -> dict:
        """pending 读时清洗并写回自愈，返回可安全索引的完整形状。"""
        cleaned = clean_pending_slice_params(self._pending_slice_params)
        self._pending_slice_params = cleaned
        return dict(cleaned)

    def _backend(self) -> str | None:
        backend = self._source_slice_backend
        return backend if isinstance(backend, str) and backend in _BACKENDS else None

    def _article_id(self) -> str:
        return _identity_or(self._source_slice_article_id, _MAX_ID_CHARS)

    def _trainer_id(self) -> str:
        return _identity_or(self._source_slice_trainer_id, _MAX_ID_CHARS)

    def _segment_size(self) -> int:
        return clamp_integral(self._source_slice_segment_size, 0, MAX_QT_INT, 0)

    def _group_size(self) -> int:
        return clamp_integral(self._source_slice_group_size, 0, MAX_QT_INT, 0)

    def _slice_title(self) -> str:
        return _display_text(self._source_slice_title)

    def _typing_pos(self) -> tuple[int, int]:
        """typing slice_index/total 清洗读：毒化回 0 不裸崩。"""
        try:
            index = clamp_integral(
                getattr(self._typing, "slice_index", 0), 0, MAX_QT_INT, 0
            )
            total = clamp_integral(
                getattr(self._typing, "slice_total", 0), 0, MAX_QT_INT, 0
            )
        except Exception:
            return 0, 0
        return index, total

    def _is_slice_mode(self) -> bool:
        try:
            return getattr(self._typing, "is_slice_mode", lambda: False)() is True
        except Exception:
            return False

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
        """登记新的载文意图，并使所有旧意图失效。

        校验在 generation+1 之前（ADR-722）：source 身份 ≤512、
        identifier 身份 ≤4096（空串合法）、段号/段大小只认整数
        钳 Qt 界。非法不推进 generation、不改 active，返回现有
        active（若有）或 generation=当前值未登记的清洗请求——
        调用方（Bridge/内部导航）均不以返回值判断成败，合法
        路径逐字不变。
        """
        index = _clamp_or_none(segment_index)
        size = _clamp_or_none(segment_size)
        if (
            not _valid_identity(source, _MAX_SOURCE_CHARS)
            or not _valid_identity(identifier, _MAX_IDENTIFIER_CHARS, allow_empty=True)
            or index is None
            or size is None
        ):
            active = self.active_request
            if active is not None:
                return active
            return TextSessionRequest(
                generation=self._generation(),
                source=_identity_or(source, _MAX_SOURCE_CHARS),
                identifier=_identity_or(identifier, _MAX_IDENTIFIER_CHARS),
                segment_index=index or 0,
                segment_size=size or 0,
            )
        self._request_generation = self._generation() + 1
        request = TextSessionRequest(
            generation=self._request_generation,
            source=source,
            identifier=identifier,
            segment_index=index,
            segment_size=size,
        )
        self._active_request = request
        self._request_state = "active"
        return request

    def invalidate_request(self) -> None:
        """使当前载文意图失效，供切页、退出分片和来源切换使用。"""
        self._request_generation = self._generation() + 1
        self._active_request = None
        self._request_state = "idle"

    @property
    def active_request(self) -> TextSessionRequest | None:
        request = self._active_request
        return request if isinstance(request, TextSessionRequest) else None

    @property
    def request_state(self) -> str:
        state = self._request_state
        return state if isinstance(state, str) and state in _REQUEST_STATES else "idle"

    @property
    def current_request_source(self) -> str | None:
        request = self.active_request
        if request is None:
            return None
        return (
            request.source
            if _valid_identity(request.source, _MAX_SOURCE_CHARS)
            else None
        )

    def is_current_request(
        self,
        source: str,
        identifier: str = "",
        segment_index: int | None = None,
        segment_size: int | None = None,
    ) -> bool:
        """判断结果是否仍属于当前载文意图。

        只认真类型匹配（ADR-722）：bool/str 数字/NaN/容器不冒充
        段号，容器 str() 不冒充身份，不裸崩。
        """
        request = self.active_request
        if request is None or self.request_state != "active":
            return False
        if not _valid_identity(source, _MAX_SOURCE_CHARS) or not _valid_identity(
            identifier, _MAX_IDENTIFIER_CHARS, allow_empty=True
        ):
            return False
        if request.source != source or request.identifier != identifier:
            return False
        if segment_index is not None:
            index = _clamp_or_none(segment_index)
            if index is None or request.segment_index != index:
                return False
        if segment_size is not None:
            size = _clamp_or_none(segment_size)
            if size is None or request.segment_size != size:
                return False
        return True

    def is_active_request(self, request: TextSessionRequest) -> bool:
        """按完整代际身份校验异步结果是否仍可写入会话。"""
        if not isinstance(request, TextSessionRequest):
            return False
        # 直写字段绕 __post_init__ 的毒化不冒充（True == 1 等）
        if isinstance(request.generation, bool) or not isinstance(
            request.generation, int
        ):
            return False
        if not isinstance(request.source, str) or not isinstance(
            request.identifier, str
        ):
            return False
        for value in (request.segment_index, request.segment_size):
            if isinstance(value, bool) or not isinstance(value, int):
                return False
        return self.request_state == "active" and self.active_request == request

    def complete_request(self) -> None:
        if self.active_request is not None:
            self._request_state = "completed"

    def fail_request(self) -> None:
        if self.active_request is not None:
            self._request_state = "failed"

    # ==========================================
    # 来源清理（幂等，无需判断当前来源）
    # ==========================================

    def clear_text_id(self, bridge: "Bridge") -> None:
        """清空 text_id（分片/乱序/自定义文本不提交成绩）。"""
        if not _bridge_ok(bridge, methods=("setTextId",)):
            return
        if _callable_attr(self._text_adapter, "clear_active"):
            self._text_adapter.clear_active()
        bridge.setTextId(0)

    def clear_all_sources(self) -> None:
        """统一清理所有来源状态（幂等）。"""
        for adapter in (
            self._text_adapter,
            self._wenlai,
            self._local_article,
            self._trainer,
        ):
            if _callable_attr(adapter, "clear_active"):
                adapter.clear_active()

    def reset_session_for_standard_load(self, bridge: "Bridge") -> None:
        """普通载文先清掉特殊来源会话。"""
        if not _bridge_ok(bridge, signals=("textIdChanged",)) or not hasattr(
            bridge, "_text_id"
        ):
            return
        self.invalidate_request()
        self._typing.reset_session_context()
        bridge._text_id = 0
        bridge.textIdChanged.emit()

    # ==========================================
    # 来源切换准备
    # ==========================================

    def _prepare_bridge_ok(self, bridge: "Bridge") -> bool:
        return _bridge_ok(bridge, methods=("exitSliceMode", "setTextId"))

    def prepare_for_wenlai_load(self, bridge: "Bridge") -> None:
        if not self._prepare_bridge_ok(bridge):
            return
        self.invalidate_request()
        if self._is_slice_mode():
            bridge.exitSliceMode()
        if _callable_attr(self._local_article, "clear_active"):
            self._local_article.clear_active()
        if _callable_attr(self._trainer, "clear_active"):
            self._trainer.clear_active()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)

    def prepare_for_trainer_load(self, bridge: "Bridge") -> None:
        if not self._prepare_bridge_ok(bridge):
            return
        self.invalidate_request()
        if self._is_slice_mode():
            bridge.exitSliceMode()
        if _callable_attr(self._wenlai, "clear_active"):
            self._wenlai.clear_active()
        if _callable_attr(self._trainer, "clear_active"):
            self._trainer.clear_active()
        if _callable_attr(self._local_article, "clear_active") and (
            getattr(self._local_article, "local_article_loading", False) is True
        ):
            self._local_article.clear_active()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        self._typing.setup_trainer_session()

    def prepare_for_local_article_load(self, bridge: "Bridge") -> None:
        if not self._prepare_bridge_ok(bridge):
            return
        self.invalidate_request()
        if self._is_slice_mode():
            bridge.exitSliceMode()
        if _callable_attr(self._wenlai, "clear_active"):
            self._wenlai.clear_active()
        if _callable_attr(self._local_article, "clear_active"):
            self._local_article.clear_active()
        if _callable_attr(self._trainer, "clear_active"):
            self._trainer.clear_active()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)

    # ==========================================
    # 结果处理（由 adapter 信号触发）
    # ==========================================

    def on_standard_text_loaded(
        self, text: str, text_id: int, source_label: str, bridge: "Bridge"
    ) -> None:
        # 全量校验清洗在派发之前：text 只认 str，text_id 身份
        # 清洗（非法回 0 走无身份路径；合法 -1 哨兵保留 emit，
        # 上游 adapter 以 clean_text_id(...) or -1 发出），
        # source_label 展示截断 512 非 str 回空。
        if not isinstance(text, str):
            return
        if not _bridge_ok(
            bridge,
            methods=("_copy_text_to_clipboard",),
            signals=("textLoaded",),
        ):
            return
        source_key = _identity_or(
            self._pending_standard_source_key, _MAX_IDENTIFIER_CHARS
        )
        cleaned_id = clean_text_id(text_id)
        emit_id = cleaned_id or (
            -1
            if text_id == -1
            and not isinstance(text_id, bool)
            and isinstance(text_id, int)
            else 0
        )
        label = _display_text(source_label)
        prepared = self._prepare_typing_text(text)
        sender = ""
        if label != "剪贴板":
            sender = self._build_local_sender_content(label, text, index=cleaned_id)
        if cleaned_id > 0:
            self._typing.setup_network_session(cleaned_id, source_key)
        elif source_key:
            self._typing.setup_local_session(source_key, None)
        # 剪贴板来源不再回写剪贴板：否则回写会覆盖原始剪贴板段号标记，
        # 重复粘贴时段号丢失。其他来源仍按原逻辑回写。
        if sender:
            bridge._copy_text_to_clipboard(sender)
        bridge.textLoaded.emit(prepared, emit_id, label)

    def on_wenlai_text_loaded(self, text: str, title: str, bridge: "Bridge") -> None:
        # 先全量校验再清状态：text 非 str 时 pending 成绩不丢。
        if not isinstance(text, str):
            return
        if not _bridge_ok(
            bridge,
            methods=("exitSliceMode", "setTextId", "_copy_text_to_clipboard"),
            signals=("windowTitleChanged", "wenlaiSegmentLabelChanged", "textLoaded"),
        ):
            return
        clean_title = _display_text(title)
        pending_score_text = _display_text(
            self._pending_wenlai_score_text, _MAX_SCORE_CHARS
        )
        sender_content = ""
        try:
            current = getattr(self._wenlai, "current_text", None)
            raw_sender = getattr(current, "sender_content", "")
        except Exception:
            raw_sender = ""
        if isinstance(raw_sender, str):
            sender_content = raw_sender
        prepared = self._prepare_typing_text(text)
        if self._is_slice_mode():
            bridge.exitSliceMode()
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        self._typing.setup_wenlai_session()
        self._typing.setTextTitle(clean_title)
        bridge.windowTitleChanged.emit()
        self._pending_wenlai_score_text = ""
        if sender_content:
            clipboard_text = sender_content
            if pending_score_text:
                clipboard_text = f"{pending_score_text}\n{sender_content}"
            bridge._copy_text_to_clipboard(clipboard_text)
        bridge.wenlaiSegmentLabelChanged.emit()
        bridge.textLoaded.emit(prepared, -1, clean_title)

    def _clean_segment_payload(self, payload: Any, kind: str) -> dict[str, Any] | None:
        """段回包清洗：非 dict/content 非 str 回 None（不写状态）。

        已知键同名清洗（title 截断 512、index/total/groupSize
        钳 Qt 界、trainerId/articleId 身份非法保留现有、items
        只认 str 列表、mode 截断 64）；未知键只留有界标量
        （仿 slice_snapshot），emit 新 dict 与入参断别名。缺键
        不发明——emit 形状与合法入参逐字一致。
        """
        if not isinstance(payload, dict):
            return None
        if "content" in payload and not isinstance(payload["content"], str):
            return None
        cleaned: dict[str, Any] = {}
        for key, value in list(payload.items())[:1000]:
            if key == "title":
                cleaned[key] = _display_text(value)
            elif key == "content":
                cleaned[key] = value
            elif key in ("index", "total"):
                cleaned[key] = clamp_integral(value, 0, MAX_QT_INT, 0)
            elif key == "trainerId":
                cleaned[key] = _identity_or(value, _MAX_ID_CHARS, self._trainer_id())
            elif key == "articleId":
                cleaned[key] = _identity_or(value, _MAX_ID_CHARS, self._article_id())
            elif key == "groupSize":
                size = _clamp_or_none(value)
                cleaned[key] = size if size else self._group_size()
            elif key == "items":
                cleaned[key] = (
                    [
                        _display_text(item, _MAX_SCORE_CHARS)
                        for item in value[:100_000]
                        if isinstance(item, str)
                    ]
                    if isinstance(value, (list, tuple))
                    else []
                )
            elif key == "mode":
                cleaned[key] = _display_text(value, 64)
            elif isinstance(key, str) and len(key) <= _MAX_LABEL_CHARS:
                if isinstance(value, bool) or value is None:
                    cleaned[key] = value
                elif isinstance(value, int):
                    cleaned[key] = clamp_integral(value, -MAX_QT_INT, MAX_QT_INT, 0)
                elif isinstance(value, float):
                    cleaned[key] = clamp_metric(value)
                elif isinstance(value, str):
                    cleaned[key] = _display_text(value, _MAX_SCORE_CHARS)
        return cleaned

    def on_trainer_segment_loaded(self, payload: dict, bridge: "Bridge") -> None:
        cleaned = self._clean_segment_payload(payload, "trainer")
        if cleaned is None:
            return
        if not _bridge_ok(
            bridge,
            methods=("setTextId", "_copy_text_to_clipboard"),
            signals=(
                "windowTitleChanged",
                "sliceModeChanged",
                "trainerSegmentLoaded",
                "textLoaded",
            ),
        ):
            return
        # 先全量清洗再写任何状态/emit：pending 缺键/毒化不
        # KeyError 且不在写 title/backend 后崩。
        title = cleaned.get("title", "")
        content = cleaned.get("content", "")
        index = cleaned.get("index", 0)
        total = cleaned.get("total", 0)
        trainer_id = _identity_or(
            cleaned.get("trainerId"), _MAX_ID_CHARS, self._trainer_id()
        )
        group_size = cleaned.get("groupSize") or self._group_size()
        params = self._pending_params()
        is_initial = self._backend() != "trainer"
        prev_index = self._typing_pos()[0] if not is_initial else 0
        title_label = title
        if index > 0 and total > 0:
            title_label = f"{title} {index}/{total}" if title else f"{index}/{total}"
        sender = self._build_local_sender_content(title, content, index, total)
        prepared = self._prepare_typing_text(content)
        self._typing.setTextTitle(title_label)
        bridge.windowTitleChanged.emit()
        self._cache_current_content(content)
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        if index > 0 and total > 0:
            self._source_slice_backend = "trainer"
            self._source_slice_trainer_id = trainer_id
            self._source_slice_group_size = group_size
            self._typing.setup_sourced_slice_mode(
                index,
                total,
                slice_size=group_size,
                on_fail_action=params["on_fail_action"],
                key_stroke_min=params["key_stroke_min"],
                speed_min=params["speed_min"],
                accuracy_min=params["accuracy_min"],
                pass_count_min=params["pass_count_min"],
                reset_counts=is_initial,
                auto_decrease_enabled=params["auto_decrease_enabled"],
                key_stroke_decrease=params["key_stroke_decrease"],
                speed_decrease=params["speed_decrease"],
                accuracy_decrease=params["accuracy_decrease"],
            )
            if not is_initial and index != prev_index:
                self._typing.reset_slice_pass_count(index)
            bridge.sliceModeChanged.emit()
        if sender:
            bridge._copy_text_to_clipboard(sender)
        bridge.trainerSegmentLoaded.emit(cleaned)
        bridge.textLoaded.emit(prepared, -1, title_label)

    def on_local_article_segment_loaded(self, payload: dict, bridge: "Bridge") -> None:
        cleaned = self._clean_segment_payload(payload, "local_article")
        if cleaned is None:
            return
        if not _bridge_ok(
            bridge,
            methods=("setTextId", "_copy_text_to_clipboard"),
            signals=(
                "windowTitleChanged",
                "sliceModeChanged",
                "localArticleSegmentLoaded",
                "textLoaded",
            ),
        ):
            return
        title = cleaned.get("title", "")
        content = cleaned.get("content", "")
        index = cleaned.get("index", 0)
        total = cleaned.get("total", 0)
        segment_size = self._segment_size()
        params = self._pending_params()
        is_initial = self._backend() != "local_article"
        prev_index = self._typing_pos()[0] if not is_initial else 0
        title_label = title
        if index > 0 and total > 0:
            title_label = f"{title} {index}/{total}" if title else f"{index}/{total}"
        sender = self._build_local_sender_content(title, content, index, total)
        prepared = self._prepare_typing_text(content)
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        self._typing.setTextTitle(title_label)
        bridge.windowTitleChanged.emit()
        self._cache_current_content(content)
        if index > 0 and total > 0:
            self._source_slice_backend = "local_article"
            self._typing.setup_sourced_slice_mode(
                index,
                total,
                slice_size=segment_size,
                on_fail_action=params["on_fail_action"],
                key_stroke_min=params["key_stroke_min"],
                speed_min=params["speed_min"],
                accuracy_min=params["accuracy_min"],
                pass_count_min=params["pass_count_min"],
                reset_counts=is_initial,
                auto_decrease_enabled=params["auto_decrease_enabled"],
                key_stroke_decrease=params["key_stroke_decrease"],
                speed_decrease=params["speed_decrease"],
                accuracy_decrease=params["accuracy_decrease"],
            )
            if not is_initial and index != prev_index:
                self._typing.reset_slice_pass_count(index)
            bridge.sliceModeChanged.emit()
        if sender:
            bridge._copy_text_to_clipboard(sender)
        bridge.localArticleSegmentLoaded.emit(cleaned)
        bridge.textLoaded.emit(prepared, -1, title_label)

    # ==========================================
    # 分片导航
    # ==========================================

    _LOAD_CURRENT_METHODS = ("setTextId",)
    _LOAD_CURRENT_SIGNALS = ("windowTitleChanged", "sliceStatusChanged", "textLoaded")

    def _load_current_bridge_ok(self, bridge: "Bridge") -> bool:
        return _bridge_ok(
            bridge,
            methods=self._LOAD_CURRENT_METHODS,
            signals=self._LOAD_CURRENT_SIGNALS,
        )

    def load_current_slice(self, bridge: "Bridge") -> None:
        if not self._load_current_bridge_ok(bridge):
            return
        self._pending_params()  # pending 毒化读时自愈
        idx, total = self._typing_pos()
        if idx <= 0 or idx > total:
            return
        slice_text = self._typing.get_current_slice_text()
        if not isinstance(slice_text, str):
            return
        title = self._slice_title()
        label = f"{title} {idx}/{total}" if title else f"载文 {idx}/{total}"
        prepared = self._prepare_typing_text(slice_text)
        self._cache_current_content(slice_text)
        self._typing.set_slice_index(idx)
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        self._typing.setTextTitle(label)
        bridge.windowTitleChanged.emit()
        bridge.sliceStatusChanged.emit(f"载文模式: 第 {idx}/{total} 段")
        bridge.textLoaded.emit(prepared, -1, label)

    def _dispatch_slice_index(
        self, bridge: "Bridge", next_idx: int, trainer_method: str
    ) -> bool:
        """按后端派发段号；校验在写状态之前，trainer=None 静默返回。

        返回是否已派发（本地 else 分支由调用方处理）。
        """
        backend = self._backend()
        if backend == "trainer" and self._trainer_id():
            if not _callable_attr(self._trainer, trainer_method):
                return True  # 已消费：静默返回不写状态
            self.begin_request(
                "trainer", self._trainer_id(), next_idx, self._group_size()
            )
            getattr(self._trainer, trainer_method)()
            return True
        if backend == "ott":
            if _bridge_ok(bridge, methods=("loadOttCurrentSessionSegment",)):
                bridge.loadOttCurrentSessionSegment(next_idx)
            return True
        if backend == "local_article":
            self._navigate_local_article(bridge, next_idx)
            return True
        return False

    def _advance_local_slice(self, bridge: "Bridge", next_idx: int) -> None:
        if not _bridge_ok(bridge, signals=("sliceModeChanged",)):
            return
        if not self._load_current_bridge_ok(bridge):
            return
        self._typing.reset_slice_pass_count(next_idx)
        self._typing.set_slice_index(next_idx)
        self._typing.restore_slice_metrics(next_idx)
        bridge.sliceModeChanged.emit()
        self.load_current_slice(bridge)

    def load_next_slice(self, bridge: "Bridge") -> None:
        if not _bridge_ok(bridge):
            return
        if self._pending_params()["advance_mode"] == "random":
            self.load_random_slice(bridge)
            return
        current, total = self._typing_pos()
        next_idx = (current % total) + 1 if total > 0 else 1
        if self._backend() == "trainer" and self._trainer_id():
            if not _callable_attr(self._trainer, "loadNextTrainerSegment"):
                return
            self.begin_request(
                "trainer", self._trainer_id(), next_idx, self._group_size()
            )
            # 使用 next_segment() 而不是 loadTrainerSegment()
            # next_segment() 只更新 session 中的 index，不会重新加载词库
            # 这样可以保持打乱后的顺序
            self._trainer.loadNextTrainerSegment()
        elif not self._dispatch_slice_index(bridge, next_idx, "loadNextTrainerSegment"):
            self._advance_local_slice(bridge, next_idx)

    def load_random_slice(self, bridge: "Bridge") -> None:
        if not _bridge_ok(bridge):
            return
        self._pending_params()
        current, total = self._typing_pos()
        if total <= 1:
            return
        backend = self._backend()
        # 派发前校验后端可用性，visited 不先写后崩
        if backend == "trainer" and self._trainer_id():
            if not _callable_attr(self._trainer, "setTrainerSegment"):
                return
        elif backend == "ott" and not _bridge_ok(
            bridge, methods=("loadOttCurrentSessionSegment",)
        ):
            return
        elif backend not in ("trainer", "ott", "local_article"):
            if not _bridge_ok(bridge, signals=("sliceModeChanged",)):
                return
            if not self._load_current_bridge_ok(bridge):
                return
        # visited 清洗：只认 [1, total] 内真 int；巨数 total 不
        # 全量物化——算术选第 k 个未访问（visited 实际大小
        # 有界，排序成本只随 visited），均匀且无拒绝采样死循环。
        raw_visited = self._visited_slices
        visited = set()
        if isinstance(raw_visited, (set, frozenset, list, tuple)):
            for value in raw_visited:
                cleaned = _clamp_or_none(value, 1, total)
                if (
                    cleaned is not None
                    and isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and value == cleaned
                ):
                    visited.add(cleaned)
        if 1 <= current <= total:
            visited.add(current)
        unvisited_count = total - len(visited)
        if unvisited_count <= 0:
            visited = {current} if 1 <= current <= total else set()
            unvisited_count = total - len(visited)
        if unvisited_count <= 0:  # pragma: no cover - total>1 时不可达
            return
        kth = random.randrange(unvisited_count)
        next_idx = kth + 1
        for value in sorted(visited):
            if value <= next_idx:
                next_idx += 1
            else:
                break
        self._visited_slices = visited
        if backend == "trainer" and self._trainer_id():
            self.begin_request(
                "trainer", self._trainer_id(), next_idx, self._group_size()
            )
            # 使用 setTrainerSegment() 而不是 loadTrainerSegment()
            # setTrainerSegment() 只更新 session 中的 index，不会重新加载词库
            # 这样可以保持打乱后的顺序
            self._trainer.setTrainerSegment(next_idx)
        elif not self._dispatch_slice_index(bridge, next_idx, "setTrainerSegment"):
            self._advance_local_slice(bridge, next_idx)

    def load_prev_slice(self, bridge: "Bridge") -> None:
        if not _bridge_ok(bridge):
            return
        self._pending_params()
        current, _total = self._typing_pos()
        if current <= 1:
            return
        prev_idx = current - 1
        backend = self._backend()
        if backend == "trainer":
            if not _callable_attr(self._trainer, "loadPreviousTrainerSegment"):
                return
            self.begin_request(
                "trainer", self._trainer_id(), prev_idx, self._group_size()
            )
            self._trainer.loadPreviousTrainerSegment()
        elif backend == "ott":
            if _bridge_ok(bridge, methods=("loadOttCurrentSessionSegment",)):
                bridge.loadOttCurrentSessionSegment(prev_idx)
        elif backend == "local_article":
            self._navigate_local_article(bridge, prev_idx)
        else:
            if not _bridge_ok(bridge, signals=("sliceModeChanged",)):
                return
            if not self._load_current_bridge_ok(bridge):
                return
            self._typing.reset_slice_pass_count(prev_idx)
            self._typing.back_slice()
            self._typing.restore_slice_metrics(prev_idx)
            bridge.sliceModeChanged.emit()
            self.load_current_slice(bridge)

    def handle_slice_retype(self, bridge: "Bridge") -> None:
        if not _bridge_ok(bridge):
            return
        self._pending_params()
        backend = self._backend()
        current, _total = self._typing_pos()
        try:
            action = getattr(self._typing, "on_fail_action", "")
        except Exception:
            action = ""
        if action == "shuffle":
            if backend == "trainer":
                if _callable_attr(self._trainer, "shuffleCurrentTrainerGroup"):
                    self._trainer.shuffleCurrentTrainerGroup()
            else:
                self.shuffle_current_slice(bridge)
            return
        if action == "retype":
            if backend == "trainer":
                if not _callable_attr(self._trainer, "loadCurrentTrainerSegment"):
                    return
                self.begin_request(
                    "trainer", self._trainer_id(), current, self._group_size()
                )
                self._trainer.loadCurrentTrainerSegment()
            elif backend == "ott":
                if _bridge_ok(bridge, methods=("loadOttCurrentSessionSegment",)):
                    bridge.loadOttCurrentSessionSegment(current)
            elif backend == "local_article":
                self._navigate_local_article(bridge, current)
            else:
                self.load_current_slice(bridge)
            return

    def shuffle_current_slice(self, bridge: "Bridge") -> None:
        if not _bridge_ok(bridge, methods=("setTextId",), signals=("textLoaded",)):
            return
        shuffled = self._typing.get_shuffled_slice_text()
        if not isinstance(shuffled, str) or not shuffled:
            return
        idx, total = self._typing_pos()
        prepared = self._prepare_typing_text(shuffled)
        self._typing.set_slice_index(idx)
        self._typing.prepare_for_text_load()
        self.clear_text_id(bridge)
        bridge.textLoaded.emit(prepared, -1, f"载文 {idx}/{total}（乱序）")

    def exit_slice_mode(self, bridge: "Bridge") -> None:
        if not _bridge_ok(bridge, signals=("sliceModeChanged", "sliceStatusChanged")):
            return
        self.invalidate_request()
        self._source_slice_backend = None
        self._source_slice_article_id = ""
        self._source_slice_segment_size = 0
        self._source_slice_trainer_id = ""
        self._source_slice_group_size = 0
        self._source_slice_title = ""
        self._visited_slices = set()
        self._typing.exit_slice_mode()
        bridge.sliceModeChanged.emit()
        bridge.sliceStatusChanged.emit("")

    @staticmethod
    def _prepare_typing_text(text: str) -> str:
        """载文落地前统一口径：剥不可打字符 + NFC（ADR-693 单点）。"""
        return prepare_typing_text(text) if isinstance(text, str) else ""

    @staticmethod
    def _build_local_sender_content(
        title: str,
        content: str,
        index: int = 0,
        total: int = 0,
    ) -> str:
        """渲染本地文本为行业标准发文格式（仅签名用 TypeType）。

        无段号时默认第1段/共1段，确保 QQ 机器人总能识别发文标记。
        入参毒化不崩（ADR-722）：标题展示截断 512、正文只认
        str、段号钳 Qt 界非法回默认段。
        """
        clean_title = _display_text(title)
        if not clean_title or not isinstance(content, str) or not content:
            return ""
        char_count = len(content)
        seg = clamp_integral(index, 0, MAX_QT_INT, 0) or 1
        total_seg = clamp_integral(total, 0, MAX_QT_INT, 0) or 1
        header = f"{clean_title} [段 {seg}/{total_seg} {char_count}字]"
        footer = f"-----第{seg}段-TypeType"
        return f"{header}\n{content}\n{footer}"

    # ==========================================
    # 辅助方法
    # ==========================================

    def _navigate_local_article(self, bridge: "Bridge", index: int) -> None:
        """通过 TextSessionUseCase 导航本地文库段（保持乱序状态）。"""
        clean_index = _clamp_or_none(index)
        if clean_index is None:
            return
        if not _bridge_ok(
            bridge,
            signals=("windowTitleChanged", "sliceModeChanged", "textLoaded"),
        ):
            return
        if not _callable_attr(self._text_adapter, "get_text_session_segment"):
            return
        result = self._text_adapter.get_text_session_segment(clean_index)
        if result is None or isinstance(result, _NON_BRIDGE_TYPES):
            return
        # result 字段全量清洗在写状态之前
        try:
            result_index = _clamp_or_none(getattr(result, "index", None))
            result_total = _clamp_or_none(getattr(result, "total", None))
            content = getattr(result, "content", None)
        except Exception:
            return
        if (
            result_index is None
            or result_total is None
            or not 1 <= result_index <= result_total
            or not isinstance(content, str)
        ):
            return
        title = self._slice_title() or "本地文库"
        title_label = f"{title} {result_index}/{result_total}"
        segment_size = self._segment_size()
        prepared = self._prepare_typing_text(content)
        self._typing.setTextTitle(title_label)
        bridge.windowTitleChanged.emit()
        self._cache_current_content(content)
        self._typing.reset_slice_pass_count(result_index)
        self._typing.set_slice_index(result_index)
        self._typing.restore_slice_metrics(result_index)
        self._typing.set_session_slice_size(segment_size)
        bridge.sliceModeChanged.emit()
        bridge.textLoaded.emit(prepared, -1, title_label)

    def _cache_current_content(self, content: str) -> None:
        if isinstance(content, str):
            self._typing.set_current_slice_content(content)

    # ==========================================
    # 属性（setter 清洗、非法保留原值；getter 拷贝/清洗读）
    # ==========================================

    @property
    def pending_slice_params(self) -> dict:
        return clean_pending_slice_params(self._pending_slice_params)

    @pending_slice_params.setter
    def pending_slice_params(self, value: dict) -> None:
        if not isinstance(value, dict):
            return
        # setter 是整包替换：以默认形状为底（部分更新走
        # update_pending_slice_params 以当前值为底）
        self._pending_slice_params = clean_pending_slice_params(value)

    def update_pending_slice_params(self, partial: dict) -> dict:
        """部分更新 pending（供 Bridge 代替 getter 拷贝上 update/pop）。

        非 dict 保留原值；返回清洗后拷贝。full_shuffle 一次性
        消费可读 getter 后 update({"full_shuffle": False})。
        """
        if isinstance(partial, dict):
            self._pending_slice_params = clean_pending_slice_params(
                partial, base=self._pending_slice_params
            )
        return self.pending_slice_params

    @property
    def pending_standard_source_key(self) -> str:
        return _identity_or(self._pending_standard_source_key, _MAX_IDENTIFIER_CHARS)

    @pending_standard_source_key.setter
    def pending_standard_source_key(self, value: str) -> None:
        if _valid_identity(value, _MAX_IDENTIFIER_CHARS, allow_empty=True):
            self._pending_standard_source_key = value

    @property
    def pending_wenlai_score_text(self) -> str:
        return _display_text(self._pending_wenlai_score_text, _MAX_SCORE_CHARS)

    @pending_wenlai_score_text.setter
    def pending_wenlai_score_text(self, value: str) -> None:
        if isinstance(value, str):
            self._pending_wenlai_score_text = _display_text(value, _MAX_SCORE_CHARS)

    @property
    def source_slice_backend(self) -> str | None:
        return self._backend()

    @source_slice_backend.setter
    def source_slice_backend(self, value: str | None) -> None:
        if value is None or (isinstance(value, str) and value in _BACKENDS):
            self._source_slice_backend = value

    @property
    def source_slice_article_id(self) -> str:
        return self._article_id()

    @source_slice_article_id.setter
    def source_slice_article_id(self, value: str) -> None:
        if _valid_identity(value, _MAX_ID_CHARS, allow_empty=True):
            self._source_slice_article_id = value

    @property
    def source_slice_segment_size(self) -> int:
        return self._segment_size()

    @source_slice_segment_size.setter
    def source_slice_segment_size(self, value: int) -> None:
        cleaned = _clamp_or_none(value)
        if cleaned is not None:
            self._source_slice_segment_size = cleaned

    @property
    def source_slice_trainer_id(self) -> str:
        return self._trainer_id()

    @source_slice_trainer_id.setter
    def source_slice_trainer_id(self, value: str) -> None:
        if _valid_identity(value, _MAX_ID_CHARS, allow_empty=True):
            self._source_slice_trainer_id = value

    @property
    def source_slice_group_size(self) -> int:
        return self._group_size()

    @source_slice_group_size.setter
    def source_slice_group_size(self, value: int) -> None:
        cleaned = _clamp_or_none(value)
        if cleaned is not None:
            self._source_slice_group_size = cleaned

    @property
    def source_slice_title(self) -> str:
        """分片来源标题（展示截断 512，非 str 保留原值）。"""
        return self._slice_title()

    @source_slice_title.setter
    def source_slice_title(self, value: str) -> None:
        if isinstance(value, str):
            self._source_slice_title = _display_text(value)
