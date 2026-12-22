"""数据库文字导入（ADR-925）。

盘点：Anki 卡组认内部 SQLite，唯数据库文
件本身全路不认——笔记/词典/收藏导出库里
的文字只能装工具逐表复制。改：只读不可变
连接抽文本单元格（表名作小节行；数值/二
进制/内部表/全文索引影子表/敏感列不进正
文）为单个纯文本 .txt 进同一缓存与文本预
览队列，顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；无文字走既有空
包承接面，压缩包内成员不递归，源库不写入。
"""

import sqlite3
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _make_db(path, statements, encoding=None):
    connection = sqlite3.connect(path)
    try:
        if encoding:
            connection.execute(f"PRAGMA encoding = '{encoding}'")
        for statement in statements:
            if isinstance(statement, tuple):
                connection.execute(statement[0], statement[1])
            else:
                connection.execute(statement)
        connection.commit()
    finally:
        connection.close()
    return path


def _notes_db(tmp_path, name="notes.sqlite"):
    return _make_db(
        tmp_path / name,
        [
            "CREATE TABLE notes (title TEXT, body TEXT, views INTEGER, cover BLOB)",
            (
                "INSERT INTO notes VALUES (?, ?, ?, ?)",
                ("第一章", "核心观点是布局自己会说话\n第二行", 10, b"cover-bytes"),
            ),
            (
                "INSERT INTO notes VALUES (?, ?, ?, ?)",
                ("第一章", "核心观点是布局自己会说话\n第二行", 11, b"other"),
            ),
            ("INSERT INTO notes VALUES (?, ?, ?, ?)", (None, "", 0, None)),
            "CREATE TABLE tags (name TEXT)",
            ("INSERT INTO tags VALUES (?)", ("读书",)),
            ("INSERT INTO tags VALUES (?)", ("读书",)),
            "CREATE TABLE empty_table (note TEXT)",
            "CREATE TABLE numbers_only (n INTEGER)",
            ("INSERT INTO numbers_only VALUES (?)", (42,)),
        ],
    )


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def test_table_headings_and_text_cells(tmp_path):
    assert _lines(_notes_db(tmp_path)) == [
        "notes",
        "第一章",
        "核心观点是布局自己会说话",
        "第二行",
        "tags",
        "读书",
    ]


def test_sensitive_columns_and_tables_skipped(tmp_path):
    doc = _make_db(
        tmp_path / "users.db",
        [
            "CREATE TABLE users (name TEXT, author TEXT, password_hash TEXT,"
            " api_token TEXT, identity_hash TEXT, 密码 TEXT)",
            (
                "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)",
                ("小明", "佚名", "hash-value", "token-value", "id-hash", "口令值"),
            ),
            "CREATE TABLE secrets (value TEXT)",
            ("INSERT INTO secrets VALUES (?)", ("整表敏感值",)),
        ],
    )
    assert _lines(doc) == ["users", "小明", "佚名"]


def test_url_and_uuid_only_cells_skipped(tmp_path):
    doc = _make_db(
        tmp_path / "links.sqlite3",
        [
            "CREATE TABLE items (label TEXT, link TEXT, uid TEXT)",
            (
                "INSERT INTO items VALUES (?, ?, ?)",
                (
                    "参考 https://example.com 一文",
                    "https://example.com/a",
                    "123e4567-e89b-12d3-a456-426614174000",
                ),
            ),
        ],
    )
    assert _lines(doc) == ["items", "参考 https://example.com 一文"]


def test_fts_shadow_tables_skipped(tmp_path):
    doc = _make_db(
        tmp_path / "docs.sqlite",
        [
            "CREATE TABLE docs (body TEXT)",
            ("INSERT INTO docs VALUES (?)", ("全文索引原文只出现一次",)),
            "CREATE VIRTUAL TABLE docs_fts USING fts5(body, content=docs)",
            "INSERT INTO docs_fts(docs_fts) VALUES ('rebuild')",
        ],
    )
    assert _lines(doc) == ["docs", "全文索引原文只出现一次"]


def test_view_included_and_duplicate_view_no_stray_heading(tmp_path):
    doc = _make_db(
        tmp_path / "views.sqlite",
        [
            "CREATE TABLE notes (title TEXT)",
            ("INSERT INTO notes VALUES (?)", ("标题甲",)),
            "CREATE VIEW note_titles AS SELECT title FROM notes",
            "CREATE VIEW note_labels AS SELECT title || '（标签）' AS label FROM notes",
        ],
    )
    assert _lines(doc) == ["notes", "标题甲", "note_labels", "标题甲（标签）"]


def test_headings_only_renamed_and_bad_return_empty(tmp_path):
    headings = _make_db(
        tmp_path / "a.sqlite",
        [
            "CREATE TABLE only_numbers (n INTEGER)",
            ("INSERT INTO only_numbers VALUES (?)", (1,)),
        ],
    )
    assert classify_import_urls([headings.as_uri()]) == []
    renamed = tmp_path / "b.db"
    renamed.write_text("普通文本改后缀", encoding="utf-8")
    assert classify_import_urls([renamed.as_uri()]) == []
    truncated = tmp_path / "c.sqlite"
    truncated.write_bytes(b"SQLite format 3\x00" + b"\x00" * 84)
    assert classify_import_urls([truncated.as_uri()]) == []
    empty = tmp_path / "d.sqlite3"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_utf16_database_and_uppercase_suffix(tmp_path):
    doc = _make_db(
        tmp_path / "A.SQLITE",
        [
            "CREATE TABLE notes (body TEXT)",
            ("INSERT INTO notes VALUES (?)", ("十六位编码正文",)),
        ],
        encoding="UTF-16le",
    )
    assert _lines(doc) == ["notes", "十六位编码正文"]


def test_source_database_not_written(tmp_path):
    doc = _notes_db(tmp_path)
    before = (doc.stat().st_size, doc.stat().st_mtime_ns)
    assert _lines(doc)[0] == "notes"
    assert (doc.stat().st_size, doc.stat().st_mtime_ns) == before
    assert not list(tmp_path.glob("*.sqlite-*"))


def test_database_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "dbs"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _notes_db(folder, "2.sqlite")
    (folder / "3.db").write_text("不是数据库", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_folder_plus_same_database_dedupes(tmp_path):
    folder = tmp_path / "dbs"
    folder.mkdir()
    doc = _notes_db(folder, "a.db")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["a.txt"])]


def test_database_inside_archive_not_recursive(tmp_path):
    doc = _notes_db(tmp_path, "a.sqlite")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(doc, "a.sqlite")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_database_accepted_bad_and_cap(tmp_path):
    doc = _notes_db(tmp_path)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert "数据库" in usage_text("0.0.0")

    bad = tmp_path / "bad.db"
    bad.write_text("不是数据库", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "数据库里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个数据库文件" in decision.stderr


class _FakeFileDialog:
    exec_value = True
    files_value: list[str] = []
    filters: list[str] = []

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setFileMode(self, mode):
        pass

    def setNameFilter(self, name_filter):
        _FakeFileDialog.filters.append(name_filter)

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        return list(_FakeFileDialog.files_value)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch):
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.filters = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    yield


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    bridge._font_adapter = MagicMock()
    return bridge


def test_text_dialog_database_expands_and_filter_lists_it(tmp_path):
    doc = _notes_db(tmp_path, "a.db")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ("*.sqlite", "*.sqlite3", "*.db"):
        assert suffix in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_database(tmp_path):
    doc = _notes_db(tmp_path)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
