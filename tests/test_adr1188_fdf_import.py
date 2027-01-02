"""FDF .fdf 导入（ADR-1188）。

盘点：结构族已认至
PARAM，唯 SIESTA 输
入形全路不认。严格对
账单元：白名单标量关
键字、%block 块、原
子数/物种数与块行数
对账；抽成单个纯文本
.txt 进同一缓存与文
本预览队列，不做计
算；顶层四路/文本对
话框/文件夹内成员都
认，压缩包内成员不递
归。测试数据手写同形
输入。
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


_FDF = """# 硅演示
SystemName 硅金刚石
SystemLabel si
NumberOfAtoms 2
NumberOfSpecies 1
LatticeConstant 5.43 Ang
MeshCutoff 200 Ry
XC.functional GGA
XC.authors PBE
PAO.BasisSize DZP
SpinPolarized .false.
MaxSCFIterations 100
DM.MixingWeight 0.1
%block ChemicalSpeciesLabel
1 14 Si
%endblock ChemicalSpeciesLabel
AtomicCoordinatesFormat Fractional
%block AtomicCoordinatesAndAtomicSpecies
0.0 0.0 0.0 1
0.25 0.25 0.25 1
%endblock AtomicCoordinatesAndAtomicSpecies
"""

_EXPECTED = [
    "FDF 输入 demo",
    "注释 硅演示",
    "系统名 硅金刚石",
    "系统标签 si",
    "原子数 2",
    "物种数 1",
    "晶格常数 5.43 Ang",
    "网格截断 200 Ry",
    "交换关联泛函 GGA",
    "交换关联作者 PBE",
    "基组大小 DZP",
    "自旋极化 否",
    "最大 SCF 步数 100",
    "密度混合权重 0.1",
    "物种 1 原子序数 14 标签 Si",
    "坐标格式 Fractional",
    "原子 1 物种 1 坐标 0.0 0.0 0.0",
    "原子 2 物种 1 坐标 0.25 0.25 0.25",
]


def _write_doc(path, document=_FDF):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_fdf(tmp_path):
    path = _write_doc(tmp_path / "demo.FDF")
    assert _lines(path) == _EXPECTED


def test_lattice_kgrid_and_md(tmp_path):
    document = _FDF.replace(
        "AtomicCoordinatesFormat Fractional\n",
        "MD.TypeOfRun CG\n"
        "MD.NumCGsteps 50\n"
        "MD.MaxForceTol 0.04 eV/Ang\n"
        "ElectronicTemperature 300 K\n"
        "SolutionMethod diagon\n"
        "WriteForces .true. # 写力\n"
        "%block LatticeVectors\n"
        "1.0 0.0 0.0\n"
        "0.0 1.0 0.0\n"
        "0.0 0.0 1.0\n"
        "%endblock LatticeVectors\n"
        "%block KgridMonkhorstPack\n"
        "4 0 0 0\n"
        "0 4 0 0\n"
        "0 0 4 0\n"
        "%endblock KgridMonkhorstPack\n",
    )
    path = _write_doc(tmp_path / "geom.fdf", document)
    lines = _lines(path)
    assert "分子动力学类型 CG" in lines
    assert "最大力容差 0.04 eV/Ang" in lines
    assert "电子温度 300 K" in lines
    assert "写出力 是" in lines
    assert "晶格矢量 2 0.0 1.0 0.0" in lines
    assert "K 网格 3 0 0 4 0" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.fdf": "",
        "comment-only.fdf": "# 只有注释\n",
        "no-atoms.fdf": _FDF.replace("NumberOfAtoms 2\n", ""),
        "no-species.fdf": _FDF.replace("NumberOfSpecies 1\n", ""),
        "atom-count.fdf": _FDF.replace("NumberOfAtoms 2", "NumberOfAtoms 3"),
        "species-count.fdf": _FDF.replace("NumberOfSpecies 1", "NumberOfSpecies 2"),
        "no-coord-block.fdf": _FDF.split("AtomicCoordinatesFormat")[0],
        "species-ref.fdf": _FDF.replace("0.25 0.25 0.25 1", "0.25 0.25 0.25 2"),
        "species-id.fdf": _FDF.replace("1 14 Si", "2 14 Si"),
        "atomic-range.fdf": _FDF.replace("1 14 Si", "1 200 Si"),
        "species-label.fdf": _FDF.replace("1 14 Si", "1 14 9Si"),
        "coord-width.fdf": _FDF.replace("0.0 0.0 0.0 1", "0.0 0.0 1"),
        "bad-xc.fdf": _FDF.replace("GGA", "XYZ"),
        "bad-basis.fdf": _FDF.replace("DZP", "HUGE"),
        "duplicate.fdf": _FDF + "MeshCutoff 300 Ry\n",
        "unknown.fdf": _FDF + "MagicLevel 9\n",
        "cutoff-negative.fdf": _FDF.replace("200 Ry", "-200 Ry"),
        "cutoff-unit.fdf": _FDF.replace("200 Ry", "200 furlong"),
        "weight-range.fdf": _FDF.replace("0.1", "1.5"),
        "bool-value.fdf": _FDF.replace(".false.", "maybe"),
        "nan-field.fdf": _FDF.replace("5.43", "nan"),
        "unclosed.fdf": _FDF.replace(
            "%endblock AtomicCoordinatesAndAtomicSpecies\n", ""
        ),
        "mismatch.fdf": _FDF.replace(
            "%endblock ChemicalSpeciesLabel", "%endblock LatticeVectors"
        ),
        "unknown-block.fdf": _FDF + "%block Magic\n1\n%endblock Magic\n",
        "lattice-rows.fdf": _FDF
        + "%block LatticeVectors\n1 0 0\n0 1 0\n%endblock LatticeVectors\n",
        "trailing-garbage.fdf": _FDF + "尾巴\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.fdf")
    (folder / "3.fdf").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_fdf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.fdf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.fdf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_fdf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.fdf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FDF .fdf" in usage_text("0.0.0")

    bad = tmp_path / "bad.fdf"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FDF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FDF" in decision.stderr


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


def test_text_dialog_fdf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.fdf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.param *.fdf *.txt.gz" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.FDF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "FDF 输入 demo"
