"""SAM .sam 导入（ADR-1166）。

盘点：序列族已认至
FASTQ，唯 SAM 比对
.sam 全路不认。严格
对账单元：可选头行在
前、其后每行十一个必
备字段制表分隔、可选
标签殿后；抽成单个纯
文本 .txt 进同一缓存
与文本预览队列，SEQ
与 QUAL 各按 60 字折
行，不做比对换算；顶
层拖放/粘贴/命令行/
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
    "@HD\tVN:1.6\tSO:coordinate\n"
    "@SQ\tSN:chr1\tLN:248956422\n"
    "@CO\t比对说明 sample\n"
    "read1\t0\tchr1\t101\t60\t68M\t*\t0\t0\t"
    + "ACGT" * 17
    + "\t"
    + "I" * 68
    + "\tNM:i:0\tAS:i:68\n"
    "read2\t4\t*\t0\t0\t*\t*\t0\t0\tACGTNACGTN\tIIIIIIIIII\n"
    "read3\t99\tchr1\t201\t30\t4M1I5M\t=\t301\t150\tACGTACGTAC\tABCDEFGHIJ"
    "\tXX:Z:note here\tYY:B:i,1,2,3\n"
)
_EXPECTED = [
    "SAM 比对句 reads",
    "@HD VN:1.6 SO:coordinate",
    "@SQ SN:chr1 LN:248956422",
    "@CO 比对说明 sample",
    "read1",
    "0 chr1 101 60 68M * 0 0",
    "ACGT" * 15,
    "ACGTACGT",
    "I" * 60,
    "I" * 8,
    "NM:i:0 AS:i:68",
    "read2",
    "4 * 0 0 * * 0 0",
    "ACGTNACGTN",
    "IIIIIIIIII",
    "read3",
    "99 chr1 201 30 4M1I5M = 301 150",
    "ACGTACGTAC",
    "ABCDEFGHIJ",
    "XX:Z:note here YY:B:i,1,2,3",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_sam(tmp_path):
    path = _write_doc(tmp_path / "reads.SAM")
    assert _lines(path) == _EXPECTED


def test_no_header_single_record(tmp_path):
    path = _write_doc(
        tmp_path / "reads.sam",
        "only\t0\tchr1\t1\t60\t4M\t*\t0\t0\tACGT\tIIII\n",
    )
    assert _lines(path)[1:] == ["only", "0 chr1 1 60 4M * 0 0", "ACGT", "IIII"]


def test_gbk_sam(tmp_path):
    document = (
        "@CO\t蛋白片段说明\nread1\t0\tchr1\t1\t60\t8M\t*\t0\t0\tACGTACGT\tIIIIIIII\n"
    )
    path = tmp_path / "reads.sam"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path)[1] == "@CO 蛋白片段说明"


def test_fastq_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "reads.sam", "@read1\nACGT\n+\nIIII\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "read1\t0\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\tIIII\n"
    cases = {
        "empty.sam": "",
        "header-only.sam": "@HD\tVN:1.6\n",
        "blank-line.sam": good + "\n",
        "space-separated.sam": "read1 0 chr1 101 60 4M * 0 0 ACGT IIII\n",
        "ten-fields.sam": "read1\t0\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\n",
        "empty-field.sam": "read1\t0\tchr1\t101\t60\t4M\t*\t0\t0\t\tIIII\n",
        "qname-at.sam": "re@d1\t0\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\tIIII\n",
        "flag-range.sam": "read1\t65536\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\tIIII\n",
        "flag-leading-zero.sam": "read1\t00\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\tIIII\n",
        "mapq-range.sam": "read1\t0\tchr1\t101\t256\t4M\t*\t0\t0\tACGT\tIIII\n",
        "pos-zero-placed.sam": "read1\t0\tchr1\t0\t60\t4M\t*\t0\t0\tACGT\tIIII\n",
        "unplaced-pos.sam": "read1\t4\t*\t101\t0\t*\t*\t0\t0\tACGT\tIIII\n",
        "unplaced-cigar.sam": "read1\t4\t*\t0\t0\t4M\t*\t0\t0\tACGT\tIIII\n",
        "cigar-shape.sam": "read1\t0\tchr1\t101\t60\t4Z\t*\t0\t0\tACGT\tIIII\n",
        "cigar-length.sam": "read1\t0\tchr1\t101\t60\t5M\t*\t0\t0\tACGT\tIIII\n",
        "mate-pos.sam": "read1\t0\tchr1\t101\t60\t4M\t*\t301\t0\tACGT\tIIII\n",
        "tlen-negzero.sam": "read1\t0\tchr1\t101\t60\t4M\t*\t0\t-0\tACGT\tIIII\n",
        "seq-digit.sam": "read1\t0\tchr1\t101\t60\t4M\t*\t0\t0\tACG1\tIIII\n",
        "qual-short.sam": "read1\t0\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\tIII\n",
        "qual-no-seq.sam": "read1\t4\t*\t0\t0\t*\t*\t0\t0\t*\tIIII\n",
        "header-after.sam": good + "@HD\tVN:1.6\n",
        "header-code.sam": "@XX\tVN:1.6\n" + good,
        "header-no-vn.sam": "@HD\tSO:coordinate\n" + good,
        "header-sq-no-ln.sam": "@SQ\tSN:chr1\n" + good,
        "header-dup-tag.sam": "@HD\tVN:1.6\tVN:1.5\n" + good,
        "optional-type.sam": good.rstrip("\n") + "\tNM:Q:0\n",
        "optional-int.sam": good.rstrip("\n") + "\tNM:i:zero\n",
        "optional-dup.sam": good.rstrip("\n") + "\tNM:i:0\tNM:i:1\n",
        "optional-hex.sam": good.rstrip("\n") + "\tXH:H:abc\n",
        "second-bad.sam": good + "read2\t0\tchr1\t101\t60\t4M\t*\t0\t0\tACGT\tIII\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sam")
    (folder / "3.sam").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sam_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "reads.sam")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "reads.sam")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sam_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "reads.sam")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SAM .sam" in usage_text("0.0.0")

    bad = tmp_path / "bad.sam"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SAM 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SAM" in decision.stderr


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


def test_text_dialog_sam_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "reads.sam")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["reads.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(
        tmp_path / "reads.SAM",
        "only\t0\tchr1\t1\t60\t4M\t*\t0\t0\tACGT\tIIII\n",
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "SAM 比对句 reads"
