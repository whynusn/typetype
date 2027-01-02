"""MSC .msc 导入（ADR-1071）。

盘点：形式化族已认至 SDL
.sdl（ADR-1070），唯 SDL 配套的
MSC 消息序列图 .msc 全路不认。严
格对账定义嵌套与单元头：msc/
mscdocument/instance 与 alt/opt/
loop 等以 end<关键字> 收尾，内含
inst 实例表与实例作用域 out/in/
action 事件等分号单元，未知单元
头整份拒绝，消息图抽成单个纯文
本 .txt 进同一缓存与文本预览队
列，只渲染不编译、不执行；顶层
拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；压缩包内
成员不递归。测试数据手写同形结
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


_DOCUMENT = """/* 演示消息图 */
msc Demo;
  inst User, System;
  User: out Request to System;
  System: in Request from User;
  System: action Process;
  alt Ok;
    System: out Response to User;
    User: in Response from System;
  endalt Ok;
endmsc Demo;
"""
_EXPECTED = [
    "MSC 消息图 Demo",
    "消息图 msc Demo;",
    "实例表 inst User, System;",
    "发出 User: out Request to System;",
    "接收 System: in Request from User;",
    "动作 System: action Process;",
    "备选 alt Ok;",
    "发出 System: out Response to User;",
    "接收 User: in Response from System;",
    "结束 endalt Ok;",
    "结束 endmsc Demo;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_chart(tmp_path):
    path = _write_doc(tmp_path / "Demo.msc")
    assert _lines(path) == _EXPECTED


def test_document_and_instance(tmp_path):
    document = (
        "MSCDOCUMENT Doc;\n"
        "  MSC Inner;\n"
        "    INSTANCE Worker;\n"
        "      action Boot;\n"
        "    ENDINSTANCE Worker;\n"
        "    reference Other;\n"
        "  ENDMSC Inner;\n"
        "ENDMSCDOCUMENT Doc;\n"
    )
    path = _write_doc(tmp_path / "Doc.msc", document)
    lines = _lines(path)
    assert lines[0] == "MSC 消息图 Doc"
    assert lines[1] == "消息图文档 MSCDOCUMENT Doc;"
    assert lines[-1] == "结束 ENDMSCDOCUMENT Doc;"


def test_gbk_msc(tmp_path):
    document = _DOCUMENT.replace("/* 演示消息图 */", "/* 演示消息图（全部） */")
    path = tmp_path / "Demo.msc"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "MSC 消息图 Demo"
    assert lines[-1] == "结束 endmsc Demo;"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.msc": "",
        "plain.msc": "这不是消息图\n",
        "no-msc.msc": "inst User;\n",
        "unknown-unit.msc": _DOCUMENT.replace("inst User", "widget User"),
        "unknown-scoped.msc": _DOCUMENT.replace("User: out", "User: widget"),
        "empty-body.msc": "msc Q;\nendmsc Q;\n",
        "dup-name.msc": _DOCUMENT.replace(
            "alt Ok;", "instance Demo;\n    action X;\n  endinstance Demo;\n  alt Ok;"
        ),
        "name-mismatch.msc": _DOCUMENT.replace("endmsc Demo", "endmsc Other"),
        "unterminated.msc": _DOCUMENT.replace("endmsc Demo;\n", ""),
        "mismatched.msc": _DOCUMENT.replace("endalt Ok", "endopt Ok"),
        "unclosed-comment.msc": _DOCUMENT + "/* 未闭合\n",
        "trailing.msc": _DOCUMENT + "garbage\n",
        "unbalanced.msc": _DOCUMENT.replace("action Process", "action Process)"),
        "double-semi.msc": _DOCUMENT.replace("inst User, System;", "inst User;;"),
        "alt-at-top.msc": "alt Ok;\n  message Ping;\nendalt Ok;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.msc")
    (folder / "3.msc").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_msc_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.msc")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.msc")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_msc_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.msc")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "MSC .msc" in usage_text("0.0.0")

    bad = tmp_path / "bad.msc"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "MSC里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个MSC" in decision.stderr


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


def test_text_dialog_msc_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.msc")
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
    path = _write_doc(tmp_path / "Demo.MSC")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
