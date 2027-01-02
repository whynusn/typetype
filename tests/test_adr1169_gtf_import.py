"""GTF .gtf 导入（ADR-1169）。

盘点：序列族已认至
BED，唯 GTF 基因注释
.gtf 全路不认。严格
对账单元：可选 # 注
释、其后九列记录
（frame 只在 CDS 行
取 0/1/2、属性列
key "value"; 序列且
gene_id 必备）；抽成
单个纯文本 .txt 进同
一缓存与文本预览队
列，不做坐标换算；顶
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
    "# 基因注释 sample\n"
    'chr1\tensembl\tgene\t101\t900\t.\t+\t.\tgene_id "G1"; gene_name "基因一";\n'
    'chr1\tensembl\ttranscript\t101\t900\t.\t+\t.\tgene_id "G1"; '
    'transcript_id "T1"; tag "basic"; tag "appris";\n'
    'chr1\tensembl\tCDS\t201\t800\t12.5\t+\t0\tgene_id "G1"; '
    'transcript_id "T1"; exon_number "1";\n'
)
_EXPECTED = [
    "GTF 注释句 genes",
    "# 基因注释 sample",
    "chr1:101-900 +",
    "gene ensembl . .",
    'gene_id "G1"; gene_name "基因一";',
    "chr1:101-900 +",
    "transcript ensembl . .",
    'gene_id "G1"; transcript_id "T1"; tag "basic"; tag "appris";',
    "chr1:201-800 +",
    "CDS ensembl 12.5 0",
    'gene_id "G1"; transcript_id "T1"; exon_number "1";',
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_gtf(tmp_path):
    path = _write_doc(tmp_path / "genes.GTF")
    assert _lines(path) == _EXPECTED


def test_minimal_gtf(tmp_path):
    path = _write_doc(
        tmp_path / "genes.gtf",
        'chr2\tsrc\texon\t1\t9\t.\t-\t.\tgene_id "G2"; transcript_id "";\n',
    )
    assert _lines(path)[1:] == [
        "chr2:1-9 -",
        "exon src . .",
        'gene_id "G2"; transcript_id "";',
    ]


def test_gbk_gtf(tmp_path):
    document = '# 蛋白注释\nchr1\tsrc\tgene\t1\t9\t.\t+\t.\tgene_id "基因一";\n'
    path = tmp_path / "genes.gtf"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path)[1:] == [
        "# 蛋白注释",
        "chr1:1-9 +",
        "gene src . .",
        'gene_id "基因一";',
    ]


def test_bed_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "genes.gtf", "chr1\t100\t900\tgene1\t1000\t+\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = 'chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id "G1";\n'
    cases = {
        "empty.gtf": "",
        "comment-only.gtf": "# 只有注释\n",
        "blank-line.gtf": good + "\n",
        "space-separated.gtf": 'chr1 src gene 101 900 . + . gene_id "G1";\n',
        "eight-fields.gtf": "chr1\tsrc\tgene\t101\t900\t.\t+\t.\n",
        "ten-fields.gtf": good.rstrip("\n") + "\textra\n",
        "empty-field.gtf": 'chr1\t\tgene\t101\t900\t.\t+\t.\tgene_id "G1";\n',
        "start-zero.gtf": 'chr1\tsrc\tgene\t0\t900\t.\t+\t.\tgene_id "G1";\n',
        "start-after-end.gtf": 'chr1\tsrc\tgene\t900\t101\t.\t+\t.\tgene_id "G1";\n',
        "start-leading-zero.gtf": 'chr1\tsrc\tgene\t0101\t900\t.\t+\t.\tgene_id "G1";\n',
        "score-bad.gtf": 'chr1\tsrc\tgene\t101\t900\thigh\t+\t.\tgene_id "G1";\n',
        "strand-bad.gtf": 'chr1\tsrc\tgene\t101\t900\t.\t?\t.\tgene_id "G1";\n',
        "frame-on-gene.gtf": 'chr1\tsrc\tgene\t101\t900\t.\t+\t0\tgene_id "G1";\n',
        "frame-missing-cds.gtf": 'chr1\tsrc\tCDS\t101\t900\t.\t+\t.\tgene_id "G1";\n',
        "frame-too-big.gtf": 'chr1\tsrc\tCDS\t101\t900\t.\t+\t3\tgene_id "G1";\n',
        "feature-dot.gtf": 'chr1\tsrc\t.\t101\t900\t.\t+\t.\tgene_id "G1";\n',
        "attr-no-semicolon.gtf": 'chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id "G1"\n',
        "attr-unquoted.gtf": "chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id G1;\n",
        "attr-gff3-style.gtf": "chr1\tsrc\tgene\t101\t900\t.\t+\t.\tID=G1\n",
        "attr-no-gene-id.gtf": 'chr1\tsrc\tgene\t101\t900\t.\t+\t.\ttranscript_id "T1";\n',
        "attr-dup-gene-id.gtf": (
            'chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id "G1"; gene_id "G2";\n'
        ),
        "attr-dup-key.gtf": (
            'chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id "G1"; gene_name "a"; '
            'gene_name "b";\n'
        ),
        "attr-empty-value.gtf": 'chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id "";\n',
        "attr-double-space.gtf": (
            'chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id "G1";  gene_name "a";\n'
        ),
        "second-bad.gtf": good + good.replace("\t101\t", "\t0\t"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gtf")
    (folder / "3.gtf").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gtf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "genes.gtf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "genes.gtf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gtf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "genes.gtf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GTF .gtf" in usage_text("0.0.0")

    bad = tmp_path / "bad.gtf"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GTF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GTF" in decision.stderr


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


def test_text_dialog_gtf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "genes.gtf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["genes.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(
        tmp_path / "genes.GTF",
        'chr2\tsrc\texon\t1\t9\t.\t-\t.\tgene_id "G2";\n',
    )
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "GTF 注释句 genes"
