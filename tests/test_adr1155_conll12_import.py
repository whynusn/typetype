"""CoNLL-2012 .conll12 导入（ADR-1155）。

盘点：标注族已认至
CoNLL-2003，唯共指列
式 CoNLL-2012
.conll12 全路不认。严
格对账单元：#begin/
#end document 分文
档、空行分句、至少十
二列、文档/部分/词序
对账、论元列数与谓词
数相等；越界整份拒
绝，标注抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，不做共
指分析；顶层拖放/粘
贴/命令行/转发、文本
对话框、文件夹内成员
都认；压缩包内成员不
递归。测试数据手写同
形结构（含 GBK）。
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


_DOC = "nw/wsj/00/wsj_0001"
_DOCUMENT = (
    f"#begin document ({_DOC}); part 000\n"
    f"{_DOC} 0 0 John NNP (TOP(S(NP* - - - - (PERSON* (ARG0* (1\n"
    f"{_DOC} 0 1 loves VBZ (VP* love 01 - - * (V* -\n"
    f"{_DOC} 0 2 Mary NNP (NP* - - - - (PERSON*) *) (2)\n"
    f"{_DOC} 0 3 . . *))) - - - - * * -\n"
    "\n"
    f"{_DOC} 0 0 Done VBN (TOP(S(VP* - - - - * -\n"
    f"{_DOC} 0 1 . . *)) - - - - * -\n"
    "\n"
    "#end document\n"
)
_EXPECTED = [
    "CoNLL-2012 标注句 ref",
    f"文档：{_DOC} part 000",
    "John loves Mary .",
    "  John / NNP / (PERSON* / (1",
    "  loves / VBZ / love.01",
    "  Mary / NNP / (PERSON*) / (2)",
    "  . / .",
    "Done .",
    "  Done / VBN",
    "  . / .",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conll12(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL12")
    assert _lines(path) == _EXPECTED


def test_gbk_conll12(tmp_path):
    document = (
        "#begin document (zh/1); part 000\n"
        "zh/1 0 0 北京 NNP (TOP(S(NP* - - - - (GPE*) -\n"
        "zh/1 0 1 欢迎 VB (VP* - - - - * -\n"
        "\n"
        "#end document\n"
    )
    path = tmp_path / "ref.conll12"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[2] == "北京 欢迎"
    assert lines[3] == "  北京 / NNP / (GPE*)"


def test_conll03_shape_rejected(tmp_path):
    # 四列 CoNLL-2003 形不是 CoNLL-2012，整份拒绝。
    path = _write_doc(tmp_path / "ref.conll12", "EU NNP B-NP B-ORG\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    row = f"{_DOC} 0 0 John NNP (NP* - - - - (PERSON*) -\n"
    head = f"#begin document ({_DOC}); part 000\n"
    cases = {
        "empty.conll12": "",
        "no-begin.conll12": row + "#end document\n",
        "no-end.conll12": head + row,
        "empty-doc.conll12": head + "#end document\n",
        "nested.conll12": head + head + row + "#end document\n",
        "end-first.conll12": "#end document\n" + head + row + "#end document\n",
        "bad-begin.conll12": "#begin document wsj; part 000\n"
        + row
        + "#end document\n",
        "eleven-cols.conll12": head
        + f"{_DOC} 0 0 John NNP (NP* - - - - *\n#end document\n",
        "wrong-doc.conll12": head + row.replace(_DOC, "nw/other") + "#end document\n",
        "wrong-part.conll12": head + row.replace(" 0 0 ", " 1 0 ") + "#end document\n",
        "word-number.conll12": head + row.replace(" 0 0 ", " 0 1 ") + "#end document\n",
        "bad-pos.conll12": head + row.replace("NNP", "NOUN") + "#end document\n",
        "parse-no-star.conll12": head + row.replace("(NP*", "(NP") + "#end document\n",
        "parse-two-stars.conll12": head
        + row.replace("(NP*", "(NP**")
        + "#end document\n",
        "lemma-no-frameset.conll12": head
        + row.replace("- - - -", "love - - -")
        + "#end document\n",
        "frameset-no-lemma.conll12": head
        + row.replace("- - - -", "- 01 - -")
        + "#end document\n",
        "bad-frameset.conll12": head
        + row.replace("- - - -", "love 1 - -")
        + "#end document\n",
        "bad-sense.conll12": head
        + row.replace("- - - -", "- - x -")
        + "#end document\n",
        "bad-ne.conll12": head
        + row.replace("(PERSON*)", "(ANIMAL*)")
        + "#end document\n",
        "bad-coref.conll12": head + row.replace(" -\n", " x\n") + "#end document\n",
        "arg-without-predicate.conll12": head
        + row.replace(" -\n", " (ARG0* -\n")
        + "#end document\n",
        "predicate-without-arg.conll12": head
        + row.replace("- - - -", "love 01 - -")
        + "#end document\n",
        "bad-arg.conll12": head
        + row.replace("- - - -", "love 01 - -").replace(" -\n", " (XX* -\n")
        + "#end document\n",
        "mixed-width.conll12": head
        + row
        + f"{_DOC} 0 1 loves VBZ (VP* love 01 - - * (V* -\n"
        + "#end document\n",
        "leading-space.conll12": head + " " + row + "#end document\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conll12")
    (folder / "3.conll12").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conll12_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conll12")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conll12")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conll12_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conll12")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL-2012 .conll12" in usage_text("0.0.0")

    bad = tmp_path / "bad.conll12"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL-2012 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL-2012" in decision.stderr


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


def test_text_dialog_conll12_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conll12")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL12")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL-2012 标注句 ref"
