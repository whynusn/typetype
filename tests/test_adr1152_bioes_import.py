"""BIOES/BILOU .bioes/.bilou 导入（ADR-1152）。

盘点：序列标注族已认至
IOB .iob/.iob2，唯带显
式结尾与单字标记的
BIOES .bioes 与 BILOU
.bilou 全路不认。严格对
账单元：两列词元/标签或
三列词元/词性/标签、全
文件列数一致、标签形合
规且块结构闭合（B- 以
同类型 E-/L- 收尾、S-/
U- 单字块、O 不落块
内）、-DOCSTART- 分文
档；孤 I-/E-/L-、未闭
合块、列数不齐、标签不
合规整份拒绝，标注抽成
单个纯文本 .txt 进同一
缓存与文本预览队列，不
做实体分析；顶层拖放/
粘贴/命令行/转发、文本
对话框、文件夹内成员都
认；压缩包内成员不递
归。测试数据手写同形结
构（含 GBK）。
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
    "-DOCSTART- -X- O O\n"
    "\n"
    "张三\tNR\tS-PER\n"
    "在\tP\tO\n"
    "某某\tNN\tB-ORG\n"
    "有限\tNN\tI-ORG\n"
    "公司\tNN\tE-ORG\n"
    "工作\tVV\tO\n"
    "。\tPU\tO\n"
    "\n"
    "他 PN O\n"
    "来了 VV O\n"
)
_EXPECTED = [
    "BIOES 标注 ref",
    "文档：-DOCSTART- -X- O O",
    "句子：张三 在 某某 有限 公司 工作 。",
    "标注：张三/NR/S-PER 在/P/O 某某/NN/B-ORG 有限/NN/I-ORG 公司/NN/E-ORG 工作/VV/O 。/PU/O",
    "句子：他 来了",
    "标注：他/PN/O 来了/VV/O",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_bioes(tmp_path):
    path = _write_doc(tmp_path / "ref.BIOES")
    assert _lines(path) == _EXPECTED


def test_gbk_bilou_two_columns(tmp_path):
    document = "李四 U-PER\n某某 B-ORG\n公司 L-ORG\n来了 O\n"
    path = tmp_path / "ref.bilou"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines == [
        "BILOU 标注 ref",
        "句子：李四 某某 公司 来了",
        "标注：李四/U-PER 某某/B-ORG 公司/L-ORG 来了/O",
    ]


def test_scheme_prefixes_not_interchangeable(tmp_path):
    bioes_as_bilou = _write_doc(tmp_path / "ref.bilou", "张三 S-PER\n")
    assert classify_import_urls([bioes_as_bilou.as_uri()]) == []
    bilou_as_bioes = _write_doc(tmp_path / "ref.bioes", "张三 U-PER\n")
    assert classify_import_urls([bilou_as_bioes.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.bioes": "",
        "docstart-only.bioes": "-DOCSTART- -X- O O\n",
        "one-col.bioes": "张三\n",
        "four-col.bioes": "张三 NR S-PER extra\n",
        "width-mix.bioes": "张三 S-PER\n在 P O\n",
        "lower-label.bioes": "张三 s-per\n",
        "no-prefix.bioes": "张三 PER\n",
        "double-space.bioes": "张三  S-PER\n",
        "orphan-i.bioes": "公司 I-ORG\n",
        "orphan-e.bioes": "公司 E-ORG\n",
        "unclosed-b.bioes": "某某 B-ORG\n公司 I-ORG\n",
        "o-inside.bioes": "某某 B-ORG\n在 O\n公司 E-ORG\n",
        "s-inside.bioes": "某某 B-ORG\n张三 S-PER\n公司 E-ORG\n",
        "nested-b.bioes": "某某 B-ORG\n张三 B-PER\n公司 E-ORG\n",
        "type-mismatch.bioes": "某某 B-ORG\n公司 E-PER\n",
        "unclosed-bilou.bilou": "某某 B-ORG\n公司 I-ORG\n",
        "orphan-l.bilou": "公司 L-ORG\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.bioes")
    (folder / "3.bilou").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bioes_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.bioes")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.bioes")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bioes_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.bioes")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "BIOES/BILOU .bioes/.bilou" in usage_text("0.0.0")

    bad = tmp_path / "bad.bilou"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "BIOES/BILOU 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个BIOES/BILOU" in decision.stderr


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


def test_text_dialog_bioes_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.bioes")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.BILOU", "张三 U-PER\n")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "BILOU 标注 ref"
