"""PDB .pdb 导入（ADR-1173）。

盘点：序列族已认至
GFA，唯结构 .pdb 全
路不认（.vcf 已被名
片占用，变异 VCF 不
在此列）。严格对账单
元：定列记录按规范分
段、段序不倒退，ATOM/
HETATM 定列字段与序
号递增，SEQRES/
SHEET/SITE 计数、
HELIX 长度、NUMMDL
与 MODEL 个数、
CONECT 引用存在、
MASTER 计数与实际记
录数相等；抽成单个纯
文本 .txt 进同一缓存
与文本预览队列，不做
结构计算；顶层拖放/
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
    "HEADER    DEMO PROTEIN                            02-JAN-27   1DEM\n"
    "TITLE     DEMO STRUCTURE FOR TYPING\n"
    "COMPND    MOL_ID: 1; MOLECULE: DEMO PROTEIN;\n"
    "SOURCE    MOL_ID: 1; ORGANISM_SCIENTIFIC: HOMO SAPIENS;\n"
    "KEYWDS    DEMO, TYPING\n"
    "EXPDTA    X-RAY DIFFRACTION\n"
    "AUTHOR    WANG,Y.\n"
    "REVDAT   1   02-JAN-27 1DEM    0\n"
    "JRNL        AUTH   WANG,Y.\n"
    "JRNL        TITL   DEMO STRUCTURE\n"
    "REMARK   2 RESOLUTION.    2.00 ANGSTROMS.\n"
    "DBREF  1DEM A    1    3  UNP    P00001   DEMO_HUMAN       1      3\n"
    "SEQRES   1 A    3  MET ALA GLY\n"
    "HET    HEM  A   4      2\n"
    "HETNAM     HEM HEME\n"
    "FORMUL   2  HEM    C34 H32 FE N4 O4\n"
    "HELIX    1  H1 MET A    1  GLY A    3  1                                   3\n"
    "SHEET    1  S1 1 ALA A   2  ALA A   2  0\n"
    "SSBOND   1 CYS A    2    CYS A    3                                      2.05\n"
    "LINK         FE  HEM A   4                 NE2 HIS A   2     1555   1555  2.10\n"
    "SITE     1 AC1  2 ALA A   2  GLY A   3\n"
    "CRYST1   50.000   60.000   70.000  90.00  90.00  90.00 P 21 21 21    4\n"
    "ORIGX1      1.000000  0.000000  0.000000        0.00000\n"
    "ORIGX2      0.000000  1.000000  0.000000        0.00000\n"
    "ORIGX3      0.000000  0.000000  1.000000        0.00000\n"
    "SCALE1      0.020000  0.000000  0.000000        0.00000\n"
    "SCALE2      0.000000  0.016667  0.000000        0.00000\n"
    "SCALE3      0.000000  0.000000  0.014286        0.00000\n"
    "ATOM      1  N   MET A   1      11.104  13.207   2.100  1.00 20.00           N\n"
    "ATOM      2  CA  MET A   1      12.560  13.500   2.300  1.00 18.50           C\n"
    "ANISOU    2  CA  MET A   1     1000   1200   1100      0      0      0       C\n"
    "ATOM      3  C   ALA A   2      13.800  14.100   2.900  1.00 19.25           C\n"
    "ATOM      4  O   GLY A   3      14.500  15.000   3.400  1.00 21.00           O\n"
    "TER       5      GLY A   3\n"
    "HETATM    6  FE  HEM A   4      15.000  16.000   4.000  1.00 15.00          FE\n"
    "HETATM    7  NA  HEM A   4      16.200  16.500   4.100  1.00 16.00           N\n"
    "CONECT    6    7\n"
    "MASTER        1    0    1    1    1    0    1    6   10    1    1    1\n"
    "END\n"
)
_EXPECTED = [
    "PDB 结构 demo",
    "HEADER DEMO PROTEIN 02-JAN-27 1DEM",
    "TITLE DEMO STRUCTURE FOR TYPING",
    "COMPND MOL_ID: 1; MOLECULE: DEMO PROTEIN;",
    "SOURCE MOL_ID: 1; ORGANISM_SCIENTIFIC: HOMO SAPIENS;",
    "KEYWDS DEMO, TYPING",
    "EXPDTA X-RAY DIFFRACTION",
    "AUTHOR WANG,Y.",
    "REVDAT 1 02-JAN-27 1DEM 0",
    "JRNL AUTH WANG,Y.",
    "JRNL TITL DEMO STRUCTURE",
    "REMARK 2 RESOLUTION. 2.00 ANGSTROMS.",
    "DBREF 1DEM A 1 3 UNP P00001 DEMO_HUMAN 1 3",
    "SEQRES 1 A 3 MET ALA GLY",
    "HET HEM A 4 2",
    "HETNAM HEM HEME",
    "FORMUL 2 HEM C34 H32 FE N4 O4",
    "HELIX 1 H1 MET A 1 GLY A 3 1 3",
    "SHEET 1 S1 1 ALA A 2 ALA A 2 0",
    "SSBOND 1 CYS A 2 CYS A 3 2.05",
    "LINK FE HEM A 4 NE2 HIS A 2 1555 1555 2.10",
    "SITE 1 AC1 2 ALA A 2 GLY A 3",
    "CRYST1 50.000 60.000 70.000 90.00 90.00 90.00 P 21 21 21 4",
    "ORIGX1 1.000000 0.000000 0.000000 0.00000",
    "ORIGX2 0.000000 1.000000 0.000000 0.00000",
    "ORIGX3 0.000000 0.000000 1.000000 0.00000",
    "SCALE1 0.020000 0.000000 0.000000 0.00000",
    "SCALE2 0.000000 0.016667 0.000000 0.00000",
    "SCALE3 0.000000 0.000000 0.014286 0.00000",
    "ATOM 1 N MET A 1 11.104 13.207 2.100 1.00 20.00 N",
    "ATOM 2 CA MET A 1 12.560 13.500 2.300 1.00 18.50 C",
    "ANISOU 2 CA MET A 1 1000 1200 1100 0 0 0 C",
    "ATOM 3 C ALA A 2 13.800 14.100 2.900 1.00 19.25 C",
    "ATOM 4 O GLY A 3 14.500 15.000 3.400 1.00 21.00 O",
    "TER 5 GLY A 3",
    "HETATM 6 FE HEM A 4 15.000 16.000 4.000 1.00 15.00 FE",
    "HETATM 7 NA HEM A 4 16.200 16.500 4.100 1.00 16.00 N",
    "CONECT 6 7",
    "MASTER 1 0 1 1 1 0 1 6 10 1 1 1",
    "END",
]
_ATOM = (
    "ATOM      1  N   MET A   1      11.104  13.207   2.100  1.00 20.00           N\n"
)


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_pdb(tmp_path):
    path = _write_doc(tmp_path / "demo.PDB")
    assert _lines(path) == _EXPECTED


def test_minimal_and_multi_model_pdb(tmp_path):
    path = _write_doc(tmp_path / "mini.pdb", _ATOM + "END\n")
    assert _lines(path)[1:] == [
        "ATOM 1 N MET A 1 11.104 13.207 2.100 1.00 20.00 N",
        "END",
    ]
    multi = (
        "NUMMDL       2\n"
        "MODEL        1\n" + _ATOM + "ENDMDL\n"
        "MODEL        2\n" + _ATOM + "ENDMDL\n"
        "END\n"
    )
    path = _write_doc(tmp_path / "multi.pdb", multi)
    assert _lines(path)[1] == "NUMMDL 2"
    assert _lines(path)[-1] == "END"


def test_gbk_encoded_pdb(tmp_path):
    document = _DOCUMENT.replace("DEMO STRUCTURE FOR TYPING", "演示结构")
    path = tmp_path / "demo.pdb"
    path.write_bytes(document.encode("gbk"))
    assert "TITLE 演示结构" in _lines(path)


def test_gfa_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "demo.pdb", "S\tseg1\tACGTACGT\tLN:i:8\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = _DOCUMENT
    lines = good.splitlines(keepends=True)

    def mutate(prefix, fn):
        return "".join(fn(line) if line.startswith(prefix) else line for line in lines)

    cases = {
        "empty.pdb": "",
        "blank-line.pdb": good + "\n",
        "no-atom.pdb": lines[0] + "END\n",
        "unknown-record.pdb": good.replace("END\n", "FOO   bar\nEND\n"),
        "after-end.pdb": good + "REMARK   2 late\n",
        "section-order.pdb": good.replace("SEQRES", "REMARK"),
        "header-date.pdb": good.replace("02-JAN-27", "02-XXX-27", 1),
        "jrnl-sub.pdb": good.replace("JRNL        AUTH", "JRNL        XXXX"),
        "seqres-count.pdb": good.replace("SEQRES   1 A    3", "SEQRES   1 A    4"),
        "helix-length.pdb": mutate("HELIX", lambda line: line[:-2] + "4\n"),
        "sheet-sense.pdb": mutate("SHEET", lambda line: line[:-2] + "2\n"),
        "cryst-angle.pdb": good.replace("90.00  90.00  90.00", "90.00  90.00 190.00"),
        "serial-duplicate.pdb": good.replace("ATOM      2", "ATOM      1"),
        "coord-format.pdb": good.replace("11.104", "11.10 "),
        "element.pdb": good.replace("20.00           N", "20.00          XX"),
        "anisou-dangling.pdb": good.replace("ANISOU    2", "ANISOU    9"),
        "conect-dangling.pdb": good.replace("CONECT    6    7", "CONECT    6    9"),
        "master-count.pdb": mutate("MASTER", lambda line: line[:65] + "    2\n"),
        "nummdl-mismatch.pdb": good.replace("EXPDTA", "NUMMDL       2\nEXPDTA", 1),
        "model-unclosed.pdb": good.replace(
            "ATOM      1", "MODEL        1\nATOM      1", 1
        ),
        "long-line.pdb": mutate(
            "TITLE", lambda line: line.rstrip("\n") + "X" * 60 + "\n"
        ),
        "tab.pdb": good.replace("TITLE     DEMO", "TITLE\tDEMO"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.pdb")
    (folder / "3.pdb").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_pdb_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.pdb")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.pdb")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_pdb_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.pdb")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PDB .pdb" in usage_text("0.0.0")

    bad = tmp_path / "bad.pdb"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PDB 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PDB" in decision.stderr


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


def test_text_dialog_pdb_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.pdb")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.PDB")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "PDB 结构 demo"
