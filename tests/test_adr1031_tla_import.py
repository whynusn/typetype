"""TLA+ 规约 .tla 导入（ADR-1031）。

盘点：规则/约束族已认 Notation3 .n3、RIF .rif、CLIPS .clp、
Drools .drl、Prolog .prolog、MiniZinc .mzn、ASP .lp、SMT-LIB
.smt2、TPTP .tptp，唯 TLA+ 形式化规约的 .tla 全路不认。
格式是 MODULE 头尾包住的顶层单元：EXTENDS/常量/变量/定义/
假定/定理/INSTANCE，\\* 与嵌套 (* *) 注释。改：严格对账
模块头尾与单元形，未知顶层行与无定义整份拒绝，单元抽成
单个纯文本 .txt 进同一缓存与文本预览队列，只渲染不做模型
检查、不跟 EXTENDS/INSTANCE；顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；压缩包内成员不递归。只认
.tla。测试数据手写同形结构（含本地/实例/证明/GBK）。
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
    "---- MODULE Counter ----\n"
    "EXTENDS Naturals\n"
    "CONSTANTS Max\n"
    "VARIABLES count\n"
    "Init == count = 0\n"
    "Inc == count < Max /\\ count' = count + 1\n"
    "Next == Inc\n"
    "Spec == Init /\\ [][Next]_count\n"
    "THEOREM Spec => [] (count <= Max)\n"
    "====\n"
)
_EXPECTED = [
    "TLA+ 规约 Counter",
    "扩展 EXTENDS Naturals",
    "常量 CONSTANTS Max",
    "变量 VARIABLES count",
    "定义 Init == count = 0",
    "定义 Inc == count < Max /\\ count' = count + 1",
    "定义 Next == Inc",
    "定义 Spec == Init /\\ [][Next]_count",
    "定理 THEOREM Spec => [] (count <= Max)",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_counter_spec(tmp_path):
    path = _write_doc(tmp_path / "Counter.tla")
    assert _lines(path) == _EXPECTED


def test_comments_local_instance_operator_and_proof(tmp_path):
    document = (
        "\\* 队列规约\n"
        "---- MODULE Queue ----\n"
        "(* 外层 (* 内层 *) 仍是注释 *)\n"
        "EXTENDS Sequences, FiniteSets\n"
        "CONSTANTS Data, _ \\oplus _\n"
        "VARIABLES queue\n"
        "TypeOK == queue \\in Seq(Data)\n"
        "Enqueue(x) ==\n"
        "    queue' = Append(queue, x)\n"
        "LOCAL Helper == queue /= <<>>\n"
        "a \\oplus b == a + b\n"
        "ASSUME MaxData == Data /= {}\n"
        "INSTANCE Counter WITH Max <- 10\n"
        "THEOREM Safety == []TypeOK\n"
        "PROOF\n"
        "<1>1. Init => TypeOK\n"
        "  OBVIOUS\n"
        "<1> QED\n"
        "====\n"
    )
    path = _write_doc(tmp_path / "Queue.tla", document)
    assert _lines(path) == [
        "TLA+ 规约 Queue",
        "扩展 EXTENDS Sequences, FiniteSets",
        "常量 CONSTANTS Data, _ \\oplus _",
        "变量 VARIABLES queue",
        "定义 TypeOK == queue \\in Seq(Data)",
        "定义 Enqueue(x) == queue' = Append(queue, x)",
        "本地定义 Helper == queue /= <<>>",
        "定义 a \\oplus b == a + b",
        "假定 ASSUME MaxData == Data /= {}",
        "实例 INSTANCE Counter WITH Max <- 10",
        "定理 THEOREM Safety == []TypeOK PROOF <1>1. Init => TypeOK OBVIOUS <1> QED",
    ]


def test_gbk_tla(tmp_path):
    document = '---- MODULE Demo ----\n\\* 上限说明\nLabel == "上限"\n====\n'
    path = tmp_path / "Demo.tla"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == ["TLA+ 规约 Demo", '定义 Label == "上限"']


def test_bad_shape_and_no_definition_rejected(tmp_path):
    head = "---- MODULE Bad ----\n"
    tail = "====\n"
    cases = {
        "empty.tla": "",
        "plain.tla": "这不是规约\n",
        "no-header.tla": "Init == TRUE\n====\n",
        "no-footer.tla": head + "Init == TRUE\n",
        "text-before.tla": "说明\n" + head + "Init == TRUE\n" + tail,
        "text-after.tla": head + "Init == TRUE\n" + tail + "尾注\n",
        "extends-only.tla": head + "EXTENDS Naturals\n" + tail,
        "unknown-top.tla": head + "FOO bar\nInit == TRUE\n" + tail,
        "bare-word.tla": head + "Init\n" + tail,
        "extends-bad-name.tla": head + "EXTENDS 123\nInit == TRUE\n" + tail,
        "extends-trailing-comma.tla": head + "EXTENDS Naturals,\nInit == TRUE\n" + tail,
        "variables-empty.tla": head + "VARIABLES\nInit == TRUE\n" + tail,
        "define-empty.tla": head + "Init ==\n" + tail,
        "define-leading-op.tla": head + "Init == /\\ TRUE\n" + tail,
        "define-trailing-op.tla": head + "Init == TRUE /\\\n" + tail,
        "theorem-empty.tla": head + "THEOREM\n" + tail,
        "instance-bad.tla": head + "INSTANCE 123\nInit == TRUE\n" + tail,
        "instance-bad-with.tla": head
        + "INSTANCE Counter WITH Max = 10\nInit == TRUE\n"
        + tail,
        "unbalanced.tla": head + "Init == (TRUE\n" + tail,
        "stray-close.tla": head + "Init == TRUE)\n" + tail,
        "unclosed-string.tla": head + 'Label == "未闭合\n' + tail,
        "unclosed-comment.tla": head + "(* 未闭合\nInit == TRUE\n" + tail,
        "indented-first.tla": head + "    Init == TRUE\n" + tail,
        "local-unknown.tla": head + "LOCAL FOO bar\nInit == TRUE\n" + tail,
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.tla")
    (folder / "3.tla").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_tla_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.tla")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.tla")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_tla_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.tla")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TLA+ 规约 .tla" in usage_text("0.0.0")

    bad = tmp_path / "bad.tla"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TLA+ 规约里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TLA+ 规约" in decision.stderr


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


def test_text_dialog_tla_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.tla")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.smt2 *.tptp *.tla *.als *.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Counter.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.TLA")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
