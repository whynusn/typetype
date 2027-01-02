"""GenBank .gb/.gbk 导入（ADR-1170）。

盘点：序列族已认至
GTF，唯 GenBank 序列
记录 .gb/.gbk 全路不
认（.vcf 已被名片占
用，变异形不另占后
缀）。严格对账单元：
LOCUS 头行、头部关键
词（DEFINITION/
ACCESSION 必备）、
FEATURES 特征与限定
符、ORIGIN 序列、//
终结，LOCUS 声明长度
与碱基数对账；抽成单
个纯文本 .txt 进同一
缓存与文本预览队列，
不做翻译；顶层拖放/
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


_FEATURES = "FEATURES" + " " * 13 + "Location/Qualifiers\n"
_DOCUMENT = (
    "LOCUS       DEMO1             20 bp    DNA     linear   SYN 02-JAN-2027\n"
    "DEFINITION  演示序列一号。\n"
    "ACCESSION   DEMO0001\n"
    "VERSION     DEMO0001.1\n"
    "SOURCE      synthetic construct\n"
    "  ORGANISM  synthetic construct\n"
    + _FEATURES
    + "     source          1..20\n"
    + '                     /organism="synthetic construct"\n'
    + "     CDS             1..12\n"
    + '                     /product="演示蛋白"\n'
    + "ORIGIN\n"
    + "        1 atgcatgcat gcatgcatgc\n"
    + "//\n"
)
_EXPECTED = [
    "GenBank 序列句 demo",
    "LOCUS       DEMO1             20 bp    DNA     linear   SYN 02-JAN-2027",
    "DEFINITION  演示序列一号。",
    "ACCESSION   DEMO0001",
    "VERSION     DEMO0001.1",
    "SOURCE      synthetic construct",
    "ORGANISM  synthetic construct",
    "FEATURES",
    "source 1..20",
    '/organism="synthetic construct"',
    "CDS 1..12",
    '/product="演示蛋白"',
    "ORIGIN",
    "1 atgcatgcat gcatgcatgc",
    "//",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_genbank(tmp_path):
    path = _write_doc(tmp_path / "demo.GBK")
    assert _lines(path) == _EXPECTED


def test_minimal_genbank_gb(tmp_path):
    document = (
        "LOCUS       MINI 4 bp DNA SYN 02-JAN-2027\n"
        "DEFINITION  mini.\n"
        "ACCESSION   MINI1\n"
        + _FEATURES
        + "     source          1..4\n"
        + "ORIGIN\n"
        + "        1 acgt\n"
        + "//\n"
    )
    path = _write_doc(tmp_path / "mini.gb", document)
    assert _lines(path)[1:] == [
        "LOCUS       MINI 4 bp DNA SYN 02-JAN-2027",
        "DEFINITION  mini.",
        "ACCESSION   MINI1",
        "FEATURES",
        "source 1..4",
        "ORIGIN",
        "1 acgt",
        "//",
    ]


def test_gbk_encoded_genbank(tmp_path):
    document = _DOCUMENT.replace("演示序列一号", "蛋白序列")
    path = tmp_path / "demo.gbk"
    path.write_bytes(document.encode("gbk"))
    assert "DEFINITION  蛋白序列。" in _lines(path)


def test_gtf_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "demo.gbk",
        'chr1\tsrc\tgene\t101\t900\t.\t+\t.\tgene_id "G1";\n',
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = _DOCUMENT
    cases = {
        "empty.gbk": "",
        "blank-line.gbk": good + "\n",
        "no-locus.gbk": good.split("\n", 1)[1],
        "length-mismatch.gbk": good.replace("20 bp", "21 bp"),
        "length-leading-zero.gbk": good.replace("20 bp", "020 bp"),
        "no-definition.gbk": good.replace("DEFINITION  演示序列一号。\n", ""),
        "no-accession.gbk": good.replace("ACCESSION   DEMO0001\n", ""),
        "no-features.gbk": good.replace(_FEATURES, ""),
        "no-feature-entry.gbk": good.replace(
            "     source          1..20\n"
            '                     /organism="synthetic construct"\n'
            "     CDS             1..12\n"
            '                     /product="演示蛋白"\n',
            "",
        ),
        "qualifier-before-feature.gbk": good.replace(
            "     source          1..20\n", ""
        ).replace("     CDS             1..12\n", ""),
        "no-origin.gbk": good.replace("ORIGIN\n", ""),
        "no-terminator.gbk": good.replace("//\n", ""),
        "seq-position.gbk": good.replace("        1 atg", "        2 atg"),
        "seq-group-too-long.gbk": good.replace(
            "atgcatgcat gcatgcatgc", "atgcatgcatg catgcatgc"
        ),
        "seq-bad-char.gbk": good.replace("atgcatgcat", "atgcatgca1"),
        "trailing-junk.gbk": good + "junk\n",
        "second-bad.gbk": good + good.replace("20 bp", "19 bp"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gbk")
    (folder / "3.gbk").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_genbank_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.gbk")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.gbk")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_genbank_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.gbk")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GenBank .gb/.gbk" in usage_text("0.0.0")

    bad = tmp_path / "bad.gbk"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GenBank 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GenBank" in decision.stderr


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


def test_text_dialog_genbank_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.gbk")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.GB")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "GenBank 序列句 demo"
