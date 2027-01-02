"""TRN .trn 导入（ADR-1128）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、
MLF .mlf（ADR-1122）、
CTM .ctm（ADR-1123）、
STM .stm（ADR-1124）、
RTTM .rttm（ADR-1126）与
UEM .uem（ADR-1127），
唯 NIST sclite 转写
.trn 全路不认。严格对
账单元：逐行「转写词…
(句id)」，句 id 行尾括
号内、全文唯一、不带
路径分隔符，转写不带
括号；;; 注释与空行
忽略；形不符整份拒
绝，转写抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，不做评
分；顶层拖放/粘贴/命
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
    ";; 示例转写\n"
    "\n"
    "hello world this is a test (rec1-001)\n"
    "[noise] good morning everyone (rec1-002)\n"
    "thank you (rec2-001)\n"
)
_EXPECTED = [
    "NIST TRN 转写 ref",
    "句 rec1-001：hello world this is a test",
    "句 rec1-002：[noise] good morning everyone",
    "句 rec2-001：thank you",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_transcript(tmp_path):
    path = _write_doc(tmp_path / "ref.trn")
    assert _lines(path) == _EXPECTED


def test_single_word_and_markers(tmp_path):
    document = "yes (a1)\n<unk> %HESITATION uh huh (a2)\n"
    path = _write_doc(tmp_path / "plain.trn", document)
    assert _lines(path)[1:] == [
        "句 a1：yes",
        "句 a2：<unk> %HESITATION uh huh",
    ]


def test_minimal_single_utterance(tmp_path):
    path = _write_doc(tmp_path / "bare.trn", "one (x)\n")
    assert _lines(path) == [
        "NIST TRN 转写 bare",
        "句 x：one",
    ]


def test_gbk_trn(tmp_path):
    document = "你好 世界 (句1)\n谢谢 (句2)\n"
    path = tmp_path / "ref.trn"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "NIST TRN 转写 ref"
    assert "句 句1：你好 世界" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.trn": "",
        "comment-only.trn": ";; 只有注释\n\n",
        "no-id.trn": "hello world\n",
        "no-close.trn": "hello world (rec1\n",
        "empty-transcript.trn": "(rec1)\n",
        "empty-id.trn": "hello world ()\n",
        "space-id.trn": "hello world (rec 1)\n",
        "path-id.trn": "hello world (a/b)\n",
        "dup-id.trn": "hello (rec1)\nworld (rec1)\n",
        "paren-transcript.trn": "hello (aside) world (rec1)\n",
        "trailing-junk.trn": "hello world (rec1) extra\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.trn")
    (folder / "3.trn").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_trn_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.trn")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.trn")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_trn_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.trn")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TRN .trn" in usage_text("0.0.0")

    bad = tmp_path / "bad.trn"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TRN里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TRN" in decision.stderr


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


def test_text_dialog_trn_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.trn")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.TRN")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
