"""ADR-709：练单器/本地文章当前段进度文件读回形状收口测试。

进度文件毒化（手改/同步写坏）：bool/负数/巨数段号原样返回、
条目未知字段与超长键/海量幽灵条目随 flush 写回驻留。
"""

import json
from pathlib import Path

from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.utils.segment_progress import (
    MAX_PROGRESS_ENTRIES,
    MAX_SEGMENT_INDEX,
    clean_segment_index,
    clean_segment_progress,
)


def _write(path: Path, data: object) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def test_clean_segment_index_rejects_bool_and_non_int() -> None:
    assert clean_segment_index(True) is None
    assert clean_segment_index(False) is None
    assert clean_segment_index(3.0) is None
    assert clean_segment_index("7") is None
    assert clean_segment_index([1]) is None
    assert clean_segment_index(None) is None


def test_clean_segment_index_clamps_range() -> None:
    assert clean_segment_index(-5) == 1
    assert clean_segment_index(0) == 1
    assert clean_segment_index(3) == 3
    assert clean_segment_index(10**4000) == MAX_SEGMENT_INDEX


def test_clean_progress_drops_unknown_fields_and_bad_entries() -> None:
    cleaned = clean_segment_progress(
        {
            "ok": {"current_segment": 2, "junk": {"nested": ["x" * 1000]}},
            "boolseg": {"current_segment": True},
            "container": {"current_segment": [1, 2]},
            "notdict": [1, 2, 3],
            "": {"current_segment": 1},
            "x" * 100_000: {"current_segment": 1},
        }
    )
    assert cleaned == {"ok": {"current_segment": 2}}


def test_clean_progress_caps_entry_count() -> None:
    data = {
        f"ghost{i}": {"current_segment": 1} for i in range(MAX_PROGRESS_ENTRIES + 50)
    }
    assert len(clean_segment_progress(data)) == MAX_PROGRESS_ENTRIES


def test_clean_progress_non_dict_returns_empty() -> None:
    assert clean_segment_progress([1, 2]) == {}
    assert clean_segment_progress("x") == {}
    assert clean_segment_progress(None) == {}


def test_trainer_poisoned_progress_heals_on_flush(tmp_path: Path) -> None:
    progress = tmp_path / FileTrainerRepository.PROGRESS_FILENAME
    _write(
        progress,
        {
            "boolseg": {"current_segment": True},
            "negseg": {"current_segment": -5},
            "extra": {"current_segment": 2, "junk": "y" * 100_000},
            "x" * 100_000: {"current_segment": 1},
        },
    )
    repo = FileTrainerRepository(tmp_path)
    assert repo.load_current_segment("boolseg") is None
    assert repo.load_current_segment("negseg") == 1
    assert repo.save_current_segment("real", 3) is True
    after = json.loads(progress.read_text(encoding="utf-8"))
    assert after == {
        "negseg": {"current_segment": 1},
        "extra": {"current_segment": 2},
        "real": {"current_segment": 3},
    }


def test_article_poisoned_progress_heals_on_flush(tmp_path: Path) -> None:
    progress = tmp_path / FileLocalArticleRepository.PROGRESS_FILENAME
    _write(
        progress,
        {
            "a": {"current_segment": False},
            "b": {"current_segment": 10**100, "pad": "z" * 100_000},
        },
    )
    repo = FileLocalArticleRepository(tmp_path)
    assert repo.load_current_segment("a") is None
    assert repo.load_current_segment("b") == MAX_SEGMENT_INDEX
    assert repo.save_current_segment("c", 4) is True
    after = json.loads(progress.read_text(encoding="utf-8"))
    assert after == {
        "b": {"current_segment": MAX_SEGMENT_INDEX},
        "c": {"current_segment": 4},
    }


def test_save_side_rejects_poisoned_segment_and_long_id(tmp_path: Path) -> None:
    repo = FileTrainerRepository(tmp_path)
    assert repo.save_current_segment("b", True) is True  # type: ignore[arg-type]
    assert repo.load_current_segment("b") is None
    assert repo.save_current_segment("n", -9) is True
    assert repo.load_current_segment("n") == 1
    assert repo.save_current_segment("x" * 100_000, 2) is True
    progress = tmp_path / FileTrainerRepository.PROGRESS_FILENAME
    after = json.loads(progress.read_text(encoding="utf-8"))
    assert after == {"n": {"current_segment": 1}}


def test_legit_progress_round_trips_unchanged(tmp_path: Path) -> None:
    repo = FileLocalArticleRepository(tmp_path)
    assert repo.save_current_segment("article-1", 3) is True
    assert FileLocalArticleRepository(tmp_path).load_current_segment("article-1") == 3
    progress = tmp_path / FileLocalArticleRepository.PROGRESS_FILENAME
    assert json.loads(progress.read_text(encoding="utf-8")) == {
        "article-1": {"current_segment": 3}
    }
