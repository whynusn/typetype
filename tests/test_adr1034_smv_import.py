"""NuSMV 模型 .smv 导入（ADR-1034）。

盘点：规则/约束族已认 Notation3 .n3、RIF .rif、CLIPS .clp、
Drools .drl、Prolog .prolog、MiniZinc .mzn、ASP .lp、SMT-LIB
.smt2、TPTP .tptp、TLA+ .tla、Alloy .als、Promela .pml，唯
NuSMV/nuXmv 符号模型检查器的模型 .smv 全路不认。格式是
MODULE 头 + VAR/DEFINE/ASSIGN/TRANS/SPEC/LTLSPEC 等段，--
行注释。改：严格对账段与声明/类型/赋值形，未知段与无模块
整份拒绝，条目抽成单个纯文本 .txt 进同一缓存与文本预览队
列，只渲染不调 NuSMV；顶层拖放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；压缩包内成员不递归。只认 .smv。
测试数据手写同形结构（含子模块/case/GBK）。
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
    "-- 互斥模型\n"
    "MODULE main\n"
    "VAR\n"
    "  state : {idle, busy};\n"
    "  count : 0..3;\n"
    "DEFINE\n"
    "  ready := state = idle;\n"
    "ASSIGN\n"
    "  init(state) := idle;\n"
    "  next(state) := case\n"
    "    state = idle : busy;\n"
    "    TRUE : idle;\n"
    "  esac;\n"
    "SPEC AG (ready -> AF state = busy)\n"
    "LTLSPEC G (ready -> F !ready);\n"
)
_EXPECTED = [
    "NuSMV 模型",
    "模块 MODULE main",
    "变量 VAR state : {idle, busy};",
    "变量 VAR count : 0..3;",
    "定义 DEFINE ready := state = idle;",
    "赋值 ASSIGN init(state) := idle;",
    "赋值 ASSIGN next(state) := case state = idle : busy; TRUE : idle; esac;",
    "CTL性质 SPEC AG (ready -> AF state = busy)",
    "LTL性质 LTLSPEC G (ready -> F !ready);",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_mutex_model(tmp_path):
    path = _write_doc(tmp_path / "mutex.smv")
    assert _lines(path) == _EXPECTED


def test_submodule_word_array_and_fairness(tmp_path):
    document = (
        "MODULE counter(limit)\n"
        "VAR\n"
        "  value : unsigned word[8];\n"
        "  cells : array 0..2 of boolean;\n"
        "IVAR\n"
        "  tick : boolean;\n"
        "TRANS tick -> next(value) = value + 1\n"
        "FAIRNESS tick;\n"
        "MODULE main\n"
        "VAR\n"
        "  c : counter(3);\n"
        "CONSTANTS max_count;\n"
        "INVARSPEC c.value <= max_count;\n"
        "COMPUTE MIN [c.value, max_count];\n"
    )
    path = _write_doc(tmp_path / "counter.smv", document)
    assert _lines(path) == [
        "NuSMV 模型",
        "模块 MODULE counter(limit)",
        "变量 VAR value : unsigned word[8];",
        "变量 VAR cells : array 0..2 of boolean;",
        "输入变量 IVAR tick : boolean;",
        "转移 TRANS tick -> next(value) = value + 1",
        "公平 FAIRNESS tick;",
        "模块 MODULE main",
        "变量 VAR c : counter(3);",
        "常量 CONSTANTS max_count;",
        "不变式性质 INVARSPEC c.value <= max_count;",
        "计算 COMPUTE MIN [c.value, max_count];",
    ]


def test_gbk_smv(tmp_path):
    document = (
        "-- 上限模型\nMODULE main\nVAR\n  cap : 0..4; -- 上限\nSPEC AG cap <= 4\n"
    )
    path = tmp_path / "demo.smv"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "NuSMV 模型",
        "模块 MODULE main",
        "变量 VAR cap : 0..4;",
        "CTL性质 SPEC AG cap <= 4",
    ]


def test_bad_shape_and_no_module_rejected(tmp_path):
    cases = {
        "empty.smv": "",
        "plain.smv": "这不是模型\n",
        "var-only.smv": "VAR\n  x : boolean;\n",
        "module-only.smv": "MODULE main\n",
        "module-keyword-name.smv": "MODULE VAR\nVAR\n  x : boolean;\n",
        "unknown-section.smv": "MODULE main\nFOO bar;\n",
        "var-no-colon.smv": "MODULE main\nVAR\n  x boolean;\n",
        "var-keyword-name.smv": "MODULE main\nVAR\n  SPEC : boolean;\n",
        "var-bad-type.smv": "MODULE main\nVAR\n  x : 123;\n",
        "var-empty-enum.smv": "MODULE main\nVAR\n  x : {};\n",
        "var-no-semi.smv": "MODULE main\nVAR\n  x : boolean\nSPEC AG x\n",
        "var-empty-section.smv": "MODULE main\nVAR\nSPEC AG TRUE\n",
        "define-no-assign.smv": "MODULE main\nDEFINE\n  ready = TRUE;\n",
        "assign-trailing-op.smv": "MODULE main\nASSIGN\n  init(x) := ;\n",
        "assign-unbalanced-init.smv": "MODULE main\nASSIGN\n  init(x := TRUE;\n",
        "spec-empty.smv": "MODULE main\nSPEC ;\n",
        "spec-trailing-op.smv": "MODULE main\nSPEC AG x ->\n",
        "constants-bad.smv": "MODULE main\nCONSTANTS 123;\n",
        "compassion-one.smv": "MODULE main\nCOMPASSION (x);\n",
        "compute-bad.smv": "MODULE main\nCOMPUTE SUM [x, y];\n",
        "case-no-esac.smv": ("MODULE main\nASSIGN\n  next(x) := case TRUE : 1;\n"),
        "unbalanced.smv": "MODULE main\nSPEC AG (x\n",
        "stray-close.smv": "MODULE main\nSPEC AG x);\n",
        "quoted.smv": 'MODULE main\nSPEC AG x = "y"\n',
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.smv")
    (folder / "3.smv").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_smv_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "mutex.smv")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "mutex.smv")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_smv_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "mutex.smv")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "NuSMV 模型 .smv" in usage_text("0.0.0")

    bad = tmp_path / "bad.smv"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "NuSMV 模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个NuSMV 模型" in decision.stderr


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


def test_text_dialog_smv_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "mutex.smv")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["mutex.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.SMV")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
