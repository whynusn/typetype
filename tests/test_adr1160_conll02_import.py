"""CoNLL-2002 .conll02 导入（ADR-1160）。

盘点：标注族已认至
BMES，CoNLL 年份形已
认 2003/2009/2012，唯
2002 两列实体标注
.conll02 全路不认。严
格对账单元：每行单空
格分两列、空行分句、
实体只认 PER/LOC/
ORG/MISC 的 B-/I-/O、
I- 须紧接同类型、全
文件至少一个实体；标
注抽成单个纯文本 .txt
进同一缓存与文本预览
队列，不做实体分析；
顶层拖放/粘贴/命令行/
转发、文本对话框、文
件夹内成员都认；压缩
包内成员不递归。测试
数据手写同形结构（含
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


_DOCUMENT = (
    "-DOCSTART- O\n"
    "\n"
    "John B-PER\n"
    "Smith I-PER\n"
    "lives O\n"
    "in O\n"
    "New B-LOC\n"
    "York I-LOC\n"
    ". O\n"
    "\n"
    "Acme B-ORG\n"
    "won O\n"
    "the O\n"
    "Nobel B-MISC\n"
    "Prize I-MISC\n"
    ". O\n"
)
_EXPECTED = [
    "CoNLL-2002 标注句 ref",
    "文档：-DOCSTART-",
    "John Smith lives in New York .",
    "  PER: John Smith",
    "  LOC: New York",
    "Acme won the Nobel Prize .",
    "  ORG: Acme",
    "  MISC: Nobel Prize",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conll02(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL02")
    assert _lines(path) == _EXPECTED


def test_adjacent_same_type_spans(tmp_path):
    document = "John B-PER\nMary B-PER\nmet O\n"
    path = _write_doc(tmp_path / "ref.conll02", document)
    lines = _lines(path)
    assert lines[1] == "John Mary met"
    assert lines[2:] == ["  PER: John", "  PER: Mary"]


def test_gbk_conll02(tmp_path):
    document = "小明 B-PER\n去 O\n北京 B-LOC\n。 O\n"
    path = tmp_path / "ref.conll02"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1] == "小明 去 北京 。"
    assert lines[2:] == ["  PER: 小明", "  LOC: 北京"]


def test_conll03_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "ref.conll02",
        "John NNP B-NP B-PER\nSmith NNP I-NP I-PER\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "John B-PER\ngoes O\n"
    cases = {
        "empty.conll02": "",
        "comment.conll02": "# note\n" + good,
        "one-column.conll02": "John\n",
        "three-columns.conll02": "John NNP B-PER\n",
        "tab.conll02": "John\tB-PER\ngoes\tO\n",
        "double-space.conll02": "John  B-PER\n",
        "orphan-i.conll02": "John I-PER\ngoes O\n",
        "i-after-o.conll02": "John B-PER\ngoes O\nSmith I-PER\n",
        "i-mismatch.conll02": "John B-PER\nSmith I-LOC\n",
        "i-new-sentence.conll02": good + "\nMary I-PER\n",
        "unknown-type.conll02": "John B-DATE\ngoes O\n",
        "lower-label.conll02": "John B-per\ngoes O\n",
        "bare-label.conll02": "John PER\ngoes O\n",
        "s-label.conll02": "John S-PER\ngoes O\n",
        "no-span.conll02": "John O\ngoes O\n",
        "bad-docstart.conll02": "-DOCSTART- -X- O\n\n" + good,
        "docstart-token.conll02": "-DOCSTART- B-PER\n",
        "second-sentence-bad.conll02": good + "\nMary I-PER\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conll02")
    (folder / "3.conll02").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conll02_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conll02")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conll02")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conll02_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conll02")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL-2002 .conll02" in usage_text("0.0.0")

    bad = tmp_path / "bad.conll02"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL-2002 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL-2002" in decision.stderr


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


def test_text_dialog_conll02_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conll02")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL02")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL-2002 标注句 ref"
