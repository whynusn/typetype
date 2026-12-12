"""ADR-598: file_font_repository.py 剩余单点盲区目标测试收口。

覆盖 ADR-597 轮全量报告中 file_font_repository.py 的 32 行缺失
（27% -> 100%）：__init__ bundled_dir 缺省与不存在两路 / list_fonts
与 _scan_dir 整方法 / get_font_path 命中与未命中 / add_font 成功与
三类拒绝 / remove_font 删除成功、未知名与文件已消失守卫。全部以
tmp_path 真实文件系统驱动，无 Qt 调用、无网络。
"""

from pathlib import Path

import pytest

from src.backend.integration.file_font_repository import FileFontRepository


def _make_font(
    directory: Path, name: str, content: bytes = b"\x00\x01\x00\x00fake"
) -> Path:  # ADR-676 sfnt magic
    path = directory / name
    path.write_bytes(content)
    return path


def _repo(user_dir: Path, bundled_dir=None) -> FileFontRepository:
    return FileFontRepository(user_dir, bundled_dir)


# A. __init__ 与 bundled 扫描


def test_a1_no_bundled_dir_leaves_bundled_names_empty(tmp_path):
    repo = _repo(tmp_path / "user")

    assert repo._bundled_keys == set()  # ADR-695：内置判定按主干身份键
    assert repo.list_fonts() == []


def test_a2_missing_bundled_dir_leaves_bundled_names_empty(tmp_path):
    repo = _repo(tmp_path / "user", tmp_path / "no-such-bundled")

    assert repo._bundled_keys == set()  # ADR-695：内置判定按主干身份键


def test_a3_bundled_dir_scans_only_font_files(tmp_path):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    _make_font(bundled, "a.ttf")
    _make_font(bundled, "B.OTF")
    _make_font(bundled, "notes.txt")
    _make_font(bundled, "d.TTF")
    (bundled / "subdir").mkdir()
    _make_font(bundled / "subdir", "c.ttf")

    repo = _repo(tmp_path / "user", bundled)

    assert repo._bundled_keys == {"a", "b", "d"}  # ADR-695 身份键


def test_a4_bundled_dir_as_str_marks_bundled_entries(tmp_path):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    _make_font(bundled, "a.ttf")
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "a.ttf")
    _make_font(user_dir, "z.ttf")

    repo = _repo(user_dir, str(bundled))

    entries = {entry.name: entry for entry in repo.list_fonts()}
    assert entries["a"].is_bundled is True
    assert entries["z"].is_bundled is False


# B. _scan_dir / list_fonts


def test_b1_list_fonts_on_missing_user_dir_returns_empty(tmp_path):
    repo = _repo(tmp_path / "user")

    assert repo.list_fonts() == []


def test_b2_list_fonts_on_empty_user_dir_returns_empty(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()

    assert _repo(user_dir).list_fonts() == []


def test_b3_list_fonts_sorted_skips_non_fonts_and_subdirs(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "b.ttf")
    _make_font(user_dir, "a.ttf")
    _make_font(user_dir, "c.otf")
    _make_font(user_dir, "notes.txt")
    _make_font(user_dir, "README")
    (user_dir / "subdir").mkdir()
    _make_font(user_dir / "subdir", "inner.ttf")

    entries = _repo(user_dir).list_fonts()

    assert [entry.name for entry in entries] == ["a", "b", "c"]
    assert entries[0].file_name == "a.ttf"
    assert entries[0].file_path == str(user_dir / "a.ttf")
    assert entries[2].file_name == "c.otf"
    assert all(entry.is_bundled is False for entry in entries)


def test_b4_uppercase_ttf_extension_is_listed(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "Upper.TTF")

    entries = _repo(user_dir).list_fonts()

    assert [entry.name for entry in entries] == ["Upper"]
    assert entries[0].file_name == "Upper.TTF"


def test_b5_otf_extension_is_listed(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "Song.otf")

    entries = _repo(user_dir).list_fonts()

    assert [entry.name for entry in entries] == ["Song"]


# C. get_font_path


def test_c1_get_font_path_finds_second_entry(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "a.ttf")
    _make_font(user_dir, "b.ttf")

    repo = _repo(user_dir)

    assert repo.get_font_path("b") == str(user_dir / "b.ttf")
    assert repo.get_font_path("a") == str(user_dir / "a.ttf")


def test_c2_get_font_path_unknown_name_returns_none(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "a.ttf")

    assert _repo(user_dir).get_font_path("missing") is None


def test_c3_get_font_path_on_empty_dir_returns_none(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()

    assert _repo(user_dir).get_font_path("a") is None


# D. add_font


def test_d1_add_font_copies_and_creates_user_dir(tmp_path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src = _make_font(
        src_dir, "MyFont.ttf", b"\x00\x01\x00\x00font-bytes"
    )  # ADR-676 sfnt magic
    user_dir = tmp_path / "user"

    entry = _repo(user_dir).add_font(str(src))

    assert user_dir.is_dir()
    assert (user_dir / "MyFont.ttf").read_bytes() == b"\x00\x01\x00\x00font-bytes"
    assert entry.name == "MyFont"
    assert entry.file_path == str(user_dir / "MyFont.ttf")
    assert entry.file_name == "MyFont.ttf"
    assert entry.is_bundled is False


def test_d2_add_font_missing_source_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        _repo(tmp_path / "user").add_font(str(tmp_path / "nope.ttf"))


def test_d3_add_font_directory_source_raises_file_not_found(tmp_path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()

    with pytest.raises(FileNotFoundError):
        _repo(tmp_path / "user").add_font(str(src_dir))


def test_d4_add_font_unsupported_txt_raises_value_error(tmp_path):
    src = _make_font(tmp_path, "notes.txt")

    with pytest.raises(ValueError):
        _repo(tmp_path / "user").add_font(str(src))


def test_d5_add_font_no_suffix_raises_value_error(tmp_path):
    src = _make_font(tmp_path, "README")

    with pytest.raises(ValueError):
        _repo(tmp_path / "user").add_font(str(src))


def test_d6_add_font_existing_destination_raises_file_exists(tmp_path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src = _make_font(src_dir, "Dup.ttf")
    repo = _repo(tmp_path / "user")
    repo.add_font(str(src))

    with pytest.raises(FileExistsError):
        repo.add_font(str(src))


def test_d7_add_font_uppercase_ttf_is_accepted(tmp_path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src = _make_font(src_dir, "Caps.TTF")

    entry = _repo(tmp_path / "user").add_font(str(src))

    assert entry.name == "Caps"
    assert entry.file_name == "Caps.TTF"


# E. remove_font


def test_e1_remove_font_deletes_file_and_returns_true(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "a.ttf")
    _make_font(user_dir, "b.ttf")

    repo = _repo(user_dir)

    assert repo.remove_font("a") is True
    assert not (user_dir / "a.ttf").exists()
    assert (user_dir / "b.ttf").exists()
    assert [entry.name for entry in repo.list_fonts()] == ["b"]


def test_e2_remove_font_unknown_name_returns_false(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "a.ttf")

    repo = _repo(user_dir)

    assert repo.remove_font("missing") is False
    assert (user_dir / "a.ttf").exists()


def test_e3_remove_font_vanished_file_returns_false(tmp_path, monkeypatch):
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    _make_font(user_dir, "a.ttf")

    class _VanishingPath(Path):
        """存在检查对字体文件恒报 False：模拟扫描与 unlink 之间文件已消失。"""

        def exists(self) -> bool:
            if self.suffix.lower() in {".ttf", ".otf"}:
                return False
            return super().exists()

    monkeypatch.setattr(
        "src.backend.integration.file_font_repository.Path", _VanishingPath
    )

    assert _repo(user_dir).remove_font("a") is False
    assert (user_dir / "a.ttf").exists()


def test_e4_remove_font_on_empty_dir_returns_false(tmp_path):
    user_dir = tmp_path / "user"
    user_dir.mkdir()

    assert _repo(user_dir).remove_font("a") is False
