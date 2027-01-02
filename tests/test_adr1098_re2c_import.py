"""re2c .re 导入（ADR-1098）。

盘点：Flex .l/.lex（ADR-1097）
已认，唯同为词法分析器生成器
的 re2c 规格 .re 全路不认。严
格对账单元：宿主代码与
/*!re2c*/ 等块交错、块内配
置/定义/规则（含条件前缀与
转移）、辅助指令块；形不符
整份拒绝，词法抽成单个纯文
本 .txt 进同一缓存与文本预览
队列，宿主代码与动作只标存
在不执行、定义与复用引用须
已声明；顶层拖放/粘贴/命令
行/转发、文本对话框、文件
夹内成员都认；压缩包内成员
不递归。测试数据手写同形结
构（含注释/GBK）。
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


_DOCUMENT = """#include <assert.h>
/*!max:re2c*/
static int lex(const char *s) {
    const char *YYCURSOR = s;
    /*!re2c
        re2c:yyfill:enable = 0;
        re2c:define:YYCTYPE = char;
        digit = [0-9];
        number = digit+;
        number { return 1; }
        [ \\t]+ { continue; }
        * { return 0; }
    */
}
int main() { assert(lex("123")); }
"""
_EXPECTED = [
    "re2c 词法 calc",
    "宿主代码 { 代码 }",
    "指令 /*!max:re2c*/",
    "宿主代码 { 代码 }",
    "全局块 /*!re2c*/",
    "配置 re2c:yyfill:enable = 0",
    "配置 re2c:define:YYCTYPE = char",
    "定义 digit = [0-9]",
    "定义 number = digit+",
    "规则 number { 代码 }",
    "规则 [ \\t]+ { 代码 }",
    "规则 * { 代码 }",
    "宿主代码 { 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_scanner(tmp_path):
    path = _write_doc(tmp_path / "calc.re")
    assert _lines(path) == _EXPECTED


def test_rules_use_conditions_and_aux(tmp_path):
    document = (
        "/*!rules:re2c:common\n"
        "    ws = [ ]+;\n"
        "    ws { continue; }\n"
        "*/\n"
        "int lex() {\n"
        "    /*!re2c:main\n"
        "        !use:common;\n"
        "        $ { return 0; }\n"
        "        * := return -1;\n"
        "*/\n"
        "}\n"
        "/*!stags:re2c:main\n"
        '    format = "const char *@@;";\n'
        "*/\n"
        "int parse() {\n"
        "    /*!local:re2c\n"
        "        <init> '0x' / [0-9a-f] :=> hex\n"
        '        <init> "" => dec { goto next; }\n'
        "        <hex, dec> [0-9] { continue; }\n"
        "        <*> * { return -1; }\n"
        "    */\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "full.re", document)
    lines = _lines(path)
    assert lines[0] == "re2c 词法 full"
    assert "规则块 /*!rules:re2c:common*/" in lines
    assert "全局块 /*!re2c:main*/" in lines
    assert "复用 !use:common" in lines
    assert "规则 $ { 代码 }" in lines
    assert "规则 * := 代码" in lines
    assert "指令 /*!stags:re2c:main*/" in lines
    assert '配置 format = "const char *@@;"' in lines
    assert "本地块 /*!local:re2c*/" in lines
    assert "规则 <init> '0x' / [0-9a-f] :=> hex" in lines
    assert '规则 <init> "" => dec { 代码 }' in lines
    assert "规则 <hex, dec> [0-9] { 代码 }" in lines
    assert "规则 <*> * { 代码 }" in lines


def test_gbk_re2c(tmp_path):
    document = _DOCUMENT.replace(
        "#include <assert.h>\n", "#include <assert.h> /* 计算器词法 */\n"
    )
    path = tmp_path / "calc.re"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "re2c 词法 calc"
    assert lines[-1] == "宿主代码 { 代码 }"


_HEAD = "/*!re2c\n    digit = [0-9];\n"
_RULE = "    digit { return 1; }\n*/\n"
_GOOD = _HEAD + _RULE


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.re": "",
        "host-only.re": "int main() { return 0; }\n",
        "plain.re": "这不是词法\n",
        "no-rule.re": _HEAD + "*/\n",
        "unclosed-block.re": _HEAD + "    digit { return 1; }\n",
        "unknown-block.re": "/*!frobnicate:re2c\n*/\n" + _GOOD,
        "dup-block-name.re": (
            "/*!re2c:main\n    * { return 0; }\n*/\n"
            "/*!local:re2c:main\n    * { return 0; }\n*/\n"
        ),
        "dup-def.re": _HEAD + "    digit = [0-9];\n" + _RULE,
        "undef-def.re": _HEAD + "    nope { return 1; }\n*/\n",
        "forward-def.re": (
            "/*!re2c\n    a = b;\n    b = [0-9];\n    a { return 1; }\n*/\n"
        ),
        "def-lookahead.re": _HEAD + "    x = digit / digit;\n" + _RULE,
        "no-action.re": _HEAD + "    digit;\n*/\n",
        "no-semicolon.re": "/*!re2c\n    digit = [0-9]\n" + _RULE,
        "bad-config.re": _HEAD + "    re2c:yyfill:enable = ;\n" + _RULE,
        "config-no-prefix.re": _HEAD + "    yyfill = 0;\n" + _RULE,
        "dup-default.re": _HEAD + "    * { return 0; }\n    * { return 1; }\n*/\n",
        "mixed-conditions.re": (_HEAD + "    <init> digit { return 1; }\n" + _RULE),
        "undef-target.re": (
            "/*!re2c\n    <init> [0-9] :=> nowhere\n    <init> * { return 0; }\n*/\n"
        ),
        "dup-condition.re": ("/*!re2c\n    <init, init> [0-9] { return 1; }\n*/\n"),
        "use-undefined.re": _HEAD + "    !use:nope;\n" + _RULE,
        "use-block-undefined.re": "/*!use:re2c:nope\n    * { return 0; }\n*/\n",
        "aux-undefined-ref.re": "/*!max:re2c:nope*/\n" + _GOOD,
        "aux-bad-config.re": "/*!max:re2c\n    frobnicate = 1;\n*/\n" + _GOOD,
        "unclosed-class.re": _HEAD + "    [a-z { return 1; }\n*/\n",
        "unclosed-string.re": _HEAD + '    "abc { return 1; }\n*/\n',
        "unclosed-group.re": _HEAD + "    (digit { return 1; }\n*/\n",
        "bad-range.re": _HEAD + "    [z-a] { return 1; }\n*/\n",
        "bad-repeat.re": _HEAD + "    digit{3,1} { return 1; }\n*/\n",
        "double-repeat.re": _HEAD + "    digit** { return 1; }\n*/\n",
        "bad-escape.re": _HEAD + "    [\\q] { return 1; }\n*/\n",
        "unclosed-action.re": _HEAD + "    digit { oops( ;\n*/\n",
        "header-unpaired.re": "/*!header:re2c:on*/\n" + _GOOD,
        "header-off-first.re": "/*!header:re2c:off*/\n" + _GOOD,
        "include-unquoted.re": "/*!include:re2c foo.re */\n" + _GOOD,
        "flex-style.re": "DIGIT [0-9]\n%%\n{DIGIT} { return 1; }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.re")
    (folder / "3.re").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_re2c_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "calc.re")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "calc.re")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_re2c_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "calc.re")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "re2c .re" in usage_text("0.0.0")

    bad = tmp_path / "bad.re"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "re2c里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个re2c" in decision.stderr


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


def test_text_dialog_re2c_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "calc.re")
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
    path = _write_doc(tmp_path / "calc.RE")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
