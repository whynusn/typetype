"""TEI 学术文本 .tei 导入（ADR-942）。

盘点：TEI P5 学术编辑/语料交换格式
（数字人文与古籍语料通用，teiHeader
元数据 + text 正文两段、teiCorpus 装
多篇）全路不认——正文只能在编辑软件
里逐段复制。改：ElementTree 有界解析
（题名作卷首、其余元数据不进正文、
front/body/back 块元素各成一行、编辑
层 note/del/fw 跳过、choice 取规范
形、app 只取 lem），题名与正文抽单个
纯文本 .txt 进同一缓存与文本预览队
列，顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；根不是
TEI/teiCorpus/只有题名不认，压缩包
内成员不递归。测试数据手写 TEI（与
真实文件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
<teiHeader><fileDesc><titleStmt><title>论语</title></titleStmt>
<sourceDesc><p>来源说明不进正文</p></sourceDesc></fileDesc>
<encodingDesc><p>编码说明不进正文</p></encodingDesc></teiHeader>
<text><body><div>
<head>学而第一</head>
<p>子曰：「学而时习之，<hi rend="bold">不亦说乎</hi>？」<note place="foot">注释不进正文</note>有朋自远方来，<choice><orig>不亦樂乎</orig><reg>不亦乐乎</reg></choice>。</p>
<p>人不知而不<choice><sic>慍</sic><corr>愠</corr></choice>，<app><lem>不亦君子乎</lem><rdg wit="#a">不亦君乎</rdg></app>。<del>删去的字</del><fw type="header">论语卷一</fw></p>
<p>学而不思则罔，<lb/>思而不学则殆。<ref target="https://example.com">参见</ref></p>
</div></body></text>
</TEI>
"""
_BASIC_LINES = [
    "论语",
    "学而第一",
    "子曰：「学而时习之，不亦说乎？」有朋自远方来，不亦乐乎。",
    "人不知而不愠，不亦君子乎。",
    "学而不思则罔，思而不学则殆。参见",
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


def test_header_title_body_blocks_and_editorial_layers(tmp_path):
    path = tmp_path / "a.tei"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_front_verse_drama_list_table_and_back(tmp_path):
    path = tmp_path / "a.tei"
    path.write_text(
        "<TEI><text>"
        "<front><titlePage><docTitle><titlePart>诗集</titlePart></docTitle>"
        "<byline>作者甲</byline></titlePage></front>"
        "<body>"
        "<lg><l>关关雎鸠，在河之洲。</l><l>窈窕淑女，君子好逑。</l></lg>"
        "<sp><speaker>子曰</speaker><stage>（起身）</stage>"
        "<p>学而时习之。</p></sp>"
        "<list><item><label>苹果</label>一种水果</item>"
        "<item>第二项</item></list>"
        '<table><row role="label"><cell>姓名</cell><cell>年龄</cell></row>'
        "<row><cell>张三</cell><cell>二十</cell></row></table>"
        "</body>"
        "<back><div><head>附录</head><p>附录正文。</p></div></back>"
        "</text></TEI>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "诗集",
        "作者甲",
        "关关雎鸠，在河之洲。",
        "窈窕淑女，君子好逑。",
        "子曰",
        "（起身）",
        "学而时习之。",
        "苹果一种水果",
        "第二项",
        "姓名\t年龄",
        "张三\t二十",
        "附录",
        "附录正文。",
    ]


def test_corpus_multiple_units_and_uppercase_suffix(tmp_path):
    path = tmp_path / "A.TEI"
    path.write_text(
        "<teiCorpus>"
        "<teiHeader><fileDesc><titleStmt><title>语料集</title>"
        "</titleStmt></fileDesc></teiHeader>"
        "<TEI><teiHeader><fileDesc><titleStmt><title>第一篇</title>"
        "</titleStmt></fileDesc></teiHeader>"
        "<text><body><p>第一篇正文。</p></body></text></TEI>"
        "<TEI><teiHeader><fileDesc><titleStmt><title>第二篇</title>"
        "</titleStmt></fileDesc></teiHeader>"
        "<text><body><p>第二篇正文。</p></body></text></TEI>"
        "</teiCorpus>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "语料集",
        "第一篇",
        "第一篇正文。",
        "第二篇",
        "第二篇正文。",
    ]


def test_gbk_encoding_declaration_fallback(tmp_path):
    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        "<TEI><teiHeader><fileDesc><titleStmt><title>论语</title>"
        "</titleStmt></fileDesc></teiHeader>"
        "<text><body><p>学而时习之。</p></body></text></TEI>"
    )
    path = tmp_path / "a.tei"
    path.write_bytes(xml.encode("gbk"))
    assert _lines(path) == ["论语", "学而时习之。"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.tei"
    wrong.write_text(
        "<book><text><body><p>正文</p></body></text></book>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.tei"
    bad.write_text("<TEI><text><body><p>正文", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.tei"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE TEI [<!ENTITY x "正文">]>'
        "<TEI><text><body><p>&x;</p></body></text></TEI>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_title_only_empty_body_and_empty_rejected(tmp_path):
    title_only = tmp_path / "a.tei"
    title_only.write_text(
        "<TEI><teiHeader><fileDesc><titleStmt><title>空文本</title>"
        "</titleStmt></fileDesc></teiHeader>"
        "<text><body></body></text></TEI>",
        encoding="utf-8",
    )
    assert classify_import_urls([title_only.as_uri()]) == []

    metadata_only = tmp_path / "b.tei"
    metadata_only.write_text(
        "<TEI><teiHeader><fileDesc><titleStmt><title>只有元数据</title>"
        "</titleStmt><sourceDesc><p>来源说明</p></sourceDesc>"
        "</fileDesc></teiHeader></TEI>",
        encoding="utf-8",
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []

    empty = tmp_path / "c.tei"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_empty_blocks_skipped_nested_blocks_not_doubled(tmp_path):
    path = tmp_path / "a.tei"
    path.write_text(
        "<TEI><text><body><div>"
        "<head>  </head><p></p>"
        "<list><item><p>项内段落</p></item></list>"
        "<quote><p>引文段落</p></quote>"
        "<figure><head>图一说明</head>"
        "<figDesc>图片描述不进</figDesc>"
        '<graphic url="x.png"/></figure>'
        "<p>正常段落</p>"
        "</div></body></text></TEI>",
        encoding="utf-8",
    )
    assert _lines(path) == ["项内段落", "引文段落", "图一说明", "正常段落"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    tei_path = folder / "2.tei"
    tei_path.write_text(
        "<TEI><text><body><p>夹内正文。</p></body></text></TEI>",
        encoding="utf-8",
    )
    (folder / "3.tei").write_text("<TEI><text>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), tei_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tei_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "a.tei",
            "<TEI><text><body><p>包内正文。</p></body></text></TEI>",
        )
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    paragraphs = "".join(f"<p>段{i}。</p>" for i in range(120_000))
    path = tmp_path / "big.tei"
    path.write_text(
        f"<TEI><text><body>{paragraphs}</body></text></TEI>",
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "段0。"
    assert lines[-1] == "段99999。"


def test_cli_tei_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.tei"
    path.write_text(
        "<TEI><text><body><p>正文。</p></body></text></TEI>",
        encoding="utf-8",
    )
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TEI 学术文本 .tei" in usage_text("0.0.0")

    bad = tmp_path / "bad.tei"
    bad.write_text("<TEI><text>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TEI 学术文本里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TEI 学术文本" in decision.stderr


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


def test_text_dialog_tei_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.tei"
    path.write_text(
        "<TEI><text><body><p>正文。</p></body></text></TEI>",
        encoding="utf-8",
    )
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.tbx *.tei" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_tei(tmp_path):
    path = tmp_path / "a.tei"
    path.write_text(
        "<TEI><text><body><p>正文。</p></body></text></TEI>",
        encoding="utf-8",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
