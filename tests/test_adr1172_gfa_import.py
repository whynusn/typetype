"""GFA .gfa 导入（ADR-1172）。

盘点：序列族已认至
EMBL，唯组装图 .gfa
全路不认。严格对账单
元：H 头、S 段（段名
唯一、LN 与序列长度
对账）、L 连接/C 包
含/J 跳跃、P 路径、W
步行，边/路径/步行引
用的段全部存在，方向
与 CIGAR 合法、标签
按类型校验且不重名；
抽成单个纯文本 .txt
进同一缓存与文本预览
队列，不做组装；顶层
拖放/粘贴/命令行/转
发、文本对话框、文件
夹内成员都认；压缩包
内成员不递归。测试数
据手写同形结构（含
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
    "H\tVN:Z:1.0\n"
    "# 演示组装图\n"
    "S\tseg1\tACGTACGT\tLN:i:8\tDP:f:12.5\n"
    "S\tseg2\tTTTTGGGG\tLN:i:8\n"
    "S\tseg3\t*\tLN:i:100\n"
    "L\tseg1\t+\tseg2\t+\t4M\n"
    "L\tseg2\t+\tseg3\t-\t*\n"
    "P\tpath1\tseg1+,seg2+\t4M\n"
    "W\tsample1\t0\tchr1\t0\t16\t>seg1>seg2\n"
)
_EXPECTED = [
    "GFA 图句 demo",
    "H VN:Z:1.0",
    "# 演示组装图",
    "S seg1 ACGTACGT LN:i:8 DP:f:12.5",
    "S seg2 TTTTGGGG LN:i:8",
    "S seg3 * LN:i:100",
    "L seg1 + seg2 + 4M",
    "L seg2 + seg3 - *",
    "P path1 seg1+,seg2+ 4M",
    "W sample1 0 chr1 0 16 >seg1>seg2",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_gfa(tmp_path):
    path = _write_doc(tmp_path / "demo.GFA")
    assert _lines(path) == _EXPECTED


def test_minimal_gfa(tmp_path):
    path = _write_doc(tmp_path / "mini.gfa", "S\tonly\tACGT\n")
    assert _lines(path)[1:] == ["S only ACGT"]


def test_gbk_encoded_gfa(tmp_path):
    document = _DOCUMENT.replace("演示组装图", "蛋白图谱")
    path = tmp_path / "demo.gfa"
    path.write_bytes(document.encode("gbk"))
    assert "# 蛋白图谱" in _lines(path)


def test_embl_shape_rejected(tmp_path):
    path = _write_doc(
        tmp_path / "demo.gfa",
        "ID   DEMO1; SV 1; linear; genomic DNA; STD; SYN; 20 BP.\n",
    )
    assert classify_import_urls([path.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    good = _DOCUMENT
    cases = {
        "empty.gfa": "",
        "blank-line.gfa": good + "\n",
        "no-segment.gfa": "H\tVN:Z:1.0\n",
        "duplicate-segment.gfa": good + "S\tseg1\tACGT\n",
        "ln-mismatch.gfa": good.replace("LN:i:8\tDP", "LN:i:9\tDP"),
        "ln-leading-zero.gfa": good.replace("LN:i:8\tDP", "LN:i:08\tDP"),
        "bad-sequence.gfa": good.replace("ACGTACGT", "ACGTACG1"),
        "dangling-link.gfa": good.replace("L\tseg1\t+\tseg2", "L\tseg1\t+\tseg9"),
        "bad-orientation.gfa": good.replace("seg1\t+\tseg2", "seg1\t?\tseg2"),
        "bad-cigar.gfa": good.replace("\t4M\nL", "\t4Q\nL"),
        "path-overlap-count.gfa": good.replace("seg1+,seg2+\t4M", "seg1+,seg2+\t4M,4M"),
        "dangling-path.gfa": good.replace("seg1+,seg2+", "seg1+,seg9+"),
        "walk-span.gfa": good.replace("chr1\t0\t16", "chr1\t16\t16"),
        "dangling-walk.gfa": good.replace(">seg1>seg2", ">seg1>seg9"),
        "header-late.gfa": good + "H\tVN:Z:1.0\n",
        "duplicate-tag.gfa": good.replace("DP:f:12.5", "LN:i:8"),
        "bad-tag-type.gfa": good.replace("DP:f:12.5", "DP:Q:12.5"),
        "unknown-record.gfa": good + "X\tfoo\n",
        "space-separated.gfa": good.replace("S\tseg1\t", "S seg1 "),
        "trailing-junk.gfa": good + "junk\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gfa")
    (folder / "3.gfa").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gfa_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "demo.gfa")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "demo.gfa")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gfa_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "demo.gfa")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GFA .gfa" in usage_text("0.0.0")

    bad = tmp_path / "bad.gfa"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GFA 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GFA" in decision.stderr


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


def test_text_dialog_gfa_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "demo.gfa")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "demo.GFA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "GFA 图句 demo"
