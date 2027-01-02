"""FASTQ .fastq 导入（ADR-1165）。

盘点：序列族已认至
FASTA，唯 FASTQ 测
序 .fastq 全路不认。
严格对账单元：每条记
录严格四行——@标识
可选说明、序列行、+
行（可复述标识与说
明）、与序列等长的质
量行；抽成单个纯文本
.txt 进同一缓存与文
本预览队列，序列与质
量各按 60 字折行，不
做质量换算；顶层拖放/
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
    "@read1 human BRCA1 fragment\n" + "ACGT" * 17 + "\n+\n" + "I" * 68 + "\n@read2\n"
    "ACGTNACGTN\n"
    "+read2\n"
    "IIIIIIIIII\n"
    "@read3 paired end\n"
    "TTTTGGGG\n"
    "+read3 paired end\n"
    "ABCDEFGH\n"
)
_EXPECTED = [
    "FASTQ 测序句 reads",
    "read1 human BRCA1 fragment",
    "ACGT" * 15,
    "ACGTACGT",
    "I" * 60,
    "I" * 8,
    "read2",
    "ACGTNACGTN",
    "IIIIIIIIII",
    "read3 paired end",
    "TTTTGGGG",
    "ABCDEFGH",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_fastq(tmp_path):
    path = _write_doc(tmp_path / "reads.FASTQ")
    assert _lines(path) == _EXPECTED


def test_single_record_no_description(tmp_path):
    path = _write_doc(tmp_path / "reads.fastq", "@only\nACGT\n+\nIIII\n")
    assert _lines(path)[1:] == ["only", "ACGT", "IIII"]


def test_gbk_fastq(tmp_path):
    document = "@read1 蛋白片段\nACGTACGT\n+\nIIIIIIII\n"
    path = tmp_path / "reads.fastq"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path)[1:] == ["read1 蛋白片段", "ACGTACGT", "IIIIIIII"]


def test_fasta_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "reads.fastq", ">seq1 desc\nACGTACGT\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "@read1 desc\nACGTACGT\n+\nIIIIIIII\n"
    cases = {
        "empty.fastq": "",
        "three-lines.fastq": "@read1\nACGT\n+\n",
        "blank-line.fastq": good + "\n",
        "no-at.fastq": "read1\nACGT\n+\nIIII\n",
        "bad-id.fastq": "@ read1\nACGT\n+\nIIII\n",
        "empty-id.fastq": "@\nACGT\n+\nIIII\n",
        "double-space-desc.fastq": "@read1  desc\nACGT\n+\nIIII\n",
        "trailing-space-desc.fastq": "@read1 desc \nACGT\n+\nIIII\n",
        "digit-sequence.fastq": "@read1\nACGT1234\n+\nIIIIIIII\n",
        "space-sequence.fastq": "@read1\nACGT ACG\n+\nIIIIIIII\n",
        "gap-only.fastq": "@read1\n----\n+\nIIII\n",
        "star-sequence.fastq": "@read1\nACGT*\n+\nIIIII\n",
        "plus-mismatch.fastq": "@read1 desc\nACGT\n+read1\nIIII\n",
        "plus-other.fastq": "@read1\nACGT\n+read2\nIIII\n",
        "quality-short.fastq": "@read1\nACGTACGT\n+\nIIII\n",
        "quality-long.fastq": "@read1\nACGT\n+\nIIIIIIII\n",
        "quality-space.fastq": "@read1\nACGTACGT\n+\nIIII III\n",
        "quality-nonascii.fastq": "@read1\nACGT\n+\nIIIé\n",
        "second-doc-bad.fastq": good + "@read2\nACGT\n+\nIII\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.fastq")
    (folder / "3.fastq").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_fastq_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "reads.fastq")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "reads.fastq")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_fastq_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "reads.fastq")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FASTQ .fastq" in usage_text("0.0.0")

    bad = tmp_path / "bad.fastq"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FASTQ 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FASTQ" in decision.stderr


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


def test_text_dialog_fastq_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "reads.fastq")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["reads.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "reads.FASTQ", "@only\nACGT\n+\nIIII\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "FASTQ 测序句 reads"
