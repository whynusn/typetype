"""TPTP 定理证明问题 .tptp 导入（ADR-1030）。

盘点：规则/约束族已认
Notation3 .n3、RIF .rif、
CLIPS .clp、Drools .drl、
Prolog .prolog、MiniZinc
.mzn、ASP .lp、SMT-LIB
.smt2，唯 TPTP 定理证
明问题的 .tptp 全路不
认。格式是标注公式文
件：fof/cnf/thf/tff/
tcf/tpi(名字, 角色,
公式) 与 include，
% 与 /* */ 注释，引号
原子、$ 定义词、量词
! ? 同形。改：严格对
账语言/角色与参数形，
未知语言/角色与无公式
整份拒绝，公式抽成单
个纯文本 .txt 进同一
缓存与文本预览队列，
只渲染不证明、不跟
include；顶层拖放/粘
贴/命令行/转发、文本
对话框、文件夹内成员
都认；压缩包内成员不
递归。只认 .tptp，.p
与 Prolog 同名冲突多
不认。测试数据手写同
形结构（含类型/包含/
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


_DOCUMENT = (
    "% 苏格拉底\n"
    "fof(human_socrates, axiom, human(socrates)).\n"
    "fof(mortal_rule, axiom,\n"
    "    ! [X] : (human(X) => mortal(X))).\n"
    "fof(goal, conjecture, mortal(socrates)).\n"
)
_EXPECTED = [
    "TPTP 定理证明问题",
    "公理 fof(human_socrates, axiom, human(socrates)).",
    "公理 fof(mortal_rule, axiom, ! [X] : (human(X) => mortal(X))).",
    "猜想 fof(goal, conjecture, mortal(socrates)).",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_axioms_and_conjecture(tmp_path):
    path = _write_doc(tmp_path / "socrates.tptp")
    assert _lines(path) == _EXPECTED


def test_include_types_cnf_and_source(tmp_path):
    document = (
        "/* 类型与子句 */\n"
        "include('Axioms/SET001-0.ax', [subset_def]).\n"
        "tff(person_type, type, person: $tType).\n"
        "tff(age_type, type, age: person > $int).\n"
        "cnf(clause_1, negated_conjecture, ~ human(socrates) | mortal(socrates)).\n"
        "fof('quoted name', lemma, $true, file('x.p', lemma)).\n"
    )
    path = _write_doc(tmp_path / "sets.tptp", document)
    assert _lines(path) == [
        "TPTP 定理证明问题",
        "包含 include('Axioms/SET001-0.ax', [subset_def]).",
        "类型 tff(person_type, type, person: $tType).",
        "类型 tff(age_type, type, age: person > $int).",
        "否定猜想 cnf(clause_1, negated_conjecture, "
        "~human(socrates) | mortal(socrates)).",
        "引理 fof('quoted name', lemma, $true, file('x.p', lemma)).",
    ]


def test_gbk_tptp(tmp_path):
    document = (
        "fof(上限, axiom, le(limit, 10)).\nfof(goal, conjecture, le(limit, 10)).\n"
    )
    path = tmp_path / "demo.tptp"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "TPTP 定理证明问题",
        "公理 fof(上限, axiom, le(limit, 10)).",
        "猜想 fof(goal, conjecture, le(limit, 10)).",
    ]


def test_bad_shape_and_no_formula_rejected(tmp_path):
    cases = {
        "empty.tptp": "",
        "plain.tptp": "这不是问题",
        "comment.tptp": "% 只有注释\n",
        "include-only.tptp": "include('a.ax').\n",
        "bare-word.tptp": "axiom.\n",
        "unknown-language.tptp": "xyz(a, axiom, p).\n",
        "unknown-role.tptp": "fof(a, guess, p).\n",
        "role-not-atom.tptp": "fof(a, 'axiom', p).\n",
        "name-not-atom.tptp": "fof(p(a), axiom, p).\n",
        "missing-formula.tptp": "fof(a, axiom).\n",
        "too-many-args.tptp": "fof(a, axiom, p, s, i, extra).\n",
        "formula-leading-op.tptp": "fof(a, axiom, & p).\n",
        "formula-trailing-op.tptp": "fof(a, axiom, p &).\n",
        "include-nonquoted.tptp": "include(a_ax).\nfof(a, axiom, p).\n",
        "include-bad-names.tptp": "include('a.ax', subset_def).\nfof(a, axiom, p).\n",
        "include-bad-name.tptp": "include('a.ax', [p(a)]).\nfof(a, axiom, p).\n",
        "unbalanced.tptp": "fof(a, axiom, p(q).\n",
        "stray-close.tptp": "fof(a, axiom, p)).\n",
        "missing-dot.tptp": "fof(a, axiom, p)\n",
        "unclosed-quote.tptp": "fof(a, axiom, '未闭合).\n",
        "unclosed-comment.tptp": "/* 未闭合\nfof(a, axiom, p).\n",
        "unknown-char.tptp": "fof(a, axiom, p) ;\n",
        "empty-statement.tptp": ". fof(a, axiom, p).\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.tptp")
    (folder / "3.tptp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tptp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "a.tptp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.tptp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_tptp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "socrates.tptp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TPTP 定理证明问题 .tptp" in usage_text("0.0.0")

    bad = tmp_path / "bad.tptp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TPTP 定理证明问题里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TPTP 定理证明问题" in decision.stderr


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


def test_text_dialog_tptp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "socrates.tptp")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lp *.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["socrates.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.TPTP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
