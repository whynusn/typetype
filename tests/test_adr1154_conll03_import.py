"""CoNLL-2003 .conll03 导入（ADR-1154）。

盘点：标注族已认至
CoNLL-U Plus，唯四列
实体标注 CoNLL-2003
.conll03 全路不认。严
格对账单元：单空格四
列词元/Penn 词性/组块/
实体、空行分句、
-DOCSTART- 分文档；列
数不齐、制表分隔、词
性/组块/实体越界、
DOCSTART 形不合规整
份拒绝，标注抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做实体分析；顶层拖放/
粘贴/命令行/转发、文
本对话框、文件夹内成
员都认；压缩包内成员
不递归。测试数据手写
同形结构（含 GBK）。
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


_DOCUMENT = (
    "-DOCSTART- -X- -X- O\n"
    "\n"
    "EU NNP B-NP B-ORG\n"
    "rejects VBZ B-VP O\n"
    "German JJ B-NP B-MISC\n"
    "call NN I-NP O\n"
    "to TO B-PP O\n"
    "boycott VB I-VP O\n"
    "British JJ B-NP B-MISC\n"
    "lamb NN I-NP O\n"
    ". . O O\n"
    "\n"
    "Peter NNP B-NP B-PER\n"
    "Blackburn NNP I-NP I-PER\n"
    "\n"
)
_EXPECTED = [
    "CoNLL-2003 标注句 ref",
    "文档：-DOCSTART-",
    "EU rejects German call to boycott British lamb .",
    "  EU / NNP / B-NP / B-ORG",
    "  rejects / VBZ / B-VP",
    "  German / JJ / B-NP / B-MISC",
    "  call / NN / I-NP",
    "  to / TO / B-PP",
    "  boycott / VB / I-VP",
    "  British / JJ / B-NP / B-MISC",
    "  lamb / NN / I-NP",
    "  . / .",
    "Peter Blackburn",
    "  Peter / NNP / B-NP / B-PER",
    "  Blackburn / NNP / I-NP / I-PER",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conll03(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL03")
    assert _lines(path) == _EXPECTED


def test_gbk_conll03(tmp_path):
    document = "北京 NNP B-NP B-LOC\n欢迎 VBZ B-VP O\n你 PRP B-NP O\n"
    path = tmp_path / "ref.conll03"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1] == "北京 欢迎 你"
    assert lines[2] == "  北京 / NNP / B-NP / B-LOC"


def test_iob_shape_rejected(tmp_path):
    # 两列 IOB 形不是 CoNLL-2003 四列，整份拒绝。
    path = _write_doc(tmp_path / "ref.conll03", "EU B-ORG\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    token = "EU NNP B-NP B-ORG\n"
    cases = {
        "empty.conll03": "",
        "docstart-only.conll03": "-DOCSTART- -X- -X- O\n",
        "three-cols.conll03": "EU NNP B-NP\n",
        "five-cols.conll03": "EU NNP B-NP B-ORG extra\n",
        "tab-separated.conll03": "EU\tNNP\tB-NP\tB-ORG\n",
        "double-space.conll03": "EU  NNP B-NP B-ORG\n",
        "bad-pos.conll03": token.replace("NNP", "NOUN"),
        "lower-pos.conll03": token.replace("NNP", "nnp"),
        "bad-chunk.conll03": token.replace("B-NP", "B-XX"),
        "chunk-no-prefix.conll03": token.replace("B-NP", "NP"),
        "bad-ner.conll03": token.replace("B-ORG", "B-ANIMAL"),
        "ner-lower.conll03": token.replace("B-ORG", "b-org"),
        "ner-bioes.conll03": token.replace("B-ORG", "S-ORG"),
        "docstart-bad.conll03": "-DOCSTART- -X- -X- B-ORG\n" + token,
        "docstart-short.conll03": "-DOCSTART-\n" + token,
        "docstart-token.conll03": "-DOCSTART- NNP B-NP O\n",
        "mixed-width.conll03": token + "rejects VBZ B-VP\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conll03")
    (folder / "3.conll03").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conll03_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conll03")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conll03")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conll03_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conll03")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL-2003 .conll03" in usage_text("0.0.0")

    bad = tmp_path / "bad.conll03"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL-2003 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL-2003" in decision.stderr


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


def test_text_dialog_conll03_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conll03")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL03")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL-2003 标注句 ref"
