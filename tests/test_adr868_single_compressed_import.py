"""ADR-868：单文件压缩导入（.txt.gz/.ttf.xz/.json.bz2）。

ADR-866 把单文件 .gz 列为已知局限（「后缀判定不出里面
装的是文本还是别的，不猜」）。其实内层后缀就在名字里：
text.txt.gz 剥一层就是 text.txt。本轮分类单点认
「可认后缀 + .gz/.bz2/.xz」一层，内层定类、foo.gz
不猜，拖放/粘贴/命令行/转发/对话框/文件夹成员同口径。
"""

import bz2
import gzip
import lzma
import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, single_compressed_kind

_OPENERS = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}


def _make_single(path, data):
    raw = data.encode("utf-8") if isinstance(data, str) else data
    with _OPENERS[path.suffix](path, "wb") as fh:
        fh.write(raw)
    return path


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_bytes()


def test_kind_inner_suffix_decides_no_guessing():
    assert single_compressed_kind("a.txt.gz") == ("text", "a.txt")
    assert single_compressed_kind("F.TTF.XZ") == ("font", "F.TTF")
    assert single_compressed_kind("s.json.bz2") == ("snapshot", "s.json")
    assert single_compressed_kind("foo.gz") == ("", "")
    assert single_compressed_kind("foo.dat.gz") == ("", "")
    assert single_compressed_kind("a.txt.gz.gz") == ("", "")
    assert single_compressed_kind("pack.tar.gz") == ("", "")  # tar 包先认
    assert single_compressed_kind("a.txt") == ("", "")


def test_classify_expands_each_compression_and_kind(tmp_path):
    text = _make_single(tmp_path / "第1章.txt.gz", "甲\n")
    font = _make_single(tmp_path / "f.otf.xz", b"font-bytes")
    snap = _make_single(tmp_path / "s.json.bz2", "{}")
    groups = classify_import_urls([text.as_uri(), font.as_uri(), snap.as_uri()])
    assert _names(groups) == [
        ("text", ["第1章.txt"]),
        ("font", ["f.otf"]),
        ("snapshot", ["s.json"]),
    ]
    assert _read(groups[0][1][0]) == "甲\n".encode()
    assert _read(groups[1][1][0]) == b"font-bytes"


def test_classify_rejects_unknown_inner_and_corrupt(tmp_path):
    unknown = _make_single(tmp_path / "foo.gz", "甲")
    corrupt = tmp_path / "bad.txt.gz"
    corrupt.write_bytes(b"not gzip at all")
    corrupt_xz = tmp_path / "bad2.txt.xz"
    corrupt_xz.write_bytes(b"\xfd7zXZ\x00 garbage")
    missing = tmp_path / "gone.txt.gz"
    assert (
        classify_import_urls(
            [unknown.as_uri(), corrupt.as_uri(), corrupt_xz.as_uri(), missing.as_uri()]
        )
        == []
    )


def test_folder_member_single_compressed_expands(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    _make_single(folder / "b.txt.gz", "乙")
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _make_single(folder / "x.png.gz", b"png")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt"])]
    assert _read(groups[0][1][1]) == "乙".encode()


def test_zip_member_single_compressed_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    inner = _make_single(tmp_path / "a.txt.gz", "甲")
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(inner, "a.txt.gz")
        zf.writestr("b.txt", "乙")
    assert _names(classify_import_urls([archive.as_uri()])) == [("text", ["b.txt"])]


def test_mixed_with_direct_file_keeps_position(tmp_path):
    first = tmp_path / "1.txt"
    first.write_text("一", encoding="utf-8")
    single = _make_single(tmp_path / "2.txt.xz", "二")
    third = tmp_path / "3.txt"
    third.write_text("三", encoding="utf-8")
    groups = classify_import_urls([first.as_uri(), single.as_uri(), third.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt", "3.txt"])]


def test_cli_accepts_single_and_rejects_corrupt(tmp_path):
    single = _make_single(tmp_path / "a.txt.gz", "甲")
    decision = evaluate_cli_args([str(single)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(single),)

    corrupt = tmp_path / "bad.json.bz2"
    corrupt.write_bytes(b"nope")
    decision = evaluate_cli_args([str(corrupt)], "0.0.0")
    assert decision.exit_code == 2
    assert "压缩文件解不开" in decision.stderr

    unknown = _make_single(tmp_path / "foo.gz", "甲")
    decision = evaluate_cli_args([str(unknown)], "0.0.0")
    assert decision.exit_code == 2
    assert "不支持的文件类型" in decision.stderr
    assert ".txt.gz" in usage_text("0.0.0")


# ---- 对话框（承接 ADR-867 的假对话框口径）----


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


def test_text_dialog_single_compressed_previews(tmp_path):
    single = _make_single(tmp_path / "only.txt.gz", "第一行\n")
    _FakeFileDialog.files_value = [str(single)]
    bridge = _build_bridge()
    loaded, path_loaded = [], []
    bridge.textFileLoaded.connect(loaded.append)
    bridge.textFilePathLoaded.connect(path_loaded.append)

    bridge.openTextFileDialog()

    assert "*.txt.gz" in _FakeFileDialog.filters[0]
    assert loaded == ["第一行"]
    assert Path(path_loaded[0]).name == "only.txt"


def test_font_dialog_single_compressed_other_kind_not_crossed(tmp_path):
    # 字体对话框选了文本的 .txt.gz（过滤器选不中、程序化
    # 注入）：只取本类，空结果走既有失败信号不串上下文。
    single = _make_single(tmp_path / "a.txt.gz", "甲")
    _FakeFileDialog.files_value = [str(single)]
    bridge = _build_bridge()
    added = []
    bridge.fontAdded.connect(lambda ok, msg: added.append((ok, msg)))

    bridge.openFontFileDialog()

    assert "*.ttf.xz" in _FakeFileDialog.filters[0]
    assert added == [(False, "压缩包里没有可导入的字体文件")]


def test_snapshot_dialog_single_compressed(tmp_path):
    single = _make_single(tmp_path / "s.json.xz", "{}")
    _FakeFileDialog.files_value = [str(single)]
    bridge = _build_bridge()

    assert bridge.importCharStatsSnapshot(dry_run=True) is True
    assert "*.json.bz2" in _FakeFileDialog.filters[0]
    called = bridge._char_stats_adapter.importSnapshot.call_args
    assert Path(called[0][0]).name == "s.json"
    assert called[0][1] is True
