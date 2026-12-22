"""系统安装包导入（ADR-929）。

盘点：压缩包与同容器包变体（ADR-865/866/928）全认，
唯 Linux 系统安装包全路不认——.deb（ar 容器 +
data.tar.* 载荷）/.rpm（lead/header + cpio 载荷）
里的 README/许可文本/字体只能先解包。改：手写有界
ar/cpio 解析 + stdlib tarfile/解压收文本/字体/快照
成员，成员口径同压缩包（路径逐段校验、链接跳过、
嵌套包不递归、从不执行包内脚本），深度放宽到 8 层
（usr/share/fonts/truetype/<族>/ 已 5 层）；顶层拖
放/粘贴/命令行/转发、三个导入对话框、文件夹内成
员都认；zstd 载荷与 .msi/.dmg/.pkg/.snap 等专有容
器不认。
"""

import bz2
import gzip
import io
import lzma
import struct
import tarfile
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


def _tar_bytes(members, mode="w:gz"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as bundle:
        for name, data in members.items():
            if isinstance(data, tuple):  # (type, linkname)
                info = tarfile.TarInfo(name)
                info.type, info.linkname = data
                bundle.addfile(info)
                continue
            raw = data.encode("utf-8") if isinstance(data, str) else data
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def _ar_member(name, data):
    header = (f"{name:<16}{0:<12}{0:<6}{0:<6}{0o100644:<8o}{len(data):<10}`\n").encode(
        "ascii"
    )
    assert len(header) == 60
    return header + data + (b"\n" if len(data) % 2 else b"")


def _make_deb(path, members=None, mode="w:gz", control=None, binary=True):
    data_name = {
        "w:gz": "data.tar.gz",
        "w:xz": "data.tar.xz",
        "w:bz2": "data.tar.bz2",
        "w": "data.tar",
    }[mode]
    parts = [b"!<arch>\n"]
    if binary:
        parts.append(_ar_member("debian-binary", b"2.0\n"))
    parts.append(
        _ar_member(
            "control.tar.gz",
            _tar_bytes(control or {"./control": "Package: probe\n"}),
        )
    )
    parts.append(
        _ar_member(
            data_name,
            _tar_bytes(
                members or {"./usr/share/doc/probe/readme.txt": "中文说明\n"},
                mode,
            ),
        )
    )
    path.write_bytes(b"".join(parts))
    return path


def _cpio_entry(name, data=b"", mode=0o100644, nlink=1):
    name_raw = name.encode("utf-8") + b"\0"
    fields = [1, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(name_raw), 0]
    header = b"070701" + "".join(f"{f:08x}" for f in fields).encode("ascii")
    out = header + name_raw
    out += b"\0" * ((-(110 + len(name_raw))) % 4)
    out += data
    out += b"\0" * ((-len(data)) % 4)
    return out


def _rpm_header(entries=0, store=b""):
    return (
        b"\x8e\xad\xe8\x01\x00\x00\x00\x00"
        + struct.pack(">II", entries, len(store))
        + b"\0" * (entries * 16)
        + store
    )


def _make_rpm(path, entries=None, compression="gz"):
    if entries is None:
        entries = [
            (
                "./usr/share/doc/probe/readme.txt",
                "中文说明\n".encode("utf-8"),
                0o100644,
            )
        ]
    payload = b"".join(_cpio_entry(n, d, m) for n, d, m in entries)
    payload += _cpio_entry("TRAILER!!!", b"", 0)
    if compression == "gz":
        payload = gzip.compress(payload)
    elif compression == "xz":
        payload = lzma.compress(payload, format=lzma.FORMAT_XZ)
    elif compression == "bz2":
        payload = bz2.compress(payload)
    elif compression == "lzma":
        payload = lzma.compress(payload, format=lzma.FORMAT_ALONE)
    elif compression == "zstd":
        payload = b"\x28\xb5\x2f\xfd" + payload
    lead = (
        b"\xed\xab\xee\xdb"
        + bytes([3, 0])
        + struct.pack(">HH", 0, 1)
        + b"probe".ljust(66, b"\0")
        + struct.pack(">HH", 1, 5)
        + b"\0" * 16
    )
    assert len(lead) == 96
    sig = _rpm_header(entries=1, store=b"\0" * 8)
    sig += b"\0" * ((-len(sig)) % 8)
    main = _rpm_header(entries=2, store=b"\0" * 16)
    path.write_bytes(lead + sig + main + payload)
    return path


def test_deb_members_only_kinds_and_deep_font(tmp_path):
    package = _make_deb(
        tmp_path / "probe.deb",
        {
            "./usr/share/doc/probe/readme.txt": "中文说明\n",
            "./usr/share/fonts/truetype/probe/probe.ttf": b"font",
            "./usr/share/probe/data.json": "{}",
            "./usr/bin/probe": b"\x7fELF",
            "./usr/share/probe/main.py": "print(1)\n",
            "./usr/share/probe/nested.deb": b"!<arch>\n",
        },
        control={
            "./control": "Package: probe\n",
            "./evil.txt": "控制段不进\n",
            "./postinst": "#!/bin/sh\n",
        },
    )
    groups = classify_import_urls([package.as_uri()])
    assert dict(_names(groups)) == {
        "text": ["readme.txt"],
        "font": ["probe.ttf"],
        "snapshot": ["data.json"],
    }
    # 成员内容逐字落缓存，不是空壳。
    text_url = dict(groups)["text"][0]
    assert Path(file_url_to_path(text_url)).read_text(encoding="utf-8") == "中文说明\n"


def test_deb_payload_variants_and_uppercase(tmp_path):
    for mode in ("w:xz", "w:bz2", "w"):
        package = _make_deb(tmp_path / f"probe-{mode[2:] or 'tar'}.deb", mode=mode)
        assert _names(classify_import_urls([package.as_uri()])) == [
            ("text", ["readme.txt"])
        ], mode
    upper = _make_deb(tmp_path / "PROBE.DEB")
    assert _names(classify_import_urls([upper.as_uri()])) == [("text", ["readme.txt"])]


def test_deb_bad_and_memberless_return_empty(tmp_path):
    garbage = tmp_path / "bad.deb"
    garbage.write_text("不是 ar", encoding="utf-8")
    assert classify_import_urls([garbage.as_uri()]) == []
    # 普通 ar 无 debian-binary 不冒充 .deb。
    no_binary = _make_deb(tmp_path / "plain.deb", binary=False)
    assert classify_import_urls([no_binary.as_uri()]) == []
    # data.tar.zst 无 stdlib 解码不认。
    zst = tmp_path / "zst.deb"
    zst.write_bytes(
        b"!<arch>\n"
        + _ar_member("debian-binary", b"2.0\n")
        + _ar_member("data.tar.zst", b"\x28\xb5\x2f\xfdjunk")
    )
    assert classify_import_urls([zst.as_uri()]) == []
    memberless = _make_deb(tmp_path / "empty.deb", {"./usr/bin/probe": b"\x7fELF"})
    assert classify_import_urls([memberless.as_uri()]) == []


def test_deb_traversal_hidden_and_symlink_rejected(tmp_path):
    package = _make_deb(
        tmp_path / "probe.deb",
        {
            "../evil.txt": "越界\n",
            "./usr/share/doc/.hidden.txt": "隐藏\n",
            "./usr/share/doc/link.txt": (tarfile.SYMTYPE, "/etc/passwd"),
            "./usr/share/doc/ok.txt": "正文\n",
        },
    )
    assert _names(classify_import_urls([package.as_uri()])) == [("text", ["ok.txt"])]


def test_rpm_members_only_kinds_and_deep_font(tmp_path):
    package = _make_rpm(
        tmp_path / "probe.rpm",
        [
            (
                "./usr/share/doc/probe/readme.txt",
                "中文说明\n".encode("utf-8"),
                0o100644,
            ),
            ("./usr/share/fonts/probe/probe.otf", b"font", 0o100644),
            ("./usr/share/probe/data.json", b"{}", 0o100644),
            ("./usr/bin/probe", b"\x7fELF", 0o100755),
            ("./usr/share/probe/nested.rpm", b"\xed\xab\xee\xdb", 0o100644),
        ],
    )
    groups = classify_import_urls([package.as_uri()])
    assert dict(_names(groups)) == {
        "text": ["readme.txt"],
        "font": ["probe.otf"],
        "snapshot": ["data.json"],
    }
    text_url = dict(groups)["text"][0]
    assert Path(file_url_to_path(text_url)).read_text(encoding="utf-8") == "中文说明\n"


def test_rpm_payload_compression_variants(tmp_path):
    for compression in ("xz", "bz2", "lzma", "none"):
        package = _make_rpm(
            tmp_path / f"probe-{compression}.rpm", compression=compression
        )
        assert _names(classify_import_urls([package.as_uri()])) == [
            ("text", ["readme.txt"])
        ], compression
    upper = _make_rpm(tmp_path / "PROBE.RPM")
    assert _names(classify_import_urls([upper.as_uri()])) == [("text", ["readme.txt"])]


def test_rpm_bad_and_memberless_return_empty(tmp_path):
    garbage = tmp_path / "bad.rpm"
    garbage.write_text("不是 rpm", encoding="utf-8")
    assert classify_import_urls([garbage.as_uri()]) == []
    zstd = _make_rpm(tmp_path / "zstd.rpm", compression="zstd")
    assert classify_import_urls([zstd.as_uri()]) == []
    truncated = _make_rpm(tmp_path / "trunc.rpm")
    truncated.write_bytes(truncated.read_bytes()[:120])
    assert classify_import_urls([truncated.as_uri()]) == []
    memberless = _make_rpm(
        tmp_path / "empty.rpm", [("./usr/bin/probe", b"\x7fELF", 0o100755)]
    )
    assert classify_import_urls([memberless.as_uri()]) == []


def test_rpm_symlink_hardlink_and_traversal_rejected(tmp_path):
    package = _make_rpm(
        tmp_path / "probe.rpm",
        [
            ("./usr/share/doc/link.txt", b"/etc/passwd", 0o120777),
            # 硬链接占位零大小不落空文件，内容条目照收。
            ("./usr/share/doc/hard.txt", b"", 0o100644),
            ("../evil.txt", "越界\n".encode("utf-8"), 0o100644),
            ("./usr/share/doc/ok.txt", "正文\n".encode("utf-8"), 0o100644),
        ],
    )
    assert _names(classify_import_urls([package.as_uri()])) == [("text", ["ok.txt"])]


def test_package_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _make_deb(folder / "2.deb", {"./usr/share/doc/inner.txt": "夹内正文\n"})
    _make_rpm(
        folder / "3.rpm",
        [("./usr/share/doc/rpm.txt", "包内正文\n".encode("utf-8"), 0o100644)],
    )
    (folder / "4.deb").write_text("不是 ar", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "inner.txt", "rpm.txt"])]


def test_folder_plus_same_package_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    package = _make_deb(folder / "a.deb")
    groups = classify_import_urls([folder.as_uri(), package.as_uri()])
    assert _names(groups) == [("text", ["readme.txt"])]


def test_package_inside_archive_not_recursive(tmp_path):
    inner = _make_deb(tmp_path / "inner.deb")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.deb")
        bundle.writestr("b.txt", "正文\n")
    groups = classify_import_urls([outer.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_excluded_installers_stay_unrecognized(tmp_path):
    for suffix in (".msi", ".dmg", ".pkg", ".snap", ".appimage", ".iso"):
        package = tmp_path / f"probe{suffix}"
        with zipfile.ZipFile(package, "w") as bundle:
            bundle.writestr("readme.txt", "中文正文\n")
        assert classify_import_urls([package.as_uri()]) == [], suffix


def test_cli_package_accepted_bad_and_cap(tmp_path):
    deb = _make_deb(tmp_path / "probe.deb")
    rpm = _make_rpm(tmp_path / "probe.rpm")
    for package in (deb, rpm):
        decision = evaluate_cli_args([str(package)], "0.0.0")
        assert decision.exit_code is None
        assert decision.open_files == (str(package),)
    assert ".deb/.rpm" in usage_text("0.0.0")

    bad = tmp_path / "bad.rpm"
    bad.write_text("不是 rpm", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "安装包里没有可导入的文件" in decision.stderr

    decision = evaluate_cli_args([str(deb)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个系统安装包" in decision.stderr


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


def test_text_dialog_package_expands_and_filter_lists_it(tmp_path):
    package = _make_deb(tmp_path / "probe.deb")
    _FakeFileDialog.files_value = [str(package)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.deb" in _FakeFileDialog.filters[0]
    assert "*.rpm" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["readme.txt"]


def test_font_dialog_paths_take_only_font_members(tmp_path):
    package = _make_rpm(
        tmp_path / "probe.rpm",
        [
            ("./usr/share/doc/readme.txt", "说明\n".encode("utf-8"), 0o100644),
            ("./usr/share/fonts/probe/probe.ttf", b"font", 0o100644),
        ],
    )
    paths = Bridge._dialog_import_paths([str(package)], "font")
    assert [Path(p).name for p in paths] == ["probe.ttf"]
    assert Bridge._dialog_import_paths([str(package)], "snapshot") == []


def test_bridge_open_import_url_accepts_package(tmp_path):
    deb = _make_deb(tmp_path / "probe.deb")
    rpm = _make_rpm(tmp_path / "probe.rpm")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(deb)) == deb.resolve().as_uri()
    assert bridge._open_import_url(str(rpm)) == rpm.resolve().as_uri()
