"""Esterel .strl 导入（ADR-1069）。

盘点：形式化族已认至 TTCN-3
.ttcn3（ADR-1068），唯 Esterel 同
步反应式程序 .strl 全路不认。严格
对账 module 包裹与声明头：input/
output/inout/type/constant/
function/procedure/task/relation，
未知声明头整份拒绝，模块抽成单个
纯文本 .txt 进同一缓存与文本预览
队列，只渲染不编译、不执行；顶层
拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；压缩包内成
员不递归。测试数据手写同形结构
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


_DOCUMENT = """/* 演示 ABRO */
module ABRO:
input A, B, R;
output O;
constant Limit : integer = 3;
loop
  [ await A || await B ];
  emit O;
  await R
end loop
end module

module Watcher:
input Tick;
output Alarm;
present Tick then
  emit Alarm
else
  pause
end present
end module
"""
_EXPECTED = [
    "Esterel 模块 ABRO",
    "模块 module ABRO:",
    "输入信号 input A, B, R;",
    "输出信号 output O;",
    "常量 constant Limit : integer = 3;",
    "主体 loop [ await A || await B ]; emit O; await R end loop",
    "模块 module Watcher:",
    "输入信号 input Tick;",
    "输出信号 output Alarm;",
    "主体 present Tick then emit Alarm else pause end present",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_modules(tmp_path):
    path = _write_doc(tmp_path / "ABRO.strl")
    assert _lines(path) == _EXPECTED


def test_single_module_assignment_body(tmp_path):
    document = (
        "module Counter:\n"
        "input Step;\n"
        "output Count : integer;\n"
        "var n : integer in\n"
        "  loop await Step; n := n + 1; emit Count(n) end loop\n"
        "end var\n"
        "end module\n"
    )
    path = _write_doc(tmp_path / "Counter.strl", document)
    lines = _lines(path)
    assert lines[0] == "Esterel 模块 Counter"
    assert lines[-1].startswith("主体 var n : integer in loop")


def test_gbk_strl(tmp_path):
    document = _DOCUMENT.replace("/* 演示 ABRO */", "/* 演示 ABRO（全部） */")
    path = tmp_path / "ABRO.strl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "Esterel 模块 ABRO"
    assert lines[-1].startswith("主体 present Tick")


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.strl": "",
        "plain.strl": "这不是模块\n",
        "no-module.strl": "input A;\nemit O\n",
        "unknown-decl.strl": _DOCUMENT.replace("constant Limit", "widget Limit"),
        "no-decl.strl": "module Q:\npause\nend module\n",
        "no-body.strl": "module Q:\ninput A;\nend module\n",
        "dup-module.strl": _DOCUMENT.replace("module Watcher", "module ABRO"),
        "dup-name.strl": _DOCUMENT.replace("output O;", "output A;"),
        "unterminated.strl": _DOCUMENT.rstrip()[: -len("end module")] + "\n",
        "unclosed-comment.strl": _DOCUMENT + "/* 未闭合\n",
        "trailing.strl": _DOCUMENT + "garbage\n",
        "unbalanced.strl": _DOCUMENT.replace("await R", "await R)"),
        "unclosed-loop.strl": _DOCUMENT.replace("end loop\n", ""),
        "bad-function.strl": _DOCUMENT.replace(
            "constant Limit : integer = 3;", "function Limit;"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.strl")
    (folder / "3.strl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_strl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "ABRO.strl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "ABRO.strl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_strl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "ABRO.strl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "Esterel .strl" in usage_text("0.0.0")

    bad = tmp_path / "bad.strl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "Esterel里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个Esterel" in decision.stderr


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


def test_text_dialog_strl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "ABRO.strl")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc "
        "*.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 "
        "*.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["ABRO.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "ABRO.STRL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
