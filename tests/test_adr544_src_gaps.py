"""ADR-544：src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口。

覆盖：TrainerService 的 set_segment / 空组洗牌 / 保存进度 OSError
吞掉、char_daily_transfer 的 daily_detail_from_dict 严格校验拒收、
FileTrainerRepository 的列表容错 / 进度回退 / 空词库 / 循环回边、
SqliteCharStatsRepository 的 close 空操作 / 未知排序回退 /
recent_days 过滤 / 空批量保存、LlmTextProvider 的 max_chars 配置与
Responses/Anthropic 流式跳块。生产代码一字未动。
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from random import Random
from unittest.mock import MagicMock

import pytest

from src.backend.domain.services.char_daily_transfer import (
    MAX_DAILY_DETAIL_ENTRIES,
    daily_detail_from_dict,
)
from src.backend.domain.services.trainer_service import TrainerService
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.llm_text_provider import LlmTextProvider
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.dto.trainer import TrainerLexicon
from src.backend.models.entity.char_stat import CharStat


# --- TrainerService：最小假仓储 ---


class _FakeTrainerRepository:
    def __init__(self, *, raise_on_save: bool = False) -> None:
        self.lexicons = {
            "words": TrainerLexicon(
                trainer_id="words",
                title="词库",
                mode="fixed",
                groups=(("一", "二"), ("三", "四"), ("五",)),
                group_size=2,
            ),
            "empty": TrainerLexicon(
                trainer_id="empty",
                title="空库",
                mode="fixed",
                groups=(),
                group_size=2,
            ),
        }
        self.progress: dict[str, int] = {}
        self.saved: list[tuple[str, int]] = []
        self._raise_on_save = raise_on_save

    def load_lexicon(self, trainer_id: str, group_size: int) -> TrainerLexicon:
        lexicon = self.lexicons[trainer_id]
        return TrainerLexicon(
            trainer_id=lexicon.trainer_id,
            title=lexicon.title,
            mode=lexicon.mode,
            groups=lexicon.groups,
            group_size=group_size,
        )

    def save_current_segment(self, trainer_id: str, segment_index: int) -> bool:
        # ADR-684：仓储暂存降级返回 False，不再抛 OSError
        if self._raise_on_save:
            return False
        self.progress[trainer_id] = segment_index
        self.saved.append((trainer_id, segment_index))
        return True

    def load_current_segment(self, trainer_id: str) -> int | None:
        return self.progress.get(trainer_id)


def test_set_segment_jumps_to_given_index() -> None:
    service = TrainerService(repository=_FakeTrainerRepository(), randomizer=Random(0))
    service.load_trainer("words", group_size=2)

    segment = service.set_segment(2)

    assert segment.index == 2
    assert segment.content == "三四"


def test_set_segment_clamps_out_of_range_index() -> None:
    service = TrainerService(repository=_FakeTrainerRepository(), randomizer=Random(0))
    service.load_trainer("words", group_size=2)

    assert service.set_segment(99).index == 3
    assert service.set_segment(0).index == 1


def test_shuffle_current_group_with_empty_groups_is_noop() -> None:
    service = TrainerService(repository=_FakeTrainerRepository(), randomizer=Random(0))
    service.load_trainer("empty", group_size=2)

    segment = service.shuffle_current_group()

    assert segment.content == ""
    assert segment.total == 1


def test_save_progress_degrades_when_save_fails() -> None:
    service = TrainerService(
        repository=_FakeTrainerRepository(raise_on_save=True),
        randomizer=Random(0),
    )

    segment = service.load_trainer("words", group_size=2)

    assert segment.index == 1
    assert segment.content == "一二"


# --- char_daily_transfer：daily_detail_from_dict 严格校验拒收 ---


def _valid_entry(**overrides: object) -> dict:
    entry: dict[str, object] = {
        "day": "2026-10-01",
        "ch": "的",
        "charCount": 10,
        "errorCharCount": 1,
        "totalMs": 1000.0,
        "minMs": 50.0,
        "maxMs": 200.0,
    }
    entry.update(overrides)
    return entry


def _valid_payload(entries: list) -> dict:
    return {
        "kind": "daily-detail",
        "schema_version": 1,
        "start_day": "2026-10-01",
        "end_day": "2026-10-31",
        "entries": entries,
    }


def test_from_dict_rejects_non_dict_payload() -> None:
    with pytest.raises(ValueError, match="must be a JSON object"):
        daily_detail_from_dict(["not", "a", "dict"])


def test_from_dict_rejects_entries_over_limit() -> None:
    payload = _valid_payload([{} for _ in range(MAX_DAILY_DETAIL_ENTRIES + 1)])

    with pytest.raises(ValueError, match="exceeding the limit"):
        daily_detail_from_dict(payload)


def test_from_dict_rejects_non_dict_entry() -> None:
    payload = _valid_payload(["not-a-dict"])

    with pytest.raises(ValueError, match="must be an object"):
        daily_detail_from_dict(payload)


def test_from_dict_rejects_entry_with_invalid_day() -> None:
    payload = _valid_payload([_valid_entry(day="2026-13-01")])

    with pytest.raises(ValueError, match="has invalid day"):
        daily_detail_from_dict(payload)


def test_from_dict_rejects_entry_with_multi_char_ch() -> None:
    payload = _valid_payload([_valid_entry(ch="ab")])

    with pytest.raises(ValueError, match="has invalid ch"):
        daily_detail_from_dict(payload)


def test_from_dict_rejects_negative_error_count() -> None:
    payload = _valid_payload([_valid_entry(errorCharCount=-1)])

    with pytest.raises(ValueError, match="has invalid errorCharCount"):
        daily_detail_from_dict(payload)


def test_from_dict_rejects_non_finite_total_ms() -> None:
    payload = _valid_payload([_valid_entry(totalMs=float("inf"))])

    with pytest.raises(ValueError, match="has invalid totalMs"):
        daily_detail_from_dict(payload)


# --- FileTrainerRepository：列表容错 / 进度回退 / 空词库 / 循环回边 ---


def test_list_trainers_skips_undecodable_file(tmp_path: Path) -> None:
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    (trainer_dir / "good.txt").write_text("一\n二\n", encoding="utf-8")
    (trainer_dir / "bad.txt").write_bytes(b"\xff\n")
    repository = FileTrainerRepository(trainer_dir)

    trainers = repository.list_trainers()

    assert [item.trainer_id for item in trainers] == ["good"]


def test_load_current_segment_returns_none_for_non_int_value(
    tmp_path: Path,
) -> None:
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    progress_file = trainer_dir / FileTrainerRepository.PROGRESS_FILENAME
    progress_file.write_text(
        json.dumps({"t1": {"current_segment": "2"}}), encoding="utf-8"
    )
    repository = FileTrainerRepository(trainer_dir)

    assert repository.load_current_segment("t1") is None


def test_list_trainers_returns_empty_for_missing_dir(tmp_path: Path) -> None:
    repository = FileTrainerRepository(tmp_path / "no-such-dir")

    assert repository.list_trainers() == []


def test_load_lexicon_finds_second_file_in_sorted_order(tmp_path: Path) -> None:
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    (trainer_dir / "a.txt").write_text("甲\n乙\n", encoding="utf-8")
    (trainer_dir / "b.txt").write_text("丙\n丁\n", encoding="utf-8")
    repository = FileTrainerRepository(trainer_dir)

    lexicon = repository.load_lexicon("b", group_size=2)

    assert lexicon.groups == (("丙", "丁"),)


def test_load_lexicon_returns_empty_fixed_groups_for_blank_file(
    tmp_path: Path,
) -> None:
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    (trainer_dir / "blank.txt").write_text("\n\n   \n", encoding="utf-8")
    repository = FileTrainerRepository(trainer_dir)

    lexicon = repository.load_lexicon("blank", group_size=2)

    assert lexicon.groups == ()
    assert lexicon.mode == "fixed"


def test_load_current_segment_returns_none_for_non_dict_progress(
    tmp_path: Path,
) -> None:
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    progress_file = trainer_dir / FileTrainerRepository.PROGRESS_FILENAME
    progress_file.write_text(json.dumps([1, 2]), encoding="utf-8")
    repository = FileTrainerRepository(trainer_dir)

    assert repository.load_current_segment("t1") is None


# --- SqliteCharStatsRepository：close 空操作 / 未知排序 / 日期过滤 / 空批量 ---


def _repo(tmp_path: Path, name: str = "stats.db") -> SqliteCharStatsRepository:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    repo.init_db()
    return repo


def test_close_without_connection_is_noop(tmp_path: Path) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "never-opened.db"))

    repo.close()

    assert repo._conn is None


def test_get_chars_by_sort_falls_back_to_error_rate_for_unknown_mode(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    repo.save(CharStat(char="甲", char_count=10, error_char_count=5))
    repo.save(CharStat(char="乙", char_count=100, error_char_count=1))

    chars = repo.get_chars_by_sort("bogus")

    assert [stat.char for stat in chars] == ["甲", "乙"]


def test_get_chars_by_sort_filters_by_recent_days(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    now = datetime.now()
    recent = now.strftime("%Y-%m-%d %H:%M:%S")
    old = (now - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    repo.save(CharStat(char="近", char_count=10, error_char_count=1, last_seen=recent))
    repo.save(CharStat(char="旧", char_count=10, error_char_count=1, last_seen=old))

    chars = repo.get_chars_by_sort("error_rate", None, 10, recent_days=1)

    assert [stat.char for stat in chars] == ["近"]


def test_save_batch_with_empty_list_creates_no_database(tmp_path: Path) -> None:
    db_path = tmp_path / "no-such-dir" / "stats.db"
    repo = SqliteCharStatsRepository(db_path=str(db_path))

    repo.save_batch([])

    assert not db_path.exists()


# --- LlmTextProvider：max_chars 配置与 Responses/Anthropic 流式跳块 ---


def _build_provider(
    api_format: str = "openai_chat", model: str = "deepseek-chat"
) -> tuple[LlmTextProvider, MagicMock]:
    api_client = MagicMock()
    return LlmTextProvider(
        api_client=api_client,
        api_key_provider=lambda: "test-key",
        base_url="https://api.example.com",
        model=model,
        api_format=api_format,
        max_chars=200,
    ), api_client


def test_max_chars_property_returns_configured_value() -> None:
    provider, _ = _build_provider()

    assert provider.max_chars == 200


def test_update_config_changes_max_chars() -> None:
    provider, _ = _build_provider()

    provider.update_config(max_chars=500)

    assert provider.max_chars == 500


def test_stream_openai_response_skips_non_delta_event() -> None:
    provider, api_client = _build_provider("openai_response")
    api_client.stream.return_value = iter(
        [
            json.dumps({"type": "response.created"}),
            json.dumps({"type": "response.output_text.delta", "delta": "你"}),
        ]
    )

    chunks = list(provider.generate_text_stream(["你"]))

    assert chunks == ["你"]


def test_stream_openai_response_skips_invalid_json_chunk() -> None:
    provider, api_client = _build_provider("openai_response")
    api_client.stream.return_value = iter(
        [
            "{not json",
            json.dumps({"type": "response.output_text.delta", "delta": "好"}),
        ]
    )

    chunks = list(provider.generate_text_stream(["好"]))

    assert chunks == ["好"]


def test_stream_anthropic_skips_non_text_delta() -> None:
    provider, api_client = _build_provider("anthropic")
    api_client.stream.return_value = iter(
        [
            json.dumps(
                {
                    "type": "content_block_delta",
                    "delta": {"type": "thinking_delta", "thinking": "x"},
                }
            ),
            json.dumps(
                {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": "好"},
                }
            ),
        ]
    )

    chunks = list(provider.generate_text_stream(["好"]))

    assert chunks == ["好"]


def test_stream_openai_response_skips_empty_delta() -> None:
    provider, api_client = _build_provider("openai_response")
    api_client.stream.return_value = iter(
        [
            json.dumps({"type": "response.output_text.delta", "delta": ""}),
            json.dumps({"type": "response.output_text.delta", "delta": "你"}),
        ]
    )

    chunks = list(provider.generate_text_stream(["你"]))

    assert chunks == ["你"]


def test_stream_anthropic_skips_empty_text_delta() -> None:
    provider, api_client = _build_provider("anthropic")
    api_client.stream.return_value = iter(
        [
            json.dumps(
                {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": ""},
                }
            ),
            json.dumps(
                {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": "好"},
                }
            ),
        ]
    )

    chunks = list(provider.generate_text_stream(["好"]))

    assert chunks == ["好"]


def test_stream_anthropic_skips_invalid_json_chunk() -> None:
    provider, api_client = _build_provider("anthropic")
    api_client.stream.return_value = iter(
        [
            "{not json",
            json.dumps(
                {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": "测"},
                }
            ),
        ]
    )

    chunks = list(provider.generate_text_stream(["测"]))

    assert chunks == ["测"]
