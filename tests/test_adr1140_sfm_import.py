"""SFM .sfm 导入（ADR-1140）。

盘点：语音/标注族已认
GRXML/JSGF/FSG/ARPA/
MLF/CTM/STM/RTTM/UEM/
TRN/TextGrid/EAF/EXB/
CHA/TRS/ANVIL/LAB/
TIMIT 对齐/FLExText/
LIFT，唯 SFM 标记记录
.sfm 全路不认。严格对
账单元：空行分记录、
\\lx 词条/\\ref 参照开
记录、字段标记走
MDF/文本白名单、续行
并回上一字段、首条
\\_sh 文件头只对账不
渲染；形不符整份拒
绝，标记记录抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做词典编辑/形态分
析；顶层拖放/粘贴/命
令行/转发、文本对话
框、文件夹内成员都
认；压缩包内成员不递
归。测试数据手写同形
结构（含 GBK）。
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


_DOCUMENT = """\\_sh v3.0  400  MDF 4.0
\\_DateStampHasFourDigitYear

\\lx apple
\\ph ˈæpəl
\\ps n
\\ge apple
\\gn 苹果
\\dn 一种水果，
  长在树上
\\xe She eats an apple.
\\xn 她吃一个苹果。
\\dt 31/Dec/2026

\\lx run
\\ps v
\\ge run; jog
\\gn 跑

\\ref text1.1
\\tx She eats an apple.
\\mb she eat -s an apple
\\ge she eat -3SG a apple
\\ft 她吃一个苹果。
"""
_EXPECTED = [
    "SFM 标记记录 ref",
    "apple",
    "  发音：ˈæpəl",
    "  词性：n",
    "  释义（英）：apple",
    "  释义（国）：苹果",
    "  定义（国）：一种水果， 长在树上",
    "  例句：She eats an apple.",
    "  例译（国）：她吃一个苹果。",
    "run",
    "  词性：v",
    "  释义（英）：run; jog",
    "  释义（国）：跑",
    "参照：text1.1",
    "  原文：She eats an apple.",
    "  语素切分：she eat -s an apple",
    "  释义（英）：she eat -3SG a apple",
    "  意译：她吃一个苹果。",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_sfm(tmp_path):
    path = _write_doc(tmp_path / "ref.SFM")
    assert _lines(path) == _EXPECTED


def test_gbk_sfm(tmp_path):
    document = _DOCUMENT.replace("ˈæpəl", "apple").replace("苹果。", "果子。")
    path = tmp_path / "ref.sfm"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "SFM 标记记录 ref"
    assert "  意译：她吃一个果子。" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.sfm": "",
        "plain.sfm": "hello world\n",
        "no-start.sfm": "\\ps n\n\\ge apple\n",
        "unknown-marker.sfm": _DOCUMENT.replace("\\ph", "\\zz"),
        "empty-field.sfm": _DOCUMENT.replace("\\ge apple", "\\ge"),
        "no-content.sfm": "\\lx apple\n\\ph ˈæpəl\n",
        "header-only.sfm": "\\_sh v3.0  400  MDF 4.0\n",
        "header-late.sfm": _DOCUMENT.replace("\\lx run", "\\_sh v3.0\n\n\\lx run"),
        "continuation-first.sfm": "续行在先\n" + _DOCUMENT,
        "bad-field.sfm": _DOCUMENT.replace("\\ps n", "\\ ps n"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sfm")
    (folder / "3.sfm").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sfm_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.sfm")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.sfm")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sfm_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.sfm")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SFM .sfm" in usage_text("0.0.0")

    bad = tmp_path / "bad.sfm"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SFM 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SFM" in decision.stderr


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


def test_text_dialog_sfm_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.sfm")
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
    path = _write_doc(tmp_path / "ref.SFM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "SFM 标记记录 ref"
