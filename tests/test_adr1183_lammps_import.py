"""LAMMPS .lammpstrj/.dump 导入（ADR-1183）。

盘点：结构族已认至
INPCRD，唯 LAMMPS
文本轨迹形全路不认。
严格对账单元：多帧
ITEM 节、盒界与倾斜、
ATOMS 列名须含 id
与坐标列、原子行数
对账、id 帧内唯一、
数值有限、步数非递
减；抽成单个纯文本
.txt 进同一缓存与文
本预览队列，不做动
力学计算；顶层四路/
文本对话框/文件夹内
成员都认，压缩包内
成员不递归。测试数
据手写同形轨迹（含
GBK 列外文字无，帧
结构本身为 ASCII，
GBK 用例走元素列外
的坏形不冒充）。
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


_FRAME1 = """ITEM: TIMESTEP
0
ITEM: NUMBER OF ATOMS
3
ITEM: BOX BOUNDS pp pp pp
0 30
0 31
0 32
ITEM: ATOMS id type element x y z q
1 1 O 1.0 2.0 3.0 -0.5
2 2 H -1.5 0.25 4.75 0.25
3 2 H 10.0 20.0 30.0 0.25
"""

_FRAME2 = """ITEM: TIMESTEP
100
ITEM: NUMBER OF ATOMS
2
ITEM: BOX BOUNDS xy xz yz pp pp pp
0 30 1.5
0 31 0.0
0 32 -0.5
ITEM: ATOMS id type xs ys zs vx vy vz
1 1 0.1 0.2 0.3 0.01 0.0 0.0
2 2 0.4 0.5 0.6 0.0 0.02 0.0
"""

_LAMMPS = _FRAME1 + _FRAME2

_EXPECTED = [
    "LAMMPS 轨迹 demo",
    "帧 1 步数 0 原子 3 个",
    "盒子 边界 pp pp pp x 0 30 y 0 31 z 0 32",
    "原子 1 类型 1 元素 O 坐标 1.0 2.0 3.0 q=-0.5",
    "原子 2 类型 2 元素 H 坐标 -1.5 0.25 4.75 q=0.25",
    "原子 3 类型 2 元素 H 坐标 10.0 20.0 30.0 q=0.25",
    "帧 2 步数 100 原子 2 个",
    "盒子 边界 pp pp pp x 0 30 y 0 31 z 0 32 倾斜 xy=1.5 xz=0.0 yz=-0.5",
    "原子 1 类型 1 缩放坐标 0.1 0.2 0.3 vx=0.01 vy=0.0 vz=0.0",
    "原子 2 类型 2 缩放坐标 0.4 0.5 0.6 vx=0.0 vy=0.02 vz=0.0",
]


def _write_doc(path, document=_LAMMPS):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_lammps(tmp_path):
    path = _write_doc(tmp_path / "demo.LAMMPSTRJ")
    assert _lines(path) == _EXPECTED


def test_dump_single_frame_unwrapped(tmp_path):
    document = _FRAME1.replace("x y z q", "xu yu zu").replace(
        "1 1 O 1.0 2.0 3.0 -0.5", "1 1 O 1.0 2.0 3.0"
    )
    document = document.replace("2 2 H -1.5 0.25 4.75 0.25", "2 2 H -1.5 0.25 4.75")
    document = document.replace("3 2 H 10.0 20.0 30.0 0.25", "3 2 H 10.0 20.0 30.0")
    path = _write_doc(tmp_path / "demo.dump", document)
    lines = _lines(path)
    assert lines[0] == "LAMMPS 轨迹 demo"
    assert lines[3] == "原子 1 类型 1 元素 O 未包裹坐标 1.0 2.0 3.0"
    assert len(lines) == 6


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.lammpstrj": "",
        "head-only.lammpstrj": "ITEM: TIMESTEP\n0\n",
        "step-negative.lammpstrj": _LAMMPS.replace("\n0\n", "\n-1\n", 1),
        "step-backwards.lammpstrj": _LAMMPS.replace("\n100\n", "\n-0\n").replace(
            "ITEM: TIMESTEP\n0\nITEM: NUMBER OF ATOMS\n3",
            "ITEM: TIMESTEP\n50\nITEM: NUMBER OF ATOMS\n3",
        ),
        "natom-zero.lammpstrj": _FRAME1.replace("\n3\n", "\n0\n"),
        "natom-mismatch.lammpstrj": _FRAME1.replace("\n3\n", "\n4\n"),
        "box-inverted.lammpstrj": _FRAME1.replace("0 30\n", "30 0\n"),
        "box-width.lammpstrj": _FRAME1.replace("0 30\n", "0 30 1\n"),
        "boundary-bad.lammpstrj": _FRAME1.replace("pp pp pp", "pp pp xx"),
        "tilt-width.lammpstrj": _FRAME2.replace("0 30 1.5\n", "0 30\n"),
        "no-id.lammpstrj": _FRAME1.replace("id type", "type type"),
        "no-coords.lammpstrj": _FRAME1.replace("x y z q", "vx vy vz q"),
        "dup-column.lammpstrj": _FRAME1.replace("x y z q", "x y z x"),
        "dup-id.lammpstrj": _FRAME1.replace("2 2 H", "1 2 H"),
        "row-width.lammpstrj": _FRAME1.replace(
            "1 1 O 1.0 2.0 3.0 -0.5", "1 1 O 1.0 2.0"
        ),
        "nan-field.lammpstrj": _FRAME1.replace("1.0 2.0 3.0", "nan 2.0 3.0"),
        "type-zero.lammpstrj": _FRAME1.replace("1 1 O", "1 0 O"),
        "element-bad.lammpstrj": _FRAME1.replace("1 1 O", "1 1 O2"),
        "blank-interior.lammpstrj": _FRAME1.replace("ITEM: ATOMS", "\nITEM: ATOMS"),
        "trailing-garbage.lammpstrj": _LAMMPS + "尾巴\n",
        "atoms-head.lammpstrj": _FRAME1.replace("ITEM: ATOMS", "ITEM: ATOM"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lammpstrj")
    (folder / "3.dump").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lammps_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.lammpstrj")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.lammpstrj")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lammps_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.lammpstrj")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "LAMMPS .lammpstrj/.dump" in usage_text("0.0.0")

    bad = tmp_path / "bad.dump"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "LAMMPS 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个LAMMPS" in decision.stderr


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


def test_text_dialog_lammps_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.lammpstrj")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.DUMP", _FRAME1)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "LAMMPS 轨迹 demo"
