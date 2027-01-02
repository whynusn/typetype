"""Drools 规则 .drl 导入（ADR-1025）。

盘点：规则族已认
Notation3 .n3、RIF .rif、
CLIPS .clp，唯 Drools 规
则引擎的 .drl 全路不认。
格式是 package/import/
global/declare/function/
query/rule 顶层构造，//
与 /* */ 注释。改：严格
对账顶层构造/规则属性/
when-then 两侧/重名，未
知构造整份拒绝，类型与
规则抽成单个纯文本 .txt
进同一缓存与文本预览队
列，then 动作只渲染不执
行、不跟随 import；顶层
拖放/粘贴/命令行/转发、
文本对话框、文件夹内成
员都认；压缩包内成员不
递归。测试数据手写同形
结构（含事件声明/查询/
优先级/GBK）。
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
    "// 诊所规则\n"
    "package com.example.clinic;\n"
    "import com.example.Person;\n"
    "import function com.example.Helpers.greet;\n"
    "global java.util.List results;\n"
    "declare Person\n"
    "  @key\n"
    "  name : String\n"
    "  age : int = 0\n"
    "end\n"
    "declare StockTick\n"
    "  @role( event )\n"
    "  @timestamp( ts )\n"
    "  symbol : String\n"
    "  ts : long\n"
    "end\n"
    "function String shout(String name) {\n"
    '  return "你好 " + name;\n'
    "}\n"
    'query "adults" (int $min)\n'
    "  $p : Person( age >= $min )\n"
    "end\n"
    'rule "greet"\n'
    "  salience 10\n"
    '  agenda-group "clinic"\n'
    "  no-loop true\n"
    "when\n"
    "  $p : Person( name != null, age >= 18 )\n"
    "  not Greeted( name == $p.name )\n"
    "then\n"
    "  insert(new Greeted($p.getName()));\n"
    "  System.out.println(shout($p.getName()));\n"
    "end\n"
)
_EXPECTED = [
    "Drools 规则",
    "包 com.example.clinic",
    "导入 com.example.Person",
    "导入 function com.example.Helpers.greet",
    "全局变量 results：java.util.List",
    "类型 Person：name：String（@key）；age：int = 0",
    "类型 StockTick：symbol：String；ts：long（@role(event) @timestamp(ts)）",
    '函数 shout（String name）：String；return "你好 " + name;',
    "查询 adults（int $min）：$p : Person(age >= $min)",
    "规则 greet（优先级 10；议程组 clinic；防循环 true）："
    "若 $p : Person(name != null, age >= 18) "
    "not Greeted(name == $p.name)，"
    "则 insert(new Greeted($p.getName())); "
    "System.out.println(shout($p.getName()));",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_constructs_query_and_rule(tmp_path):
    path = _write_doc(tmp_path / "clinic.drl")
    assert _lines(path) == _EXPECTED


def test_trait_enum_and_extends(tmp_path):
    document = (
        "declare trait Named\n"
        "  name : String\n"
        "end\n"
        "declare enum Color\n"
        "  RED, GREEN, BLUE\n"
        "end\n"
        'rule "base" when Person() then insert(new Seen()); end\n'
        'rule "child" extends "base" lock-on-active\n'
        "when $p : Person( age < 18 ) then System.out.println($p); end\n"
    )
    path = _write_doc(tmp_path / "shapes.drl", document)
    assert _lines(path) == [
        "Drools 规则",
        "特征 Named：name：String",
        "枚举 Color：RED；GREEN；BLUE",
        "规则 base：若 Person()，则 insert(new Seen());",
        "规则 child（继承 base）（激活锁定）："
        "若 $p : Person(age < 18)，则 System.out.println($p);",
    ]


def test_gbk_drl(tmp_path):
    document = (
        "declare Person\n"
        "  name : String\n"
        "end\n"
        'rule "打招呼" when $p : Person() '
        'then System.out.println("你好"); end\n'
    )
    path = tmp_path / "demo.drl"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "Drools 规则",
        "类型 Person：name：String",
        '规则 打招呼：若 $p : Person()，则 System.out.println("你好");',
    ]


def test_bad_shape_and_no_construct_rejected(tmp_path):
    cases = {
        "empty.drl": "",
        "plain.drl": "这不是规则",
        "comment.drl": "// 只有注释\n",
        "package-only.drl": "package com.example;\nimport com.example.Person;\n",
        "unknown.drl": "widget thing end\n",
        "no-when.drl": 'rule "r" Person() then insert(new X()); end\n',
        "no-then.drl": 'rule "r" when Person() insert(new X()); end\n',
        "empty-lhs.drl": 'rule "r" when then insert(new X()); end\n',
        "empty-rhs.drl": 'rule "r" when Person() then end\n',
        "no-end.drl": 'rule "r" when Person() then insert(new X());\n',
        "dup-rule.drl": (
            'rule "r" when A() then x(); end\nrule "r" when B() then y(); end\n'
        ),
        "dup-declare.drl": "declare A x : int end\ndeclare A y : int end\n",
        "unknown-attr.drl": 'rule "r" speed 1 when A() then x(); end\n',
        "dup-attr.drl": 'rule "r" salience 1 salience 2 when A() then x(); end\n',
        "empty-declare.drl": "declare A end\n",
        "bad-field.drl": "declare A name String end\n",
        "empty-query.drl": 'query "q" end\n',
        "empty-function.drl": "function void f() {}\n",
        "dup-package.drl": "package a;\npackage b;\ndeclare A x : int end\n",
        "unbalanced.drl": 'rule "r" when A( then x(); end\n',
        "unclosed-string.drl": 'rule "r when A() then x(); end\n',
        "unclosed-comment.drl": "/* 未闭合\ndeclare A x : int end\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.drl")
    (folder / "3.drl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_drl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.drl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.drl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_drl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "clinic.drl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Drools 规则 .drl" in usage_text("0.0.0")

    bad = tmp_path / "bad.drl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Drools 规则里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Drools 规则" in decision.stderr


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


def test_text_dialog_drl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "clinic.drl")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.owx *.clp *.drl *.prolog *.mzn *.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["clinic.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.DRL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
