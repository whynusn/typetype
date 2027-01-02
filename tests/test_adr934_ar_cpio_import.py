"""ar/cpio 归档导入（ADR-934）。

盘点：7z 包（ADR-933）全路认后，Unix 经典归档
.ar/.a（静态库/字体包）与 .cpio（initramfs 形）
仍全路不认——cpio 解析单点已在 RPM/XAR 载荷里
存在，ar 头解析已在 .deb 容器里存在，唯独立
归档文件进不来。改：ar 手写有界解析（GNU 长名
表/BSD #1/ 名字前缀/符号表跳过）+ cpio 走既有
单点（newc/odc、多段拼接、gz/bz2/xz 压缩形）
收文本/字体/快照成员；成员口径同压缩包（路径
逐段校验、链接跳过、嵌套包不递归）；顶层拖放/
粘贴/命令行/转发、三个导入对话框、文件夹内
成员都认；thin ar、zstd 压缩 cpio 与 .rar/.msi/
.dmg/.snap 专有容器不认。
"""

import bz2
import gzip
import lzma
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


def _texts(groups):
    return [
        Path(file_url_to_path(url)).read_text(encoding="utf-8")
        for _kind, urls in groups
        for url in urls
    ]


def _ar_member(name, data, mode=0o100644):
    if isinstance(data, str):
        data = data.encode("utf-8")
    header = name.encode("utf-8").ljust(16, b" ") + (
        f"{0:<12}{0:<6}{0:<6}{mode:<8o}{len(data):<10}`\n"
    ).encode("ascii")
    assert len(header) == 60
    return header + data + (b"\n" if len(data) % 2 else b"")


def _make_ar(path, members=None):
    if members is None:
        members = [("readme.txt/", "中文正文\n")]
    path.write_bytes(
        b"!<arch>\n" + b"".join(_ar_member(name, data) for name, data in members)
    )
    return path


def _cpio_newc(name, data=b"", mode=0o100644, nlink=1):
    if isinstance(data, str):
        data = data.encode("utf-8")
    name_raw = name.encode("utf-8") + b"\x00"
    fields = [1, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(name_raw), 0]
    header = b"070701" + b"".join(f"{value:08x}".encode("ascii") for value in fields)
    out = header + name_raw
    out += b"\x00" * ((-(110 + len(name_raw))) % 4)
    out += data
    out += b"\x00" * ((-len(data)) % 4)
    return out


def _cpio_odc(name, data=b"", mode=0o100644):
    if isinstance(data, str):
        data = data.encode("utf-8")
    name_raw = name.encode("utf-8") + b"\x00"
    header = (
        b"070707"
        + f"{0:06o}{1:06o}{mode:06o}{0:06o}{0:06o}{1:06o}{0:06o}".encode("ascii")
        + f"{0:011o}{len(name_raw):06o}{len(data):011o}".encode("ascii")
    )
    assert len(header) == 76
    return header + name_raw + data


def _make_cpio(path, entries=None, odc=False):
    if entries is None:
        entries = [("readme.txt", "中文正文\n")]
    build = _cpio_odc if odc else _cpio_newc
    body = b"".join(build(name, data) for name, data in entries)
    body += build("TRAILER!!!", b"")
    path.write_bytes(body)
    return path


def test_ar_members_grouped_and_content(tmp_path):
    package = _make_ar(
        tmp_path / "probe.ar",
        [
            ("a.txt/", "甲\n"),
            ("probe.ttf/", b"font"),
            ("data.json/", b"{}"),
            ("main.o/", b"\x7fELF"),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [
        ("text", ["a.txt"]),
        ("snapshot", ["data.json"]),
        ("font", ["probe.ttf"]),
    ]
    assert _texts(groups)[0] == "甲\n"

    static_lib = _make_ar(tmp_path / "libprobe.A", [("说明.txt/", "乙\n")])
    groups = classify_import_urls([static_lib.as_uri()])
    assert _names(groups) == [("text", ["说明.txt"])]
    assert _texts(groups) == ["乙\n"]


def test_ar_long_names_and_symbol_tables(tmp_path):
    long_name = "very-long-readme-name.txt"
    string_table = (long_name + "/\n").encode("utf-8")
    bsd_name = "my notes/read me.txt"
    bsd_data = bsd_name.encode("utf-8") + "丙\n".encode("utf-8")
    package = tmp_path / "probe.ar"
    package.write_bytes(
        b"!<arch>\n"
        + _ar_member("/", b"\x00\x00\x00\x01")
        + _ar_member("//", string_table)
        + _ar_member("/0", "甲\n")
        + _ar_member(f"#1/{len(bsd_name.encode('utf-8'))}", bsd_data)
        + _ar_member("/SYM64/", b"\x00" * 8)
        + _ar_member("__.SYMDEF", b"\x00" * 4)
        + _ar_member("ok.txt/", "丁\n")
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["ok.txt", long_name, "read me.txt"])]
    assert _texts(groups) == ["丁\n", "甲\n", "丙\n"]


def test_cpio_newc_members_deep_path_and_chinese(tmp_path):
    package = _make_cpio(
        tmp_path / "probe.cpio",
        [
            ("./usr/share/doc/说明.txt", "甲\n"),
            ("usr/share/fonts/probe.ttf", b"font"),
            ("usr/bin/probe", b"\x7fELF"),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [
        ("text", ["说明.txt"]),
        ("font", ["probe.ttf"]),
    ]
    assert _texts(groups)[0] == "甲\n"


def test_cpio_odc_and_compressed_variants(tmp_path):
    odc = _make_cpio(tmp_path / "probe.cpio", [("a.txt", "甲\n")], odc=True)
    assert _texts(classify_import_urls([odc.as_uri()])) == ["甲\n"]

    raw = _make_cpio(tmp_path / "raw.cpio", [("a.txt", "乙\n")]).read_bytes()
    for suffix, blob in (
        (".cpio.gz", gzip.compress(raw)),
        (".cpio.bz2", bz2.compress(raw)),
        (".cpio.xz", lzma.compress(raw, format=lzma.FORMAT_XZ)),
    ):
        package = tmp_path / f"probe{suffix}"
        package.write_bytes(blob)
        assert _texts(classify_import_urls([package.as_uri()])) == ["乙\n"], suffix


def test_cpio_multi_segment_with_zero_padding(tmp_path):
    first = _make_cpio(tmp_path / "a.cpio", [("a.txt", "甲\n")]).read_bytes()
    second = _make_cpio(tmp_path / "b.cpio", [("b.txt", "乙\n")]).read_bytes()
    padding = b"\x00" * ((512 - len(first) % 512) % 512)
    package = tmp_path / "initramfs.cpio"
    package.write_bytes(first + padding + second)
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt"])]
    assert _texts(groups) == ["甲\n", "乙\n"]


def test_bad_archives_unrecognized(tmp_path):
    garbage_ar = tmp_path / "garbage.ar"
    garbage_ar.write_text("不是 ar", encoding="utf-8")
    assert classify_import_urls([garbage_ar.as_uri()]) == []

    thin = tmp_path / "thin.a"
    thin.write_bytes(b"!<thin>\n" + _ar_member("readme.txt/", "甲\n"))
    assert classify_import_urls([thin.as_uri()]) == []

    truncated = _make_ar(tmp_path / "trunc.ar")
    truncated.write_bytes(truncated.read_bytes()[:-3])
    assert classify_import_urls([truncated.as_uri()]) == []

    memberless = _make_ar(tmp_path / "empty.a", [("main.o/", b"\x7fELF")])
    assert classify_import_urls([memberless.as_uri()]) == []

    garbage_cpio = tmp_path / "garbage.cpio"
    garbage_cpio.write_text("不是 cpio", encoding="utf-8")
    assert classify_import_urls([garbage_cpio.as_uri()]) == []

    bad_gzip = tmp_path / "bad.cpio.gz"
    bad_gzip.write_text("不是 gzip", encoding="utf-8")
    assert classify_import_urls([bad_gzip.as_uri()]) == []

    plain_gzip = tmp_path / "plain.cpio.gz"
    plain_gzip.write_bytes(gzip.compress("不是 cpio\n".encode("utf-8")))
    assert classify_import_urls([plain_gzip.as_uri()]) == []


def test_ar_member_guards_skip_bad_keep_good(tmp_path):
    package = tmp_path / "probe.ar"
    package.write_bytes(
        b"!<arch>\n"
        + _ar_member("../evil.txt", "越界\n")
        + _ar_member(".hidden.txt/", "隐藏\n")
        + _ar_member("a/b/c/d/e/f.txt", "太深\n")
        + _ar_member("link.txt/", "/etc/passwd", mode=0o120777)
        + _ar_member("ok.txt/", "乙\n")
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["ok.txt"])]
    assert _texts(groups) == ["乙\n"]


def test_cpio_member_guards_skip_bad_keep_good(tmp_path):
    package = tmp_path / "probe.cpio"
    package.write_bytes(
        _cpio_newc("link.txt", b"/etc/passwd", mode=0o120777)
        + _cpio_newc("hard.txt", b"", nlink=2)
        + _cpio_newc("../evil.txt", "越界\n")
        + _cpio_newc("ok.txt", "乙\n")
        + _cpio_newc("TRAILER!!!", b"")
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["ok.txt"])]
    assert _texts(groups) == ["乙\n"]


def test_ar_duplicate_member_later_wins_and_zero_size(tmp_path):
    package = _make_ar(
        tmp_path / "probe.ar",
        [("readme.txt/", "旧版\n"), ("empty.txt/", b""), ("readme.txt/", "新版\n")],
    )
    groups = classify_import_urls([package.as_uri()])
    assert _names(groups) == [("text", ["empty.txt", "readme.txt"])]
    assert _texts(groups) == ["", "新版\n"]


def test_archive_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _make_ar(folder / "2.ar", [("inner.txt/", "包内正文\n")])
    _make_cpio(folder / "3.cpio.gz", [("cpio.txt", "归档正文\n")])
    # 3.cpio.gz 实际是未压缩 cpio 改后缀：读不出、跳过不冒充。
    (folder / "4.ar").write_text("不是 ar", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "inner.txt"])]


def test_folder_plus_same_archive_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    package = _make_ar(folder / "a.ar")
    groups = classify_import_urls([folder.as_uri(), package.as_uri()])
    assert _names(groups) == [("text", ["readme.txt"])]


def test_archive_inside_archive_not_recursive(tmp_path):
    inner = _make_ar(tmp_path / "inner.ar")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.ar")
        bundle.writestr("b.txt", "正文\n")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["b.txt"])]

    nested_zip = tmp_path / "nested.zip"
    with zipfile.ZipFile(nested_zip, "w") as bundle:
        bundle.writestr("readme.txt", "嵌套不进\n")
    package = _make_ar(
        tmp_path / "outer.ar",
        [("nested.zip/", nested_zip.read_bytes()), ("ok.txt/", "乙\n")],
    )
    assert _names(classify_import_urls([package.as_uri()])) == [("text", ["ok.txt"])]


def test_excluded_containers_stay_unrecognized(tmp_path):
    for suffix in (".msi", ".dmg", ".snap", ".appimage", ".rar", ".zst", ".lib"):
        probe = tmp_path / f"probe{suffix}"
        with zipfile.ZipFile(probe, "w") as bundle:
            bundle.writestr("readme.txt", "中文正文\n")
        assert classify_import_urls([probe.as_uri()]) == [], suffix


def test_cli_archive_accepted_bad_and_cap(tmp_path):
    package = _make_ar(tmp_path / "probe.ar")
    decision = evaluate_cli_args([str(package)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(package),)
    assert ".cpio" in usage_text("0.0.0")

    cpio_package = tmp_path / "probe.cpio.gz"
    cpio_package.write_bytes(
        gzip.compress(_make_cpio(tmp_path / "raw.cpio").read_bytes())
    )
    decision = evaluate_cli_args([str(cpio_package)], "0.0.0")
    assert decision.exit_code is None

    bad = tmp_path / "bad.ar"
    bad.write_text("不是 ar", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ar/cpio 归档里没有可导入的文件" in decision.stderr

    decision = evaluate_cli_args([str(package)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个ar/cpio 归档" in decision.stderr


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


def test_text_dialog_archive_expands_and_filter_lists_it(tmp_path):
    package = _make_ar(tmp_path / "probe.ar")
    _FakeFileDialog.files_value = [str(package)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.ar" in _FakeFileDialog.filters[0]
    assert "*.cpio" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["readme.txt"]


def test_font_and_snapshot_dialog_paths_take_only_their_members(tmp_path):
    package = _make_cpio(
        tmp_path / "probe.cpio",
        [
            ("readme.txt", "说明\n"),
            ("probe.ttf", b"font"),
            ("data.json", b"{}"),
        ],
    )
    font_paths = Bridge._dialog_import_paths([str(package)], "font")
    assert [Path(p).name for p in font_paths] == ["probe.ttf"]
    snapshot_paths = Bridge._dialog_import_paths([str(package)], "snapshot")
    assert [Path(p).name for p in snapshot_paths] == ["data.json"]


def test_bridge_open_import_url_accepts_archive(tmp_path):
    package = _make_cpio(tmp_path / "probe.cpio")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(package)) == package.resolve().as_uri()
