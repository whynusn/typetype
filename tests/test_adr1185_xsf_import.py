"""XSF .xsf 导入（ADR-1185）。

盘点：结构族已认至
POSCAR，唯 XCrySDen
结构形全路不认。严
格对账单元：类型/
动画帧数、逐帧晶格
行列式、PRIMCOORD
计数与原子行数、
ATOMS 段界、元素符
号/原子序数、坐标
与力；抽成单个纯文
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


_XSF = """# 硅演示
CRYSTAL
PRIMVEC
5.43 0.0 0.0
0.0 5.43 0.0
0.0 0.0 5.43
PRIMCOORD
2 1
14 0.0 0.0 0.0 0.01 0.0 0.0
Si 1.3575 1.3575 1.3575
"""

_EXPECTED = [
    "XSF 结构 demo",
    "注释 硅演示",
    "类型 晶体",
    "晶格 a 5.43 0.0 0.0",
    "晶格 b 0.0 5.43 0.0",
    "晶格 c 0.0 0.0 5.43",
    "原子数 2",
    "原子 1 Si 0.0 0.0 0.0 力 0.01 0.0 0.0",
    "原子 2 Si 1.3575 1.3575 1.3575",
]


def _write_doc(path, document=_XSF):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_xsf(tmp_path):
    path = _write_doc(tmp_path / "demo.XSF")
    assert _lines(path) == _EXPECTED


def test_animated_molecule_atoms_and_convvec(tmp_path):
    document = """ANIMSTEPS 2
MOLECULE
ATOMS 1
O 0.0 0.0 0.0
H 0.757 0.586 0.0
H -0.757 0.586 0.0

CONVVEC 2
10.0 0.0 0.0
0.0 10.0 0.0
0.0 0.0 10.0
PRIMCOORD 2
1 0
8 0.1 0.0 0.0
"""
    path = _write_doc(tmp_path / "water.xsf", document)
    lines = _lines(path)
    assert lines[1] == "动画帧数 2"
    assert lines[2] == "类型 分子"
    assert lines[3] == "帧 1"
    assert "原子数 3" in lines
    assert "帧 2" in lines
    assert "常规晶格 a 10.0 0.0 0.0" in lines
    assert lines[-1] == "原子 1 O 0.1 0.0 0.0"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.xsf": "",
        "comment-only.xsf": "# 只有注释\n",
        "type-width.xsf": _XSF.replace("CRYSTAL", "CRYSTAL 1"),
        "animsteps-zero.xsf": "ANIMSTEPS 0\n" + _XSF,
        "animsteps-width.xsf": "ANIMSTEPS\n" + _XSF,
        "crystal-no-lattice.xsf": _XSF.replace(
            "PRIMVEC\n5.43 0.0 0.0\n0.0 5.43 0.0\n0.0 0.0 5.43\n", ""
        ),
        "lattice-singular.xsf": _XSF.replace("0.0 0.0 5.43", "0.0 0.0 0.0"),
        "lattice-width.xsf": _XSF.replace("5.43 0.0 0.0", "5.43 0.0"),
        "lattice-short.xsf": _XSF.replace("0.0 5.43 0.0\n0.0 0.0 5.43\n", ""),
        "count-width.xsf": _XSF.replace("2 1", "2"),
        "count-zero.xsf": _XSF.replace("2 1", "0 1"),
        "count-float.xsf": _XSF.replace("2 1", "2.0 1"),
        "atoms-short.xsf": _XSF.replace("Si 1.3575 1.3575 1.3575\n", ""),
        "element-bad.xsf": _XSF.replace("14 0.0", "Xx 0.0"),
        "element-range.xsf": _XSF.replace("14 0.0", "119 0.0"),
        "atom-width.xsf": _XSF.replace("Si 1.3575 1.3575 1.3575", "Si 1.3575 1.3575"),
        "force-width.xsf": _XSF.replace(
            "Si 1.3575 1.3575 1.3575", "Si 1.3575 1.3575 1.3575 0.1"
        ),
        "nan-field.xsf": _XSF.replace("1.3575 1.3575 1.3575", "nan 1.0 1.0"),
        "frame-mismatch.xsf": _XSF.replace("PRIMVEC", "PRIMVEC 2"),
        "unknown-section.xsf": _XSF + "BEGIN_BLOCK_DATAGRID_3D\n",
        "trailing-garbage.xsf": _XSF + "尾巴\n",
        "atoms-empty.xsf": "MOLECULE\nATOMS\n",
        "coord-missing.xsf": "MOLECULE\n",
        "animated-no-frame-number.xsf": (
            "ANIMSTEPS 1\nMOLECULE\nATOMS\nO 0.0 0.0 0.0\n"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xsf")
    (folder / "3.xsf").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xsf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.xsf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.xsf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xsf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.xsf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "XSF .xsf" in usage_text("0.0.0")

    bad = tmp_path / "bad.xsf"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XSF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XSF" in decision.stderr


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


def test_text_dialog_xsf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.xsf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.contcar *.xsf *.cell *.param *.fdf *.txt.gz" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.XSF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "XSF 结构 demo"
