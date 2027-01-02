"""CmapTools 概念图导入（ADR-965）。

盘点：大纲/思维导图侧已认 XMind、
FreeMind .mm、OPML（ADR-882）、
MindManager .mmap（ADR-963）与
SimpleMind .smmx（ADR-964），唯
CmapTools 概念图 .cxl 全路不认——
概念与命题只能在 CmapTools 里逐个
复制。格式实为 XML（根 cmap 带命
名空间、map 内 concept/linking-
phrase/connection 三表靠 id 互
指、文字在 @label、proposition-
list 给命题链）。改：有界解析抽命
题与概念成单个纯文本 .txt 进同一
缓存与文本预览队列；顶层拖放/粘
贴/命令行/转发、文本对话框、文件
夹内成员都认；根形不符、没有概念
文字不认，压缩包内成员不递归。测
试数据手写三表结构（与真实文件同
形，含命名空间/资源组/外观）。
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


_MAP = """<?xml version="1.0" encoding="UTF-8"?>
<cmap xmlns="http://cmap.ihmc.us/xml/cmap/"
      xmlns:dc="http://purl.org/dc/elements/1.1/">
  <res-meta>
    <dc:title>光合作用概念图</dc:title>
    <dc:creator>作者秘密</dc:creator>
  </res-meta>
  <map>
    <concept-list>
      <concept id="c1" label="植物"/>
      <concept id="c2" label="阳光"/>
      <concept id="c3" label="光合作用"/>
      <concept id="c4" label="土壤"/>
    </concept-list>
    <linking-phrase-list>
      <linking-phrase id="l1" label="需要"/>
      <linking-phrase id="l2" label="驱动"/>
    </linking-phrase-list>
    <connection-list>
      <connection id="k1" from-id="c1" to-id="l1"/>
      <connection id="k2" from-id="l1" to-id="c2"/>
      <connection id="k3" from-id="c2" to-id="l2"/>
      <connection id="k4" from-id="l2" to-id="c3"/>
    </connection-list>
    <proposition-list>
      <proposition>
        <prop-conn conn-id="k1"/>
        <prop-conn conn-id="k2"/>
        <prop-conn conn-id="k3"/>
        <prop-conn conn-id="k4"/>
      </proposition>
    </proposition-list>
    <resource-group-list>
      <resource-group id="r1" label="资源秘密"
                      resource-name="https://example.invalid/secret"/>
    </resource-group-list>
    <concept-appearance-list>
      <concept-appearance id="c1" x="10" y="20"/>
    </concept-appearance-list>
  </map>
</cmap>
"""
_EXPECTED = [
    "光合作用概念图",
    "植物 — 需要 — 阳光 — 驱动 — 光合作用",
    "土壤",
]


def _write_map(path, document=_MAP):
    path.write_text(document, encoding="utf-8")
    return path


def test_cxl_proposition_title_and_orphan(tmp_path):
    # 命题链按 prop-conn 序串成一
    # 行，题名居首、孤立概念殿
    # 后；作者/资源/外观不进正文。
    path = _write_map(tmp_path / "map.cxl")
    assert _lines(path) == _EXPECTED


def test_uppercase_suffix(tmp_path):
    path = _write_map(tmp_path / "MAP.CXL")
    assert _lines(path) == _EXPECTED


def test_no_proposition_list_pairs_connections(tmp_path):
    # 无 proposition-list 时由连接
    # 表配对概念→连接词→概念，概
    # 念直连概念成箭头行。
    document = _MAP.split("<proposition-list>")[0] + "</map></cmap>"
    document = document.replace(
        "</connection-list>",
        '<connection id="k5" from-id="c4" to-id="c1"/></connection-list>',
    )
    path = _write_map(tmp_path / "pairs.cxl", document)
    assert _lines(path) == [
        "光合作用概念图",
        "土壤 → 植物",
        "植物 — 需要 — 阳光",
        "阳光 — 驱动 — 光合作用",
    ]


def test_label_fallback_and_duplicate_id(tmp_path):
    # @label 缺失退到元素文本；重
    # id 首个胜，后写的同 id 不覆
    # 盖。
    document = (
        "<cmap><map><concept-list>"
        '<concept id="c1">甲</concept>'
        '<concept id="c1" label="乙"/>'
        '<concept id="c2" label="丙"/>'
        "</concept-list></map></cmap>"
    )
    path = _write_map(tmp_path / "dup.cxl", document)
    assert _lines(path) == ["甲", "丙"]


def test_garbage_wrong_shape_rejected(tmp_path):
    bad = tmp_path / "bad.cxl"
    bad.write_text("不是概念图", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    wrong = _write_map(
        tmp_path / "wrong.cxl",
        '<mindmap><concept id="c1" label="甲"/></mindmap>',
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    no_map = _write_map(
        tmp_path / "nomap.cxl",
        "<cmap><res-meta><title>只有题名</title></res-meta></cmap>",
    )
    assert classify_import_urls([no_map.as_uri()]) == []

    empty = tmp_path / "empty.cxl"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_no_concept_text_rejected(tmp_path):
    # 只有题名与连接词、没有概念
    # 文字不认。
    document = (
        "<cmap><res-meta><title>题名</title></res-meta><map>"
        '<concept-list><concept id="c1" label=""/></concept-list>'
        '<linking-phrase-list><linking-phrase id="l1" label="需要"/>'
        "</linking-phrase-list></map></cmap>"
    )
    path = _write_map(tmp_path / "empty.cxl", document)
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_map(folder / "2.cxl")
    (folder / "3.cxl").write_text("不是概念图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cxl_inside_archive_not_recursive(tmp_path):
    inner = _write_map(tmp_path / "a.cxl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.cxl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cxl_accepted_bad_and_cap(tmp_path):
    path = _write_map(tmp_path / "map.cxl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CmapTools 概念图 .cxl" in usage_text("0.0.0")

    bad = tmp_path / "bad.cxl"
    bad.write_text("不是概念图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CmapTools 概念图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CmapTools 概念图" in decision.stderr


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


def test_text_dialog_cxl_expands_and_filter_lists_it(tmp_path):
    path = _write_map(tmp_path / "map.cxl")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xmmat *.smmx *.cxl *.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["map.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_cxl(tmp_path):
    path = _write_map(tmp_path / "map.cxl")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_one_phrase_many_targets(tmp_path):
    # 一个连接词连多个目标概念时
    # 逐对成行，源概念重复出现是
    # 正文不去重。
    document = (
        "<cmap><map>"
        '<concept-list><concept id="c1" label="植物"/>'
        '<concept id="c2" label="阳光"/>'
        '<concept id="c3" label="水分"/></concept-list>'
        '<linking-phrase-list><linking-phrase id="l1" label="需要"/>'
        "</linking-phrase-list>"
        "<connection-list>"
        '<connection id="k1" from-id="c1" to-id="l1"/>'
        '<connection id="k2" from-id="l1" to-id="c2"/>'
        '<connection id="k3" from-id="l1" to-id="c3"/>'
        "</connection-list></map></cmap>"
    )
    path = _write_map(tmp_path / "many.cxl", document)
    assert _lines(path) == ["植物 — 需要 — 阳光", "植物 — 需要 — 水分"]
