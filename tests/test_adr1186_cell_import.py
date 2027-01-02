"""CELL .cell 导入（ADR-1186）。

盘点：结构族已认至
XSF，唯 CASTEP 晶胞
形全路不认。严格对
账单元：块配对、必
填块二选一、晶格行
列式/长度角度、坐
标物种、物种质量/
赝势归属、k 点权重、
标量关键字白名单；抽
成单个纯文本 .txt 进
同一缓存与文本预览
队列，不做结构计算；
顶层四路/文本对话框/
文件夹内成员都认，压
缩包内成员不递归。测
试数据手写同形结构。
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


_CELL = """# 硅演示
%block lattice_cart
ang
5.43 0.0 0.0
0.0 5.43 0.0
0.0 0.0 5.43
%endblock lattice_cart
%block positions_frac
Si 0.0 0.0 0.0
Si1 0.25 0.25 0.25 ! 第二个硅
%endblock positions_frac
kpoints_mp_grid 4 4 4
"""

_EXPECTED = [
    "CELL 结构 demo",
    "注释 硅演示",
    "晶格单位 ang",
    "晶格 a 5.43 0.0 0.0",
    "晶格 b 0.0 5.43 0.0",
    "晶格 c 0.0 0.0 5.43",
    "分数坐标",
    "原子数 2",
    "原子 1 Si 0.0 0.0 0.0",
    "原子 2 Si1 0.25 0.25 0.25",
    "k 点网格 4 4 4",
]


def _write_doc(path, document=_CELL):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_cell(tmp_path):
    path = _write_doc(tmp_path / "demo.CELL")
    assert _lines(path) == _EXPECTED


def test_abc_abs_species_and_kpoints(tmp_path):
    document = """% BLOCK Lattice ABC
10.0 10.0 10.0
90.0 90.0 90.0
%endblock
%block positions_abs
O 0.0 0.0 0.0
H 0.757 0.586 0.0
H -0.757 0.586 0.0
%endblock positions_abs
%block species_mass
amu
O 15.999
H 1.008
%endblock species_mass
%block species_pot
O O_00.usp
H H_00.usp
%endblock species_pot
%block kpoints_list
0.0 0.0 0.0 1.0
0.5 0.0 0.0 2.0
%endblock kpoints_list
symmetry_generate
fix_all_cell : false
kpoints_mp_spacing = 0.05
"""
    path = _write_doc(tmp_path / "water.cell", document)
    lines = _lines(path)
    assert "晶格长度 10.0 10.0 10.0" in lines
    assert "晶格角度 90.0 90.0 90.0" in lines
    assert "直角坐标" in lines
    assert "原子数 3" in lines
    assert "质量单位 amu" in lines
    assert "物种质量 O 15.999" in lines
    assert "物种赝势 H H_00.usp" in lines
    assert "k 点数 2" in lines
    assert "k 点 2 0.5 0.0 0.0 权重 2.0" in lines
    assert lines[-3:] == ["对称生成 是", "固定晶胞 否", "k 点间距 0.05"]


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.cell": "",
        "comment-only.cell": "# 只有注释\n",
        "no-lattice.cell": _CELL.replace(
            "%block lattice_cart\nang\n5.43 0.0 0.0\n0.0 5.43 0.0\n"
            "0.0 0.0 5.43\n%endblock lattice_cart\n",
            "",
        ),
        "no-positions.cell": _CELL.replace(
            "%block positions_frac\nSi 0.0 0.0 0.0\n"
            "Si1 0.25 0.25 0.25 ! 第二个硅\n%endblock positions_frac\n",
            "",
        ),
        "both-lattices.cell": _CELL
        + "%block lattice_abc\n5.0 5.0 5.0\n90 90 90\n%endblock lattice_abc\n",
        "both-positions.cell": _CELL
        + "%block positions_abs\nSi 0 0 0\n%endblock positions_abs\n",
        "duplicate-block.cell": _CELL
        + "%block lattice_cart\n1 0 0\n0 1 0\n0 0 1\n%endblock lattice_cart\n",
        "unknown-block.cell": _CELL + "%block external_pressure\n0 0 0\n%endblock\n",
        "mismatch-close.cell": _CELL.replace(
            "%endblock lattice_cart", "%endblock positions_frac"
        ),
        "unclosed.cell": _CELL.replace("%endblock positions_frac\n", ""),
        "stray-close.cell": "%endblock\n" + _CELL,
        "lattice-singular.cell": _CELL.replace("0.0 0.0 5.43", "0.0 0.0 0.0"),
        "lattice-unit.cell": _CELL.replace("\nang\n", "\nfurlong\n"),
        "lattice-width.cell": _CELL.replace("5.43 0.0 0.0", "5.43 0.0"),
        "abc-angle.cell": (
            "%block lattice_abc\n5 5 5\n90 90 180\n%endblock lattice_abc\n"
            "%block positions_frac\nSi 0 0 0\n%endblock positions_frac\n"
        ),
        "abc-length.cell": (
            "%block lattice_abc\n5 0 5\n90 90 90\n%endblock lattice_abc\n"
            "%block positions_frac\nSi 0 0 0\n%endblock positions_frac\n"
        ),
        "species-bad.cell": _CELL.replace("Si 0.0", "Xx 0.0"),
        "position-width.cell": _CELL.replace("Si 0.0 0.0 0.0", "Si 0.0 0.0"),
        "nan-field.cell": _CELL.replace("0.25 0.25 0.25", "nan 0.0 0.0"),
        "mass-outside.cell": _CELL
        + "%block species_mass\nFe 55.845\n%endblock species_mass\n",
        "mass-negative.cell": _CELL
        + "%block species_mass\nSi -1.0\n%endblock species_mass\n",
        "pot-duplicate.cell": _CELL
        + "%block species_pot\nSi a.usp\nSi b.usp\n%endblock species_pot\n",
        "kpoint-weight.cell": _CELL
        + "%block kpoints_list\n0 0 0 0.0\n%endblock kpoints_list\n",
        "unknown-scalar.cell": _CELL + "task : geometry_optimisation\n",
        "duplicate-scalar.cell": _CELL + "kpoints_mp_grid 2 2 2\n",
        "kgrid-zero.cell": _CELL.replace("4 4 4", "4 0 4"),
        "flag-value.cell": _CELL + "fix_all_ions maybe\n",
        "trailing-garbage.cell": _CELL + "尾巴\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.cell")
    (folder / "3.cell").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cell_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.cell")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.cell")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cell_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.cell")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CELL .cell" in usage_text("0.0.0")

    bad = tmp_path / "bad.cell"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CELL 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CELL" in decision.stderr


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


def test_text_dialog_cell_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.cell")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.xsf *.cell *.param *.fdf *.txt.gz" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.CELL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CELL 结构 demo"
