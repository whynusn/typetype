"""CTM .ctm 导入（ADR-1123）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）
与 MLF .mlf
（ADR-1122），唯 NIST
sclite 时间标记转写
.ctm 全路不认。严格对
账单元：逐行「录音 声
道 起始秒 时长秒 词
[置信度]」，声道 A/B
或 1/2，;; 注释与空
行忽略，按录音/声道
ASCII 序与起始时间排
序、同声道词不重叠，
<ALT_BEGIN>/<ALT>/
<ALT_END> 备选扩展至
少两条备选；形不符整
份拒绝，转写抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做评分；顶层拖放/粘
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
    ";; 示例转写\n"
    "\n"
    "7654 A 11.34 0.2 YES -6.763\n"
    "7654 A 12.00 0.34 YOU\n"
    "7654 A * * <ALT_BEGIN>\n"
    "7654 A 12.34 0.3 UM 0.9\n"
    "7654 A * * <ALT>\n"
    "7654 A 12.34 0.3 UH\n"
    "7654 A * * <ALT_END>\n"
    "7654 A 13.30 0.5 CAN 2.806418\n"
    "7654 B 1.34 0.2 I\n"
)
_EXPECTED = [
    "NIST CTM 时间标记转写 hyp",
    "录音 7654 声道 A",
    "词（11.34 秒起，时长 0.2 秒，置信度 -6.763）: YES",
    "词（12.00 秒起，时长 0.34 秒）: YOU",
    "备选转写开始",
    "词（12.34 秒起，时长 0.3 秒，置信度 0.9）: UM",
    "备选转写分隔",
    "词（12.34 秒起，时长 0.3 秒）: UH",
    "备选转写结束",
    "词（13.30 秒起，时长 0.5 秒，置信度 2.806418）: CAN",
    "录音 7654 声道 B",
    "词（1.34 秒起，时长 0.2 秒）: I",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_transcript(tmp_path):
    path = _write_doc(tmp_path / "hyp.ctm")
    assert _lines(path) == _EXPECTED


def test_numeric_channel_empty_alt_and_conf_bounds(tmp_path):
    document = (
        "rec1 1 0 0.5 first -100000\n"
        "rec1 1 * * <ALT_BEGIN>\n"
        "rec1 1 0.5 0.5 maybe\n"
        "rec1 1 * * <ALT>\n"
        "rec1 1 * * <ALT_END>\n"
        "rec1 2 0 1 second 100000\n"
    )
    path = _write_doc(tmp_path / "num.ctm", document)
    assert _lines(path)[1:] == [
        "录音 rec1 声道 1",
        "词（0 秒起，时长 0.5 秒，置信度 -100000）: first",
        "备选转写开始",
        "词（0.5 秒起，时长 0.5 秒）: maybe",
        "备选转写分隔",
        "备选转写结束",
        "录音 rec1 声道 2",
        "词（0 秒起，时长 1 秒，置信度 100000）: second",
    ]


def test_minimal_single_word(tmp_path):
    path = _write_doc(tmp_path / "bare.ctm", "one A 0 1 hello\n")
    assert _lines(path) == [
        "NIST CTM 时间标记转写 bare",
        "录音 one 声道 A",
        "词（0 秒起，时长 1 秒）: hello",
    ]


def test_gbk_ctm(tmp_path):
    document = _DOCUMENT.replace(" YOU\n", " 打开\n")
    path = tmp_path / "hyp.ctm"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "NIST CTM 时间标记转写 hyp"
    assert "词（12.00 秒起，时长 0.34 秒）: 打开" in lines


_GOOD = "7654 A 0 1 hello\n7654 A 1 1 world\n"
_ALT = (
    "7654 A * * <ALT_BEGIN>\n"
    "7654 A 2 1 um\n"
    "7654 A * * <ALT>\n"
    "7654 A 2 1 uh\n"
    "7654 A * * <ALT_END>\n"
)


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.ctm": "",
        "comment-only.ctm": ";; 只有注释\n\n",
        "prose.ctm": "这不是 转写\nhello world\n",
        "four-fields.ctm": "7654 A 0 1\n",
        "seven-fields.ctm": "7654 A 0 1 hello 0.5 extra\n",
        "bad-channel.ctm": "7654 C 0 1 hello\n",
        "lower-channel.ctm": "7654 a 0 1 hello\n",
        "path-rec.ctm": "a/b A 0 1 hello\n",
        "negative-begin.ctm": "7654 A -1 1 hello\n",
        "leading-zero.ctm": "7654 A 01.0 1 hello\n",
        "dot-begin.ctm": "7654 A .5 1 hello\n",
        "trailing-dot.ctm": "7654 A 1. 1 hello\n",
        "exp-begin.ctm": "7654 A 1e3 1 hello\n",
        "zero-dur.ctm": "7654 A 0 0 hello\n",
        "negative-dur.ctm": "7654 A 0 -1 hello\n",
        "overlap.ctm": "7654 A 0 1.5 hello\n7654 A 1 1 world\n",
        "channel-order.ctm": "7654 B 0 1 hello\n7654 A 0 1 world\n",
        "rec-order.ctm": "b A 0 1 hello\na A 0 1 world\n",
        "word-conf.ctm": "7654 A 0 1 hello high\n",
        "conf-too-high.ctm": "7654 A 0 1 hello 100001\n",
        "conf-too-low.ctm": "7654 A 0 1 hello -100001\n",
        "alt-no-end.ctm": _GOOD + _ALT.rsplit("7654", 1)[0],
        "alt-single.ctm": _GOOD + "7654 A * * <ALT_BEGIN>\n7654 A 2 1 um\n"
        "7654 A * * <ALT_END>\n",
        "alt-sep-outside.ctm": _GOOD + "7654 A * * <ALT>\n",
        "alt-end-outside.ctm": _GOOD + "7654 A * * <ALT_END>\n",
        "alt-nested.ctm": _GOOD + "7654 A * * <ALT_BEGIN>\n7654 A * * <ALT_BEGIN>\n",
        "alt-numeric-time.ctm": _GOOD + "7654 A 2 1 <ALT_BEGIN>\n",
        "alt-with-conf.ctm": _GOOD + "7654 A * * <ALT_BEGIN> 0.5\n",
        "alt-across-groups.ctm": _GOOD + "7654 A * * <ALT_BEGIN>\n7654 B 2 1 um\n",
        "after-alt-overlap.ctm": _GOOD + _ALT + "7654 A 2.5 1 next\n",
        "alt-before-base.ctm": _GOOD + "7654 A * * <ALT_BEGIN>\n"
        "7654 A 2 1 um\n7654 A * * <ALT>\n7654 A 1.5 1 uh\n"
        "7654 A * * <ALT_END>\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ctm")
    (folder / "3.ctm").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ctm_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "hyp.ctm")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "hyp.ctm")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ctm_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "hyp.ctm")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CTM .ctm" in usage_text("0.0.0")

    bad = tmp_path / "bad.ctm"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CTM里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CTM" in decision.stderr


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


def test_text_dialog_ctm_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "hyp.ctm")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["hyp.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "hyp.CTM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
