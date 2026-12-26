"""CAD 图纸标注文字导入（ADR-913）。

盘点：Visio 绘图与图表认 .vsdx 家族与
draw.io/Excalidraw/SVG，唯 CAD 图纸 .dxf
全路不认，图框/技术要求/引线标注只能先在
CAD 里逐个实体复制。改：标注文字抽单个纯
文本 .txt 进同一缓存与文本预览队列，顶层
拖放/粘贴/命令行/转发、文本对话框、文件
夹内成员都认；无标注文字走既有空包承接
面，压缩包内成员不递归，几何/字段表达式
从不读、不执行，二进制 DXF 与 .dwg 不认。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _pair(code, value):
    return f"{code:3d}\n{value}\n"


def _entity(entity_type, *pairs):
    return _pair(0, entity_type) + "".join(_pair(code, value) for code, value in pairs)


def _section(name, body):
    return _entity("SECTION", (2, name)) + body + _entity("ENDSEC")


def _layer(name, flags=0, color=7):
    return _entity("LAYER", (2, name), (70, flags), (62, color))


def _dxf(entities="", blocks="", layers=None, codepage="ANSI_936"):
    if layers is None:
        layers = [_layer("0")]
    table = _entity("TABLE", (2, "LAYER"), (70, len(layers)))
    table += "".join(layers) + _entity("ENDTAB")
    header = _entity(
        "SECTION", (2, "HEADER"), (9, "$DWGCODEPAGE"), (3, codepage)
    ) + _entity("ENDSEC")
    return (
        header
        + _section("TABLES", table)
        + _section("BLOCKS", blocks)
        + _section("ENTITIES", entities)
        + _entity("EOF")
    )


def _text(value, layer="0", extra=()):
    pairs = [(8, layer), (10, "0.0"), (20, "0.0"), (1, value)]
    pairs += list(extra)
    return _entity("TEXT", *pairs)


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _write(tmp_path, name, content):
    path = tmp_path / name
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def test_dxf_text_entities_in_file_order(tmp_path):
    entities = (
        _text("技术要求")
        + _entity("LINE", (8, "0"), (10, "0.0"), (11, "1.0"))
        + _text("未注公差按 GB/T 1804-m")
        + _text("图框标题", extra=[(67, 1)])
    )
    doc = _write(tmp_path, "part.dxf", _dxf(entities))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == ("技术要求\n未注公差按 GB/T 1804-m\n图框标题\n")


def test_dxf_mtext_formatting_stripped(tmp_path):
    value = (
        r"{\fSimSun|b0|i0|c134|p2;\H2.5x;\C1;表面粗糙度"
        r"\P其余 Ra\~3.2，孔 %%c20%%p0.1，"
        r"角度 45%%d，公差 \S+0.10^-0.05;，"
        r"分式 \S1#2;，\L下划线\l 与 \U+4E2D\U+6587}"
    )
    entities = _entity("MTEXT", (8, "0"), (1, value))
    doc = _write(tmp_path, "note.dxf", _dxf(entities))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == (
        "表面粗糙度\n"
        "其余 Ra 3.2，孔 ⌀20±0.1，角度 45°，"
        "公差 +0.10/-0.05，分式 1/2，下划线 与 中文\n"
    )


def test_dxf_mtext_chunks_and_field_stripped(tmp_path):
    entities = _entity(
        "MTEXT",
        (8, "0"),
        (3, "第一片"),
        (3, "第二片"),
        (1, r"尾片 %<\AcObjProp Object(%<\_ObjId 1>%).TextString>%"),
    )
    doc = _write(tmp_path, "chunks.dxf", _dxf(entities))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "第一片第二片尾片\n"


def test_dxf_attrib_block_labels_and_anonymous_skipped(tmp_path):
    blocks = (
        _entity("BLOCK", (8, "0"), (2, "图框"), (70, 0))
        + _text("图号")
        + _entity("ATTDEF", (8, "0"), (1, "占位默认"), (2, "DWG_NO"), (3, "请输入图号"))
        + _entity("ENDBLK", (8, "0"))
        + _entity("BLOCK", (8, "0"), (2, "*D12"), (70, 1))
        + _entity("MTEXT", (8, "0"), (1, "尺寸块重复文字"))
        + _entity("ENDBLK", (8, "0"))
        + _entity("BLOCK", (8, "0"), (2, "外部参照"), (70, 4))
        + _text("参照块文字")
        + _entity("ENDBLK", (8, "0"))
    )
    entities = (
        _entity("INSERT", (8, "0"), (2, "图框"))
        + _entity("ATTRIB", (8, "0"), (1, "TY-2026-001"), (2, "DWG_NO"))
        + _entity("ATTRIB", (8, "0"), (1, "隐形属性值"), (2, "HIDDEN"), (70, 1))
        + _entity("SEQEND", (8, "0"))
    )
    doc = _write(tmp_path, "frame.dxf", _dxf(entities, blocks=blocks))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "图号\nTY-2026-001\n"


def test_dxf_dimension_override_and_mleader(tmp_path):
    entities = (
        _entity("DIMENSION", (8, "0"), (2, "*D1"), (1, "<>"))
        + _entity("DIMENSION", (8, "0"), (2, "*D2"))
        + _entity("DIMENSION", (8, "0"), (2, "*D3"), (1, r"2x%%c10 通孔"))
        + _entity(
            "MLEADER",
            (8, "0"),
            (300, "CONTEXT_DATA{"),
            (304, r"倒角 C1\P去毛刺"),
            (300, "CONTEXT_DATA}"),
        )
    )
    doc = _write(tmp_path, "dim.dxf", _dxf(entities))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "2x⌀10 通孔\n倒角 C1\n去毛刺\n"


def test_dxf_hidden_layer_and_invisible_entity_skipped(tmp_path):
    layers = [
        _layer("0"),
        _layer("关闭层", color=-3),
        _layer("冻结层", flags=1),
    ]
    entities = (
        _text("关闭层文字", layer="关闭层")
        + _text("冻结层文字", layer="冻结层")
        + _text("隐形实体", extra=[(60, 1)])
        + _text("可见文字")
    )
    doc = _write(tmp_path, "hidden.dxf", _dxf(entities, layers=layers))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "可见文字\n"


def test_dxf_gbk_codepage_decoded(tmp_path):
    content = _dxf(_text("中文标注"), codepage="ANSI_936")
    doc = _write(tmp_path, "gbk.dxf", content.encode("gbk"))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "中文标注\n"


def test_dxf_entity_count_cap(tmp_path):
    entities = "".join(_text(f"标注{i}") for i in range(100_005))
    doc = _write(tmp_path, "many.dxf", _dxf(entities))
    groups = classify_import_urls([doc.as_uri()])
    lines = _read(groups[0][1][0]).splitlines()
    # 实体封顶 10 万，超限只取前部不拖垮
    # entered 同步判定。
    assert len(lines) == 100_000
    assert lines[0] == "标注0"
    assert lines[-1] == "标注99999"


def test_dxf_bad_empty_missing_return_empty(tmp_path):
    binary = _write(tmp_path, "binary.dxf", b"AutoCAD Binary DXF\r\n\x1a\x00\x01\x02")
    renamed = _write(tmp_path, "renamed.dxf", "这不是图纸\n只是文本\n")
    no_section = _write(tmp_path, "nosection.dxf", _entity("TEXT", (1, "游离文字")))
    only_graphics = _write(
        tmp_path,
        "graphics.dxf",
        _dxf(_entity("CIRCLE", (8, "0"), (10, "0.0"), (40, "5.0"))),
    )
    only_dimension = _write(
        tmp_path,
        "measured.dxf",
        _dxf(_entity("DIMENSION", (8, "0"), (2, "*D1"), (1, "<>"))),
    )
    for doc in (binary, renamed, no_section, only_graphics, only_dimension):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.dxf").as_uri()]) == []


def test_dxf_uppercase_suffix(tmp_path):
    doc = _write(tmp_path, "PART.DXF", _dxf(_text("大写后缀")))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "大写后缀\n"


def test_dxf_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(folder, "02-part.dxf", _dxf(_text("零件标注")))
    (folder / "03-bad.dxf").write_bytes(b"not dxf")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    # 抽出文本占原文件在夹内排序中的位置，
    # 坏图纸静默跳过不拖垮同夹。
    assert _names(groups) == [("text", ["01-序.txt", "02-part.txt", "04-尾.txt"])]


def test_folder_plus_same_dxf_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "part.dxf", _dxf(_text("标注")))
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["part.txt"])]


def test_dxf_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path, "inner.dxf", _dxf(_text("标注")))
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.dxf")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_dxf_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.dxf", _dxf(_text("标注")))
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".dxf" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.dxf", "not dxf")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CAD 图纸里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CAD 图纸" in decision.stderr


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


def test_text_dialog_dxf_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.dxf", _dxf(_text("标注")))
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.dxf" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选图纸不串上下文：只取本类
    # 为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_dxf(tmp_path):
    doc = _write(tmp_path, "a.dxf", _dxf(_text("标注")))
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
