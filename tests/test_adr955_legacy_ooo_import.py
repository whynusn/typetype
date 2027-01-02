"""OpenOffice.org 1.x XML 家族导入（ADR-955）。

盘点：.sxw/.stw/.sxg/.sxc/.stc/.sxi/
.sti/.sxd/.std 是 ODF 前身
OpenOffice.org 1.x/StarOffice 的原生
格式（zip 容器，content.xml 根
office:document-content 带
office:class），全路不认——老文档正文
只能在 LibreOffice 里另存或逐段复制。
改：并入办公文档展开单点，根与
office:class 与后缀对账（改扩展名的
ODF/互改的四类不冒充），1.x 真文档带
外部 DTD DOCTYPE 只拒 ENTITY 不拒
DOCTYPE，text:tab-stop 同 ODF
text:tab；样式/字体声明/脚本/备注不
进正文，顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认，压缩
包内成员不递归。测试数据手写 1.x
文档（与真实文件同形，含 DOCTYPE）。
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
    'xmlns:office="http://openoffice.org/2000/office" '
    'xmlns:text="http://openoffice.org/2000/text" '
    'xmlns:table="http://openoffice.org/2000/table" '
    'xmlns:draw="http://openoffice.org/2000/drawing" '
    'xmlns:presentation="http://openoffice.org/2000/presentation" '
    'xmlns:style="http://openoffice.org/2000/style" '
    'xmlns:script="http://openoffice.org/2000/script" '
    'xmlns:xlink="http://www.w3.org/1999/xlink"'
)
_DOCTYPE = (
    "<!DOCTYPE office:document-content PUBLIC "
    '"-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "office.dtd">'
)


def _content(doc_class, body):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        + _DOCTYPE
        + f'<office:document-content {_NS} office:class="{doc_class}" '
        'office:version="1.0">'
        "<office:scripts><script:script>脚本文字</script:script>"
        "</office:scripts>"
        '<office:font-decls><style:font-decl style:name="字体名"/>'
        "</office:font-decls>"
        '<office:automatic-styles><style:style style:name="S1"/>'
        "</office:automatic-styles>"
        f"<office:body>{body}</office:body>"
        "</office:document-content>"
    )


def _write(path, doc_class, body, extra=None):
    members = {
        "mimetype": "application/vnd.sun.xml.writer",
        "content.xml": _content(doc_class, body),
        "styles.xml": "<office:document-styles>样式文字</office:document-styles>",
        "meta.xml": "<office:document-meta>元数据文字</office:document-meta>",
    }
    members.update(extra or {})
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
    return path


_BASIC_BODY = (
    '<text:h text:level="1">旧文档标题</text:h>'
    "<text:p>正文<text:span>加粗</text:span>"
    '<text:a xlink:href="https://example.invalid">链接文字</text:a>'
    '<text:s text:c="2"/>后<text:tab-stop/>制表'
    "<text:line-break/>换行后</text:p>"
)
_BASIC_LINES = ["旧文档标题", "正文加粗链接文字  后\t制表", "换行后"]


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


def test_sxw_heading_paragraph_and_inline(tmp_path):
    path = _write(tmp_path / "a.sxw", "text", _BASIC_BODY)
    assert _lines(path) == _BASIC_LINES


def test_sxw_note_annotation_and_tracked_changes_skipped(tmp_path):
    body = (
        "<text:tracked-changes><text:changed-region>"
        "<text:deletion><text:p>删掉的旧文</text:p></text:deletion>"
        "</text:changed-region></text:tracked-changes>"
        "<text:p>正文句子"
        "<text:note><text:note-body><text:p>脚注内容</text:p>"
        "</text:note-body></text:note>"
        "<office:annotation><text:p>批注内容</text:p></office:annotation>"
        "</text:p>"
    )
    path = _write(tmp_path / "a.sxw", "text", body)
    assert _lines(path) == ["正文句子"]


def test_sxw_table_rows_and_empty_cells(tmp_path):
    body = (
        "<text:p>表前段落</text:p>"
        "<table:table><table:table-row>"
        "<table:table-cell><text:p>名称</text:p><text:p>备注</text:p>"
        "</table:table-cell>"
        "<table:table-cell><text:p>值</text:p></table:table-cell>"
        "</table:table-row><table:table-row>"
        "<table:table-cell><text:p/></table:table-cell>"
        "<table:table-cell><text:p>空位后</text:p></table:table-cell>"
        "</table:table-row></table:table>"
    )
    path = _write(tmp_path / "a.sxw", "text", body)
    assert _lines(path) == ["表前段落", "名称 备注\t值", "\t空位后"]


def test_stw_template_and_sxg_master(tmp_path):
    template = _write(tmp_path / "模板.stw", "text", "<text:p>模板正文</text:p>")
    assert _lines(template) == ["模板正文"]
    master = _write(
        tmp_path / "主控.sxg",
        "text",
        "<text:h>主控标题</text:h>"
        '<text:section text:name="子文档">'
        "<text:p>子文档段落</text:p></text:section>",
    )
    assert _lines(master) == ["主控标题", "子文档段落"]


def test_sxc_sheets_named_and_formatted_cells(tmp_path):
    body = (
        '<table:table table:name="词表"><table:table-row>'
        "<table:table-cell><text:p>苹果</text:p></table:table-cell>"
        '<table:table-cell office:value-type="float" office:value="3.5">'
        "<text:p>3.5</text:p></table:table-cell>"
        "</table:table-row>"
        '<table:table-row table:number-rows-repeated="1048576">'
        "<table:table-cell/></table:table-row>"
        "</table:table>"
        '<table:table table:name="第二表"><table:table-row>'
        "<table:table-cell><text:p>香蕉</text:p></table:table-cell>"
        "<table:covered-table-cell/>"
        "</table:table-row></table:table>"
    )
    path = _write(tmp_path / "a.sxc", "spreadsheet", body)
    assert _lines(path) == ["词表", "苹果\t3.5", "第二表", "香蕉"]


def test_stc_single_sheet_unnamed(tmp_path):
    body = (
        '<table:table table:name="唯一表"><table:table-row>'
        "<table:table-cell><text:p>单元格</text:p></table:table-cell>"
        "</table:table-row></table:table>"
    )
    path = _write(tmp_path / "a.stc", "spreadsheet", body)
    assert _lines(path) == ["单元格"]


def test_sxi_pages_and_notes_skipped(tmp_path):
    body = (
        '<draw:page draw:name="第一页"><draw:frame><draw:text-box>'
        "<text:p>幻灯标题</text:p><text:p>要点一</text:p>"
        "</draw:text-box></draw:frame>"
        "<presentation:notes><draw:frame><draw:text-box>"
        "<text:p>演讲备注</text:p>"
        "</draw:text-box></draw:frame></presentation:notes>"
        "</draw:page>"
        '<draw:page draw:name="第二页"><draw:frame><draw:text-box>'
        "<text:p>第二页文字</text:p>"
        "</draw:text-box></draw:frame></draw:page>"
    )
    path = _write(tmp_path / "a.sxi", "presentation", body)
    assert _lines(path) == ["幻灯标题", "要点一", "第二页文字"]


def test_sti_sxd_std_draw_text(tmp_path):
    page = (
        "<draw:page><draw:frame><draw:text-box>"
        "<text:p>图形文字</text:p>"
        "</draw:text-box></draw:frame></draw:page>"
    )
    for name, doc_class in (
        ("a.sti", "presentation"),
        ("a.sxd", "drawing"),
        ("a.std", "drawing"),
    ):
        path = _write(tmp_path / name, doc_class, page)
        assert _lines(path) == ["图形文字"]


def test_uppercase_suffix(tmp_path):
    path = _write(tmp_path / "A.SXW", "text", _BASIC_BODY)
    assert _lines(path) == _BASIC_LINES


def test_class_mismatch_and_odf_rename_rejected(tmp_path):
    # 表格类内容改名 .sxw 不冒充。
    wrong = _write(
        tmp_path / "错类.sxw",
        "spreadsheet",
        "<table:table><table:table-row><table:table-cell>"
        "<text:p>一</text:p></table:table-cell>"
        "</table:table-row></table:table>",
    )
    assert classify_import_urls([wrong.as_uri()]) == []
    # ODF content.xml（同根、无 office:class）改名 .sxw 不冒充。
    odf = tmp_path / "改名.sxw"
    with zipfile.ZipFile(odf, "w") as bundle:
        bundle.writestr("mimetype", "application/vnd.oasis.opendocument.text")
        bundle.writestr(
            "content.xml",
            f'<office:document-content {_NS} office:version="1.2">'
            "<office:body><office:text><text:p>正文</text:p>"
            "</office:text></office:body></office:document-content>",
        )
    assert classify_import_urls([odf.as_uri()]) == []


def test_garbage_no_content_wrong_root_and_entity_rejected(tmp_path):
    cases = [
        {"content.xml": "这不是文档"},
        {"styles.xml": "<office:document-styles>只有样式</office:document-styles>"},
        {"content.xml": "<html><body>网页</body></html>"},
        {
            "content.xml": (
                '<?xml version="1.0"?><!DOCTYPE office:document-content '
                '[<!ENTITY e "boom">]>'
                f'<office:document-content {_NS} office:class="text">'
                "<office:body><text:p>&e;</text:p></office:body>"
                "</office:document-content>"
            )
        },
        {"word/document.xml": "<w:document>docx 冒充</w:document>"},
    ]
    for index, members in enumerate(cases):
        path = tmp_path / f"bad{index}.sxw"
        with zipfile.ZipFile(path, "w") as bundle:
            for name, data in members.items():
                bundle.writestr(name, data)
        assert classify_import_urls([path.as_uri()]) == []
    plain = tmp_path / "plain.sxw"
    plain.write_bytes("不是 zip".encode())
    assert classify_import_urls([plain.as_uri()]) == []


def test_empty_body_rejected(tmp_path):
    path = _write(tmp_path / "a.sxw", "text", "<text:p/><text:p> </text:p>")
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    sxw_path = _write(folder / "2.sxw", "text", _BASIC_BODY)
    (folder / "3.sxw").write_text("不是文档", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), sxw_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sxw_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path / "inner.sxw", "text", _BASIC_BODY)
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.sxw", inner.read_bytes())
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sxw_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.sxw", "text", _BASIC_BODY)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert ".sxw/.stw/.sxg/" in usage_text("0.0.0")

    bad = tmp_path / "bad.sxw"
    bad.write_text("不是文档", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "办公文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个办公文档" in decision.stderr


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


def test_text_dialog_sxw_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.sxw", "text", _BASIC_BODY)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for glob in (
        "*.sxw",
        "*.stw",
        "*.sxg",
        "*.sxc",
        "*.stc",
        "*.sxi",
        "*.sti",
        "*.sxd",
        "*.std",
    ):
        assert glob in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_sxw(tmp_path):
    path = _write(tmp_path / "a.sxw", "text", _BASIC_BODY)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
