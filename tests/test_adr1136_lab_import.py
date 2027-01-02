"""HTK 标签 .lab 导入（ADR-1136）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、
MLF .mlf（ADR-1122）、
CTM .ctm（ADR-1123）、
STM .stm（ADR-1124）、
RTTM .rttm（ADR-1126）、
UEM .uem（ADR-1127）、
TRN .trn（ADR-1128）、
TextGrid .textgrid
（ADR-1130）、EAF .eaf
（ADR-1131）、EXB .exb
（ADR-1132）、CHA .cha
（ADR-1133）、TRS .trs
（ADR-1134）与 ANVIL
.anvil（ADR-1135），唯
HTK 标签 .lab 全路不
认。严格对账单元：逐
行起/止/标签[辅标签]
（时间以 100ns 计）或
逐行单个标签，两形态
不混排，带时间时止不
早于起、段间不重叠；
形不符整份拒绝，标签
抽成单个纯文本 .txt
进同一缓存与文本预览
队列，不做对齐/识别；
顶层拖放/粘贴/命令行/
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
    "0 5000000 sil\n"
    "5000000 12500000 hello greeting\n"
    "13000000 20000000 world\n"
    "20000000 25000000 sil\n"
)
_EXPECTED = [
    "HTK 标签 ref",
    "[0.000–0.500] sil",
    "[0.500–1.250] hello（辅：greeting）",
    "[1.300–2.000] world",
    "[2.000–2.500] sil",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_labels(tmp_path):
    path = _write_doc(tmp_path / "ref.LAB")
    assert _lines(path) == _EXPECTED


def test_untimed_single_labels(tmp_path):
    path = _write_doc(tmp_path / "bare.lab", "sil\nhello\nworld\n")
    assert _lines(path) == ["HTK 标签 bare", "sil", "hello", "world"]


def test_gbk_lab(tmp_path):
    document = _DOCUMENT.replace("hello", "你好")
    path = tmp_path / "ref.lab"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "HTK 标签 ref"
    assert "[0.500–1.250] 你好（辅：greeting）" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.lab": "",
        "blank.lab": "\n\n",
        "two-fields.lab": "0 5000000\n",
        "words.lab": "hello world again\n",
        "mixed.lab": _DOCUMENT + "tail\n",
        "mixed-untimed.lab": "sil\n0 5000000 hello\n",
        "reversed.lab": _DOCUMENT.replace("12500000", "4000000"),
        "overlap.lab": _DOCUMENT.replace("13000000", "12000000"),
        "negative.lab": _DOCUMENT.replace("0 5000000", "-1 5000000"),
        "float-time.lab": _DOCUMENT.replace("12500000", "1.25"),
        "missing-label.lab": _DOCUMENT.replace("25000000 sil", "25000000"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.lab")
    (folder / "3.lab").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_lab_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.lab")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.lab")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_lab_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.lab")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "HTK 标签 .lab" in usage_text("0.0.0")

    bad = tmp_path / "bad.lab"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "HTK 标签里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个HTK 标签" in decision.stderr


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


def test_text_dialog_lab_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.lab")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.LAB")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
