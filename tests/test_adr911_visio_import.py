""".vsdx 家族 Visio 绘图抽形状文字导入（ADR-911）。

盘点：办公文档认 OOXML/ODF 与旧版 Office，
唯 Visio 绘图（.vsdx/.vsdm/.vstx/.vstm/
.vssx/.vssm）全路不认，流程图/组织图里的
文字只能先在 Visio 打开逐个形状复制。改：
OPC zip 的页/母版部件形状文字抽单个纯文本
.txt 进同一缓存与文本预览队列，顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内成
员都认；无形状文字走既有空包承接面，压缩
包内成员不递归，宏部件从不读、不执行。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_NS = (
    'xmlns="http://schemas.microsoft.com/office/visio/2012/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
)
_RELS_NS = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'


def _shape(text, name="形状", extra=""):
    return (
        f'<Shape ID="1" NameU="{name}" Name="{name}">{extra}<Text>{text}</Text></Shape>'
    )


def _page(*shapes):
    return (
        f"<PageContents {_NS}><Shapes>{''.join(shapes)}</Shapes></PageContents>"
    ).encode("utf-8")


def _visio(pages, core=None, extra=None, indexed=True):
    """pages: [(页名, page XML bytes)]，部件名按序 page1..。"""
    members = {
        "visio/document.xml": f"<VisioDocument {_NS}/>".encode("utf-8"),
    }
    if indexed:
        entries = "".join(
            f'<Page ID="{i}" NameU="{name}" Name="{name}" r:id="rId{i}"/>'
            for i, (name, _xml) in enumerate(pages, 1)
        )
        members["visio/pages/pages.xml"] = (f"<Pages {_NS}>{entries}</Pages>").encode(
            "utf-8"
        )
        rels = "".join(
            f'<Relationship Id="rId{i}" Type="http://schemas.microsoft.com/visio/2010/relationships/page" Target="page{i}.xml"/>'
            for i in range(1, len(pages) + 1)
        )
        members["visio/pages/_rels/pages.xml.rels"] = (
            f"<Relationships {_RELS_NS}>{rels}</Relationships>"
        ).encode("utf-8")
    for i, (_name, xml) in enumerate(pages, 1):
        members[f"visio/pages/page{i}.xml"] = xml
    if core is not None:
        members["docProps/core.xml"] = core
    if extra:
        members.update(extra)
    return members


def _write(path, members):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
    return path


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def test_visio_title_shapes_group_and_macro_skipped(tmp_path):
    core = (
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:title>请假流程</dc:title><dc:creator>张三</dc:creator>"
        "</cp:coreProperties>"
    ).encode("utf-8")
    group = (
        '<Shape ID="9" NameU="组合" Type="Group"><Shapes>'
        + _shape("组内形状。")
        + "</Shapes></Shape>"
    )
    doc = _write(
        tmp_path / "flow.vsdm",
        _visio(
            [
                (
                    "页-1",
                    _page(
                        _shape("开始", name="开始形状"),
                        _shape("提交申请", extra='<Cell N="PinX" V="1"/>'),
                        group,
                        _shape("通过"),
                    ),
                )
            ],
            core=core,
            extra={
                "visio/vbaProject.bin": b"macro secret text",
                "visio/media/image1.png": b"\x89PNG shape text",
            },
        ),
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _names(groups) == [("text", ["flow.txt"])]
    # 标题/作者作首行；单页默认页名不作段首；
    # 组合形状嵌套按文档序；宏/图片部件不进。
    assert _read(groups[0][1][0]) == (
        "请假流程\n张三\n\n开始\n提交申请\n组内形状。\n通过\n"
    )


def test_visio_multi_page_order_and_names(tmp_path):
    members = _visio(
        [
            ("第二页", _page(_shape("乙页形状。"))),
            ("第一页", _page(_shape("甲页形状。"))),
        ]
    )
    # 部件名与页序故意错位：pages.xml 顺序定序，
    # 不是部件文件名序。
    members["visio/pages/page1.xml"], members["visio/pages/page2.xml"] = (
        members["visio/pages/page2.xml"],
        members["visio/pages/page1.xml"],
    )
    rels = members["visio/pages/_rels/pages.xml.rels"].decode("utf-8")
    rels = rels.replace('Target="page1.xml"', 'Target="pageX.xml"')
    rels = rels.replace('Target="page2.xml"', 'Target="page1.xml"')
    rels = rels.replace('Target="pageX.xml"', 'Target="page2.xml"')
    members["visio/pages/_rels/pages.xml.rels"] = rels.encode("utf-8")
    doc = _write(tmp_path / "multi.vsdx", members)
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == ("第二页\n\n乙页形状。\n\n第一页\n\n甲页形状。\n")


def test_visio_single_named_page_head(tmp_path):
    doc = _write(
        tmp_path / "named.vsdx",
        _visio([("组织架构", _page(_shape("总经理")))]),
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "组织架构\n\n总经理\n"


def test_visio_no_index_falls_back_natural_order(tmp_path):
    members = _visio(
        [
            ("", _page(_shape("第一页形状。"))),
            ("", _page(_shape("第二页形状。"))),
        ],
        indexed=False,
    )
    members["visio/pages/page10.xml"] = _page(_shape("第十页形状。"))
    doc = _write(tmp_path / "plain.vstx", members)
    groups = classify_import_urls([doc.as_uri()])
    # 无 pages.xml 索引按部件自然序（page2 在
    # page10 前），无页名段首。
    assert _read(groups[0][1][0]) == ("第一页形状。\n\n第二页形状。\n\n第十页形状。\n")


def test_visio_stencil_masters_fallback(tmp_path):
    members = {
        "visio/document.xml": f"<VisioDocument {_NS}/>".encode("utf-8"),
        "visio/masters/masters.xml": (
            f"<Masters {_NS}>"
            '<Master ID="1" NameU="流程" Name="流程" r:id="rId1"/>'
            '<Master ID="2" NameU="判定" Name="判定" r:id="rId2"/>'
            "</Masters>"
        ).encode("utf-8"),
        "visio/masters/_rels/masters.xml.rels": (
            f"<Relationships {_RELS_NS}>"
            '<Relationship Id="rId1" Target="master1.xml"/>'
            '<Relationship Id="rId2" Target="master2.xml"/>'
            "</Relationships>"
        ).encode("utf-8"),
        "visio/masters/master1.xml": (
            f"<MasterContents {_NS}><Shapes>"
            + _shape("处理步骤")
            + "</Shapes></MasterContents>"
        ).encode("utf-8"),
        "visio/masters/master2.xml": (
            f"<MasterContents {_NS}><Shapes>"
            + _shape("是否通过")
            + "</Shapes></MasterContents>"
        ).encode("utf-8"),
    }
    doc = _write(tmp_path / "stencil.vssx", members)
    groups = classify_import_urls([doc.as_uri()])
    # 模具无页部件：母版名作段首、母版形状文字
    # 随后。
    assert _read(groups[0][1][0]) == ("流程\n\n处理步骤\n\n判定\n\n是否通过\n")


def test_visio_hidden_deleted_and_mixed_text(tmp_path):
    hidden = _shape("隐藏形状。", extra='<Cell N="NoShow" V="1"/>')
    deleted = '<Shape ID="2" Del="1"><Text>已删形状。</Text></Shape>'
    mixed = (
        '<Shape ID="3"><Text><cp IX="0"/><pp IX="0"/>第一行'
        '<fld IX="0"/>域结果\n第二行</Text></Shape>'
    )
    doc = _write(
        tmp_path / "mixed.vsdx",
        _visio([("页-1", _page(hidden, deleted, mixed, _shape("可见。")))]),
    )
    groups = classify_import_urls([doc.as_uri()])
    # NoShow/Del 形状不进；混排格式与域标记只
    # 留文字，形状内换行保留。
    assert _read(groups[0][1][0]) == "第一行域结果\n第二行\n可见。\n"


def test_visio_comments_appended(tmp_path):
    doc = _write(
        tmp_path / "comment.vsdx",
        _visio(
            [("页-1", _page(_shape("形状文字。")))],
            extra={
                "visio/comments/comment1.xml": (
                    f"<CommentList {_NS}>"
                    '<Comment Author="李四" Text="批注一。"/>'
                    "<Comment>批注二。</Comment>"
                    "</CommentList>"
                ).encode("utf-8"),
            },
        ),
    )
    groups = classify_import_urls([doc.as_uri()])
    assert _read(groups[0][1][0]) == "形状文字。\n\n批注一。\n批注二。\n"


def test_visio_shape_count_cap(tmp_path):
    shapes = [_shape(f"形状{i}") for i in range(100_005)]
    doc = _write(
        tmp_path / "many.vsdx",
        _visio([("页-1", _page(*shapes))]),
    )
    text = _read(classify_import_urls([doc.as_uri()])[0][1][0])
    # 形状总数封顶 10 万：第 100000 个进、
    # 第 100001 个起不进。
    assert "形状99999\n" in text
    assert "形状100000" not in text


def test_visio_bad_empty_missing_return_empty(tmp_path):
    renamed_docx = _write(
        tmp_path / "renamed.vsdx",
        {"word/document.xml": b"<w:document/>"},
    )
    no_document = _write(
        tmp_path / "nodoc.vsdx",
        {"visio/pages/page1.xml": _page(_shape("形状。"))},
    )
    wrong_root = _write(
        tmp_path / "wrong.vsdx",
        {
            "visio/document.xml": b"<NotVisio/>",
            "visio/pages/page1.xml": _page(_shape("形状。")),
        },
    )
    only_title = _write(
        tmp_path / "title.vsdx",
        _visio(
            [("页-1", _page(_shape("")))],
            core=(
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                "<dc:title>只有标题</dc:title></cp:coreProperties>"
            ).encode("utf-8"),
        ),
    )
    external = _write(
        tmp_path / "external.vsdx",
        {
            "visio/document.xml": f"<VisioDocument {_NS}/>".encode("utf-8"),
            "visio/pages/pages.xml": (
                f'<Pages {_NS}><Page ID="1" Name="页-1" r:id="rId1"/></Pages>'
            ).encode("utf-8"),
            "visio/pages/_rels/pages.xml.rels": (
                f"<Relationships {_RELS_NS}>"
                '<Relationship Id="rId1" Target="https://example.com/page1.xml" TargetMode="External"/>'
                "</Relationships>"
            ).encode("utf-8"),
        },
    )
    truncated = tmp_path / "truncated.vsdx"
    truncated.write_bytes(b"PK\x03\x04 not a zip")
    for doc in (
        renamed_docx,
        no_document,
        wrong_root,
        only_title,
        external,
        truncated,
    ):
        assert classify_import_urls([doc.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.vsdx").as_uri()]) == []


def test_visio_all_suffixes_and_uppercase(tmp_path):
    for suffix in (".vsdx", ".vsdm", ".vstx", ".vstm", ".vssx", ".vssm"):
        doc = _write(
            tmp_path / f"draw{suffix}",
            _visio([("页-1", _page(_shape("形状文字。")))]),
        )
        groups = classify_import_urls([doc.as_uri()])
        assert _read(groups[0][1][0]) == "形状文字。\n"
    upper = _write(
        tmp_path / "DRAW.VSDX",
        _visio([("页-1", _page(_shape("大写后缀。")))]),
    )
    groups = classify_import_urls([upper.as_uri()])
    assert _read(groups[0][1][0]) == "大写后缀。\n"


def test_visio_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "01-序.txt").write_text("序", encoding="utf-8")
    _write(
        folder / "02-flow.vsdx",
        _visio([("页-1", _page(_shape("流程文字")))]),
    )
    (folder / "03-bad.vsdx").write_bytes(b"not a zip")
    (folder / "04-尾.txt").write_text("尾", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    # 抽出文本占原文件在夹内排序中的位置，
    # 坏绘图静默跳过不拖垮同夹。
    assert _names(groups) == [("text", ["01-序.txt", "02-flow.txt", "04-尾.txt"])]


def test_folder_plus_same_visio_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(
        folder / "flow.vsdx",
        _visio([("页-1", _page(_shape("形状")))]),
    )
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["flow.txt"])]


def test_visio_inside_archive_not_recursive(tmp_path):
    inner = tmp_path / "inner.vsdx"
    _write(inner, _visio([("页-1", _page(_shape("形状")))]))
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.vsdx")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_visio_accepted_bad_and_cap(tmp_path):
    doc = _write(
        tmp_path / "a.vsdx",
        _visio([("页-1", _page(_shape("形状")))]),
    )
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".vsdx" in usage_text("0.0.0")

    bad = tmp_path / "bad.vsdx"
    bad.write_bytes(b"not a zip")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Visio 绘图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Visio 绘图" in decision.stderr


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


def test_text_dialog_visio_expands_and_filter_lists_it(tmp_path):
    doc = _write(
        tmp_path / "a.vsdx",
        _visio([("页-1", _page(_shape("形状")))]),
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.vsdx" in _FakeFileDialog.filters[0]
    assert "*.vssm" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    # 字体对话框选 Visio 绘图不串上下文：只取
    # 本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_visio(tmp_path):
    doc = _write(
        tmp_path / "a.vsdx",
        _visio([("页-1", _page(_shape("形状")))]),
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
