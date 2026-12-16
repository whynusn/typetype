"""ADR-686：本地文件身份 / 扩展名大小写收口。

探针背景：字提示导入 Scheme.TXT 报成功却列表为空、载入
FileNotFound（glob("*.txt") 在 Linux 区分大小写）；练单器
Words.TXT 与本地文章 Book.TXT 同样隐形；字体 A.ttf 在册时
添加 A.otf 放行双份同名条目，删除一份另一份同名复活。
"""

from pathlib import Path

import pytest

from src.backend.config import app_paths
from src.backend.integration.file_font_repository import FileFontRepository
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.file_ziti_repository import FileZitiRepository
from src.backend.utils.file_scan import dedupe_by_stem, paths_with_suffixes

REPO_ROOT = Path(__file__).resolve().parents[1]
_TTF = b"\x00\x01\x00\x00x"
_OTF = b"OTTOx"


def _skip_if_case_insensitive_fs(path: Path) -> None:
    """ADR-785：大小写变体双份共存的前提只在大小写敏感
    文件系统成立；APFS/NTFS 上后写直接覆盖先写，断言的
    是文件系统而非产品行为，跳过。"""
    probe = path / "CaseProbe.tmp"
    probe.write_text("x", encoding="utf-8")
    try:
        if (path / "caseprobe.tmp").exists():
            pytest.skip("case-insensitive filesystem: variants cannot coexist")
    finally:
        probe.unlink()


def test_paths_with_suffixes_case_insensitive_and_missing_dir(tmp_path):
    (tmp_path / "a.TXT").write_text("x", encoding="utf-8")
    (tmp_path / "b.txt").write_text("x", encoding="utf-8")
    (tmp_path / "c.md").write_text("x", encoding="utf-8")
    names = {p.name for p in paths_with_suffixes(tmp_path, {".txt"})}
    assert names == {"a.TXT", "b.txt"}
    assert paths_with_suffixes(tmp_path / "nope", {".txt"}) == []


def test_dedupe_by_stem_prefers_lowercase_suffix(tmp_path):
    paths = [tmp_path / n for n in ("Dup.TXT", "Dup.txt", "Solo.TXT")]
    assert [p.name for p in dedupe_by_stem(paths)] == ["Dup.txt", "Solo.TXT"]


def test_ziti_import_uppercase_suffix_visible_and_loadable(tmp_path):
    src = tmp_path / "Scheme.TXT"
    src.write_text("a\t提示\n", encoding="utf-8")
    repo = FileZitiRepository(tmp_path / "ziti")
    assert repo.import_scheme(str(src)) == "Scheme"
    assert [s.name for s in repo.list_schemes()] == ["Scheme"]
    assert repo.load_scheme("Scheme").hints == {"a": "提示"}
    # 落盘名规范化，不留大小写变体
    assert [p.name for p in (tmp_path / "ziti").iterdir()] == ["Scheme.txt"]


def test_ziti_import_overwrites_case_variant(tmp_path):
    scheme_dir = tmp_path / "ziti"
    scheme_dir.mkdir()
    (scheme_dir / "Scheme.TXT").write_text("b\t旧\n", encoding="utf-8")
    src = tmp_path / "Scheme.txt"
    src.write_text("a\t新\n", encoding="utf-8")
    repo = FileZitiRepository(scheme_dir)
    repo.import_scheme(str(src))
    assert repo.load_scheme("Scheme").hints == {"a": "新"}
    assert [p.name for p in scheme_dir.iterdir()] == ["Scheme.txt"]


def test_ziti_manual_uppercase_file_listed_once(tmp_path):
    _skip_if_case_insensitive_fs(tmp_path)
    scheme_dir = tmp_path / "ziti"
    scheme_dir.mkdir()
    (scheme_dir / "Dup.TXT").write_text("a\t一\n", encoding="utf-8")
    (scheme_dir / "Dup.txt").write_text("b\t二\n", encoding="utf-8")
    repo = FileZitiRepository(scheme_dir)
    assert [s.name for s in repo.list_schemes()] == ["Dup"]
    assert repo.load_scheme("Dup").hints == {"b": "二"}


def test_font_add_rejects_same_stem_other_extension(tmp_path):
    font_dir = tmp_path / "fonts"
    font_dir.mkdir()
    (font_dir / "A.ttf").write_bytes(_TTF)
    src = tmp_path / "A.otf"
    src.write_bytes(_OTF)
    repo = FileFontRepository(font_dir)
    with pytest.raises(FileExistsError):
        repo.add_font(str(src))
    assert [e.file_name for e in repo.list_fonts()] == ["A.ttf"]


def test_font_duplicate_stem_listed_once_and_remove_deletes_all(tmp_path):
    font_dir = tmp_path / "fonts"
    font_dir.mkdir()
    (font_dir / "A.ttf").write_bytes(_TTF)
    (font_dir / "A.otf").write_bytes(_OTF)
    (font_dir / "B.TTF").write_bytes(_TTF)
    repo = FileFontRepository(font_dir)
    assert [(e.name, e.file_name) for e in repo.list_fonts()] == [
        ("A", "A.otf"),
        ("B", "B.TTF"),
    ]
    assert repo.remove_font("A") is True
    assert [e.name for e in repo.list_fonts()] == ["B"]
    assert repo.remove_font("A") is False


def test_trainer_uppercase_suffix_visible_and_deduped(tmp_path):
    _skip_if_case_insensitive_fs(tmp_path)
    (tmp_path / "Words.TXT").write_text("hello\n", encoding="utf-8")
    (tmp_path / "Dup.txt").write_text("one\n", encoding="utf-8")
    (tmp_path / "Dup.TXT").write_text("two\n", encoding="utf-8")
    repo = FileTrainerRepository(tmp_path)
    assert [t.trainer_id for t in repo.list_trainers()] == ["Dup", "Words"]
    assert repo.load_lexicon("Dup", 10).groups == (("one",),)
    assert repo.load_preview("Words") == "hello"


def test_local_article_uppercase_suffix_visible(tmp_path):
    (tmp_path / "Book.TXT").write_text("content", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "Deep.Txt").write_text("deep", encoding="utf-8")
    repo = FileLocalArticleRepository(tmp_path)
    titles = {a.title for a in repo.list_articles()}
    assert titles == {"Book", "Deep"}


def test_seeding_case_insensitive_and_stem_aware(tmp_path, monkeypatch):
    _skip_if_case_insensitive_fs(tmp_path)
    source = tmp_path / "bundled"
    source.mkdir()
    (source / "New.TXT").write_text("new", encoding="utf-8")
    (source / "Taken.txt").write_text("bundled", encoding="utf-8")
    (source / "Font.TTF").write_bytes(_TTF)
    (source / "Font.otf").write_bytes(_OTF)
    target = tmp_path / "user"
    target.mkdir()
    (target / "Taken.TXT").write_text("user", encoding="utf-8")
    monkeypatch.setattr(app_paths, "user_texts_dir", lambda: target)
    assert app_paths.ensure_user_texts_seeded(source) == 1
    assert (target / "New.TXT").exists()
    assert (target / "Taken.TXT").read_text(encoding="utf-8") == "user"
    assert not (target / "Taken.txt").exists()

    font_target = tmp_path / "user-fonts"
    monkeypatch.setattr(app_paths, "user_fonts_dir", lambda: font_target)
    # Font.TTF 与 Font.otf 同主干只播种一份
    assert app_paths.ensure_user_fonts_seeded(source) == 1
    assert len(list(font_target.iterdir())) == 1


def test_no_case_sensitive_glob_left_in_local_scan_sites():
    for rel in (
        "src/backend/config/app_paths.py",
        "src/backend/integration/file_ziti_repository.py",
        "src/backend/integration/file_trainer_repository.py",
        "src/backend/integration/file_local_article_repository.py",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert 'glob("*.txt")' not in text, rel
        assert 'rglob("*.txt")' not in text, rel
