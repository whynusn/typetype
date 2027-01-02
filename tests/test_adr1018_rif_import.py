"""RIF 规则 .rif 导入（ADR-1018）。

盘点：规则族已认 SPARQL
（ADR-990）、Notation3
（ADR-1017），唯 W3C RIF
.rif 全路不认——规则交换文
件只能在文本编辑器里逐层看
XML。格式是 RIF XML 形：
Document/Prefix/Import/
payload/Group/sentence，
Forall/Implies/Atom/Frame
等公式。改：有界解析把规则
抽成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖
放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；
语法损坏/没有 sentence 不
认，压缩包内成员不递归。测
试数据手写同形结构（含量
词/框架/GBK 编码）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_NS = 'xmlns="http://www.w3.org/2007/rif#"'
_IRI = 'type="http://www.w3.org/2007/rif#iri"'
_STR = 'type="http://www.w3.org/2001/XMLSchema#string"'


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
    f"<Document {_NS}>"
    "<Prefix><name>ex</name><iri>http://example.com/</iri></Prefix>"
    "<Import><location>http://example.com/base.rif</location></Import>"
    "<payload><Group>"
    "<sentence><Forall>"
    "<declare><Var>X</Var></declare><declare><Var>Y</Var></declare>"
    "<formula><Implies>"
    f"<if><Atom><op><Const {_IRI}>ex:parent</Const></op>"
    "<args><Var>X</Var><Var>Y</Var></args></Atom></if>"
    f"<then><Atom><op><Const {_IRI}>ex:ancestor</Const></op>"
    "<args><Var>X</Var><Var>Y</Var></args></Atom></then>"
    "</Implies></formula></Forall></sentence>"
    "<sentence><Frame>"
    f"<object><Const {_IRI}>ex:Alice</Const></object>"
    f"<slot><Const {_IRI}>ex:name</Const><Const {_STR}>小明</Const></slot>"
    f"<slot><Const {_IRI}>ex:age</Const>"
    '<Const type="http://www.w3.org/2001/XMLSchema#integer">30</Const></slot>'
    "</Frame></sentence>"
    "</Group></payload></Document>"
)
_EXPECTED = [
    "RIF 规则",
    "导入 http://example.com/base.rif",
    "对所有 ?X ?Y：若 parent(?X, ?Y) 则 ancestor(?X, ?Y)",
    "Alice name 小明；Alice age 30",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_quantifier_implies_and_frame(tmp_path):
    path = _write_doc(tmp_path / "rules.rif")
    assert _lines(path) == _EXPECTED


def test_member_subclass_equal_and_logic(tmp_path):
    document = (
        f"<Document {_NS}><payload><Group>"
        "<sentence><Member>"
        f"<instance><Const {_IRI}>ex:Alice</Const></instance>"
        f"<class><Const {_IRI}>ex:Person</Const></class>"
        "</Member></sentence>"
        "<sentence><Subclass>"
        f"<sub><Const {_IRI}>ex:Student</Const></sub>"
        f"<super><Const {_IRI}>ex:Person</Const></super>"
        "</Subclass></sentence>"
        "<sentence><And>"
        f"<formula><Atom><op><Const {_IRI}>ex:rain</Const></op></Atom></formula>"
        "<formula><Neg><formula>"
        f"<Atom><op><Const {_IRI}>ex:dry</Const></op></Atom>"
        "</formula></Neg></formula>"
        "</And></sentence>"
        "<sentence><Exists><declare><Var>Z</Var></declare><formula>"
        "<Equal><left><Var>Z</Var></left>"
        f"<right><List><items><Const {_IRI}>ex:Tea</Const>"
        f"<Const {_IRI}>ex:Coffee</Const></items></List></right></Equal>"
        "</formula></Exists></sentence>"
        "</Group></payload></Document>"
    )
    path = _write_doc(tmp_path / "logic.rif", document)
    assert _lines(path) == [
        "RIF 规则",
        "Alice 是 Person 的成员",
        "Student 是 Person 的子类",
        "rain 且 非 dry",
        "存在 ?Z：?Z = [Tea、Coffee]",
    ]


def test_meta_external_and_or(tmp_path):
    document = (
        f"<Document {_NS}><payload><Group>"
        "<meta><Frame>"
        f"<object><Const {_IRI}>ex:doc</Const></object>"
        f"<slot><Const {_IRI}>ex:title</Const><Const {_STR}>家谱规则</Const></slot>"
        "</Frame></meta>"
        "<sentence><Or>"
        "<formula><External><content>"
        f"<Atom><op><Const {_IRI}>ex:check</Const></op>"
        f"<args><Const {_IRI}>ex:Alice</Const></args></Atom>"
        "</content></External></formula>"
        f"<formula><Atom><op><Const {_IRI}>ex:skip</Const></op></Atom></formula>"
        "</Or></sentence>"
        "</Group></payload></Document>"
    )
    path = _write_doc(tmp_path / "meta.rif", document)
    assert _lines(path) == [
        "RIF 规则",
        "标注 doc title 家谱规则",
        "外部 check(Alice) 或 skip",
    ]


def test_gbk_encoded_rif(tmp_path):
    document = (
        '<?xml version="1.0" encoding="GBK"?>'
        f"<Document {_NS}><payload><Group>"
        "<sentence><Frame>"
        f"<object><Const {_IRI}>ex:Cat</Const></object>"
        f"<slot><Const {_IRI}>ex:label</Const>"
        f"<Const {_STR}>中文猫科动物</Const></slot>"
        "</Frame></sentence>"
        "</Group></payload></Document>"
    )
    path = tmp_path / "demo.rif"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == ["RIF 规则", "Cat label 中文猫科动物"]


def test_bad_shape_and_no_sentence_rejected(tmp_path):
    head = f"<Document {_NS}><payload><Group>"
    tail = "</Group></payload></Document>"
    atom = f"<Atom><op><Const {_IRI}>ex:p</Const></op></Atom>"
    cases = {
        "empty.rif": "",
        "plain.rif": "这不是规则",
        "wrong-root.rif": f"<Rules {_NS}></Rules>",
        "wrong-ns.rif": '<Document xmlns="http://example.com/x"></Document>',
        "no-sentence.rif": head + tail,
        "prefix-only.rif": (
            f"<Document {_NS}><Prefix><name>ex</name>"
            "<iri>http://example.com/</iri></Prefix></Document>"
        ),
        "unknown.rif": head + "<sentence><Frobnicate/></sentence>" + tail,
        "empty-atom.rif": head + "<sentence><Atom></Atom></sentence>" + tail,
        "empty-const.rif": (
            head
            + f"<sentence><Atom><op><Const {_IRI}></Const></op></Atom></sentence>"
            + tail
        ),
        "missing-then.rif": (
            head + f"<sentence><Implies><if>{atom}</if></Implies></sentence>" + tail
        ),
        "no-declare.rif": (
            head
            + f"<sentence><Forall><formula>{atom}</formula></Forall></sentence>"
            + tail
        ),
        "empty-and.rif": head + "<sentence><And></And></sentence>" + tail,
        "bad-slot.rif": (
            head
            + "<sentence><Frame>"
            + f"<object><Const {_IRI}>ex:A</Const></object>"
            + f"<slot><Const {_IRI}>ex:name</Const></slot>"
            + "</Frame></sentence>"
            + tail
        ),
        "broken.rif": head + "<sentence><Atom>",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.rif")
    (folder / "3.rif").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_rif_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.rif")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.rif")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_rif_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "rules.rif")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "RIF 规则 .rif" in usage_text("0.0.0")

    bad = tmp_path / "bad.rif"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "RIF 规则里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个RIF 规则" in decision.stderr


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


def test_text_dialog_rif_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "rules.rif")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["rules.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.RIF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
