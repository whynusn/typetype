"""textX .tx 导入（ADR-1092）。

盘点：Xtext .xtext
（ADR-1091）已认，唯其 Python
继承者 textX 文法 .tx 全路不
认。严格对账单元：开头 import
点分文法名、reference 语言名
（可 as 别名，不读外部文件），
规则「名[参数]: 体;」；规则体
有序选择 | 分隔、序列并置，元
素含赋值 =/*=/+=/?=、字符串/
正则匹配、规则引用、链接引用
[类(:|匹配规则(|RREL)?)?]、
分组、谓词 !/& 前缀，后缀重复
?/*/+/#（# 只许分组）可带重
复修饰符 [...]，尾随 - 匹配
抑制；形不符整份拒绝，文法抽
成单个纯文本 .txt 进同一缓存
与文本预览队列，只渲染不验证
引用/导入目标；顶层拖放/粘贴/
命令行/转发、文本对话框、文件
夹内成员都认；压缩包内成员不
递归。测试数据手写同形结构
（含注释/GBK）。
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


_DOCUMENT = """// 问候语言
import component.types
Model: greetings+=Greeting[','];
Greeting: 'Hello' name=ID '!';
Comment: /\\/\\/.*$/;
"""
_EXPECTED = [
    "textX 文法 hello",
    "导入文法 component.types",
    "规则 Model:",
    "  备选 greetings+=Greeting[',']",
    "结束",
    "规则 Greeting:",
    "  备选 'Hello' name=ID '!'",
    "结束",
    "规则 Comment:",
    "  备选 /\\/\\/.*$/",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "hello.tx")
    assert _lines(path) == _EXPECTED


def test_params_unordered_predicate_suppression_and_rrel(tmp_path):
    document = (
        "reference other-lang as other\n"
        "reference plain\n"
        "Model: packages*=Package;\n"
        "Package: 'package' name=ID '{' elements*=Element '}';\n"
        "Element: Package | Task;\n"
        "Task: 'task' name=ID steps+=ID[',' eolterm] "
        "next=[Task] static?='static';\n"
        "Attribute: 'attr' ref=[Class:FQN|^packages*.classes] "
        "other_ref=[other.Class] plain_ref=[Class|FQN] name=ID;\n"
        "FQN[split='/']: ID('/' ID)*;\n"
        "FullyQualifiedID[noskipws]: /\\s*/- QuotedID+['.'] /\\s*/-;\n"
        "QuotedID: '\"'?- ID '\"'?-;\n"
        "Choice: ('a' 'b')# | !'x' 'y' | &'z' 'w';\n"
        "Numbers: values+=INT[/,|;/] total=NUMBER;\n"
    )
    path = _write_doc(tmp_path / "full.tx", document)
    lines = _lines(path)
    assert lines[0] == "textX 文法 full"
    assert "引用语言 other-lang as other" in lines
    assert "引用语言 plain" in lines
    assert "  备选 packages*=Package" in lines
    assert (
        "  备选 'task' name=ID steps+=ID[',' eolterm] "
        "next=[Task] static?='static'" in lines
    )
    assert "ref=[Class:FQN|^packages*.classes]" in " ".join(lines)
    assert "other_ref=[other.Class]" in " ".join(lines)
    assert "plain_ref=[Class|FQN]" in " ".join(lines)
    assert "规则 FQN[split='/']:" in lines
    assert "规则 FullyQualifiedID[noskipws]:" in lines
    assert "  备选 /\\s*/- QuotedID+['.'] /\\s*/-" in lines
    assert "  备选 '\"'?- ID '\"'?-" in lines
    assert "  备选 ( 'a' 'b' )#" in lines
    assert "  备选 !'x' 'y'" in lines
    assert "  备选 &'z' 'w'" in lines
    assert "  备选 values+=INT[/,|;/] total=NUMBER" in lines
    assert lines[-1] == "结束"


def test_gbk_textx(tmp_path):
    document = _DOCUMENT.replace("// 问候语言", "// 问候语言（全部）")
    path = tmp_path / "hello.tx"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "textX 文法 hello"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.tx": "",
        "comment-only.tx": "// 只有注释\n",
        "plain.tx": "这不是文法\n",
        "import-only.tx": "import component.types\n",
        "import-late.tx": "A: 'x';\nimport component.types\n",
        "dup-import.tx": "import a.b\nimport a.b\nA: 'x';\n",
        "bad-import.tx": "import a..b\nA: 'x';\n",
        "dup-reference.tx": "reference lang\nreference lang\nA: 'x';\n",
        "dup-alias.tx": "reference a as x\nreference b as x\nA: 'x';\n",
        "dup-rule.tx": "A: 'x';\nA: 'y';\n",
        "reserved-name.tx": "import: 'x';\n",
        "base-type.tx": "ID: 'x';\n",
        "dup-param.tx": "A[noskipws, noskipws]: 'x';\n",
        "param-number.tx": "A[split=1]: 'x';\n",
        "no-colon.tx": "A 'x';\n",
        "no-semicolon.tx": "A: 'x'\n",
        "empty-body.tx": "A: ;\n",
        "trailing-choice.tx": "A: 'x' | ;\n",
        "empty-group.tx": "A: ();\n",
        "unclosed-group.tx": "A: ('x';\n",
        "unclosed-string.tx": "A: 'x;\n",
        "empty-string.tx": "A: '';\n",
        "bad-escape.tx": "A: '\\s';\n",
        "empty-regex.tx": "A: //;\n",
        "bad-regex.tx": "A: /(/;\n",
        "unclosed-regex.tx": "A: /abc;\n",
        "double-repeat.tx": "A: 'x'**;\n",
        "unordered-simple.tx": "A: 'x'#;\n",
        "optional-modifier.tx": "A: B? [','];\n",
        "plain-assign-modifier.tx": "A: b=B[','];\n",
        "bool-assign-rule.tx": "A: flag?=ID;\n",
        "bool-assign-regex.tx": "A: flag?=/x/;\n",
        "dup-modifier.tx": "A: b+=B[',' ','];\n",
        "bad-modifier.tx": "A: b+=B[foo];\n",
        "bad-obj-ref.tx": "A: b=[C:];\n",
        "unassigned-obj-ref.tx": "A: [C];\n",
        "predicate-assign.tx": "A: !b=ID;\n",
        "double-suppression.tx": "A: 'x'--;\n",
        "unclosed-comment.tx": "/* 未闭合\nA: 'x';\n",
        "trailing-junk.tx": "A: 'x';\n@\n",
        "xtext-style.tx": "grammar org.example.X\nA: 'x';\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.tx")
    (folder / "3.tx").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_textx_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "hello.tx")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "hello.tx")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_textx_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "hello.tx")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "textX .tx" in usage_text("0.0.0")

    bad = tmp_path / "bad.tx"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "textX里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个textX" in decision.stderr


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


def test_text_dialog_textx_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "hello.tx")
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
        "*.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["hello.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "hello.TX")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
