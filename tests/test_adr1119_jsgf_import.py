"""JSGF .jsgf 导入（ADR-1119）。

盘点：语音文法族已认
GRXML .grxml（ADR-1011），
解析器生成器族已认
ANTLR/JavaCC/Bison/Flex/
Menhir/ocamllex/Jison/
Coco/R/SableCC/LALRPOP/
BNFC/SDF3/Rascal/Alex/
JJTree/Lezer/Lemon/Pegen/
Marpa/Pegex/Treetop/
Citrus 等，唯 Java Speech
API 的 JSGF 语音识别文法
.jsgf 全路不认。严格对账
单元：#JSGF V1.0 头行
（可带字符集/区域）、恰
好一个 grammar 限定名、
import 导入（限定名或
.* 通配、不许重复）、规
则（至少一条且至少一条
public 入口、规则名不许
重复、保留字不许作规则
名或裸词元）、表达式选
择 | 与并置序列、条目权
重 /数值//后缀量词 * +/
标签 { ... }、原子（裸
词元/双引号引用串/规则
引用含限定名与特殊引用
<NULL>/<VOID>/括号组/
可选组）；形不符整份拒
绝，文法抽成单个纯文本
.txt 进同一缓存与文本预
览队列，不验证引用、不
做识别；顶层拖放/粘贴/
命令行/转发、文本对话
框、文件夹内成员都认；
压缩包内成员不递归。测
试数据手写同形结构（含
注释/GBK）。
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


_DOCUMENT = """#JSGF V1.0;
grammar com.example.commands;
import <com.example.numbers.*>;
public <command> = <action> <object>;
<action> = open | close | save;
<object> = the file | the window;
"""
_EXPECTED = [
    "JSGF 文法 commands",
    "JSGF 版本 V1.0",
    "文法名 com.example.commands",
    "导入 <com.example.numbers.*>",
    "公开规则 <command>: <action> <object>",
    "规则 <action>: open | close | save",
    "规则 <object>: the file | the window",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "commands.jsgf")
    assert _lines(path) == _EXPECTED


def test_full_shape(tmp_path):
    document = (
        "// 演示文法\n"
        "#JSGF V1.0 UTF-8 en-US;\n"
        "/* 块注释 */ grammar demo;\n"
        "import <other.grammar.*>;\n"
        "import <other.grammar.digit>;\n"
        "public <main> = [please] "
        "(/0.6/ yes {affirmative} | /0.4/ no {negative}) <digit>+;\n"
        "<digit> = 0 | 1 | 2;\n"
        '<phrase> = "don\'t stop" e-mail <NULL> | <VOID>;\n'
        "<repeat> = (ha)* [again] {done};\n"
        "<qualified> = <other.grammar.digit> <my-rule>;\n"
        "<my-rule> = /1/ ok;\n"
    )
    path = _write_doc(tmp_path / "full.jsgf", document)
    lines = _lines(path)
    assert lines[0] == "JSGF 文法 full"
    assert "JSGF 版本 V1.0" in lines
    assert "字符集 UTF-8" in lines
    assert "区域 en-US" in lines
    assert "文法名 demo" in lines
    assert "导入 <other.grammar.*>" in lines
    assert "导入 <other.grammar.digit>" in lines
    assert (
        "公开规则 <main>: [please] "
        "(/0.6/ yes {affirmative} | /0.4/ no {negative}) <digit>+"
    ) in lines
    assert "规则 <digit>: 0 | 1 | 2" in lines
    assert '规则 <phrase>: "don\'t stop" e-mail <NULL> | <VOID>' in lines
    assert "规则 <repeat>: (ha)* [again] {done}" in lines
    assert "规则 <qualified>: <other.grammar.digit> <my-rule>" in lines
    assert "规则 <my-rule>: /1/ ok" in lines


def test_minimal_grammar(tmp_path):
    document = "#JSGF V1.0;\ngrammar bare;\npublic <start> = hello;\n"
    path = _write_doc(tmp_path / "bare.jsgf", document)
    assert _lines(path) == [
        "JSGF 文法 bare",
        "JSGF 版本 V1.0",
        "文法名 bare",
        "公开规则 <start>: hello",
    ]


def test_gbk_jsgf(tmp_path):
    document = _DOCUMENT.replace(
        "public <command>", "// 命令文法（全部）\npublic <command>"
    )
    path = tmp_path / "commands.jsgf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "JSGF 文法 commands"
    assert lines[-1] == _EXPECTED[-1]


_HEAD = "#JSGF V1.0;\ngrammar g;\n"
_RULE = "public <start> = hello;\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.jsgf": "",
        "comments-only.jsgf": "// 只有注释\n",
        "prose.jsgf": "这不是 文法\nhello world\n",
        "no-header.jsgf": "grammar g;\n" + _RULE,
        "bad-version.jsgf": "#JSGF V2.0;\ngrammar g;\n" + _RULE,
        "header-no-semi.jsgf": "#JSGF V1.0\ngrammar g;\n" + _RULE,
        "header-extra.jsgf": "#JSGF V1.0 UTF-8 en-US extra;\ngrammar g;\n" + _RULE,
        "no-grammar.jsgf": "#JSGF V1.0;\n" + _RULE,
        "dup-grammar.jsgf": _HEAD + "grammar h;\n" + _RULE,
        "grammar-no-semi.jsgf": "#JSGF V1.0;\ngrammar g\n" + _RULE,
        "reserved-grammar.jsgf": "#JSGF V1.0;\ngrammar public;\n" + _RULE,
        "dup-import.jsgf": _HEAD + "import <a.b.*>;\nimport <a.b.*>;\n" + _RULE,
        "bare-import.jsgf": _HEAD + "import a.b;\n" + _RULE,
        "import-after-rule.jsgf": _HEAD + _RULE + "import <a.b.*>;\n",
        "no-rules.jsgf": _HEAD,
        "no-public.jsgf": _HEAD + "<start> = hello;\n",
        "dup-rule.jsgf": _HEAD + _RULE + "public <start> = bye;\n",
        "reserved-rule.jsgf": _HEAD + "public <public> = hello;\n",
        "null-rule.jsgf": _HEAD + "public <NULL> = hello;\n",
        "digit-rule.jsgf": _HEAD + "public <9lives> = hello;\n",
        "missing-equals.jsgf": _HEAD + "public <start> hello;\n",
        "missing-semi.jsgf": _HEAD + "public <start> = hello\n",
        "empty-rule.jsgf": _HEAD + "public <start> = ;\n",
        "empty-branch.jsgf": _HEAD + "public <start> = hello |;\n",
        "leading-bar.jsgf": _HEAD + "public <start> = | hello;\n",
        "empty-group.jsgf": _HEAD + "public <start> = ();\n",
        "unclosed-group.jsgf": _HEAD + "public <start> = (hello;\n",
        "empty-optional.jsgf": _HEAD + "public <start> = [];\n",
        "optional-star.jsgf": _HEAD + "public <start> = [hello]*;\n",
        "double-quantifier.jsgf": _HEAD + "public <start> = hello**;\n",
        "quantifier-first.jsgf": _HEAD + "public <start> = * hello;\n",
        "unclosed-reference.jsgf": _HEAD + "public <start> = <digit;\n",
        "empty-reference.jsgf": _HEAD + "public <start> = <>;\n",
        "reserved-token.jsgf": _HEAD + "public <start> = grammar;\n",
        "trailing-dot-token.jsgf": _HEAD + "public <start> = hello.;\n",
        "unclosed-quote.jsgf": _HEAD + 'public <start> = "hello;\n',
        "empty-quote.jsgf": _HEAD + 'public <start> = "";\n',
        "bad-weight.jsgf": _HEAD + "public <start> = /x/ hello;\n",
        "negative-weight.jsgf": _HEAD + "public <start> = /-0.5/ hello;\n",
        "double-weight.jsgf": _HEAD + "public <start> = /0.5/ /0.4/ hello;\n",
        "weight-only.jsgf": _HEAD + "public <start> = /0.5/;\n",
        "empty-tag.jsgf": _HEAD + "public <start> = hello {};\n",
        "nested-tag.jsgf": _HEAD + "public <start> = hello {a {b}};\n",
        "unclosed-tag.jsgf": _HEAD + "public <start> = hello {done;\n",
        "unclosed-comment.jsgf": _HEAD + "/* 未闭合\n" + _RULE,
        "trailing.jsgf": _HEAD + _RULE + "hello\n",
        "semicolon-in-group.jsgf": _HEAD + "public <start> = (hello;);\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.jsgf")
    (folder / "3.jsgf").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_jsgf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "commands.jsgf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "commands.jsgf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_jsgf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "commands.jsgf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "JSGF .jsgf" in usage_text("0.0.0")

    bad = tmp_path / "bad.jsgf"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "JSGF里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个JSGF" in decision.stderr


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


def test_text_dialog_jsgf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "commands.jsgf")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc "
        "*.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 "
        "*.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl "
        "*.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne "
        "*.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex "
        "*.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll "
        "*.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt "
        "*.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["commands.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "commands.JSGF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
