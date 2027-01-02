"""PSF .psf 导入（ADR-1179）。

盘点：结构族已认至
GRO，唯 CHARMM/X-PLOR
拓扑形 .psf 全路不
认。严格对账单元：
PSF 头行标志、NTITLE
备注、NATOM 原子表
与键/角/二面角/非正
常二面角/氢键供受
体/非键排除/分组/
交叉项分节按序，计
数与行数对账、原子
号逐行递增、电荷有
限质量为正、索引在
范围内不重复、非键
排除指针单调收尾、
CMAP 标志与交叉项节
成对；抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，不做
拓扑计算；顶层拖放/
粘贴/命令行/转发、文
本对话框、文件夹内
成员都认；压缩包内
成员不递归。测试数
据手写同形拓扑（含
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


_PSF = (
    "PSF CMAP\n"
    "\n"
    "       2 !NTITLE\n"
    "* 演示拓扑\n"
    "* REMARKS 第二行\n"
    "\n"
    "       4 !NATOM\n"
    "       1 PROA     1 MET  N    NH3   -0.300000       14.0070           0\n"
    "       2 PROA     1 MET  CA   CT1    0.210000       12.0110           0\n"
    "       3 PROA     1 MET  C    C      0.510000       12.0110           0\n"
    "       4 WAT      2 HOH  OH2  OT    -0.834000       15.9994           0\n"
    "\n"
    "       3 !NBOND\n"
    "       1       2       2       3\n"
    "       3       4\n"
    "\n"
    "       2 !NTHETA\n"
    "       1       2       3       2       3       4\n"
    "\n"
    "       1 !NPHI\n"
    "       1       2       3       4\n"
    "\n"
    "       0 !NIMPHI\n"
    "\n"
    "       1 !NDON\n"
    "       1       4\n"
    "\n"
    "       1 !NACC\n"
    "       3       4\n"
    "\n"
    "       1 !NNB\n"
    "       4\n"
    "       1       1       1       1\n"
    "\n"
    "       1     0 !NGRP NST2\n"
    "       0       0       0\n"
    "\n"
    "       1 !NCRTERM\n"
    "       1       2       3       4       2       3       4       1\n"
)
_EXPECTED = [
    "PSF 拓扑 demo",
    "标志 CMAP",
    "标题 演示拓扑",
    "标题 REMARKS 第二行",
    "原子 4 个",
    "段 PROA 残基 1 MET：3 个原子",
    "原子 1 N 类型 NH3 电荷 -0.300000 质量 14.0070",
    "原子 2 CA 类型 CT1 电荷 0.210000 质量 12.0110",
    "原子 3 C 类型 C 电荷 0.510000 质量 12.0110",
    "段 WAT 残基 2 HOH：1 个原子",
    "原子 4 OH2 类型 OT 电荷 -0.834000 质量 15.9994",
    "键 3 条",
    "键 1-2",
    "键 2-3",
    "键 3-4",
    "角 2 条",
    "角 1-2-3",
    "角 2-3-4",
    "二面角 1 条",
    "二面角 1-2-3-4",
    "非正常二面角 0 条",
    "氢键供体 1 条",
    "氢键供体 1-4",
    "氢键受体 1 条",
    "氢键受体 3-4",
    "非键排除 1 条",
    "非键排除 原子 1：4",
    "分组 1 组",
    "分组 0 类型 0 移动 0",
    "交叉项 1 条",
    "交叉项 1-2-3-4-2-3-4-1",
]


def _write_doc(path, document=_PSF):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_psf(tmp_path):
    path = _write_doc(tmp_path / "demo.PSF")
    assert _lines(path) == _EXPECTED


def test_minimal_no_flags_no_optional_sections(tmp_path):
    document = (
        "PSF\n\n       1 !NTITLE\n* 只有原子\n\n       1 !NATOM\n"
        "       1 ION      1 NA   NA   SOD    1.000000       22.9898           0\n"
    )
    path = _write_doc(tmp_path / "ion.psf", document)
    lines = _lines(path)
    assert lines[0] == "PSF 拓扑 ion"
    assert "标志 CMAP" not in lines
    assert lines[-1] == "原子 1 NA 类型 SOD 电荷 1.000000 质量 22.9898"


def test_gbk_encoded_psf(tmp_path):
    path = tmp_path / "demo.psf"
    path.write_bytes(_PSF.encode("gbk"))
    assert "标题 演示拓扑" in _lines(path)


def test_gro_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "demo.psf", "演示水\n    1\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.psf": "",
        "magic.psf": _PSF.replace("PSF CMAP", "PSX CMAP"),
        "flag-unknown.psf": _PSF.replace("PSF CMAP", "PSF CMAP WAT"),
        "flag-duplicate.psf": _PSF.replace("PSF CMAP", "PSF CMAP CMAP"),
        "cmap-flag-missing.psf": _PSF.replace("PSF CMAP", "PSF"),
        "cmap-section-missing.psf": _PSF.split("       1 !NCRTERM")[0],
        "title-count.psf": _PSF.replace("2 !NTITLE", "3 !NTITLE"),
        "remark-no-star.psf": _PSF.replace("* 演示拓扑", "演示拓扑"),
        "natom-zero.psf": _PSF.replace("4 !NATOM", "0 !NATOM"),
        "atom-id-sequence.psf": _PSF.replace("       2 PROA", "       9 PROA"),
        "atom-short.psf": _PSF.replace(
            "       1 PROA     1 MET  N    NH3   -0.300000       14.0070           0",
            "       1 PROA     1 MET  N",
        ),
        "charge-nan.psf": _PSF.replace("-0.300000", "nan"),
        "mass-zero.psf": _PSF.replace("14.0070", "0.0000"),
        "mass-negative.psf": _PSF.replace("14.0070", "-14.0070"),
        "extra-word.psf": _PSF.replace("14.0070           0", "14.0070           x"),
        "bond-count-short.psf": _PSF.replace("3 !NBOND", "4 !NBOND"),
        "bond-index-range.psf": _PSF.replace(
            "       3       4\n\n       2 !NTHETA",
            "       3       9\n\n       2 !NTHETA",
        ),
        "bond-self.psf": _PSF.replace(
            "       1       2       2       3", "       1       1       2       3"
        ),
        "bond-duplicate.psf": _PSF.replace(
            "       1       2       2       3", "       1       2       2       1"
        ),
        "section-order.psf": _PSF.replace("!NBOND", "!NTHETA").replace(
            "2 !NTHETA", "2 !NBOND", 1
        ),
        "section-unknown.psf": _PSF + "\n       0 !NFOO\n",
        "nnb-pointer.psf": _PSF.replace(
            "       1       1       1       1", "       1       0       1       1"
        ),
        "nnb-self.psf": _PSF.replace(
            "       1 !NNB\n       4\n", "       1 !NNB\n       1\n"
        ),
        "ngrp-header.psf": _PSF.replace("!NGRP NST2", "!NGRP"),
        "ngrp-move.psf": _PSF.replace(
            "       0       0       0", "       0       0       9"
        ),
        "trailing-garbage.psf": _PSF + "尾巴\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.psf")
    (folder / "3.psf").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_psf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.psf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.psf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_psf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.psf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PSF .psf" in usage_text("0.0.0")

    bad = tmp_path / "bad.psf"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PSF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PSF" in decision.stderr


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


def test_text_dialog_psf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.psf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.PSF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "PSF 拓扑 demo"
