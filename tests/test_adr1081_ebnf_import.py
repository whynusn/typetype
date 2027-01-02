"""EBNF .ebnf 导入（ADR-1081）。

盘点：ABNF .abnf（ADR-1080）
已认，唯同族的 ISO/IEC 14977
EBNF 文法 .ebnf 全路不认。严
格对账单元：规则 name = 定义
表以 ; 或 . 收尾，备选 |、连
接 ,、n * 重复、- 例外、终端
串、特殊序列 ?...?、分组 ()、
可选 []、重复 {}，(* *) 注释
可嵌套，形不符整份拒绝，文法
抽成单个纯文本 .txt 进同一缓
存与文本预览队列，只渲染不验
证引用；顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹
内成员都认；压缩包内成员不递
归。测试数据手写同形结构（含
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


_DOCUMENT = """(* 温度表达式文法 *)

expr = term, { ("+" | "-"), term };
term = number | "(", expr, ")";
number = digit, {digit}, [".", digit, {digit}].
digit = "0" | "1" | "2";
"""
_EXPECTED = [
    "EBNF 文法 TempExpr",
    "规则 expr =",
    '  备选 term, { ("+" | "-"), term }',
    "结束",
    "规则 term =",
    "  备选 number",
    '  备选 "(", expr, ")"',
    "结束",
    "规则 number =",
    '  备选 digit, {digit}, [".", digit, {digit}]',
    "结束",
    "规则 digit =",
    '  备选 "0"',
    '  备选 "1"',
    '  备选 "2"',
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.ebnf")
    assert _lines(path) == _EXPECTED


def test_kinds_repetition_exception_special_and_empty(tmp_path):
    document = (
        "(* 外层 (* 内层 *) 注释 *)\n"
        "message = 3 * header, [body], ? any text ?;\n"
        "header = name, ':', value - ';';\n"
        "trailer = ;\n"
        "sign = '+' | '-' | ;\n"
    )
    path = _write_doc(tmp_path / "Message.ebnf", document)
    lines = _lines(path)
    assert lines[0] == "EBNF 文法 Message"
    assert "规则 message =" in lines
    assert "  备选 3 * header, [body], ? any text ?" in lines
    assert "  备选 name, ':', value - ';'" in lines
    assert "  备选 （空）" in lines
    assert lines[-1] == "结束"


def test_gbk_ebnf(tmp_path):
    document = _DOCUMENT.replace("(* 温度表达式文法 *)", "(* 温度表达式文法（全部） *)")
    path = tmp_path / "TempExpr.ebnf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "EBNF 文法 TempExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.ebnf": "",
        "plain.ebnf": "这不是文法\n",
        "no-equals.ebnf": "expr number;\n",
        "no-terminator.ebnf": 'expr = "x"\n',
        "dup-rule.ebnf": _DOCUMENT + 'expr = "x";\n',
        "empty-group.ebnf": "expr = ();\n",
        "empty-option.ebnf": "expr = [];\n",
        "empty-repeat.ebnf": "expr = {};\n",
        "empty-nested-alt.ebnf": 'expr = ("x" | );\n',
        "unclosed-string.ebnf": 'expr = "x;\n',
        "unclosed-group.ebnf": 'expr = ("x";\n',
        "unclosed-comment.ebnf": '(* 注释\nexpr = "x";\n',
        "unclosed-special.ebnf": "expr = ? text;\n",
        "empty-string.ebnf": 'expr = "";\n',
        "empty-special.ebnf": "expr = ??;\n",
        "zero-repeat.ebnf": 'expr = 0 * "x";\n',
        "repeat-no-primary.ebnf": "expr = 3 * ;\n",
        "exception-no-primary.ebnf": 'expr = "x" - ;\n',
        "double-exception.ebnf": "expr = a - b - c;\n",
        "stray-char.ebnf": 'expr = "x" @;\n',
        "digit-name.ebnf": '1expr = "x";\n',
        "comma-no-term.ebnf": 'expr = "x", ;\n',
        "leading-comma.ebnf": 'expr = , "x";\n',
        "non-ascii-ident.ebnf": '表达式 = "x";\n',
        "trailing.ebnf": _DOCUMENT + "garbage\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ebnf")
    (folder / "3.ebnf").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ebnf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "TempExpr.ebnf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "TempExpr.ebnf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ebnf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.ebnf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "EBNF .ebnf" in usage_text("0.0.0")

    bad = tmp_path / "bad.ebnf"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "EBNF里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个EBNF" in decision.stderr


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


def test_text_dialog_ebnf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.ebnf")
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
    path = _write_doc(tmp_path / "TempExpr.EBNF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
