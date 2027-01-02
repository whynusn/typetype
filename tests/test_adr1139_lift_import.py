"""LIFT .lift 导入（ADR-1139）。

盘点：语音/标注族已认
GRXML/JSGF/FSG/ARPA/
MLF/CTM/STM/RTTM/UEM/
TRN/TextGrid/EAF/EXB/
CHA/TRS/ANVIL/LAB/
TIMIT 对齐/FLExText，
唯 LIFT 词典 .lift 全
路不认。严格对账单
元：lift/header/entry
层级、lexical-unit 词
头必在、至少一个
sense、form/gloss 恰
含一份 text；形不符
整份拒绝，词典抽成
单个纯文本 .txt 进同
一缓存与文本预览队
列，不做词典编辑/形
态分析；顶层拖放/粘
贴/命令行/转发、文
本对话框、文件夹内
成员都认；压缩包内
成员不递归。测试数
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
<lift version="0.13" producer="test">
  <header>
    <ranges>
      <range id="semantic-domain">
        <range-element id="1">
          <label><form lang="en"><text>Universe</text></form></label>
        </range-element>
      </range>
    </ranges>
  </header>
  <entry id="apple_1" guid="g1">
    <lexical-unit>
      <form lang="en"><text>apple</text></form>
    </lexical-unit>
    <pronunciation>
      <form lang="en-fonipa"><text>ˈæpəl</text></form>
    </pronunciation>
    <variant>
      <form lang="en"><text>apples</text></form>
      <trait name="variant-type" value="plural"/>
    </variant>
    <sense id="s1">
      <grammatical-info value="Noun"/>
      <gloss lang="zh"><text>苹果</text></gloss>
      <definition>
        <form lang="zh"><text>一种水果</text></form>
      </definition>
      <example>
        <form lang="en"><text>She eats an <span>apple</span>.</text></form>
        <translation>
          <form lang="zh"><text>她吃一个苹果。</text></form>
        </translation>
      </example>
    </sense>
    <sense id="s2">
      <gloss lang="zh"><text>苹果树</text></gloss>
    </sense>
  </entry>
  <entry id="run_1">
    <lexical-unit>
      <form lang="en"><text>run</text></form>
    </lexical-unit>
    <sense id="s3">
      <grammatical-info value="Verb"/>
      <gloss lang="zh"><text>跑</text></gloss>
    </sense>
  </entry>
</lift>
"""
_EXPECTED = [
    "LIFT 词典 ref",
    "apple",
    "  发音：ˈæpəl",
    "  变体：apples",
    "  义项：[Noun] 苹果",
    "    定义：一种水果",
    "    例句：She eats an apple.",
    "      例译：她吃一个苹果。",
    "  义项：苹果树",
    "run",
    "  义项：[Verb] 跑",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_lift(tmp_path):
    path = _write_doc(tmp_path / "ref.LIFT")
    assert _lines(path) == _EXPECTED


def test_gbk_lift(tmp_path):
    document = _DOCUMENT.replace("苹果树", "果树").replace("ˈæpəl", "apple")
    path = tmp_path / "ref.lift"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "LIFT 词典 ref"
    assert "  义项：果树" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.lift": "",
        "not-xml.lift": "hello world\n",
        "wrong-root.lift": _DOCUMENT.replace("lift", "lexicon"),
        "entity.lift": _DOCUMENT.replace(
            "<lift", '<!DOCTYPE d [<!ENTITY x "y">]><lift'
        ),
        "unknown-child.lift": _DOCUMENT.replace("<entry", "<bogus/><entry", 1),
        "no-headword.lift": _DOCUMENT.replace("lexical-unit", "citation"),
        "no-sense.lift": _DOCUMENT.replace("sense", "note"),
        "empty-form.lift": _DOCUMENT.replace("<text>apple</text>", "<text> </text>"),
        "unknown-header.lift": _DOCUMENT.replace("ranges", "bogus"),
        "bad-trait.lift": _DOCUMENT.replace('value="plural"', 'value=""'),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lift")
    (folder / "3.lift").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lift_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.lift")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.lift")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lift_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.lift")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "LIFT .lift" in usage_text("0.0.0")

    bad = tmp_path / "bad.lift"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "LIFT 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个LIFT" in decision.stderr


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


def test_text_dialog_lift_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.lift")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.LIFT")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "LIFT 词典 ref"
