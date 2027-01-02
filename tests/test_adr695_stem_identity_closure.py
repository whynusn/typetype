"""ADR-695 收口：文件主干身份归 stem_identity_key 单点。

旧口径身份键是精确主干（探针实测）：Font.ttf 与 font.otf、
NFC/NFD Café 双双入列，删 Font 后 font 复活，添加 FONT2
放行双份，字提示导入 scheme 覆盖不了 Scheme（两份并存），
练单器 Words/words 双条目，文章 Other 改名 book 与 Book.txt
共存——这四组在 Windows/macOS 文件系统上根本不能共存，
同步过去互相覆盖。现身份键 = NFC + casefold 单点，
字体/字提示/练单器/播种/文章重命名五面同口径；全角字母
不折（任何文件系统上都是两个文件）。
"""

import unicodedata
from pathlib import Path

import pytest

from src.backend.config.app_paths import _seed_dir
from src.backend.integration.file_font_repository import FileFontRepository
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.file_ziti_repository import FileZitiRepository
from src.backend.utils.file_scan import dedupe_by_stem, stem_identity_key

NFC_CAFE = unicodedata.normalize("NFC", "Café")
NFD_CAFE = unicodedata.normalize("NFD", "Café")
FONT_MAGIC = b"\x00\x01\x00\x00x"


def test_identity_key_folds_case_and_normalization_not_width():
    assert stem_identity_key("Font") == stem_identity_key("FONT")
    assert stem_identity_key(NFC_CAFE) == stem_identity_key(NFD_CAFE)
    assert stem_identity_key("Straße") == stem_identity_key("STRASSE")
    assert stem_identity_key("Ｆont") != stem_identity_key("Font")
    assert stem_identity_key("甲") == "甲"


def test_dedupe_by_stem_one_entry_per_identity(tmp_path):
    paths = []
    for name in ("Font.ttf", "font.otf", f"{NFC_CAFE}.ttf", f"{NFD_CAFE}.otf"):
        path = tmp_path / name
        path.write_bytes(FONT_MAGIC)
        paths.append(path)
    winners = dedupe_by_stem(paths)
    # 胜出：规范小写扩展名优先，其次 NFC 主干，其次文件名序
    assert [p.name for p in winners] == [f"{NFC_CAFE}.ttf", "Font.ttf"]


def test_font_add_remove_get_by_identity(tmp_path):
    (tmp_path / "font2.ttf").write_bytes(FONT_MAGIC)
    (tmp_path / "Font.ttf").write_bytes(FONT_MAGIC)
    (tmp_path / "font.otf").write_bytes(FONT_MAGIC)
    repo = FileFontRepository(tmp_path)
    assert sorted(e.name for e in repo.list_fonts()) == ["Font", "font2"]
    assert repo.get_font_path("FONT") == str(tmp_path / "Font.ttf")
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "FONT2.otf").write_bytes(FONT_MAGIC)
    with pytest.raises(FileExistsError):
        repo.add_font(str(src_dir / "FONT2.otf"))
    # 删除按身份全清，大小写变体不复活
    assert repo.remove_font("fOnT") is True
    assert [e.name for e in repo.list_fonts()] == ["font2"]


def test_font_bundled_by_identity(tmp_path):
    bundled = tmp_path / "bundled"
    user = tmp_path / "user"
    bundled.mkdir()
    user.mkdir()
    (bundled / "Bundled.ttf").write_bytes(FONT_MAGIC)
    (user / "bundled.TTF").write_bytes(FONT_MAGIC)
    repo = FileFontRepository(user, bundled)
    (entry,) = repo.list_fonts()
    assert entry.is_bundled is True


def test_ziti_import_overwrites_case_variant_and_loads_by_identity(tmp_path):
    (tmp_path / "Scheme.txt").write_text("甲\ta\n", encoding="utf-8")
    src_dir = tmp_path / "in"
    src_dir.mkdir()
    (src_dir / "scheme.TXT").write_text("乙\tb\n", encoding="utf-8")
    repo = FileZitiRepository(tmp_path)
    assert repo.import_scheme(str(src_dir / "scheme.TXT")) == "scheme"
    assert sorted(p.name for p in tmp_path.glob("*.txt")) == ["scheme.txt"]
    assert repo.load_scheme("SCHEME").hints == {"乙": "b"}


def test_ziti_import_nfd_name_lands_nfc(tmp_path):
    src_dir = tmp_path / "in"
    src_dir.mkdir()
    (src_dir / f"{NFD_CAFE}.txt").write_text("甲\ta\n", encoding="utf-8")
    repo = FileZitiRepository(tmp_path)
    assert repo.import_scheme(str(src_dir / f"{NFD_CAFE}.txt")) == NFC_CAFE
    assert (tmp_path / f"{NFC_CAFE}.txt").is_file()
    assert repo.load_scheme(NFD_CAFE).hints == {"甲": "a"}


def test_trainer_case_variants_one_entry_loadable_by_old_id(tmp_path):
    (tmp_path / "Words.txt").write_text("甲\n乙\n", encoding="utf-8")
    (tmp_path / "words.TXT").write_text("丙\n丁\n", encoding="utf-8")
    repo = FileTrainerRepository(tmp_path)
    assert [t.trainer_id for t in repo.list_trainers()] == ["Words"]
    assert repo.load_lexicon("WORDS", 10).trainer_id == "Words"


def test_seed_dir_skips_identity_variant(tmp_path):
    source = tmp_path / "bundled"
    target = tmp_path / "user"
    source.mkdir()
    target.mkdir()
    (source / "Scheme.txt").write_text("甲\ta\n", encoding="utf-8")
    (target / "scheme.txt").write_text("乙\tb\n", encoding="utf-8")
    assert _seed_dir(source, target, {".txt"}) == 0
    assert sorted(p.name for p in target.iterdir()) == ["scheme.txt"]


def test_article_rename_refuses_identity_collision_allows_own_case(tmp_path):
    (tmp_path / "Book.txt").write_text("甲" * 10, encoding="utf-8")
    (tmp_path / "Other.txt").write_text("乙" * 10, encoding="utf-8")
    repo = FileLocalArticleRepository(tmp_path)
    items = {item.title: item for item in repo.list_articles()}
    assert repo.rename_article(items["Other"].article_id, "book") is False
    assert repo.rename_article(items["Other"].article_id, NFD_CAFE) is True
    assert (tmp_path / f"{NFC_CAFE}.txt").is_file()
    # 只改自己大小写放行
    assert repo.rename_article(items["Book"].article_id, "BOOK") is True
    assert (tmp_path / "BOOK.txt").is_file()
    # ADR-785：大小写不敏感文件系统上旧拼写与新名是同一
    # 目录项，exists() 恒真；只有大小写敏感时才断言旧名消失。
    probe = tmp_path / "CaseProbe.tmp"
    probe.write_text("x", encoding="utf-8")
    try:
        if not (tmp_path / "caseprobe.tmp").exists():
            assert Path(tmp_path / "Book.txt").exists() is False
    finally:
        probe.unlink()
