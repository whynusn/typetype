"""AbiWord 文档 .abw/.zabw 导入（ADR-946）。

盘点：AbiWord 是开源字处理器，原生
.abw 是 XML（abiword 根、metadata 元
数据、section 里的 p/c 段落与字符运
行），.zabw 是其 gzip 压缩形，全路不
认——正文只能在编辑器里逐段复制；
.xml 已走结构化口径（ADR-926），只认
专用扩展名。改：ElementTree 有界解析
（metadata 题名作卷首、正文段落各成
一行、作者元数据与样式/图片数据不进
正文、脚注与页码域跳过），题名与正文
抽单个纯文本 .txt 进同一缓存与文本预
览队列，顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；根不是
abiword/只有题名不认，压缩包内成员不
递归。测试数据手写 AbiWord（与真实文
件同形）。
"""

import gzip
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = """<?xml version="1.0" encoding="UTF-8"?>
<abiword xmlns:xlink="http://www.w3.org/1999/xlink" template="false"
         styles="unlocked" version="3.0.5"
         fileformat="1.1" props="dom-dir:ltr;">
<metadata>
<m key="dc.title">打字练习手册</m>
<m key="dc.creator">作者甲不进</m>
<m key="dc.description">摘要不进</m>
</metadata>
<styles><s name="Normal" followedby="Current Settings"
           props="font-family:Sans; font-size:12pt"/></styles>
<lists><l id="1" type="0" start-value="1"/></lists>
<pagesize pagetype="A4" orientation="portrait"/>
<data><d name="image1" mime-type="image/png"><![CDATA[aGVsbG8=]]></d></data>
<section props="page-margin-left:1in">
<p style="Heading 1"><c>第一章：入门</c></p>
<p style="Normal"><c>持续练习可以提速</c><footnote><p><c>脚注不进</c></p></footnote><c>，见</c><a xlink:href="https://example.org"><c>练习指南</c></a><c>，</c><c props="font-weight:bold">贵在坚持</c><c>。</c></p>
<p style="List Bullet" listid="1"><c>第一项</c></p>
<p style="List Bullet" listid="1"><c>第二项</c></p>
</section>
</abiword>
"""
_BASIC_LINES = [
    "打字练习手册",
    "第一章：入门",
    "持续练习可以提速，见练习指南，贵在坚持。",
    "第一项",
    "第二项",
]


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


def test_title_paragraphs_runs_and_metadata_skipped(tmp_path):
    path = tmp_path / "a.abw"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_table_rows_nested_table_and_cell_paragraphs(tmp_path):
    path = tmp_path / "a.abw"
    path.write_text(
        "<abiword><section>"
        "<p><c>速度一览</c></p>"
        "<table>"
        '<cell props="left-attach:0; right-attach:1; top-attach:0; bottom-attach:1">'
        "<p><c>组别</c></p></cell>"
        '<cell props="left-attach:1; right-attach:2; top-attach:0; bottom-attach:1">'
        "<p><c>速度</c></p></cell>"
        '<cell props="left-attach:0; right-attach:1; top-attach:1; bottom-attach:2">'
        "<p><c>实验组</c></p><p><c>甲组</c></p></cell>"
        '<cell props="left-attach:1; right-attach:2; top-attach:1; bottom-attach:2">'
        "<p><c>每分钟八十字。</c></p></cell>"
        "</table>"
        "<table><cell><p><c>外层</c></p>"
        "<table><cell><p><c>内层一</c></p></cell>"
        "<cell><p><c>内层二</c></p></cell></table>"
        "</cell></table>"
        "<p><c>表后段落。</c></p>"
        "</section></abiword>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "速度一览",
        "组别\t速度",
        "实验组甲组\t每分钟八十字。",
        "外层内层一内层二",
        "表后段落。",
    ]


def test_footnote_field_bookmark_image_and_header_footer_skipped(tmp_path):
    path = tmp_path / "a.abw"
    path.write_text(
        "<abiword>"
        '<section type="header"><p><c>页眉不进</c></p></section>'
        "<section>"
        '<p><c>正文一</c><field type="page_number">3</field>'
        '<bookmark name="bm1"/><c>续</c>'
        '<image dataid="image1"/><math><c>公式不进</c></math><c>。</c></p>'
        "<p><c>正文二</c><endnote><p><c>尾注不进</c></p></endnote><c>。</c></p>"
        "</section>"
        '<section type="footer"><p><c>页脚不进</c></p></section>'
        "</abiword>",
        encoding="utf-8",
    )
    assert _lines(path) == ["正文一续。", "正文二。"]


def test_zabw_gzip_form_and_bad_gzip(tmp_path):
    path = tmp_path / "a.zabw"
    path.write_bytes(gzip.compress(_BASIC.encode("utf-8")))
    assert _lines(path) == _BASIC_LINES

    bad = tmp_path / "bad.zabw"
    bad.write_bytes(b"not gzip at all")
    assert classify_import_urls([bad.as_uri()]) == []

    plain = tmp_path / "plain.zabw"
    plain.write_text(_BASIC, encoding="utf-8")
    assert classify_import_urls([plain.as_uri()]) == []


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.ABW"
    path.write_text(
        "<abiword><section><p><c>只有正文。</c></p></section></abiword>",
        encoding="utf-8",
    )
    assert _lines(path) == ["只有正文。"]

    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        '<abiword><metadata><m key="dc.title">手册</m></metadata>'
        "<section><p><c>正文内容。</c></p></section></abiword>"
    )
    path = tmp_path / "b.abw"
    path.write_bytes(xml.encode("gbk"))
    assert _lines(path) == ["手册", "正文内容。"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.abw"
    wrong.write_text(
        "<book><section><p><c>正文</c></p></section></book>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.abw"
    bad.write_text("<abiword><section><p><c>正文", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.abw"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE abiword [<!ENTITY x "正文">]>'
        "<abiword><section><p><c>&x;</c></p></section></abiword>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_title_only_metadata_only_and_empty_rejected(tmp_path):
    title_only = tmp_path / "a.abw"
    title_only.write_text(
        '<abiword><metadata><m key="dc.title">空手册</m></metadata>'
        "<section><p>  </p></section></abiword>",
        encoding="utf-8",
    )
    assert classify_import_urls([title_only.as_uri()]) == []

    metadata_only = tmp_path / "b.abw"
    metadata_only.write_text(
        '<abiword><metadata><m key="dc.title">只有元数据</m>'
        '<m key="dc.creator">作者</m></metadata></abiword>',
        encoding="utf-8",
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []

    empty = tmp_path / "c.abw"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_empty_paragraphs_skipped_and_br_breaks_lines(tmp_path):
    path = tmp_path / "a.abw"
    path.write_text(
        "<abiword><section>"
        "<p>  </p><p></p>"
        "<p><c>第一行</c><br/><c>第二行</c></p>"
        "<p><c>正常段落</c></p>"
        "</section></abiword>",
        encoding="utf-8",
    )
    assert _lines(path) == ["第一行", "第二行", "正常段落"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    abiword_path = folder / "2.abw"
    abiword_path.write_text(
        "<abiword><section><p><c>夹内正文。</c></p></section></abiword>",
        encoding="utf-8",
    )
    (folder / "3.abw").write_text("<abiword><section><p><c>正文", encoding="utf-8")
    (folder / "4.zabw").write_bytes(
        gzip.compress(
            "<abiword><section><p><c>压缩正文。</c></p></section></abiword>".encode(
                "utf-8"
            )
        )
    )
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt", "4.txt"])]
    groups = classify_import_urls([folder.as_uri(), abiword_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt", "4.txt"])]


def test_abiword_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "a.abw",
            "<abiword><section><p><c>包内正文。</c></p></section></abiword>",
        )
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    paragraphs = "".join(f"<p><c>段{i}。</c></p>" for i in range(120_000))
    path = tmp_path / "big.abw"
    path.write_text(
        '<abiword><metadata><m key="dc.title">大手册</m></metadata>'
        f"<section>{paragraphs}</section></abiword>",
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "大手册"
    assert lines[-1] == "段99998。"


def test_cli_abiword_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.abw"
    path.write_text(
        "<abiword><section><p><c>正文。</c></p></section></abiword>",
        encoding="utf-8",
    )
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "AbiWord 文档 .abw/.zabw" in usage_text("0.0.0")

    bad = tmp_path / "bad.abw"
    bad.write_text("<abiword><section><p><c>正文", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "AbiWord 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个AbiWord 文档" in decision.stderr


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


def test_text_dialog_abiword_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.abw"
    path.write_text(
        "<abiword><section><p><c>正文。</c></p></section></abiword>",
        encoding="utf-8",
    )
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.nxml *.dbk *.abw *.zabw" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_abiword(tmp_path):
    path = tmp_path / "a.zabw"
    path.write_bytes(
        gzip.compress(
            "<abiword><section><p><c>正文。</c></p></section></abiword>".encode("utf-8")
        )
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_cjk_spaces_direct_text_and_multiple_sections(tmp_path):
    path = tmp_path / "a.abw"
    path.write_text(
        "<abiword>"
        "<section><p>汉字 折行 与 English 空格保留。</p>"
        '<p><c>使用</c><c props="font-family:Monospace">print()</c>'
        "<c>函数输出。</c></p></section>"
        "<section><p><c>第二节段落。</c></p></section>"
        "</abiword>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "汉字折行与 English 空格保留。",
        "使用print()函数输出。",
        "第二节段落。",
    ]
