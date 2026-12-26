"""ADR-677: 物化放大收口测试。

练单器 variable 逐字物化 / fixed 满屏单字行条目上限、列表计数
与预览不物化、日历史逐日展开跨度上限（共享区间校验不受影响）、
session 不双持词库。
"""

from datetime import date, timedelta
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_report import (
    MAX_DAILY_HISTORY_DAYS,
    build_daily_char_history,
    check_day_range,
)
from src.backend.domain.services.trainer_service import TrainerService
from src.backend.integration import file_trainer_repository as trainer_repo_module
from src.backend.integration.file_trainer_repository import FileTrainerRepository


def _repo(tmp_path: Path, files: dict[str, str]) -> FileTrainerRepository:
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    for name, content in files.items():
        (trainer_dir / f"{name}.txt").write_text(content, encoding="utf-8")
    return FileTrainerRepository(trainer_dir)


# A. 日历史逐日展开跨度上限
def test_a1_daily_history_over_span_cap_rejected() -> None:
    with pytest.raises(ValueError, match="exceeds"):
        build_daily_char_history([], "的", "0001-01-01", "9999-12-31")


def test_a2_daily_history_at_span_cap_ok() -> None:
    start = date(2020, 1, 1)
    end = start + timedelta(days=MAX_DAILY_HISTORY_DAYS - 1)
    result = build_daily_char_history([], "的", start.isoformat(), end.isoformat())
    assert result["days_in_range"] == MAX_DAILY_HISTORY_DAYS
    assert len(result["series"]) == MAX_DAILY_HISTORY_DAYS


def test_a3_shared_range_check_still_allows_large_span() -> None:
    # 删除 / 汇总 / 榜单大区间合法，只封展开面
    assert check_day_range("0001-01-01", "9999-12-31") == (
        "0001-01-01",
        "9999-12-31",
    )


# B. 练单器条目上限
def test_b1_variable_over_item_cap_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(trainer_repo_module, "MAX_TRAINER_ITEMS", 10)
    repo = _repo(tmp_path, {"字表": "一二三四五六七八九十甲"})
    with pytest.raises(ValueError, match="exceeds"):
        repo.load_lexicon("字表", group_size=5)


def test_b2_variable_at_item_cap_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(trainer_repo_module, "MAX_TRAINER_ITEMS", 10)
    repo = _repo(tmp_path, {"字表": "一二三四五六七八九十"})
    lexicon = repo.load_lexicon("字表", group_size=5)
    assert lexicon.mode == "variable"
    assert sum(len(group) for group in lexicon.groups) == 10


def test_b3_fixed_over_line_cap_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(trainer_repo_module, "MAX_TRAINER_ITEMS", 3)
    repo = _repo(tmp_path, {"words": "a\nb\nc\nd\n"})
    with pytest.raises(ValueError, match="exceeds"):
        repo.load_lexicon("words", group_size=2)


def test_b4_list_counts_oversized_without_materializing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(trainer_repo_module, "MAX_TRAINER_ITEMS", 3)
    repo = _repo(tmp_path, {"words": "a\nb\nc\nd\ne\n", "字表": "一二三四五"})
    items = {item.trainer_id: item.entry_count for item in repo.list_trainers()}
    assert items == {"words": 5, "字表": 1}


# C. 预览不物化、截断、与旧口径一致
def test_c1_preview_variable_strips_and_joins(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"字表": " 一二三四五 \n六七八九十\n"})
    assert repo.load_preview("字表") == "一二三四五\n六七八九十"


def test_c2_preview_fixed_keeps_lines(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"words": "apple\nbanana\n"})
    assert repo.load_preview("words") == "apple\nbanana"


def test_c3_preview_truncates_to_max_chars(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"字表": "字" * 100})
    preview = repo.load_preview("字表", max_chars=10)
    assert preview == "字" * 10


def test_c4_preview_oversized_lexicon_still_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(trainer_repo_module, "MAX_TRAINER_ITEMS", 10)
    repo = _repo(tmp_path, {"字表": "一二三四五六七八九十甲乙丙"})
    assert repo.load_preview("字表", max_chars=5) == "一二三四五"
    with pytest.raises(ValueError, match="exceeds"):
        repo.load_lexicon("字表", group_size=5)


def test_c5_preview_unknown_and_empty(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"blank": "\n\n"})
    assert repo.load_preview("blank") == ""
    with pytest.raises(FileNotFoundError):
        repo.load_preview("missing")


def test_c6_preview_multiline_truncation_boundary(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"words": "aaaa\nbbbb\ncccc\n"})
    assert repo.load_preview("words", max_chars=9) == "aaaa\nbbbb"
    assert repo.load_preview("words", max_chars=11) == "aaaa\nbbbb\nc"


# D. session 不双持词库
def test_d1_session_keeps_metadata_not_lexicon(tmp_path: Path) -> None:
    repo = _repo(tmp_path, {"字表": "一二三四五\n六七八九十"})
    service = TrainerService(repo)
    segment = service.load_trainer("字表", group_size=5)
    assert segment.content == "一二三四五"
    assert service._session is not None
    assert not hasattr(service._session, "lexicon")
    assert service.next_segment().content == "六七八九十"
