"""CoNLL .conll 导入（ADR-1147）。

盘点：语音/标注族已认
至 TCF .tcf，唯 CoNLL
列式标注形 .conll 全路
不认（与 .conllu 区
分）。严格对账单元：全
文件列数一致且 2–8
列、空行分句、
-DOCSTART- 分文档、#
注释；单列纯文本与列
数不齐整份拒绝，标注
抽成单个纯文本 .txt 进
同一缓存与文本预览队
列，不做 NLP 分析；顶
层拖放/粘贴/命令行/转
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
    "-DOCSTART- -X- -X- O\n"
    "\n"
    "# 示例语料\n"
    "张三 NN B-NP B-PER\n"
    "在 IN B-PP O\n"
    "某某公司 NN B-NP B-ORG\n"
    "工作 VV B-VP O\n"
    "。 PU O O\n"
    "\n"
    "他 PN B-NP O\n"
    "来了 VV B-VP O\n"
)
_EXPECTED = [
    "CoNLL 标注 ref",
    "文档开始",
    "注释：示例语料",
    "句子：张三 在 某某公司 工作 。",
    "标注：张三/NN/B-NP/B-PER 在/IN/B-PP/O 某某公司/NN/B-NP/B-ORG 工作/VV/B-VP/O 。/PU/O/O",
    "句子：他 来了",
    "标注：他/PN/B-NP/O 来了/VV/B-VP/O",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_conll(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL")
    assert _lines(path) == _EXPECTED


def test_gbk_conll(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.conll"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CoNLL 标注 ref"
    assert (
        "标注：李四/NN/B-NP/B-PER 在/IN/B-PP/O 某某公司/NN/B-NP/B-ORG 工作/VV/B-VP/O 。/PU/O/O"
        in lines
    )


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.conll": "",
        "ragged-plain.conll": "hello world again\nfoo bar\n",
        "single.conll": "张三\n在\n",
        "ragged.conll": "张三 NN B-PER\n在 IN\n",
        "comment-only.conll": "# 只有注释\n",
        "docstart-only.conll": "-DOCSTART- -X- -X- O\n",
        "empty-comment.conll": "#\n张三 NN\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.conll")
    (folder / "3.conll").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_conll_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.conll")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.conll")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_conll_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.conll")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CoNLL .conll" in usage_text("0.0.0")

    bad = tmp_path / "bad.conll"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CoNLL 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CoNLL" in decision.stderr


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


def test_text_dialog_conll_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.conll")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.CONLL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "CoNLL 标注 ref"
