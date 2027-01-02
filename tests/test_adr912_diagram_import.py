"""图表标签文字导入（ADR-912）。

盘点：Visio 绘图认 .vsdx 家族，唯 draw.io
（.drawio/.dio）、Excalidraw（.excalidraw）
与 SVG 矢量图（.svg/.svgz）全路不认，流程
图/白板/插图里的标签只能逐个形状复制。改：
三类标签文字抽单个纯文本 .txt 进同一缓存
与文本预览队列，顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都认；无标签
文字走既有空包承接面，压缩包内成员不递
归，脚本/样式/图片数据从不读、不执行。
"""

import base64
import gzip
import json
import zipfile
import zlib
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import quote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


def _model(*cells):
    body = '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells)
    return f"<mxGraphModel><root>{body}</root></mxGraphModel>"


def _cell(cell_id, value, **attrs):
    extra = "".join(f' {key}="{val}"' for key, val in attrs.items())
    return f'<mxCell id="{cell_id}" value="{value}" parent="1"{extra}/>'


def _drawio(pages):
    diagrams = "".join(
        f'<diagram name="{name}">{model}</diagram>' for name, model in pages
    )
    return f"<mxfile>{diagrams}</mxfile>"


def _compressed(model):
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = compressor.compress(quote(model).encode("utf-8")) + compressor.flush()
    return base64.b64encode(raw).decode("ascii")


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


def test_drawio_html_labels_edges_and_object(tmp_path):
    model = _model(
        _cell("2", "开始&lt;div&gt;第二行&lt;/div&gt;", vertex="1"),
        _cell("3", "&lt;b&gt;判断&lt;/b&gt;条件", vertex="1"),
        _cell("4", "是", edge="1"),
        '<object label="自定义标签" link="https://example.com">'
        '<mxCell id="5" value="" vertex="1" parent="1"/></object>',
        _cell("6", "%name%", vertex="1"),
    )
    doc = _write(tmp_path, "flow.drawio", _drawio([("Page-1", model)]))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == ("开始\n第二行\n判断条件\n是\n自定义标签\n")


def test_drawio_multi_page_names_and_default_single(tmp_path):
    first = _model(_cell("2", "甲页文字", vertex="1"))
    second = _model(_cell("2", "乙页文字", vertex="1"))
    doc = _write(
        tmp_path, "multi.drawio", _drawio([("Page-1", first), ("汇总", second)])
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "Page-1\n\n甲页文字\n\n汇总\n\n乙页文字\n"

    single = _write(tmp_path, "single.dio", _drawio([("请假流程", first)]))
    groups = classify_import_urls([single.as_uri()])
    assert _read(groups[0][1][0]) == "请假流程\n\n甲页文字\n"


def test_drawio_compressed_page_and_bare_model(tmp_path):
    model = _model(_cell("2", "压缩页文字", vertex="1"))
    doc = _write(tmp_path, "packed.drawio", _drawio([("页-1", _compressed(model))]))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "压缩页文字\n"

    bare = _write(tmp_path, "bare.dio", model)
    groups = classify_import_urls([bare.as_uri()])
    assert _read(groups[0][1][0]) == "压缩页文字\n"


def test_drawio_hidden_layer_and_shape_skipped(tmp_path):
    model = (
        "<mxGraphModel><root>"
        '<mxCell id="0"/>'
        '<mxCell id="1" parent="0"/>'
        '<mxCell id="layer" parent="0" visible="0"/>'
        '<mxCell id="2" value="隐藏层文字" vertex="1" parent="layer"/>'
        '<mxCell id="3" value="隐藏形状" vertex="1" parent="1" visible="0"/>'
        '<mxCell id="4" value="可见文字" vertex="1" parent="1"/>'
        "</root></mxGraphModel>"
    )
    doc = _write(tmp_path, "hidden.drawio", _drawio([("Page-1", model)]))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "可见文字\n"


def test_excalidraw_text_frame_and_deleted(tmp_path):
    payload = {
        "type": "excalidraw",
        "elements": [
            {"type": "frame", "name": "第一章"},
            {"type": "rectangle", "id": "r1"},
            {"type": "text", "text": "你好\n世界", "containerId": "r1"},
            {"type": "text", "text": "已删文字", "isDeleted": True},
            {"type": "image", "fileId": "f1"},
            {"type": "text", "text": "", "originalText": "原文回落"},
        ],
        "files": {"f1": {"dataURL": "data:image/png;base64,AAAA"}},
    }
    doc = _write(tmp_path, "board.excalidraw", json.dumps(payload, ensure_ascii=False))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "第一章\n你好\n世界\n原文回落\n"


def test_svg_title_desc_text_and_hidden(tmp_path):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg">'
        "<title>流程图</title><desc>请假说明</desc>"
        "<defs><text>定义不进</text></defs>"
        '<text x="1" y="2"><tspan x="1" dy="0">第一行</tspan>'
        '<tspan x="1" dy="14">第二<tspan>行</tspan></tspan></text>'
        '<g display="none"><text>隐藏文字</text></g>'
        '<g style="visibility: hidden"><text>也隐藏</text></g>'
        "<text>末尾标签</text>"
        "<script>alert('脚本不进')</script>"
        "<style>.x{fill:red}</style>"
        "</svg>"
    )
    doc = _write(tmp_path, "chart.svg", svg)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == ("流程图\n请假说明\n\n第一行\n第二行\n末尾标签\n")


def test_svgz_gzip_and_foreign_object(tmp_path):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg">'
        "<foreignObject><div>网页标签</div></foreignObject>"
        "<text>普通标签</text></svg>"
    )
    doc = _write(tmp_path, "chart.svgz", gzip.compress(svg.encode("utf-8")))
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "网页标签\n普通标签\n"


def test_diagram_element_count_cap(tmp_path):
    cells = "".join(_cell(str(i), f"标签{i}", vertex="1") for i in range(100_005))
    doc = _write(tmp_path, "many.drawio", _drawio([("Page-1", _model(cells))]))
    groups = classify_import_urls([doc.as_uri()])
    lines = _read(groups[0][1][0]).splitlines()
    # 元素封顶 10 万（含根与层两个空单元），
    # 超限只取前部不拖垮 entered 同步判定。
    assert len(lines) == 99_998
    assert lines[0] == "标签0"
    assert lines[-1] == "标签99997"


def test_diagram_bad_empty_missing_return_empty(tmp_path):
    renamed_xml = _write(tmp_path, "renamed.drawio", "<html><body>正文</body></html>")
    only_page_name = _write(tmp_path, "empty.drawio", _drawio([("只有页名", _model())]))
    bad_compressed = _write(
        tmp_path, "bad.dio", _drawio([("Page-1", "!!!not-base64!!!")])
    )
    plain_json = _write(tmp_path, "plain.excalidraw", json.dumps({"elements": []}))
    only_frame = _write(
        tmp_path,
        "frame.excalidraw",
        json.dumps(
            {
                "type": "excalidraw",
                "elements": [{"type": "frame", "name": "只有框名"}],
            },
            ensure_ascii=False,
        ),
    )
    only_title = _write(
        tmp_path,
        "title.svg",
        '<svg xmlns="http://www.w3.org/2000/svg"><title>只有标题</title></svg>',
    )
    entity = _write(
        tmp_path,
        "entity.svg",
        '<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x "膨胀">]>'
        '<svg xmlns="http://www.w3.org/2000/svg"><text>&x;</text></svg>',
    )
    truncated = _write(tmp_path, "truncated.svgz", b"\x1f\x8b not gzip")
    for doc in (
        renamed_xml,
        only_page_name,
        bad_compressed,
        plain_json,
        only_frame,
        only_title,
        entity,
        truncated,
    ):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.drawio").as_uri()]) == []


def test_diagram_all_suffixes_and_uppercase(tmp_path):
    samples = {
        ".drawio": _drawio([("Page-1", _model(_cell("2", "图表文字", vertex="1")))]),
        ".dio": _drawio([("Page-1", _model(_cell("2", "图表文字", vertex="1")))]),
        ".excalidraw": json.dumps(
            {
                "type": "excalidraw",
                "elements": [{"type": "text", "text": "图表文字"}],
            },
            ensure_ascii=False,
        ),
        ".svg": '<svg xmlns="http://www.w3.org/2000/svg"><text>图表文字</text></svg>',
        ".svgz": gzip.compress(
            '<svg xmlns="http://www.w3.org/2000/svg"><text>图表文字</text></svg>'.encode(
                "utf-8"
            )
        ),
    }
    for suffix, content in samples.items():
        doc = _write(tmp_path, f"chart{suffix}", content)
        groups = classify_import_urls([doc.as_uri()])
        assert _read(groups[0][1][0]) == "图表文字\n"
    upper = _write(tmp_path, "CHART.SVG", samples[".svg"])
    groups = classify_import_urls([upper.as_uri()])
    assert _read(groups[0][1][0]) == "图表文字\n"


def test_diagram_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(
        folder,
        "02-flow.drawio",
        _drawio([("Page-1", _model(_cell("2", "流程文字", vertex="1")))]),
    )
    (folder / "03-bad.svg").write_bytes(b"not xml")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    # 抽出文本占原文件在夹内排序中的位置，
    # 坏图表静默跳过不拖垮同夹。
    assert _names(groups) == [("text", ["01-序.txt", "02-flow.txt", "04-尾.txt"])]


def test_folder_plus_same_diagram_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(
        folder,
        "flow.drawio",
        _drawio([("Page-1", _model(_cell("2", "形状", vertex="1")))]),
    )
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["flow.txt"])]


def test_diagram_inside_archive_not_recursive(tmp_path):
    inner = _write(
        tmp_path,
        "inner.drawio",
        _drawio([("Page-1", _model(_cell("2", "形状", vertex="1")))]),
    )
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.drawio")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_diagram_accepted_bad_and_cap(tmp_path):
    doc = _write(
        tmp_path,
        "a.drawio",
        _drawio([("Page-1", _model(_cell("2", "形状", vertex="1")))]),
    )
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".drawio" in usage_text("0.0.0")
    assert ".excalidraw" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.svg", "not xml")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "图表里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个图表" in decision.stderr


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


def test_text_dialog_diagram_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path,
        "a.drawio",
        _drawio([("Page-1", _model(_cell("2", "形状", vertex="1")))]),
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.drawio" in _FakeFileDialog.filters[0]
    assert "*.excalidraw" in _FakeFileDialog.filters[0]
    assert "*.svgz" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选图表不串上下文：只取本类
    # 为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_diagram(tmp_path):
    doc = _write(
        tmp_path,
        "a.svg",
        '<svg xmlns="http://www.w3.org/2000/svg"><text>标签</text></svg>',
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
