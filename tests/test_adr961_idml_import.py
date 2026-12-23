"""InDesign IDML 文档导入（ADR-961）。

盘点：排版侧已认 Scribus，唯
InDesign 的开放交换包 .idml 全
路不认——故事正文只能在
InDesign 里逐框复制。改：zip+
XML 有界解析（XMP 题名先行，
故事按跨页 TextFrame 的
ParentStory 阅读序、块间空一
行，只挂母版页的故事与样式/
几何不进），抽单个纯文本 .txt
进同一缓存与文本预览队列，顶
层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；没
有故事正文不认，压缩包内成员
不递归。测试数据手写 IDML 包
结构（与真实文件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_NS = 'xmlns:idPkg="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging"'
_MIME = "application/vnd.adobe.indesign-idml-package"


def _story(story_id, paragraphs):
    body = "".join(
        "<ParagraphStyleRange"
        ' AppliedParagraphStyle="ParagraphStyle/正文">'
        "<CharacterStyleRange>"
        f"<Content>{text}</Content>"
        "</CharacterStyleRange></ParagraphStyleRange>"
        for text in paragraphs
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<idPkg:Story {_NS}>"
        f'<Story Self="{story_id}">'
        "<StoryPreference/>"
        f"{body}</Story></idPkg:Story>"
    )


def _spread(spread_id, story_ids, master=False):
    frames = "".join(
        f'<TextFrame Self="tf{index}" ParentStory="{story_id}"/>'
        for index, story_id in enumerate(story_ids)
    )
    tag = "MasterSpread" if master else "Spread"
    return (
        f'<idPkg:{tag} {_NS}><{tag} Self="{spread_id}">{frames}</{tag}></idPkg:{tag}>'
    )


def _metadata(title):
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:title><rdf:Alt>"
        f'<rdf:li xml:lang="x-default">{title}</rdf:li>'
        "</rdf:Alt></dc:title>"
        "</rdf:Description></rdf:RDF></x:xmpmeta>"
    )


def _document():
    return {
        "mimetype": _MIME,
        "designmap.xml": (
            f"<Document {_NS}>"
            '<idPkg:MasterSpread src="MasterSpreads/MasterSpread_um.xml"/>'
            '<idPkg:Spread src="Spreads/Spread_us2.xml"/>'
            '<idPkg:Spread src="Spreads/Spread_us1.xml"/>'
            '<idPkg:Story src="Stories/Story_u1.xml"/>'
            '<idPkg:Story src="Stories/Story_u2.xml"/>'
            '<idPkg:Story src="Stories/Story_um.xml"/>'
            '<idPkg:Story src="Stories/Story_u9.xml"/>'
            "</Document>"
        ),
        "MasterSpreads/MasterSpread_um.xml": _spread("um", ["um"], master=True),
        "Spreads/Spread_us1.xml": _spread("us1", ["u1"]),
        "Spreads/Spread_us2.xml": _spread("us2", ["u2", "u2"]),
        "Stories/Story_u1.xml": _story("u1", ["第一章", "正文一"]),
        "Stories/Story_u2.xml": _story("u2", ["第二章", "正文二", "正文二"]),
        "Stories/Story_um.xml": _story("um", ["页眉不进正文"]),
        "Stories/Story_u9.xml": _story("u9", ["未上版的故事"]),
        "XML/BackingStory.xml": _story("ub", ["标记副本不进正文"]),
        "Resources/Styles.xml": (
            f"<idPkg:Styles {_NS}>"
            '<ParagraphStyle Self="ParagraphStyle/正文" Name="正文"/>'
            "</idPkg:Styles>"
        ),
        "META-INF/metadata.xml": _metadata("我的书"),
    }


_LINES = [
    "我的书",
    "第二章",
    "正文二",
    "正文二",
    "",
    "第一章",
    "正文一",
    "",
    "未上版的故事",
]


def _write(path, members=None):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in (_document() if members is None else members).items():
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


def test_title_spread_order_master_excluded(tmp_path):
    # 跨页序（us2 在 us1 前）定阅读
    # 序，不按故事文件名；同一故事
    # 两框只收一次，重复段落是正
    # 文不去重，母版故事不进。
    assert _lines(_write(tmp_path / "book.idml")) == _LINES


def test_runs_br_table_and_footnote(tmp_path):
    story = (
        f"<idPkg:Story {_NS}>"
        '<Story Self="u1">'
        "<ParagraphStyleRange><CharacterStyleRange>"
        "<Content>词中</Content></CharacterStyleRange>"
        "<CharacterStyleRange><Content>切分</Content><Br/>"
        "<Content>第二行\u00ad软连</Content>"
        "</CharacterStyleRange></ParagraphStyleRange>"
        "<ParagraphStyleRange><CharacterStyleRange>"
        "<Table>"
        "<Row><Cell><ParagraphStyleRange><CharacterStyleRange>"
        "<Content>甲</Content></CharacterStyleRange>"
        "</ParagraphStyleRange></Cell>"
        "<Cell><ParagraphStyleRange><CharacterStyleRange>"
        "<Content>乙</Content></CharacterStyleRange>"
        "</ParagraphStyleRange></Cell></Row>"
        "</Table>"
        "</CharacterStyleRange></ParagraphStyleRange>"
        "<ParagraphStyleRange><CharacterStyleRange>"
        "<Content>带脚注</Content>"
        "<Footnote><ParagraphStyleRange><CharacterStyleRange>"
        "<Content>脚注文字</Content></CharacterStyleRange>"
        "</ParagraphStyleRange></Footnote>"
        "</CharacterStyleRange></ParagraphStyleRange>"
        "</Story></idPkg:Story>"
    )
    members = {
        "mimetype": _MIME,
        "designmap.xml": (
            f'<Document {_NS}><idPkg:Story src="Stories/Story_u1.xml"/></Document>'
        ),
        "Stories/Story_u1.xml": story,
    }
    assert _lines(_write(tmp_path / "runs.idml", members)) == [
        "词中切分",
        "第二行软连",
        "甲\t乙",
        "带脚注",
        "脚注文字",
    ]


def test_uppercase_suffix(tmp_path):
    assert _lines(_write(tmp_path / "BOOK.IDML")) == _LINES


def test_garbage_and_wrong_package_rejected(tmp_path):
    bad = tmp_path / "bad.idml"
    bad.write_text("不是文档", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    members = _document()
    members["mimetype"] = "application/epub+zip"
    assert (
        classify_import_urls([_write(tmp_path / "epub.idml", members).as_uri()]) == []
    )

    members = _document()
    del members["designmap.xml"]
    assert (
        classify_import_urls([_write(tmp_path / "nomap.idml", members).as_uri()]) == []
    )

    members = _document()
    members["designmap.xml"] = "<NotDocument/>"
    assert (
        classify_import_urls([_write(tmp_path / "wrong.idml", members).as_uri()]) == []
    )


def test_master_only_and_empty_stories_rejected(tmp_path):
    members = _document()
    for name in list(members):
        if name.startswith("Stories/") and "Story_um" not in name:
            del members[name]
    assert (
        classify_import_urls([_write(tmp_path / "master.idml", members).as_uri()]) == []
    )

    members = {
        "mimetype": _MIME,
        "designmap.xml": (
            f'<Document {_NS}><idPkg:Story src="Stories/Story_u1.xml"/></Document>'
        ),
        "Stories/Story_u1.xml": _story("u1", []),
    }
    assert (
        classify_import_urls([_write(tmp_path / "empty.idml", members).as_uri()]) == []
    )


def test_entity_member_rejected(tmp_path):
    members = {
        "mimetype": _MIME,
        "designmap.xml": (
            f'<Document {_NS}><idPkg:Story src="Stories/Story_u1.xml"/></Document>'
        ),
        "Stories/Story_u1.xml": (
            '<?xml version="1.0"?>'
            '<!DOCTYPE Story [<!ENTITY x "膨胀">]>'
            f"<idPkg:Story {_NS}>"
            '<Story Self="u1"><ParagraphStyleRange>'
            "<CharacterStyleRange><Content>&x;</Content>"
            "</CharacterStyleRange></ParagraphStyleRange>"
            "</Story></idPkg:Story>"
        ),
    }
    assert (
        classify_import_urls([_write(tmp_path / "entity.idml", members).as_uri()]) == []
    )


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write(folder / "2.idml")
    (folder / "3.idml").write_text("不是文档", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_idml_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path / "a.idml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.idml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    members = {
        "mimetype": _MIME,
        "designmap.xml": (
            f'<Document {_NS}><idPkg:Story src="Stories/Story_u1.xml"/></Document>'
        ),
        "Stories/Story_u1.xml": _story(
            "u1", [f"段{index}" for index in range(120_000)]
        ),
    }
    lines = _lines(_write(tmp_path / "big.idml", members))
    assert len(lines) == 100_000
    assert lines[0] == "段0"
    assert lines[-1] == "段99999"


def test_cli_idml_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "book.idml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "InDesign IDML 文档 .idml" in usage_text("0.0.0")

    bad = tmp_path / "bad.idml"
    bad.write_text("不是文档", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "InDesign IDML 文档里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个InDesign IDML 文档" in decision.stderr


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


def test_text_dialog_idml_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "book.idml")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.xcf *.idml" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["book.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_idml(tmp_path):
    path = _write(tmp_path / "book.idml")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
