"""FLExText .flextext 导入（ADR-1138）。

盘点：语音/标注族已认
GRXML/JSGF/FSG/ARPA/
MLF/CTM/STM/RTTM/UEM/
TRN/TextGrid/EAF/EXB/
CHA/TRS/ANVIL/LAB/
TIMIT 对齐，唯 FLEx
隔行对照 .flextext 全
路不认。严格对账单
元：document/
interlinear-text/
paragraphs/paragraph/
phrases/phrase 层级、
item 类型白名单、word
恰有 txt 或 punct 之
一、至少一个 phrase；
形不符整份拒绝，隔行
对照抽成单个纯文本
.txt 进同一缓存与文
本预览队列，不做词
典/语法分析；顶层拖
放/粘贴/命令行/转
发、文本对话框、文件
夹内成员都认；压缩包
内成员不递归。测试数
据手写同形结构（含
GBK）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path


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


_DOCUMENT = """<?xml version="1.0" encoding="utf-8"?>
<document version="2">
  <interlinear-text>
    <item type="title" lang="en">Demo text</item>
    <languages>
      <language lang="en" font="Charis SIL"/>
    </languages>
    <paragraphs>
      <paragraph>
        <phrases>
          <phrase>
            <item type="txt" lang="en">She sees it.</item>
            <words>
              <word>
                <item type="txt" lang="en">She</item>
                <item type="gls" lang="zh">她</item>
              </word>
              <word>
                <item type="txt" lang="en">sees</item>
                <morphemes>
                  <morph>
                    <item type="txt" lang="en">see</item>
                  </morph>
                </morphemes>
                <item type="gls" lang="zh">看见</item>
              </word>
              <word>
                <item type="txt" lang="en">it</item>
              </word>
              <word>
                <item type="punct">.</item>
              </word>
            </words>
            <item type="gls" lang="zh">她看见它。</item>
          </phrase>
          <phrase>
            <words>
              <word>
                <item type="txt" lang="en">Yes</item>
              </word>
              <word>
                <item type="punct">!</item>
              </word>
            </words>
          </phrase>
        </phrases>
      </paragraph>
    </paragraphs>
  </interlinear-text>
</document>
"""
_EXPECTED = [
    "FLExText 隔行对照 ref",
    "标题：Demo text",
    "She sees it.",
    "  词注：She=她；sees=看见",
    "  译文：她看见它。",
    "Yes!",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_flextext(tmp_path):
    path = _write_doc(tmp_path / "ref.FLEXTEXT")
    assert _lines(path) == _EXPECTED


def test_gbk_flextext(tmp_path):
    document = _DOCUMENT.replace("Demo text", "示例文本")
    path = tmp_path / "ref.flextext"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "FLExText 隔行对照 ref"
    assert "标题：示例文本" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.flextext": "",
        "not-xml.flextext": "hello world\n",
        "wrong-root.flextext": _DOCUMENT.replace("document", "corpus"),
        "entity.flextext": _DOCUMENT.replace(
            "<document", '<!DOCTYPE d [<!ENTITY x "y">]><document'
        ),
        "unknown-item-type.flextext": _DOCUMENT.replace('type="title"', 'type="bogus"'),
        "word-without-txt.flextext": _DOCUMENT.replace(
            '<item type="txt" lang="en">it</item>',
            '<item type="pos" lang="en">pron</item>',
        ),
        "word-txt-and-punct.flextext": _DOCUMENT.replace(
            '<item type="punct">.</item>',
            '<item type="txt" lang="en">dot</item><item type="punct">.</item>',
        ),
        "unknown-child.flextext": _DOCUMENT.replace(
            "<paragraphs>", "<bogus/><paragraphs>"
        ),
        "no-phrase.flextext": _DOCUMENT.replace("<phrase>", "<!--").replace(
            "</phrase>", "-->"
        ),
        "empty-item.flextext": _DOCUMENT.replace("Demo text", "  "),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.flextext")
    (folder / "3.flextext").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_flextext_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.flextext")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.flextext")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_flextext_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.flextext")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FLExText .flextext" in usage_text("0.0.0")

    bad = tmp_path / "bad.flextext"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FLExText 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FLExText" in decision.stderr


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


def test_text_dialog_flextext_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.flextext")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.FLEXTEXT")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "FLExText 隔行对照 ref"
