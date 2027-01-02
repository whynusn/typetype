"""IOB .iob/.iob2 导入（ADR-1151）。

盘点：语音/标注族已认
至 CoNLL-2009 .conll09，
唯 IOB 序列标注形
.iob/.iob2 全路不认。
严格对账单元：两列词元/
标签或三列词元/词性/标
签、全文件列数一致、标
签 O 或 B-/I- 加大写类
型、.iob2 孤 I 整份拒绝
而 .iob 按 IOB1 放行 I-
起块、-DOCSTART- 分文
档；列数不齐、标签不合
规整份拒绝，标注抽成单
个纯文本 .txt 进同一缓
存与文本预览队列，不做
实体分析；顶层拖放/粘
贴/命令行/转发、文本对
话框、文件夹内成员都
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
    "张三\tNR\tB-PER\n"
    "在\tP\tO\n"
    "某某\tNN\tB-ORG\n"
    "公司\tNN\tI-ORG\n"
    "工作\tVV\tO\n"
    "。\tPU\tO\n"
    "\n"
    "他 PN O\n"
    "来了 VV O\n"
)
_EXPECTED = [
    "IOB 标注 ref",
    "文档：-DOCSTART- -X- O O",
    "句子：张三 在 某某 公司 工作 。",
    "标注：张三/NR/B-PER 在/P/O 某某/NN/B-ORG 公司/NN/I-ORG 工作/VV/O 。/PU/O",
    "句子：他 来了",
    "标注：他/PN/O 来了/VV/O",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_iob2(tmp_path):
    path = _write_doc(tmp_path / "ref.IOB2")
    assert _lines(path) == _EXPECTED


def test_gbk_iob_two_columns(tmp_path):
    document = "李四 B-PER\n来了 O\n"
    path = tmp_path / "ref.iob"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines == ["IOB 标注 ref", "句子：李四 来了", "标注：李四/B-PER 来了/O"]


def test_iob1_orphan_i_allowed_iob2_rejected(tmp_path):
    document = "某某 I-ORG\n公司 I-ORG\n"
    path = _write_doc(tmp_path / "ref.iob", document)
    assert "句子：某某 公司" in _lines(path)
    strict = _write_doc(tmp_path / "ref.iob2", document)
    assert classify_import_urls([strict.as_uri()]) == []


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.iob": "",
        "docstart-only.iob": "-DOCSTART- -X- O O\n",
        "one-col.iob": "张三\n",
        "four-col.iob": "张三 NR B-PER extra\n",
        "width-mix.iob": "张三 B-PER\n在 P O\n",
        "lower-label.iob": "张三 b-per\n",
        "no-prefix.iob": "张三 PER\n",
        "e-prefix.iob": "张三 E-PER\n",
        "double-space.iob": "张三  B-PER\n",
        "orphan-mismatch.iob2": "张三 B-PER\n公司 I-ORG\n",
        "orphan-after-o.iob2": "在 O\n公司 I-ORG\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.iob2")
    (folder / "3.iob").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_iob_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.iob")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.iob")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_iob_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.iob2")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "IOB .iob/.iob2" in usage_text("0.0.0")

    bad = tmp_path / "bad.iob"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "IOB 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个IOB" in decision.stderr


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


def test_text_dialog_iob_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.iob")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.IOB")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "IOB 标注 ref"
