"""SDL .sdl 导入（ADR-1070）。

盘点：形式化族已认至 Esterel
.strl（ADR-1069），唯 SDL 形式化
规约 .sdl 全路不认。严格对账定义
嵌套与单元头：system/block/
process/procedure/service/state
等定义以 end<关键字> 收尾，内含
signal/dcl/input/output/
nextstate 等分号单元，未知单元头
整份拒绝，规约抽成单个纯文本
.txt 进同一缓存与文本预览队列，
只渲染不编译、不执行；顶层拖放/
粘贴/命令行/转发、文本对话框、
文件夹内成员都认；压缩包内成员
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


_DOCUMENT = """/* 演示系统 */
system Demo;
  signal Ping, Pong;
  block Controller referenced;
  process Worker;
    dcl Count Integer := 0;
    start;
      nextstate Idle;
    state Idle;
      input Ping;
        task Count := Count + 1;
        output Pong;
        nextstate Idle;
    endstate;
  endprocess Worker;
endsystem Demo;
"""
_EXPECTED = [
    "SDL 规约 Demo",
    "系统 system Demo;",
    "信号 signal Ping, Pong;",
    "块引用 block Controller referenced;",
    "进程 process Worker;",
    "声明 dcl Count Integer := 0;",
    "启动 start;",
    "次态 nextstate Idle;",
    "状态 state Idle;",
    "输入 input Ping;",
    "任务 task Count := Count + 1;",
    "输出 output Pong;",
    "次态 nextstate Idle;",
    "结束 endstate;",
    "结束 endprocess Worker;",
    "结束 endsystem Demo;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_system(tmp_path):
    path = _write_doc(tmp_path / "Demo.sdl")
    assert _lines(path) == _EXPECTED


def test_package_and_comment_keyword(tmp_path):
    document = (
        "comment 演示包 endcomment\n"
        "PACKAGE DemoPkg;\n"
        "  NEWTYPE Counter;\n"
        "    literals zero, one;\n"
        "    operators succ;\n"
        "  ENDNEWTYPE Counter;\n"
        "ENDPACKAGE DemoPkg;\n"
    )
    path = _write_doc(tmp_path / "DemoPkg.sdl", document)
    lines = _lines(path)
    assert lines[0] == "SDL 规约 DemoPkg"
    assert lines[1] == "包 PACKAGE DemoPkg;"
    assert lines[-1] == "结束 ENDPACKAGE DemoPkg;"


def test_gbk_sdl(tmp_path):
    document = _DOCUMENT.replace("/* 演示系统 */", "/* 演示系统（全部） */")
    path = tmp_path / "Demo.sdl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "SDL 规约 Demo"
    assert lines[-1] == "结束 endsystem Demo;"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.sdl": "",
        "plain.sdl": "这不是规约\n",
        "no-system.sdl": "signal Ping;\n",
        "unknown-unit.sdl": _DOCUMENT.replace("signal Ping", "widget Ping"),
        "empty-body.sdl": "system Q;\nendsystem Q;\n",
        "dup-name.sdl": _DOCUMENT.replace("process Worker", "process Demo"),
        "name-mismatch.sdl": _DOCUMENT.replace("endsystem Demo", "endsystem Other"),
        "unterminated.sdl": _DOCUMENT.replace("endsystem Demo;\n", ""),
        "mismatched.sdl": _DOCUMENT.replace("endprocess Worker", "endblock Worker"),
        "unclosed-comment.sdl": _DOCUMENT + "/* 未闭合\n",
        "unclosed-keyword-comment.sdl": _DOCUMENT + "comment 未闭合\n",
        "trailing.sdl": _DOCUMENT + "garbage\n",
        "unbalanced.sdl": _DOCUMENT.replace("Count + 1", "Count + 1)"),
        "double-semi.sdl": _DOCUMENT.replace("signal Ping, Pong;", "signal Ping;;"),
        "state-at-top.sdl": "state Idle;\n  input Ping;\nendstate;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sdl")
    (folder / "3.sdl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sdl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.sdl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.sdl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sdl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.sdl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SDL .sdl" in usage_text("0.0.0")

    bad = tmp_path / "bad.sdl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SDL里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SDL" in decision.stderr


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


def test_text_dialog_sdl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.sdl")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Demo.SDL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
