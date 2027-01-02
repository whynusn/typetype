"""ARPA .arpa 导入（ADR-1121）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）
与 FSG .fsg
（ADR-1120），唯
SRILM/CMU Sphinx 共用
的 n 元语言模型 .arpa
全路不认。严格对账单
元：首行 \\data\\、
ngram K=条数 依次声明
1..N 阶、各阶
\\K-grams: 节条目数与
声明一致、条目「概率对
数 + K 个词 + 可选回
退」、高阶词出自 1 元
词表、同节不许重复、
\\end\\ 收尾；形不符整
份拒绝，模型抽成单个纯
文本 .txt 进同一缓存与
文本预览队列，不做识
别；顶层拖放/粘贴/命
令行/转发、文本对话
框、文件夹内成员都认；
压缩包内成员不递归。测
试数据手写同形结构（含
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


_BS = chr(92)
_DOCUMENT = (
    f"{_BS}data{_BS}\n"
    "ngram 1=4\n"
    "ngram 2=2\n"
    "\n"
    f"{_BS}1-grams:\n"
    "-99 <s> -0.1\n"
    "-1.0 open -0.2\n"
    "-1.5 file -0.3\n"
    "-0.5 </s>\n"
    "\n"
    f"{_BS}2-grams:\n"
    "-0.3 <s> open\n"
    "-0.4 open file\n"
    "\n"
    f"{_BS}end{_BS}\n"
)
_EXPECTED = [
    "ARPA 语言模型 model",
    "1 元组数 4",
    "2 元组数 2",
    "1 元组（概率对数 -99，回退 -0.1）: <s>",
    "1 元组（概率对数 -1.0，回退 -0.2）: open",
    "1 元组（概率对数 -1.5，回退 -0.3）: file",
    "1 元组（概率对数 -0.5）: </s>",
    "2 元组（概率对数 -0.3）: <s> open",
    "2 元组（概率对数 -0.4）: open file",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_model(tmp_path):
    path = _write_doc(tmp_path / "model.arpa")
    assert _lines(path) == _EXPECTED


def test_trigram_and_backoff(tmp_path):
    document = (
        f"{_BS}data{_BS}\n"
        "ngram 1=3\n"
        "ngram 2=1\n"
        "ngram 3=1\n"
        f"{_BS}1-grams:\n"
        "-1 a 0.5\n"
        "-2 b\n"
        "-3 c\n"
        f"{_BS}2-grams:\n"
        "-0.5 a b -1\n"
        f"{_BS}3-grams:\n"
        "-0.25 a b c\n"
        f"{_BS}end{_BS}\n"
    )
    path = _write_doc(tmp_path / "tri.arpa", document)
    assert _lines(path)[-3:] == [
        "1 元组（概率对数 -3）: c",
        "2 元组（概率对数 -0.5，回退 -1）: a b",
        "3 元组（概率对数 -0.25）: a b c",
    ]


def test_minimal_unigram(tmp_path):
    document = f"{_BS}data{_BS}\nngram 1=1\n{_BS}1-grams:\n0 hello\n{_BS}end{_BS}\n"
    path = _write_doc(tmp_path / "bare.arpa", document)
    assert _lines(path) == [
        "ARPA 语言模型 bare",
        "1 元组数 1",
        "1 元组（概率对数 0）: hello",
    ]


def test_gbk_arpa(tmp_path):
    document = _DOCUMENT.replace("-1.0 open", "-1.0 打开")
    document = document.replace("-0.3 <s> open", "-0.3 <s> 打开")
    document = document.replace("-0.4 open file", "-0.4 打开 file")
    path = tmp_path / "model.arpa"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "ARPA 语言模型 model"
    assert "1 元组（概率对数 -1.0，回退 -0.2）: 打开" in lines


_HEAD = f"{_BS}data{_BS}\nngram 1=2\n{_BS}1-grams:\n"
_ENTRY = "-1 hello\n-2 world\n"
_TAIL = f"{_BS}end{_BS}\n"
_GOOD = _HEAD + _ENTRY + _TAIL


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.arpa": "",
        "prose.arpa": "这不是 模型\nhello world\n",
        "no-data.arpa": _GOOD.split("\n", 1)[1],
        "no-end.arpa": _HEAD + _ENTRY,
        "trailing.arpa": _GOOD + "hello\n",
        "no-decl.arpa": f"{_BS}data{_BS}\n{_BS}1-grams:\n" + _ENTRY + _TAIL,
        "decl-skip.arpa": _GOOD.replace("ngram 1=2", "ngram 2=2"),
        "decl-zero.arpa": _GOOD.replace("ngram 1=2", "ngram 1=0"),
        "decl-leading-zero.arpa": _GOOD.replace("ngram 1=2", "ngram 1=02"),
        "decl-space.arpa": _GOOD.replace("ngram 1=2", "ngram 1 = 2"),
        "count-short.arpa": _GOOD.replace("ngram 1=2", "ngram 1=3"),
        "count-long.arpa": _GOOD.replace("ngram 1=2", "ngram 1=1"),
        "positive-log.arpa": _HEAD + "0.5 hello\n-2 world\n" + _TAIL,
        "log-too-low.arpa": _HEAD + "-101 hello\n-2 world\n" + _TAIL,
        "word-log.arpa": _HEAD + "high hello\n-2 world\n" + _TAIL,
        "dup-unigram.arpa": _HEAD + "-1 hello\n-2 hello\n" + _TAIL,
        "extra-field.arpa": _HEAD + "-1 hello -0.1 extra\n-2 world\n" + _TAIL,
        "missing-word.arpa": _HEAD + "-1\n-2 world\n" + _TAIL,
        "bad-backoff.arpa": _HEAD + "-1 hello high\n-2 world\n" + _TAIL,
        "section-order.arpa": (
            f"{_BS}data{_BS}\nngram 1=2\nngram 2=1\n"
            f"{_BS}2-grams:\n-0.5 hello world\n"
            f"{_BS}1-grams:\n" + _ENTRY + _TAIL
        ),
        "outside-vocab.arpa": (
            f"{_BS}data{_BS}\nngram 1=2\nngram 2=1\n"
            f"{_BS}1-grams:\n" + _ENTRY + f"{_BS}2-grams:\n"
            "-0.5 hello mars\n" + _TAIL
        ),
        "dup-bigram.arpa": (
            f"{_BS}data{_BS}\nngram 1=2\nngram 2=2\n"
            f"{_BS}1-grams:\n" + _ENTRY + f"{_BS}2-grams:\n"
            "-0.5 hello world\n-0.6 hello world\n" + _TAIL
        ),
        "bigram-one-word.arpa": (
            f"{_BS}data{_BS}\nngram 1=2\nngram 2=1\n"
            f"{_BS}1-grams:\n" + _ENTRY + f"{_BS}2-grams:\n"
            "-0.5 hello\n" + _TAIL
        ),
        "comment.arpa": _HEAD + "# 注释\n" + _ENTRY + _TAIL,
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.arpa")
    (folder / "3.arpa").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_arpa_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "model.arpa")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "model.arpa")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_arpa_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "model.arpa")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ARPA .arpa" in usage_text("0.0.0")

    bad = tmp_path / "bad.arpa"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ARPA里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ARPA" in decision.stderr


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


def test_text_dialog_arpa_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "model.arpa")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["model.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "model.ARPA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
