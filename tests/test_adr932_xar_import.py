"""XAR 包导入（ADR-932）。

盘点：Cabinet 包（ADR-931）全路认后，唯 macOS
安装包 .pkg 与其通用归档形 .xar 全路不认——包里
Payload 载荷的 README/许可文本/字体只能先用系统
工具解包。改：手写有界 xar! 头 + zlib TOC XML +
heap 成员段解析收文本/字体/快照成员，Payload 按
cpio（odc/newc）载荷展开、组件包只展开一层；
成员口径同压缩包（路径逐段校验、隐藏/链接跳过、
其余嵌套包不递归），深度放宽到 8 层；顶层拖放/
粘贴/命令行/转发、三个导入对话框、文件夹内成员
都认；Scripts/安装元数据从不读、不执行，
.msi/.dmg/.snap 专有容器不认。
"""

import bz2
import gzip
import lzma
import struct
import zipfile
import zlib
from pathlib import Path
from unittest.mock import MagicMock
from xml.sax.saxutils import escape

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


def _texts(groups):
    return [
        Path(file_url_to_path(url)).read_text(encoding="utf-8")
        for _kind, urls in groups
        for url in urls
    ]


def _cpio_newc(entries):
    out = bytearray()
    for index, entry in enumerate(entries):
        name, data = entry[0], entry[1]
        mode = entry[2] if len(entry) > 2 else 0o100644
        if isinstance(data, str):
            data = data.encode("utf-8")
        name_bytes = name.encode("utf-8") + bytes([0])
        fields = [
            index + 1,
            mode,
            0,
            0,
            1,
            0,
            len(data),
            0,
            0,
            0,
            0,
            len(name_bytes),
            0,
        ]
        out += b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields)
        out += name_bytes
        out += bytes([0]) * ((-(110 + len(name_bytes))) % 4)
        out += data
        out += bytes([0]) * ((-len(data)) % 4)
    out += _cpio_newc_trailer()
    return bytes(out)


def _cpio_newc_trailer():
    name_bytes = b"TRAILER!!!" + bytes([0])
    fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name_bytes), 0]
    out = b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields)
    out += name_bytes
    out += bytes([0]) * ((-(110 + len(name_bytes))) % 4)
    return out


def _cpio_odc(entries):
    out = bytearray()
    for index, entry in enumerate(entries):
        name, data = entry[0], entry[1]
        mode = entry[2] if len(entry) > 2 else 0o100644
        if isinstance(data, str):
            data = data.encode("utf-8")
        name_bytes = name.encode("utf-8") + bytes([0])
        header = (
            b"070707"
            + f"{0:06o}{index + 1:06o}{mode:06o}{0:06o}{0:06o}{1:06o}{0:06o}".encode(
                "ascii"
            )
            + f"{0:011o}{len(name_bytes):06o}{len(data):011o}".encode("ascii")
        )
        assert len(header) == 76
        out += header + name_bytes + data
    name_bytes = b"TRAILER!!!" + bytes([0])
    header = (
        b"070707"
        + f"{0:06o}{0:06o}{0:06o}{0:06o}{0:06o}{1:06o}{0:06o}".encode("ascii")
        + f"{0:011o}{len(name_bytes):06o}{0:011o}".encode("ascii")
    )
    out += header + name_bytes
    return bytes(out)


_ENCODING_STYLES = {
    "stored": "application/octet-stream",
    "gzip": "application/x-gzip",
    "bzip2": "application/x-bzip2",
    "xz": "application/x-xz",
    "lzma": "application/x-lzma",
}


def _encode(data, encoding):
    if encoding == "gzip":
        return gzip.compress(data)
    if encoding == "bzip2":
        return bz2.compress(data)
    if encoding == "xz":
        return lzma.compress(data, format=lzma.FORMAT_XZ)
    if encoding == "lzma":
        return lzma.compress(data, format=lzma.FORMAT_ALONE)
    return data


def _xar_bytes(entries, **header_opts):
    """合成 XAR：entries=[(路径, data, opts)]，目录按路径自动建。"""
    heap = bytearray()
    prepared = []
    for path, data, opts in entries:
        if isinstance(data, str):
            data = data.encode("utf-8")
        encoding = opts.get("encoding", "stored")
        archived = _encode(data, encoding)
        if opts.get("corrupt"):
            archived = bytes([archived[0] ^ 0xFF]) + archived[1:]
        offset = len(heap)
        heap += archived
        prepared.append((path, data, opts, offset, len(archived)))

    tree = {"dirs": {}, "files": []}
    for item in prepared:
        path, _data, opts, _offset, _size = item
        parts = path.split("/") if not opts.get("raw_name") else [path]
        node = tree
        for part in parts[:-1]:
            node = node["dirs"].setdefault(part, {"dirs": {}, "files": []})
        node["files"].append((parts[-1], item))

    counter = [0]

    def file_xml(name, item):
        counter[0] += 1
        _path, data, opts, offset, archived_size = item
        style = opts.get(
            "encoding_style", _ENCODING_STYLES[opts.get("encoding", "stored")]
        )
        return (
            f'<file id="{counter[0]}"><name>{escape(name)}</name>'
            f"<type>{escape(opts.get('type', 'regular file'))}</type>"
            "<data>"
            f"<length>{opts.get('length_override', len(data))}</length>"
            f"<offset>{opts.get('offset_override', offset)}</offset>"
            f"<size>{opts.get('size_override', archived_size)}</size>"
            f'<encoding style="{escape(style, {chr(34): "&quot;"})}"/>'
            "</data></file>"
        )

    def node_xml(node):
        chunks = []
        for dir_name, child in node["dirs"].items():
            counter[0] += 1
            chunks.append(
                f'<file id="{counter[0]}"><name>{escape(dir_name)}</name>'
                f"<type>directory</type>{node_xml(child)}</file>"
            )
        for name, item in node["files"]:
            chunks.append(file_xml(name, item))
        return "".join(chunks)

    toc = f"<xar><toc>{node_xml(tree)}"
    if header_opts.get("signature"):
        toc += '<signature style="RSA"><size>8</size><offset>0</offset></signature>'
    toc += "</toc></xar>"
    if header_opts.get("entity"):
        toc = '<!DOCTYPE xar [<!ENTITY boom "boom">]>' + toc.replace(
            "<xar>", "<xar>&boom;", 1
        )
    toc_bytes = toc.encode("utf-8")
    if header_opts.get("toc_corrupt"):
        toc_comp = b"\xff" * 16
    else:
        toc_comp = zlib.compress(toc_bytes)
    header = struct.pack(
        ">4sHHQQI",
        header_opts.get("magic", b"xar!"),
        28,
        header_opts.get("version", 1),
        header_opts.get("toc_comp_override", len(toc_comp)),
        header_opts.get("toc_uncomp_override", len(toc_bytes)),
        1,
    )
    blob = header + toc_comp + bytes(heap)
    if header_opts.get("truncate"):
        blob = blob[: header_opts["truncate"]]
    return blob


def _make_xar(path, entries=None, **header_opts):
    if entries is None:
        entries = [("readme.txt", "中文正文\n", {})]
    path.write_bytes(_xar_bytes(entries, **header_opts))
    return path


def _make_pkg(path, payload_entries, payload_form="odc-gzip"):
    """合成组件包：Payload cpio + Scripts/PackageInfo/Distribution。"""
    if payload_form == "odc-gzip":
        payload = gzip.compress(_cpio_odc(payload_entries))
        payload_opts = {}
    elif payload_form == "newc-raw":
        payload = _cpio_newc(payload_entries)
        payload_opts = {}
    elif payload_form == "newc-gzip-encoding":
        payload = _cpio_newc(payload_entries)
        payload_opts = {"encoding": "gzip"}
    elif payload_form == "odc-xz":
        payload = lzma.compress(_cpio_odc(payload_entries), format=lzma.FORMAT_XZ)
        payload_opts = {}
    else:
        payload = b"not a cpio payload"
        payload_opts = {}
    scripts = gzip.compress(
        _cpio_odc(
            [
                ("./preinstall", "#!/bin/sh\necho 脚本\n"),
                ("./readme.txt", "脚本里的文本不该进\n"),
            ]
        )
    )
    return _make_xar(
        path,
        [
            ("Payload", payload, payload_opts),
            ("Scripts", scripts, {}),
            ("PackageInfo", "<pkg-info/>", {}),
            ("Distribution", "<installer-gui-script/>", {}),
            ("Bom", b"\x00\x01\x02", {}),
        ],
    )


def test_xar_direct_members_grouped_and_content(tmp_path):
    package = _make_xar(
        tmp_path / "probe.xar",
        [
            ("docs/readme.txt", "说明正文\n", {}),
            ("docs/guide.md", "# 指南\n", {}),
            ("fonts/probe.ttf", b"font-bytes", {}),
            ("data.json", "{}", {}),
            ("bin/tool", b"\x7fELF", {}),
            ("notes/skip.py", "print('代码不进')\n", {}),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert dict(_names(groups)) == {
        "text": ["guide.md", "readme.txt"],
        "font": ["probe.ttf"],
        "snapshot": ["data.json"],
    }
    assert "说明正文\n" in _texts(groups)


def test_xar_member_encodings_and_uppercase_suffix(tmp_path):
    package = _make_xar(
        tmp_path / "probe.PKG",
        [
            ("a.txt", "甲\n", {"encoding": "gzip"}),
            ("b.txt", "乙\n", {"encoding": "bzip2"}),
            ("c.txt", "丙\n", {"encoding": "xz"}),
            ("d.txt", "丁\n", {"encoding": "lzma"}),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt", "d.txt"])]
    assert _texts(groups) == ["甲\n", "乙\n", "丙\n", "丁\n"]


def test_pkg_payload_odc_gzip_members(tmp_path):
    package = _make_pkg(
        tmp_path / "probe.pkg",
        [
            ("./usr/share/doc/readme.txt", "载荷说明\n"),
            ("./usr/share/fonts/truetype/probe.ttf", b"font-bytes"),
            ("./usr/bin/tool", b"\x7fELF"),
            ("./usr/share/doc/.hidden.txt", "隐藏不进\n"),
            ("./etc/link.txt", "链接不进\n", 0o120777),
            ("./usr/share/doc/empty.txt", b""),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["readme.txt"]), ("font", ["probe.ttf"])]
    assert _texts(groups)[0] == "载荷说明\n"


def test_pkg_payload_forms(tmp_path):
    for form in ("newc-raw", "newc-gzip-encoding", "odc-xz"):
        package = _make_pkg(
            tmp_path / f"probe-{form}.pkg",
            [("./readme.txt", f"{form} 正文\n")],
            payload_form=form,
        )
        groups = classify_import_urls([package.as_uri()])
        assert _names(groups) == [("text", ["readme.txt"])], form
        assert _texts(groups) == [f"{form} 正文\n"], form


def test_pkg_payload_garbage_and_scripts_not_read(tmp_path):
    package = _make_pkg(
        tmp_path / "probe.pkg",
        [("./readme.txt", "不该出现\n")],
        payload_form="garbage",
    )
    assert classify_import_urls([package.as_uri()]) == []


def test_product_archive_component_pkgs_one_level(tmp_path):
    component_a = _xar_bytes(
        [
            (
                "Payload",
                gzip.compress(_cpio_odc([("./readme.txt", "甲组件\n")])),
                {},
            ),
            ("PackageInfo", "<pkg-info/>", {}),
        ]
    )
    component_b = _xar_bytes(
        [
            (
                "Payload",
                gzip.compress(_cpio_odc([("./readme.txt", "乙组件\n")])),
                {},
            ),
        ]
    )
    deep = _xar_bytes([("inner.pkg", component_a, {})])
    package = _make_xar(
        tmp_path / "product.pkg",
        [
            ("Distribution", "<installer-gui-script/>", {}),
            ("Alpha.pkg", component_a, {}),
            ("Beta.pkg", component_b, {}),
            ("Deep.pkg", deep, {}),
        ],
        signature=True,
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["readme.txt", "readme.txt"])]
    assert sorted(_texts(groups)) == ["乙组件\n", "甲组件\n"]
    parents = {
        Path(file_url_to_path(url)).parent.name for _k, urls in groups for url in urls
    }
    assert parents == {"Alpha.pkg", "Beta.pkg"}


def test_xar_bad_packages_unrecognized(tmp_path):
    bad_magic = _make_xar(tmp_path / "magic.pkg", magic=b"PK\x03\x04")
    assert classify_import_urls([bad_magic.as_uri()]) == []

    renamed = tmp_path / "renamed.pkg"
    with zipfile.ZipFile(renamed, "w") as bundle:
        bundle.writestr("readme.txt", "中文正文\n")
    assert classify_import_urls([renamed.as_uri()]) == []

    version = _make_xar(tmp_path / "version.pkg", version=2)
    assert classify_import_urls([version.as_uri()]) == []

    toc_corrupt = _make_xar(tmp_path / "toc.pkg", toc_corrupt=True)
    assert classify_import_urls([toc_corrupt.as_uri()]) == []

    entity = _make_xar(tmp_path / "entity.pkg", entity=True)
    assert classify_import_urls([entity.as_uri()]) == []

    truncated = _make_xar(tmp_path / "truncated.pkg", truncate=40)
    assert classify_import_urls([truncated.as_uri()]) == []

    empty = _make_xar(tmp_path / "empty.xar", [("bin/tool", b"\x7fELF", {})])
    assert classify_import_urls([empty.as_uri()]) == []


def test_xar_member_guards_skip_bad_keep_good(tmp_path):
    package = _make_xar(
        tmp_path / "probe.xar",
        [
            ("ok.txt", "乙\n", {}),
            ("link.txt", "链接\n", {"type": "symlink"}),
            ("fifo.txt", "管道\n", {"type": "fifo"}),
            (".hidden.txt", "隐藏\n", {}),
            (".hiddendir/inner.txt", "隐藏目录\n", {}),
            ("../evil.txt", "越界\n", {"raw_name": True}),
            ("/abs.txt", "绝对\n", {"raw_name": True}),
            ("far.txt", "堆外\n", {"offset_override": 999999}),
            ("unknown.txt", "未知编码\n", {"encoding_style": "application/x-zstd"}),
            ("corrupt.txt", "损坏\n", {"encoding": "gzip", "corrupt": True}),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["ok.txt"])]
    assert _texts(groups) == ["乙\n"]


def test_xar_duplicate_member_later_wins_and_zero_size(tmp_path):
    package = _make_xar(
        tmp_path / "probe.xar",
        [
            ("readme.txt", "旧版\n", {}),
            ("empty.txt", b"", {}),
            ("readme.txt", "新版\n", {}),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["empty.txt", "readme.txt"])]
    assert _texts(groups) == ["", "新版\n"]


def test_xar_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _make_xar(folder / "2.pkg", [("inner.txt", "包内正文\n", {})])
    (folder / "3.pkg").write_text("不是 xar", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "inner.txt"])]


def test_folder_plus_same_xar_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    package = _make_xar(folder / "a.pkg")
    groups = classify_import_urls([folder.as_uri(), package.as_uri()])
    assert _names(groups) == [("text", ["readme.txt"])]


def test_xar_inside_archive_and_archive_inside_xar_not_recursive(tmp_path):
    inner = _make_xar(tmp_path / "inner.pkg")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.pkg")
        bundle.writestr("b.txt", "正文\n")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["b.txt"])]

    nested_zip = tmp_path / "nested.zip"
    with zipfile.ZipFile(nested_zip, "w") as bundle:
        bundle.writestr("readme.txt", "嵌套不进\n")
    package = _make_xar(
        tmp_path / "outer.xar",
        [
            ("nested.zip", nested_zip.read_bytes(), {}),
            ("ok.txt", "乙\n", {}),
        ],
    )
    assert _names(classify_import_urls([package.as_uri()])) == [("text", ["ok.txt"])]


def test_excluded_containers_stay_unrecognized(tmp_path):
    for suffix in (".msi", ".dmg", ".snap", ".appimage"):
        probe = tmp_path / f"probe{suffix}"
        with zipfile.ZipFile(probe, "w") as bundle:
            bundle.writestr("readme.txt", "中文正文\n")
        assert classify_import_urls([probe.as_uri()]) == [], suffix


def test_cli_xar_accepted_bad_and_cap(tmp_path):
    package = _make_xar(tmp_path / "probe.pkg")
    decision = evaluate_cli_args([str(package)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(package),)
    assert ".pkg" in usage_text("0.0.0")

    bad = tmp_path / "bad.pkg"
    bad.write_text("不是 xar", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XAR 包里没有可导入的文件" in decision.stderr

    decision = evaluate_cli_args([str(package)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个XAR 包" in decision.stderr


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


def test_text_dialog_xar_expands_and_filter_lists_it(tmp_path):
    package = _make_xar(tmp_path / "probe.pkg")
    _FakeFileDialog.files_value = [str(package)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.pkg" in _FakeFileDialog.filters[0]
    assert "*.xar" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["readme.txt"]


def test_font_and_snapshot_dialog_paths_take_only_their_members(tmp_path):
    package = _make_xar(
        tmp_path / "probe.pkg",
        [
            ("readme.txt", "说明\n", {}),
            ("probe.ttf", b"font", {}),
            ("data.json", "{}", {}),
        ],
    )
    font_paths = Bridge._dialog_import_paths([str(package)], "font")
    assert [Path(p).name for p in font_paths] == ["probe.ttf"]
    snapshot_paths = Bridge._dialog_import_paths([str(package)], "snapshot")
    assert [Path(p).name for p in snapshot_paths] == ["data.json"]


def test_bridge_open_import_url_accepts_xar(tmp_path):
    package = _make_xar(tmp_path / "probe.pkg")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(package)) == package.resolve().as_uri()
