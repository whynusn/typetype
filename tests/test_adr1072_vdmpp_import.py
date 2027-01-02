"""VDM++ .vdmpp 导入（ADR-1072）。

盘点：VDM-SL .vdmsl 已认
（ADR-1053）且其解析器明说
class/traces 等 VDM++ 关键字不
是 .vdmsl 的定义节，唯面向对象
扩展 VDM++ .vdmpp 全路不认。严
格对账类与定义节：class Name
[is subclass of 父类表] 头、end
Name 收尾可多类，类内 instance
variables/values/types/
functions/operations/sync/
thread/traces 节头单独成行，未
知/不支持节头整份拒绝，规约抽成
单个纯文本 .txt 进同一缓存与文
本预览队列，只渲染不调 VDM 工
具、不验证；顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹内成
员都认；压缩包内成员不递归。测
试数据手写同形结构（含注释/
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


_DOCUMENT = """-- 演示计数器
class Counter
instance variables
  private count : nat := 0;
  inv count <= 100;
values
  public MAX : nat = 100;
types
  public Step = nat;
functions
  public double: nat -> nat
  double(n) == n * 2;
operations
  public Inc: () ==> ()
  Inc() == count := count + 1
  post count > 0;
sync
  per Inc => count < MAX;
traces
  T1: Inc; Inc;
end Counter
"""
_EXPECTED = [
    "VDM++ 规约 Counter",
    "类 class Counter",
    "实例变量 instance variables private count : nat := 0; inv count <= 100;",
    "值 values public MAX : nat = 100;",
    "类型 types public Step = nat;",
    "函数 functions public double: nat -> nat double(n) == n * 2;",
    "操作 operations public Inc: () ==> () Inc() == count := count + 1 post count > 0;",
    "同步 sync per Inc => count < MAX;",
    "测试轨迹 traces T1: Inc; Inc;",
    "结束 end Counter",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_class(tmp_path):
    path = _write_doc(tmp_path / "Counter.vdmpp")
    assert _lines(path) == _EXPECTED


def test_inheritance_thread_and_second_class(tmp_path):
    document = (
        "class Base\n"
        "operations\n"
        "  public Run: () ==> ()\n"
        "  Run() is not yet specified;\n"
        "end Base\n"
        "class Worker\n"
        "is subclass of Base\n"
        "instance variables\n"
        "  private ready : bool := false;\n"
        "thread\n"
        "  periodic(100, 0, 0, 0)(Run);\n"
        "end Worker\n"
    )
    path = _write_doc(tmp_path / "Worker.vdmpp", document)
    lines = _lines(path)
    assert lines[0] == "VDM++ 规约 Worker"
    assert "类 class Worker is subclass of Base" in lines
    assert "线程 thread periodic(100, 0, 0, 0)(Run);" in lines
    assert lines[-1] == "结束 end Worker"


def test_gbk_vdmpp(tmp_path):
    document = _DOCUMENT.replace("-- 演示计数器", "-- 演示计数器（全部）")
    path = tmp_path / "Counter.vdmpp"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "VDM++ 规约 Counter"
    assert lines[-1] == "结束 end Counter"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.vdmpp": "",
        "plain.vdmpp": "这不是规约\n",
        "no-class.vdmpp": "values\n  x : nat = 1;\n",
        "unknown-section.vdmpp": _DOCUMENT.replace("values\n", "definitions\n"),
        "empty-section.vdmpp": _DOCUMENT.replace(
            "values\n  public MAX : nat = 100;\n", "values\n"
        ),
        "no-section.vdmpp": "class Q\nend Q\n",
        "dup-class.vdmpp": _DOCUMENT + _DOCUMENT,
        "name-mismatch.vdmpp": _DOCUMENT.replace("end Counter", "end Other"),
        "unterminated.vdmpp": _DOCUMENT.replace("end Counter\n", ""),
        "self-parent.vdmpp": _DOCUMENT.replace(
            "class Counter\n", "class Counter is subclass of Counter\n"
        ),
        "dup-instance.vdmpp": _DOCUMENT.replace(
            "values\n", "instance variables\n  y : nat;\nvalues\n"
        ),
        "bad-values.vdmpp": _DOCUMENT.replace("MAX : nat = 100", "MAX : nat"),
        "bad-operations.vdmpp": _DOCUMENT.replace(
            "Inc() == count := count + 1", "Inc() count := count + 1"
        ),
        "unclosed-comment.vdmpp": _DOCUMENT + "/* 未闭合\n",
        "trailing.vdmpp": _DOCUMENT + "garbage\n",
        "unbalanced.vdmpp": _DOCUMENT.replace("double(n)", "double(n))"),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.vdmpp")
    (folder / "3.vdmpp").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_vdmpp_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.vdmpp")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.vdmpp")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_vdmpp_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.vdmpp")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "VDM++ .vdmpp" in usage_text("0.0.0")

    bad = tmp_path / "bad.vdmpp"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "VDM++里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个VDM++" in decision.stderr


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


def test_text_dialog_vdmpp_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.vdmpp")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Counter.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Counter.VDMPP")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
