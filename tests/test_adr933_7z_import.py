"""7z 包导入（ADR-933）。

盘点：XAR 包（ADR-932）全路认后，主流归档里唯
.7z 全路不认——包里 README/许可文本/字体只能先
用系统工具解包。改：手写有界签名头 + 明文/编码
头 + folder coder 图解析，stdlib lzma/bz2/zlib
解 Copy/LZMA/LZMA2/BZip2/Deflate folder 收文本/
字体/快照成员，solid 包顺序解压只留需求切片；
成员口径同压缩包（路径逐段校验、隐藏/链接跳过、
嵌套包不递归、深度同压缩包 4 层）；顶层拖放/
粘贴/命令行/转发、三个导入对话框、文件夹内成员
都认；BCJ/Delta/PPMD/AES/ZSTD folder 与 .msi/
.dmg/.snap 专有容器不认。
"""

import bz2
import lzma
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


def _texts(groups):
    return [
        Path(file_url_to_path(url)).read_text(encoding="utf-8")
        for _kind, urls in groups
        for url in urls
    ]


def _u64(value):
    if value < 0x80:
        return bytes([value])
    extra = []
    remaining = value
    while remaining:
        extra.append(remaining & 0xFF)
        remaining >>= 8
    # 首字节高位 1 的个数 = 额外字节数，余下高位放数值高段。
    count = len(extra)
    high = value >> (8 * count)
    while high >= (1 << (7 - count)):
        count += 1
        extra.append(0)
        high = value >> (8 * count)
    first = (0xFF << (8 - count)) & 0xFF | high
    return bytes([first]) + bytes(extra[:count])


def _bool_vector(bits):
    out = bytearray((len(bits) + 7) // 8)
    for index, bit in enumerate(bits):
        if bit:
            out[index // 8] |= 0x80 >> (index % 8)
    return bytes(out)


def _crc_vector(crcs):
    return b"\x01" + b"".join(struct.pack("<I", crc) for crc in crcs)


def _compress(method, data):
    if method == "copy":
        return b"\x00", b"", data
    if method == "lzma":
        filters = [
            {"id": lzma.FILTER_LZMA1, "dict_size": 1 << 20, "lc": 3, "lp": 0, "pb": 2}
        ]
        packed = lzma.compress(data, format=lzma.FORMAT_RAW, filters=filters)
        return b"\x03\x01\x01", bytes([93]) + struct.pack("<I", 1 << 20), packed
    if method == "lzma2":
        filters = [{"id": lzma.FILTER_LZMA2, "dict_size": 1 << 20}]
        packed = lzma.compress(data, format=lzma.FORMAT_RAW, filters=filters)
        return b"\x21", bytes([16]), packed
    if method == "bzip2":
        return b"\x04\x02\x02", b"", bz2.compress(data)
    if method == "deflate":
        compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = compressor.compress(data) + compressor.flush()
        return b"\x04\x01\x08", b"", packed
    if method == "ppmd":  # 未知 coder 探针：数据原样放，解码侧应跳过
        return b"\x03\x04\x01", b"\x00" * 5, data
    if method == "aes":  # 加密 coder 探针
        return b"\x06\xf1\x07\x01", b"\x00" * 10, data
    raise AssertionError(method)


def _folder(coders, bind):
    """coders: [(id, props)]，bind: [(in, out)]。"""
    out = bytearray(_u64(len(coders)))
    for coder_id, props in coders:
        main = len(coder_id) | (0x20 if props else 0)
        out.append(main)
        out += coder_id
        if props:
            out += _u64(len(props)) + props
    for in_index, out_index in bind:
        out += _u64(in_index) + _u64(out_index)
    return bytes(out)


def _streams_info(pack_pos, folders, folder_digest=True, substreams=True):
    """folders: [(coders, bind, packed, unpack, sub_sizes, sub_crcs)]。"""
    out = bytearray(b"\x06")  # kPackInfo
    out += _u64(pack_pos) + _u64(len(folders))
    out.append(0x09)
    for _c, _b, packed, _u, _s, _crc in folders:
        out += _u64(len(packed))
    out.append(0x00)
    out.append(0x07)  # kUnpackInfo
    out.append(0x0B)
    out += _u64(len(folders)) + b"\x00"
    for coders, bind, _p, _u, _s, _crc in folders:
        out += _folder(coders, bind)
    out.append(0x0C)
    for coders, _b, _p, unpack, _s, _crc in folders:
        # 单入单出链：每 coder 一个出流大小，末 coder 为 folder 总长，
        # 中间大小同总长（本构造器链内不改变长度口径）。
        for _ in coders:
            out += _u64(len(unpack))
    if folder_digest:
        out.append(0x0A)
        out += _crc_vector(
            [zlib.crc32(unpack) & 0xFFFFFFFF for _c, _b, _p, unpack, _s, _r in folders]
        )
    out.append(0x00)
    if substreams:
        out.append(0x08)  # kSubStreamsInfo
        out.append(0x0D)
        for _c, _b, _p, _u, sizes, _crc in folders:
            out += _u64(len(sizes))
        out.append(0x09)
        for _c, _b, _p, _u, sizes, _crc in folders:
            for size in sizes[:-1]:
                out += _u64(size)
        digests = []
        for _c, _b, _p, _u, sizes, crcs in folders:
            if len(sizes) != 1 or not folder_digest:
                digests.extend(crcs)
        if digests:
            out.append(0x0A)
            out += _crc_vector(digests)
        out.append(0x00)
    out.append(0x00)  # StreamsInfo kEnd
    return bytes(out)


def _files_info(entries):
    """entries: [(name, data|None, opts)]，data 为 bytes 即有流文件。"""
    out = bytearray(_u64(len(entries)))
    stream = [entry for entry in entries if entry[1] is not None]
    empty = [entry for entry in entries if entry[1] is None]

    def prop(prop_id, blob):
        return bytes([prop_id]) + _u64(len(blob)) + blob

    if stream:
        out += prop(0x09, b"".join(_u64(len(data)) for _n, data, _o in stream))
    if empty:
        out += prop(0x0E, _bool_vector([data is None for _n, data, _o in entries]))
        out += prop(
            0x0F,
            _bool_vector([bool(opts.get("empty_file")) for _n, _d, opts in empty]),
        )
        if any(opts.get("anti") for _n, _d, opts in empty):
            out += prop(
                0x10,
                _bool_vector([bool(opts.get("anti")) for _n, _d, opts in empty]),
            )
    names = b"".join((name + "\x00").encode("utf-16-le") for name, _d, _o in entries)
    out += prop(0x11, b"\x00" + names)
    if any(opts.get("attrib") for _n, _d, opts in entries):
        attribs = b"\x01" + b"".join(
            struct.pack("<I", opts.get("attrib", 0)) for _n, _d, opts in entries
        )
        out += prop(0x15, attribs)
    out.append(0x00)
    return bytes(out)


def _make_7z(
    path,
    entries=None,
    method="lzma2",
    solid=True,
    encoded_header=False,
    folder_digest=True,
    substreams=True,
    chain=False,
    methods=None,
):
    if entries is None:
        entries = [("readme.txt", "中文正文\n".encode("utf-8"), {})]
    entries = [
        (name, data, opts) if len((name, data, opts)) == 3 else (name, data, {})
        for name, data, opts in (
            entry if len(entry) == 3 else (*entry, {}) for entry in entries
        )
    ]
    stream = [entry for entry in entries if entry[1] is not None]
    groups = [stream] if solid and stream else [[entry] for entry in stream]
    folders = []
    packed_all = bytearray()
    for index, group in enumerate(groups):
        unpack = b"".join(data for _n, data, _o in group)
        group_method = methods[index] if methods else method
        coder_id, props, packed = _compress(group_method, unpack)
        if chain:
            # coder 表序 [Copy, LZMA2]、bind (0,1)：packed 先进
            # LZMA2（coder 1）再进 Copy（coder 0），图序非表序。
            coders = [(b"\x00", b""), (coder_id, props)]
            bind = [(0, 1)]
        else:
            coders = [(coder_id, props)]
            bind = []
        folders.append(
            (
                coders,
                bind,
                packed,
                unpack,
                [len(data) for _n, data, _o in group],
                [zlib.crc32(data) & 0xFFFFFFFF for _n, data, _o in group],
            )
        )
        packed_all += packed
    header = bytearray(b"\x01")
    if folders:
        header.append(0x04)
        header += _streams_info(0, folders, folder_digest, substreams)
    header.append(0x05)
    header += _files_info(entries)
    header.append(0x00)
    if encoded_header:
        coder_id, props, header_packed = _compress("lzma2", bytes(header))
        header_folder = [
            (
                [(coder_id, props)],
                [],
                header_packed,
                bytes(header),
                [len(header)],
                [zlib.crc32(bytes(header)) & 0xFFFFFFFF],
            )
        ]
        next_header = b"\x17" + _streams_info(
            len(packed_all), header_folder, True, False
        )
        body = bytes(packed_all) + header_packed
    else:
        next_header = bytes(header)
        body = bytes(packed_all)
    tail = struct.pack("<QQ", len(body), len(next_header)) + struct.pack(
        "<I", zlib.crc32(next_header) & 0xFFFFFFFF
    )
    signature = (
        b"7z\xbc\xaf'\x1c"
        + bytes([0, 4])
        + struct.pack("<I", zlib.crc32(tail) & 0xFFFFFFFF)
        + tail
    )
    path.write_bytes(signature + body + next_header)
    return path


def test_7z_solid_members_grouped_and_content(tmp_path):
    package = _make_7z(
        tmp_path / "probe.7z",
        [
            ("docs", None),
            ("docs/说明.txt", "第一章正文\n".encode("utf-8")),
            ("docs/字体.ttf", b"font-bytes"),
            ("data.json", b'{"a": 1}'),
            ("bin/tool.exe", b"MZ" + bytes(64)),
            ("readme.md", "# 标题\n".encode("utf-8")),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    # 展开序深度+自然序：data.json/readme.md 在前，
    # docs/ 下成员在后，分组序随首个成员。
    assert _names(groups) == [
        ("snapshot", ["data.json"]),
        ("text", ["readme.md", "说明.txt"]),
        ("font", ["字体.ttf"]),
    ]
    assert "第一章正文\n" in _texts(groups)


def test_7z_methods_and_uppercase_suffix(tmp_path):
    for method in ("copy", "lzma", "lzma2", "bzip2", "deflate"):
        package = _make_7z(
            tmp_path / f"probe-{method}.7z",
            [("a.txt", f"{method} 正文\n".encode("utf-8") * 50)],
            method=method,
        )
        groups = classify_import_urls([package.as_uri()])
        assert _texts(groups) == [f"{method} 正文\n" * 50], method
    upper = _make_7z(tmp_path / "PROBE.7Z")
    assert _names(classify_import_urls([upper.as_uri()])) == [("text", ["readme.txt"])]


def test_7z_non_solid_and_substream_variants(tmp_path):
    entries = [
        ("a.txt", "甲\n".encode("utf-8")),
        ("b.txt", "乙\n".encode("utf-8")),
        ("c.ttf", b"font"),
    ]
    for digest in (True, False):
        for substreams in (True, False):
            package = _make_7z(
                tmp_path / f"ns-{digest}-{substreams}.7z",
                entries,
                solid=False,
                folder_digest=digest,
                substreams=substreams,
            )
            groups = classify_import_urls([package.as_uri()])
            assert _names(groups) == [
                ("text", ["a.txt", "b.txt"]),
                ("font", ["c.ttf"]),
            ], (digest, substreams)


def test_7z_encoded_header(tmp_path):
    package = _make_7z(
        tmp_path / "encoded.7z",
        [("a.txt", "编码头正文\n".encode("utf-8")), ("b.ttf", b"font")],
        encoded_header=True,
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["a.txt"]), ("font", ["b.ttf"])]
    assert _texts(groups)[0] == "编码头正文\n"


def test_7z_coder_chain_graph_order(tmp_path):
    package = _make_7z(
        tmp_path / "chain.7z",
        [("a.txt", "链式正文\n".encode("utf-8") * 20)],
        chain=True,
    )
    assert _texts(classify_import_urls([package.as_uri()])) == ["链式正文\n" * 20]


def test_7z_unknown_and_encrypted_folders_skipped(tmp_path):
    package = _make_7z(
        tmp_path / "mixed.7z",
        [("secret.txt", b"ppmd"), ("ok.txt", "可读\n".encode("utf-8"))],
        solid=False,
        methods=["ppmd", "lzma2"],
    )
    assert _names(classify_import_urls([package.as_uri()])) == [("text", ["ok.txt"])]
    encrypted = _make_7z(
        tmp_path / "encrypted.7z",
        [("secret.txt", b"aes")],
        method="aes",
    )
    assert classify_import_urls([encrypted.as_uri()]) == []


def test_7z_solid_slice_offsets_around_big_member(tmp_path):
    big = bytes(range(256)) * 1024
    package = _make_7z(
        tmp_path / "solid.7z",
        [
            ("a.txt", "前\n".encode("utf-8")),
            ("big.bin", big),
            ("z.txt", "后\n".encode("utf-8")),
        ],
        method="copy",
    )
    groups = classify_import_urls([package.as_uri()])
    assert _texts(groups) == ["前\n", "后\n"]


def test_7z_bad_packages_unrecognized(tmp_path):
    plain = tmp_path / "plain.7z"
    plain.write_text("不是 7z", encoding="utf-8")
    assert classify_import_urls([plain.as_uri()]) == []

    renamed = tmp_path / "renamed.7z"
    with zipfile.ZipFile(renamed, "w") as bundle:
        bundle.writestr("readme.txt", "中文正文\n")
    assert classify_import_urls([renamed.as_uri()]) == []

    good = _make_7z(tmp_path / "good.7z")
    raw = bytearray(good.read_bytes())
    truncated = tmp_path / "truncated.7z"
    truncated.write_bytes(bytes(raw[: len(raw) - 5]))
    assert classify_import_urls([truncated.as_uri()]) == []

    bad_crc = tmp_path / "badcrc.7z"
    raw[-1] ^= 0xFF  # NextHeader CRC 对账失败
    bad_crc.write_bytes(bytes(raw))
    assert classify_import_urls([bad_crc.as_uri()]) == []

    empty = _make_7z(tmp_path / "empty.7z", [("docs", None)])
    assert classify_import_urls([empty.as_uri()]) == []


def test_7z_member_guards_skip_bad_keep_good(tmp_path):
    package = _make_7z(
        tmp_path / "guards.7z",
        [
            ("../escape.txt", b"x"),
            ("/abs.txt", b"x"),
            (".hidden.txt", b"x"),
            ("a/b/c/d/e/deep.txt", b"x"),
            ("link.txt", b"x", {"attrib": 0o120777 << 16}),
            ("hidden.txt", b"x", {"attrib": 0x02}),
            ("gone.txt", None, {"anti": True}),
            ("win\\path.txt", "反斜杠\n".encode("utf-8")),
            ("ok.txt", "好\n".encode("utf-8")),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["ok.txt", "path.txt"])]


def test_7z_duplicate_member_later_wins_and_zero_size(tmp_path):
    package = _make_7z(
        tmp_path / "dup.7z",
        [
            ("a.txt", "旧\n".encode("utf-8")),
            ("a.txt", "新\n".encode("utf-8")),
            ("empty.txt", None, {"empty_file": True}),
            ("zero.txt", b""),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "empty.txt", "zero.txt"])]
    assert _texts(groups) == ["新\n", "", ""]


def test_7z_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _make_7z(folder / "2.7z", [("inner.txt", "包内正文\n".encode("utf-8"))])
    (folder / "3.7z").write_text("不是 7z", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "inner.txt"])]


def test_folder_plus_same_7z_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    package = _make_7z(folder / "a.7z")
    groups = classify_import_urls([folder.as_uri(), package.as_uri()])
    assert _names(groups) == [("text", ["readme.txt"])]


def test_7z_inside_archive_and_archive_inside_7z_not_recursive(tmp_path):
    inner = _make_7z(tmp_path / "inner.7z")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.7z")
        bundle.writestr("b.txt", "正文\n")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["b.txt"])]

    nested_zip = tmp_path / "nested.zip"
    with zipfile.ZipFile(nested_zip, "w") as bundle:
        bundle.writestr("readme.txt", "嵌套不进\n")
    package = _make_7z(
        tmp_path / "outer.7z",
        [("nested.zip", nested_zip.read_bytes()), ("ok.txt", "乙\n".encode())],
    )
    assert _names(classify_import_urls([package.as_uri()])) == [("text", ["ok.txt"])]


def test_excluded_containers_stay_unrecognized(tmp_path):
    for suffix in (".msi", ".dmg", ".snap", ".appimage", ".rar", ".zst"):
        probe = tmp_path / f"probe{suffix}"
        with zipfile.ZipFile(probe, "w") as bundle:
            bundle.writestr("readme.txt", "中文正文\n")
        assert classify_import_urls([probe.as_uri()]) == [], suffix


def test_cli_7z_accepted_bad_and_cap(tmp_path):
    package = _make_7z(tmp_path / "probe.7z")
    decision = evaluate_cli_args([str(package)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(package),)
    assert ".7z" in usage_text("0.0.0")

    bad = tmp_path / "bad.7z"
    bad.write_text("不是 7z", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "7z 包里没有可导入的文件" in decision.stderr

    decision = evaluate_cli_args([str(package)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个7z 包" in decision.stderr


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


def test_text_dialog_7z_expands_and_filter_lists_it(tmp_path):
    package = _make_7z(tmp_path / "probe.7z")
    _FakeFileDialog.files_value = [str(package)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.7z" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["readme.txt"]


def test_font_and_snapshot_dialog_paths_take_only_their_members(tmp_path):
    package = _make_7z(
        tmp_path / "probe.7z",
        [
            ("readme.txt", "说明\n".encode("utf-8")),
            ("probe.ttf", b"font"),
            ("data.json", b"{}"),
        ],
    )
    font_paths = Bridge._dialog_import_paths([str(package)], "font")
    assert [Path(p).name for p in font_paths] == ["probe.ttf"]
    snapshot_paths = Bridge._dialog_import_paths([str(package)], "snapshot")
    assert [Path(p).name for p in snapshot_paths] == ["data.json"]


def test_bridge_open_import_url_accepts_7z(tmp_path):
    package = _make_7z(tmp_path / "probe.7z")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(package)) == package.resolve().as_uri()
