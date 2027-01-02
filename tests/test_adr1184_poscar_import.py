"""POSCAR .poscar/.contcar 导入（ADR-1184）。

盘点：结构族已认至
LAMMPS，唯 VASP
结构形全路不认。严
格对账单元：标题、
缩放、晶格行列式、
元素计数（VASP5/4
两形）、选择性动力
学标志、Direct/
Cartesian 坐标行数
对账、速度与预测校
正段；抽成单个纯文
本 .txt 进同一缓存
与文本预览队列，不
做结构计算；顶层四
路/文本对话框/文件
夹内成员都认，压缩
包内成员不递归。测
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


_POSCAR = """Si O rutile demo
1.0
4.6 0.0 0.0
0.0 4.6 0.0
0.0 0.0 3.0
Si O
1 2
Selective dynamics
Direct
0.0 0.0 0.0 T T F
0.3 0.3 0.0 T F F
0.7 0.7 0.5 F F F

0.01 0.0 0.0
0.0 0.02 0.0
0.0 0.0 0.03

0.1 0.2
0.3
"""

_EXPECTED = [
    "POSCAR 结构 demo",
    "标题 Si O rutile demo",
    "缩放 1.0",
    "晶格 a 4.6 0.0 0.0",
    "晶格 b 0.0 4.6 0.0",
    "晶格 c 0.0 0.0 3.0",
    "元素 Si 1 个",
    "元素 O 2 个",
    "坐标 直接坐标 选择性动力学",
    "原子 1 Si 直接坐标 0.0 0.0 0.0 选择性 T T F",
    "原子 2 O 直接坐标 0.3 0.3 0.0 选择性 T F F",
    "原子 3 O 直接坐标 0.7 0.7 0.5 选择性 F F F",
    "速度 1 0.01 0.0 0.0",
    "速度 2 0.0 0.02 0.0",
    "速度 3 0.0 0.0 0.03",
    "预测校正 0.1 0.2",
    "预测校正 0.3",
]


def _write_doc(path, document=_POSCAR):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_poscar(tmp_path):
    path = _write_doc(tmp_path / "demo.POSCAR")
    assert _lines(path) == _EXPECTED


def test_contcar_vasp4_cartesian_negative_scale(tmp_path):
    document = """\n-120.5
5.0 0.0 0.0
0.0 5.0 0.0
0.0 0.0 5.0
2
Cartesian
0.0 0.0 0.0
2.5 2.5 2.5
"""
    path = _write_doc(tmp_path / "demo.contcar", document)
    lines = _lines(path)
    assert lines[0] == "POSCAR 结构 demo"
    assert lines[1] == "缩放 -120.5 目标体积"
    assert "原子组 1 2 个" in lines
    assert lines[-1] == "原子 2 笛卡尔坐标 2.5 2.5 2.5"
    assert not any(line.startswith("标题") for line in lines)


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.poscar": "",
        "short.poscar": "标题\n1.0\n5 0 0\n",
        "scale-zero.poscar": _POSCAR.replace("\n1.0\n", "\n0\n"),
        "scale-width.poscar": _POSCAR.replace("\n1.0\n", "\n1.0 2.0\n"),
        "lattice-singular.poscar": _POSCAR.replace("0.0 0.0 3.0", "0.0 0.0 0.0"),
        "lattice-width.poscar": _POSCAR.replace("4.6 0.0 0.0", "4.6 0.0"),
        "element-bad.poscar": _POSCAR.replace("Si O\n1 2", "Si Xx\n1 2"),
        "count-width.poscar": _POSCAR.replace("Si O\n1 2", "Si O\n1"),
        "count-zero.poscar": _POSCAR.replace("Si O\n1 2", "Si O\n1 0"),
        "count-float.poscar": _POSCAR.replace("Si O\n1 2", "Si O\n1 2.0"),
        "mode-bad.poscar": _POSCAR.replace("Direct", "Fractional"),
        "position-short.poscar": _POSCAR.replace("0.7 0.7 0.5 F F F\n", ""),
        "position-width.poscar": _POSCAR.replace(
            "0.0 0.0 0.0 T T F", "0.0 0.0 0.0 T T"
        ),
        "flag-bad.poscar": _POSCAR.replace("T T F", "T T X"),
        "nan-field.poscar": _POSCAR.replace("0.3 0.3 0.0", "nan 0.3 0.0"),
        "velocity-short.poscar": _POSCAR.replace("0.0 0.0 0.03\n", ""),
        "trailing-garbage.poscar": _POSCAR + "尾巴\n",
        "blank-interior.poscar": _POSCAR.replace("Selective dynamics", "\nDirect"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.poscar")
    (folder / "3.contcar").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_poscar_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.poscar")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.poscar")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_poscar_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.poscar")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "POSCAR .poscar/.contcar" in usage_text("0.0.0")

    bad = tmp_path / "bad.contcar"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "POSCAR 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个POSCAR" in decision.stderr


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


def test_text_dialog_poscar_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.poscar")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.CONTCAR")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "POSCAR 结构 demo"
