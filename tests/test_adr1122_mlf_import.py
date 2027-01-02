"""MLF .mlf 导入（ADR-1122）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）与
ARPA .arpa
（ADR-1121），唯 HTK
主标注文件 .mlf 全路不
认。严格对账单元：首行
#!MLF!#、逐条引号标注
文件名 + 标注行 + 单独
一行「.」收尾，标注行
或为单个标签、或为「起
止 标签 [对数似然]」，
同条不许混形、标注文件
名不许重复；形不符整份
拒绝，标注抽成单个纯文
本 .txt 进同一缓存与文
本预览队列，不做识别；
顶层拖放/粘贴/命令行/
转发、文本对话框、文件
夹内成员都认；压缩包内
成员不递归。测试数据手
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
    "#!MLF!#\n"
    '"*/sample.lab"\n'
    "0 1000000 sil\n"
    "1000000 3000000 open -12.5\n"
    "3000000 5000000 file\n"
    "5000000 6000000 sil\n"
    ".\n"
    '"*/other.lab"\n'
    "hello\n"
    "world\n"
    ".\n"
)
_EXPECTED = [
    "HTK 主标注文件 labels",
    "标注文件 */sample.lab",
    "标注（0–1000000）: sil",
    "标注（1000000–3000000，对数似然 -12.5）: open",
    "标注（3000000–5000000）: file",
    "标注（5000000–6000000）: sil",
    "标注文件 */other.lab",
    "标注: hello",
    "标注: world",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_labels(tmp_path):
    path = _write_doc(tmp_path / "labels.mlf")
    assert _lines(path) == _EXPECTED


def test_gap_and_score_bounds(tmp_path):
    document = '#!MLF!#\n"a.rec"\n0 10 first -100000\n20 30 second 0\n.\n'
    path = _write_doc(tmp_path / "gap.mlf", document)
    assert _lines(path)[1:] == [
        "标注文件 a.rec",
        "标注（0–10，对数似然 -100000）: first",
        "标注（20–30，对数似然 0）: second",
    ]


def test_minimal_single_label(tmp_path):
    document = '#!MLF!#\n"one.lab"\nhello\n.\n'
    path = _write_doc(tmp_path / "bare.mlf", document)
    assert _lines(path) == [
        "HTK 主标注文件 bare",
        "标注文件 one.lab",
        "标注: hello",
    ]


def test_gbk_mlf(tmp_path):
    document = _DOCUMENT.replace(" open ", " 打开 ")
    path = tmp_path / "labels.mlf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "HTK 主标注文件 labels"
    assert "标注（1000000–3000000，对数似然 -12.5）: 打开" in lines


_HEAD = '#!MLF!#\n"a.lab"\n'
_ENTRY = "0 10 hello\n10 20 world\n"
_GOOD = _HEAD + _ENTRY + ".\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.mlf": "",
        "prose.mlf": "这不是 标注\nhello world\n",
        "no-header.mlf": _GOOD.split("\n", 1)[1],
        "header-variant.mlf": _GOOD.replace("#!MLF!#", "#!MLF!# extra"),
        "no-terminator.mlf": _HEAD + _ENTRY,
        "trailing.mlf": _GOOD + "hello\n",
        "unquoted-name.mlf": "#!MLF!#\na.lab\n" + _ENTRY + ".\n",
        "empty-name.mlf": '#!MLF!#\n""\n' + _ENTRY + ".\n",
        "space-name.mlf": '#!MLF!#\n"a b.lab"\n' + _ENTRY + ".\n",
        "dup-entry.mlf": _GOOD + '"a.lab"\nhello\n.\n',
        "empty-entry.mlf": _HEAD + ".\n",
        "mixed-labels.mlf": _HEAD + "hello\n10 20 world\n.\n",
        "mixed-labels-rev.mlf": _HEAD + "0 10 hello\nworld\n.\n",
        "two-tokens.mlf": _HEAD + "0 hello\n.\n",
        "five-tokens.mlf": _HEAD + "0 10 hello -1 extra\n.\n",
        "negative-time.mlf": _HEAD + "-1 10 hello\n.\n",
        "float-time.mlf": _HEAD + "0.0 10 hello\n.\n",
        "leading-zero-time.mlf": _HEAD + "00 10 hello\n.\n",
        "zero-length.mlf": _HEAD + "10 10 hello\n.\n",
        "reversed-time.mlf": _HEAD + "20 10 hello\n.\n",
        "overlap.mlf": _HEAD + "0 15 hello\n10 20 world\n.\n",
        "positive-score.mlf": _HEAD + "0 10 hello 1.5\n.\n",
        "score-too-low.mlf": _HEAD + "0 10 hello -100001\n.\n",
        "word-score.mlf": _HEAD + "0 10 hello high\n.\n",
        "quoted-label.mlf": _HEAD + '0 10 "hello"\n.\n',
        "comment.mlf": _HEAD + "# 注释\n" + _ENTRY + ".\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.mlf")
    (folder / "3.mlf").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_mlf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "labels.mlf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "labels.mlf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_mlf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "labels.mlf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MLF .mlf" in usage_text("0.0.0")

    bad = tmp_path / "bad.mlf"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MLF里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MLF" in decision.stderr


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


def test_text_dialog_mlf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "labels.mlf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["labels.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "labels.MLF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
