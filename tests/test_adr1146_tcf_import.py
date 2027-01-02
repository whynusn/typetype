"""TCF .tcf 导入（ADR-1146）。

盘点：语音/标注族已认
至 GATE .gate，唯
WebLicht TCF 标注形
.tcf 全路不认。严格
对账单元：层序固定、
词元 ID 唯一、tokenIDs
引用存在且不重复、标
注 ID 唯一；形不符整
份拒绝，标注抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做 NLP 分析；顶层拖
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
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<D-Spin xmlns="http://www.dspin.de/data" version="0.4">\n'
    "<MetaData><source>示例语料</source></MetaData>\n"
    '<TextCorpus lang="zh">\n'
    "<text>张三在某某公司工作。</text>\n"
    "<tokens>"
    '<token ID="t_0">张三</token><token ID="t_1">在</token>'
    '<token ID="t_2">某某公司</token><token ID="t_3">工作</token>'
    '<token ID="t_4">。</token>'
    "</tokens>\n"
    '<sentences><sentence ID="s_0" tokenIDs="t_0 t_1 t_2 t_3 t_4"/></sentences>\n'
    "<lemmas>"
    '<lemma ID="l_0" tokenIDs="t_0">张三</lemma>'
    '<lemma ID="l_1" tokenIDs="t_3">工作</lemma>'
    "</lemmas>\n"
    '<POStags tagset="STTS">'
    '<tag ID="pt_0" tokenIDs="t_0">NE</tag>'
    '<tag ID="pt_1" tokenIDs="t_3">VVFIN</tag>'
    "</POStags>\n"
    "<namedEntities>"
    '<entity ID="ne_0" class="PER" tokenIDs="t_0"/>'
    '<entity ID="ne_1" class="ORG" tokenIDs="t_2"/>'
    "</namedEntities>\n"
    "</TextCorpus>\n</D-Spin>\n"
)
_EXPECTED = [
    "TCF 标注 ref",
    "正文：张三在某某公司工作。（zh）",
    "元数据 source=示例语料",
    "词元：张三 在 某某公司 工作 。",
    "句子：张三 在 某某公司 工作 。",
    "词元形 张三 → 张三",
    "词元形 工作 → 工作",
    "词性[STTS] 张三 = NE",
    "词性[STTS] 工作 = VVFIN",
    "实体 PER 「张三」",
    "实体 ORG 「某某公司」",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_tcf(tmp_path):
    path = _write_doc(tmp_path / "ref.TCF")
    assert _lines(path) == _EXPECTED


def test_gbk_tcf(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.tcf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "TCF 标注 ref"
    assert "实体 PER 「李四」" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.tcf": "",
        "plain.tcf": "hello world\n",
        "wrong-root.tcf": "<doc><TextCorpus/></doc>\n",
        "no-text.tcf": _DOCUMENT.replace("<text>", "<body>").replace(
            "</text>", "</body>"
        ),
        "no-tokens.tcf": _DOCUMENT.replace("tokens", "words"),
        "dup-token.tcf": _DOCUMENT.replace('ID="t_1"', 'ID="t_0"'),
        "unknown-ref.tcf": _DOCUMENT.replace(
            'class="PER" tokenIDs="t_0"', 'class="PER" tokenIDs="t_9"'
        ),
        "dup-ref.tcf": _DOCUMENT.replace(
            'tokenIDs="t_0 t_1 t_2 t_3 t_4"', 'tokenIDs="t_0 t_0 t_2 t_3 t_4"'
        ),
        "dup-ann-id.tcf": _DOCUMENT.replace('ID="ne_1"', 'ID="ne_0"'),
        "no-entity-class.tcf": _DOCUMENT.replace(' class="PER"', ""),
        "unknown-layer.tcf": _DOCUMENT.replace(
            "</TextCorpus>", "<chunks/></TextCorpus>"
        ),
        "entity-decl.tcf": _DOCUMENT.replace(
            "<D-Spin", '<!DOCTYPE D-Spin [<!ENTITY x "y">]>\n<D-Spin'
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.tcf")
    (folder / "3.tcf").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tcf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.tcf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.tcf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_tcf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.tcf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TCF .tcf" in usage_text("0.0.0")

    bad = tmp_path / "bad.tcf"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TCF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TCF" in decision.stderr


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


def test_text_dialog_tcf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.tcf")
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
    path = _write_doc(tmp_path / "ref.TCF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "TCF 标注 ref"
