"""NAF .naf 导入（ADR-1143）。

盘点：语音/标注族已认
至 brat .ann，唯 NAF
（NLP Annotation
Format）标注交换形
.naf 全路不认。严格对
账单元：编号分层唯一、
wf 偏移递增且长度与词
形对账、raw 在场时偏
移须切出词形、span 目
标存在不重复、依存不
自指不重复；形不符整
份拒绝，标注抽成单个
纯文本 .txt 进同一缓
存与文本预览队列，不
做 NLP 分析；顶层拖
放/粘贴/命令行/转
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
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<NAF xml:lang="zh" version="3.0">\n'
    '<nafHeader><fileDesc title="示例"/></nafHeader>\n'
    "<raw>张三在某某公司工作。他很高兴。</raw>\n"
    "<text>\n"
    '<wf id="w1" sent="1" offset="0" length="2">张三</wf>\n'
    '<wf id="w2" sent="1" offset="2" length="1">在</wf>\n'
    '<wf id="w3" sent="1" offset="3" length="4">某某公司</wf>\n'
    '<wf id="w4" sent="1" offset="7" length="2">工作</wf>\n'
    '<wf id="w5" sent="2" offset="10" length="1">他</wf>\n'
    '<wf id="w6" sent="2" offset="11" length="3">很高兴</wf>\n'
    "</text>\n"
    "<terms>\n"
    '<term id="t1" lemma="张三" pos="N"><span><target id="w1"/></span></term>\n'
    '<term id="t2" lemma="某某公司" pos="N"><span><target id="w3"/></span></term>\n'
    '<term id="t3" lemma="工作" pos="V"><span><target id="w4"/></span></term>\n'
    '<term id="t4" lemma="他" pos="P"><span><target id="w5"/></span></term>\n'
    "</terms>\n"
    "<entities>\n"
    '<entity id="e1" type="PER"><references><span>'
    '<target id="t1"/></span></references></entity>\n'
    '<entity id="e2" type="ORG"><references><span>'
    '<target id="t2"/></span></references></entity>\n'
    "</entities>\n"
    "<deps>\n"
    '<dep from="t3" to="t1" rfunc="nsubj"/>\n'
    "</deps>\n"
    "<coreferences>\n"
    '<coref id="co1" type="entity"><references>'
    '<span><target id="t1"/></span><span><target id="t4"/></span>'
    "</references></coref>\n"
    "</coreferences>\n"
    "</NAF>\n"
)
_EXPECTED = [
    "NAF 标注 ref",
    "句1：张三 在 某某公司 工作",
    "句2：他 很高兴",
    "[t1] 张三 [N] 「张三」",
    "[t2] 某某公司 [N] 「某某公司」",
    "[t3] 工作 [V] 「工作」",
    "[t4] 他 [P] 「他」",
    "[e1] PER 「张三」",
    "[e2] ORG 「某某公司」",
    "依存 t3「工作」 -nsubj-> t1「张三」",
    "[co1] entity 「张三 / 他」",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_naf(tmp_path):
    path = _write_doc(tmp_path / "ref.NAF")
    assert _lines(path) == _EXPECTED


def test_gbk_naf(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.naf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "NAF 标注 ref"
    assert "[e1] PER 「李四」" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.naf": "",
        "plain.naf": "hello world\n",
        "wrong-root.naf": "<doc><text/></doc>\n",
        "no-text.naf": '<NAF version="3.0"><raw>张三</raw></NAF>\n',
        "dup-wf.naf": _DOCUMENT.replace('id="w2"', 'id="w1"'),
        "wf-length.naf": _DOCUMENT.replace('length="2">张三', 'length="3">张三'),
        "raw-offset.naf": _DOCUMENT.replace('offset="3"', 'offset="4"'),
        "sent-order.naf": _DOCUMENT.replace(
            'sent="2" offset="10"', 'sent="1" offset="10"'
        ).replace('sent="1" offset="7"', 'sent="2" offset="7"'),
        "unknown-target.naf": _DOCUMENT.replace(
            '<target id="w1"/>', '<target id="w9"/>', 1
        ),
        "entity-no-type.naf": _DOCUMENT.replace(' type="PER"', ""),
        "dep-self.naf": _DOCUMENT.replace('to="t1"', 'to="t3"'),
        "dep-unknown.naf": _DOCUMENT.replace('to="t1"', 'to="t9"'),
        "coref-one.naf": _DOCUMENT.replace('<span><target id="t4"/></span>', ""),
        "unknown-layer.naf": _DOCUMENT.replace("</NAF>", "<chunks/></NAF>"),
        "entity-decl.naf": _DOCUMENT.replace(
            "<NAF", '<!DOCTYPE NAF [<!ENTITY x "y">]>\n<NAF'
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.naf")
    (folder / "3.naf").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_naf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.naf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.naf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_naf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.naf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "NAF .naf" in usage_text("0.0.0")

    bad = tmp_path / "bad.naf"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "NAF 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个NAF" in decision.stderr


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


def test_text_dialog_naf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.naf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.NAF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "NAF 标注 ref"
