"""RTTM .rttm 导入（ADR-1126）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、
MLF .mlf（ADR-1122）、
CTM .ctm（ADR-1123）与
STM .stm（ADR-1124），
唯 NIST Rich
Transcription 时间标记
.rttm 全路不认。严格对
账单元：逐行「SPEAKER
录音 声道 起始秒 时长秒
<NA> <NA> 说话人 [置信
度] [前视秒]」，声道
1/2，;; 注释与空行忽
略，按录音/声道 ASCII
序与起始时间排序、重叠
允许，结束秒 Decimal
算出；形不符整份拒绝，
分段抽成单个纯文本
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
    ";; 示例说话人分段\n"
    "\n"
    "SPEAKER 20020305_1500 1 300.35 4.00 <NA> <NA> spk_f0004 <NA> <NA>\n"
    "SPEAKER 20020305_1500 1 305.00 1.50 <NA> <NA> spk_f0004 0.92 <NA>\n"
    "SPEAKER 20020305_1500 2 310.00 2.00 <NA> <NA> spk_m0010 <NA> 0.5\n"
)
_EXPECTED = [
    "NIST RTTM 说话人分段 ref",
    "录音 20020305_1500 声道 1",
    "分段（300.35–304.35 秒，说话人 spk_f0004）",
    "分段（305.00–306.5 秒，说话人 spk_f0004，置信度 0.92）",
    "录音 20020305_1500 声道 2",
    "分段（310.00–312 秒，说话人 spk_m0010）",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_segments(tmp_path):
    path = _write_doc(tmp_path / "ref.rttm")
    assert _lines(path) == _EXPECTED


def test_nine_fields_and_overlap(tmp_path):
    document = (
        "SPEAKER rec1 1 0 1.5 <NA> <NA> alice <NA>\n"
        "SPEAKER rec1 1 1 2 <NA> <NA> bob 1\n"
        "SPEAKER rec1 1 1 0.25 <NA> <NA> alice 0\n"
    )
    path = _write_doc(tmp_path / "plain.rttm", document)
    assert _lines(path)[1:] == [
        "录音 rec1 声道 1",
        "分段（0–1.5 秒，说话人 alice）",
        "分段（1–3 秒，说话人 bob，置信度 1）",
        "分段（1–1.25 秒，说话人 alice，置信度 0）",
    ]


def test_minimal_single_segment(tmp_path):
    path = _write_doc(
        tmp_path / "bare.rttm", "SPEAKER one 1 0 1 <NA> <NA> solo <NA> <NA>\n"
    )
    assert _lines(path) == [
        "NIST RTTM 说话人分段 bare",
        "录音 one 声道 1",
        "分段（0–1 秒，说话人 solo）",
    ]


def test_gbk_rttm(tmp_path):
    document = _DOCUMENT.replace("spk_f0004", "张小明")
    path = tmp_path / "ref.rttm"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "NIST RTTM 说话人分段 ref"
    assert any("说话人 张小明" in line for line in lines)


_GOOD = (
    "SPEAKER 7654 1 0 1 <NA> <NA> alice <NA> <NA>\n"
    "SPEAKER 7654 1 1 1 <NA> <NA> alice <NA> <NA>\n"
)


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.rttm": "",
        "comment-only.rttm": ";; 只有注释\n\n",
        "prose.rttm": "这不是 分段\nhello world\n",
        "eight-fields.rttm": "SPEAKER 7654 1 0 1 <NA> <NA> alice\n",
        "eleven-fields.rttm": _GOOD.strip() + " extra\n",
        "lexeme.rttm": "LEXEME 7654 1 0 1 hello <NA> alice <NA> <NA>\n",
        "lower-kind.rttm": "speaker 7654 1 0 1 <NA> <NA> alice <NA> <NA>\n",
        "bad-channel.rttm": "SPEAKER 7654 3 0 1 <NA> <NA> alice <NA> <NA>\n",
        "letter-channel.rttm": "SPEAKER 7654 A 0 1 <NA> <NA> alice <NA> <NA>\n",
        "path-rec.rttm": "SPEAKER a/b 1 0 1 <NA> <NA> alice <NA> <NA>\n",
        "path-speaker.rttm": "SPEAKER 7654 1 0 1 <NA> <NA> a/b <NA> <NA>\n",
        "na-rec.rttm": "SPEAKER <NA> 1 0 1 <NA> <NA> alice <NA> <NA>\n",
        "na-speaker.rttm": "SPEAKER 7654 1 0 1 <NA> <NA> <NA> <NA> <NA>\n",
        "ortho.rttm": "SPEAKER 7654 1 0 1 hello <NA> alice <NA> <NA>\n",
        "spk-type.rttm": "SPEAKER 7654 1 0 1 <NA> male alice <NA> <NA>\n",
        "negative-onset.rttm": "SPEAKER 7654 1 -1 1 <NA> <NA> alice <NA> <NA>\n",
        "leading-zero.rttm": "SPEAKER 7654 1 01.0 1 <NA> <NA> alice <NA> <NA>\n",
        "dot-onset.rttm": "SPEAKER 7654 1 .5 1 <NA> <NA> alice <NA> <NA>\n",
        "trailing-dot.rttm": "SPEAKER 7654 1 1. 1 <NA> <NA> alice <NA> <NA>\n",
        "exp-onset.rttm": "SPEAKER 7654 1 1e3 1 <NA> <NA> alice <NA> <NA>\n",
        "zero-duration.rttm": "SPEAKER 7654 1 0 0 <NA> <NA> alice <NA> <NA>\n",
        "conf-over.rttm": "SPEAKER 7654 1 0 1 <NA> <NA> alice 1.5 <NA>\n",
        "conf-word.rttm": "SPEAKER 7654 1 0 1 <NA> <NA> alice high <NA>\n",
        "lookahead-neg.rttm": "SPEAKER 7654 1 0 1 <NA> <NA> alice <NA> -1\n",
        "onset-order.rttm": (
            "SPEAKER 7654 1 2 1 <NA> <NA> alice <NA> <NA>\n"
            "SPEAKER 7654 1 1 1 <NA> <NA> alice <NA> <NA>\n"
        ),
        "channel-order.rttm": (
            "SPEAKER 7654 2 0 1 <NA> <NA> alice <NA> <NA>\n"
            "SPEAKER 7654 1 0 1 <NA> <NA> alice <NA> <NA>\n"
        ),
        "rec-order.rttm": (
            "SPEAKER b 1 0 1 <NA> <NA> alice <NA> <NA>\n"
            "SPEAKER a 1 0 1 <NA> <NA> alice <NA> <NA>\n"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.rttm")
    (folder / "3.rttm").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_rttm_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.rttm")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.rttm")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_rttm_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.rttm")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "RTTM .rttm" in usage_text("0.0.0")

    bad = tmp_path / "bad.rttm"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "RTTM里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个RTTM" in decision.stderr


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


def test_text_dialog_rttm_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.rttm")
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
    path = _write_doc(tmp_path / "ref.RTTM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
