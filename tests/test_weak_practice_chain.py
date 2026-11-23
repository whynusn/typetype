from unittest.mock import MagicMock

from src.backend.application.usecases.generate_weak_practice_usecase import (
    GenerateWeakPracticeUseCase,
)
from src.backend.domain.services.weak_practice_service import WeakPracticeMaterial
from src.backend.models.entity.char_stat import CharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool
from src.backend.workers.weak_practice_worker import WeakPracticeWorker


def _stat(char: str) -> CharStat:
    return CharStat(char=char, char_count=10, error_char_count=5)


class TestUseCase:
    def test_generate_queries_weakest_then_builds_material(self):
        service = MagicMock()
        service.get_weakest_chars.return_value = [_stat("错"), _stat("字")]
        usecase = GenerateWeakPracticeUseCase(service)
        material = usecase.generate(n=2, repetitions_per_char=2, line_length=3, seed=9)
        service.get_weakest_chars.assert_called_once_with(2, "error_rate", None)
        assert material.counts == {"错": 2, "字": 2}
        assert material.total_chars == 4

    def test_generate_weighted_flag_reaches_service(self):
        # 加权开关经 UseCase 直达领域服务：同批字、错误率不同时遍数
        # 不再相等（_stat 默认错误率 50%，此处改写错误次数造差异）。
        from src.backend.models.entity.char_stat import CharStat

        service = MagicMock()
        service.get_weakest_chars.return_value = [
            CharStat(char="错", char_count=10, error_char_count=10),
            CharStat(char="字", char_count=10, error_char_count=0),
        ]
        usecase = GenerateWeakPracticeUseCase(service)
        material = usecase.generate(
            n=2, repetitions_per_char=4, weighted_repetitions=True
        )
        assert material.counts == {"错": 4, "字": 2}


class TestWorker:
    def test_generate_returns_dict(self):
        usecase = MagicMock()
        usecase.generate.return_value = WeakPracticeMaterial(
            lines=("错字",), chars=("错", "字"), counts={"错": 1, "字": 1}
        )
        worker = WeakPracticeWorker(usecase, n=2)
        data = worker._generate()
        assert data["text"] == "错字"
        assert data["totalChars"] == 2
        usecase.generate.assert_called_once()

    def test_generate_passes_weighted_flag(self):
        usecase = MagicMock()
        usecase.generate.return_value = WeakPracticeMaterial(
            lines=("错字",), chars=("错", "字"), counts={"错": 1, "字": 1}
        )
        worker = WeakPracticeWorker(usecase, n=2, weighted_repetitions=True)
        worker._generate()
        assert usecase.generate.call_args.kwargs["weighted_repetitions"] is True


class TestAdapter:
    def test_no_service_emits_empty_material(self):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        emitted: list[dict] = []
        adapter.weakPracticeGenerated.connect(emitted.append)
        adapter.generateWeakPractice()
        assert emitted == [
            {
                "text": "",
                "lines": [],
                "chars": [],
                "counts": {},
                "totalChars": 0,
                "repetitionsPerChar": 5,
                "lineLength": 20,
                "weightedRepetitions": False,
            }
        ]

    def test_generated_handler_forwards_payload(self):
        adapter = CharStatsAdapter(char_stats_service=MagicMock())
        adapter._thread_pool = SyncThreadPool()
        emitted: list[dict] = []
        adapter.weakPracticeGenerated.connect(emitted.append)
        adapter._on_weak_practice_generated({"text": "错字"})
        assert emitted == [{"text": "错字"}]

    def test_failed_handler_emits_failure_signal(self):
        # Phase 5-part4：失败此前只写日志，QML generating 永不复位。
        adapter = CharStatsAdapter(char_stats_service=MagicMock())
        adapter._thread_pool = SyncThreadPool()
        emitted: list[str] = []
        adapter.weakPracticeFailed.connect(emitted.append)
        adapter._on_weak_practice_failed("生成薄弱字练习失败：数据库不可用")
        assert emitted == ["生成薄弱字练习失败：数据库不可用"]
