"""GIMP 文档导入（ADR-960）。

盘点：.xcf 是 GIMP 的原生图像
文档，全路不认——文字图层与图
像注释只能在 GIMP 里逐层复
制。改：头/属性表/图层指针表
有界 seek 解析（注释先行，文
字图层 text/markup 按图层表序
块间空行、同文去重；像素/图层
名/通道/排版键不进），抽单个
纯文本 .txt 进同一缓存与文本
预览队列，顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹内
成员都认；没有文字图层不认，
压缩包内成员不递归。测试数据
手写 XCF 结构（与真实文件同
形）。
"""

import struct
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _u32(value):
    return struct.pack(">I", value)


def _string(text):
    data = text.encode("utf-8") + b"\x00"
    return _u32(len(data)) + data


def _parasites(items):
    payload = b""
    for name, data in items:
        if isinstance(data, str):
            data = data.encode("utf-8")
        payload += _string(name) + _u32(1) + _u32(len(data)) + data
    return _u32(21) + _u32(len(payload)) + payload


def _props(items):
    out = b""
    for prop_type, payload in items:
        out += _u32(prop_type) + _u32(len(payload)) + payload
    return out + _u32(0) + _u32(0)


_TEXT_PARASITE = (
    '(text "夏日海报\\n主标题一行") '
    '(font "Sans-serif") (font-size 48) '
    "(color-rgba 0 0 0 1) (justify-mode left)"
)
_MARKUP_PARASITE = (
    '(markup "<markup><span foreground=\\"#c00000\\">'
    '副标题 &amp; 说明</span>\\n第二行 &lt;注&gt;</markup>") '
    '(font "Sans") (font-size 24)'
)


def _layer(name, parasites=(), layer_type=1):
    return (
        _u32(800)
        + _u32(600)
        + _u32(layer_type)
        + _string(name)
        + _props([(21, _parasites(parasites)[8:])] if parasites else [])
        + _u32(0)
        + _u32(0)
    )


def _xcf(version=11, layers=(), image_parasites=(), image_props=(), base_type=0):
    token = b"file" if version == 0 else b"v%03d" % version
    header = b"gimp xcf " + token + b"\x00" + _u32(800) + _u32(600)
    header += _u32(base_type)
    if version >= 4:
        header += _u32(150)
    props = list(image_props)
    if image_parasites:
        props.append((21, _parasites(image_parasites)[8:]))
    header += _props(props)
    pointer_size = 8 if version >= 11 else 4
    blobs = list(layers)
    offset = len(header) + pointer_size * (len(blobs) + 2)
    pointers = b""
    for blob in blobs:
        pointers += offset.to_bytes(pointer_size, "big")
        offset += len(blob)
    pointers += (0).to_bytes(pointer_size, "big")  # 图层表收尾
    pointers += (0).to_bytes(pointer_size, "big")  # 通道表收尾
    return header + pointers + b"".join(blobs)


def _document():
    return _xcf(
        layers=[
            _layer("夏日海报", [("gimp-text-layer", _TEXT_PARASITE)]),
            _layer("副标题", [("gimp-text-layer", _MARKUP_PARASITE)]),
            _layer("背景照片"),
        ],
        image_parasites=[
            ("gimp-comment", "给印刷厂的说明\n出血 3mm"),
            ("icc-profile", b"\x00\x01\x02" + "色彩配置不进正文".encode()),
        ],
    )


_LINES = [
    "给印刷厂的说明",
    "出血 3mm",
    "",
    "夏日海报",
    "主标题一行",
    "",
    "副标题 & 说明",
    "第二行 <注>",
]


def _write(path, data=None):
    path.write_bytes(_document() if data is None else data)
    return path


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


def test_comment_and_text_layers(tmp_path):
    path = _write(tmp_path / "poster.xcf")
    assert _lines(path) == _LINES


def test_uppercase_suffix_and_old_version(tmp_path):
    assert _lines(_write(tmp_path / "POSTER.XCF")) == _LINES
    old = _xcf(
        version=3,
        layers=[_layer("标题", [("gimp-text-layer", _TEXT_PARASITE)])],
    )
    assert _lines(_write(tmp_path / "old.xcf", old)) == ["夏日海报", "主标题一行"]


def test_indexed_colormap_length_bug_skipped(tmp_path):
    # 历史版本色表长度词误写 n+4，
    # 负载实际 3n+4：跳对了后面的
    # 注释与图层才读得到。
    colormap = _u32(2) + b"\xff\x00\x00\x00\xff\x00"
    data = _xcf(
        layers=[_layer("标题", [("gimp-text-layer", _TEXT_PARASITE)])],
        image_parasites=[("gimp-comment", "索引图注释")],
        image_props=[(1, colormap)],
        base_type=2,
    )
    # 把色表长度词改成误写的 n+4。
    at = data.index(colormap) - 4
    data = data[:at] + _u32(2 + 4) + data[at + 4 :]
    assert _lines(_write(tmp_path / "indexed.xcf", data)) == [
        "索引图注释",
        "",
        "夏日海报",
        "主标题一行",
    ]


def test_garbage_wrong_magic_and_cinepaint_rejected(tmp_path):
    bad = tmp_path / "bad.xcf"
    bad.write_text("不是文档", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []
    wrong = _write(tmp_path / "wrong.xcf", b"gimp xcf v011\x00" + b"\x00" * 40)
    assert classify_import_urls([wrong.as_uri()]) == []
    cinepaint = _xcf(
        version=100,
        layers=[_layer("标题", [("gimp-text-layer", _TEXT_PARASITE)])],
    )
    assert (
        classify_import_urls([_write(tmp_path / "cine.xcf", cinepaint).as_uri()]) == []
    )


def test_pointer_out_of_bounds_rejected(tmp_path):
    data = bytearray(_document())
    # 图层指针表第一项改到文件外
    # （指针表在图层结构之前：3 个
    # 图层指针 + 2 个收尾指针）。
    blobs_at = len(data) - sum(
        len(blob)
        for blob in [
            _layer("夏日海报", [("gimp-text-layer", _TEXT_PARASITE)]),
            _layer("副标题", [("gimp-text-layer", _MARKUP_PARASITE)]),
            _layer("背景照片"),
        ]
    )
    data[blobs_at - 40 : blobs_at - 32] = (10**9).to_bytes(8, "big")
    assert (
        classify_import_urls([_write(tmp_path / "oob.xcf", bytes(data)).as_uri()]) == []
    )


def test_comment_and_layer_names_only_rejected(tmp_path):
    data = _xcf(
        layers=[_layer("背景"), _layer("照片层")],
        image_parasites=[("gimp-comment", "只有注释")],
    )
    assert classify_import_urls([_write(tmp_path / "photo.xcf", data).as_uri()]) == []


def test_escapes_and_octal_utf8_restored(tmp_path):
    parasite = '(text "引号 \\"与\\\\斜杠\\n\\344\\270\\255\\346\\226\\207")'
    data = _xcf(layers=[_layer("标题", [("gimp-text-layer", parasite)])])
    assert _lines(_write(tmp_path / "esc.xcf", data)) == [
        '引号 "与\\斜杠',
        "中文",
    ]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write(folder / "2.xcf")
    (folder / "3.xcf").write_text("不是文档", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gimp_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path / "a.xcf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.xcf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    text = "\\n".join(f"段{i}" for i in range(120_000))
    parasite = f'(text "{text}")'
    data = _xcf(layers=[_layer("长文", [("gimp-text-layer", parasite)])])
    lines = _lines(_write(tmp_path / "big.xcf", data))
    assert len(lines) == 100_000
    assert lines[0] == "段0"
    assert lines[-1] == "段99999"


def test_cli_gimp_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "poster.xcf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GIMP 文档 .xcf" in usage_text("0.0.0")

    bad = tmp_path / "bad.xcf"
    bad.write_text("不是文档", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GIMP 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GIMP 文档" in decision.stderr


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


def test_text_dialog_gimp_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "poster.xcf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.fcstd *.xcf" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["poster.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_gimp(tmp_path):
    path = _write(tmp_path / "poster.xcf")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
