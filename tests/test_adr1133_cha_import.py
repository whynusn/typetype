"""CHA .cha 导入（ADR-1133）。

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
（ADR-1131）与 EXB .exb
（ADR-1132），唯
CHILDES/CLAN 的 CHAT
转写 .cha 全路不认。严
格对账单元：@Begin/
@End 头尾、参与者表、
@ID 身份行、*XXX 主层
话语、%xxx 依赖层注
释，代码唯一与引用逐
项核对，依赖层不得悬
空；形不符整份拒绝，
话语抽成单个纯文本
.txt 进同一缓存与文本
预览队列，不做媒体播
放；顶层拖放/粘贴/命
令行/转发、文本对话
框、文件夹内成员都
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
    "@UTF8\n"
    "@Begin\n"
    "@Languages:\teng\n"
    "@Participants:\tCHI Target_Child, MOT Mother\n"
    "@ID:\teng|demo|CHI|2;06.||||Target_Child||\n"
    "@ID:\teng|demo|MOT|||||Mother||\n"
    "@Media:\tdemo, audio\n"
    "*CHI:\thello world . " + chr(0x15) + "0_500" + chr(0x15) + "\n"
    "%mor:\tco|hello n|world .\n"
    "*MOT:\tthank you .\n"
    "\tvery much .\n"
    "@Comment:\tgreeting\n"
    "@End\n"
)
_EXPECTED = [
    "CHAT CHA 转写 ref",
    "参与者 CHI Target_Child、MOT Mother",
    "CHI（Target_Child）：hello world .",
    "  %mor：co|hello n|world .",
    "MOT（Mother）：thank you . very much .",
    "注（Comment）：greeting",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_transcription(tmp_path):
    path = _write_doc(tmp_path / "ref.CHA")
    assert _lines(path) == _EXPECTED


def test_minimal_no_utf8(tmp_path):
    document = "@Begin\n@Participants:\tCHI Target_Child\n*CHI:\tone .\n@End\n"
    path = _write_doc(tmp_path / "bare.cha", document)
    assert _lines(path) == [
        "CHAT CHA 转写 bare",
        "参与者 CHI Target_Child",
        "CHI（Target_Child）：one .",
    ]


def test_gbk_cha(tmp_path):
    document = _DOCUMENT.replace("hello world", "你好 世界")
    path = tmp_path / "ref.cha"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CHAT CHA 转写 ref"
    assert "CHI（Target_Child）：你好 世界 ." in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.cha": "",
        "not-cha.cha": "hello\n",
        "no-begin.cha": _DOCUMENT.replace("@Begin\n", ""),
        "no-end.cha": _DOCUMENT.replace("@End\n", ""),
        "dup-participant.cha": _DOCUMENT.replace("MOT Mother", "CHI Mother"),
        "unknown-speaker.cha": _DOCUMENT.replace("*MOT:", "*FAT:"),
        "orphan-dependent.cha": _DOCUMENT.replace("*CHI:", "%act:\twaves\n*CHI:"),
        "bad-id-code.cha": _DOCUMENT.replace("eng|demo|MOT|", "eng|demo|FAT|"),
        "dup-id.cha": _DOCUMENT.replace("eng|demo|MOT|", "eng|demo|CHI|"),
        "bullet-reversed.cha": _DOCUMENT.replace("0_500", "500_0"),
        "bullet-broken.cha": _DOCUMENT.replace("0_500" + chr(0x15), "0_500"),
        "unknown-header.cha": _DOCUMENT.replace("@Media:", "@Widget:"),
        "header-after-main.cha": _DOCUMENT.replace(
            "@Comment:\tgreeting", "@Languages:\tzho"
        ),
        "blank-line.cha": _DOCUMENT.replace("*MOT:", "\n*MOT:"),
        "no-main.cha": _DOCUMENT.replace(
            "*CHI:\thello world . " + chr(0x15) + "0_500" + chr(0x15) + "\n"
            "%mor:\tco|hello n|world .\n"
            "*MOT:\tthank you .\n"
            "\tvery much .\n",
            "",
        ),
        "bad-language.cha": _DOCUMENT.replace(
            "@Languages:\teng", "@Languages:\tenglish"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.cha")
    (folder / "3.cha").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cha_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.cha")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.cha")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cha_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.cha")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CHA .cha" in usage_text("0.0.0")

    bad = tmp_path / "bad.cha"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CHA里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CHA" in decision.stderr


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


def test_text_dialog_cha_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.cha")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CHA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
