"""ADR-688：本地文本编码口径收口。

探针背景：Windows 记事本另存的 UTF-16（「Unicode」）词表 /
字提示方案 / 本地文章在旧口径（各面自写 utf-8(-sig)→gb18030）
下列表直接隐形、导入抛原始 UnicodeDecodeError；本地文章
UTF-8 BOM 把 U+FEFF 计进正文与字数（首字不可见、打不出）；
上传预览（charset_normalizer）能看的 UTF-16 文件上传校验
却拒绝。收敛到 utils.file_read.decode_local_text /
sniff_bom_encoding 单点：BOM 嗅探 → utf-8 → gb18030。
"""

from pathlib import Path

import pytest

from src.backend.config.runtime_config import RuntimeConfig
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.file_ziti_repository import FileZitiRepository
from src.backend.integration.qt_local_text_loader import QtLocalTextLoader
from src.backend.presentation.adapters.upload_text_adapter import UploadTextAdapter
from src.backend.utils.file_read import decode_local_text, sniff_bom_encoding

TEXT = "第一章 开始\n这是正文内容。\n"


def test_decode_local_text_bom_forms() -> None:
    assert decode_local_text(TEXT.encode("utf-16")) == TEXT  # LE + BOM
    assert decode_local_text(b"\xfe\xff" + TEXT.encode("utf-16-be")) == TEXT
    assert decode_local_text(TEXT.encode("utf-32")) == TEXT  # LE + BOM
    assert decode_local_text(b"\x00\x00\xfe\xff" + TEXT.encode("utf-32-be")) == TEXT
    assert decode_local_text(b"\xef\xbb\xbf" + TEXT.encode("utf-8")) == TEXT
    assert "\ufeff" not in decode_local_text(b"\xef\xbb\xbf" + TEXT.encode())


def test_decode_local_text_no_bom_unchanged() -> None:
    assert decode_local_text(TEXT.encode("utf-8")) == TEXT
    assert decode_local_text(TEXT.encode("gbk")) == TEXT
    assert decode_local_text(b"hello\n") == "hello\n"
    assert decode_local_text(b"") == ""
    with pytest.raises(UnicodeDecodeError):
        decode_local_text(b"\xff\xfe\x00")  # 截断的 UTF-16 仍报错


def test_sniff_bom_encoding_priority() -> None:
    # UTF-32LE BOM 与 UTF-16LE BOM 前缀重叠，必须先判 UTF-32。
    assert sniff_bom_encoding(b"\xff\xfe\x00\x00") == "utf-32"
    assert sniff_bom_encoding(b"\x00\x00\xfe\xff") == "utf-32"
    assert sniff_bom_encoding(b"\xff\xfe\x2c\x7f") == "utf-16"
    assert sniff_bom_encoding(b"\xfe\xff\x7f\x2c") == "utf-16"
    assert sniff_bom_encoding(b"\xef\xbb\xbf\xe7") == "utf-8-sig"
    assert sniff_bom_encoding("第一章".encode()) is None
    assert sniff_bom_encoding(b"") is None


def test_trainer_utf16_visible_and_loadable(tmp_path: Path) -> None:
    (tmp_path / "words.txt").write_bytes("苹果\n香蕉\n橙子\n".encode("utf-16"))
    (tmp_path / "wordsbe.txt").write_bytes(
        b"\xfe\xff" + "苹果\n香蕉\n".encode("utf-16-be")
    )
    repo = FileTrainerRepository(tmp_path)
    listed = {e.trainer_id: e.entry_count for e in repo.list_trainers()}
    assert listed == {"words": 3, "wordsbe": 2}
    assert repo.load_lexicon("words", 10).groups == (("苹果", "香蕉", "橙子"),)


def test_ziti_utf16_list_load_import(tmp_path: Path) -> None:
    scheme_dir = tmp_path / "schemes"
    scheme_dir.mkdir()
    (scheme_dir / "scheme.txt").write_bytes("测\tce4\n试\tshi4\n".encode("utf-16"))
    repo = FileZitiRepository(scheme_dir)
    assert [(s.name, s.entry_count) for s in repo.list_schemes()] == [("scheme", 2)]
    assert repo.load_scheme("scheme").hints == {"测": "ce4", "试": "shi4"}
    source = tmp_path / "imported.txt"
    source.write_bytes("测\tce4\n".encode("utf-16"))
    assert repo.import_scheme(str(source)) == "imported"
    assert repo.load_scheme("imported").hints == {"测": "ce4"}


def test_local_article_utf16_and_utf8_bom(tmp_path: Path) -> None:
    (tmp_path / "book.txt").write_bytes(TEXT.encode("utf-16"))
    (tmp_path / "book32.txt").write_bytes(TEXT.encode("utf-32"))
    (tmp_path / "bookbom.txt").write_bytes(b"\xef\xbb\xbf" + TEXT.encode("utf-8"))
    repo = FileLocalArticleRepository(tmp_path)
    listed = {e.title: e for e in repo.list_articles()}
    assert set(listed) == {"book", "book32", "bookbom"}
    for title in ("book", "book32", "bookbom"):
        item = listed[title]
        assert item.char_count == len(TEXT)  # BOM 不计字数
        assert repo.load_article_content(item.article_id) == TEXT
        assert repo.load_article_segment(item.article_id, 0, 3) == TEXT[:3]
        assert repo.count_article_chars(item.article_id) == len(TEXT)


def test_qt_local_text_loader_utf16(tmp_path: Path) -> None:
    path = tmp_path / "text.txt"
    path.write_bytes(TEXT.encode("utf-16"))
    assert QtLocalTextLoader().load_text(str(path)) == TEXT
    path.write_bytes(b"\xef\xbb\xbf" + TEXT.encode("utf-8"))
    assert QtLocalTextLoader().load_text(str(path)) == TEXT


def test_upload_from_file_accepts_utf16(tmp_path: Path) -> None:
    config = RuntimeConfig._from_dict({"text_sources": {}})
    config._config_path = str(tmp_path / "config.json")
    adapter = UploadTextAdapter(
        runtime_config=config, texts_dir=str(tmp_path / "texts")
    )
    results: list[tuple[bool, str]] = []
    adapter.uploadFinished.connect(lambda ok, msg, _id: results.append((ok, msg)))
    source = tmp_path / "source.txt"
    source.write_bytes(TEXT.encode("utf-16"))
    adapter.upload_from_file("标题", str(source), "custom", True, False)
    assert results[-1][0] is True
    # 落盘字节原样保留，下游 loader 同单点解码读回正文。
    written = list((tmp_path / "texts").glob("*.txt"))
    assert len(written) == 1
    assert QtLocalTextLoader().load_text(str(written[0])) == TEXT
