"""UEM .uem 导入（ADR-1127）。

盘点：语音族已认 GRXML
.grxml（ADR-1011）、
JSGF .jsgf（ADR-1119）、
FSG .fsg（ADR-1120）、
ARPA .arpa（ADR-1121）、
MLF .mlf（ADR-1122）、
CTM .ctm（ADR-1123）、
STM .stm（ADR-1124）与
RTTM .rttm（ADR-1126），
唯 NIST 评分区间图
.uem 全路不认。严格对
账单元：逐行「录音 声
道 起始秒 结束秒」，声
道 1/2，;; 注释与空行
忽略，按录音/声道
ASCII 序、组内区间互
不重叠（相接允许），
时长 Decimal 算出；形
不符整份拒绝，区间抽
成单个纯文本 .txt 进
同一缓存与文本预览队
列，不做评分；顶层拖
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
    ";; 示例评分区间\n"
    "\n"
    "20020305_1500 1 0.00 300.35\n"
    "20020305_1500 1 300.35 600.00\n"
    "20020305_1500 2 10.5 20.25\n"
)
_EXPECTED = [
    "NIST UEM 评分区间 ref",
    "录音 20020305_1500 声道 1",
    "区间（0.00–300.35 秒，时长 300.35 秒）",
    "区间（300.35–600.00 秒，时长 299.65 秒）",
    "录音 20020305_1500 声道 2",
    "区间（10.5–20.25 秒，时长 9.75 秒）",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_regions(tmp_path):
    path = _write_doc(tmp_path / "ref.uem")
    assert _lines(path) == _EXPECTED


def test_touching_and_gap_regions(tmp_path):
    document = "rec1 1 0 1.5\nrec1 1 1.5 3\nrec1 1 10 10.25\n"
    path = _write_doc(tmp_path / "plain.uem", document)
    assert _lines(path)[1:] == [
        "录音 rec1 声道 1",
        "区间（0–1.5 秒，时长 1.5 秒）",
        "区间（1.5–3 秒，时长 1.5 秒）",
        "区间（10–10.25 秒，时长 0.25 秒）",
    ]


def test_minimal_single_region(tmp_path):
    path = _write_doc(tmp_path / "bare.uem", "one 1 0 1\n")
    assert _lines(path) == [
        "NIST UEM 评分区间 bare",
        "录音 one 声道 1",
        "区间（0–1 秒，时长 1 秒）",
    ]


def test_gbk_uem(tmp_path):
    document = _DOCUMENT.replace("20020305_1500", "会议录音")
    path = tmp_path / "ref.uem"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "NIST UEM 评分区间 ref"
    assert any("录音 会议录音 声道 1" in line for line in lines)


_GOOD = "7654 1 0 1\n7654 1 1 2\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.uem": "",
        "comment-only.uem": ";; 只有注释\n\n",
        "prose.uem": "这不是 区间\nhello world\n",
        "three-fields.uem": "7654 1 0\n",
        "five-fields.uem": _GOOD.strip() + " extra\n",
        "bad-channel.uem": "7654 3 0 1\n",
        "letter-channel.uem": "7654 A 0 1\n",
        "path-rec.uem": "a/b 1 0 1\n",
        "negative-start.uem": "7654 1 -1 1\n",
        "leading-zero.uem": "7654 1 01.0 2\n",
        "dot-start.uem": "7654 1 .5 1\n",
        "trailing-dot.uem": "7654 1 0 1.\n",
        "exp-end.uem": "7654 1 0 1e3\n",
        "zero-length.uem": "7654 1 1 1\n",
        "reversed.uem": "7654 1 2 1\n",
        "overlap.uem": "7654 1 0 2\n7654 1 1 3\n",
        "contained.uem": "7654 1 0 10\n7654 1 2 3\n",
        "channel-order.uem": "7654 2 0 1\n7654 1 0 1\n",
        "rec-order.uem": "b 1 0 1\na 1 0 1\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.uem")
    (folder / "3.uem").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_uem_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.uem")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.uem")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_uem_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.uem")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "UEM .uem" in usage_text("0.0.0")

    bad = tmp_path / "bad.uem"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "UEM里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个UEM" in decision.stderr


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


def test_text_dialog_uem_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.uem")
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
    path = _write_doc(tmp_path / "ref.UEM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
