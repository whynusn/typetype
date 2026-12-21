"""办公文档变体抽正文导入，与拖放同口径（ADR-901）。

盘点：办公家族只认 .docx/.odt/.pptx/.xlsx/.odp/.ods
六个正体，同容器的宏/模板/放映/绘图/扁平 ODF 变体
全路不认（探针 .docm/.odg/.fodt 顶层分类均回 []）——
老师发的 .docm 课件、LibreOffice 另存的 .fodt 只能
先转 txt。改：同一办公展开单点认变体后缀，宏部件
从不读、不执行，扁平 ODF 根与 body 类型对账。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_A = (
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
)
_S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
_O = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
    'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:'
    'presentation:1.0"'
)


def _zip(path, members):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in members.items():
            bundle.writestr(name, data)
    return path


def _word_doc(path, text, extra=None):
    members = {
        "word/document.xml": (
            f'<?xml version="1.0"?><w:document {_W}><w:body>'
            f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
            "</w:body></w:document>"
        )
    }
    members.update(extra or {})
    return _zip(path, members)


def _odf_doc(path, body):
    return _zip(
        path,
        {
            "content.xml": (
                f'<?xml version="1.0"?><office:document-content {_O}>'
                f"<office:body>{body}</office:body>"
                "</office:document-content>"
            )
        },
    )


def _flat(path, body, head=""):
    path.write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f"<office:document {_O}>{head}"
        f"<office:body>{body}</office:body></office:document>",
        encoding="utf-8",
    )
    return path


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(file_url_to_path(url)).read_text(encoding="utf-8")


def _only_text(path):
    groups = classify_import_urls([path.as_uri()])
    assert _names(groups) == [("text", [path.stem + ".txt"])]
    return _read(groups[0][1][0])


def test_word_macro_and_template_variants_skip_macro_part(tmp_path):
    # 宏部件里的文字不进正文：只抽 document.xml。
    doc = _word_doc(
        tmp_path / "课件.docm",
        "宏文档正文",
        {"word/vbaProject.bin": "宏代码不进".encode()},
    )
    assert _only_text(doc) == "宏文档正文\n"
    for suffix in (".dotx", ".dotm"):
        doc = _word_doc(tmp_path / f"模板{suffix}", "模板正文")
        assert _only_text(doc) == "模板正文\n"


def test_slide_macro_template_show_variants(tmp_path):
    slide = (
        f'<?xml version="1.0"?><p:sld {_A}><p:cSld><p:spTree>'
        "<p:sp><p:txBody><a:p><a:r><a:t>幻灯文字</a:t></a:r></a:p>"
        "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )
    for suffix in (".pptm", ".potx", ".potm", ".ppsx", ".ppsm"):
        doc = _zip(
            tmp_path / f"演示{suffix}",
            {"ppt/slides/slide1.xml": slide, "ppt/vbaProject.bin": b"macro"},
        )
        assert _only_text(doc) == "幻灯文字\n"


def test_sheet_macro_and_template_variants(tmp_path):
    sheet = (
        f'<?xml version="1.0"?><worksheet {_S}><sheetData>'
        '<row><c t="inlineStr"><is><t>词表</t></is></c>'
        '<c t="inlineStr"><is><t>苹果</t></is></c></row>'
        "</sheetData></worksheet>"
    )
    for suffix in (".xlsm", ".xltx", ".xltm"):
        doc = _zip(
            tmp_path / f"表格{suffix}",
            {"xl/worksheets/sheet1.xml": sheet, "xl/vbaProject.bin": b"macro"},
        )
        assert _only_text(doc) == "词表\t苹果\n"


def test_odf_templates_and_drawing(tmp_path):
    ott = _odf_doc(
        tmp_path / "模板.ott",
        "<office:text><text:h>模板标题</text:h><text:p>正文</text:p></office:text>",
    )
    assert _only_text(ott) == "模板标题\n正文\n"
    otp = _odf_doc(
        tmp_path / "演示模板.otp",
        "<office:presentation><draw:page><draw:frame><draw:text-box>"
        "<text:p>模板页</text:p></draw:text-box></draw:frame>"
        "<presentation:notes><draw:frame><draw:text-box>"
        "<text:p>备注不进</text:p></draw:text-box></draw:frame>"
        "</presentation:notes></draw:page></office:presentation>",
    )
    assert _only_text(otp) == "模板页\n"
    ots = _odf_doc(
        tmp_path / "表格模板.ots",
        "<office:spreadsheet><table:table><table:table-row>"
        "<table:table-cell><text:p>一</text:p></table:table-cell>"
        "<table:table-cell><text:p>二</text:p></table:table-cell>"
        "</table:table-row></table:table></office:spreadsheet>",
    )
    assert _only_text(ots) == "一\t二\n"
    for suffix in (".odg", ".otg"):
        doc = _odf_doc(
            tmp_path / f"绘图{suffix}",
            "<office:drawing><draw:page><draw:frame><draw:text-box>"
            "<text:p>绘图文字</text:p></draw:text-box></draw:frame>"
            "</draw:page></office:drawing>",
        )
        assert _only_text(doc) == "绘图文字\n"


def test_flat_odt_skips_meta_settings_scripts_styles(tmp_path):
    doc = _flat(
        tmp_path / "扁平.fodt",
        "<office:text><text:h>标题</text:h><text:p>正文</text:p></office:text>",
        head=(
            "<office:meta><text:p>元数据不进</text:p></office:meta>"
            "<office:settings><text:p>设置不进</text:p></office:settings>"
            "<office:scripts><text:p>脚本不进</text:p></office:scripts>"
            "<office:styles><text:p>样式不进</text:p></office:styles>"
            "<office:automatic-styles><text:p>自动样式不进</text:p>"
            "</office:automatic-styles>"
        ),
    )
    assert _only_text(doc) == "标题\n正文\n"


def test_flat_odp_odg_ods(tmp_path):
    fodp = _flat(
        tmp_path / "扁平演示.fodp",
        "<office:presentation><draw:page><draw:frame><draw:text-box>"
        "<text:p>第一页</text:p></draw:text-box></draw:frame>"
        "<presentation:notes><draw:frame><draw:text-box>"
        "<text:p>备注不进</text:p></draw:text-box></draw:frame>"
        "</presentation:notes></draw:page></office:presentation>",
    )
    assert _only_text(fodp) == "第一页\n"
    fodg = _flat(
        tmp_path / "扁平绘图.fodg",
        "<office:drawing><draw:page><draw:custom-shape>"
        "<text:p>形状文字</text:p></draw:custom-shape>"
        "</draw:page></office:drawing>",
    )
    assert _only_text(fodg) == "形状文字\n"
    fods = _flat(
        tmp_path / "扁平表格.fods",
        "<office:spreadsheet><table:table><table:table-row>"
        "<table:table-cell><text:p>甲</text:p></table:table-cell>"
        "<table:covered-table-cell/>"
        "<table:table-cell><text:p>乙</text:p></table:table-cell>"
        "</table:table-row></table:table></office:spreadsheet>",
    )
    assert _only_text(fods) == "甲\t\t乙\n"


def test_flat_mismatch_entity_and_junk_classify_empty(tmp_path):
    # body 类型与后缀错配不冒充。
    wrong = _flat(
        tmp_path / "错配.fodt",
        "<office:spreadsheet><table:table><table:table-row>"
        "<table:table-cell><text:p>一</text:p></table:table-cell>"
        "</table:table-row></table:table></office:spreadsheet>",
    )
    assert classify_import_urls([wrong.as_uri()]) == []
    # 非 office:document 根不冒充。
    fake = tmp_path / "假.fodt"
    fake.write_text("<html><body><p>网页</p></body></html>", encoding="utf-8")
    assert classify_import_urls([fake.as_uri()]) == []
    entity = tmp_path / "实体.fodt"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE office:document '
        '[<!ENTITY x "膨胀">]>'
        f"<office:document {_O}><office:body><office:text>"
        "<text:p>&x;</text:p></office:text></office:body>"
        "</office:document>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []
    junk = tmp_path / "坏.fodp"
    junk.write_bytes(b"not xml")
    assert classify_import_urls([junk.as_uri()]) == []
    missing = tmp_path / "缺.fodg"
    assert classify_import_urls([missing.as_uri()]) == []


def test_flat_gbk_encoding_declaration_falls_back(tmp_path):
    doc = tmp_path / "中文.fodt"
    xml = (
        '<?xml version="1.0" encoding="gbk"?>'
        f"<office:document {_O}><office:body><office:text>"
        "<text:p>中文正文</text:p></office:text></office:body>"
        "</office:document>"
    )
    doc.write_bytes(xml.encode("gbk"))
    assert _only_text(doc) == "中文正文\n"


def test_uppercase_variant_suffixes(tmp_path):
    doc = _word_doc(tmp_path / "大写.DOCM", "大写后缀")
    assert _only_text(doc) == "大写后缀\n"
    flat = _flat(
        tmp_path / "大写.FODT",
        "<office:text><text:p>扁平大写</text:p></office:text>",
    )
    assert _only_text(flat) == "扁平大写\n"


def test_variants_in_folder_at_their_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _word_doc(folder / "b.docm", "乙")
    _flat(folder / "c.fodt", "<office:text><text:p>丙</text:p></office:text>")
    (folder / "bad.fodt").write_bytes(b"junk")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["a.txt", "b.txt", "c.txt", "d.txt"])]


def test_variant_inside_archive_not_recursive(tmp_path):
    inner = _word_doc(tmp_path / "inner.docm", "内层")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.docm")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_variants_accepted_bad_and_cap(tmp_path):
    doc = _flat(tmp_path / "a.fodt", "<office:text><text:p>正文</text:p></office:text>")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".docm" in usage_text("0.0.0")
    assert ".fodt" in usage_text("0.0.0")
    assert ".odg" in usage_text("0.0.0")

    bad = tmp_path / "bad.docm"
    bad.write_bytes(b"not a zip")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "办公文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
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


def test_text_dialog_variant_expands_and_filter_lists_it(tmp_path):
    doc = _flat(
        tmp_path / "a.fodg",
        "<office:drawing><draw:page><draw:frame><draw:text-box>"
        "<text:p>绘图</text:p></draw:text-box></draw:frame>"
        "</draw:page></office:drawing>",
    )
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for glob in (
        "*.docm",
        "*.dotx",
        "*.pptm",
        "*.ppsx",
        "*.xlsm",
        "*.ott",
        "*.odg",
        "*.fodt",
        "*.fodp",
        "*.fods",
        "*.fodg",
    ):
        assert glob in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_variant(tmp_path):
    doc = _word_doc(tmp_path / "a.docm", "正文")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
