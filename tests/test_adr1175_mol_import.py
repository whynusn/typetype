"""MOL/SDF .mol/.sdf 导入（ADR-1175）。

盘点：结构族已认至
XYZ，唯 MDL 结构
.mol/.sdf 全路不认。
严格对账单元：三行头
加计数行版本只认
V2000/V3000、V2000
原子/键计数与定列块
相等、元素符号大小写
与元素表对账、坐标有
限浮点、键端点与型对
账、M CHG/ISO/RAD
逐对对账、属性码已知
表、M END 收尾；
V3000 CTAB 计数与
ATOM/BOND 块相等编
号不重键引用存在；
SDF 记录 $$$$ 收尾、
数据项头加值加空行字
段不重名；抽成单个纯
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


_MOL = (
    "Water\n"
    "  demo\n"
    "\n"
    "  3  2  0  0  0  0  0  0  0  0999 V2000\n"
    "    0.0000    0.0000    0.1170 O   0  0  0\n"
    "    0.7570    0.0000   -0.4690 H   0  0  0\n"
    "   -0.7570    0.0000   -0.4690 H   0  0  0\n"
    "  1  2  1  0\n"
    "  1  3  1  0\n"
    "M  CHG  1   1  -1\n"
    "M  END\n"
)
_SDF = (
    _MOL
    + "> <名称>\n水\n\n> <编号>\n001\n第二行\n\n$$$$\n"
    + _MOL.replace("Water", "氢氧演示")
    + "$$$$"
    + "\n"
)
_EXPECTED = [
    "SDF 结构 demo",
    "记录 1：Water，3 个原子，2 条键",
    "demo",
    "原子 1 O 0.0000 0.0000 0.1170",
    "原子 2 H 0.7570 0.0000 -0.4690",
    "原子 3 H -0.7570 0.0000 -0.4690",
    "键 1-2 型 1",
    "键 1-3 型 1",
    "M CHG 1 1 -1",
    "名称：水",
    "编号：001",
    "第二行",
    "记录 2：氢氧演示，3 个原子，2 条键",
    "demo",
    "原子 1 O 0.0000 0.0000 0.1170",
    "原子 2 H 0.7570 0.0000 -0.4690",
    "原子 3 H -0.7570 0.0000 -0.4690",
    "键 1-2 型 1",
    "键 1-3 型 1",
    "M CHG 1 1 -1",
]
_V3000 = (
    "Methane\n"
    "  demo\n"
    "\n"
    "  0  0  0     0  0            999 V3000\n"
    "M  V30 BEGIN CTAB\n"
    "M  V30 COUNTS 2 1 0 0 0\n"
    "M  V30 BEGIN ATOM\n"
    "M  V30 1 C 0.0 0.0 0.0 0\n"
    "M  V30 2 H 1.0 0.0 0.0 0 CHG=1\n"
    "M  V30 END ATOM\n"
    "M  V30 BEGIN BOND\n"
    "M  V30 1 1 1 2\n"
    "M  V30 END BOND\n"
    "M  V30 END CTAB\n"
    "M  END\n"
)


def _write_doc(path, document=_SDF):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_sdf(tmp_path):
    path = _write_doc(tmp_path / "demo.SDF")
    assert _lines(path) == _EXPECTED


def test_mol_and_v3000(tmp_path):
    path = _write_doc(tmp_path / "water.mol", _MOL)
    assert _lines(path)[:2] == ["MOL 结构 water", "记录 1：Water，3 个原子，2 条键"]
    path = _write_doc(tmp_path / "methane.mol", _V3000)
    assert _lines(path)[-3:] == [
        "原子 1 C 0.0 0.0 0.0",
        "原子 2 H 1.0 0.0 0.0",
        "键 1-2 型 1",
    ]


def test_gbk_encoded_sdf(tmp_path):
    path = tmp_path / "demo.sdf"
    path.write_bytes(_SDF.encode("gbk"))
    assert "名称：水" in _lines(path)


def test_xyz_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "demo.mol", "1\n\nH 0 0 0\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.mol": "",
        "version.mol": _MOL.replace("V2000", "V1999"),
        "atom-count.mol": _MOL.replace("  3  2", "  4  2", 1),
        "bond-count.mol": _MOL.replace("  3  2", "  3  3", 1),
        "element-case.mol": _MOL.replace(" O   ", " o   ", 1),
        "element-unknown.mol": _MOL.replace(" O   ", " Qq  ", 1),
        "coord-nan.mol": _MOL.replace("0.1170", "   nan", 1),
        "bond-endpoint.mol": _MOL.replace("  1  2  1", "  1  9  1", 1),
        "bond-self.mol": _MOL.replace("  1  2  1", "  1  1  1", 1),
        "bond-type.mol": _MOL.replace("  1  2  1", "  1  2  9", 1),
        "chg-count.mol": _MOL.replace("M  CHG  1", "M  CHG  2", 1),
        "chg-range.mol": _MOL.replace("   1  -1", "   1  99", 1),
        "property-code.mol": _MOL.replace("M  CHG", "M  ZZZ", 1),
        "no-end.mol": _MOL.replace("M  END\n", ""),
        "trailing.mol": _MOL + "junk\n",
        "separator-in-mol.mol": _MOL + "$$$$\n",
        "sdf-no-terminator.sdf": _SDF.rsplit("$$$$\n", 1)[0],
        "sdf-field-dup.sdf": _SDF.replace("> <编号>", "> <名称>", 1),
        "sdf-field-no-blank.sdf": _SDF.replace("第二行\n\n", "第二行\n", 1),
        "sdf-empty-record.sdf": _SDF + "$$$$\n",
        "v3000-counts.mol": _V3000.replace("COUNTS 2 1", "COUNTS 3 1", 1),
        "v3000-bond-ref.mol": _V3000.replace("M  V30 1 1 1 2", "M  V30 1 1 1 9"),
        "v3000-dup-atom.mol": _V3000.replace("M  V30 2 H", "M  V30 1 H"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sdf")
    (folder / "3.mol").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mol_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.mol", _MOL)
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.mol")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mol_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.sdf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MOL/SDF .mol/.sdf" in usage_text("0.0.0")

    bad = tmp_path / "bad.mol"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MOL/SDF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MOL/SDF" in decision.stderr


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


def test_text_dialog_mol_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.sdf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.MOL", _MOL)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "MOL 结构 demo"
