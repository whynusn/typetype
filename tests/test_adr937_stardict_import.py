"""StarDict 词典 .ifo 导入（ADR-937）。

盘点：StarDict 电子词典（.ifo 头 + .idx
索引 + .dict/.dict.dz 释义三件套，
GoldenDict/StarDict 的经典开源词典格
式）全路不认——词条与释义只能在词典软
件里逐条复制。改：手写有界解析三件套
（ifo 标记/版本守卫、idx 长度与词条数
对账、释义字段按类型分流、.syn 同义词
共用目标释义），词条与释义抽单个纯文
本 .txt 进同一缓存与文本预览队列，顶
层拖放/粘贴/命令行/转发、文本对话框、
文件夹内成员都认；缺件/对账不过不认，
压缩包内成员不递归。测试编码器按
StarDict 格式手写（三件套与真实文件同
形）。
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


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return _read(groups[0][1][0]).splitlines()


def _write_dict(
    folder,
    name,
    entries,
    *,
    same="",
    dz=False,
    idx_gz=False,
    offset_bits=32,
    version="2.4.2",
    bookname="",
    description="",
    syn=(),
    upper=False,
    wordcount=None,
    idxfilesize_delta=0,
    marker=True,
    omit=(),
):
    """entries: [(词条, 释义记录字节)] → .ifo 路径。"""
    dict_data = b""
    idx_data = b""
    width = 8 if offset_bits == 64 else 4
    for word, record in entries:
        idx_data += (
            word.encode("utf-8")
            + b"\x00"
            + len(dict_data).to_bytes(width, "big")
            + len(record).to_bytes(4, "big")
        )
        dict_data += record

    def ext(suffix):
        return suffix.upper() if upper else suffix

    ifo_lines = []
    if marker:
        ifo_lines.append("StarDict's dict ifo file")
    ifo_lines.append(f"version={version}")
    if bookname:
        ifo_lines.append(f"bookname={bookname}")
    if description:
        ifo_lines.append(f"description={description}")
    ifo_lines.append(f"wordcount={len(entries) if wordcount is None else wordcount}")
    if syn:
        ifo_lines.append(f"synwordcount={len(syn)}")
    ifo_lines.append(f"idxfilesize={len(idx_data) + idxfilesize_delta}")
    if offset_bits != 32:
        ifo_lines.append(f"idxoffsetbits={offset_bits}")
    if same:
        ifo_lines.append(f"sametypesequence={same}")
    ifo = folder / f"{name}{ext('.ifo')}"
    if "ifo" not in omit:
        ifo.write_text("\n".join(ifo_lines) + "\n", encoding="utf-8")
    if "idx" not in omit:
        if idx_gz:
            with gzip.open(folder / f"{name}.idx.gz", "wb") as stream:
                stream.write(idx_data)
        else:
            (folder / f"{name}{ext('.idx')}").write_bytes(idx_data)
    if "dict" not in omit:
        if dz:
            with gzip.open(folder / f"{name}.dict.dz", "wb") as stream:
                stream.write(dict_data)
        else:
            (folder / f"{name}{ext('.dict')}").write_bytes(dict_data)
    if syn and "syn" not in omit:
        (folder / f"{name}.syn").write_bytes(
            b"".join(
                word.encode("utf-8") + b"\x00" + target.to_bytes(4, "big")
                for word, target in syn
            )
        )
    return ifo


def test_same_type_sequence_front_and_synonym(tmp_path):
    ifo = _write_dict(
        tmp_path,
        "dict",
        [
            ("苹果", "píng guǒ".encode() + b"\x00" + "一种水果\n红色".encode()),
            ("香蕉", "xiāng jiāo".encode() + b"\x00" + "黄色水果".encode()),
        ],
        same="tm",
        bookname="测试词典",
        description="卷首说明<br>第二行",
        syn=[("红富士", 0)],
    )
    assert _lines(ifo) == [
        "测试词典",
        "卷首说明",
        "第二行",
        "苹果",
        "píng guǒ",
        "一种水果",
        "红色",
        "香蕉",
        "xiāng jiāo",
        "黄色水果",
        "红富士",
        "píng guǒ",
        "一种水果",
        "红色",
    ]


def test_typed_fields_html_and_binary_skips_uppercase(tmp_path):
    record = (
        b"h"
        + "<p>释义<b>加粗</b></p><script>evil()</script>".encode()
        + b"\x00"
        + b"W"
        + (4).to_bytes(4, "big")
        + b"\x01\x02\x03\x04"
        + b"r"
        + b"img.png\x00"
        + b"t"
        + b"/phonetic/"
    )
    ifo = _write_dict(tmp_path, "dict", [("词", record)], upper=True)
    assert _lines(ifo) == ["词", "释义加粗", "/phonetic/"]


def test_dictzip_and_gzipped_idx(tmp_path):
    ifo = _write_dict(
        tmp_path,
        "dict",
        [("词", "压缩释义".encode())],
        same="m",
        dz=True,
        idx_gz=True,
    )
    assert _lines(ifo) == ["词", "压缩释义"]


def test_offset_bits_64_version3(tmp_path):
    ifo = _write_dict(
        tmp_path,
        "dict",
        [("词", "六十四位偏移释义".encode())],
        same="m",
        offset_bits=64,
        version="3.0.0",
    )
    assert _lines(ifo) == ["词", "六十四位偏移释义"]


def test_bad_missing_and_mismatch_rejected(tmp_path):
    entries = [("词", "释义".encode())]
    bad_marker = _write_dict(tmp_path, "a", entries, same="m", marker=False)
    assert classify_import_urls([bad_marker.as_uri()]) == []
    missing = _write_dict(tmp_path, "b", entries, same="m", omit=("dict",))
    assert classify_import_urls([missing.as_uri()]) == []
    size_off = _write_dict(tmp_path, "c", entries, same="m", idxfilesize_delta=1)
    assert classify_import_urls([size_off.as_uri()]) == []
    count_off = _write_dict(tmp_path, "d", entries, same="m", wordcount=2)
    assert classify_import_urls([count_off.as_uri()]) == []
    # 只有资源字段、没有释义文字不冒充。
    resource_only = _write_dict(
        tmp_path, "e", [("词", b"rimg.png\x00")], bookname="空词典"
    )
    assert classify_import_urls([resource_only.as_uri()]) == []
    # .idx 单独出现不认（无词典头定类）。
    idx_only = tmp_path / "a.idx"
    assert classify_import_urls([idx_only.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    ifo = _write_dict(folder, "2", [("词", "夹内释义".encode())], same="m")
    _write_dict(folder, "3", [("词", "坏释义".encode())], same="m", marker=False)
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), ifo.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_stardict_inside_archive_not_recursive(tmp_path):
    ifo = _write_dict(tmp_path, "a", [("词", "包内释义".encode())], same="m")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(ifo, "a.ifo")
        bundle.write(tmp_path / "a.idx", "a.idx")
        bundle.write(tmp_path / "a.dict", "a.dict")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_stardict_accepted_bad_and_cap(tmp_path):
    ifo = _write_dict(tmp_path, "a", [("词", "释义".encode())], same="m")
    decision = evaluate_cli_args([str(ifo)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(ifo),)
    assert "StarDict 词典 .ifo" in usage_text("0.0.0")

    bad = _write_dict(
        tmp_path, "bad", [("词", "释义".encode())], same="m", omit=("idx",)
    )
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "StarDict 词典里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(ifo)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个StarDict 词典" in decision.stderr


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


def test_text_dialog_stardict_expands_and_filter_lists_it(tmp_path):
    ifo = _write_dict(tmp_path, "a", [("词", "释义".encode())], same="m")
    _FakeFileDialog.files_value = [str(ifo)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.ifo" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(ifo)], "font") == []


def test_bridge_open_import_url_accepts_stardict(tmp_path):
    ifo = _write_dict(tmp_path, "a", [("词", "释义".encode())], same="m")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(ifo)) == ifo.resolve().as_uri()
