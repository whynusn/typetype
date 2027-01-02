"""SimpleMind 导图导入（ADR-964）。

盘点：大纲/思维导图侧已认 XMind、
FreeMind .mm、OPML（ADR-882）与
MindManager .mmap（ADR-963），唯
SimpleMind 原生导图 .smmx 全路不
认——主题与备注只能在 SimpleMind
里逐个复制。格式实为 zip 包
（document/mindmap.xml 是导图本
体，topics 扁平列表靠 @parent 指
回 @id、主题文字在 @text），同一
XML 裸存同认。改：有界解析抽主
题与备注成单个纯文本 .txt 进同一
缓存与文本预览队列，层级由缩进
表达；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员都
认；根形不符、没有主题文字不
认，压缩包内成员不递归。测试数
据手写包结构（与真实文件同形，
含样式/预览成员）。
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
<simplemind-mindmaps gen-version="5" generator="SimpleMind">
  <mindmap>
    <meta guid="abc" title="样式秘密"/>
    <topics>
      <topic id="0" parent="-1" guid="g0" text="中心主题">
        <note text="中心备注&#10;第二行"/>
        <label text="重要"/>
      </topic>
      <topic id="1" parent="0" text="分支一"/>
      <topic id="2" parent="1" text="叶子"/>
      <topic id="3" parent="0" text="分支二"/>
      <topic id="4" parent="-1" text="第二中心"/>
    </topics>
    <relations>
      <relation source="1" target="3" text="依赖关系"/>
      <relation source="2" target="3"/>
    </relations>
  </mindmap>
</simplemind-mindmaps>
"""
_EXPECTED = [
    "中心主题（重要）",
    "  中心备注",
    "  第二行",
    "  分支一",
    "    叶子",
    "  分支二",
    "第二中心",
    "依赖关系",
]


def _write_package(path, document=_MAP, extra=()):
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("document/mindmap.xml", document)
        bundle.writestr("document/preview.png", b"\x89PNG")
        for name, data in extra:
            bundle.writestr(name, data)
    return path


def test_smmx_topics_notes_labels_and_hierarchy(tmp_path):
    # 中心/子主题缩进层级（@parent
    # 建树），备注缩进一层跟随、标
    # 签并标题行尾，多中心与跨连线
    # 标签殿后；meta 不进正文。
    path = _write_package(tmp_path / "plan.smmx")
    assert _lines(path) == _EXPECTED


def test_uppercase_suffix(tmp_path):
    path = _write_package(tmp_path / "PLAN.SMMX")
    assert _lines(path) == _EXPECTED


def test_plain_xml_and_mindmap_root_forms(tmp_path):
    # 同一 XML 裸存、根直接是带
    # topics 的 mindmap，同口径。
    path = tmp_path / "plan.smmx"
    path.write_text(_MAP, encoding="utf-8")
    assert _lines(path) == _EXPECTED
    inner = _MAP.split("<mindmap>", 1)[1].rsplit("</mindmap>", 1)[0]
    path = tmp_path / "root.smmx"
    path.write_text(f"<mindmap>{inner}</mindmap>", encoding="utf-8")
    assert _lines(path) == _EXPECTED


def test_rtf1_markers_and_line_breaks_decoded(tmp_path):
    document = (
        "<simplemind-mindmaps><mindmap><topics>"
        r'<topic id="0" parent="-1" textfmt="rtf1" '
        r'text="\*粗体\*与\/斜体\/\N第二行">'
        r'<note textfmt="rtf1" text="\_备注\_\N续行"/>'
        "</topic>"
        '<topic id="1" parent="0" text="普通\\反斜杠"/>'
        "</topics></mindmap></simplemind-mindmaps>"
    )
    path = _write_package(tmp_path / "rtf.smmx", document)
    assert _lines(path) == [
        "粗体与斜体",
        "第二行",
        "  备注",
        "  续行",
        "  普通\\反斜杠",
    ]


def test_duplicate_orphan_and_cycle_topics(tmp_path):
    # 同文不去重；父缺失的孤儿回顶
    # 层；环形引用不死循环、不丢。
    document = (
        "<simplemind-mindmaps><mindmap><topics>"
        '<topic id="0" parent="-1" text="重复"/>'
        '<topic id="1" parent="0" text="重复"/>'
        '<topic id="2" parent="99" text="孤儿"/>'
        "</topics></mindmap></simplemind-mindmaps>"
    )
    path = _write_package(tmp_path / "dup.smmx", document)
    assert _lines(path) == ["重复", "  重复", "孤儿"]

    cycle = (
        "<simplemind-mindmaps><mindmap><topics>"
        '<topic id="0" parent="1" text="甲"/>'
        '<topic id="1" parent="0" text="乙"/>'
        "</topics></mindmap></simplemind-mindmaps>"
    )
    path = _write_package(tmp_path / "cycle.smmx", cycle)
    assert _lines(path) == ["甲", "乙"]


def test_garbage_and_wrong_shape_rejected(tmp_path):
    bad = tmp_path / "bad.smmx"
    bad.write_text("不是导图", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    # zip 包里没有 mindmap.xml：改后
    # 缀的压缩包不冒充导图。
    no_doc = tmp_path / "nodoc.smmx"
    with zipfile.ZipFile(no_doc, "w") as bundle:
        bundle.writestr("readme.txt", "正文")
    assert classify_import_urls([no_doc.as_uri()]) == []

    wrong = _write_package(
        tmp_path / "wrong.smmx",
        '<mindmap><topics><topic id="0" parent="-1" text="x"/></topics></mindmap>'.replace(
            "mindmap", "othermap"
        ),
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    empty = tmp_path / "empty.smmx"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_no_topic_text_rejected(tmp_path):
    document = (
        "<simplemind-mindmaps><mindmap>"
        '<meta title="样式秘密"/><topics>'
        '<topic id="0" parent="-1" text=""/>'
        "</topics></mindmap></simplemind-mindmaps>"
    )
    path = _write_package(tmp_path / "empty.smmx", document)
    assert classify_import_urls([path.as_uri()]) == []


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_package(folder / "2.smmx")
    (folder / "3.smmx").write_text("不是导图", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_smmx_inside_archive_not_recursive(tmp_path):
    inner = _write_package(tmp_path / "a.smmx")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.smmx")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_smmx_accepted_bad_and_cap(tmp_path):
    path = _write_package(tmp_path / "plan.smmx")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SimpleMind 导图 .smmx" in usage_text("0.0.0")

    bad = tmp_path / "bad.smmx"
    bad.write_text("不是导图", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SimpleMind 导图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SimpleMind 导图" in decision.stderr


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


def test_text_dialog_smmx_expands_and_filter_lists_it(tmp_path):
    path = _write_package(tmp_path / "plan.smmx")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xmmat *.smmx *.cxl *.gexf *.xgmml *.tgf *.gv *.net *.sif *.gw *.lgr *.tlp *.gdf *.dl *.puml *.plantuml *.mmd *.mermaid *.d2 *.bpmn *.dmn *.cmmn *.archimate *.xmi *.uml *.ecore *.owl *.ttl *.jsonld *.nt *.nq *.trig *.rq *.sparql *.graphql *.gql *.proto *.thrift *.capnp *.fbs *.avsc *.avpr *.xsd *.rng *.sch *.dtd *.rnc *.yang *.asn *.asn1 *.wsdl *.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in _FakeFileDialog.filters[0]
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["plan.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_smmx(tmp_path):
    path = _write_package(tmp_path / "plan.smmx")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
