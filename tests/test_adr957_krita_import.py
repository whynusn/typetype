"""Krita 文档导入（ADR-957）。

盘点：.kra/.krz 是 Krita 绘画的
原生文档，全路不认——文字形状的
正文只能在 Krita 里逐层复制。
改：zip+XML 解析抽取
（documentinfo 题名与摘要先行，
形状/矢量图层 content.svg 的
text 元素按成员自然序、块间空
一行；图层名/像素/合并预览不
进），抽单个纯文本 .txt 进同一
缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、
文件夹内成员都认；没有文字形
状不认，压缩包内成员不递归。
测试数据手写 Krita 文档（与真
实文件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_MAINDOC = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<DOC editor="Krita" syntaxVersion="2">'
    '<IMAGE name="未命名画布" width="800" height="600">'
    "<layers>"
    '<LAYER name="背景" nodetype="paintlayer" filename="layer1"/>'
    '<LAYER name="标题层" nodetype="shapelayer" filename="layer2"/>'
    '<LAYER name="说明层" nodetype="vectorlayer" filename="layer10"/>'
    "</layers></IMAGE></DOC>"
)
_DOCUMENTINFO = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    "<document-info><about>"
    "<title>海报标题</title>"
    "<description>活动说明第一行</description>"
    "<subject>海报</subject>"
    "<abstract>活动说明第一行</abstract>"
    "<keyword>迎新</keyword>"
    "<initial-creator>作者</initial-creator>"
    "</about><author><full-name>作者</full-name></author></document-info>"
)
_SVG_HEAD = (
    '<svg xmlns="http://www.w3.org/2000/svg" '
    'xmlns:xlink="http://www.w3.org/1999/xlink">'
    "<defs><text>定义里不进</text></defs>"
    '<text><tspan x="10" y="20">第一行标题</tspan>'
    '<tspan x="10" y="40">第二行  正文</tspan></text>'
    '<text display="none"><tspan>隐藏文字</tspan></text>'
    "</svg>"
)
_SVG_BODY = (
    '<svg xmlns="http://www.w3.org/2000/svg">'
    "<text><tspan>说明层正文</tspan></text>"
    "</svg>"
)
_BASIC_LINES = [
    "海报标题",
    "活动说明第一行",
    "第一行标题",
    "第二行 正文",
    "",
    "说明层正文",
]


def _write(path, members=None):
    if members is None:
        members = {
            "mimetype": "application/x-krita",
            "maindoc.xml": _MAINDOC,
            "documentinfo.xml": _DOCUMENTINFO,
            "mergedimage.png": b"\x89PNG",
            "layers/layer1": b"\x00\x01",
            "layers/layer2.shapelayer/content.svg": _SVG_HEAD,
            "layers/layer10.vectorlayer/content.svg": _SVG_BODY,
        }
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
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


def test_title_abstract_and_shape_layers(tmp_path):
    path = _write(tmp_path / "a.kra")
    assert _lines(path) == _BASIC_LINES


def test_image_name_fallback_title(tmp_path):
    path = _write(
        tmp_path / "a.krz",
        {
            "maindoc.xml": _MAINDOC.replace("未命名画布", "画布名"),
            "layers/layer2.shapelayer/content.svg": _SVG_BODY,
        },
    )
    assert _lines(path) == ["画布名", "说明层正文"]


def test_title_same_as_first_line_not_duplicated(tmp_path):
    path = _write(
        tmp_path / "a.kra",
        {
            "maindoc.xml": _MAINDOC,
            "documentinfo.xml": _DOCUMENTINFO.replace("海报标题", "第一行标题"),
            "layers/layer2.shapelayer/content.svg": _SVG_HEAD,
        },
    )
    assert _lines(path) == ["活动说明第一行", "第一行标题", "第二行 正文"]


def test_uppercase_suffix(tmp_path):
    path = _write(tmp_path / "A.KRA")
    assert _lines(path) == _BASIC_LINES


def test_garbage_no_maindoc_and_wrong_root_rejected(tmp_path):
    bad = tmp_path / "bad.kra"
    bad.write_text("不是绘画文档", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []
    no_main = _write(
        tmp_path / "nomain.kra",
        {"layers/layer2.shapelayer/content.svg": _SVG_BODY},
    )
    assert classify_import_urls([no_main.as_uri()]) == []
    wrong = _write(
        tmp_path / "wrong.kra",
        {
            "maindoc.xml": "<IMAGE name='x'/>",
            "layers/layer2.shapelayer/content.svg": _SVG_BODY,
        },
    )
    assert classify_import_urls([wrong.as_uri()]) == []
    no_image = _write(
        tmp_path / "noimage.kra",
        {
            "maindoc.xml": "<DOC/>",
            "layers/layer2.shapelayer/content.svg": _SVG_BODY,
        },
    )
    assert classify_import_urls([no_image.as_uri()]) == []


def test_no_text_shape_rejected(tmp_path):
    title_only = _write(
        tmp_path / "title.kra",
        {"maindoc.xml": _MAINDOC, "documentinfo.xml": _DOCUMENTINFO},
    )
    assert classify_import_urls([title_only.as_uri()]) == []
    layers_only = _write(
        tmp_path / "layers.kra",
        {"maindoc.xml": _MAINDOC, "layers/layer1": b"\x00"},
    )
    assert classify_import_urls([layers_only.as_uri()]) == []


def test_entity_member_skipped_not_fatal(tmp_path):
    entity_svg = (
        '<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY e "正文">]>'
        '<svg xmlns="http://www.w3.org/2000/svg">'
        "<text><tspan>&e;</tspan></text></svg>"
    )
    path = _write(
        tmp_path / "a.kra",
        {
            "maindoc.xml": _MAINDOC,
            "layers/layer2.shapelayer/content.svg": entity_svg,
            "layers/layer10.vectorlayer/content.svg": _SVG_BODY,
        },
    )
    assert _lines(path) == ["未命名画布", "说明层正文"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    kra_path = _write(folder / "2.kra")
    (folder / "3.kra").write_text("不是绘画文档", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), kra_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_krita_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path / "a.kra")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.kra")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    texts = "".join(f"<text><tspan>段{i}</tspan></text>" for i in range(120_000))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg">{texts}</svg>'
    path = _write(
        tmp_path / "big.kra",
        {
            "maindoc.xml": "<DOC><IMAGE/></DOC>",
            "layers/layer2.shapelayer/content.svg": svg,
        },
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "段0"
    assert lines[-1] == "段99999"


def test_cli_krita_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.kra")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Krita 文档 .kra/.krz" in usage_text("0.0.0")

    bad = tmp_path / "bad.kra"
    bad.write_text("不是绘画文档", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Krita 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Krita 文档" in decision.stderr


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


def test_text_dialog_krita_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.kra")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.sla *.scd *.kra *.krz" in (_FakeFileDialog.filters[0])
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_krita(tmp_path):
    path = _write(tmp_path / "a.kra")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
