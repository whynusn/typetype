"""GATE .gate 导入（ADR-1145）。

盘点：语音/标注族已认
至 FoLiA .folia，唯
GATE XML 标注形 .gate
全路不认。严格对账单
元：层序固定、Node id
唯一且首尾钉住正文、
标注 Id 集内唯一、节
点引用存在且跨度非空、
特征名不重复；形不符
整份拒绝，标注抽成单
个纯文本 .txt 进同一
缓存与文本预览队列，
不做 NLP 分析；顶层拖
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
    '<GateDocument version="3">\n'
    "<GateDocumentFeatures><Feature>"
    '<Name className="java.lang.String">gate.SourceURL</Name>'
    '<Value className="java.lang.String">created from String</Value>'
    "</Feature></GateDocumentFeatures>\n"
    '<TextWithNodes><Node id="0"/>张三<Node id="1"/>在'
    '<Node id="2"/>某某公司<Node id="3"/>工作'
    '<Node id="4"/></TextWithNodes>\n'
    '<AnnotationSet Name="">\n'
    '<Annotation Id="0" Type="Token" StartNode="0" EndNode="1">'
    '<Feature><Name className="java.lang.String">kind</Name>'
    '<Value className="java.lang.String">word</Value></Feature>'
    '<Feature><Name className="java.lang.String">length</Name>'
    '<Value className="java.lang.Integer">2</Value></Feature>'
    "</Annotation>\n"
    '<Annotation Id="1" Type="Token" StartNode="1" EndNode="2"/>\n'
    '<Annotation Id="2" Type="Token" StartNode="2" EndNode="3"/>\n'
    '<Annotation Id="3" Type="Token" StartNode="3" EndNode="4"/>\n'
    '<Annotation Id="4" Type="Person" StartNode="0" EndNode="1"/>\n'
    "</AnnotationSet>\n"
    '<AnnotationSet Name="Manual">\n'
    '<Annotation Id="0" Type="Organization" StartNode="2" EndNode="3"/>\n'
    "</AnnotationSet>\n"
    "</GateDocument>\n"
)
_EXPECTED = [
    "GATE 标注 ref",
    "正文：张三在某某公司工作",
    "文档特征 gate.SourceURL=created from String",
    "[默认] Token 「张三」 kind=word length=2",
    "[默认] Token 「在」",
    "[默认] Token 「某某公司」",
    "[默认] Token 「工作」",
    "[默认] Person 「张三」",
    "[Manual] Organization 「某某公司」",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_gate(tmp_path):
    path = _write_doc(tmp_path / "ref.GATE")
    assert _lines(path) == _EXPECTED


def test_gbk_gate(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.gate"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "GATE 标注 ref"
    assert "[默认] Person 「李四」" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.gate": "",
        "plain.gate": "hello world\n",
        "wrong-root.gate": "<doc><TextWithNodes/></doc>\n",
        "no-text.gate": _DOCUMENT.replace("TextWithNodes", "Body"),
        "no-annotation.gate": _DOCUMENT.replace("AnnotationSet", "Notes"),
        "dup-node.gate": _DOCUMENT.replace('<Node id="1"/>', '<Node id="0"/>'),
        "node-not-pinned.gate": _DOCUMENT.replace(
            '工作<Node id="4"/>', '工作<Node id="4"/>尾'
        ),
        "dup-ann-id.gate": _DOCUMENT.replace('Id="1"', 'Id="0"'),
        "unknown-node.gate": _DOCUMENT.replace(
            'Type="Person" StartNode="0"', 'Type="Person" StartNode="9"'
        ),
        "empty-span.gate": _DOCUMENT.replace(
            'Type="Person" StartNode="0" EndNode="1"',
            'Type="Person" StartNode="0" EndNode="0"',
        ),
        "dup-feature.gate": _DOCUMENT.replace(">length<", ">kind<"),
        "dup-set.gate": _DOCUMENT.replace('Name="Manual"', 'Name=""'),
        "unknown-layer.gate": _DOCUMENT.replace(
            "</GateDocument>", "<Chunks/></GateDocument>"
        ),
        "entity-decl.gate": _DOCUMENT.replace(
            "<GateDocument", '<!DOCTYPE GateDocument [<!ENTITY x "y">]>\n<GateDocument'
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gate")
    (folder / "3.gate").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gate_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.gate")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.gate")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gate_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.gate")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GATE .gate" in usage_text("0.0.0")

    bad = tmp_path / "bad.gate"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GATE 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GATE" in decision.stderr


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


def test_text_dialog_gate_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.gate")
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
    path = _write_doc(tmp_path / "ref.GATE")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "GATE 标注 ref"
