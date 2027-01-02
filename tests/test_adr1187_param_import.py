"""PARAM .param 导入（ADR-1187）。

盘点：结构族已认至
CELL，唯 CASTEP 计算
参数形全路不认。严格
对账单元：白名单关键
字、task 必填、枚举/
单位/范围；抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做计算；顶层四路/文
本对话框/文件夹内成
员都认，压缩包内成员
不递归。测试数据手写
同形参数。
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


_PARAM = """# 硅演示
comment : 硅单点计算
task : SinglePoint
xc_functional : PBE
cut_off_energy : 500 eV
elec_energy_tol : 1.0e-5 eV
max_scf_cycles : 100
spin_polarized : false
"""

_EXPECTED = [
    "PARAM 参数 demo",
    "注释 硅演示",
    "说明 硅单点计算",
    "任务 SinglePoint",
    "交换关联泛函 PBE",
    "截断能 500 eV",
    "电子能量容差 1.0e-5 eV",
    "最大 SCF 步数 100",
    "自旋极化 否",
]


def _write_doc(path, document=_PARAM):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_param(tmp_path):
    path = _write_doc(tmp_path / "demo.PARAM")
    assert _lines(path) == _EXPECTED


def test_geometry_md_and_split_names(tmp_path):
    document = """task = GeometryOptimisation
basis_precision fine
cut off energy 600 eV
geom_max_iter 50
geom_force_tol : 0.05 eV/ang
geom_stress_tol : 0.1 GPa
geom_disp_tol : 0.001 ang
charge : -1
spin : 0
iprint : 2
random_seed : 42
calculate_stress : true ! 算应力
"""
    path = _write_doc(tmp_path / "geom.param", document)
    lines = _lines(path)
    assert "任务 GeometryOptimisation" in lines
    assert "基组精度 fine" in lines
    assert "截断能 600 eV" in lines
    assert "几何力容差 0.05 eV/ang" in lines
    assert "几何应力容差 0.1 GPa" in lines
    assert "净电荷 -1" in lines
    assert "总自旋 0" in lines
    assert lines[-1] == "计算应力 是"

    md = """task : MolecularDynamics
md_num_iter : 1000
md_ensemble : NVT
md_temperature : 300 K
md_time_step : 1.0 fs
spectral_task : DOS
num_dump_cycles : 0
"""
    path = _write_doc(tmp_path / "md.param", md)
    lines = _lines(path)
    assert "分子动力学系综 NVT" in lines
    assert "分子动力学温度 300 K" in lines
    assert "谱学任务 DOS" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.param": "",
        "comment-only.param": "# 只有注释\n",
        "no-task.param": _PARAM.replace("task : SinglePoint\n", ""),
        "task-only.param": "task : SinglePoint\n",
        "bad-task.param": _PARAM.replace("SinglePoint", "Dance"),
        "bad-xc.param": _PARAM.replace("PBE", "XYZ"),
        "duplicate.param": _PARAM + "task : Phonon\n",
        "unknown.param": _PARAM + "magic_level : 9\n",
        "cutoff-negative.param": _PARAM.replace("500 eV", "-500 eV"),
        "cutoff-unit.param": _PARAM.replace("500 eV", "500 furlong"),
        "cutoff-width.param": _PARAM.replace("500 eV", "500 eV extra"),
        "scf-zero.param": _PARAM.replace("100", "0"),
        "scf-float.param": _PARAM.replace("100", "10.5"),
        "bool-value.param": _PARAM.replace("false", "maybe"),
        "nan-field.param": _PARAM.replace("1.0e-5", "nan"),
        "spin-negative.param": _PARAM + "spin : -1\n",
        "iprint-range.param": _PARAM + "iprint : 9\n",
        "force-unit.param": _PARAM + "geom_force_tol : 0.05 eV\n",
        "temp-unit.param": _PARAM + "md_temperature : 300 C\n",
        "comment-empty.param": _PARAM.replace("comment : 硅单点计算", "comment :"),
        "trailing-garbage.param": _PARAM + "尾巴\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.param")
    (folder / "3.param").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_param_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.param")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.param")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_param_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.param")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PARAM .param" in usage_text("0.0.0")

    bad = tmp_path / "bad.param"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PARAM 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PARAM" in decision.stderr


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


def test_text_dialog_param_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.param")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.cell *.param *.fdf *.txt.gz" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.PARAM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "PARAM 参数 demo"
