"""FreeCAD 文档导入（ADR-959）。

盘点：.FCStd 是 FreeCAD 三维建
模的原生文档，全路不认——对象
标签、注释、标注文字与电子表
格文字只能在 FreeCAD 里逐个复
制。改：zip 容器 Document.xml
解析抽取（文档标签与注释先
行，对象改名标签/注释/说明/
标注文字/电子表格文字格按文档
序、同文去重；自动标签/公式/
纯数字格/形状与视图不进），抽
单个纯文本 .txt 进同一缓存与文
本预览队列，顶层拖放/粘贴/命
令行/转发、文本对话框、文件夹
内成员都认；只有几何不认，压
缩包内成员不递归。测试数据手
写 FCStd 容器（与真实文件同
形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_DOCUMENT = """<?xml version="1.0" encoding="UTF-8"?>
<Document SchemaVersion="4" ProgramVersion="1.0" FileVersion="1">
  <Properties Count="2">
    <Property name="Label" type="App::PropertyString">
      <String value="电源外壳"/>
    </Property>
    <Property name="Comment" type="App::PropertyString">
      <String value="壁厚 2mm，注塑成型"/>
    </Property>
  </Properties>
  <Objects Count="5">
    <Object name="Body" id="100">
      <Properties Count="2">
        <Property name="Label" type="App::PropertyString">
          <String value="外壳主体"/>
        </Property>
        <Property name="Length" type="App::PropertyLength">
          <Float value="80.0"/>
        </Property>
      </Properties>
    </Object>
    <Object name="Pad" id="101">
      <Properties Count="1">
        <Property name="Label" type="App::PropertyString">
          <String value="Pad"/>
        </Property>
      </Properties>
    </Object>
    <Object name="Sketch" id="102">
      <Properties Count="2">
        <Property name="Label" type="App::PropertyString">
          <String value="底面草图"/>
        </Property>
        <Property name="Description" type="App::PropertyString">
          <String value="外壳主体"/>
        </Property>
      </Properties>
    </Object>
    <Object name="Annotation" id="103">
      <Properties Count="2">
        <Property name="Label" type="App::PropertyString">
          <String value="Annotation"/>
        </Property>
        <Property name="Text" type="App::PropertyStringList">
          <StringList Count="2">
            <String value="注意：螺丝孔避开筋位"/>
            <String value="第二行标注"/>
          </StringList>
        </Property>
      </Properties>
    </Object>
    <Object name="Spreadsheet" id="104">
      <Properties Count="1">
        <Property name="cells" type="Spreadsheet::PropertySheet">
          <Sheet>
            <Cells Count="4">
              <Cell address="A1" content="参数表"/>
              <Cell address="A2" content="壁厚"/>
              <Cell address="B2" content="2.5"/>
              <Cell address="B3" content="=B2*2"/>
            </Cells>
          </Sheet>
        </Property>
      </Properties>
    </Object>
  </Objects>
  <ObjectDeps Count="0"/>
</Document>
"""
_LINES = [
    "电源外壳",
    "壁厚 2mm，注塑成型",
    "外壳主体",
    "底面草图",
    "注意：螺丝孔避开筋位",
    "第二行标注",
    "参数表",
    "壁厚",
]

_GEOMETRY_ONLY = """<?xml version="1.0" encoding="UTF-8"?>
<Document SchemaVersion="4" ProgramVersion="1.0" FileVersion="1">
  <Objects Count="1">
    <Object name="Box" id="100">
      <Properties Count="2">
        <Property name="Label" type="App::PropertyString">
          <String value="Box"/>
        </Property>
        <Property name="Length" type="App::PropertyLength">
          <Float value="10.0"/>
        </Property>
      </Properties>
    </Object>
  </Objects>
</Document>
"""


def _write(path, document=_DOCUMENT, extra=None):
    with zipfile.ZipFile(path, "w") as bundle:
        if document is not None:
            bundle.writestr("Document.xml", document)
        bundle.writestr("GuiDocument.xml", "<Document/>")
        bundle.writestr("PartShape.brp", "几何数据不进正文")
        for name, data in (extra or {}).items():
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


def test_document_labels_annotation_and_sheet_text(tmp_path):
    path = _write(tmp_path / "a.FCStd")
    assert _lines(path) == _LINES


def test_uppercase_and_lowercase_suffix(tmp_path):
    assert _lines(_write(tmp_path / "A.FCSTD")) == _LINES
    assert _lines(_write(tmp_path / "b.fcstd")) == _LINES


def test_garbage_missing_document_and_wrong_root_rejected(tmp_path):
    bad = tmp_path / "bad.FCStd"
    bad.write_text("不是文档", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []
    missing = _write(tmp_path / "missing.FCStd", document=None)
    assert classify_import_urls([missing.as_uri()]) == []
    wrong = _write(tmp_path / "wrong.FCStd", document="<Workbook/>")
    assert classify_import_urls([wrong.as_uri()]) == []
    broken = _write(tmp_path / "broken.FCStd", document="<Document><Objects>")
    assert classify_import_urls([broken.as_uri()]) == []


def test_geometry_and_auto_labels_only_rejected(tmp_path):
    path = _write(tmp_path / "geo.FCStd", document=_GEOMETRY_ONLY)
    assert classify_import_urls([path.as_uri()]) == []


def test_document_label_only_rejected(tmp_path):
    document = _GEOMETRY_ONLY.replace(
        "<Objects",
        '<Properties Count="1"><Property name="Label" '
        'type="App::PropertyString"><String value="只有题名"/>'
        "</Property></Properties><Objects",
    )
    path = _write(tmp_path / "title.FCStd", document=document)
    assert classify_import_urls([path.as_uri()]) == []


def test_quoted_text_cell_and_multiline_comment(tmp_path):
    document = _DOCUMENT.replace('content="参数表"', 'content="\'参数表"').replace(
        'value="壁厚 2mm，注塑成型"', 'value="第一行&#10;第二行"'
    )
    lines = _lines(_write(tmp_path / "a.FCStd", document=document))
    assert lines[:3] == ["电源外壳", "第一行", "第二行"]
    assert "参数表" in lines


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write(folder / "2.FCStd")
    (folder / "3.FCStd").write_text("不是文档", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_freecad_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path / "a.FCStd")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.FCStd")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    cells = "".join(f'<Cell address="A{i}" content="段{i}"/>' for i in range(120_000))
    document = (
        '<Document><Objects><Object name="Spreadsheet"><Properties>'
        '<Property name="cells" type="Spreadsheet::PropertySheet">'
        f"<Sheet><Cells>{cells}</Cells></Sheet>"
        "</Property></Properties></Object></Objects></Document>"
    )
    lines = _lines(_write(tmp_path / "big.FCStd", document=document))
    assert len(lines) == 100_000
    assert lines[0] == "段0"
    assert lines[-1] == "段99999"


def test_cli_freecad_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.FCStd")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FreeCAD 文档 .FCStd" in usage_text("0.0.0")

    bad = tmp_path / "bad.FCStd"
    bad.write_text("不是文档", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FreeCAD 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FreeCAD 文档" in decision.stderr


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


def test_text_dialog_freecad_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.FCStd")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.kicad_mod *.fcstd" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_freecad(tmp_path):
    path = _write(tmp_path / "a.FCStd")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
