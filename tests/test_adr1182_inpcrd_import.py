"""INPCRD .inpcrd/.rst7 导入（ADR-1182）。

盘点：结构族已认至
TOP，唯 Amber 坐标
重启形 .inpcrd/.rst7
全路不认（与 PRMTOP
拓扑配对的坐标形）。
严格对账单元：标题
行、原子数[时间]行、
6F12.7 定列坐标节、
可选速度节与盒子行
各节行数与原子数对
账、数值有限、盒子
边长为正角度在
(0,180)；抽成单个纯
文本 .txt 进同一缓
存与文本预览队列，
不做动力学计算；顶
层拖放/粘贴/命令行/
转发、文本对话框、
文件夹内成员都认；
压缩包内成员不递
归。测试数据手写同
形坐标（含 GBK）。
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


def _row(*values):
    return "".join(f"{value:12.7f}" for value in values)


_COORDS = [_row(1.0, 2.0, 3.0, -1.5, 0.25, 4.75), _row(10.0, 20.0, 30.0)]
_VELOCITIES = [_row(0.1, 0.0, 0.0, 0.0, 0.2, 0.0), _row(0.0, 0.0, 0.3)]
_BOX = _row(30.0, 31.0, 32.0, 90.0, 90.0, 90.0)

_INPCRD = "\n".join(["演示体系", "  3  100.0", *_COORDS, *_VELOCITIES, _BOX]) + "\n"

_EXPECTED = [
    "INPCRD 坐标 demo",
    "标题 演示体系",
    "原子 3 个",
    "时间 100.0",
    "原子 1 坐标 1.0000000 2.0000000 3.0000000 速度 0.1000000 0.0000000 0.0000000",
    "原子 2 坐标 -1.5000000 0.2500000 4.7500000 速度 0.0000000 0.2000000 0.0000000",
    "原子 3 坐标 10.0000000 20.0000000 30.0000000 速度 0.0000000 0.0000000 0.3000000",
    "盒子 边 30.0000000 31.0000000 32.0000000 角度 90.0000000 90.0000000 90.0000000",
]

_COORDS_ONLY = "\n".join(["", "  3", *_COORDS]) + "\n"

_BOX_ONLY = "\n".join(["演示体系", "  3", *_COORDS, _row(30.0, 31.0, 32.0)]) + "\n"


def _write_doc(path, document=_INPCRD):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_inpcrd(tmp_path):
    path = _write_doc(tmp_path / "demo.INPCRD")
    assert _lines(path) == _EXPECTED


def test_rst7_coords_only_and_box_only(tmp_path):
    path = _write_doc(tmp_path / "demo.rst7", _COORDS_ONLY)
    lines = _lines(path)
    assert lines[0] == "INPCRD 坐标 demo"
    assert lines[1] == "原子 3 个"
    assert lines[2] == "原子 1 坐标 1.0000000 2.0000000 3.0000000"
    assert len(lines) == 5
    path = _write_doc(tmp_path / "box.rst7", _BOX_ONLY)
    lines = _lines(path)
    assert lines[-1] == "盒子 边 30.0000000 31.0000000 32.0000000"


def test_gbk_encoded_inpcrd(tmp_path):
    path = tmp_path / "demo.inpcrd"
    path.write_bytes(_INPCRD.encode("gbk"))
    assert "标题 演示体系" in _lines(path)


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.inpcrd": "",
        "title-only.inpcrd": "演示体系\n",
        "natom-zero.inpcrd": _INPCRD.replace("  3  100.0", "  0  100.0"),
        "natom-mismatch.inpcrd": _INPCRD.replace("  3  100.0", "  4  100.0"),
        "natom-word.inpcrd": _INPCRD.replace("  3  100.0", "three 100.0"),
        "head-extra.inpcrd": _INPCRD.replace("  3  100.0", "  3  100.0 5"),
        "time-negative.inpcrd": _INPCRD.replace("100.0", "-100.0"),
        "coords-short.inpcrd": "\n".join(["演示体系", "  3", _COORDS[0]]) + "\n",
        "velocity-short.inpcrd": "\n".join(
            ["演示体系", "  3", *_COORDS, _VELOCITIES[0]]
        )
        + "\n",
        "trailing-row.inpcrd": _INPCRD + _row(1.0, 2.0, 3.0) + "\n",
        "blank-interior.inpcrd": _INPCRD.replace(_COORDS[1], "\n" + _COORDS[1]),
        "nan-field.inpcrd": _INPCRD.replace("   1.0000000", "         nan"),
        "inf-field.inpcrd": _INPCRD.replace("   1.0000000", "         inf"),
        "box-negative.inpcrd": _INPCRD.replace(_BOX, _row(-30.0, 31.0, 32.0)),
        "box-angle.inpcrd": _INPCRD.replace(
            _BOX, _row(30.0, 31.0, 32.0, 180.0, 90.0, 90.0)
        ),
        "box-fields.inpcrd": _INPCRD.replace(_BOX, _row(30.0, 31.0, 32.0, 90.0)),
        "whitespace-fields.inpcrd": "演示体系\n  1\n1.0 2.0 3.0\n",
        "row-too-wide.inpcrd": _INPCRD.replace(
            _COORDS[0], _row(1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0)
        ),
        "trailing-garbage.inpcrd": _INPCRD + "尾巴\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.inpcrd")
    (folder / "3.rst7").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_inpcrd_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.inpcrd")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.inpcrd")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_inpcrd_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.inpcrd")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "INPCRD .inpcrd/.rst7" in usage_text("0.0.0")

    bad = tmp_path / "bad.rst7"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "INPCRD 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个INPCRD" in decision.stderr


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


def test_text_dialog_inpcrd_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.inpcrd")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.RST7", _COORDS_ONLY)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "INPCRD 坐标 demo"
