"""PRISM 模型 .prism 导入（ADR-1035）。

盘点：规则/约束族已认 Notation3 .n3、RIF .rif、CLIPS .clp、
Drools .drl、Prolog .prolog、MiniZinc .mzn、ASP .lp、SMT-LIB
.smt2、TPTP .tptp、TLA+ .tla、Alloy .als、Promela .pml、NuSMV
.smv，唯 PRISM 概率模型检查器的模型 .prism 全路不认。格式是
模型类型 + const/formula/label/global + module 命令 + rewards
等，// 与 /* */ 注释。改：严格对账构造与声明/命令/更新形，
未知构造与无模块整份拒绝，条目抽成单个纯文本 .txt 进同一缓
存与文本预览队列，只渲染不调 PRISM；顶层拖放/粘贴/命令行/
转发、文本对话框、文件夹内成员都认；压缩包内成员不递归。
只认 .prism（.pm 歧义不认）。测试数据手写同形结构（含奖励/
系统/GBK）。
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
    "// 掷币模型\n"
    "dtmc\n"
    "const double p = 0.5;\n"
    'label "done" = s = 2;\n'
    "module coin\n"
    "  s : [0..2] init 0;\n"
    "  [] s = 0 -> p : (s' = 1) + (1 - p) : (s' = 2);\n"
    "  [flip] s = 1 -> (s' = 2);\n"
    "endmodule\n"
    'rewards "steps"\n'
    "  s < 2 : 1;\n"
    "endrewards\n"
)
_EXPECTED = [
    "PRISM 模型",
    "模型类型 dtmc",
    "常量 const double p = 0.5;",
    '标签 label "done" = s = 2;',
    "模块 module coin",
    "变量 s : [0..2] init 0;",
    "命令 [] s = 0 -> p : (s' = 1) + (1 - p) : (s' = 2);",
    "命令 [flip] s = 1 -> (s' = 2);",
    '奖励 rewards "steps"',
    "奖励条目 s < 2 : 1;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_coin_model(tmp_path):
    path = _write_doc(tmp_path / "coin.prism")
    assert _lines(path) == _EXPECTED


def test_formula_global_system_init_and_player(tmp_path):
    document = (
        "mdp\n"
        "const int N;\n"
        "formula full = x = N;\n"
        "global g : bool init false;\n"
        "module worker\n"
        "  x : [0..N] init 0;\n"
        "  [inc] !full -> (x' = x + 1) & (g' = true);\n"
        "endmodule\n"
        "player p1 worker, [inc] endplayer\n"
        "init x = 0 & !g endinit\n"
        "system worker endsystem\n"
    )
    path = _write_doc(tmp_path / "worker.prism", document)
    assert _lines(path) == [
        "PRISM 模型",
        "模型类型 mdp",
        "常量 const int N;",
        "公式 formula full = x = N;",
        "全局变量 global g : bool init false;",
        "模块 module worker",
        "变量 x : [0..N] init 0;",
        "命令 [inc] !full -> (x' = x + 1) & (g' = true);",
        "玩家 player p1 worker, [inc]",
        "初始 init x = 0 & !g",
        "系统 system worker",
    ]


def test_gbk_prism(tmp_path):
    document = (
        "/* 上限模型 */\n"
        "ctmc\n"
        "module m\n"
        "  c : [0..4] init 0; // 计数\n"
        "  [] c < 4 -> 1.0 : (c' = c + 1);\n"
        "endmodule\n"
    )
    path = tmp_path / "demo.prism"
    path.write_bytes(document.encode("gbk"))
    assert _lines(path) == [
        "PRISM 模型",
        "模型类型 ctmc",
        "模块 module m",
        "变量 c : [0..4] init 0;",
        "命令 [] c < 4 -> 1.0 : (c' = c + 1);",
    ]


def test_bad_shape_and_no_module_rejected(tmp_path):
    cases = {
        "empty.prism": "",
        "plain.prism": "这不是模型\n",
        "no-type.prism": "module m\n  x : bool;\nendmodule\n",
        "type-only.prism": "dtmc\n",
        "unknown.prism": "dtmc\nfoo bar;\n",
        "module-keyword-name.prism": "dtmc\nmodule const\n  x : bool;\nendmodule\n",
        "module-empty.prism": "dtmc\nmodule m\nendmodule\n",
        "module-unclosed.prism": "dtmc\nmodule m\n  x : bool;\n",
        "decl-no-colon.prism": "dtmc\nmodule m\n  x bool;\nendmodule\n",
        "decl-bad-range.prism": "dtmc\nmodule m\n  x : [0..];\nendmodule\n",
        "decl-keyword-name.prism": "dtmc\nmodule m\n  const : bool;\nendmodule\n",
        "command-no-arrow.prism": "dtmc\nmodule m\n  [] x = 1;\nendmodule\n",
        "command-bad-update.prism": (
            "dtmc\nmodule m\n  x : bool;\n  [] true -> (x = true);\nendmodule\n"
        ),
        "command-prime-guard.prism": (
            "dtmc\nmodule m\n  x : bool;\n  [] x' -> true;\nendmodule\n"
        ),
        "const-bad.prism": "dtmc\nconst int 123;\nmodule m\n  x : bool;\nendmodule\n",
        "label-unquoted.prism": (
            "dtmc\nlabel done = true;\nmodule m\n  x : bool;\nendmodule\n"
        ),
        "rewards-empty.prism": (
            "dtmc\nmodule m\n  x : bool;\nendmodule\nrewards\nendrewards\n"
        ),
        "rewards-no-colon.prism": (
            "dtmc\nmodule m\n  x : bool;\nendmodule\nrewards\n  true;\nendrewards\n"
        ),
        "unbalanced.prism": "dtmc\nmodule m\n  x : [0..2;\nendmodule\n",
        "stray-close.prism": "dtmc\nmodule m\n  x : bool);\nendmodule\n",
        "unterminated-comment.prism": "dtmc\n/* 未闭合\nmodule m\n",
        "second-type.prism": "dtmc\ndtmcdtmc\nmodule m\n  x : bool;\nendmodule\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.prism")
    (folder / "3.prism").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_prism_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "coin.prism")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "coin.prism")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_prism_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "coin.prism")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "PRISM 模型 .prism" in usage_text("0.0.0")

    bad = tmp_path / "bad.prism"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "PRISM 模型里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个PRISM 模型" in decision.stderr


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


def test_text_dialog_prism_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "coin.prism")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.pml *.smv *.prism *.mcrl2 *.csp *.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr *.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc *.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["coin.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "UPPER.PRISM")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
