"""PENMAN .penman 导入（ADR-1156）。

盘点：标注族已认至
CoNLL-2012，唯 AMR
图式 PENMAN
.penman 全路不认。严
格对账单元：空行分
图、# ::id/# ::snt 元
数据、(变量 / 概念
:角色 值) 嵌套括号
图、变量不重复且引
用须已定义、每图恰
一个根；越界整份拒
绝，标注抽成单个纯
文本 .txt 进同一缓
存与文本预览队列，
不做语义分析；顶层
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


_DOCUMENT = (
    "# ::id amr-1\n"
    "# ::snt The boy wants to go.\n"
    "(w / want-01\n"
    "  :ARG0 (b / boy)\n"
    "  :ARG1 (g / go-01\n"
    "    :ARG0 b)\n"
    "  :mode imperative)\n"
    "\n"
    "# ::snt John paid 3 dollars.\n"
    "(p / pay-01\n"
    '  :ARG0 (n / name :op1 "John")\n'
    "  :ARG2 (d / dollar :quant 3)\n"
    "  :polarity -)\n"
)
_EXPECTED = [
    "PENMAN 标注图 ref",
    "图：amr-1",
    "The boy wants to go.",
    "  w / want-01",
    "  w :ARG0 b / boy",
    "  w :ARG1 g / go-01",
    "  g :ARG0 b",
    "  w :mode imperative",
    "John paid 3 dollars.",
    "  p / pay-01",
    "  p :ARG0 n / name",
    '  n :op1 "John"',
    "  p :ARG2 d / dollar",
    "  d :quant 3",
    "  p :polarity -",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_penman(tmp_path):
    path = _write_doc(tmp_path / "ref.PENMAN")
    assert _lines(path) == _EXPECTED


def test_gbk_penman(tmp_path):
    document = (
        "# ::snt 男孩想去北京。\n"
        "(w / 想-01\n"
        "  :ARG0 (b / 男孩)\n"
        '  :ARG1 (c / 城市 :name (n / name :op1 "北京")))\n'
    )
    path = tmp_path / "ref.penman"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1] == "男孩想去北京。"
    assert lines[3] == "  w :ARG0 b / 男孩"


def test_conll12_shape_rejected(tmp_path):
    # 列式 CoNLL-2012 形不是 PENMAN，整份拒绝。
    path = _write_doc(
        tmp_path / "ref.penman",
        "#begin document (x); part 000\nx 0 0 John NNP (NP* - - - - * -\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    graph = "(w / want-01 :ARG0 (b / boy))\n"
    cases = {
        "empty.penman": "",
        "meta-only.penman": "# ::snt Only metadata.\n",
        "comment-only.penman": "# just a note\n",
        "bad-comment.penman": "#note\n" + graph,
        "dup-meta.penman": "# ::id a\n# ::id b\n" + graph,
        "meta-after-graph.penman": graph.rstrip("\n") + "\n# ::id a\n",
        "id-with-space.penman": "# ::id a b\n" + graph,
        "unbalanced.penman": "(w / want-01 :ARG0 (b / boy)\n",
        "extra-close.penman": graph.rstrip("\n") + ")\n",
        "two-roots.penman": graph.rstrip("\n") + " (b / boy)\n",
        "no-slash.penman": "(w want-01)\n",
        "no-concept.penman": "(w /)\n",
        "bad-var.penman": "(W / want-01)\n",
        "dup-var.penman": "(w / want-01 :ARG0 (w / boy))\n",
        "undefined-var.penman": "(w / want-01 :ARG0 x)\n",
        "self-ref.penman": "(w / want-01 :ARG0 w)\n",
        "bad-role.penman": "(w / want-01 ARG0 (b / boy))\n",
        "role-no-value.penman": "(w / want-01 :ARG0)\n",
        "bad-concept.penman": "(w / 01want)\n",
        "open-string.penman": '(w / want-01 :op1 "John)\n',
        "bad-escape.penman": '(w / want-01 :op1 "Jo\\nhn")\n',
        "bare-atom.penman": "want-01\n",
        "second-graph-bad.penman": graph + "\n(b / boy :ARG0 x)\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.penman")
    (folder / "3.penman").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_penman_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.penman")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.penman")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_penman_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.penman")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PENMAN .penman" in usage_text("0.0.0")

    bad = tmp_path / "bad.penman"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PENMAN 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PENMAN" in decision.stderr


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


def test_text_dialog_penman_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.penman")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.PENMAN")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "PENMAN 标注图 ref"
