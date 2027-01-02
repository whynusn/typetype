"""GFF3 .gff3 导入（ADR-1167）。

盘点：序列族已认至
SAM，唯 GFF3 标注
.gff3 全路不认（.vcf
已被名片占用，变异形
不借后缀）。严格对账
单元：首行版本指令、
其后指令/注释与九列
记录、尾部可带嵌入
FASTA；抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，嵌入序
列按 60 字折行，不做
坐标换算；顶层拖放/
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
    "##gff-version 3\n"
    "##sequence-region chr1 1 1000\n"
    "# 基因标注 sample\n"
    "chr1\t.\tgene\t101\t900\t.\t+\t.\tID=gene1;Name=BRCA%20x\n"
    "chr1\tensembl\tmRNA\t101\t900\t12.5\t+\t.\tID=mrna1;Parent=gene1\n"
    "chr1\tensembl\tCDS\t201\t500\t.\t+\t0\tID=cds1;Parent=mrna1\n"
    "##FASTA\n"
    ">chr1\n" + "ACGT" * 17 + "\n"
)
_EXPECTED = [
    "GFF3 标注句 genes",
    "##gff-version 3",
    "##sequence-region chr1 1 1000",
    "# 基因标注 sample",
    "chr1:101-900 +",
    ". gene . .",
    "ID=gene1;Name=BRCA%20x",
    "chr1:101-900 +",
    "ensembl mRNA 12.5 .",
    "ID=mrna1;Parent=gene1",
    "chr1:201-500 +",
    "ensembl CDS . 0",
    "ID=cds1;Parent=mrna1",
    "##FASTA",
    ">chr1",
    "ACGT" * 15,
    "ACGTACGT",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_gff3(tmp_path):
    path = _write_doc(tmp_path / "genes.GFF3")
    assert _lines(path) == _EXPECTED


def test_minimal_single_record(tmp_path):
    path = _write_doc(
        tmp_path / "genes.gff3",
        "##gff-version 3\nchr2\t.\tgene\t1\t9\t.\t-\t.\t.\n",
    )
    assert _lines(path)[1:] == [
        "##gff-version 3",
        "chr2:1-9 -",
        ". gene . .",
    ]


def test_gbk_gff3(tmp_path):
    document = "##gff-version 3\n# 蛋白标注\nchr1\t.\tgene\t1\t9\t.\t+\t.\t.\n"
    path = tmp_path / "genes.gff3"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path)[2] == "# 蛋白标注"


def test_sam_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "genes.gff3",
        "read1\t0\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\tIIII\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "chr1\t.\tgene\t101\t900\t.\t+\t.\tID=gene1\n"
    head = "##gff-version 3\n"
    cases = {
        "empty.gff3": "",
        "no-version.gff3": good,
        "version-2.gff3": "##gff-version 2\n" + good,
        "header-only.gff3": head,
        "blank-line.gff3": head + good + "\n",
        "space-separated.gff3": head + "chr1 . gene 101 900 . + . ID=gene1\n",
        "eight-fields.gff3": head + "chr1\t.\tgene\t101\t900\t.\t+\t.\n",
        "empty-field.gff3": head + "chr1\t\tgene\t101\t900\t.\t+\t.\t.\n",
        "start-after-end.gff3": head + "chr1\t.\tgene\t901\t900\t.\t+\t.\t.\n",
        "start-zero.gff3": head + "chr1\t.\tgene\t0\t900\t.\t+\t.\t.\n",
        "start-leading-zero.gff3": head + "chr1\t.\tgene\t0101\t900\t.\t+\t.\t.\n",
        "score-word.gff3": head + "chr1\t.\tgene\t101\t900\thigh\t+\t.\t.\n",
        "strand-bad.gff3": head + "chr1\t.\tgene\t101\t900\t.\t*\t.\t.\n",
        "phase-non-cds.gff3": head + "chr1\t.\tgene\t101\t900\t.\t+\t0\t.\n",
        "phase-cds-dot.gff3": head + "chr1\t.\tCDS\t101\t900\t.\t+\t.\t.\n",
        "attr-no-eq.gff3": head + "chr1\t.\tgene\t101\t900\t.\t+\t.\tID\n",
        "attr-dup-key.gff3": head + "chr1\t.\tgene\t101\t900\t.\t+\t.\tID=a;ID=b\n",
        "attr-bad-escape.gff3": head + "chr1\t.\tgene\t101\t900\t.\t+\t.\tName=a%2\n",
        "attr-space.gff3": head + "chr1\t.\tgene\t101\t900\t.\t+\t.\tName=a b\n",
        "id-dup.gff3": head + good + good,
        "parent-unknown.gff3": head
        + "chr1\t.\tmRNA\t101\t900\t.\t+\t.\tID=m1;Parent=nope\n",
        "parent-self.gff3": head
        + "chr1\t.\tmRNA\t101\t900\t.\t+\t.\tID=m1;Parent=m1\n",
        "parent-cycle.gff3": head
        + "chr1\t.\tgene\t101\t900\t.\t+\t.\tID=a;Parent=b\n"
        + "chr1\t.\tgene\t101\t900\t.\t+\t.\tID=b;Parent=a\n",
        "region-dup.gff3": head
        + "##sequence-region chr1 1 1000\n"
        + "##sequence-region chr1 1 2000\n"
        + good,
        "outside-region.gff3": head + "##sequence-region chr1 1 500\n" + good,
        "fasta-no-record.gff3": head + "##FASTA\n>chr1\nACGT\n",
        "fasta-empty.gff3": head + good + "##FASTA\n",
        "fasta-bad-seq.gff3": head + good + "##FASTA\n>chr1\nACG1\n",
        "fasta-no-seq.gff3": head + good + "##FASTA\n>chr1\n>chr2\nACGT\n",
        "second-bad.gff3": head + good + "chr1\t.\tgene\t1\t9\t.\t+\t0\t.\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gff3")
    (folder / "3.gff3").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gff3_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "genes.gff3")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "genes.gff3")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gff3_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "genes.gff3")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GFF3 .gff3" in usage_text("0.0.0")

    bad = tmp_path / "bad.gff3"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GFF3 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GFF3" in decision.stderr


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


def test_text_dialog_gff3_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "genes.gff3")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["genes.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(
        tmp_path / "genes.GFF3",
        "##gff-version 3\nchr2\t.\tgene\t1\t9\t.\t-\t.\t.\n",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "GFF3 标注句 genes"
