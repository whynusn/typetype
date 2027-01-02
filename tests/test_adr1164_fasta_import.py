"""FASTA .fasta 导入（ADR-1164）。

盘点：标注族已认至
PubTator，唯 FASTA
序列 .fasta 全路不
认。严格对账单元：每
条记录以 >标识 可选
说明起头、之后至少一
行序列、序列行只含字
母与连字符缺口及末尾
星号、空行与注释行整
份拒绝；抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，序列拼
接按 60 字折行，不做
比对；顶层拖放/粘贴/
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


_DOCUMENT = (
    ">seq1 human BRCA1 fragment\n"
    "ACGTACGTAC\n"
    "GTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGT\n"
    ">sp|P38398|BRCA1_HUMAN\n"
    "MDLSALRVEEVQNVINAMQKILECPICLELIKEPVSTKCDHIFCKFCMLKLLNQKKGPSQ\n"
    "CPLCKNDITKRSLQESTRFSQLVEELLKII-\n"
    ">seq3\n"
    "MKTAYIAKQRQISFVKSHFSRQDILDLWIYHTQGYFP*\n"
)
_EXPECTED = [
    "FASTA 序列句 ref",
    "seq1 human BRCA1 fragment",
    "ACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGTACGT",
    "ACGTACGT",
    "sp|P38398|BRCA1_HUMAN",
    "MDLSALRVEEVQNVINAMQKILECPICLELIKEPVSTKCDHIFCKFCMLKLLNQKKGPSQ",
    "CPLCKNDITKRSLQESTRFSQLVEELLKII-",
    "seq3",
    "MKTAYIAKQRQISFVKSHFSRQDILDLWIYHTQGYFP*",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_fasta(tmp_path):
    path = _write_doc(tmp_path / "ref.FASTA")
    assert _lines(path) == _EXPECTED


def test_single_record_no_description(tmp_path):
    path = _write_doc(tmp_path / "ref.fasta", ">only\nACGT\n")
    assert _lines(path)[1:] == ["only", "ACGT"]


def test_gbk_fasta(tmp_path):
    document = ">seq1 蛋白片段\nACGTACGT\n"
    path = tmp_path / "ref.fasta"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path)[1:] == ["seq1 蛋白片段", "ACGTACGT"]


def test_pubtator_shape_rejected(tmp_path):
    path = _write_doc(tmp_path / "ref.fasta", "999|t|Only a title\n")
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = ">seq1 desc\nACGTACGT\n"
    cases = {
        "empty.fasta": "",
        "no-header.fasta": "ACGTACGT\n",
        "no-sequence.fasta": ">seq1 desc\n",
        "second-no-sequence.fasta": good + ">seq2\n",
        "blank-line.fasta": good + "\n>seq2\nACGT\n",
        "comment.fasta": "; note\n" + good,
        "bad-id.fasta": "> seq1\nACGT\n",
        "empty-id.fasta": ">\nACGT\n",
        "double-space-desc.fasta": ">seq1  desc\nACGT\n",
        "trailing-space-desc.fasta": ">seq1 desc \nACGT\n",
        "digit-sequence.fasta": ">seq1\nACGT123\n",
        "space-sequence.fasta": ">seq1\nACGT ACGT\n",
        "gap-only.fasta": ">seq1\n----\n",
        "inner-star.fasta": ">seq1\nAC*GT\n",
        "second-doc-bad.fasta": good + ">seq2\nACGT 1\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.fasta")
    (folder / "3.fasta").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_fasta_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.fasta")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.fasta")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_fasta_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.fasta")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FASTA .fasta" in usage_text("0.0.0")

    bad = tmp_path / "bad.fasta"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FASTA 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FASTA" in decision.stderr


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


def test_text_dialog_fasta_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.fasta")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.FASTA", ">only\nACGT\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "FASTA 序列句 ref"
