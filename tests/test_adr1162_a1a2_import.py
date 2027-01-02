"""A1/A2 .a1/.a2 导入（ADR-1162）。

盘点：标注族已认至
M2，唯 BioNLP
standoff .a1/.a2
全路不认。严格对账单
元：T 行文本绑定跨度
与原文等长、E 行事件
触发与角色、R 行
Arg1/Arg2、M/A 行
修饰、* 行 Equiv、
编号不重复、引用已定
义、全文至少一条 T
行；标注抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，不做事
件分析；顶层拖放/粘
贴/命令行/转发、文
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


_DOCUMENT = (
    "T1\tProtein 0 5\tBRCA1\n"
    "T2\tProtein 14 19\tTP53x\n"
    "T3\tGene_expression 25 34\texpressed\n"
    "E1\tGene_expression:T3 Theme:T1\n"
    "R1\tProtein-Component Arg1:T1 Arg2:T2\n"
    "M1\tNegation E1\n"
    "A1\tSpeculation E1\n"
    "*\tEquiv T1 T2\n"
)
_EXPECTED = [
    "A1/A2 标注句 ref",
    "T1 Protein [0 5]: BRCA1",
    "T2 Protein [14 19]: TP53x",
    "T3 Gene_expression [25 34]: expressed",
    "E1 Gene_expression:T3 Theme:T1",
    "R1 Protein-Component Arg1:T1 Arg2:T2",
    "M1 Negation E1",
    "A1 Speculation E1",
    "* Equiv: T1 T2",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_a2(tmp_path):
    path = _write_doc(tmp_path / "ref.A2")
    assert _lines(path) == _EXPECTED


def test_a1_text_bound_only_and_discontinuous(tmp_path):
    document = "T1\tProtein 0 4;10 14\tBRCA TP53\nT2\tCell 20 24\tcell\n"
    path = _write_doc(tmp_path / "ref.a1", document)
    lines = _lines(path)
    assert lines[1:] == [
        "T1 Protein [0 4;10 14]: BRCA TP53",
        "T2 Cell [20 24]: cell",
    ]


def test_gbk_a1(tmp_path):
    document = "T1\tProtein 0 2\t蛋白\n"
    path = tmp_path / "ref.a1"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1:] == ["T1 Protein [0 2]: 蛋白"]


def test_m2_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "ref.a2",
        "S I has it .\nA 1 2|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "T1\tProtein 0 5\tBRCA1\n"
    cases = {
        "empty.a1": "",
        "comment.a1": "# note\n" + good,
        "no-text-bound.a2": "E1\tBinding:T9\n",
        "duplicate-id.a1": good + "T1\tProtein 6 11\tTP53x\n",
        "span-text-length.a1": "T1\tProtein 0 5\tBRCA\n",
        "span-reversed.a1": "T1\tProtein 5 0\tBRCA1\n",
        "span-overlap.a1": "T1\tProtein 0 5;3 8\tBRCA1TP53\n",
        "bad-type.a1": "T1\tPro tein 0 5\tBRCA1\n",
        "missing-text.a1": "T1\tProtein 0 5\n",
        "event-undefined.a2": good + "E1\tBinding:T9\n",
        "event-role-undefined.a2": good
        + "T2\tBinding 6 11\tbinds\nE1\tBinding:T2 Theme:T9\n",
        "relation-args-swapped.a2": good
        + "T2\tProtein 6 11\tTP53x\nR1\tPart Arg2:T1 Arg1:T2\n",
        "modifier-undefined.a2": good + "M1\tNegation E9\n",
        "equiv-single.a2": good + "*\tEquiv T1\n",
        "unknown-prefix.a2": good + "X1\tProtein 0 5\tBRCA1\n",
        "second-line-bad.a1": good + "坏行\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.a2")
    (folder / "3.a1").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_a1a2_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.a2")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.a2")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_a1a2_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.a2")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "A1/A2 .a1/.a2" in usage_text("0.0.0")

    bad = tmp_path / "bad.a1"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "A1/A2 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个A1/A2" in decision.stderr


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


def test_text_dialog_a1a2_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.a2")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.A1", "T1\tProtein 0 5\tBRCA1\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "A1/A2 标注句 ref"
