"""XYZ .xyz 导入（ADR-1174）。

盘点：结构族已认至
PDB，唯分子坐标 .xyz
全路不认。严格对账单
元：帧头计数与原子行
数相等、元素符号大小
写与元素表对账、坐标
有限浮点、扩展形
Properties 首列与
pos 列声明、原子行列
数与声明相等逐列按型
校验、Lattice 九数
行列式非零、pbc 三
值、energy 浮点、注
释含等号整行
key=value 解析键不
重名；抽成单个纯文本
.txt 进同一缓存与文
本预览队列，不做结构
计算；顶层拖放/粘贴/
命令行/转发、文本对
话框、文件夹内成员都
认；压缩包内成员不递
归。测试数据手写同形
坐标（含 GBK）。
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
    "3\n"
    'Lattice="10.0 0.0 0.0 0.0 11.0 0.0 0.0 0.0 12.0" '
    "Properties=species:S:1:pos:R:3:forces:R:3:charge:R:1:fixed:L:1 "
    'pbc="T T F" energy=-76.25\n'
    "O 0.000 0.000 0.117 0.010 -0.020 0.030 -0.66 F\n"
    "H 0.757 0.000 -0.469 -0.005 0.010 -0.015 0.33 T\n"
    "H -0.757 0.000 -0.469 -0.005 -0.010 -0.015 0.33 F\n"
    "2\n"
    "氢分子演示\n"
    "H 0.000 0.000 0.000\n"
    "H 0.000 0.000 0.740\n"
)
_EXPECTED = [
    "XYZ 坐标 demo",
    "帧 1：3 个原子",
    'Lattice="10.0 0.0 0.0 0.0 11.0 0.0 0.0 0.0 12.0" '
    "Properties=species:S:1:pos:R:3:forces:R:3:charge:R:1:fixed:L:1 "
    'pbc="T T F" energy=-76.25',
    "O 0.000 0.000 0.117 0.010 -0.020 0.030 -0.66 F",
    "H 0.757 0.000 -0.469 -0.005 0.010 -0.015 0.33 T",
    "H -0.757 0.000 -0.469 -0.005 -0.010 -0.015 0.33 F",
    "帧 2：2 个原子",
    "氢分子演示",
    "H 0.000 0.000 0.000",
    "H 0.000 0.000 0.740",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_xyz(tmp_path):
    path = _write_doc(tmp_path / "demo.XYZ")
    assert _lines(path) == _EXPECTED


def test_minimal_and_empty_comment_xyz(tmp_path):
    path = _write_doc(tmp_path / "mini.xyz", "1\n\nCl 1.0 2.0 3.0\n")
    assert _lines(path)[1:] == ["帧 1：1 个原子", "Cl 1.0 2.0 3.0"]
    path = _write_doc(tmp_path / "sci.xyz", "1\nnote\nFe 1.0e1 -2.5D-1 .5\n")
    assert _lines(path)[-1] == "Fe 1.0e1 -2.5D-1 .5"


def test_gbk_encoded_xyz(tmp_path):
    path = tmp_path / "demo.xyz"
    path.write_bytes(_DOCUMENT.encode("gbk"))
    assert "氢分子演示" in _lines(path)


def test_pdb_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "demo.xyz",
        "ATOM      1  N   MET A   1      11.104  13.207   2.100\nEND\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = _DOCUMENT
    cases = {
        "empty.xyz": "",
        "zero-count.xyz": "0\n\n",
        "leading-zero.xyz": good.replace("3\n", "03\n", 1),
        "count-mismatch.xyz": good.replace("3\n", "4\n", 1),
        "truncated.xyz": good.rsplit("H 0.000 0.000 0.740\n", 1)[0],
        "blank-line.xyz": good + "\n",
        "element-case.xyz": good.replace("O 0.000", "o 0.000", 1),
        "element-unknown.xyz": good.replace("O 0.000", "Qq 0.000", 1),
        "coord-nan.xyz": good.replace("0.117", "nan", 1),
        "coord-inf.xyz": good.replace("0.117", "1e999", 1),
        "extra-column.xyz": good.replace("H 0.000 0.000 0.740", "H 0 0 0.74 9"),
        "lattice-count.xyz": good.replace("0.0 12.0", "12.0", 1),
        "lattice-singular.xyz": good.replace(
            "10.0 0.0 0.0 0.0 11.0", "10.0 0.0 0.0 0.0 0.0", 1
        ),
        "pbc-bad.xyz": good.replace('pbc="T T F"', 'pbc="T T"', 1),
        "energy-bad.xyz": good.replace("energy=-76.25", "energy=low", 1),
        "dup-key.xyz": good.replace("energy=", "pbc=", 1),
        "kv-unquoted-space.xyz": good.replace(
            'Lattice="10.0 0.0 0.0 0.0 11.0 0.0 0.0 0.0 12.0"',
            "Lattice=10.0 0.0",
            1,
        ),
        "properties-species.xyz": good.replace("species:S:1", "atom:S:1", 1),
        "properties-pos.xyz": good.replace("pos:R:3", "pos:R:2", 1),
        "properties-type.xyz": good.replace("forces:R:3", "forces:Q:3", 1),
        "logical-bad.xyz": good.replace("-0.66 F", "-0.66 X", 1),
        "comment-tab.xyz": good.replace("氢分子演示", "氢\t分子"),
        "free-text-eq.xyz": good.replace("氢分子演示", "能量 = 低"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xyz")
    (folder / "3.xyz").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xyz_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.xyz")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.xyz")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xyz_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.xyz")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "XYZ .xyz" in usage_text("0.0.0")

    bad = tmp_path / "bad.xyz"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XYZ 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XYZ" in decision.stderr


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


def test_text_dialog_xyz_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.xyz")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.XYZ")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "XYZ 坐标 demo"
