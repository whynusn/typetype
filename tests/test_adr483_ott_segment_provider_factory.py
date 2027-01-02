"""ADR-483：OttSegmentProvider 工厂下沉到 Port。

- 真实工厂 + 假源：create 出可用的 OttSegmentProvider（总量与跨段拼接）
- 每次 create 新建实例
- Bridge 只调注入的工厂（参数原样透传）；未注入返回 None，不再懒加载默认实现
- 静态契约：bridge.py 不再引用 integration 与 ott_segment_provider_cls；
  main.py / container.py 装配工厂
"""

from pathlib import Path

from src.backend.integration.ott_segment_provider import OttSegmentProvider
from src.backend.integration.ott_segment_provider_factory import (
    OttSegmentProviderFactory,
)
from src.backend.presentation.bridge import Bridge

REPO_ROOT = Path(__file__).resolve().parents[1]


class FakeSegmentSource:
    """按下标返回固定分段内容的假源（每段 5 字）。"""

    def __init__(self) -> None:
        self.calls: list = []

    def fetch_ott_segment(
        self, entry_id, revision_id, segment_index, source_segment_size=1000
    ):
        self.calls.append((entry_id, revision_id, segment_index, source_segment_size))
        contents = {1: "ABCDE", 2: "FGHIJ"}
        content = contents.get(segment_index)
        if content is None:
            return None
        return {"content": content}


def test_factory_creates_working_provider():
    factory = OttSegmentProviderFactory()
    provider = factory.create(FakeSegmentSource(), "e1", "r1", 10, 5)

    assert isinstance(provider, OttSegmentProvider)
    assert provider.get_total_chars() == 10
    assert provider.get_segment(0, 10) == "ABCDEFGHIJ"
    assert provider.get_segment(3, 4) == "DEFG"


def test_factory_creates_fresh_instance_per_create():
    factory = OttSegmentProviderFactory()
    source = FakeSegmentSource()

    first = factory.create(source, "e1", "r1", 10, 5)
    second = factory.create(source, "e1", "r1", 10, 5)

    assert first is not second
    assert first.get_segment(0, 10) == second.get_segment(0, 10)


def test_bridge_delegates_to_injected_factory():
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


def test_bridge_without_factory_returns_none():
    bridge = Bridge.__new__(Bridge)
    bridge._ott_segment_provider_factory = None

    assert bridge._make_ott_segment_provider(object(), "e1", "r1", 10, 5) is None


def test_bridge_no_longer_references_integration():
    src = (REPO_ROOT / "src/backend/presentation/bridge.py").read_text(encoding="utf-8")
    assert "from src.backend.integration" not in src
    assert "from ..integration" not in src
    assert "ott_segment_provider_cls" not in src


def test_main_and_container_wire_factory():
    main_src = (REPO_ROOT / "main.py").read_text(encoding="utf-8")
    assert (
        "ott_segment_provider_factory=adapters.ott_segment_provider_factory" in main_src
    )
    container_src = (REPO_ROOT / "src/backend/config/container.py").read_text(
        encoding="utf-8"
    )
    assert "ott_segment_provider_factory=OttSegmentProviderFactory()" in container_src
    assert "ott_segment_provider_cls" not in container_src
    assert "ott_segment_provider_cls" not in main_src
