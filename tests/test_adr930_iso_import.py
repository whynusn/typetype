"""ISO 镜像导入（ADR-930）。

盘点：系统安装包（ADR-929）全路认后，唯 ISO9660
镜像全路不认——.iso 里的 README/许可文本/字体只能
先挂载或解包。改：手写有界目录记录解析收文本/字体/
快照成员，Joliet UCS-2 长名优先、主卷 Rock Ridge
NM 长名次之、8.3 名剥版本后缀兜底；成员口径同压缩
包（路径逐段校验、隐藏/链接/特殊文件跳过、嵌套包
不递归、引导镜像不读不执行），深度放宽到 8 层；
顶层拖放/粘贴/命令行/转发、三个导入对话框、文件
夹内成员都认；纯 UDF 与 .dmg/.img 等专有镜像不认。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_SECTOR = 2048


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _both32(value):
    return value.to_bytes(4, "little") + value.to_bytes(4, "big")


def _both16(value):
    return value.to_bytes(2, "little") + value.to_bytes(2, "big")


def _record(extent, size, flags, name_raw, system=b"", ext_attr=0, unit=0, gap=0):
    name_len = len(name_raw)
    pad = 0 if name_len % 2 else 1
    record_len = 33 + name_len + pad + len(system)
    record = bytearray(record_len)
    record[0] = record_len
    record[1] = ext_attr
    record[2:10] = _both32(extent)
    record[10:18] = _both32(size)
    record[25] = flags
    record[26] = unit
    record[27] = gap
    record[28:32] = _both16(1)
    record[32] = name_len
    record[33 : 33 + name_len] = name_raw
    record[33 + name_len + pad :] = system
    return bytes(record)


def _rr_nm(name, flags=0):
    raw = name.encode("utf-8")
    return b"NM" + bytes([5 + len(raw), 1, flags]) + raw


def _rr_sl():
    return b"SL" + bytes([5, 1, 0, 0])


def _rr_px(mode):
    entry = bytearray(44)
    entry[0:2] = b"PX"
    entry[2] = 44
    entry[3] = 1
    entry[4:12] = _both32(mode)
    return bytes(entry)


class _Node:
    def __init__(self):
        self.dirs = {}
        self.files = {}
        self.extent = 0
        self.size = 0


def _build_tree(files):
    root = _Node()
    for path, value in (files or {}).items():
        data, opts = value if isinstance(value, tuple) else (value, {})
        if isinstance(data, str):
            data = data.encode("utf-8")
        parts = path.split("/")
        node = root
        for part in parts[:-1]:
            node = node.dirs.setdefault(part, _Node())
        node.files[parts[-1]] = (data, opts)
    return root


def _encode_name(name, joliet):
    return name.encode("utf-16-be") if joliet else name.encode("ascii")


def _dir_records(node, parent, joliet, root):
    records = [
        _record(node.extent, node.size, 2, b"\x00"),
        _record(parent.extent, parent.size, 2, b"\x01"),
    ]
    for name, child in node.dirs.items():
        records.append(_record(child.extent, child.size, 2, _encode_name(name, joliet)))
    for name, entry in node.files.items():
        data, opts = entry[0], entry[1]
        fallback = entry[2] if len(entry) > 2 else 0
        extent = opts.get("extent_override", fallback)
        if extent == "root":
            extent = root.extent
        size = opts.get("size_override", len(data))
        if size == "root_size":
            size = root.size
        records.append(
            _record(
                extent,
                size,
                opts.get("flags", 0),
                _encode_name(opts.get("name_override", name), joliet),
                opts.get("system", b""),
                ext_attr=opts.get("ext_attr", 0),
                unit=opts.get("unit", 0),
                gap=opts.get("gap", 0),
            )
        )
    # 记录不跨扇区：放不下就零填充到下一扇区。
    out = bytearray()
    for record in records:
        if len(out) % _SECTOR + len(record) > _SECTOR:
            out += b"\x00" * (_SECTOR - len(out) % _SECTOR)
        out += record
    out += b"\x00" * ((-len(out)) % _SECTOR)
    return bytes(out)


def _allocate(node, cursor, joliet):
    """给目录/文件分配 extent，返回新 cursor（扇区号）。"""
    # 先占目录自身（大小由记录长决定，与 extent 无关）。
    node.extent = cursor
    placeholder = _dir_records(node, node, joliet, node)
    node.size = len(placeholder)
    cursor += max(1, node.size // _SECTOR)
    for child in node.dirs.values():
        cursor = _allocate(child, cursor, joliet)
    for name, (data, opts) in list(node.files.items()):
        sectors = max(1, (len(data) + _SECTOR - 1) // _SECTOR)
        node.files[name] = (data, opts, cursor)
        cursor += sectors + opts.get("ext_attr", 0)
    return cursor


def _write_tree(image, node, parent, joliet, root):
    data = _dir_records(node, parent, joliet, root)
    image[node.extent * _SECTOR : node.extent * _SECTOR + len(data)] = data
    for child in node.dirs.values():
        _write_tree(image, child, node, joliet, root)
    for data_bytes, opts, extent in node.files.values():
        start = (extent + opts.get("ext_attr", 0)) * _SECTOR
        image[start : start + len(data_bytes)] = data_bytes


def _descriptor(kind, root, total_sectors, joliet=False):
    descriptor = bytearray(_SECTOR)
    descriptor[0] = kind
    descriptor[1:6] = b"CD001"
    descriptor[6] = 1
    descriptor[80:88] = _both32(total_sectors)
    descriptor[120:124] = _both16(1)
    descriptor[124:128] = _both16(1)
    descriptor[128:132] = _both16(_SECTOR)
    if joliet:
        descriptor[88:91] = b"%/E"
    descriptor[156:190] = _record(root.extent, root.size, 2, b"\x00")
    return bytes(descriptor)


def _make_iso(path, files=None, joliet_files=None):
    primary = _build_tree(
        files if files is not None else {"README.TXT;1": "中文说明\n"}
    )
    cursor = 19 if joliet_files is not None else 18
    cursor = _allocate(primary, cursor, joliet=False)
    joliet = None
    if joliet_files is not None:
        joliet = _build_tree(joliet_files)
        cursor = _allocate(joliet, cursor, joliet=True)
    image = bytearray(cursor * _SECTOR)
    image[16 * _SECTOR : 17 * _SECTOR] = _descriptor(1, primary, cursor)
    sector = 17
    if joliet is not None:
        image[sector * _SECTOR : (sector + 1) * _SECTOR] = _descriptor(
            2, joliet, cursor, joliet=True
        )
        sector += 1
    terminator = bytearray(_SECTOR)
    terminator[0] = 255
    terminator[1:6] = b"CD001"
    terminator[6] = 1
    image[sector * _SECTOR : (sector + 1) * _SECTOR] = terminator
    _write_tree(image, primary, primary, joliet=False, root=primary)
    if joliet is not None:
        _write_tree(image, joliet, joliet, joliet=True, root=joliet)
    path.write_bytes(bytes(image))
    return path


def test_iso_members_only_kinds_and_deep_font(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {
            "README.TXT;1": "中文说明\n",
            "A/B/C/D/E/F/G/PROBE.TTF;1": b"font",
            "DATA.JSON;1": "{}",
            "SETUP.EXE;1": b"MZ",
            "MAIN.PY;1": "print(1)\n",
            "NESTED.ISO;1": b"CD001",
            "BOOT/BOOT.IMG;1": b"boot",
        },
    )
    groups = classify_import_urls([image.as_uri()])
    assert dict(_names(groups)) == {
        "text": ["README.TXT"],
        "font": ["PROBE.TTF"],
        "snapshot": ["DATA.JSON"],
    }
    text_url = dict(groups)["text"][0]
    assert Path(file_url_to_path(text_url)).read_text(encoding="utf-8") == "中文说明\n"


def test_iso_joliet_long_chinese_names_preferred(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {"README.TXT;1": "主卷名\n", "FONT.TTF;1": b"font"},
        joliet_files={
            "中文说明文档.txt": "中文说明\n",
            "字体/探针字体.ttf": b"font",
            "数据.json": "{}",
        },
    )
    groups = classify_import_urls([image.as_uri()])
    assert dict(_names(groups)) == {
        "text": ["中文说明文档.txt"],
        "font": ["探针字体.ttf"],
        "snapshot": ["数据.json"],
    }


def test_iso_rock_ridge_long_name_and_continue(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {
            "README.TXT;1": (
                "中文说明\n",
                {"system": _rr_nm("a-very-long-readme-name.txt")},
            ),
            "FONT.TTF;1": (
                b"font",
                {"system": _rr_nm("probe-", flags=1) + _rr_nm("font-file.ttf")},
            ),
            # NM 续接走 CE 才补得全：回落 8.3 名，不拿半截名。
            "OTHER.TXT;1": ("另一份\n", {"system": _rr_nm("half-", flags=1)}),
        },
    )
    assert dict(_names(classify_import_urls([image.as_uri()]))) == {
        "text": ["a-very-long-readme-name.txt", "OTHER.TXT"],
        "font": ["probe-font-file.ttf"],
    }


def test_iso_bad_and_memberless_return_empty(tmp_path):
    garbage = tmp_path / "bad.iso"
    garbage.write_text("不是 iso", encoding="utf-8")
    assert classify_import_urls([garbage.as_uri()]) == []
    # zip 改后缀无 CD001 不冒充 .iso。
    impostor = tmp_path / "zip.iso"
    with zipfile.ZipFile(impostor, "w") as bundle:
        bundle.writestr("readme.txt", "中文正文\n")
    assert classify_import_urls([impostor.as_uri()]) == []
    truncated = _make_iso(tmp_path / "trunc.iso")
    truncated.write_bytes(truncated.read_bytes()[: 16 * _SECTOR])
    assert classify_import_urls([truncated.as_uri()]) == []
    memberless = _make_iso(tmp_path / "empty.iso", {"SETUP.EXE;1": b"MZ"})
    assert classify_import_urls([memberless.as_uri()]) == []
    upper = _make_iso(tmp_path / "PROBE.ISO")
    assert _names(classify_import_urls([upper.as_uri()])) == [("text", ["README.TXT"])]


def test_iso_hidden_associated_multi_interleaved_rejected(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {
            "HIDDEN.TXT;1": ("隐藏\n", {"flags": 0x01}),
            "ASSOC.TXT;1": ("关联\n", {"flags": 0x04}),
            "MULTI.TXT;1": ("多段\n", {"flags": 0x80}),
            "INTER.TXT;1": ("交错\n", {"unit": 1, "gap": 1}),
            "LINK.TXT;1": ("/etc/passwd", {"system": _rr_sl()}),
            "DEV.TXT;1": ("设备\n", {"system": _rr_px(0o020644)}),
            "OK.TXT;1": "正文\n",
        },
    )
    assert _names(classify_import_urls([image.as_uri()])) == [("text", ["OK.TXT"])]


def test_iso_traversal_hidden_and_slash_names_rejected(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {"README.TXT;1": "主卷\n"},
        joliet_files={
            "evil.txt": ("越界\n", {"name_override": ".."}),
            ".hidden.txt": "隐藏\n",
            "slash.txt": ("斜杠\n", {"name_override": "a/b.txt"}),
            "ok.txt": "正文\n",
        },
    )
    assert _names(classify_import_urls([image.as_uri()])) == [("text", ["ok.txt"])]


def test_iso_out_of_bounds_and_dir_loop_bounded(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {
            "HUGE.TXT;1": ("正文\n", {"size_override": 10**9}),
            "LOOP.TXT;1": (
                "环\n",
                {
                    "flags": 0x02,
                    "extent_override": "root",
                    "size_override": "root_size",
                },
            ),
            "OK.TXT;1": "正文\n",
        },
    )
    assert _names(classify_import_urls([image.as_uri()])) == [("text", ["OK.TXT"])]


def test_iso_many_entries_cross_sector_padding(tmp_path):
    files = {f"F{index:03d}.BIN;1": b"x" for index in range(80)}
    files["ZZZ.TXT;1"] = "尾部正文\n"
    image = _make_iso(tmp_path / "probe.iso", files)
    assert _names(classify_import_urls([image.as_uri()])) == [("text", ["ZZZ.TXT"])]


def test_iso_extended_attribute_data_offset(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {"README.TXT;1": ("中文说明\n", {"ext_attr": 1})},
    )
    groups = classify_import_urls([image.as_uri()])
    text_url = dict(groups)["text"][0]
    assert Path(file_url_to_path(text_url)).read_text(encoding="utf-8") == "中文说明\n"


def test_iso_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _make_iso(folder / "2.iso", {"INNER.TXT;1": "镜像内正文\n"})
    (folder / "3.iso").write_text("不是 iso", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "INNER.TXT"])]


def test_folder_plus_same_iso_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    image = _make_iso(folder / "a.iso")
    groups = classify_import_urls([folder.as_uri(), image.as_uri()])
    assert _names(groups) == [("text", ["README.TXT"])]


def test_iso_inside_archive_not_recursive(tmp_path):
    inner = _make_iso(tmp_path / "inner.iso")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.iso")
        bundle.writestr("b.txt", "正文\n")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["b.txt"])]


def test_excluded_images_stay_unrecognized(tmp_path):
    for suffix in (".dmg", ".img", ".toast", ".bin"):
        image = tmp_path / f"probe{suffix}"
        with zipfile.ZipFile(image, "w") as bundle:
            bundle.writestr("readme.txt", "中文正文\n")
        assert classify_import_urls([image.as_uri()]) == [], suffix


def test_cli_iso_accepted_bad_and_cap(tmp_path):
    image = _make_iso(tmp_path / "probe.iso")
    decision = evaluate_cli_args([str(image)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(image),)
    assert ".iso" in usage_text("0.0.0")

    bad = tmp_path / "bad.iso"
    bad.write_text("不是 iso", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ISO 镜像里没有可导入的文件" in decision.stderr

    decision = evaluate_cli_args([str(image)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个ISO 镜像" in decision.stderr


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


def test_text_dialog_iso_expands_and_filter_lists_it(tmp_path):
    image = _make_iso(tmp_path / "probe.iso")
    _FakeFileDialog.files_value = [str(image)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.iso" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["README.TXT"]


def test_font_dialog_paths_take_only_font_members(tmp_path):
    image = _make_iso(
        tmp_path / "probe.iso",
        {"README.TXT;1": "说明\n", "PROBE.TTF;1": b"font"},
    )
    paths = Bridge._dialog_import_paths([str(image)], "font")
    assert [Path(p).name for p in paths] == ["PROBE.TTF"]
    assert Bridge._dialog_import_paths([str(image)], "snapshot") == []


def test_bridge_open_import_url_accepts_iso(tmp_path):
    image = _make_iso(tmp_path / "probe.iso")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(image)) == image.resolve().as_uri()
