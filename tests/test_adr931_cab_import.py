"""Cabinet 包导入（ADR-931）。

盘点：ISO 镜像（ADR-930）全路认后，唯微软 Cabinet
全路不认——.cab 驱动/安装包里的 README/许可文本/
字体只能先用系统工具解包。改：手写有界 CFHEADER/
CFFOLDER/CFFILE/CFDATA 解析收文本/字体/快照成员，
folder 分块 stored/MSZIP deflate（前块字典链）只解
需求区间；成员口径同压缩包（路径逐段校验、隐藏/
系统/目录属性与跨柜续接跳过、嵌套包不递归），深
度放宽到 8 层；顶层拖放/粘贴/命令行/转发、三个
导入对话框、文件夹内成员都认；Quantum/LZX folder
与 .msi/.dmg/.pkg/.snap 专有容器不认。
"""

import struct
import zipfile
import zlib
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


def _make_cab(path, files=None, folders=None, **header_opts):
    """合成 Cabinet：files=[(name, data, opts)]，folders=[压缩类型]。"""
    if files is None:
        files = [("readme.txt", "中文正文\n".encode("utf-8"), {})]
    if folders is None:
        folders = [1]
    streams = [bytearray() for _ in folders]
    entries = []
    for name, data, opts in files:
        if isinstance(data, str):
            data = data.encode("utf-8")
        folder_index = opts.get("folder", 0)
        uoff = opts.get("uoff_override", len(streams[folder_index]))
        streams[folder_index] += data
        attribs = opts.get("attribs")
        if attribs is None:
            attribs = 0x20 | (0x80 if any(ord(ch) > 127 for ch in name) else 0)
        name_bytes = opts.get("name_bytes", name.encode("utf-8"))
        entries.append(
            struct.pack(
                "<IIHHHH",
                opts.get("cb_file_override", len(data)),
                uoff,
                opts.get("i_folder_override", folder_index),
                0,
                0,
                attribs,
            )
            + name_bytes
            + bytes([0])
        )
    reserve = header_opts.get("reserve")
    cb_header_reserve, cb_folder_reserve, cb_data_reserve = reserve or (0, 0, 0)
    flags = header_opts.get("flags", 0)
    extra = b""
    if reserve:
        flags |= 0x0004
        extra += struct.pack(
            "<HBB", cb_header_reserve, cb_folder_reserve, cb_data_reserve
        )
        extra += b"R" * cb_header_reserve
    for flag, key in ((0x0001, "prev"), (0x0002, "next")):
        if key in header_opts:
            flags |= flag
            for text in header_opts[key]:
                extra += text.encode("ascii") + bytes([0])
    folder_entry_size = 8 + cb_folder_reserve
    coff_files = 36 + len(extra) + len(folders) * folder_entry_size
    entries_bytes = b"".join(entries)
    data_offset = coff_files + len(entries_bytes)
    folder_entries = []
    data_blocks = []
    corrupt = header_opts.get("corrupt_block")
    for folder_index, compression in enumerate(folders):
        stream = bytes(streams[folder_index])
        chunks = [stream[i : i + 32768] for i in range(0, len(stream), 32768)] or [b""]
        folder_start = data_offset
        previous = b""
        for block_index, chunk in enumerate(chunks):
            if compression == 1:
                compressor = zlib.compressobj(9, zlib.DEFLATED, -15, zdict=previous)
                payload = b"CK" + compressor.compress(chunk) + compressor.flush()
            else:
                payload = chunk
            cb_uncomp = len(chunk)
            if corrupt and corrupt[:2] == (folder_index, block_index):
                mode = corrupt[2]
                if mode == "bad_ck":
                    payload = b"XX" + payload[2:]
                elif mode == "garbage":
                    payload = b"CK" + b"\xff" * 16
                elif mode == "length":
                    cb_uncomp = len(chunk) + 10
            block = (
                struct.pack("<IHH", 0, len(payload), cb_uncomp)
                + b"D" * cb_data_reserve
                + payload
            )
            data_blocks.append(block)
            data_offset += len(block)
            previous = chunk
        folder_entries.append(
            struct.pack("<IHH", folder_start, len(chunks), compression)
            + b"F" * cb_folder_reserve
        )
    header = struct.pack(
        "<4sIIIII BBHHHHH".replace(" ", ""),
        header_opts.get("magic", b"MSCF"),
        0,
        header_opts.get("cb_cabinet_override", data_offset),
        0,
        coff_files,
        0,
        3,
        header_opts.get("version_major", 1),
        len(folders),
        len(files),
        flags,
        0x1234,
        0,
    )
    blob = header + extra + b"".join(folder_entries) + entries_bytes
    blob += b"".join(data_blocks)
    if "truncate_to" in header_opts:
        blob = blob[: header_opts["truncate_to"]]
    path.write_bytes(blob)
    return path


def test_cab_members_only_kinds_and_deep_font(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("readme.txt", "中文说明\n", {}),
            ("drivers\\x64\\fonts\\a\\b\\c\\probe.ttf", b"font", {}),
            ("data.json", "{}", {}),
            ("setup.exe", b"MZ", {}),
            ("main.py", "print(1)\n", {}),
            ("nested.cab", b"MSCF", {}),
        ],
    )
    groups = classify_import_urls([cabinet.as_uri()])
    assert dict(_names(groups)) == {
        "text": ["readme.txt"],
        "font": ["probe.ttf"],
        "snapshot": ["data.json"],
    }
    text_url = dict(groups)["text"][0]
    assert Path(file_url_to_path(text_url)).read_text(encoding="utf-8") == "中文说明\n"


def test_cab_stored_and_multiple_folders(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("a.txt", "甲\n", {"folder": 0}),
            ("b.md", "乙\n", {"folder": 1}),
            ("c.ttf", b"font", {"folder": 1}),
        ],
        folders=[0, 0],
    )
    assert dict(_names(classify_import_urls([cabinet.as_uri()]))) == {
        "text": ["a.txt", "b.md"],
        "font": ["c.ttf"],
    }


def test_cab_mszip_multi_block_dictionary_chain(tmp_path):
    text = "中文跟打练习。" * 4000
    cabinet = _make_cab(tmp_path / "probe.cab", [("long.txt", text, {})])
    groups = classify_import_urls([cabinet.as_uri()])
    text_url = dict(groups)["text"][0]
    assert Path(file_url_to_path(text_url)).read_text(encoding="utf-8") == text


def test_cab_reserve_and_prev_next_strings(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        reserve=(5, 3, 2),
        prev=("prev.cab", "disk1"),
        next=("next.cab", "disk3"),
    )
    assert _names(classify_import_urls([cabinet.as_uri()])) == [
        ("text", ["readme.txt"])
    ]


def test_cab_utf8_and_gbk_member_names(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("中文说明.txt", "甲\n", {}),
            (
                "ignored.txt",
                "乙\n",
                {
                    "name_bytes": "许可文本.txt".encode("gbk"),
                    "attribs": 0x20,
                },
            ),
        ],
    )
    assert _names(classify_import_urls([cabinet.as_uri()])) == [
        ("text", ["中文说明.txt", "许可文本.txt"])
    ]


def test_cab_bad_and_memberless_return_empty(tmp_path):
    garbage = tmp_path / "bad.cab"
    garbage.write_text("不是 cab", encoding="utf-8")
    assert classify_import_urls([garbage.as_uri()]) == []
    impostor = tmp_path / "zip.cab"
    with zipfile.ZipFile(impostor, "w") as bundle:
        bundle.writestr("readme.txt", "中文正文\n")
    assert classify_import_urls([impostor.as_uri()]) == []
    truncated = _make_cab(tmp_path / "trunc.cab", truncate_to=40)
    assert classify_import_urls([truncated.as_uri()]) == []
    wrong_version = _make_cab(tmp_path / "ver.cab", version_major=2)
    assert classify_import_urls([wrong_version.as_uri()]) == []
    oversized = _make_cab(tmp_path / "big.cab", cb_cabinet_override=10**9)
    assert classify_import_urls([oversized.as_uri()]) == []
    memberless = _make_cab(tmp_path / "empty.cab", [("setup.exe", b"MZ", {})])
    assert classify_import_urls([memberless.as_uri()]) == []
    upper = _make_cab(tmp_path / "PROBE.CAB")
    assert _names(classify_import_urls([upper.as_uri()])) == [("text", ["readme.txt"])]


def test_cab_quantum_lzx_folders_skipped_others_kept(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("quantum.txt", "甲\n", {"folder": 0}),
            ("lzx.txt", "乙\n", {"folder": 1}),
            ("ok.txt", "丙\n", {"folder": 2}),
        ],
        folders=[2, 3, 1],
    )
    assert _names(classify_import_urls([cabinet.as_uri()])) == [("text", ["ok.txt"])]
    only_quantum = _make_cab(tmp_path / "q.cab", [("a.txt", "甲\n", {})], folders=[2])
    assert classify_import_urls([only_quantum.as_uri()]) == []


def test_cab_continued_files_skipped_complete_kept(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("from_prev.txt", "甲\n", {"i_folder_override": 0xFFFD}),
            ("to_next.txt", "乙\n", {"i_folder_override": 0xFFFE}),
            ("both.txt", "丙\n", {"i_folder_override": 0xFFFF}),
            ("bad_folder.txt", "丁\n", {"i_folder_override": 9}),
            ("ok.txt", "戊\n", {}),
        ],
    )
    assert _names(classify_import_urls([cabinet.as_uri()])) == [("text", ["ok.txt"])]


def test_cab_hidden_system_directory_attribs_skipped(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("hidden.txt", "甲\n", {"attribs": 0x22}),
            ("system.txt", "乙\n", {"attribs": 0x24}),
            ("dir.txt", "丙\n", {"attribs": 0x30}),
            ("ok.txt", "丁\n", {}),
        ],
    )
    assert _names(classify_import_urls([cabinet.as_uri()])) == [("text", ["ok.txt"])]


def test_cab_traversal_hidden_and_absolute_names_rejected(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("../evil.txt", "甲\n", {}),
            (".hidden.txt", "乙\n", {}),
            ("a/.hidden/b.txt", "丙\n", {}),
            ("/abs.txt", "丁\n", {}),
            ("a//b.txt", "戊\n", {}),
            ("docs\\ok.txt", "己\n", {}),
        ],
    )
    assert _names(classify_import_urls([cabinet.as_uri()])) == [("text", ["ok.txt"])]


def test_cab_corrupt_folder_discarded_other_kept(tmp_path):
    for mode in ("bad_ck", "garbage", "length"):
        cabinet = _make_cab(
            tmp_path / f"probe-{mode}.cab",
            [
                ("bad.txt", "甲\n", {"folder": 0}),
                ("ok.txt", "乙\n", {"folder": 1}),
            ],
            folders=[1, 1],
            corrupt_block=(0, 0, mode),
        )
        assert _names(classify_import_urls([cabinet.as_uri()])) == [
            ("text", ["ok.txt"])
        ], mode


def test_cab_range_beyond_folder_discarded(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("far.txt", "甲\n", {"uoff_override": 9999}),
            ("huge.txt", "乙\n", {"cb_file_override": 9999}),
            ("ok.txt", "丙\n", {}),
        ],
    )
    assert _names(classify_import_urls([cabinet.as_uri()])) == [("text", ["ok.txt"])]


def test_cab_duplicate_member_later_wins_and_zero_size(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("readme.txt", "旧版\n", {}),
            ("empty.txt", b"", {}),
            ("readme.txt", "新版\n", {}),
        ],
    )
    groups = classify_import_urls([cabinet.as_uri()])
    assert _names(groups) == [("text", ["empty.txt", "readme.txt"])]
    readme_url = dict(groups)["text"][1]
    assert Path(file_url_to_path(readme_url)).read_text(encoding="utf-8") == "新版\n"


def test_cab_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _make_cab(folder / "2.cab", [("inner.txt", "包内正文\n", {})])
    (folder / "3.cab").write_text("不是 cab", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "inner.txt"])]


def test_folder_plus_same_cab_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    cabinet = _make_cab(folder / "a.cab")
    groups = classify_import_urls([folder.as_uri(), cabinet.as_uri()])
    assert _names(groups) == [("text", ["readme.txt"])]


def test_cab_inside_archive_not_recursive(tmp_path):
    inner = _make_cab(tmp_path / "inner.cab")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.cab")
        bundle.writestr("b.txt", "正文\n")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["b.txt"])]


def test_excluded_containers_stay_unrecognized(tmp_path):
    for suffix in (".msi", ".dmg", ".pkg", ".snap", ".appimage"):
        probe = tmp_path / f"probe{suffix}"
        with zipfile.ZipFile(probe, "w") as bundle:
            bundle.writestr("readme.txt", "中文正文\n")
        assert classify_import_urls([probe.as_uri()]) == [], suffix


def test_cli_cab_accepted_bad_and_cap(tmp_path):
    cabinet = _make_cab(tmp_path / "probe.cab")
    decision = evaluate_cli_args([str(cabinet)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(cabinet),)
    assert ".cab" in usage_text("0.0.0")

    bad = tmp_path / "bad.cab"
    bad.write_text("不是 cab", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Cabinet 包里没有可导入的文件" in decision.stderr

    decision = evaluate_cli_args([str(cabinet)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个Cabinet 包" in decision.stderr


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


def test_text_dialog_cab_expands_and_filter_lists_it(tmp_path):
    cabinet = _make_cab(tmp_path / "probe.cab")
    _FakeFileDialog.files_value = [str(cabinet)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.cab" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["readme.txt"]


def test_font_and_snapshot_dialog_paths_take_only_their_members(tmp_path):
    cabinet = _make_cab(
        tmp_path / "probe.cab",
        [
            ("readme.txt", "说明\n", {}),
            ("probe.ttf", b"font", {}),
            ("data.json", "{}", {}),
        ],
    )
    font_paths = Bridge._dialog_import_paths([str(cabinet)], "font")
    assert [Path(p).name for p in font_paths] == ["probe.ttf"]
    snapshot_paths = Bridge._dialog_import_paths([str(cabinet)], "snapshot")
    assert [Path(p).name for p in snapshot_paths] == ["data.json"]


def test_bridge_open_import_url_accepts_cab(tmp_path):
    cabinet = _make_cab(tmp_path / "probe.cab")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(cabinet)) == cabinet.resolve().as_uri()
