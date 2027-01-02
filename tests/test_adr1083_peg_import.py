"""PEG .peg 导入（ADR-1083）。

盘点：BNF .bnf（ADR-1082）
已认，唯同族的解析表达式文
法 .peg 全路不认。严格对账单
元：规则 Name <- 表达式，备
选 / 有序分隔、符号并置连
接，前缀 &/!、后缀 ?/*/+，
原子含规则名、终端串、字符
类、任意字符 . 与括号分组，
# 行注释，规则无收尾符、下
一条 Name <- 即新规则头，形
不符整份拒绝，文法抽成单个
纯文本 .txt 进同一缓存与文
本预览队列，只渲染不验证引
用；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成
员都认；压缩包内成员不递
归。测试数据手写同形结构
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


_DOCUMENT = """# 算术表达式文法

Expr <- Term (('+' / '-') Term)*
Term <- Factor (('*' / '/') Factor)*
Factor <- Number / '(' Expr ')'
Number <- [0-9]+
"""
_EXPECTED = [
    "PEG 文法 ArithExpr",
    "规则 Expr <-",
    "  备选 Term ( ( '+' / '-' ) Term )*",
    "结束",
    "规则 Term <-",
    "  备选 Factor ( ( '*' / '/' ) Factor )*",
    "结束",
    "规则 Factor <-",
    "  备选 Number",
    "  备选 '(' Expr ')'",
    "结束",
    "规则 Number <-",
    "  备选 [0-9]+",
    "结束",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.peg")
    assert _lines(path) == _EXPECTED


def test_prefix_suffix_class_dot_empty_and_comment(tmp_path):
    document = (
        '# 注释里的 "引号" 与 [字符类] 不算原子\n'
        "Sign <- '+' / '-' /\n"
        "Word <- !'end' [A-Za-z_][A-Za-z0-9_]*\n"
        "Text <- '温度' [^\"]* .\n"
        "Opt <- &'x' 'x'?\n"
    )
    path = _write_doc(tmp_path / "Word.peg", document)
    lines = _lines(path)
    assert lines[0] == "PEG 文法 Word"
    assert "规则 Sign <-" in lines
    assert "  备选 （空）" in lines
    assert "  备选 !'end' [A-Za-z_] [A-Za-z0-9_]*" in lines
    assert "  备选 '温度' [^\"]* ." in lines
    assert "  备选 &'x' 'x'?" in lines
    assert lines[-1] == "结束"


def test_gbk_peg(tmp_path):
    document = _DOCUMENT.replace("# 算术表达式文法", "# 算术表达式文法（全部）")
    path = tmp_path / "ArithExpr.peg"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "PEG 文法 ArithExpr"
    assert lines[-1] == "结束"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.peg": "",
        "comment-only.peg": "# 只有注释\n",
        "plain.peg": "这不是文法\n",
        "no-arrow.peg": "Expr Term\n",
        "equals.peg": "Expr = 'x'\n",
        "bnf-style.peg": "Expr <- <Term>\n",
        "dup-rule.peg": _DOCUMENT + "Expr <- 'x'\n",
        "digit-name.peg": "1Expr <- 'x'\n",
        "unclosed-string.peg": "Expr <- 'x\n",
        "empty-string.peg": "Expr <- ''\n",
        "unclosed-class.peg": "Expr <- [0-9\n",
        "empty-class.peg": "Expr <- []\n",
        "neg-empty-class.peg": "Expr <- [^]\n",
        "reversed-range.peg": "Expr <- [z-a]\n",
        "unclosed-group.peg": "Expr <- ('x'\n",
        "stray-close.peg": "Expr <- 'x')\n",
        "double-suffix.peg": "Expr <- 'x'**\n",
        "double-prefix.peg": "Expr <- &&'x'\n",
        "bad-escape.peg": "Expr <- '\\q'\n",
        "arrow-in-group.peg": "Expr <- ('x' <- 'y')\n",
        "non-ascii-name.peg": "表达式 <- 'x'\n",
        "non-ascii-bare.peg": "Expr <- 表达式\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.peg")
    (folder / "3.peg").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_peg_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ArithExpr.peg")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ArithExpr.peg")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_peg_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.peg")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PEG .peg" in usage_text("0.0.0")

    bad = tmp_path / "bad.peg"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PEG里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PEG" in decision.stderr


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


def test_text_dialog_peg_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.peg")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ArithExpr.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ArithExpr.PEG")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
