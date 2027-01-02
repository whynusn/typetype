"""Ragel .rl/.rh 导入（ADR-1099）。

盘点：re2c .re（ADR-1098）已
认，唯同为状态机/词法生成器
的 Ragel 规格 .rl/.rh 全路不
认。严格对账单元：宿主代码
与 %%{ }%% 多行块、%% 单行
规格交错（%% 须在行首）、块
内 machine/alphtype/getkey/
access/variable/write/
include/import/action/定义/
实例/扫描器语句、表达式按
Ragel 运算符优先级对账；形
不符整份拒绝，状态机抽成单
个纯文本 .txt 进同一缓存与
文本预览队列，宿主代码与动
作只标存在不执行、定义与动
作须先声明（include/import
后放宽）；顶层拖放/粘贴/命
令行/转发、文本对话框、文
件夹内成员都认；压缩包内成
员不递归。测试数据手写同形
结构（含注释/GBK）。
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


_DOCUMENT = """#include <string.h>
%%{
    machine calc;
    action mark { ts = p; }
    digit = [0-9];
    number = digit+ >mark;
    main := number ('+' number)* @{ res = 1; };
}%%
%% write data;
int main() { printf("100%%\\n"); }
"""
_EXPECTED = [
    "Ragel 状态机 calc",
    "宿主代码 { 代码 }",
    "机器 machine calc",
    "动作 action mark { 代码 }",
    "定义 digit = [0-9]",
    "定义 number = digit+ >mark",
    "实例 main := number ('+' number)* @{ 代码 }",
    "写出 write data",
    "宿主代码 { 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_machine(tmp_path):
    path = _write_doc(tmp_path / "calc.rl")
    assert _lines(path) == _EXPECTED


def test_scanner_statements_and_conditions(tmp_path):
    document = (
        "%%{\n"
        "    machine lex;\n"
        "    alphtype unsigned char;\n"
        "    access fsm->;\n"
        "    variable p fsm->p;\n"
        "    getkey (*p);\n"
        "    action tok { emit(); }\n"
        "    action is_ok { return 1; }\n"
        "    ws = [ \\t]+;\n"
        "    word = alpha+ when is_ok;\n"
        "    main := |*\n"
        "        word => tok;\n"
        "        ws => { skip(); };\n"
        "        any => { fail(); };\n"
        "    *|;\n"
        "}%%\n"
        "%% write init;\n"
        "%% write exec noend;\n"
    )
    path = _write_doc(tmp_path / "lex.rl", document)
    lines = _lines(path)
    assert lines[0] == "Ragel 状态机 lex"
    assert "字母表 alphtype unsigned char" in lines
    assert "访问 access fsm->" in lines
    assert "变量 variable p fsm->p" in lines
    assert "取键 getkey (*p)" in lines
    assert "定义 word = alpha+ when is_ok" in lines
    assert "扫描器 main := |*" in lines
    assert "规则 word => tok" in lines
    assert "规则 ws => { 代码 }" in lines
    assert "规则 any => { 代码 }" in lines
    assert "*|" in lines
    assert "写出 write init" in lines
    assert "写出 write exec noend" in lines


def test_statechart_and_include_relax(tmp_path):
    document = (
        "%%{\n"
        "    machine chart;\n"
        "    main := start: 'a' -> next, next: 'b' -> final;\n"
        "}%%\n"
        "%%{\n"
        "    machine inc;\n"
        '    include other "other.rl";\n'
        '    import "defs.h";\n'
        "    main := ext_machine >ext_action;\n"
        "}%%\n"
    )
    path = _write_doc(tmp_path / "chart.rh", document)
    lines = _lines(path)
    assert "实例 main := start: 'a' -> next, next: 'b' -> final" in lines
    assert '包含 include other "other.rl"' in lines
    assert '导入 import "defs.h"' in lines
    assert "实例 main := ext_machine >ext_action" in lines


def test_gbk_ragel(tmp_path):
    document = _DOCUMENT.replace(
        "#include <string.h>\n", "#include <string.h> /* 计算器状态机 */\n"
    )
    path = tmp_path / "calc.rl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Ragel 状态机 calc"
    assert lines[-1] == "宿主代码 { 代码 }"


_HEAD = "%%{\n    machine x;\n    digit = [0-9];\n"
_TAIL = "    main := digit;\n}%%\n"
_GOOD = _HEAD + _TAIL


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.rl": "",
        "host-only.rl": "int main() { return 0; }\n",
        "plain.rl": "这不是状态机\n",
        "printf-only.rl": 'int main() { printf("100%%\\n"); }\n',
        "no-def.rl": "%%{\n    machine x;\n}%%\n",
        "empty-block.rl": "%%{\n}%%\n" + _GOOD,
        "unclosed-block.rl": _HEAD + _TAIL.replace("}%%\n", ""),
        "unknown-statement.rl": _HEAD + "    frobnicate y;\n" + _TAIL,
        "machine-not-first.rl": ("%%{\n    main := 'a';\n    machine x;\n}%%\n"),
        "dup-def.rl": _HEAD + "    digit = [0-9];\n" + _TAIL,
        "dup-action.rl": (_HEAD + "    action a { }\n    action a { }\n" + _TAIL),
        "undef-def.rl": _HEAD + "    main := nope;\n}%%\n",
        "forward-def.rl": (
            "%%{\n    machine x;\n    a = b;\n    b = 'x';\n    main := a;\n}%%\n"
        ),
        "undef-action.rl": _HEAD + "    main := digit >nope;\n}%%\n",
        "undef-condition.rl": _HEAD + "    main := digit when nope;\n}%%\n",
        "undef-epsilon.rl": (_HEAD + "    main := start: digit -> nowhere;\n}%%\n"),
        "dup-label.rl": (_HEAD + "    main := start: digit, start: digit;\n}%%\n"),
        "bad-write-kind.rl": _GOOD + "%% write frobnicate;\n",
        "bad-write-option.rl": _GOOD + "%% write data frobnicate;\n",
        "dup-write-option.rl": _GOOD + "%% write data nofinal nofinal;\n",
        "bad-variable.rl": _HEAD + "    variable frobnicate x;\n" + _TAIL,
        "include-empty.rl": _HEAD + "    include;\n" + _TAIL,
        "import-unquoted.rl": _HEAD + "    import defs.h;\n" + _TAIL,
        "scanner-in-def.rl": (_HEAD + "    main = |* digit => { }; *|;\n}%%\n"),
        "scanner-no-rules.rl": _HEAD + "    main := |* *|;\n}%%\n",
        "scanner-no-arrow.rl": (_HEAD + "    main := |* digit { }; *|;\n}%%\n"),
        "scanner-undef-action.rl": (_HEAD + "    main := |* digit => nope; *|;\n}%%\n"),
        "unclosed-literal.rl": _HEAD + "    main := 'abc;\n}%%\n",
        "unclosed-class.rl": _HEAD + "    main := [a-z;\n}%%\n",
        "bad-class-range.rl": _HEAD + "    main := [z-a];\n}%%\n",
        "bad-range.rl": _HEAD + "    main := 'z'..'a';\n}%%\n",
        "bad-repeat.rl": _HEAD + "    main := digit{3,1};\n}%%\n",
        "double-repeat.rl": _HEAD + "    main := digit*?;\n}%%\n",
        "bad-escape.rl": _HEAD + "    main := '\\q';\n}%%\n",
        "keyword-action.rl": _HEAD + "    action when { }\n" + _TAIL,
        "keyword-def.rl": _HEAD + "    when = 'a';\n" + _TAIL,
        "single-line-unclosed.rl": _GOOD + "%% write data\n",
        "action-no-code.rl": _HEAD + "    action foo;\n" + _TAIL,
        "def-no-semicolon.rl": "%%{\n    machine x;\n    digit = [0-9]\n}%%\n",
        "priority-bad.rl": _HEAD + "    main := digit >(name);\n}%%\n",
        "embed-bare-lt.rl": _HEAD + "    main := digit < digit;\n}%%\n",
        "flex-style.rl": "DIGIT [0-9]\n%%\n{DIGIT} { return 1; }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.rl")
    (folder / "3.rl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ragel_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.rl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.rl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ragel_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.rl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Ragel .rl/.rh" in usage_text("0.0.0")

    bad = tmp_path / "bad.rl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Ragel里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Ragel" in decision.stderr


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


def test_text_dialog_ragel_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.rl")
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
        "*.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["calc.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "calc.RL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
