"""PRMTOP .prmtop/.parm7 导入（ADR-1180）。

盘点：结构族已认至
PSF，唯 Amber 拓扑形
.prmtop/.parm7 全路不
认。严格对账单元：
%VERSION 头行、%FLAG
分节按既定顺序、
%FORMAT 定列宽切字
段、POINTERS 计数与
各节字段数对账、残
基指针单调、电荷有
限质量为正、键/角/
二面角 3 倍编码索引
与参数号对账、非键
排除逐原子计数合计、
微扰形拒绝；抽成单
个纯文本 .txt 进同一
缓存与文本预览队列，
不做拓扑计算；顶层
拖放/粘贴/命令行/转
发、文本对话框、文
件夹内成员都认；压
缩包内成员不递归。
测试数据手写同形拓
扑（含 GBK）。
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


def _flag(name, fmt, fields):
    repeat = int(fmt.split("I")[0].split("E")[0].split("a")[0])
    lines = [f"%FLAG {name}", f"%FORMAT({fmt})"]
    for start in range(0, len(fields), repeat):
        lines.append("".join(fields[start : start + repeat]).rstrip())
    return lines


def _ints(values):
    return [f"{value:8d}" for value in values]


def _floats(values):
    return [f"{value:16.8E}" for value in values]


def _chars(values):
    return [f"{value:<4}"[:4] for value in values]


_POINTERS = [
    4, 3, 1, 2, 0, 1, 0, 1, 0, 0, 1, 2, 2, 1, 1, 2,
    1, 1, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0,
]  # fmt: skip


def _build(pointers=None, extra=(), title="演示拓扑"):
    lines = ["%VERSION  VERSION_STAMP = V0001.000  DATE = 01/02/27  18:44:34"]
    lines += _flag("TITLE", "20a4", _chars([title[i : i + 4] for i in range(0, 80, 4)]))
    lines += _flag("POINTERS", "10I8", _ints(pointers or _POINTERS))
    lines += _flag("ATOM_NAME", "20a4", _chars(["N", "CA", "C", "O"]))
    lines += _flag("CHARGE", "5E16.8", _floats([-0.3, 0.21, 0.51, -0.834]))
    lines += _flag("ATOMIC_NUMBER", "10I8", _ints([7, 6, 6, 8]))
    lines += _flag("MASS", "5E16.8", _floats([14.007, 12.011, 12.011, 15.9994]))
    lines += _flag("ATOM_TYPE_INDEX", "10I8", _ints([1, 2, 3, 1]))
    lines += _flag("NUMBER_EXCLUDED_ATOMS", "10I8", _ints([1, 0, 0, 0]))
    lines += _flag("NONBONDED_PARM_INDEX", "10I8", _ints([1, 2, 3, 2, 4, 5, 3, 5, 6]))
    lines += _flag("RESIDUE_LABEL", "20a4", _chars(["MET", "HOH"]))
    lines += _flag("RESIDUE_POINTER", "10I8", _ints([1, 4]))
    lines += _flag("BOND_FORCE_CONSTANT", "5E16.8", _floats([300.0, 310.0]))
    lines += _flag("BOND_EQUIL_VALUE", "5E16.8", _floats([1.45, 1.52]))
    lines += _flag("ANGLE_FORCE_CONSTANT", "5E16.8", _floats([50.0]))
    lines += _flag("ANGLE_EQUIL_VALUE", "5E16.8", _floats([2.0]))
    lines += _flag("DIHEDRAL_FORCE_CONSTANT", "5E16.8", _floats([1.0]))
    lines += _flag("DIHEDRAL_PERIODICITY", "5E16.8", _floats([3.0]))
    lines += _flag("DIHEDRAL_PHASE", "5E16.8", _floats([0.0]))
    lines += _flag("SCEE_SCALE_FACTOR", "5E16.8", _floats([1.2]))
    lines += _flag("SCNB_SCALE_FACTOR", "5E16.8", _floats([2.0]))
    lines += _flag("SOLTY", "5E16.8", _floats([0.0, 0.0, 0.0]))
    lines += _flag(
        "LENNARD_JONES_ACOEF", "5E16.8", _floats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    )
    lines += _flag(
        "LENNARD_JONES_BCOEF", "5E16.8", _floats([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    )
    lines += _flag("BONDS_INC_HYDROGEN", "10I8", _ints([0, 3, 1]))
    lines += _flag("BONDS_WITHOUT_HYDROGEN", "10I8", _ints([3, 6, 2, 6, 9, 1]))
    lines += _flag("ANGLES_INC_HYDROGEN", "10I8", [])
    lines += _flag("ANGLES_WITHOUT_HYDROGEN", "10I8", _ints([0, 3, 6, 1]))
    lines += _flag("DIHEDRALS_INC_HYDROGEN", "10I8", [])
    lines += _flag("DIHEDRALS_WITHOUT_HYDROGEN", "10I8", _ints([0, 3, -6, 9, 1]))
    lines += _flag("EXCLUDED_ATOMS_LIST", "10I8", _ints([4]))
    lines += _flag("AMBER_ATOM_TYPE", "20a4", _chars(["N", "CT", "C", "O"]))
    for name, fmt, fields in extra:
        lines += _flag(name, fmt, fields)
    return "\n".join(lines) + "\n"


_PRMTOP = _build()
_EXPECTED = [
    "PRMTOP 拓扑 demo",
    "标题 演示拓扑",
    "原子 4 个 类型 3 种 残基 2 个",
    "残基 1 MET：3 个原子",
    "原子 1 N 类型 N 电荷 -3.00000000E-01 质量 1.40070000E+01",
    "原子 2 CA 类型 CT 电荷 2.10000000E-01 质量 1.20110000E+01",
    "原子 3 C 类型 C 电荷 5.10000000E-01 质量 1.20110000E+01",
    "残基 2 HOH：1 个原子",
    "原子 4 O 类型 O 电荷 -8.34000000E-01 质量 1.59994000E+01",
    "键（含氢） 1 条",
    "键（含氢） 1-2 参数 1",
    "键（无氢） 2 条",
    "键（无氢） 2-3 参数 2",
    "键（无氢） 3-4 参数 1",
    "角（含氢） 0 条",
    "角（无氢） 1 条",
    "角（无氢） 1-2-3 参数 1",
    "二面角（含氢） 0 条",
    "二面角（无氢） 1 条",
    "二面角（无氢） 1-2-3-4 参数 1 非正常",
    "非键排除 1 条",
    "非键排除 原子 1：4",
]


def _write_doc(path, document=_PRMTOP):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_prmtop(tmp_path):
    path = _write_doc(tmp_path / "demo.PRMTOP")
    assert _lines(path) == _EXPECTED


def test_parm7_and_solvent_box_radius(tmp_path):
    document = _build(
        extra=[
            ("SOLVENT_POINTERS", "10I8", _ints([2, 2, 4])),
            ("ATOMS_PER_MOLECULE", "10I8", _ints([3, 1])),
            ("BOX_DIMENSIONS", "5E16.8", _floats([90.0, 30.0, 30.0, 30.0])),
            ("RADIUS_SET", "1a80", [f"{'mbondi2':<80}"]),
            ("RADII", "5E16.8", _floats([1.6, 1.7, 1.7, 1.5])),
            ("SCREEN", "5E16.8", _floats([0.8, 0.8, 0.8, 0.8])),
        ]
    )
    path = _write_doc(tmp_path / "demo.parm7", document)
    lines = _lines(path)
    assert lines[-4:] == [
        "溶剂指针 首个溶剂残基 2 分子 2 个 首个溶剂原子 4",
        "每分子原子数 3 1",
        "盒子 角度 9.00000000E+01 边 3.00000000E+01 3.00000000E+01 3.00000000E+01",
        "半径集 mbondi2",
    ]


def test_gbk_encoded_prmtop(tmp_path):
    path = tmp_path / "demo.prmtop"
    path.write_bytes(_PRMTOP.encode("gbk"))
    assert "标题 演示拓扑" in _lines(path)


def test_psf_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "demo.prmtop", "PSF\n\n       1 !NTITLE\n* x\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    perturbed = list(_POINTERS)
    perturbed[20] = 1
    cases = {
        "empty.prmtop": "",
        "version.prmtop": _PRMTOP.replace("%VERSION", "%VERSIOX"),
        "flag-unknown.prmtop": _PRMTOP + "%FLAG FOO\n%FORMAT(10I8)\n",
        "flag-order.prmtop": _PRMTOP.replace("%FLAG CHARGE", "%FLAG MASS").replace(
            "%FLAG MASS\n%FORMAT(5E16.8)\n 1.40070000E+01",
            "%FLAG CHARGE\n%FORMAT(5E16.8)\n 1.40070000E+01",
        ),
        "format-kind.prmtop": _PRMTOP.replace(
            "%FLAG CHARGE\n%FORMAT(5E16.8)", "%FLAG CHARGE\n%FORMAT(10I8)"
        ),
        "data-lines.prmtop": _PRMTOP.replace(
            "%FLAG ATOM_NAME\n%FORMAT(20a4)\nN   CA  C   O\n",
            "%FLAG ATOM_NAME\n%FORMAT(20a4)\nN   CA  C   O\nCA\n",
        ),
        "pointers-negative.prmtop": _build(pointers=[-4] + _POINTERS[1:]),
        "perturbed.prmtop": _build(pointers=perturbed),
        "atom-name-blank.prmtop": _PRMTOP.replace("N   CA  C   O", "    CA  C   O"),
        "charge-nan.prmtop": _PRMTOP.replace("-3.00000000E-01", "             nan"),
        "mass-zero.prmtop": _PRMTOP.replace("1.40070000E+01", "0.00000000E+00"),
        "atomic-number.prmtop": _PRMTOP.replace(
            "%FLAG ATOMIC_NUMBER\n%FORMAT(10I8)\n       7",
            "%FLAG ATOMIC_NUMBER\n%FORMAT(10I8)\n     999",
        ),
        "type-index.prmtop": _PRMTOP.replace(
            "%FLAG ATOM_TYPE_INDEX\n%FORMAT(10I8)\n       1       2       3       1",
            "%FLAG ATOM_TYPE_INDEX\n%FORMAT(10I8)\n       1       2       3       9",
        ),
        "parm-index-zero.prmtop": _PRMTOP.replace(
            "%FLAG NONBONDED_PARM_INDEX\n%FORMAT(10I8)\n       1",
            "%FLAG NONBONDED_PARM_INDEX\n%FORMAT(10I8)\n       0",
        ),
        "residue-pointer.prmtop": _PRMTOP.replace(
            "%FLAG RESIDUE_POINTER\n%FORMAT(10I8)\n       1       4",
            "%FLAG RESIDUE_POINTER\n%FORMAT(10I8)\n       1       1",
        ),
        "bond-encoding.prmtop": _PRMTOP.replace(
            "%FLAG BONDS_INC_HYDROGEN\n%FORMAT(10I8)\n       0       3       1",
            "%FLAG BONDS_INC_HYDROGEN\n%FORMAT(10I8)\n       1       3       1",
        ),
        "bond-range.prmtop": _PRMTOP.replace(
            "%FLAG BONDS_INC_HYDROGEN\n%FORMAT(10I8)\n       0       3       1",
            "%FLAG BONDS_INC_HYDROGEN\n%FORMAT(10I8)\n       0      12       1",
        ),
        "bond-param.prmtop": _PRMTOP.replace(
            "%FLAG BONDS_INC_HYDROGEN\n%FORMAT(10I8)\n       0       3       1",
            "%FLAG BONDS_INC_HYDROGEN\n%FORMAT(10I8)\n       0       3       9",
        ),
        "bond-duplicate.prmtop": _PRMTOP.replace(
            "%FLAG BONDS_WITHOUT_HYDROGEN\n%FORMAT(10I8)\n       3       6       2       6       9       1",
            "%FLAG BONDS_WITHOUT_HYDROGEN\n%FORMAT(10I8)\n       3       6       2       6       3       1",
        ),
        "excluded-total.prmtop": _PRMTOP.replace(
            "%FLAG NUMBER_EXCLUDED_ATOMS\n%FORMAT(10I8)\n       1       0       0       0",
            "%FLAG NUMBER_EXCLUDED_ATOMS\n%FORMAT(10I8)\n       1       1       0       0",
        ),
        "excluded-self.prmtop": _PRMTOP.replace(
            "%FLAG EXCLUDED_ATOMS_LIST\n%FORMAT(10I8)\n       4",
            "%FLAG EXCLUDED_ATOMS_LIST\n%FORMAT(10I8)\n       1",
        ),
        "trailing-garbage.prmtop": _PRMTOP + "尾巴\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.prmtop")
    (folder / "3.parm7").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_prmtop_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.prmtop")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.prmtop")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_prmtop_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.prmtop")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PRMTOP .prmtop/.parm7" in usage_text("0.0.0")

    bad = tmp_path / "bad.parm7"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PRMTOP 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PRMTOP" in decision.stderr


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


def test_text_dialog_prmtop_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.prmtop")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.PARM7")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "PRMTOP 拓扑 demo"
