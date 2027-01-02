"""MOL2 .mol2 导入（ADR-1176）。

盘点：结构族已认至
MOL/SDF，唯 Tripos
SYBYL 结构 .mol2 全路
不认。严格对账单元：
@<TRIPOS> 分段多份记
录、段名已知表同记录
不重、MOLECULE 四至
六行名/计数/分子类型/
电荷类型对账、ATOM/
BOND/SUBSTRUCTURE
行数与计数相等编号不
重、坐标电荷有限浮
点、原子型 SYBYL 型
表或元素符号、键引用
存在型已知表、子结构
根原子存在、CRYSIN
晶胞六数与空间群对
账；抽成单个纯文本
.txt 进同一缓存与文
本预览队列，不做结构
计算；顶层拖放/粘贴/
命令行/转发、文本对
话框、文件夹内成员都
认；压缩包内成员不递
归。测试数据手写同形
结构（含 GBK）。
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


_MOL2 = (
    "# demo comment\n"
    "@<TRIPOS>MOLECULE\n"
    "Water\n"
    "3 2 1 0 0\n"
    "SMALL\n"
    "GASTEIGER\n"
    "\n"
    "@<TRIPOS>ATOM\n"
    "1 O1 0.0000 0.0000 0.1170 O.3 1 HOH -0.6000\n"
    "2 H1 0.7570 0.0000 -0.4690 H 1 HOH 0.3000\n"
    "3 H2 -0.7570 0.0000 -0.4690 H 1 HOH 0.3000\n"
    "@<TRIPOS>BOND\n"
    "1 1 2 1\n"
    "2 1 3 1\n"
    "@<TRIPOS>SUBSTRUCTURE\n"
    "1 HOH 1 GROUP\n"
    "@<TRIPOS>COMMENT\n"
    "演示注释\n"
)
_EXPECTED = [
    "MOL2 结构 demo",
    "记录 1：Water，3 个原子，2 条键",
    "类型 SMALL，电荷 GASTEIGER",
    "原子 1 O1 O.3 0.0000 0.0000 0.1170 HOH 电荷 -0.6000",
    "原子 2 H1 H 0.7570 0.0000 -0.4690 HOH 电荷 0.3000",
    "原子 3 H2 H -0.7570 0.0000 -0.4690 HOH 电荷 0.3000",
    "键 1-2 型 1",
    "键 1-3 型 1",
    "子结构 1 HOH 根原子 1",
    "演示注释",
]
_SECOND = (
    "@<TRIPOS>MOLECULE\n"
    "Methane\n"
    "2 1\n"
    "SMALL\n"
    "NO_CHARGES\n"
    "@<TRIPOS>ATOM\n"
    "1 C1 0.0 0.0 0.0 C.3\n"
    "2 H1 1.0 0.0 0.0 H\n"
    "@<TRIPOS>BOND\n"
    "1 1 2 ar\n"
    "@<TRIPOS>CRYSIN\n"
    "5.0 5.0 5.0 90.0 90.0 90.0 1 1\n"
)


def _write_doc(path, document=_MOL2):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_mol2(tmp_path):
    path = _write_doc(tmp_path / "demo.MOL2")
    assert _lines(path) == _EXPECTED


def test_multi_record_and_crysin(tmp_path):
    path = _write_doc(tmp_path / "multi.mol2", _MOL2 + _SECOND)
    lines = _lines(path)
    assert "记录 2：Methane，2 个原子，1 条键" in lines
    assert lines[-1] == "晶胞 5.0 5.0 5.0 90.0 90.0 90.0 空间群 1 设置 1"


def test_gbk_encoded_mol2(tmp_path):
    path = tmp_path / "demo.mol2"
    path.write_bytes(_MOL2.encode("gbk"))
    assert "演示注释" in _lines(path)


def test_mol_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "demo.mol2", "Water\n3 2\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.mol2": "",
        "section-unknown.mol2": _MOL2.replace("COMMENT", "WIDGET"),
        "section-dup.mol2": _MOL2 + "@<TRIPOS>COMMENT\n再来\n",
        "atom-count.mol2": _MOL2.replace("3 2 1", "4 2 1", 1),
        "bond-count.mol2": _MOL2.replace("3 2 1", "3 3 1", 1),
        "subst-count.mol2": _MOL2.replace("3 2 1", "3 2 2", 1),
        "mol-type.mol2": _MOL2.replace("SMALL", "HUGE"),
        "charge-type.mol2": _MOL2.replace("GASTEIGER", "MAGIC"),
        "atom-type.mol2": _MOL2.replace("O.3", "O.9"),
        "atom-type-case.mol2": _MOL2.replace(" H 1 HOH", " h 1 HOH", 1),
        "coord-nan.mol2": _MOL2.replace("0.1170", "nan", 1),
        "charge-nan.mol2": _MOL2.replace("-0.6000", "nan"),
        "atom-dup.mol2": _MOL2.replace("2 H1", "1 H1"),
        "bond-ref.mol2": _MOL2.replace("1 1 2 1", "1 1 9 1"),
        "bond-self.mol2": _MOL2.replace("1 1 2 1", "1 1 1 1"),
        "bond-type.mol2": _MOL2.replace("1 1 2 1", "1 1 2 9"),
        "subst-root.mol2": _MOL2.replace("1 HOH 1", "1 HOH 9"),
        "atom-subst-range.mol2": _MOL2.replace("O.3 1 HOH", "O.3 7 HOH"),
        "no-atom.mol2": _MOL2.split("@<TRIPOS>ATOM")[0],
        "stray.mol2": "junk\n" + _MOL2,
        "crysin-group.mol2": (_MOL2 + _SECOND).replace("90.0 1 1", "90.0 999 1"),
        "crysin-angle.mol2": (_MOL2 + _SECOND).replace(
            "90.0 90.0 90.0", "90.0 90.0 190.0"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mol2")
    (folder / "3.mol2").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mol2_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.mol2")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.mol2")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mol2_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.mol2")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MOL2 .mol2" in usage_text("0.0.0")

    bad = tmp_path / "bad.mol2"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MOL2 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MOL2" in decision.stderr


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


def test_text_dialog_mol2_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.mol2")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.MOL2")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "MOL2 结构 demo"
