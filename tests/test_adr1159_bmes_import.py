"""BMES .bmes 导入（ADR-1159）。

盘点：标注族已认至
BIO，唯 BMES 序列标
注 .bmes 全路不认。严
格对账单元：每行词元
两/三列、空行分句、
标签 O 或 B/M/E/S
加可选大写类型（带类
型与裸标不混）、B 须
同类型 M*/E 收口、
孤 M/E 与句末未收口
整份拒绝；标注抽成单
个纯文本 .txt 进同一
缓存与文本预览队列，
不做实体分析；顶层拖
放/粘贴/命令行/转发、
文本对话框、文件夹内
成员都认；压缩包内成
员不递归。测试数据手
写同形结构（含 GBK）。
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
    "Smith\tE-PER\n"
    "lives\tO\n"
    "in\tO\n"
    "New\tB-LOC\n"
    "York\tM-LOC\n"
    "City\tE-LOC\n"
    ".\tO\n"
    "\n"
    "Mary S-PER\n"
    "paid O\n"
    "3 B-MONEY\n"
    "dollars E-MONEY\n"
    ". O\n"
)
_EXPECTED = [
    "BMES 序列标注 ref",
    "文档：-DOCSTART- -X- O",
    "John Smith lives in New York City .",
    "  PER: John Smith",
    "  LOC: New York City",
    "Mary paid 3 dollars .",
    "  PER: Mary",
    "  MONEY: 3 dollars",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_bmes(tmp_path):
    path = _write_doc(tmp_path / "ref.BMES")
    assert _lines(path) == _EXPECTED


def test_bare_bmes_segmentation(tmp_path):
    document = "我\tS\n爱\tS\n北\tB\n京\tE\n天\tB\n安\tM\n门\tE\n"
    path = _write_doc(tmp_path / "ref.bmes", document)
    lines = _lines(path)
    assert lines[1] == "我 爱 北 京 天 安 门"
    assert lines[2:] == ["  词: 我", "  词: 爱", "  词: 北 京", "  词: 天 安 门"]


def test_gbk_bmes(tmp_path):
    document = "小\tB-PER\n明\tE-PER\n去\tO\n北\tB-LOC\n京\tE-LOC\n。\tO\n"
    path = tmp_path / "ref.bmes"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1] == "小 明 去 北 京 。"
    assert lines[2] == "  PER: 小 明"


def test_bio_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "ref.bmes",
        "John\tB-PER\nSmith\tI-PER\ngoes\tO\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "John\tS-PER\ngoes\tO\n"
    cases = {
        "empty.bmes": "",
        "comment.bmes": "# note\n" + good,
        "one-column.bmes": "John\n",
        "four-columns.bmes": "John\tNNP\tNP\tS-PER\n",
        "width-mix.bmes": good + "Mary\tNNP\tS-PER\n",
        "orphan-m.bmes": "John\tM-PER\ngoes\tO\n",
        "orphan-e.bmes": "John\tE-PER\ngoes\tO\n",
        "mismatch-e.bmes": "John\tB-PER\nSmith\tE-LOC\n",
        "unclosed-o.bmes": "John\tB-PER\ngoes\tO\n",
        "unclosed-end.bmes": "John\tB-PER\nSmith\tM-PER\n",
        "nested-b.bmes": "John\tB-PER\nSmith\tB-PER\n",
        "s-inside.bmes": "John\tB-PER\nSmith\tS-PER\n",
        "typed-mix.bmes": "John\tS-PER\nSmith\tS\n",
        "no-span.bmes": "John\tO\ngoes\tO\n",
        "lower-label.bmes": "John\tS-per\ngoes\tO\n",
        "bare-label.bmes": "John\tPER\ngoes\tO\n",
        "empty-cell.bmes": "John\t\tS-PER\n",
        "double-space.bmes": "John  S-PER\n",
        "second-sentence-bad.bmes": good + "\nMary\tE-PER\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.bmes")
    (folder / "3.bmes").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bmes_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.bmes")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.bmes")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bmes_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.bmes")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "BMES .bmes" in usage_text("0.0.0")

    bad = tmp_path / "bad.bmes"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "BMES 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个BMES" in decision.stderr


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


def test_text_dialog_bmes_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.bmes")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.BMES")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "BMES 序列标注 ref"
