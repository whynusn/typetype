"""ABNF .abnf 导入（ADR-1080）。

盘点：ANTLR .g4（ADR-1079）
已认，唯同族的 RFC 5234 ABNF
文法 .abnf 全路不认。严格对账
单元：规则 name = 元素、增量
规则 name =/ 元素，元素含备
选 /、连接、重复、分组、可
选、字符值（含 %s/%i）、数
值 %x/%d/%b、散文值，; 注释
与缩进续行，形不符整份拒绝，
文法抽成单个纯文本 .txt 进同
一缓存与文本预览队列，只渲
染不验证引用；顶层拖放/粘
贴/命令行/转发、文本对话
框、文件夹内成员都认；压缩
包内成员不递归。测试数据手
写同形结构（含注释/GBK）。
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


_DOCUMENT = """; 温度表达式文法

expr = term *(("+" / "-") term)
term = number / "(" expr ")"
number = 1*DIGIT ["." 1*DIGIT]
DIGIT = %x30-39
"""
_EXPECTED = [
    "ABNF 文法 TempExpr",
    "规则 expr =",
    '  备选 term *(("+" / "-") term)',
    "结束",
    "规则 term =",
    "  备选 number",
    '  备选 "(" expr ")"',
    "结束",
    "规则 number =",
    '  备选 1*DIGIT ["." 1*DIGIT]',
    "结束",
    "规则 DIGIT =",
    "  备选 %x30-39",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.abnf")
    assert _lines(path) == _EXPECTED


def test_kinds_continuation_incremental_and_values(tmp_path):
    document = (
        "message = start-line\n"
        "          *(header CRLF)\n"
        "          CRLF\n"
        "          [body]\n"
        "message =/ trailer\n"
        'start-line = %s"GET" SP target\n'
        "note = <see prose>\n"
        "code = %d13.10 / %b1010\n"
    )
    path = _write_doc(tmp_path / "Message.abnf", document)
    lines = _lines(path)
    assert lines[0] == "ABNF 文法 Message"
    assert "规则 message =" in lines
    assert "  备选 start-line *(header CRLF) CRLF [body]" in lines
    assert "增量规则 message =/" in lines
    assert '  备选 %s"GET" SP target' in lines
    assert "  备选 <see prose>" in lines
    assert "  备选 %d13.10" in lines
    assert "  备选 %b1010" in lines
    assert lines[-1] == "结束"


def test_gbk_abnf(tmp_path):
    document = _DOCUMENT.replace("; 温度表达式文法", "; 温度表达式文法（全部）")
    path = tmp_path / "TempExpr.abnf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "ABNF 文法 TempExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.abnf": "",
        "plain.abnf": "这不是文法\n",
        "no-equals.abnf": "expr number\n",
        "dup-rule.abnf": _DOCUMENT + 'expr = "x"\n',
        "dup-case.abnf": 'Expr = "a"\nexpr = "b"\n',
        "incremental-no-base.abnf": 'expr =/ "a"\n',
        "empty-body.abnf": "expr =\n",
        "empty-alt.abnf": 'expr = "a" /\n',
        "leading-alt.abnf": 'expr = / "a"\n',
        "unclosed-string.abnf": 'expr = "a\n',
        "unclosed-group.abnf": 'expr = ("a"\n',
        "unclosed-option.abnf": 'expr = ["a"\n',
        "unclosed-prose.abnf": "expr = <prose\n",
        "bad-numval.abnf": "expr = %xZZ\n",
        "reversed-range.abnf": "expr = %x39-30\n",
        "reversed-repeat.abnf": 'expr = 3*2"x"\n',
        "repeat-no-element.abnf": "expr = 2*\n",
        "stray-char.abnf": 'expr = "a" @\n',
        "digit-name.abnf": '1expr = "a"\n',
        "indented-first.abnf": '  expr = "a"\n',
        "dangling-continuation.abnf": 'expr = "a"\n\n  / "b"\n',
        "non-ascii-string.abnf": 'expr = "温"\n',
        "empty-prose.abnf": "expr = <>\n",
        "empty-case-string.abnf": 'expr = %s""\n',
        "joined-elements.abnf": 'expr = "a""b"\n',
        "empty-group.abnf": "expr = ()\n",
        "empty-option.abnf": "expr = []\n",
        "trailing.abnf": _DOCUMENT + "garbage\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.abnf")
    (folder / "3.abnf").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_abnf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "TempExpr.abnf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "TempExpr.abnf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_abnf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.abnf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "ABNF .abnf" in usage_text("0.0.0")

    bad = tmp_path / "bad.abnf"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "ABNF里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个ABNF" in decision.stderr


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


def test_text_dialog_abnf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "TempExpr.abnf")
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
    path = _write_doc(tmp_path / "TempExpr.ABNF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
