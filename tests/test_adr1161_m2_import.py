"""M2 .m2 导入（ADR-1161）。

盘点：标注族已认至
CoNLL-2002，唯语法纠
错编辑标注 .m2 全路不
认。严格对账单元：空
行分块、S 行分词原句、
A 行六字段编辑、noop
独占无编辑块、同标注
者编辑不重叠、全文至
少一处真编辑；标注抽
成单个纯文本 .txt 进
同一缓存与文本预览队
列，不做纠错分析；顶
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
    "S I has a apple .\n"
    "A 1 2|||R:VERB:SVA|||have|||REQUIRED|||-NONE-|||0\n"
    "A 2 3|||R:DET|||an|||REQUIRED|||-NONE-|||0\n"
    "\n"
    "S She goes to school yesterday .\n"
    "A 1 2|||R:VERB:TENSE|||went|||REQUIRED|||-NONE-|||0\n"
    "A 4 4|||M:PREP|||on|||OPTIONAL|||-NONE-|||1\n"
    "\n"
    "S This sentence is fine .\n"
    "A -1 -1|||noop|||-NONE-|||REQUIRED|||-NONE-|||0\n"
)
_EXPECTED = [
    "M2 标注句 ref",
    "I has a apple .",
    "  R:VERB:SVA（标注者 0）: has → have",
    "  R:DET（标注者 0）: a → an",
    "She goes to school yesterday .",
    "  R:VERB:TENSE（标注者 0）: goes → went",
    "  M:PREP（标注者 1）: ∅ → on",
    "This sentence is fine .",
    "  noop（标注者 0）",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_m2(tmp_path):
    path = _write_doc(tmp_path / "ref.M2")
    assert _lines(path) == _EXPECTED


def test_deletion_and_multi_token_correction(tmp_path):
    document = (
        "S I very like it a lot .\n"
        "A 1 2|||U:ADV||||||REQUIRED|||-NONE-|||0\n"
        "A 4 6|||R:OTHER|||very much|||REQUIRED|||-NONE-|||0\n"
    )
    path = _write_doc(tmp_path / "ref.m2", document)
    lines = _lines(path)
    assert lines[1] == "I very like it a lot ."
    assert lines[2:] == [
        "  U:ADV（标注者 0）: very → ∅",
        "  R:OTHER（标注者 0）: a lot → very much",
    ]


def test_gbk_m2(tmp_path):
    document = "S 我 去 学校 昨天 。\nA 3 4|||R:OTHER|||前天|||REQUIRED|||-NONE-|||0\n"
    path = tmp_path / "ref.m2"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[1] == "我 去 学校 昨天 。"
    assert lines[2:] == ["  R:OTHER（标注者 0）: 昨天 → 前天"]


def test_sequence_label_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "ref.m2",
        "John B-PER\nSmith I-PER\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = "S I has it .\nA 1 2|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n"
    cases = {
        "empty.m2": "",
        "comment.m2": "# note\n" + good,
        "no-edit.m2": "S I have it .\n",
        "only-noop.m2": (
            "S I have it .\nA -1 -1|||noop|||-NONE-|||REQUIRED|||-NONE-|||0\n"
        ),
        "edit-before-sentence.m2": ("A 0 1|||R:DET|||a|||REQUIRED|||-NONE-|||0\n"),
        "five-fields.m2": "S I has it .\nA 1 2|||R:VERB|||have|||REQUIRED|||0\n",
        "bad-span.m2": "S I has it .\nA x 2|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n",
        "span-out-of-range.m2": (
            "S I has it .\nA 1 9|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n"
        ),
        "span-reversed.m2": (
            "S I has it .\nA 2 1|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n"
        ),
        "empty-insertion.m2": (
            "S I has it .\nA 1 1|||M:DET||||||REQUIRED|||-NONE-|||0\n"
        ),
        "overlap.m2": (
            "S I has a apple .\n"
            "A 1 3|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n"
            "A 2 3|||R:DET|||an|||REQUIRED|||-NONE-|||0\n"
        ),
        "noop-mixed.m2": (
            "S I has it .\n"
            "A -1 -1|||noop|||-NONE-|||REQUIRED|||-NONE-|||0\n"
            "A 1 2|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n"
        ),
        "noop-bad-span.m2": (
            "S I has it .\nA 0 1|||noop|||-NONE-|||REQUIRED|||-NONE-|||0\n" + good
        ),
        "bad-required.m2": (
            "S I has it .\nA 1 2|||R:VERB|||have|||MAYBE|||-NONE-|||0\n"
        ),
        "bad-comment.m2": (
            "S I has it .\nA 1 2|||R:VERB|||have|||REQUIRED|||note|||0\n"
        ),
        "bad-annotator.m2": (
            "S I has it .\nA 1 2|||R:VERB|||have|||REQUIRED|||-NONE-|||-1\n"
        ),
        "bad-type.m2": "S I has it .\nA 1 2|||R VERB|||have|||REQUIRED|||-NONE-|||0\n",
        "double-space-sentence.m2": (
            "S I  has it .\nA 1 2|||R:VERB|||have|||REQUIRED|||-NONE-|||0\n"
        ),
        "second-block-bad.m2": good + "\nS Broken here .\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.m2")
    (folder / "3.m2").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_m2_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.m2")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.m2")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_m2_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.m2")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "M2 .m2" in usage_text("0.0.0")

    bad = tmp_path / "bad.m2"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "M2 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个M2" in decision.stderr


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


def test_text_dialog_m2_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.m2")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.M2")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "M2 标注句 ref"
