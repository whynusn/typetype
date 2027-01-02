"""TBX 术语库 .tbx 导入（ADR-941）。

盘点：TBX 术语库（ISO 30042 术语交
换格式、翻译工具与术语管理系统通用，
martif 旧代 termEntry/langSet/tig 与
tbx 新代 conceptEntry/langSec/termSec
两形）全路不认——术语与释义只能在术
语软件里逐条复制。改：ElementTree 有
界解析（文件头 title 作卷首、其余元
数据不进正文、术语行在前、定义/语境/
例句与 note 在后），术语与释义抽单个
纯文本 .txt 进同一缓存与文本预览队
列，顶层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；根不是
martif/tbx/只有单个术语不认，压缩包
内成员不递归。测试数据手写 TBX（与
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
<martif type="TBX" xml:lang="zh">
<martifHeader><fileDesc><titleStmt><title>测试术语库</title></titleStmt>
<sourceDesc><p>来源说明不进正文</p></sourceDesc></fileDesc></martifHeader>
<text><body>
<termEntry id="c1">
<descrip type="subjectField">计算机</descrip>
<langSet xml:lang="en"><descrip type="definition">a fruit</descrip>
<tig><term>apple</term><termNote type="partOfSpeech">noun</termNote>
<termNote type="administrativeStatus">preferredTerm-admn-sts</termNote></tig>
</langSet>
<langSet xml:lang="zh"><tig><term>苹果</term>
<descrip type="context">吃一个<hi>苹果</hi></descrip></tig></langSet>
<descrip type="definition">概念级定义</descrip>
</termEntry>
<termEntry id="c2">
<langSet xml:lang="en"><tig><term>cat</term></tig></langSet>
<langSet xml:lang="zh"><tig><term>猫</term></tig></langSet>
</termEntry>
<termEntry id="c3">
<langSet xml:lang="en"><tig><term>lonely</term></tig></langSet>
</termEntry>
</body></text>
</martif>
"""
_BASIC_LINES = [
    "测试术语库",
    "apple · noun",
    "a fruit",
    "苹果",
    "吃一个苹果",
    "概念级定义",
    "cat",
    "猫",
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


def test_martif_title_terms_definitions_and_translation_pair(tmp_path):
    path = tmp_path / "a.tbx"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_new_dialect_namespace_ntig_and_uppercase_suffix(tmp_path):
    xml = (
        '<?xml version="1.0"?>'
        '<tbx xmlns="urn:iso:std:iso:30042:ed-2" type="TBX-Basic">'
        "<tbxHeader><fileDesc><titleStmt><title>新代术语库</title>"
        "</titleStmt></fileDesc></tbxHeader>"
        '<text><body><conceptEntry id="c1">'
        '<langSec xml:lang="en"><termSec><term>dog</term>'
        '<termNote type="partOfSpeech">noun</termNote></termSec></langSec>'
        '<langSec xml:lang="zh"><termSec><term>狗</term>'
        "<note>一种家畜</note></termSec></langSec>"
        "</conceptEntry></body></text></tbx>"
    )
    path = tmp_path / "A.TBX"
    path.write_text(xml, encoding="utf-8")
    assert _lines(path) == ["新代术语库", "dog · noun", "狗", "一种家畜"]

    ntig = tmp_path / "b.tbx"
    ntig.write_text(
        "<martif><text><body><termEntry>"
        '<langSet xml:lang="en"><ntig><termGrp><term>bird</term>'
        '<termNote type="partOfSpeech">noun</termNote></termGrp></ntig>'
        "</langSet>"
        '<langSet xml:lang="zh"><tig><term>鸟</term></tig></langSet>'
        "</termEntry></body></text></martif>",
        encoding="utf-8",
    )
    assert _lines(ntig) == ["bird · noun", "鸟"]


def test_gbk_encoding_declaration_fallback(tmp_path):
    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        "<martif><text><body><termEntry>"
        '<langSet xml:lang="zh"><tig><term>苹果</term>'
        '<descrip type="definition">一种水果</descrip></tig></langSet>'
        "</termEntry></body></text></martif>"
    )
    path = tmp_path / "a.tbx"
    path.write_bytes(xml.encode("gbk"))
    assert _lines(path) == ["苹果", "一种水果"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.tbx"
    wrong.write_text(
        "<glossary><termEntry><langSet><tig><term>词</term></tig>"
        "</langSet></termEntry></glossary>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.tbx"
    bad.write_text("<martif><text><body><termEntry>", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.tbx"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE martif [<!ENTITY x "释义">]>'
        "<martif><text><body><termEntry><langSet><tig><term>词</term>"
        '<descrip type="definition">&x;</descrip></tig></langSet>'
        "</termEntry></body></text></martif>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_single_term_metadata_only_and_empty_rejected(tmp_path):
    single = tmp_path / "a.tbx"
    single.write_text(
        "<martif><text><body><termEntry><langSet><tig>"
        "<term>apple</term></tig></langSet></termEntry>"
        "</body></text></martif>",
        encoding="utf-8",
    )
    assert classify_import_urls([single.as_uri()]) == []

    metadata_only = tmp_path / "b.tbx"
    metadata_only.write_text(
        "<martif><martifHeader><fileDesc><titleStmt>"
        "<title>空术语库</title></titleStmt></fileDesc></martifHeader>"
        "<text><body></body></text></martif>",
        encoding="utf-8",
    )
    assert classify_import_urls([metadata_only.as_uri()]) == []

    empty = tmp_path / "c.tbx"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_empty_term_and_missing_term_skipped_others_kept(tmp_path):
    path = tmp_path / "a.tbx"
    path.write_text(
        "<martif><text><body>"
        "<termEntry><langSet><tig><term>  </term>"
        '<descrip type="definition">空术语释义</descrip></tig></langSet>'
        "</termEntry>"
        "<termEntry><langSet><tig>"
        '<descrip type="definition">无术语释义</descrip></tig></langSet>'
        "</termEntry>"
        "<termEntry><langSet><tig><term>apple</term>"
        '<descrip type="definition">一种水果</descrip></tig></langSet>'
        "</termEntry>"
        "</body></text></martif>",
        encoding="utf-8",
    )
    assert _lines(path) == ["apple", "一种水果"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    tbx_path = folder / "2.tbx"
    tbx_path.write_text(
        "<martif><text><body><termEntry><langSet><tig><term>词</term>"
        '<descrip type="definition">夹内释义</descrip></tig></langSet>'
        "</termEntry></body></text></martif>",
        encoding="utf-8",
    )
    (folder / "3.tbx").write_text("<martif><text>", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), tbx_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tbx_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(
            "a.tbx",
            "<martif><text><body><termEntry><langSet><tig>"
            "<term>词</term>"
            '<descrip type="definition">包内释义</descrip></tig>'
            "</langSet></termEntry></body></text></martif>",
        )
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    entries = "".join(
        "<termEntry><langSet><tig>"
        f"<term>词{i}</term>"
        f'<descrip type="definition">释义{i}</descrip>'
        "</tig></langSet></termEntry>"
        for i in range(60_000)
    )
    path = tmp_path / "big.tbx"
    path.write_text(
        f"<martif><text><body>{entries}</body></text></martif>",
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[:2] == ["词0", "释义0"]
    assert lines[-2:] == ["词49999", "释义49999"]


def test_cli_tbx_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.tbx"
    path.write_text(
        "<martif><text><body><termEntry><langSet><tig><term>词</term>"
        '<descrip type="definition">释义</descrip></tig></langSet>'
        "</termEntry></body></text></martif>",
        encoding="utf-8",
    )
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TBX 术语库 .tbx" in usage_text("0.0.0")

    bad = tmp_path / "bad.tbx"
    bad.write_text("<martif><text>", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TBX 术语库里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TBX 术语库" in decision.stderr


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


def test_text_dialog_tbx_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.tbx"
    path.write_text(
        "<martif><text><body><termEntry><langSet><tig><term>词</term>"
        '<descrip type="definition">释义</descrip></tig></langSet>'
        "</termEntry></body></text></martif>",
        encoding="utf-8",
    )
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.xdxf *.xdxf.dz *.tbx" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_tbx(tmp_path):
    path = tmp_path / "a.tbx"
    path.write_text(
        "<martif><text><body><termEntry><langSet><tig><term>词</term>"
        '<descrip type="definition">释义</descrip></tig></langSet>'
        "</termEntry></body></text></martif>",
        encoding="utf-8",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
