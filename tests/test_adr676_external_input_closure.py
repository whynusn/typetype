"""ADR-676: 外部输入校验 / 解析成本收口测试。

剪贴板标记线性解析（ReDoS + 语义等价边界）、重命名路径逃逸、
周日期绕过、字体/上传/ziti 导入校验与落盘同口径。
"""

import time
from pathlib import Path

import pytest

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.domain.services.char_daily_report import check_day, check_day_range
from src.backend.integration.file_font_repository import FileFontRepository
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_ziti_repository import FileZitiRepository
from src.backend.presentation.adapters.upload_text_adapter import UploadTextAdapter


# A. 剪贴板标记：线性 + 语义等价
def test_a1_marker_payload_is_linear() -> None:
    payload = "-----第" * 8000  # 48K 字符，旧正则实测 ~4s
    start = time.perf_counter()
    text, segment_no = LoadTextUseCase._extract_clipboard_text(payload)
    assert time.perf_counter() - start < 0.5
    assert segment_no == ""
    assert text == payload


def test_a2_marker_payload_with_leading_duan_is_linear() -> None:
    payload = "段" + "-----第" * 8000
    start = time.perf_counter()
    _, segment_no = LoadTextUseCase._extract_clipboard_text(payload)
    assert time.perf_counter() - start < 0.5
    assert segment_no == ""


def test_a3_segment_no_may_contain_duan() -> None:
    raw = "标题\n正文\n-----第段-----第1段-晴发文"
    text, segment_no = LoadTextUseCase._extract_clipboard_text(raw)
    assert (text, segment_no) == ("正文", "段-----第1")


def test_a4_bare_prefix_duan_is_not_marker() -> None:
    raw = "标题\n正文\n-----第段"
    text, segment_no = LoadTextUseCase._extract_clipboard_text(raw)
    assert segment_no == ""
    assert "-----第段" in text


def test_a5_marker_not_at_line_start() -> None:
    raw = "标题\n正文\nx-----第1/2段 y"
    assert LoadTextUseCase._extract_clipboard_text(raw) == ("正文", "1/2")


# B. 重命名逃逸
def _article_repo(tmp_path: Path) -> tuple[FileLocalArticleRepository, str, Path]:
    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    path = article_dir / "a.txt"
    path.write_text("正文", encoding="utf-8")
    repo = FileLocalArticleRepository(article_dir)
    return repo, repo.make_article_id("a.txt"), path


@pytest.mark.parametrize(
    "title",
    [
        "../escaped",
        "sub/inner",
        "/tmp/abs",
        "..",
        ".",
        "",
        "  ",
        "a/b",
        "a\\b",
        "CON",
        "con.txt",
        "name.",
        "name ",
        "a<b",
        "x" * 300,
    ],
)
def test_b1_rename_rejects_unsafe_title(tmp_path: Path, title: str) -> None:
    repo, article_id, path = _article_repo(tmp_path)
    assert repo.rename_article(article_id, title) is False
    assert path.exists()
    assert not (tmp_path / "escaped.txt").exists()


def test_b2_rename_keeps_progress(tmp_path: Path) -> None:
    repo, article_id, _ = _article_repo(tmp_path)
    repo.save_current_segment(article_id, 3)
    assert repo.rename_article(article_id, "新标题") is True
    new_id = repo.make_article_id("新标题.txt")
    assert repo.load_current_segment(new_id) == 3


# C. 周日期绕过
@pytest.mark.parametrize("value", ["2026-W01-1", "20261204", "2026-13-01", "2026-1-01"])
def test_c1_check_day_rejects_noncanonical(value: str) -> None:
    with pytest.raises(ValueError):
        check_day(value)


def test_c2_check_day_accepts_canonical() -> None:
    assert check_day("2026-12-10") == "2026-12-10"
    assert check_day_range("2026-01-01", "2026-12-31") == ("2026-01-01", "2026-12-31")
    with pytest.raises(ValueError):
        check_day_range("2025-12-31", "2026-W01-1")


# D. 字体导入校验
def test_d1_font_rejects_fake_and_empty(tmp_path: Path) -> None:
    repo = FileFontRepository(tmp_path / "user")
    fake = tmp_path / "fake.ttf"
    fake.write_bytes(b"not a font at all")
    with pytest.raises(ValueError):
        repo.add_font(str(fake))
    empty = tmp_path / "empty.otf"
    empty.write_bytes(b"")
    with pytest.raises(ValueError):
        repo.add_font(str(empty))
    assert repo.list_fonts() == []


def test_d2_font_accepts_otf_magic(tmp_path: Path) -> None:
    repo = FileFontRepository(tmp_path / "user")
    src = tmp_path / "real.otf"
    src.write_bytes(b"OTTO" + b"\x00" * 100)
    entry = repo.add_font(str(src))
    assert entry.name == "real"
    assert (tmp_path / "user" / "real.otf").read_bytes()[:4] == b"OTTO"


# E. 上传校验
class _FakeConfig:
    def __init__(self) -> None:
        self.updated: list[tuple] = []

    def update_text_source(self, key, title, path) -> None:
        self.updated.append((key, title, path))


def _upload_adapter(tmp_path: Path) -> tuple[UploadTextAdapter, list]:
    adapter = UploadTextAdapter(_FakeConfig(), texts_dir=str(tmp_path / "texts"))
    results: list = []
    adapter.uploadFinished.connect(lambda ok, msg, _id: results.append((ok, msg)))
    return adapter, results


def test_e1_upload_rejects_empty_content(tmp_path: Path) -> None:
    adapter, results = _upload_adapter(tmp_path)
    adapter.upload("标题", "", "custom", True, False)
    assert results and results[0][0] is False


def test_e2_upload_from_file_rejects_binary_and_empty(tmp_path: Path) -> None:
    adapter, results = _upload_adapter(tmp_path)
    binary = tmp_path / "evil.exe"
    binary.write_bytes(bytes(range(256)) * 4)
    adapter.upload_from_file("标题", str(binary), "custom", True, False)
    assert results[-1][0] is False
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    adapter.upload_from_file("标题", str(empty), "custom", True, False)
    assert results[-1][0] is False


def test_e3_upload_from_file_accepts_gb18030(tmp_path: Path) -> None:
    adapter, results = _upload_adapter(tmp_path)
    source = tmp_path / "gb.txt"
    source.write_bytes("中文正文".encode("gb18030"))
    adapter.upload_from_file("标题", str(source), "custom", True, False)
    assert results[-1][0] is True


# F. ziti 口径
def test_f1_ziti_filters_multichar_key_and_long_hint(tmp_path: Path) -> None:
    repo = FileZitiRepository(tmp_path / "schemes")
    source = tmp_path / "scheme.txt"
    source.write_text(f"多字键\txx\n好\tnv\n坏\t{'x' * 100}\n", encoding="utf-8")
    assert repo.import_scheme(str(source)) == "scheme"
    data = repo.load_scheme("scheme")
    assert data.hints == {"好": "nv"}


def test_f2_ziti_all_invalid_rejected(tmp_path: Path) -> None:
    repo = FileZitiRepository(tmp_path / "schemes")
    source = tmp_path / "bad.txt"
    source.write_text("多字键\txx\n", encoding="utf-8")
    with pytest.raises(ValueError):
        repo.import_scheme(str(source))
