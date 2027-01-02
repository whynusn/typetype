"""compress .Z 与 LZMA-Alone 压缩导入（ADR-935）。

盘点：单文件压缩（ADR-868）只认 .gz/.bz2/.xz，
tar 家族（ADR-866）与 cpio 压缩形（ADR-934）同
样缺 Unix compress .Z（老 tar.Z/.taz 备份、老
文本归档常见）与 LZMA-Alone .lzma（.tar.lzma、
旧 RPM 载荷同形，stdlib lzma 本就可解）——两类
文件全路不认，只能先用系统工具解包。改：.Z 手
写有界 LZW 流式解码（词典前缀链存表、块模式
clear 码、8 码组对齐），.lzma 走 stdlib
FORMAT_ALONE；单文件/tar/cpio 三形同解码单点，
顶层拖放/粘贴/命令行/转发、三个导入对话框、
文件夹内成员都认；zstd/brotli/lzip 无 stdlib
解码不认。测试编码器按 compress 格式手写，产
出经 gzip -dc 外部核对一致。
"""

import io
import lzma
import tarfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import (
    classify_import_urls,
    file_url_to_path,
    single_compressed_kind,
)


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


def _compress_z(data, max_bits=16, block_mode=True, clear_after=None):
    """compress 格式编码器（测试夹具，gzip -dc 可解）。"""
    out = bytearray([0x1F, 0x9D, (0x80 if block_mode else 0) | max_bits])
    buf = bytearray()
    state = {"n_bits": 9, "free": 257 if block_mode else 256}
    table = {}
    bitbuf = 0
    bitcnt = 0
    group = 0
    emitted = 0

    def emit(code):
        nonlocal bitbuf, bitcnt, group, emitted
        bitbuf |= code << bitcnt
        bitcnt += state["n_bits"]
        group += 1
        emitted += 1
        while bitcnt >= 8:
            buf.append(bitbuf & 0xFF)
            bitbuf >>= 8
            bitcnt -= 8

    def flush_group():
        nonlocal bitbuf, bitcnt, group
        remaining = (8 - group % 8) % 8
        bitcnt += remaining * state["n_bits"]
        while bitcnt >= 8:
            buf.append(bitbuf & 0xFF)
            bitbuf >>= 8
            bitcnt -= 8
        if bitcnt:
            buf.append(bitbuf & 0xFF)
            bitbuf = 0
            bitcnt = 0
        group = 0

    if not data:
        return bytes(out)
    ent = data[0]
    cleared = False
    for byte in data[1:]:
        key = (ent, byte)
        if key in table:
            ent = table[key]
            continue
        emit(ent)
        if (
            block_mode
            and clear_after is not None
            and not cleared
            and emitted >= clear_after
        ):
            emit(256)
            flush_group()
            table = {}
            state["n_bits"] = 9
            state["free"] = 257
            cleared = True
            ent = byte
            continue
        if state["free"] < (1 << max_bits):
            table[key] = state["free"]
            state["free"] += 1
            maxcode = (1 << state["n_bits"]) - 1
            if state["free"] > maxcode + 1 and state["n_bits"] < max_bits:
                flush_group()
                state["n_bits"] += 1
        ent = byte
    emit(ent)
    if bitcnt:
        buf.append(bitbuf & 0xFF)
    return bytes(out + buf)


def _lzma_alone(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return lzma.compress(data, format=lzma.FORMAT_ALONE)


def _make_tar_bytes(members):
    sink = io.BytesIO()
    with tarfile.open(fileobj=sink, mode="w") as bundle:
        for name, data in members:
            if isinstance(data, str):
                data = data.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            bundle.addfile(info, io.BytesIO(data))
    return sink.getvalue()


def _cpio_newc(name, data=b"", mode=0o100644):
    if isinstance(data, str):
        data = data.encode("utf-8")
    name_raw = name.encode("utf-8") + b"\x00"
    fields = [1, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name_raw), 0]
    header = b"070701" + b"".join(f"{v:08x}".encode("ascii") for v in fields)
    out = header + name_raw
    out += b"\x00" * ((-(110 + len(name_raw))) % 4)
    out += data
    out += b"\x00" * ((-len(data)) % 4)
    return out


def test_single_compress_and_lzma_grouped_and_content(tmp_path):
    single = tmp_path / "第1章.txt.Z"
    single.write_bytes(_compress_z("中文正文\n第二行\n".encode()))
    groups = classify_import_urls([single.as_uri()])
    assert _names(groups) == [("text", ["第1章.txt"])]
    assert _texts(groups) == ["中文正文\n第二行\n"]

    note = tmp_path / "note.md.lzma"
    note.write_bytes(_lzma_alone("说明\n"))
    groups = classify_import_urls([note.as_uri()])
    assert _names(groups) == [("text", ["note.md"])]
    assert _texts(groups) == ["说明\n"]

    font = tmp_path / "probe.ttf.Z"
    font.write_bytes(_compress_z(b"font-bytes"))
    snapshot = tmp_path / "data.json.lzma"
    snapshot.write_bytes(_lzma_alone(b"{}"))
    groups = classify_import_urls([font.as_uri(), snapshot.as_uri()])
    assert _names(groups) == [
        ("font", ["probe.ttf"]),
        ("snapshot", ["data.json"]),
    ]


def test_single_kind_classification():
    assert single_compressed_kind("a.txt.Z") == ("text", "a.txt")
    assert single_compressed_kind("F.TTF.LZMA") == ("font", "F.TTF")
    assert single_compressed_kind("s.json.z") == ("snapshot", "s.json")
    assert single_compressed_kind("foo.Z") == ("", "")
    assert single_compressed_kind("a.txt.Z.Z") == ("", "")
    assert single_compressed_kind("a.txt.zst") == ("", "")
    assert single_compressed_kind("a.txt.br") == ("", "")
    assert single_compressed_kind("a.txt.lz") == ("", "")


def test_compress_width_boundaries_and_large(tmp_path):
    # 跨 9→10→11 位码宽与组对齐：重复模式 + 全字节表。
    data = (bytes(range(256)) * 40 + "跟打练习".encode() * 5000).decode(
        "utf-8", "ignore"
    )
    single = tmp_path / "big.txt.Z"
    single.write_bytes(_compress_z(data.encode("utf-8")))
    groups = classify_import_urls([single.as_uri()])
    # read_bytes 逐字比：内容含 \r，read_text 会做换行翻译。
    assert [
        Path(file_url_to_path(url)).read_bytes()
        for _kind, urls in groups
        for url in urls
    ] == [data.encode("utf-8")]


def test_compress_clear_code_and_non_block_mode(tmp_path):
    data = ("甲乙丙丁戊己庚辛" * 300).encode()
    cleared = tmp_path / "clear.txt.Z"
    cleared.write_bytes(_compress_z(data, clear_after=40))
    assert _texts(classify_import_urls([cleared.as_uri()])) == [data.decode()]

    plain = tmp_path / "plain.txt.Z"
    plain.write_bytes(_compress_z(data, block_mode=False))
    assert _texts(classify_import_urls([plain.as_uri()])) == [data.decode()]

    small_bits = tmp_path / "small.txt.Z"
    small_bits.write_bytes(_compress_z(data, max_bits=12))
    assert _texts(classify_import_urls([small_bits.as_uri()])) == [data.decode()]


def test_bad_streams_unrecognized(tmp_path):
    bad_z = tmp_path / "bad.txt.Z"
    bad_z.write_bytes(b"not compress at all")
    assert classify_import_urls([bad_z.as_uri()]) == []

    bad_bits = tmp_path / "bits.txt.Z"
    bad_bits.write_bytes(b"\x1f\x9d\x88" + b"\x00" * 32)
    assert classify_import_urls([bad_bits.as_uri()]) == []

    bad_lzma = tmp_path / "bad.txt.lzma"
    bad_lzma.write_bytes(b"not lzma at all, plain text")
    assert classify_import_urls([bad_lzma.as_uri()]) == []

    bad_tar = tmp_path / "bad.tar.Z"
    bad_tar.write_bytes(_compress_z(b"not a tar archive" * 10))
    assert classify_import_urls([bad_tar.as_uri()]) == []


def test_tar_compress_and_lzma_members(tmp_path):
    members = [
        ("readme.txt", "中文正文\n"),
        ("probe.ttf", b"font"),
        ("data.json", b"{}"),
        ("main.py", "code"),
    ]
    raw_tar = _make_tar_bytes(members)
    for name, payload in (
        ("pack.tar.Z", _compress_z(raw_tar)),
        ("pack.taz", _compress_z(raw_tar)),
        ("pack.tar.lzma", _lzma_alone(raw_tar)),
    ):
        package = tmp_path / name
        package.write_bytes(payload)
        groups = classify_import_urls([package.as_uri()])
        # tar 成员按深度+自然序（data.json/probe.ttf/
        # readme.txt），分组按首次出现序。
        assert _names(groups) == [
            ("snapshot", ["data.json"]),
            ("font", ["probe.ttf"]),
            ("text", ["readme.txt"]),
        ], name
        assert _texts(groups)[-1] == "中文正文\n", name


def test_cpio_compress_and_lzma_members(tmp_path):
    body = _cpio_newc("readme.txt", "中文正文\n")
    body += _cpio_newc("TRAILER!!!", b"")
    for name, payload in (
        ("pack.cpio.Z", _compress_z(body)),
        ("pack.cpio.lzma", _lzma_alone(body)),
    ):
        package = tmp_path / name
        package.write_bytes(payload)
        groups = classify_import_urls([package.as_uri()])
        assert _names(groups) == [("text", ["readme.txt"])], name
        assert _texts(groups) == ["中文正文\n"], name


def test_folder_members_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "a.txt").write_text("甲\n", encoding="utf-8")
    (folder / "b.txt.Z").write_bytes(_compress_z("乙\n".encode()))
    (folder / "c.tar.lzma").write_bytes(
        _lzma_alone(_make_tar_bytes([("inner.txt", "丙\n")]))
    )
    (folder / "d.txt.Z").write_bytes(b"bad")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "inner.txt"])]
    assert _texts(groups) == ["甲\n", "乙\n", "丙\n"]


def test_excluded_compression_stays_unrecognized(tmp_path):
    for suffix in (".zst", ".br", ".lz", ".lz4", ".rar"):
        probe = tmp_path / f"probe.txt{suffix}"
        probe.write_bytes(_compress_z("中文正文\n".encode()))
        assert classify_import_urls([probe.as_uri()]) == [], suffix


def test_cli_accepted_bad_and_usage(tmp_path):
    single = tmp_path / "a.txt.Z"
    single.write_bytes(_compress_z("甲\n".encode()))
    decision = evaluate_cli_args([str(single)], "0.0.0")
    assert decision.exit_code is None
    assert ".txt.Z" in usage_text("0.0.0")
    assert ".tar.Z" in usage_text("0.0.0")

    package = tmp_path / "pack.tar.lzma"
    package.write_bytes(_lzma_alone(_make_tar_bytes([("readme.txt", "乙\n")])))
    decision = evaluate_cli_args([str(package)], "0.0.0")
    assert decision.exit_code is None

    bad = tmp_path / "bad.txt.Z"
    bad.write_bytes(b"bad")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert ".Z/.lzma" in decision.stderr

    decision = evaluate_cli_args([str(package)] * 21, "0.0.0")
    assert decision.exit_code == 2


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


def test_text_dialog_expands_and_filter_lists_it(tmp_path):
    single = tmp_path / "only.txt.Z"
    single.write_bytes(_compress_z("第一行\n".encode()))
    _FakeFileDialog.files_value = [str(single)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.txt.Z" in _FakeFileDialog.filters[0]
    assert "*.tar.lzma" in _FakeFileDialog.filters[0]
    assert "*.cpio.Z" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["only.txt"]


def test_font_and_snapshot_dialog_paths_take_only_their_members(tmp_path):
    package = tmp_path / "pack.tar.Z"
    package.write_bytes(
        _compress_z(
            _make_tar_bytes(
                [
                    ("readme.txt", "说明\n"),
                    ("probe.ttf", b"font"),
                    ("data.json", b"{}"),
                ]
            )
        )
    )
    font_paths = Bridge._dialog_import_paths([str(package)], "font")
    assert [Path(p).name for p in font_paths] == ["probe.ttf"]
    snapshot_paths = Bridge._dialog_import_paths([str(package)], "snapshot")
    assert [Path(p).name for p in snapshot_paths] == ["data.json"]


def test_bridge_open_import_url_accepts(tmp_path):
    single = tmp_path / "a.md.lzma"
    single.write_bytes(_lzma_alone("甲\n"))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(single)) == single.resolve().as_uri()
