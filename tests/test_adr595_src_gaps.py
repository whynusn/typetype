"""ADR-595: file_local_article_repository.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 file_local_article_repository.py 的剩余分支。
缺口来源：ADR-594 轮全量覆盖报告（file_local_article_repository.py 72%，
168 句 / 38 缺失 / 14 未走完弧），为全仓 src/ 缺失最多。分类结论（本轮实测）：
全部可测，无平台/网络残留——缺失集中在 delete/rename 两个整方法未被调用、
_read_article_segment 的多块（64 KiB）分片路径、resolve/未知 id 守卫与
_read_progress 的非 dict JSON；分片路径用 200_000 字 ASCII 文件驱动
（_iter_text_file 每块 65_536 字），直接调用私有方法只用于取不到的
防御性 break（length=0）。
分组：A __init__ bundled、 B 未知 id 抛错、 C 分片守卫与空文件、
D 多块分片、 E resolve_article_path、 F load_current_segment、
G make_article_id、 H _article_paths、 I delete_article、 J rename_article。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)

CHUNK = 64 * 1024


def _big_content(n: int = 200_000) -> str:
    """位置可验证的长文：content[i] == str(i % 10)。"""
    return "".join(str(i % 10) for i in range(n))


def _write_article(article_dir: Path, name: str, content: str) -> Path:
    path = article_dir / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


# ---------------------------------------------------------------- A: __init__


def test_a1_bundled_source_dir_missing_leaves_bundled_names_empty(
    tmp_path: Path,
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    _write_article(article_dir, "a.txt", "正文")
    repository = FileLocalArticleRepository(
        article_dir, bundled_source_dir=tmp_path / "no-such-dir"
    )

    assert repository._bundled_names == set()
    assert [item.title for item in repository.list_articles()] == ["a"]


def test_a2_bundled_source_dir_marks_matching_name_bundled(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    bundled_dir = tmp_path / "bundled"
    article_dir.mkdir()
    bundled_dir.mkdir()
    _write_article(article_dir, "bundled.txt", "正文")
    _write_article(article_dir, "other.txt", "正文")
    _write_article(bundled_dir, "bundled.txt", "正文")
    repository = FileLocalArticleRepository(article_dir, bundled_source_dir=bundled_dir)

    items = {item.title: item for item in repository.list_articles()}

    assert items["bundled"].is_bundled is True
    assert items["other"].is_bundled is False


# ------------------------------------------------------- B: 未知 id 抛错


def test_b1_get_article_unknown_id_raises(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)

    with pytest.raises(FileNotFoundError, match="unknown article_id"):
        repository.get_article("missing")


def test_b2_load_article_segment_unknown_id_raises(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)

    with pytest.raises(FileNotFoundError, match="unknown article_id"):
        repository.load_article_segment("missing", 0, 5)


def test_b3_count_article_chars_unknown_id_raises(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)

    with pytest.raises(FileNotFoundError, match="unknown article_id"):
        repository.count_article_chars("missing")


# --------------------------------------------- C: 分片守卫与空文件/越界


def test_c1_load_article_segment_negative_start_returns_empty(
    tmp_path: Path,
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    _write_article(article_dir, "a.txt", "甲乙丙丁")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.load_article_segment(article_id, -1, 3) == ""


def test_c2_load_article_segment_non_positive_length_returns_empty(
    tmp_path: Path,
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    _write_article(article_dir, "a.txt", "甲乙丙丁")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.load_article_segment(article_id, 0, 0) == ""
    assert repository.load_article_segment(article_id, 1, -5) == ""


def test_c3_load_article_segment_empty_file_returns_empty(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    _write_article(article_dir, "empty.txt", "")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("empty.txt")

    assert repository.load_article_segment(article_id, 0, 5) == ""


def test_c4_load_article_segment_start_beyond_eof_returns_empty(
    tmp_path: Path,
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    _write_article(article_dir, "a.txt", "abc")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.load_article_segment(article_id, 10, 5) == ""


# ---------------------------------------------------------- D: 多块分片


def test_d1_segment_skips_whole_chunk_then_partial_skip(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    content = _big_content()
    _write_article(article_dir, "big.txt", content)
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("big.txt")

    assert (
        repository.load_article_segment(article_id, 70_000, 10)
        == content[70_000:70_010]
    )


def test_d2_segment_take_spans_chunks(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    content = _big_content()
    _write_article(article_dir, "big.txt", content)
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("big.txt")

    assert repository.load_article_segment(article_id, 0, 100_000) == content[:100_000]


def test_d3_segment_start_exactly_at_chunk_boundary(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    content = _big_content()
    _write_article(article_dir, "big.txt", content)
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("big.txt")

    assert (
        repository.load_article_segment(article_id, CHUNK, 10)
        == content[CHUNK : CHUNK + 10]
    )


def test_d4_private_segment_zero_length_takes_defensive_break(
    tmp_path: Path,
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    path = _write_article(article_dir, "a.txt", "甲乙丙丁")
    repository = FileLocalArticleRepository(article_dir)

    # 公共入口 length<=0 会提前返回 ""；私有方法自身的防御性 break
    # （remaining_take<=0）只能直接调用才走到。
    assert repository._read_article_segment(path, 0, 0) == ""


def test_d5_segment_tail_across_last_chunk_boundary(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    content = _big_content()
    _write_article(article_dir, "big.txt", content)
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("big.txt")

    assert (
        repository.load_article_segment(article_id, 199_990, 100) == content[199_990:]
    )


# ------------------------------------------------ E: resolve_article_path


def test_e1_resolve_article_path_unknown_id_returns_none(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)

    assert repository.resolve_article_path("missing") is None


def test_e2_resolve_article_path_returns_resolved_str(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    path = _write_article(article_dir, "a.txt", "正文")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.resolve_article_path(article_id) == str(path.resolve())


def test_e3_resolve_article_path_gone_file_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    repository = FileLocalArticleRepository(article_dir)
    monkeypatch.setattr(
        repository,
        "_path_for_article_id",
        lambda article_id: tmp_path / "ghost.txt",
    )

    assert repository.resolve_article_path("ghost") is None


# ---------------------------------------------- F: load_current_segment


def test_f0_load_current_segment_returns_saved_int(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    repository = FileLocalArticleRepository(article_dir)

    repository.save_current_segment("article-1", 3)

    assert repository.load_current_segment("article-1") == 3


def test_f1_load_current_segment_non_int_returns_none(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    (article_dir / ".typetype_progress.json").write_text(
        json.dumps({"article-1": {"current_segment": "3"}}), encoding="utf-8"
    )
    repository = FileLocalArticleRepository(article_dir)

    assert repository.load_current_segment("article-1") is None


def test_f2_load_current_segment_non_dict_progress_returns_none(
    tmp_path: Path,
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    (article_dir / ".typetype_progress.json").write_text(
        json.dumps([1, 2, 3]), encoding="utf-8"
    )
    repository = FileLocalArticleRepository(article_dir)

    assert repository.load_current_segment("article-1") is None


# ---------------------------------------------------- G: make_article_id


def test_g1_make_article_id_empty_slug_falls_back_to_article(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)
    expected_digest = hashlib.sha1("!!!.txt".encode("utf-8")).hexdigest()[:12]

    assert repository.make_article_id("!!!.txt") == f"article-{expected_digest}"


def test_g2_make_article_id_exact_digest_and_lowercase_slug(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)
    expected_digest = hashlib.sha1("AbC dE.txt".encode("utf-8")).hexdigest()[:12]

    assert repository.make_article_id("AbC dE.txt") == f"abc-de-{expected_digest}"


# ------------------------------------------------------ H: _article_paths


def test_h1_missing_article_dir_lists_nothing(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path / "no-such-dir")

    assert repository._article_paths() == []
    assert repository.list_articles() == []


def test_h2_article_paths_sort_depth_first(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    _write_article(article_dir, "top.txt", "上")
    _write_article(article_dir, "sub/deep.txt", "深")
    repository = FileLocalArticleRepository(article_dir)

    assert [item.title for item in repository.list_articles()] == ["top", "deep"]


# ------------------------------------------------------ I: delete_article


def test_i1_delete_article_unknown_id_returns_false(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)

    assert repository.delete_article("missing") is False


def test_i2_delete_article_removes_file_without_progress(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    path = _write_article(article_dir, "a.txt", "正文")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.delete_article(article_id) is True
    assert not path.exists()
    assert repository.list_articles() == []


def test_i3_delete_article_removes_progress_entry(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    path = _write_article(article_dir, "a.txt", "正文")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")
    repository.save_current_segment(article_id, 2)

    assert repository.delete_article(article_id) is True
    assert not path.exists()
    progress = json.loads(
        (article_dir / ".typetype_progress.json").read_text(encoding="utf-8")
    )
    assert progress == {}


def test_i4_delete_article_gone_file_returns_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    repository = FileLocalArticleRepository(article_dir)
    monkeypatch.setattr(
        repository,
        "_path_for_article_id",
        lambda article_id: tmp_path / "ghost.txt",
    )

    assert repository.delete_article("ghost") is False


# ------------------------------------------------------ J: rename_article


def test_j1_rename_article_unknown_id_returns_false(tmp_path: Path) -> None:
    repository = FileLocalArticleRepository(tmp_path)

    assert repository.rename_article("missing", "new") is False


def test_j2_rename_article_target_exists_returns_false(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    first = _write_article(article_dir, "a.txt", "甲")
    second = _write_article(article_dir, "b.txt", "乙")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.rename_article(article_id, "b") is False
    assert first.read_text(encoding="utf-8") == "甲"
    assert second.read_text(encoding="utf-8") == "乙"


def test_j3_rename_article_same_title_succeeds(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    path = _write_article(article_dir, "a.txt", "正文")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.rename_article(article_id, "a") is True
    assert path.exists()
    assert repository.load_article_content(article_id) == "正文"


def test_j4_rename_article_moves_file_without_progress(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    old_path = _write_article(article_dir, "a.txt", "正文")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")

    assert repository.rename_article(article_id, "renamed") is True
    assert not old_path.exists()
    new_path = article_dir / "renamed.txt"
    assert new_path.read_text(encoding="utf-8") == "正文"
    new_id = repository.make_article_id("renamed.txt")
    assert repository.load_article_content(new_id) == "正文"


def test_j5_rename_article_migrates_progress_entry(tmp_path: Path) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    _write_article(article_dir, "a.txt", "正文")
    repository = FileLocalArticleRepository(article_dir)
    article_id = repository.make_article_id("a.txt")
    repository.save_current_segment(article_id, 2)

    assert repository.rename_article(article_id, "renamed") is True
    new_id = repository.make_article_id("renamed.txt")
    progress = json.loads(
        (article_dir / ".typetype_progress.json").read_text(encoding="utf-8")
    )
    # 既有行为锁定：先 del 旧 id 再 .get(旧 id, {})，新 id 的进度值恒为 {}，
    # 原保存的段落号在改名后丢失（见 ADR-595 已知局限，不在本轮改）。
    assert progress == {new_id: {}}


def test_j6_rename_article_gone_file_returns_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    repository = FileLocalArticleRepository(article_dir)
    monkeypatch.setattr(
        repository,
        "_path_for_article_id",
        lambda article_id: tmp_path / "ghost.txt",
    )

    assert repository.rename_article("ghost", "new") is False
