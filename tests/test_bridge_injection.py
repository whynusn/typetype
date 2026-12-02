"""Bridge 架构修复后的注入与代理行为单测。

- _restore_pending_progress 委托 TypingAdapter.restore_slice_progress 并清理自身瞬态
- _make_ott_segment_provider 使用 container 注入的 OttSegmentProviderFactory 实例
- 未注入工厂时返回 None（ADR-483：懒加载默认实现兜底已删除）
"""

from unittest.mock import MagicMock

from src.backend.presentation.bridge import Bridge


class TestRestorePendingProgressDelegation:
    def test_delegates_to_adapter_and_clears_pending(self):
        typing_adapter = MagicMock()
        bridge = Bridge.__new__(Bridge)
        bridge._typing_adapter = typing_adapter
        rp = {"slice_pass_counts": [1, 0]}
        bridge._pending_restored_progress = rp
        bridge._pending_restore_key = "k"

        bridge._restore_pending_progress()

        typing_adapter.restore_slice_progress.assert_called_once_with(rp)
        assert bridge._pending_restored_progress is None
        assert bridge._pending_restore_key == ""

    def test_empty_pending_is_noop(self):
        typing_adapter = MagicMock()
        bridge = Bridge.__new__(Bridge)
        bridge._typing_adapter = typing_adapter
        bridge._pending_restored_progress = None
        bridge._pending_restore_key = "k"

        bridge._restore_pending_progress()

        typing_adapter.restore_slice_progress.assert_not_called()
        assert bridge._pending_restore_key == "k"  # 未恢复，保留原值

    def test_adapter_without_session_context_still_clears_pending(self):
        """ctx 缺失时原实现会清空 pending；代理路径保持等价行为。"""
        typing_adapter = MagicMock()
        typing_adapter.restore_slice_progress.return_value = None
        bridge = Bridge.__new__(Bridge)
        bridge._typing_adapter = typing_adapter
        rp = {"slice_pass_counts": [1]}
        bridge._pending_restored_progress = rp
        bridge._pending_restore_key = "k"

        bridge._restore_pending_progress()

        typing_adapter.restore_slice_progress.assert_called_once_with(rp)
        assert bridge._pending_restored_progress is None
        assert bridge._pending_restore_key == ""


class TestMakeOttSegmentProviderFactory:
    def test_uses_injected_factory(self):
        calls = []

        class FakeFactory:
            def create(
                self, adapter, entry_id, revision_id, total_chars, source_segment_size
            ):
                calls.append(
                    (adapter, entry_id, revision_id, total_chars, source_segment_size)
                )
                return object()

        bridge = Bridge.__new__(Bridge)
        bridge._ott_segment_provider_factory = FakeFactory()
        adapter = object()

        provider = bridge._make_ott_segment_provider(adapter, "e1", "r1", 123, 1000)

        assert provider is not None
        assert calls == [(adapter, "e1", "r1", 123, 1000)]

    def test_no_factory_returns_none(self):
        bridge = Bridge.__new__(Bridge)
        bridge._ott_segment_provider_factory = None

        assert bridge._make_ott_segment_provider(object(), "e1", "r1", 10, 5) is None
