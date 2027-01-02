"""BIO .bio 导入（ADR-1158）。

盘点：标注族已认至
SDP，唯 BIO 序列标
注 .bio 全路不认。严
格对账单元：每行词元
两/三列、空行分句、
标签 O/B-/I- 加大写
类型、孤 I 与无 B-
片段整份拒绝；标注抽
成单个纯文本 .txt 进
同一缓存与文本预览队
列，不做实体分析；顶
层拖放/粘贴/命令行/
转发、文本对话框、文
件夹内成员都认；压缩
包内成员不递归。测试
数据手写同形结构（含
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


_DOCUMENT = (
    "-DOCSTART- -X- O\n"
    "\n"
    "John\tB-PER\n"
    "Smith\tI-PER\n"
    "lives\tO\n"
    "in\tO\n"
    "New\tB-LOC\n"
    "York\tI-LOC\n"
    ".\tO\n"
    "\n"
    "Mary B-PER\n"
    "paid O\n"
    "3 B-MONEY\n"
    "dollars I-MONEY\n"
    ". O\n"
)
_EXPECTED = [
    "BIO 序列标注 ref",
    "文档：-DOCSTART- -X- O",
    "John Smith lives in New York .",
    "  PER: John Smith",
    "  LOC: New York",
    "Mary paid 3 dollars .",
    "  PER: Mary",
    "  MONEY: 3 dollars",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_bio(tmp_path):
    path = _write_doc(tmp_path / "ref.BIO")
    assert _lines(path) == _EXPECTED


def test_gbk_bio(tmp_path):
    document = "小明\tB-PER\n去\tO\n北京\tB-LOC\n。\tO\n"
    path = tmp_path / "ref.bio"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1] == "小明 去 北京 。"
    assert lines[2] == "  PER: 小明"


def test_sdp_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "ref.bio",
        "1\tJohn\tJohn\tNNP\t-\t-\t_\tARG0\n2\tgoes\tgo\tVBZ\t+\t+\tgo.01\t_\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "John\tB-PER\ngoes\tO\n"
    cases = {
        "empty.bio": "",
        "comment.bio": "# note\n" + good,
        "one-column.bio": "John\n",
        "four-columns.bio": "John\tNNP\tNP\tB-PER\n",
        "width-mix.bio": good + "Mary\tNNP\tB-PER\n",
        "orphan-i.bio": "John\tI-PER\ngoes\tO\n",
        "mismatch-i.bio": "John\tB-PER\nSmith\tI-LOC\n",
        "no-span.bio": "John\tO\ngoes\tO\n",
        "lower-label.bio": "John\tB-per\ngoes\tO\n",
        "bare-label.bio": "John\tPER\ngoes\tO\n",
        "e-label.bio": "John\tE-PER\ngoes\tO\n",
        "empty-cell.bio": "John\t\tB-PER\n",
        "double-space.bio": "John  B-PER\n",
        "second-sentence-bad.bio": good + "\nMary\tI-PER\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.bio")
    (folder / "3.bio").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bio_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.bio")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.bio")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bio_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.bio")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "BIO .bio" in usage_text("0.0.0")

    bad = tmp_path / "bad.bio"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "BIO 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个BIO" in decision.stderr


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


def test_text_dialog_bio_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.bio")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.BIO")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "BIO 序列标注 ref"
