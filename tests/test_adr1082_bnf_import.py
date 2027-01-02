"""BNF .bnf 导入（ADR-1082）。

盘点：EBNF .ebnf（ADR-1081）
已认，唯同族的经典 BNF 文法
.bnf 全路不认。严格对账单元：
规则 <name> ::= 备选表，备选
|、符号并置连接，非终端
<name>、终端串与裸终端词，#
行注释，规则无收尾符、下一
<name> ::= 即新规则头，形不
符整份拒绝，文法抽成单个纯
文本 .txt 进同一缓存与文本
预览队列，只渲染不验证引用；
顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都
认；压缩包内成员不递归。测
试数据手写同形结构（含注释/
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


_DOCUMENT = """# 温度表达式文法

<expr> ::= <term> | <expr> "+" <term> | <expr> "-" <term>
<term> ::= <number> | "(" <expr> ")"
<number> ::= <digit> | <digit> <number>
<digit> ::= "0" | "1" | "2"
"""
_EXPECTED = [
    "BNF 文法 TempExpr",
    "规则 <expr> ::=",
    "  备选 <term>",
    '  备选 <expr> "+" <term>',
    '  备选 <expr> "-" <term>',
    "结束",
    "规则 <term> ::=",
    "  备选 <number>",
    '  备选 "(" <expr> ")"',
    "结束",
    "规则 <number> ::=",
    "  备选 <digit>",
    "  备选 <digit> <number>",
    "结束",
    "规则 <digit> ::=",
    '  备选 "0"',
    '  备选 "1"',
    '  备选 "2"',
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.bnf")
    assert _lines(path) == _EXPECTED


def test_kinds_bare_empty_names_and_comment(tmp_path):
    document = (
        '# 注释里的 "引号" 不算终端\n'
        "<opt sign> ::= \"+\" | '-' |\n"
        "<assign-stmt> ::= <name> = <value> ;\n"
        "<name> ::= letter\n"
        '<value> ::= "温度" | <number>\n'
    )
    path = _write_doc(tmp_path / "Assign.bnf", document)
    lines = _lines(path)
    assert lines[0] == "BNF 文法 Assign"
    assert "规则 <opt sign> ::=" in lines
    assert "  备选 （空）" in lines
    assert "  备选 <name> = <value> ;" in lines
    assert "  备选 letter" in lines
    assert '  备选 "温度"' in lines
    assert lines[-1] == "结束"


def test_gbk_bnf(tmp_path):
    document = _DOCUMENT.replace("# 温度表达式文法", "# 温度表达式文法（全部）")
    path = tmp_path / "TempExpr.bnf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "BNF 文法 TempExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.bnf": "",
        "comment-only.bnf": "# 只有注释\n",
        "plain.bnf": "这不是文法\n",
        "no-define.bnf": "<expr> <number>\n",
        "single-equals.bnf": '<expr> = "x"\n',
        "dup-rule.bnf": _DOCUMENT + '<expr> ::= "x"\n',
        "empty-name.bnf": '<> ::= "x"\n',
        "digit-name.bnf": '<1expr> ::= "x"\n',
        "unclosed-nonterminal.bnf": '<expr ::= "x"\n',
        "unclosed-string.bnf": '<expr> ::= "x\n',
        "empty-string.bnf": '<expr> ::= ""\n',
        "define-in-rhs.bnf": '<expr> ::= "x" ::= "y"\n',
        "stray-gt.bnf": '<expr> ::= "x" >\n',
        "non-ascii-name.bnf": '<表达式> ::= "x"\n',
        "non-ascii-bare.bnf": "<expr> ::= 表达式\n",
        "bare-head.bnf": 'expr ::= "x"\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.bnf")
    (folder / "3.bnf").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_bnf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "TempExpr.bnf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "TempExpr.bnf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_bnf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.bnf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "BNF .bnf" in usage_text("0.0.0")

    bad = tmp_path / "bad.bnf"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "BNF里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个BNF" in decision.stderr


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


def test_text_dialog_bnf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.bnf")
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
        "*.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["TempExpr.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.BNF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
