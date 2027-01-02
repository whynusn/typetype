""".apkg/.colpkg Anki 卡组抽卡片文字导入（ADR-905）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档与变体/网页/RTF/PDF/字幕/歌词/表格/
邮件/FictionBook/网页存档/笔记本/大纲/gettext
翻译文件/文献库/日历名片/标记文本/剧本/MIDI/
OFD/MOBI/XLIFF·TMX/RSS·Atom·RDF 订阅源/
.enex 笔记导出/XPS 版式文档全认，唯独 Anki
卡组 .apkg/.colpkg 全路不认；生词卡组装的是
现成正反面文字，改扩展名当 zip 会把 SQLite
与媒体文件一起打。改：分类单点只读卡组数据
库成员抽牌组名与卡片字段文字为单个纯文本
.txt 进同一缓存与文本预览队列，顶层拖放/粘
贴/命令行/转发、文本对话框、文件夹内成员都
认；坏文件/无卡片文字走既有空包承接面，压
缩包内成员不递归。
"""

import json
import sqlite3
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _db_bytes(tmp_path, name, notes, decks=None, cards=None, legacy=False):
    db = tmp_path / name
    connection = sqlite3.connect(db)
    connection.execute(
        "CREATE TABLE notes (id INTEGER PRIMARY KEY, guid TEXT, mid INTEGER,"
        " mod INTEGER, usn INTEGER, tags TEXT, flds TEXT, sfld TEXT,"
        " csum INTEGER, flags INTEGER, data TEXT)"
    )
    for note_id, fields in notes:
        connection.execute(
            "INSERT INTO notes (id, tags, flds) VALUES (?, ?, ?)",
            (note_id, "标签不进", "\x1f".join(fields)),
        )
    if legacy:
        connection.execute("CREATE TABLE col (decks TEXT)")
        payload = {
            str(deck_id): {"id": deck_id, "name": deck_name}
            for deck_id, deck_name in (decks or {}).items()
        }
        connection.execute("INSERT INTO col VALUES (?)", (json.dumps(payload),))
    elif decks is not None:
        connection.execute("CREATE TABLE decks (id INTEGER PRIMARY KEY, name TEXT)")
        for deck_id, deck_name in decks.items():
            connection.execute("INSERT INTO decks VALUES (?, ?)", (deck_id, deck_name))
    if cards is not None:
        connection.execute(
            "CREATE TABLE cards (id INTEGER PRIMARY KEY, nid INTEGER,"
            " did INTEGER, ord INTEGER)"
        )
        for card_id, (note_id, deck_id) in enumerate(cards, 1):
            connection.execute(
                "INSERT INTO cards VALUES (?, ?, ?, 0)",
                (card_id, note_id, deck_id),
            )
    connection.commit()
    connection.close()
    return db.read_bytes()


def _write_apkg(
    tmp_path, name="deck.apkg", notes=None, member="collection.anki21", **kw
):
    if notes is None:
        notes = [(1, ["hello", "你好"]), (2, ["world", "世界"])]
    doc = tmp_path / name
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(member, _db_bytes(tmp_path, f"{name}.db", notes, **kw))
        bundle.writestr("media", "{}")
        bundle.writestr("0", b"fake-media-bytes")
    # ADR-925：构建用的 .db 副产物本身已是可
    # 导入数据库，留在文件夹里会被文件夹扫描
    # 当成员展开，打包后删掉。
    (tmp_path / f"{name}.db").unlink(missing_ok=True)
    return doc


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return Path(file_url_to_path(urls[0])).read_text(encoding="utf-8")


def test_deck_heading_and_fields_in_order(tmp_path):
    doc = _write_apkg(
        tmp_path,
        decks={1: "英语\x1f生词"},
        cards=[(1, 1), (2, 1)],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "英语::生词\n\nhello\n你好\n\nworld\n世界\n"
    )


def test_html_fields_sound_image_and_cloze(tmp_path):
    doc = _write_apkg(
        tmp_path,
        notes=[
            (
                1,
                [
                    "<div>第一<b>行</b></div><div>第二行<br>第三行</div>",
                    '[sound:hello.mp3]<img src="a.png">听力原文',
                ],
            ),
            (2, ["首都 {{c1::北京::城市}} 是首都", "[$$]x^2[/$$]"]),
            (3, ["H<sub>2</sub>O", '<font color="#f00">水</font> &amp; 冰']),
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "第一行\n第二行\n第三行\n听力原文\n\n首都 北京 是首都\nx^2\n\nH2O\n水 & 冰\n"
    )


def test_plain_field_entities_ruby_and_nested_cloze(tmp_path):
    doc = _write_apkg(
        tmp_path,
        notes=[
            (1, ["a &lt; b\n第二行&nbsp;尾", "纯文本"]),
            (2, ["<ruby>漢字<rt>かんじ</rt></ruby>", "{{c1::外{{c2::内}}}}"]),
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "a < b\n第二行\u00a0尾\n纯文本\n\n漢字\n外内\n"
    )


def test_legacy_anki2_col_decks(tmp_path):
    doc = _write_apkg(
        tmp_path,
        member="collection.anki2",
        decks={5: "旧牌组"},
        cards=[(1, 5), (2, 5)],
        legacy=True,
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "旧牌组\n\nhello\n你好\n\nworld\n世界\n"
    )


def test_anki21_preferred_and_empty_falls_back(tmp_path):
    doc = tmp_path / "deck.apkg"
    with zipfile.ZipFile(doc, "w") as bundle:
        bundle.writestr(
            "collection.anki21",
            _db_bytes(tmp_path, "new.db", [(1, ["新版", "甲"])]),
        )
        bundle.writestr(
            "collection.anki2",
            _db_bytes(tmp_path, "old.db", [(1, ["旧版", "乙"])]),
        )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "新版\n甲\n"

    empty = tmp_path / "empty.apkg"
    with zipfile.ZipFile(empty, "w") as bundle:
        bundle.writestr(
            "collection.anki21", _db_bytes(tmp_path, "e.db", [(1, ["", ""])])
        )
        bundle.writestr(
            "collection.anki2",
            _db_bytes(tmp_path, "o.db", [(1, ["旧版", "乙"])]),
        )
    assert _only_text(classify_import_urls([empty.as_uri()])) == "旧版\n乙\n"


def test_multi_deck_sections_grouped(tmp_path):
    doc = _write_apkg(
        tmp_path,
        notes=[(1, ["甲一"]), (2, ["乙一"]), (3, ["甲二"])],
        decks={1: "甲组", 2: "乙组"},
        cards=[(1, 1), (2, 2), (3, 1)],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "甲组\n\n甲一\n\n甲二\n\n乙组\n\n乙一\n"
    )


def test_repeat_cards_kept_media_only_skipped(tmp_path):
    doc = _write_apkg(
        tmp_path,
        notes=[
            (1, ["副歌", "副歌"]),
            (2, ["副歌", "副歌"]),
            (3, ['<img src="a.png">', "[sound:a.mp3]"]),
        ],
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "副歌\n副歌\n\n副歌\n副歌\n"
    )


def test_fake_zip_junk_and_anki21b_only_return_empty(tmp_path):
    fake = tmp_path / "fake.apkg"
    with zipfile.ZipFile(fake, "w") as bundle:
        bundle.writestr("a.txt", "甲")
        bundle.writestr("media", "{}")
    junk = tmp_path / "junk.colpkg"
    junk.write_text("junk", encoding="utf-8")
    zstd_only = tmp_path / "new.apkg"
    with zipfile.ZipFile(zstd_only, "w") as bundle:
        bundle.writestr("collection.anki21b", b"\x28\xb5\x2f\xfdjunk")
        bundle.writestr("media", "{}")
    no_notes = tmp_path / "nonotes.apkg"
    db = tmp_path / "x.db"
    connection = sqlite3.connect(db)
    connection.execute("CREATE TABLE other (id INTEGER)")
    connection.commit()
    connection.close()
    with zipfile.ZipFile(no_notes, "w") as bundle:
        bundle.writestr("collection.anki21", db.read_bytes())
    for doc in (fake, junk, zstd_only, no_notes):
        assert classify_import_urls([doc.as_uri()]) == [], doc.name


def test_uppercase_suffix_and_colpkg(tmp_path):
    upper = _write_apkg(tmp_path, "A.APKG")
    colpkg = _write_apkg(tmp_path, "b.colpkg")
    assert _only_text(classify_import_urls([upper.as_uri()])) == (
        "hello\n你好\n\nworld\n世界\n"
    )
    assert _only_text(classify_import_urls([colpkg.as_uri()])) == (
        "hello\n你好\n\nworld\n世界\n"
    )


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write_apkg(folder, "b.apkg")
    (folder / "c.apkg").write_text("junk", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_folder_plus_same_apkg_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write_apkg(folder, "deck.apkg")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["deck.txt"])]


def test_apkg_inside_archive_not_recursive(tmp_path):
    inner = _write_apkg(tmp_path, "inner.apkg")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.apkg")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_apkg_accepted_bad_and_cap(tmp_path):
    doc = _write_apkg(tmp_path)
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".apkg/.colpkg" in usage_text("0.0.0")

    bad = tmp_path / "bad.apkg"
    bad.write_text("junk", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Anki 卡组里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Anki 卡组" in decision.stderr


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


def test_text_dialog_apkg_expands_and_filter_lists_it(tmp_path):
    doc = _write_apkg(tmp_path)
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.apkg" in _FakeFileDialog.filters[0]
    assert "*.colpkg" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["deck.txt"]
    # 字体对话框选卡组不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_apkg(tmp_path):
    doc = _write_apkg(tmp_path)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
