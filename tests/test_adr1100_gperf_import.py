"""gperf .gperf 导入（ADR-1100）。

盘点：Ragel .rl/.rh（ADR-1099）
已认，唯同为代码生成器输入的
GNU gperf 完美哈希关键词表
.gperf 全路不认。严格对账单
元：声明段（%{ %} 原样代码、
% 声明三形全表、用户 struct
为最后一件且首字段对账 slot-
name 与 %pic）、%% 分隔、关键
词段（简单名或 C 双引号串、
分隔符带属性、# 注释、关键
词不重复）、可选函数段；声
明段为空时首个 %% 可省。形不
符整份拒绝，关键词表抽成单个
纯文本 .txt 进同一缓存与文本
预览队列，原样代码与函数段只
标存在不执行；顶层拖放/粘贴/
命令行/转发、文本对话框、文
件夹内成员都认；压缩包内成员
不递归。测试数据手写同形结构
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


_DOCUMENT = """%{
#include <string.h>
%}
%struct-type
%define hash-function-name month_hash
%define lookup-function-name in_month_set
struct month { char *name; int number; int days; int leap_days; };
%%
january,   1, 31, 31
february,  2, 28, 29
march,     3, 31, 31
%%
int extra(void) { return 1; }
"""
_EXPECTED = [
    "gperf 关键词表 months",
    "声明代码 { 代码 }",
    "声明 %struct-type",
    "声明 %define hash-function-name month_hash",
    "声明 %define lookup-function-name in_month_set",
    "结构 struct month { name, number, days, leap_days }",
    "关键词 january, 1, 31, 31",
    "关键词 february, 2, 28, 29",
    "关键词 march, 3, 31, 31",
    "函数代码 { 代码 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_months(tmp_path):
    path = _write_doc(tmp_path / "months.gperf")
    assert _lines(path) == _EXPECTED


def test_declarations_and_quoted_keywords(tmp_path):
    document = (
        "%language=C++\n"
        "%define class-name Perfect_Hash\n"
        "%ignore-case\n"
        "%compare-lengths\n"
        "%readonly-tables\n"
        "%enum\n"
        "%switch=2\n"
        "%define constants-prefix MONTH_\n"
        "%define word-array-name month_words\n"
        "%%\n"
        "# 注释行\n"
        '"hello, world", 1\n'
        '"a\\"b", 2\n'
        '"nul\\000byte", 3\n'
        "plain, {1, 2}, 'x', \"two  spaces\"\n"
    )
    path = _write_doc(tmp_path / "quoted.gperf", document)
    lines = _lines(path)
    assert lines[0] == "gperf 关键词表 quoted"
    assert "声明 %language=C++" in lines
    assert "声明 %define class-name Perfect_Hash" in lines
    assert "声明 %switch=2" in lines
    assert '关键词 "hello, world", 1' in lines
    assert '关键词 "a\\"b", 2' in lines
    assert '关键词 "nul\\000byte", 3' in lines
    assert "关键词 plain, {1, 2}, 'x', \"two  spaces\"" in lines


def test_elided_declarations_and_custom_delimiters(tmp_path):
    document = "# 只有关键词\njanuary\nfebruary\n%%\nint f(void) { return 0; }\n"
    path = _write_doc(tmp_path / "words.gperf", document)
    assert _lines(path) == [
        "gperf 关键词表 words",
        "关键词 january",
        "关键词 february",
        "函数代码 { 代码 }",
    ]

    document = (
        "%delimiters=;\n"
        "%struct-type\n"
        "%define slot-name word\n"
        "%define initializer-suffix , 0\n"
        "enum kind { A, B };\n"
        "struct item { const char *word; enum kind kind; int code; };\n"
        "%%\n"
        "foo; A; 1\n"
        "bar; B\n"
    )
    path = _write_doc(tmp_path / "items.gperf", document)
    lines = _lines(path)
    assert "声明 %delimiters=;" in lines
    assert "声明 %define initializer-suffix , 0" in lines
    assert "枚举 enum kind { A, B }" in lines
    assert "结构 struct item { word, kind, code }" in lines
    assert "关键词 foo, A, 1" in lines
    assert "关键词 bar, B" in lines


def test_gbk_gperf(tmp_path):
    document = _DOCUMENT.replace(
        "#include <string.h>\n", "#include <string.h> /* 月份关键词表 */\n"
    )
    path = tmp_path / "months.gperf"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "gperf 关键词表 months"
    assert lines[-1] == "函数代码 { 代码 }"


_HEAD = "%struct-type\nstruct item { char *name; int code; };\n%%\n"
_GOOD = _HEAD + "foo, 1\nbar, 2\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.gperf": "",
        "comments-only.gperf": "# 只有注释\n\n",
        "prose.gperf": "这不是 关键词表\nhello world\n",
        "decl-no-separator.gperf": "%ignore-case\nfoo\n",
        "unknown-decl.gperf": "%frobnicate\n%%\nfoo\n",
        "dup-decl.gperf": "%ignore-case\n%ignore-case\n%%\nfoo\n",
        "bad-language.gperf": "%language=Rust\n%%\nfoo\n",
        "switch-zero.gperf": "%switch=0\n%%\nfoo\n",
        "define-unknown.gperf": "%define frobnicate foo\n%%\nfoo\n",
        "define-bad-name.gperf": "%define hash-function-name 9foo\n%%\nfoo\n",
        "slot-no-struct.gperf": "%define slot-name word\n%%\nfoo\n",
        "struct-type-no-struct.gperf": "%struct-type\n%%\nfoo\n",
        "struct-wrong-slot.gperf": (
            "%struct-type\nstruct item { char *word; int code; };\n%%\nfoo, 1\n"
        ),
        "struct-first-not-char.gperf": (
            "%struct-type\nstruct item { double *name; int code; };\n%%\nfoo, 1\n"
        ),
        "struct-pic-char.gperf": (
            "%pic\n%struct-type\nstruct item { char *name; int code; };\n%%\nfoo, 1\n"
        ),
        "struct-not-last.gperf": (
            "struct item { char *name; int code; };\n%ignore-case\n%%\nfoo, 1\n"
        ),
        "initializer-no-comma.gperf": ("%define initializer-suffix 0\n" + _GOOD),
        "delimiters-alnum.gperf": "%delimiters=x\n%%\nfoo\n",
        "keyword-leading-space.gperf": " foo\nbar\n",
        "keyword-dup.gperf": "foo, 1\nfoo, 2\n",
        "keyword-dup-case.gperf": "%ignore-case\n%%\nFoo\nfoo\n",
        "seven-bit-non-ascii.gperf": "%7bit\n%%\ncafé\n",
        "quoted-unclosed.gperf": '"foo, 1\n',
        "quoted-bad-escape.gperf": '"fo\\qo", 1\n',
        "quoted-empty.gperf": '"", 1\n',
        "nul-no-compare-lengths.gperf": '"a\\000b", 1\n',
        "attribute-empty-field.gperf": "foo,, 1\n",
        "attribute-unclosed-quote.gperf": 'foo, "bar\n',
        "attribute-unbalanced.gperf": "foo, {1, 2\n",
        "attribute-too-many.gperf": _HEAD + "foo, 1, 2\n",
        "decl-in-keywords.gperf": "foo\n%ignore-case\nbar\n",
        "verbatim-unclosed.gperf": "%{\n#include <string.h>\n%%\nfoo\n",
        "verbatim-empty.gperf": "%{\n%}\n%%\nfoo\n",
        "no-keywords.gperf": "%ignore-case\n%%\n# 没有关键词\n",
        "functions-only.gperf": "%%\nint f(void) { return 0; }\n",
        "enum-only.gperf": "enum kind { A, B };\n%%\nfoo\n",
        "flex-style.gperf": "%option noyywrap\n%%\nfoo { return 1; }\n",
        "ragel-style.gperf": "%%{\n    machine x;\n}%%\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.gperf")
    (folder / "3.gperf").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_gperf_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "months.gperf")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "months.gperf")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_gperf_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "months.gperf")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "gperf .gperf" in usage_text("0.0.0")

    bad = tmp_path / "bad.gperf"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "gperf里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个gperf" in decision.stderr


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


def test_text_dialog_gperf_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "months.gperf")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["months.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "months.GPERF")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
