"""XQuery 查询导入（ADR-1008）。

盘点：建模/语义侧已认 OWL（ADR-985）、
Turtle（ADR-986）、JSON-LD（ADR-987）、
N-Triples/N-Quads（ADR-988）、TriG
（ADR-989）、SPARQL（ADR-990）、GraphQL
（ADR-991）、Protobuf（ADR-992）、Thrift
（ADR-993）、Cap'n Proto（ADR-994）、
FlatBuffers（ADR-995）、Avro（ADR-996）、
XML Schema（ADR-998）、RELAX NG XML 形
（ADR-999）、Schematron（ADR-1000）、DTD
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）、
YANG（ADR-1003）、ASN.1（ADR-1004）、WSDL
（ADR-1005）、XSLT（ADR-1006）与 XProc
（ADR-1007），唯 XQuery .xq/.xquery 全路
不认——查询只能在文本编辑器里逐行看。格
式是版本/模块声明、命名空间与导入、变
量/选项/函数声明与 FLWOR 主表达式。改：
有界文本扫描抽声明与子句成单个纯文本
.txt 进同一缓存与文本预览队列；顶层拖放/
粘贴/命令行/转发、文本对话框、文件夹内
成员都认；语法损坏/没有可抽文字不认，压
缩包内成员不递归。测试数据手写同形结构
（含模块/类型选择/GBK 编码）。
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
    'xquery version "3.1" encoding "UTF-8";\n'
    "(: 图书目录查询 :)\n"
    'declare namespace ex = "http://example.com/ex";\n'
    "import module namespace util ="
    ' "http://example.com/lib/util" at "lib/util.xq";\n'
    "declare variable $limit as xs:integer := 100;\n"
    'declare option ex:mode "fast";\n'
    "declare function ex:total($books as element()*,"
    " $tax as xs:decimal) as xs:decimal {\n"
    "  sum($books/price) * $tax\n"
    "};\n"
    'for $book in doc("catalog.xml")/catalog/book\n'
    "let $price := $book/price\n"
    'where $price > 50 and $book/title != "for return"\n'
    "group by $genre := $book/genre\n"
    "order by $genre\n"
    "count $n\n"
    'return <shelf genre="{$genre}">'
    "<title>{$book/title/text()}</title> don't panic</shelf>\n"
)
_EXPECTED = [
    "XQuery 版本 3.1 编码 UTF-8",
    "说明 图书目录查询",
    "命名空间 ex http://example.com/ex",
    "导入模块 util lib/util util.xq",
    "变量 $limit as xs:integer := 100",
    "选项 ex:mode fast",
    "函数 ex:total $books as element()*, $tax as xs:decimal 返回 xs:decimal",
    "返回 sum($books/price)* $tax",
    "遍历 $book in doc(catalog.xml)/catalog/book",
    "绑定 $price := $book/price",
    "过滤 $price > 50 and $book/title != for return",
    "分组 $genre := $book/genre",
    "排序 $genre",
    "计数 $n",
    "返回 <shelf genre={$genre}><title>{$book/title/text()}</title>"
    " don't panic</shelf>",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_version_declarations_flwor_constructor(tmp_path):
    path = _write_doc(tmp_path / "catalog.xq")
    assert _lines(path) == _EXPECTED


def test_module_function_if_else_external(tmp_path):
    document = (
        'module namespace ex = "http://example.com/ex";\n'
        "(:~ 求和 :)\n"
        "declare function ex:main($x as xs:integer) as xs:integer {\n"
        "  if ($x > 0) then $x else 0\n"
        "};\n"
        "declare variable $y external;\n"
    )
    path = _write_doc(tmp_path / "lib.xquery", document)
    assert _lines(path) == [
        "模块 ex http://example.com/ex",
        "说明 求和",
        "函数 ex:main $x as xs:integer 返回 xs:integer",
        "条件 $x > 0",
        "否则",
        "变量 $y 外部",
    ]


def test_typeswitch_switch_try_context_schema(tmp_path):
    document = (
        'declare context item as element() := doc("in.xml");\n'
        "import schema namespace s ="
        ' "http://example.com/schema" at "s.xsd";\n'
        "typeswitch ($node)\n"
        "case $book as element(book) return $book/title\n"
        "default return try { error() } catch * { '失败' }\n"
    )
    path = _write_doc(tmp_path / "pick.xq", document)
    assert _lines(path) == [
        "上下文项 as element() := doc(in.xml)",
        "导入模式 s example.com/schema s.xsd",
        "类型选择 $node",
        "情形 $book as element(book)",
        "返回 $book/title",
        "默认",
        "返回",
        "尝试",
        "捕获 *",
    ]
    document = 'switch ($code)\ncase 1 return "一"\ndefault return "其他"\n'
    path = _write_doc(tmp_path / "code.xq", document)
    assert _lines(path) == ["选择 $code", "情形 1", "返回 一", "默认", "返回 其他"]


def test_nested_comment_and_window(tmp_path):
    document = (
        "(: 外层 (: 内层 :) 仍是注释 :)\n"
        "for tumbling window $w in (1, 2, 3)\n"
        "  start at $s when true()\n"
        "  end at $e when $e - $s eq 1\n"
        "return $w\n"
    )
    path = _write_doc(tmp_path / "win.xq", document)
    assert _lines(path) == [
        "说明 外层 (: 内层 :) 仍是注释",
        "翻滚窗口 $w in (1, 2, 3) start at $s when true() end at $e when $e - $s eq 1",
        "返回 $w",
    ]


def test_gbk_encoded_xquery(tmp_path):
    document = 'xquery version "3.1" encoding "GBK";\n(: 中文查询 :)\nreturn "图书"\n'
    path = tmp_path / "demo.xq"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == ["XQuery 版本 3.1 编码 GBK", "说明 中文查询", "返回 图书"]


def test_bad_shape_and_no_text_rejected(tmp_path):
    cases = {
        "empty.xq": "",
        "plain.xq": "这不是查询 只是散文而已",
        "version-only.xq": 'xquery version "3.1";\n',
        "module-only.xquery": (
            'module namespace ex = "http://example.com/ex";\n'
            'declare namespace ex = "http://example.com/ex";\n'
        ),
        "comment-only.xq": "(: 只有说明 :)\n",
        "unclosed-comment.xq": "(: 未闭合\nreturn 1\n",
        "unclosed-string.xq": 'declare variable $x := "未闭合;\n',
        "function-no-name.xq": "declare function ($x) { $x };\n",
        "function-no-parens.xq": "declare function ex:f $x { $x };\n",
        "import-no-uri.xq": "import module namespace ex = ;\nreturn 1\n",
        "import-schema-no-uri.xq": "import schema namespace s = ;\nreturn 1\n",
        "unbalanced.xq": "for $x in (1, 2 return $x\n",
        "declare-unknown.xq": "declare frobnicate;\nreturn 1\n",
        "variable-no-var.xq": "declare variable x := 1;\nreturn 1\n",
        "option-no-value.xq": "declare option ex:mode;\nreturn 1\n",
        "unclosed-constructor.xq": "return <book><title>书名\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.xq")
    (folder / "3.xquery").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_xquery_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.xq")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.xq")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_xquery_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "catalog.xq")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "XQuery .xq/.xquery" in usage_text("0.0.0")

    bad = tmp_path / "bad.xquery"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "XQuery 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个XQuery" in decision.stderr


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


def test_text_dialog_xquery_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "catalog.xquery")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.xsl *.xslt *.xpl *.xq *.xquery *.scxml *.vxml *.grxml *.ssml *.emma *.smil *.mml *.inkml *.n3 *.rif *.ofn *.obo *.shex *.omn *.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["catalog.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.XQUERY")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
