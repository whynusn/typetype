"""EMBL .embl 导入（ADR-1171）。

盘点：序列族已认至
GenBank，唯 EMBL 平面
文件 .embl 全路不认
（.dat 太泛不占）。严
格对账单元：ID 头行、
两字母代码头部（AC/
DE 必备）、FT 特征与
限定符、SQ 序列头与
序列行、// 终结，ID
与 SQ 声明长度、SQ
碱基组成、序列累计计
数全部对账；抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做翻译；顶层拖放/粘
贴/命令行/转发、文本
对话框、文件夹内成员
都认；压缩包内成员不
递归。测试数据手写同
形结构（含 GBK）。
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
    "ID   DEMO1; SV 1; linear; genomic DNA; STD; SYN; 20 BP.\n"
    "XX\n"
    "AC   DEMO0001;\n"
    "XX\n"
    "DE   演示序列一号。\n"
    "XX\n"
    "FT   source          1..20\n"
    'FT                   /organism="synthetic construct"\n'
    "FT   CDS             1..12\n"
    'FT                   /product="演示蛋白"\n'
    "XX\n"
    "SQ   Sequence 20 BP; 5 A; 5 C; 5 G; 5 T; 0 other;\n"
    "     atgcatgcat gcatgcatgc                                       20\n"
    "//\n"
)
_EXPECTED = [
    "EMBL 序列句 demo",
    "ID   DEMO1; SV 1; linear; genomic DNA; STD; SYN; 20 BP.",
    "XX",
    "AC   DEMO0001;",
    "XX",
    "DE   演示序列一号。",
    "XX",
    "FT source 1..20",
    'FT /organism="synthetic construct"',
    "FT CDS 1..12",
    'FT /product="演示蛋白"',
    "XX",
    "SQ   Sequence 20 BP; 5 A; 5 C; 5 G; 5 T; 0 other;",
    "atgcatgcat gcatgcatgc 20",
    "//",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_embl(tmp_path):
    path = _write_doc(tmp_path / "demo.EMBL")
    assert _lines(path) == _EXPECTED


def test_minimal_embl(tmp_path):
    document = (
        "ID   MINI; linear; DNA; STD; SYN; 4 BP.\n"
        "AC   MINI1;\n"
        "DE   mini.\n"
        "FT   source          1..4\n"
        "SQ   Sequence 4 BP;\n"
        "     acgt                                                        4\n"
        "//\n"
    )
    path = _write_doc(tmp_path / "mini.embl", document)
    assert _lines(path)[1:] == [
        "ID   MINI; linear; DNA; STD; SYN; 4 BP.",
        "AC   MINI1;",
        "DE   mini.",
        "FT source 1..4",
        "SQ   Sequence 4 BP;",
        "acgt 4",
        "//",
    ]


def test_gbk_encoded_embl(tmp_path):
    document = _DOCUMENT.replace("演示序列一号", "蛋白序列")
    path = tmp_path / "demo.embl"
    path.write_bytes(document.encode("gbk"))
    assert "DE   蛋白序列。" in _lines(path)


def test_genbank_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "demo.embl",
        "LOCUS       DEMO1             20 bp    DNA     linear   SYN 02-JAN-2027\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = _DOCUMENT
    cases = {
        "empty.embl": "",
        "blank-line.embl": good + "\n",
        "no-id.embl": good.split("\n", 1)[1],
        "length-mismatch.embl": good.replace("; 20 BP.", "; 21 BP."),
        "length-leading-zero.embl": good.replace("; 20 BP.", "; 020 BP."),
        "no-accession.embl": good.replace("AC   DEMO0001;\n", ""),
        "no-description.embl": good.replace("DE   演示序列一号。\n", ""),
        "no-feature-entry.embl": good.replace(
            "FT   source          1..20\n"
            'FT                   /organism="synthetic construct"\n'
            "FT   CDS             1..12\n"
            'FT                   /product="演示蛋白"\n',
            "",
        ),
        "qualifier-before-feature.embl": good.replace(
            "FT   source          1..20\n", ""
        ).replace("FT   CDS             1..12\n", ""),
        "no-sq.embl": good.replace(
            "SQ   Sequence 20 BP; 5 A; 5 C; 5 G; 5 T; 0 other;\n", ""
        ),
        "sq-length-mismatch.embl": good.replace(
            "SQ   Sequence 20 BP;", "SQ   Sequence 21 BP;"
        ),
        "sq-composition-mismatch.embl": good.replace("5 A;", "6 A;"),
        "no-terminator.embl": good.replace("//\n", ""),
        "seq-count.embl": good.replace(" 20\n", " 19\n"),
        "seq-group-too-long.embl": good.replace(
            "atgcatgcat gcatgcatgc", "atgcatgcatg catgcatgc"
        ),
        "seq-bad-char.embl": good.replace("atgcatgcat", "atgcatgca1"),
        "trailing-junk.embl": good + "junk\n",
        "second-bad.embl": good + good.replace("; 20 BP.", "; 19 BP."),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.embl")
    (folder / "3.embl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_embl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.embl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.embl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_embl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.embl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "EMBL .embl" in usage_text("0.0.0")

    bad = tmp_path / "bad.embl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "EMBL 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个EMBL" in decision.stderr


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


def test_text_dialog_embl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.embl")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.EMBL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "EMBL 序列句 demo"
