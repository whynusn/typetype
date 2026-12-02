"""ADR-484：分片 Provider 类兜底下沉到 Port 工厂。

- 真实工厂：create_file 建可用文件 provider（含索引缓存预热）、
  create_in_memory 建可用内存 provider；每次 create 新建实例
- TextAdapter 只调注入的工厂（参数原样透传）；未注入返回 None，
  不再懒加载默认实现；TextSessionUseCase 的乱序经工厂建内存 provider，
  未注入时返回未乱序的自身
- 静态契约：text_adapter.py / text_session_usecase.py 不再引用
  integration 与两个实现类名；container.py 装配工厂
"""

from pathlib import Path
from unittest.mock import MagicMock

from src.backend.integration.file_segment_provider import FileSegmentProvider
from src.backend.integration.in_memory_segment_provider import (
    InMemorySegmentProvider,
)
from src.backend.integration.segment_provider_factory import SegmentProviderFactory
from src.backend.models.dto.text_session import TextKind
from src.backend.presentation.adapters.text_adapter import TextAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_factory_create_file_returns_working_provider(tmp_path):
    p = tmp_path / "sample.txt"
    p.write_text("你好世界", encoding="utf-8")

    provider = SegmentProviderFactory().create_file(str(p), small_file_threshold=100)

    assert isinstance(provider, FileSegmentProvider)
    assert provider.get_total_chars() == 4
    assert provider.get_segment(0, 2) == "你好"


def test_factory_create_file_warms_index_cache(tmp_path, monkeypatch):
    """预热分支：已有有效索引缓存时，create_file 读缓存（_index 在位）并回写。"""
    monkeypatch.setattr(
        "src.backend.integration.file_segment_provider.user_indexes_dir",
        lambda: tmp_path / "indexes",
    )
    p = tmp_path / "big.txt"
    p.write_text("测" * 250, encoding="utf-8")

    seed = FileSegmentProvider(str(p), small_file_threshold=100)
    assert seed.get_segment(0, 250) == "测" * 250
    seed.save_index_cache()
    cache_files = list((tmp_path / "indexes").glob("*.json"))
    assert len(cache_files) == 1

    provider = SegmentProviderFactory().create_file(str(p), small_file_threshold=100)

    # 未调 get_segment 即已从缓存载入索引（预热确实跑了 load_index_cache）
    assert len(provider._index) > 0
    assert provider.get_total_chars() == 250
    assert provider.get_segment(0, 3) == "测" * 3
    assert cache_files[0].exists()


def test_factory_create_in_memory_returns_working_provider():
    provider = SegmentProviderFactory().create_in_memory("abc")

    assert isinstance(provider, InMemorySegmentProvider)
    assert provider.get_total_chars() == 3
    assert provider.get_segment(1, 2) == "bc"


def test_factory_creates_fresh_instance_per_create(tmp_path):
    p = tmp_path / "sample.txt"
    p.write_text("你好世界", encoding="utf-8")
    factory = SegmentProviderFactory()

    first = factory.create_file(str(p), small_file_threshold=100)
    second = factory.create_file(str(p), small_file_threshold=100)
    mem_first = factory.create_in_memory("x")
    mem_second = factory.create_in_memory("x")

    assert first is not second
    assert mem_first is not mem_second


def test_adapter_delegates_to_injected_factory(tmp_path):
    from src.backend.config.runtime_config import RuntimeConfig

    calls: list = []

    class FakeFactory:
        def create_file(self, file_path, *, small_file_threshold):
            calls.append((file_path, small_file_threshold))
            return InMemorySegmentProvider("你好世界")

        def create_in_memory(self, text):
            return InMemorySegmentProvider(text)

    fake = FakeFactory()
    runtime_config = RuntimeConfig()
    adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=MagicMock(),
        local_text_loader=MagicMock(),
        segment_provider_factory=fake,
    )
    p = tmp_path / "sample.txt"
    p.write_text("你好世界", encoding="utf-8")

    built = adapter.buildFileTextSession(
        file_path=str(p),
        kind=TextKind.LOCAL_ARTICLE,
        identifier="a1",
        title="示例",
        version="v1",
        slice_size=2,
    )

    assert built is not None
    usecase, result = built
    assert result.content == "你好"
    assert calls == [(str(p), runtime_config.text_session.small_file_threshold)]
    # 工厂透传进 TextSessionUseCase，供后续乱序使用
    assert usecase._segment_provider_factory is fake

    # buildProviderTextSession 同样把工厂透传进新会话
    built2 = adapter.buildProviderTextSession(
        provider=InMemorySegmentProvider("甲乙丙丁"),
        kind=TextKind.LOCAL_ARTICLE,
        identifier="b1",
        title="示例二",
        version="v1",
        slice_size=2,
    )
    assert built2 is not None
    assert built2[0]._segment_provider_factory is fake


def test_adapter_without_factory_returns_none(tmp_path):
    from src.backend.config.runtime_config import RuntimeConfig

    adapter = TextAdapter(
        runtime_config=RuntimeConfig(),
        load_text_usecase=MagicMock(),
        local_text_loader=MagicMock(),
    )
    p = tmp_path / "sample.txt"
    p.write_text("你好世界", encoding="utf-8")

    assert (
        adapter.buildFileTextSession(
            file_path=str(p),
            kind=TextKind.LOCAL_ARTICLE,
            identifier="a1",
            title="示例",
            version="v1",
            slice_size=2,
        )
        is None
    )


def test_no_runtime_integration_import_in_adapter_and_usecase():
    for rel in (
        "src/backend/presentation/adapters/text_adapter.py",
        "src/backend/application/usecases/text_session_usecase.py",
    ):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "from src.backend.integration" not in src
        assert "from ...integration" not in src
        assert "from ..integration" not in src
        assert "file_segment_provider_cls" not in src
        assert "in_memory_provider_cls" not in src
        assert "FileSegmentProvider" not in src
        assert "InMemorySegmentProvider" not in src

    adapter_src = (
        REPO_ROOT / "src/backend/presentation/adapters/text_adapter.py"
    ).read_text(encoding="utf-8")
    # 索引缓存预热已随工厂下沉，Adapter 不再直接碰 provider 私有状态
    assert "load_index_cache" not in adapter_src
    assert "_index" not in adapter_src


def test_container_wires_factory():
    container_src = (REPO_ROOT / "src/backend/config/container.py").read_text(
        encoding="utf-8"
    )
    assert "segment_provider_factory=SegmentProviderFactory()" in container_src
    assert "file_segment_provider_cls" not in container_src
    assert "in_memory_provider_cls" not in container_src
