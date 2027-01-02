"""CIF .cif 导入（ADR-1177）。

盘点：结构族已认至
MOL2，唯晶体学信息
交换形 .cif 全路不
认。严格对账单元：
data_ 分块块名不
重、块内标签不重、
loop_ 列数与值数整
除且同类别、分号文
本域与引号值、晶胞
边长/夹角成套出现
数值合法（标准不确
定度括号可带）、空
间群号 1–230、
atom_site 坐标三元
组有限浮点、元素型
元素表内、占有率
0–1、原子编号不
重；抽成单个纯文本
.txt 进同一缓存与文
本预览队列，不做结
构计算；顶层拖放/粘
贴/命令行/转发、文
本对话框、文件夹内
成员都认；压缩包内
成员不递归。测试数
据手写同形结构（含
GBK）。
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


_CIF = (
    "# demo comment\n"
    "data_demo\n"
    "_entry.id demo\n"
    "_chemical_name_common '演示水'\n"
    "_chemical_formula_sum 'H2 O'\n"
    "_cell.length_a 5.431(2)\n"
    "_cell.length_b 5.431\n"
    "_cell.length_c 5.431\n"
    "_cell.angle_alpha 90.0\n"
    "_cell.angle_beta 90.0\n"
    "_cell.angle_gamma 90.0\n"
    "_symmetry.space_group_name_H-M 'P 1'\n"
    "_symmetry.Int_Tables_number 1\n"
    "_publ_section_title\n"
    ";\n"
    "演示标题\n"
    "第二行\n"
    ";\n"
    "loop_\n"
    "_atom_site.id\n"
    "_atom_site.type_symbol\n"
    "_atom_site.label_atom_id\n"
    "_atom_site.fract_x\n"
    "_atom_site.fract_y\n"
    "_atom_site.fract_z\n"
    "_atom_site.occupancy\n"
    "1 O O1 0.0 0.0 0.117 1.0\n"
    "2 H H1 0.757 0.0 -0.469 0.5\n"
    "3 H H2 -0.757 0.0 -0.469 ?\n"
)
_EXPECTED = [
    "CIF 结构 demo",
    "数据块 demo：13 项",
    "条目 demo",
    "名称 演示水",
    "化学式 H2 O",
    "晶胞 5.431(2) 5.431 5.431 90.0 90.0 90.0",
    "空间群 P 1",
    "空间群号 1",
    "_publ_section_title 演示标题",
    "第二行",
    "原子位点：3 行",
    "原子 O1 O 0.0 0.0 0.117 占有率 1.0",
    "原子 H1 H 0.757 0.0 -0.469 占有率 0.5",
    "原子 H2 H -0.757 0.0 -0.469",
]
_SECOND = (
    "data_second\n"
    "_cell_length_a 3.0\n"
    "_cell_length_b 3.0\n"
    "_cell_length_c 3.0\n"
    "loop_\n"
    "_atom_site.label_atom_id\n"
    "_atom_site.Cartn_x\n"
    "_atom_site.Cartn_y\n"
    "_atom_site.Cartn_z\n"
    "C1 0.0 0.0 0.0\n"
    "stop_\n"
    "loop_\n"
    "_symmetry_equiv.pos_as_xyz\n"
    "'x, y, z'\n"
)


def _write_doc(path, document=_CIF):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_cif(tmp_path):
    path = _write_doc(tmp_path / "demo.CIF")
    assert _lines(path) == _EXPECTED


def test_multi_block_old_style_and_stop(tmp_path):
    path = _write_doc(tmp_path / "multi.cif", _CIF + _SECOND)
    lines = _lines(path)
    assert "数据块 second：5 项" in lines
    assert "晶胞 3.0 3.0 3.0" in lines
    assert "原子 C1 0.0 0.0 0.0" in lines
    assert lines[-1] == "x, y, z"


def test_gbk_encoded_cif(tmp_path):
    path = tmp_path / "demo.cif"
    path.write_bytes(_CIF.encode("gbk"))
    assert "名称 演示水" in _lines(path)


def test_mol2_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "demo.cif", "@<TRIPOS>MOLECULE\nWater\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.cif": "",
        "no-data.cif": "_entry.id demo\n",
        "empty-block.cif": "data_demo\n",
        "block-dup.cif": _CIF + _CIF,
        "tag-dup.cif": _CIF + "_entry.id again\n",
        "tag-no-value.cif": "data_demo\n_entry.id\n",
        "stray-value.cif": "data_demo\n_entry.id demo\nstray\n",
        "save.cif": "data_demo\nsave_frame\n_entry.id demo\n",
        "loop-ragged.cif": _CIF.replace("3 H H2 -0.757 0.0 -0.469 ?", "3 H H2"),
        "loop-no-tags.cif": "data_demo\nloop_\n1 2 3\n",
        "loop-mixed.cif": _CIF.replace("_atom_site.occupancy", "_other.occupancy"),
        "cell-missing.cif": _CIF.replace("_cell.length_c 5.431\n", ""),
        "cell-angle-missing.cif": _CIF.replace("_cell.angle_gamma 90.0\n", ""),
        "cell-negative.cif": _CIF.replace("5.431(2)", "-5.431(2)"),
        "cell-angle-range.cif": _CIF.replace(
            "_cell.angle_alpha 90.0", "_cell.angle_alpha 190.0"
        ),
        "space-group.cif": _CIF.replace(
            "_symmetry.Int_Tables_number 1", "_symmetry.Int_Tables_number 999"
        ),
        "atom-no-coords.cif": _CIF.replace("_atom_site.fract_z", "_atom_site.note"),
        "atom-coord-nan.cif": _CIF.replace("0.117", "nan"),
        "atom-type.cif": _CIF.replace("1 O O1", "1 Xx O1"),
        "atom-type-case.cif": _CIF.replace("2 H H1", "2 h H1"),
        "atom-occupancy.cif": _CIF.replace("0.117 1.0", "0.117 1.5"),
        "atom-id-dup.cif": _CIF.replace("2 H H1", "1 H H1"),
        "quote-open.cif": _CIF.replace("'演示水'", "'演示水"),
        "text-field-open.cif": _CIF.replace("第二行\n;\n", "第二行\n"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.cif")
    (folder / "3.cif").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cif_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.cif")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.cif")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cif_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.cif")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CIF .cif" in usage_text("0.0.0")

    bad = tmp_path / "bad.cif"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CIF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CIF" in decision.stderr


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


def test_text_dialog_cif_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.cif")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.CIF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CIF 结构 demo"
