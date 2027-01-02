"""FoLiA .folia 导入（ADR-1144）。

盘点：语音/标注族已认
至 NAF .naf，唯 FoLiA
标注交换形 .folia 全路
不认。严格对账单元：
xml:id 全文唯一、w 必
有 t 且 lemma/pos 至多
各一、wref 目标存在不
重复、依存头从不重叠
不重复；形不符整份拒
绝，标注抽成单个纯文
本 .txt 进同一缓存与
文本预览队列，不做
NLP 分析；顶层拖放/
粘贴/命令行/转发、文
本对话框、文件夹内成
员都认；压缩包内成员
不递归。测试数据手写
同形结构（含 GBK）。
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
    '<FoLiA xmlns="http://ilk.uvt.nl/folia" version="2.5" xml:id="doc">\n'
    '<metadata type="native"><annotations>'
    '<token-annotation set="tok"/><pos-annotation set="pos"/>'
    "</annotations></metadata>\n"
    '<text xml:id="doc.text"><p xml:id="doc.p.1">\n'
    '<s xml:id="doc.p.1.s.1">\n'
    '<w xml:id="doc.p.1.s.1.w.1"><t>张三</t>'
    '<lemma class="张三"/><pos class="N"/></w>\n'
    '<w xml:id="doc.p.1.s.1.w.2"><t>在</t><pos class="P"/></w>\n'
    '<w xml:id="doc.p.1.s.1.w.3"><t>某某公司</t>'
    '<lemma class="某某公司"/><pos class="N"/></w>\n'
    '<w xml:id="doc.p.1.s.1.w.4"><t>工作</t>'
    '<lemma class="工作"/><pos class="V"/></w>\n'
    '<entity class="PER"><wref id="doc.p.1.s.1.w.1"/></entity>\n'
    '<entity class="ORG"><wref id="doc.p.1.s.1.w.3"/></entity>\n'
    '<dependency class="nsubj"><hd><wref id="doc.p.1.s.1.w.4"/></hd>'
    '<dep><wref id="doc.p.1.s.1.w.1"/></dep></dependency>\n'
    "</s>\n"
    '<s xml:id="doc.p.1.s.2">\n'
    '<w xml:id="doc.p.1.s.2.w.1"><t>他</t><pos class="PRON"/></w>\n'
    '<w xml:id="doc.p.1.s.2.w.2"><t>很高兴</t></w>\n'
    "</s>\n"
    "</p></text>\n"
    "</FoLiA>\n"
)
_EXPECTED = [
    "FoLiA 标注 ref",
    "句1：张三 在 某某公司 工作",
    "[doc.p.1.s.1.w.1] 张三 [N] 「张三」",
    "[doc.p.1.s.1.w.2] [P] 「在」",
    "[doc.p.1.s.1.w.3] 某某公司 [N] 「某某公司」",
    "[doc.p.1.s.1.w.4] 工作 [V] 「工作」",
    "实体 PER 「张三」",
    "实体 ORG 「某某公司」",
    "依存 「工作」 -nsubj-> 「张三」",
    "句2：他 很高兴",
    "[doc.p.1.s.2.w.1] [PRON] 「他」",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_folia(tmp_path):
    path = _write_doc(tmp_path / "ref.FOLIA")
    assert _lines(path) == _EXPECTED


def test_gbk_folia(tmp_path):
    document = _DOCUMENT.replace("张三", "李四")
    path = tmp_path / "ref.folia"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "FoLiA 标注 ref"
    assert "实体 PER 「李四」" in lines


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.folia": "",
        "plain.folia": "hello world\n",
        "wrong-root.folia": "<doc><text/></doc>\n",
        "wrong-ns.folia": _DOCUMENT.replace(
            "http://ilk.uvt.nl/folia", "http://example.invalid/folia"
        ),
        "no-text.folia": _DOCUMENT.replace("<text", "<body").replace(
            "</text>", "</body>"
        ),
        "dup-id.folia": _DOCUMENT.replace(
            'xml:id="doc.p.1.s.1.w.2"', 'xml:id="doc.p.1.s.1.w.1"'
        ),
        "word-no-t.folia": _DOCUMENT.replace("<t>在</t>", ""),
        "dup-pos.folia": _DOCUMENT.replace(
            '<pos class="P"/>', '<pos class="P"/><pos class="X"/>'
        ),
        "unknown-wref.folia": _DOCUMENT.replace(
            '<wref id="doc.p.1.s.1.w.1"/></entity>',
            '<wref id="doc.p.1.s.1.w.9"/></entity>',
        ),
        "entity-no-class.folia": _DOCUMENT.replace(' class="PER"', ""),
        "dep-self.folia": _DOCUMENT.replace(
            '<dep><wref id="doc.p.1.s.1.w.1"/></dep>',
            '<dep><wref id="doc.p.1.s.1.w.4"/></dep>',
        ),
        "word-after-entity.folia": _DOCUMENT.replace(
            "</s>\n<s", '<w xml:id="doc.p.1.s.1.w.5"><t>迟</t></w></s>\n<s', 1
        ),
        "unknown-layer.folia": _DOCUMENT.replace("</FoLiA>", "<chunks/></FoLiA>"),
        "entity-decl.folia": _DOCUMENT.replace(
            "<FoLiA", '<!DOCTYPE FoLiA [<!ENTITY x "y">]>\n<FoLiA'
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.folia")
    (folder / "3.folia").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_folia_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ref.folia")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ref.folia")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_folia_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ref.folia")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FoLiA .folia" in usage_text("0.0.0")

    bad = tmp_path / "bad.folia"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FoLiA 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FoLiA" in decision.stderr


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


def test_text_dialog_folia_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ref.folia")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ref.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ref.FOLIA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path)[0] == "FoLiA 标注 ref"
