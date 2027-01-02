"""SDP .sdp 导入（ADR-1157）。

盘点：标注族已认至
PENMAN，唯 SemEval
语义依存 SDP .sdp
全路不认。严格对账
单元：空行分句、制
表符七固定列加每谓
词一列论元、ID 句
内连续、列数恰为 7
加谓词数、谓词
FRAME 非空、论元
不自指；越界整份拒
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
    "1\tJohn\tJohn\tNNP\t-\t-\t_\tARG0\tARG0\n"
    "2\twants\twant\tVBZ\t+\t+\twant.01\t_\t_\n"
    "3\tto\tto\tTO\t-\t-\t_\t_\t_\n"
    "4\tgo\tgo\tVB\t-\t+\tgo.01\tARG1\t_\n"
    "5\t.\t.\t.\t-\t-\t_\t_\t_\n"
    "\n"
    "1\tMary\tMary\tNNP\t-\t-\t_\tARG0\n"
    "2\tpaid\tpay\tVBD\t+\t+\tpay.01\t_\n"
    "3\t3\t3\tCD\t-\t-\t_\t_\n"
    "4\tdollars\tdollar\tNNS\t-\t-\t_\tARG2\n"
    "5\t.\t.\t.\t-\t-\t_\t_\n"
)
_EXPECTED = [
    "SDP 语义依存标注 ref",
    "John wants to go .",
    "  TOP wants",
    "  wants (want.01) -ARG0-> John",
    "  wants (want.01) -ARG1-> go",
    "  go (go.01) -ARG0-> John",
    "Mary paid 3 dollars .",
    "  TOP paid",
    "  paid (pay.01) -ARG0-> Mary",
    "  paid (pay.01) -ARG2-> dollars",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_sdp(tmp_path):
    path = _write_doc(tmp_path / "ref.SDP")
    assert _lines(path) == _EXPECTED


def test_gbk_sdp(tmp_path):
    document = (
        "1\t男孩\t男孩\tNN\t-\t-\t_\tARG0\tARG0\n"
        "2\t想\t想\tVV\t+\t+\t想.01\t_\t_\n"
        "3\t去\t去\tVV\t-\t+\t去.01\tARG1\t_\n"
        "4\t北京\t北京\tNR\t-\t-\t_\t_\tARG2\n"
        "5\t。\t。\tPU\t-\t-\t_\t_\t_\n"
    )
    path = tmp_path / "ref.sdp"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1] == "男孩 想 去 北京 。"
    assert lines[3] == "  想 (想.01) -ARG0-> 男孩"


def test_penman_shape_rejected(tmp_path):
    # 图式 PENMAN 形不是 SDP，整份拒绝。
    path = _write_doc(
        tmp_path / "ref.sdp",
        "# ::snt The boy wants to go.\n(w / want-01 :ARG0 (b / boy))\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "1\tJohn\tJohn\tNNP\t-\t-\t_\tARG0\n2\tgoes\tgo\tVBZ\t+\t+\tgo.01\t_\n"
    cases = {
        "empty.sdp": "",
        "comment.sdp": "# note\n" + good,
        "spaces.sdp": good.replace("\t", " "),
        "few-columns.sdp": "1\tJohn\tJohn\tNNP\t-\t-\n",
        "bad-id.sdp": good.replace("2\tgoes", "3\tgoes"),
        "zero-id.sdp": good.replace("1\tJohn", "0\tJohn"),
        "bad-top.sdp": good.replace("\t+\t+\t", "\t?\t+\t"),
        "bad-pred.sdp": good.replace("\t+\t+\t", "\t+\t?\t"),
        "no-top.sdp": good.replace("\t+\t+\t", "\t-\t+\t"),
        "no-predicate.sdp": good.replace("\t+\t+\tgo.01", "\t+\t-\t_"),
        "frame-missing.sdp": good.replace("go.01", "_"),
        "frame-on-nonpred.sdp": good.replace("_\tARG0", "john.01\tARG0"),
        "width-short.sdp": good.replace("\tARG0\n", "\n"),
        "width-long.sdp": good.replace("\tARG0\n", "\tARG0\tARG1\n"),
        "self-argument.sdp": good.replace("go.01\t_\n", "go.01\tARG0\n"),
        "bad-label.sdp": good.replace("ARG0", "0ARG"),
        "empty-cell.sdp": good.replace("\tJohn\tNNP", "\t\tNNP"),
        "space-in-form.sdp": good.replace("John\tJohn", "John Smith\tJohn"),
        "second-sentence-bad.sdp": good + "\n1\tMary\tMary\tNNP\t-\t-\t_\tARG0\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sdp")
    (folder / "3.sdp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sdp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.sdp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.sdp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sdp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.sdp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SDP .sdp" in usage_text("0.0.0")

    bad = tmp_path / "bad.sdp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SDP 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SDP" in decision.stderr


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


def test_text_dialog_sdp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.sdp")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.SDP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "SDP 语义依存标注 ref"
