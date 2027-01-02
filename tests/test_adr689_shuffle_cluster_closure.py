"""ADR-689 收口：乱序面全走字素簇单点。

ADR-659 只收了分片片内乱序与 TextSessionUseCase 全文乱序，
漏了三处：typing_adapter.shuffle_and_prepare 与 bridge
setupSliceMode 全文乱序按码点 ``list(text)``（后者还在 NFC
之前执行，NFD 组合符拆散后救不回），自定义文本面板 QML
``split('')`` 按 UTF-16 码元（星平面字代理对拆散、孤立
代理无法输入）。探针：含 q+U+0301/ZWJ/国旗文本旧口径
200/200 拆簇，QML 口径 200/200 产孤立代理。本文件锁死
``shuffle_text_clusters`` 单点与三处接线，并保证无簇文本
同 seed 排列与旧口径逐字一致（分片进度 seed 复现不变）。
"""

import random
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QGuiApplication

from src.backend.application.session_context import TypingSessionContext
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.segment_provider_factory import (
    SegmentProviderFactory,
)
from src.backend.models.dto.fetched_text import FetchedText
from src.backend.presentation.adapters.char_stats_adapter import (
    CharStatsAdapter,
)
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.bridge import Bridge
from src.backend.utils.text_normalize import (
    grapheme_clusters,
    shuffle_text_clusters,
)

Q_ACUTE = "q\u0301"  # 不可组合序列
FAMILY = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
FLAG = "\U0001f1e8\U0001f1f3"
MIXED = f"中文{Q_ACUTE}打字{FAMILY}练习{FLAG}结束"


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QGuiApplication.instance() or QGuiApplication([])
    yield app


def _assert_clusters_intact(shuffled: str, original: str) -> None:
    assert sorted(grapheme_clusters(shuffled)) == sorted(grapheme_clusters(original))
    assert not any(0xD800 <= ord(c) <= 0xDFFF for c in shuffled)


def test_helper_keeps_clusters_intact_many_seeds():
    for seed in range(100):
        shuffled = shuffle_text_clusters(MIXED, random.Random(seed))
        _assert_clusters_intact(shuffled, MIXED)
        assert Q_ACUTE in shuffled
        assert FAMILY in shuffled
        assert FLAG in shuffled


def test_helper_nfd_input_normalized_before_shuffle():
    nfd = "cafe\u0301" + "中文练习打字"  # é 的 NFD 形
    for seed in range(50):
        shuffled = shuffle_text_clusters(nfd, random.Random(seed))
        assert "\u00e9" in shuffled  # 已 NFC 合成，不再是 e + 组合符
        assert "\u0301" not in shuffled


def test_helper_plain_text_seed_matches_legacy_codepoint_shuffle():
    # 无簇文本：同 seed 排列与旧 list(text) 口径逐字一致，
    # 已保存的分片进度 shuffle_seed 复现不受影响
    text = "天地玄黄宇宙洪荒日月盈昃辰宿列张"
    for seed in (0, 1, 42, 2**31 - 1):
        legacy = list(text)
        random.Random(seed).shuffle(legacy)
        assert shuffle_text_clusters(text, random.Random(seed)) == "".join(legacy)


def test_helper_empty_and_single_cluster():
    assert shuffle_text_clusters("") == ""
    assert shuffle_text_clusters(FAMILY) == FAMILY


def _make_typing_adapter() -> tuple[TypingAdapter, TypingService]:
    service = TypingService(
        char_stats_service=CharStatsService(repository=NoopCharStatsRepository())
    )
    adapter = TypingAdapter(typing_service=service, score_gateway=MagicMock())
    return adapter, service


def test_shuffle_and_prepare_keeps_clusters_intact():
    adapter, service = _make_typing_adapter()
    service.set_plain_doc(MIXED)
    service.set_text_title("T")
    for _ in range(30):
        result = adapter.shuffle_and_prepare()
        assert result is not None
        shuffled, title = result
        _assert_clusters_intact(shuffled, MIXED)
        assert title == "T"


def _make_bridge() -> Bridge:
    char_stats_service = CharStatsService(repository=NoopCharStatsRepository())
    typing_service = TypingService(char_stats_service=char_stats_service)
    runtime_config = MagicMock(spec=RuntimeConfig)
    runtime_config.default_text_source_key = "builtin_demo"
    text_gateway = MagicMock()
    text_gateway.load_from_plan.return_value = (
        True,
        FetchedText(content="test", text_id=1, title="t"),
        "",
    )
    text_adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=LoadTextUseCase(
            text_gateway=text_gateway, clipboard_reader=MagicMock()
        ),
        segment_provider_factory=SegmentProviderFactory(),
    )
    typing_adapter = TypingAdapter(
        typing_service=typing_service, score_gateway=MagicMock()
    )
    typing_adapter._session_context = TypingSessionContext()
    return Bridge(
        typing_adapter=typing_adapter,
        text_adapter=text_adapter,
        char_stats_adapter=CharStatsAdapter(char_stats_service=char_stats_service),
        key_listener=None,
    )


def test_bridge_shuffle_text_slot_keeps_clusters_intact():
    bridge = _make_bridge()
    for _ in range(30):
        _assert_clusters_intact(bridge.shuffleText(MIXED), MIXED)
    assert bridge.shuffleText("") == ""


def test_setup_slice_mode_full_shuffle_seed_reproducible_and_intact():
    # 全文乱序 + 保存的 seed 复现：同一 seed 两次载入得同一
    # 排列，且簇完整（旧口径在 NFC 前按码点拆 NFD 组合符）
    nfd_mixed = "cafe\u0301" + MIXED + "天地玄黄宇宙洪荒"
    results = []
    for _ in range(2):
        bridge = _make_bridge()
        bridge._coordinator.pending_slice_params["full_shuffle"] = True
        bridge.setupSliceMode(
            nfd_mixed,
            5,
            1,
            0,
            0,
            0,
            1,
            "retype",
            restored_progress='{"shuffle_seed": 42}',
        )
        session = bridge._typing_adapter._session_context
        results.append(session._slice_text)
    assert results[0] == results[1]
    assert "\u00e9" in results[0]
    assert Q_ACUTE in results[0]
    assert FAMILY in results[0]
    assert FLAG in results[0]


def test_qml_custom_text_shuffle_routes_through_bridge():
    qml = (
        Path(__file__).resolve().parents[1] / "src/qml/typing/TextLoadPanel.qml"
    ).read_text(encoding="utf-8")
    assert "appBridge.shuffleText(t)" in qml
    assert "split('')" not in qml.replace("JS split('')", "")
