"""STM .stm 导入（ADR-1124）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、
MLF .mlf（ADR-1122）与
CTM .ctm（ADR-1123），
唯 NIST sclite 分段标记
转写 .stm 全路不认。严
格对账单元：逐行「录音
声道 说话人 起始秒 结束
秒 [<标签,...>] 转写」，
声道 A/B 或 1/2，;; 注
释与空行忽略，按录音/
声道 ASCII 序与起始时
间排序，标签集可省、转
写内 ALT 备选至少两条
且闭合；形不符整份拒
绝，转写抽成单个纯文本
.txt 进同一缓存与文本
预览队列，不做评分；顶
层拖放/粘贴/命令行/转
发、文本对话框、文件夹
内成员都认；压缩包内成
员不递归。测试数据手写
同形结构（含 GBK）。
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
    ";; 示例分段转写\n"
    "\n"
    "20020305_1500 1 spk_f0004 300.35 304.35 <o,female> uh-huh yes\n"
    "20020305_1500 1 spk_f0004 305.00 306.50 <o,female> "
    "<ALT_BEGIN> um <ALT> uh <ALT_END> okay\n"
    "20020305_1500 2 spk_m0010 310.00 312.00 <m,male> right\n"
)
_EXPECTED = [
    "NIST STM 分段转写 ref",
    "录音 20020305_1500 声道 1",
    "分段（300.35–304.35 秒，说话人 spk_f0004，标签 o/female）: uh-huh yes",
    "分段（305.00–306.50 秒，说话人 spk_f0004，标签 o/female）: "
    "<ALT_BEGIN> um <ALT> uh <ALT_END> okay",
    "录音 20020305_1500 声道 2",
    "分段（310.00–312.00 秒，说话人 spk_m0010，标签 m/male）: right",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_transcript(tmp_path):
    path = _write_doc(tmp_path / "ref.stm")
    assert _lines(path) == _EXPECTED


def test_letter_channel_no_labels_and_ignore_segment(tmp_path):
    document = (
        "rec1 A alice 0 1.5 hello there\n"
        "rec1 A ignore_time_segment_in_scoring 1.5 2 <> "
        "ignore_time_segment_in_scoring\n"
        "rec1 B bob 0 1 hi\n"
    )
    path = _write_doc(tmp_path / "plain.stm", document)
    assert _lines(path)[1:] == [
        "录音 rec1 声道 A",
        "分段（0–1.5 秒，说话人 alice）: hello there",
        "分段（1.5–2 秒，说话人 ignore_time_segment_in_scoring）: "
        "ignore_time_segment_in_scoring",
        "录音 rec1 声道 B",
        "分段（0–1 秒，说话人 bob）: hi",
    ]


def test_minimal_single_segment(tmp_path):
    path = _write_doc(tmp_path / "bare.stm", "one A solo 0 1 hello\n")
    assert _lines(path) == [
        "NIST STM 分段转写 bare",
        "录音 one 声道 A",
        "分段（0–1 秒，说话人 solo）: hello",
    ]


def test_gbk_stm(tmp_path):
    document = _DOCUMENT.replace(" uh-huh yes\n", " 打开 浏览器\n")
    path = tmp_path / "ref.stm"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "NIST STM 分段转写 ref"
    assert any("打开 浏览器" in line for line in lines)


_GOOD = "7654 A alice 0 1 hello\n7654 A alice 1 2 world\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.stm": "",
        "comment-only.stm": ";; 只有注释\n\n",
        "prose.stm": "这不是 转写\nhello world\n",
        "five-fields.stm": "7654 A alice 0 1\n",
        "labels-no-transcript.stm": "7654 A alice 0 1 <o,female>\n",
        "bad-channel.stm": "7654 C alice 0 1 hello\n",
        "lower-channel.stm": "7654 a alice 0 1 hello\n",
        "path-rec.stm": "a/b A alice 0 1 hello\n",
        "path-speaker.stm": "7654 A a/b 0 1 hello\n",
        "negative-begin.stm": "7654 A alice -1 1 hello\n",
        "leading-zero.stm": "7654 A alice 01.0 2 hello\n",
        "dot-begin.stm": "7654 A alice .5 1 hello\n",
        "trailing-dot.stm": "7654 A alice 1. 2 hello\n",
        "exp-begin.stm": "7654 A alice 1e3 2000 hello\n",
        "end-eq-begin.stm": "7654 A alice 1 1 hello\n",
        "end-before-begin.stm": "7654 A alice 2 1 hello\n",
        "begin-order.stm": "7654 A alice 2 3 hello\n7654 A alice 1 2 world\n",
        "channel-order.stm": "7654 B alice 0 1 hello\n7654 A alice 0 1 world\n",
        "rec-order.stm": "b A alice 0 1 hello\na A alice 0 1 world\n",
        "bad-labels.stm": "7654 A alice 0 1 <o,,female> hello\n",
        "alt-no-end.stm": _GOOD + "7654 A alice 2 3 <ALT_BEGIN> um <ALT> uh\n",
        "alt-single.stm": _GOOD + "7654 A alice 2 3 <ALT_BEGIN> um <ALT_END>\n",
        "alt-sep-outside.stm": _GOOD + "7654 A alice 2 3 um <ALT> uh\n",
        "alt-end-outside.stm": _GOOD + "7654 A alice 2 3 um <ALT_END>\n",
        "alt-nested.stm": _GOOD
        + "7654 A alice 2 3 <ALT_BEGIN> <ALT_BEGIN> um <ALT> uh <ALT_END>\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.stm")
    (folder / "3.stm").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_stm_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.stm")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.stm")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_stm_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.stm")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "STM .stm" in usage_text("0.0.0")

    bad = tmp_path / "bad.stm"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "STM里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个STM" in decision.stderr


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


def test_text_dialog_stm_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.stm")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.STM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
