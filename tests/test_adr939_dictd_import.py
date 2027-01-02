"""dictd 词典 .index 导入（ADR-939）。

盘点：dictd 电子词典（DICT 协议词典数
据库、GoldenDict 同样以此分发词典，
.index 索引头 + .dict/.dict.dz 释义两
件套）全路不认——词条与释义只能在词典
软件里逐条复制。改：手写有界解析（索
引行词头 + dictd base64 偏移/长度、
00database-short/info 作卷首、其余元
数据不进正文、释义首行与词头相同只留
一份），词条与释义抽单个纯文本 .txt
进同一缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹
内成员都认；缺兄弟文件/索引行形不对/
只有词头没有释义不认，压缩包内成员不
递归。测试数据手写 dictd 两件套（与真
实文件同形）。
"""

import gzip
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _b64(value):
    if value == 0:
        return "A"
    digits = []
    while value:
        digits.append(_B64[value % 64])
        value //= 64
    return "".join(reversed(digits))


def _write_dictd(folder, stem, entries, *, encoding="utf-8", compressed=False):
    """entries: [(词头, 释义体)] → 写 .index + .dict[.dz] 两件套。"""
    dict_bytes = b""
    index_lines = []
    for headword, body in entries:
        raw = body.encode(encoding)
        index_lines.append(f"{headword}\t{_b64(len(dict_bytes))}\t{_b64(len(raw))}")
        dict_bytes += raw
    index_path = folder / f"{stem}.index"
    index_path.write_bytes(("\n".join(index_lines) + "\n").encode(encoding))
    if compressed:
        (folder / f"{stem}.dict.dz").write_bytes(gzip.compress(dict_bytes))
    else:
        (folder / f"{stem}.dict").write_bytes(dict_bytes)
    return index_path


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


_BASIC = [
    ("00database-short", "00database-short\n  测试词典\n"),
    ("00database-info", "00database-info\n  词典说明\n  第二行说明\n"),
    ("00database-url", "00database-url\n  https://example.invalid/\n"),
    ("00database-utf8", "00database-utf8\n"),
    ("apple", "apple\n  n. 一种水果\n  例句：吃苹果\n"),
    ("banana", "黄色水果\n"),
    ("cat", "cat [kæt]\n  猫\n"),
    ("apple", "apple\n  苹果公司\n"),
]
_BASIC_LINES = [
    "测试词典",
    "词典说明",
    "第二行说明",
    "apple",
    "n. 一种水果",
    "例句：吃苹果",
    "banana",
    "黄色水果",
    "cat",
    "cat [kæt]",
    "猫",
    "apple",
    "苹果公司",
]


def test_plain_dict_metadata_and_duplicate_headwords(tmp_path):
    path = _write_dictd(tmp_path, "a", _BASIC)
    assert _lines(path) == _BASIC_LINES


def test_dictzip_gb18030_and_uppercase_suffix(tmp_path):
    entries = [("苹果", "苹果\n  一种水果\n"), ("香蕉", "香蕉\n  黄色水果\n")]
    path = _write_dictd(tmp_path, "a", entries, encoding="gb18030", compressed=True)
    upper = tmp_path / "A.INDEX"
    upper.write_bytes(path.read_bytes())
    (tmp_path / "A.DICT.DZ").write_bytes((tmp_path / "a.dict.dz").read_bytes())
    assert _lines(upper) == ["苹果", "一种水果", "香蕉", "黄色水果"]


def test_missing_sibling_and_bad_index_rejected(tmp_path):
    lonely = tmp_path / "lonely.index"
    lonely.write_text("apple\tA\tB\n", encoding="utf-8")
    assert classify_import_urls([lonely.as_uri()]) == []

    generic = tmp_path / "notes.index"
    generic.write_text("这不是词典索引\n只是普通文本\n", encoding="utf-8")
    (tmp_path / "notes.dict").write_text("正文", encoding="utf-8")
    assert classify_import_urls([generic.as_uri()]) == []

    for stem, index_text in (
        ("shape", "apple A B\n"),
        ("leading", "apple\tAA\tB\n"),
        ("badchar", "apple\tA*\tB\n"),
        ("range", f"apple\t{_b64(9999)}\t{_b64(10)}\n"),
    ):
        path = tmp_path / f"{stem}.index"
        path.write_text(index_text, encoding="utf-8")
        (tmp_path / f"{stem}.dict").write_text("apple\n  释义\n", encoding="utf-8")
        assert classify_import_urls([path.as_uri()]) == [], stem

    companion = tmp_path / "only.dict.dz"
    companion.write_bytes(gzip.compress("apple\n  释义\n".encode()))
    assert classify_import_urls([companion.as_uri()]) == []


def test_headword_only_metadata_only_empty_and_bad_dz_rejected(tmp_path):
    headword_only = _write_dictd(tmp_path, "a", [("apple", "apple\n")])
    assert classify_import_urls([headword_only.as_uri()]) == []
    metadata_only = _write_dictd(
        tmp_path, "b", [("00database-short", "00database-short\n  空词典\n")]
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []
    empty = tmp_path / "c.index"
    empty.write_bytes(b"")
    (tmp_path / "c.dict").write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []
    bad_dz = _write_dictd(tmp_path, "d", _BASIC, compressed=True)
    (tmp_path / "d.dict.dz").write_bytes(b"not gzip at all")
    assert classify_import_urls([bad_dz.as_uri()]) == []


def test_oversized_entry_skipped_others_kept(tmp_path):
    path = _write_dictd(tmp_path, "a", [("apple", "apple\n  释义\n")])
    index_text = path.read_text(encoding="utf-8")
    path.write_text(
        index_text + f"huge\tA\t{_b64(5 * 1024 * 1024)}\n", encoding="utf-8"
    )
    assert _lines(path) == ["apple", "释义"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    index_path = _write_dictd(folder, "2", [("词", "词\n  夹内释义\n")])
    (folder / "3.index").write_text("词\tA\tB\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), index_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dictd_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.index", "词\tA\tB\n")
        bundle.writestr("a.dict", "词\n  包内释义\n")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    entries = [(f"词{i}", f"词{i}\n释义{i}\n") for i in range(60_000)]
    path = _write_dictd(tmp_path, "big", entries)
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[:2] == ["词0", "释义0"]
    assert lines[-2:] == ["词49999", "释义49999"]


def test_cli_dictd_accepted_bad_and_cap(tmp_path):
    path = _write_dictd(tmp_path, "a", [("词", "词\n  释义\n")])
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "dictd 词典 .index" in usage_text("0.0.0")

    bad = tmp_path / "bad.index"
    bad.write_text("词\tA\tB\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "dictd 词典里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个dictd 词典" in decision.stderr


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


def test_text_dialog_dictd_expands_and_filter_lists_it(tmp_path):
    path = _write_dictd(tmp_path, "a", [("词", "词\n  释义\n")])
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.dsl.dz *.index" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_dictd(tmp_path):
    path = _write_dictd(tmp_path, "a", [("词", "词\n  释义\n")])
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
