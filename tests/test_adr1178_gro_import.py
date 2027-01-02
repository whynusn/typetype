"""GRO .gro 导入（ADR-1178）。

盘点：结构族已认至
CIF，唯 GROMACS 定
列结构形 .gro 全路不
认。严格对账单元：
标题/计数/定列原子
行/盒子行多帧连排，
计数与原子行数相等、
原子号逐行递增（十
万回绕）、坐标/速度
定列小数有限、速度
全有或全无、盒子 3
或 9 个数且对角为
正、标题 t= 时间数
值合法；抽成单个纯
文本 .txt 进同一缓
存与文本预览队列，
不做结构计算；顶层
拖放/粘贴/命令行/转
发、文本对话框、文
件夹内成员都认；压
缩包内成员不递归。
测试数据手写同形结
构（含 GBK）。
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


def _atom(resid, resname, atomname, atomnr, xyz, vel=None):
    line = (
        f"{resid:5d}{resname:<5s}{atomname:>5s}{atomnr:5d}"
        f"{xyz[0]:8.3f}{xyz[1]:8.3f}{xyz[2]:8.3f}"
    )
    if vel is not None:
        line += f"{vel[0]:8.4f}{vel[1]:8.4f}{vel[2]:8.4f}"
    return line


_GRO = (
    "演示水 t= 0.00000\n"
    "    4\n"
    + _atom(1, "SOL", "OW", 1, (0.123, 1.234, 2.345), (0.0100, -0.0200, 0.0300))
    + "\n"
    + _atom(1, "SOL", "HW1", 2, (0.223, 1.334, 2.445), (0.0400, 0.0500, -0.0600))
    + "\n"
    + _atom(1, "SOL", "HW2", 3, (0.023, 1.134, 2.245), (-0.0700, 0.0800, 0.0900))
    + "\n"
    + _atom(2, "NA", "NA", 4, (3.000, 3.000, 3.000), (0.0000, 0.0000, 0.0000))
    + "\n"
    "   4.00000   4.00000   4.00000\n"
)
_EXPECTED = [
    "GRO 结构 demo",
    "帧 1：4 个原子",
    "标题 演示水 t= 0.00000",
    "残基 1 SOL：3 个原子",
    "原子 OW 0.123 1.234 2.345 速度 0.0100 -0.0200 0.0300",
    "原子 HW1 0.223 1.334 2.445 速度 0.0400 0.0500 -0.0600",
    "原子 HW2 0.023 1.134 2.245 速度 -0.0700 0.0800 0.0900",
    "残基 2 NA：1 个原子",
    "原子 NA 3.000 3.000 3.000 速度 0.0000 0.0000 0.0000",
    "盒子 4.00000 4.00000 4.00000",
]
_SECOND = (
    "\n"
    "    1\n" + _atom(7, "ALA", "CA", 1, (-0.500, 0.500, 1.500)) + "\n"
    "   3.0   3.0   3.0   0.1   0.0   0.0   0.2   0.0   0.0\n"
)


def _write_doc(path, document=_GRO):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_gro(tmp_path):
    path = _write_doc(tmp_path / "demo.GRO")
    assert _lines(path) == _EXPECTED


def test_multi_frame_no_velocity_triclinic_box(tmp_path):
    path = _write_doc(tmp_path / "multi.gro", _GRO + _SECOND)
    lines = _lines(path)
    assert "帧 2：1 个原子" in lines
    assert "残基 7 ALA：1 个原子" in lines
    assert "原子 CA -0.500 0.500 1.500" in lines
    assert lines[-1] == "盒子 3.0 3.0 3.0 0.1 0.0 0.0 0.2 0.0 0.0"


def test_gbk_encoded_gro(tmp_path):
    path = tmp_path / "demo.gro"
    path.write_bytes(_GRO.encode("gbk"))
    assert "标题 演示水 t= 0.00000" in _lines(path)


def test_cif_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "demo.gro", "data_demo\n_entry.id demo\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.gro": "",
        "title-only.gro": "演示水\n",
        "count-zero.gro": _GRO.replace("    4\n", "    0\n"),
        "count-word.gro": _GRO.replace("    4\n", "four\n"),
        "count-short.gro": _GRO.replace("    4\n", "    5\n"),
        "count-long.gro": _GRO.replace("    4\n", "    3\n"),
        "time-word.gro": _GRO.replace("t= 0.00000", "t= soon"),
        "atomnr-sequence.gro": _GRO.replace("HW1    2", "HW1    9"),
        "resid-word.gro": _GRO.replace("    1SOL", "    xSOL"),
        "resname-blank.gro": _GRO.replace("1SOL  ", "1     "),
        "atomname-space.gro": _GRO.replace("   OW", "  O W"),
        "coord-integer.gro": _GRO.replace("   0.123", "       0"),
        "coord-nan.gro": _GRO.replace("   0.123", "     nan"),
        "velocity-mixed.gro": _GRO.replace(
            "  0.0400  0.0500 -0.0600", "                        "
        ),
        "velocity-short.gro": _GRO.replace(
            "  0.0100 -0.0200  0.0300", "  0.0100 -0.0200"
        ),
        "tail-garbage.gro": _GRO.replace(
            "  0.0100 -0.0200  0.0300\n", "  0.0100 -0.0200  0.0300 x\n"
        ),
        "box-two.gro": _GRO.replace(
            "   4.00000   4.00000   4.00000", "   4.00000   4.00000"
        ),
        "box-four.gro": _GRO.replace(
            "   4.00000   4.00000   4.00000", "   4.0   4.0   4.0   0.0"
        ),
        "box-zero.gro": _GRO.replace(
            "   4.00000   4.00000   4.00000", "   0.00000   4.00000   4.00000"
        ),
        "box-negative.gro": _GRO.replace(
            "   4.00000   4.00000   4.00000", "  -4.00000   4.00000   4.00000"
        ),
        "box-missing.gro": _GRO.replace("   4.00000   4.00000   4.00000\n", ""),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gro")
    (folder / "3.gro").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gro_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.gro")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.gro")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gro_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.gro")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GRO .gro" in usage_text("0.0.0")

    bad = tmp_path / "bad.gro"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GRO 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GRO" in decision.stderr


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


def test_text_dialog_gro_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.gro")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.GRO")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "GRO 结构 demo"
