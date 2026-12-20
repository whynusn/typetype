""".fountain/.fdx 剧本抽场景与对白导入（ADR-887）。

盘点：导入线把文件夹/压缩包/单文件压缩/epub/
办公文档/网页/RTF/PDF/字幕/歌词/表格/邮件/
FictionBook/网页存档/笔记本/大纲/翻译文件/文
献库/日历名片/标记文本全认，唯独剧本全路不
认；改扩展名当 txt 会把标题页联系方式、注释
与 boneyard 一起打。改：分类单点只抽标题/作
者/场景/动作/人物/对白为单个纯文本 .txt 进同
一缓存与文本预览队列，顶层拖放/粘贴/命令行/
转发、文本对话框、文件夹内成员都认；无正文
走既有空包承接面，压缩包内成员不递归。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls


def _write(tmp_path, name, text):
    doc = tmp_path / name
    doc.write_text(text, encoding="utf-8")
    return doc


def _names(groups):
    return [
        (kind, [Path(unquote(url.replace("file://", ""))).name for url in urls])
        for kind, urls in groups
    ]


def _read(url):
    return Path(unquote(url.replace("file://", ""))).read_text(encoding="utf-8")


def _only_text(groups):
    assert len(groups) == 1
    kind, urls = groups[0]
    assert kind == "text"
    assert len(urls) == 1
    return _read(urls[0])


def test_fountain_title_page_scenes_and_dialogue(tmp_path):
    doc = _write(
        tmp_path,
        "night.fountain",
        "Title: 夜行人\n"
        "Credit: written by\n"
        "Author: 张三\n"
        "Draft date: 2026-12-20\n"
        "Contact:\n"
        "    someone@example.com\n"
        "\n"
        "INT. 茶馆 - 夜 #1#\n"
        "\n"
        "雨声敲窗。**李四**推门进来。\n"
        "\n"
        "李四\n"
        "（低声）\n"
        "你来了。[[注释不进]]\n"
        "\n"
        "> CUT TO:\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "夜行人\n张三\n\nINT. 茶馆 - 夜\n\n"
        "雨声敲窗。李四推门进来。\n\n李四\n（低声）\n你来了。\n\nCUT TO:\n"
    )


def test_fountain_boneyard_sections_and_forced(tmp_path):
    doc = _write(
        tmp_path,
        "night.fountain",
        "# 第一幕\n"
        "= 梗概不进\n"
        "\n"
        "/* 删掉的段落\n整段不进 */\n"
        "\n"
        ".强制场景 - 日\n"
        "\n"
        "!强制动作一行。\n"
        "\n"
        "@王五 ^\n"
        "我也来了。\n"
        "\n"
        "~啦啦啦唱一句\n"
        "\n"
        "> 居中一行 <\n"
        "\n"
        "===\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "强制场景 - 日\n\n强制动作一行。\n\n王五\n我也来了。\n\n"
        "啦啦啦唱一句\n\n居中一行\n"
    )


def test_fountain_cn_scene_and_emphasis(tmp_path):
    doc = _write(
        tmp_path,
        "night.fountain",
        "内景：茶馆，夜\n\n他说 *真的* 与 _下划线_，星号 \\* 是字面。\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "内景：茶馆，夜\n\n他说 真的 与 下划线，星号 * 是字面。\n"
    )


def test_fountain_gbk_bytes(tmp_path):
    doc = tmp_path / "night.fountain"
    doc.write_bytes("INT. 茶馆 - 夜\n\n李四\n你来了。\n".encode("gbk"))
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "INT. 茶馆 - 夜\n\n李四\n你来了。\n"
    )


def test_fdx_title_page_content_and_dual_dialogue(tmp_path):
    doc = _write(
        tmp_path,
        "night.fdx",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<FinalDraft DocumentType="Script" Version="5">\n'
        "<Content>\n"
        '<Paragraph Type="Scene Heading"><Text>INT. 茶馆 - 夜</Text></Paragraph>\n'
        '<Paragraph Type="Action"><Text>雨声敲窗。</Text>'
        "<ScriptNote><Text>批注不进</Text></ScriptNote></Paragraph>\n"
        '<Paragraph Type="Character"><Text>李四</Text></Paragraph>\n'
        '<Paragraph Type="Parenthetical"><Text>（低声）</Text></Paragraph>\n'
        '<Paragraph Type="Dialogue"><Text>你来了。</Text></Paragraph>\n'
        "<DualDialogue>\n"
        '<Paragraph Type="Character"><Text>王五</Text></Paragraph>\n'
        '<Paragraph Type="Dialogue"><Text>我也来了。</Text></Paragraph>\n'
        "</DualDialogue>\n"
        '<Paragraph Type="Transition"><Text>CUT TO:</Text></Paragraph>\n'
        "</Content>\n"
        "<TitlePage><Content>\n"
        '<Paragraph Type="General"><Text>夜行人</Text></Paragraph>\n'
        '<Paragraph Type="General"><Text>张三</Text></Paragraph>\n'
        "</Content></TitlePage>\n"
        "<HeaderAndFooter><Header>"
        '<Paragraph Type="General"><Text>页眉不进</Text></Paragraph>'
        "</Header></HeaderAndFooter>\n"
        "</FinalDraft>\n",
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "夜行人\n张三\n\nINT. 茶馆 - 夜\n\n雨声敲窗。\n\n"
        "李四\n（低声）\n你来了。\n\n王五\n我也来了。\n\nCUT TO:\n"
    )


def test_fdx_gbk_declared(tmp_path):
    doc = tmp_path / "night.fdx"
    doc.write_bytes(
        (
            '<?xml version="1.0" encoding="GBK"?>\n'
            "<FinalDraft><Content>"
            '<Paragraph Type="Action"><Text>雨声敲窗。</Text></Paragraph>'
            "</Content></FinalDraft>\n"
        ).encode("gbk")
    )
    assert _only_text(classify_import_urls([doc.as_uri()])) == "雨声敲窗。\n"


def test_repeated_dialogue_kept(tmp_path):
    doc = _write(tmp_path, "night.fountain", "李四\n你来了。\n\n李四\n你来了。\n")
    assert _only_text(classify_import_urls([doc.as_uri()])) == (
        "李四\n你来了。\n\n李四\n你来了。\n"
    )


def test_screenplay_without_body_returns_empty(tmp_path):
    title_only = _write(tmp_path, "only.fountain", "Title: 只有标题\nAuthor: 张三\n")
    notes_only = _write(tmp_path, "only2.fountain", "[[只有注释]]\n\n# 章节\n")
    fdx_title_only = _write(
        tmp_path,
        "only.fdx",
        "<FinalDraft><TitlePage><Content>"
        '<Paragraph Type="General"><Text>只有标题</Text></Paragraph>'
        "</Content></TitlePage></FinalDraft>\n",
    )
    not_fdx = _write(tmp_path, "fake.fdx", "<html><body>正文</body></html>\n")
    for doc in (title_only, notes_only, fdx_title_only, not_fdx):
        assert classify_import_urls([doc.as_uri()]) == []


def test_fdx_entity_declaration_rejected(tmp_path):
    doc = _write(
        tmp_path,
        "evil.fdx",
        '<?xml version="1.0"?>\n<!DOCTYPE FinalDraft [<!ENTITY x "膨">]>\n'
        "<FinalDraft><Content>"
        '<Paragraph Type="Action"><Text>&x;</Text></Paragraph>'
        "</Content></FinalDraft>\n",
    )
    assert classify_import_urls([doc.as_uri()]) == []


def test_folder_member_keeps_position_bad_sibling_skipped(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "a.txt").write_text("甲", encoding="utf-8")
    _write(folder, "b.fountain", "INT. 茶馆 - 夜\n\n正文。\n")
    (folder / "c.fdx").write_text("<html/>", encoding="utf-8")
    (folder / "d.txt").write_text("丁", encoding="utf-8")
    assert _names(classify_import_urls([folder.as_uri()])) == [
        ("text", ["a.txt", "b.txt", "d.txt"])
    ]


def test_bad_empty_missing_return_empty(tmp_path):
    empty = _write(tmp_path, "empty.fountain", "")
    assert classify_import_urls([empty.as_uri()]) == []
    assert classify_import_urls([(tmp_path / "gone.fdx").as_uri()]) == []


def test_folder_plus_same_fountain_dedupes(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    doc = _write(folder, "night.fountain", "INT. 茶馆 - 夜\n\n正文。\n")
    groups = classify_import_urls([folder.as_uri(), doc.as_uri()])
    assert _names(groups) == [("text", ["night.txt"])]


def test_fountain_inside_archive_not_recursive(tmp_path):
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.writestr("inner.fountain", "INT. 茶馆 - 夜\n\n正文。\n")
        bundle.writestr("a.txt", "甲")
    assert _names(classify_import_urls([outer.as_uri()])) == [("text", ["a.txt"])]


def test_cli_fountain_accepted_bad_and_cap(tmp_path):
    doc = _write(tmp_path, "a.fountain", "INT. 茶馆 - 夜\n\n正文。\n")
    decision = evaluate_cli_args([str(doc)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(doc),)
    assert ".fountain/.fdx" in usage_text("0.0.0")

    bad = _write(tmp_path, "bad.fdx", "<html/>\n")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "剧本里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(doc)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个剧本文件" in decision.stderr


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


def test_text_dialog_fountain_expands_and_filter_lists_it(tmp_path):
    doc = _write(tmp_path, "a.fountain", "INT. 茶馆 - 夜\n\n正文。\n")
    _FakeFileDialog.files_value = [str(doc)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.fountain *.fdx" in _FakeFileDialog.filters[0]
    assert [Path(unquote(u.removeprefix("file://"))).name for u in previews] == [
        "a.txt"
    ]
    # 字体对话框选剧本不串上下文：只取本类为空。
    assert Bridge._dialog_import_paths([str(doc)], "font") == []


def test_bridge_open_import_url_accepts_fdx(tmp_path):
    doc = _write(
        tmp_path,
        "a.fdx",
        "<FinalDraft><Content>"
        '<Paragraph Type="Action"><Text>正文。</Text></Paragraph>'
        "</Content></FinalDraft>\n",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(doc)) == doc.resolve().as_uri()
