"""CafeOBJ .cafe 导入（ADR-1074）。

盘点：Maude .maude（ADR-1050）
已认，唯同族的 CafeOBJ 代数规约
.cafe 全路不认。严格对账单元：
mod/mod*/mod!/module Name
[参数] { 声明 }、view Name
from A to B { 映射 }，-- 行注
释、字符串保留，形不符整份拒
绝，规约抽成单个纯文本 .txt 进
同一缓存与文本预览队列，只渲染
不调 CafeOBJ 工具、不验证；顶
层拖放/粘贴/命令行/转发、文本
对话框、文件夹内成员都认；压缩
包内成员不递归。测试数据手写同
形结构（含注释/GBK）。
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
mod! COUNTER {
  [Counter]
  op zero : -> Counter
  op inc : Counter -> Counter
  op label : -> String
  eq label = "计数--器" .
  var C : Counter
  eq inc(inc(C)) = inc(C) .
}
view CounterView from COUNTER to COUNTER {
  sort Counter -> Counter,
  op zero -> zero
}
"""
_EXPECTED = [
    "CafeOBJ 规约 Counter",
    "模块 mod! COUNTER {",
    "定义 [Counter] op zero : -> Counter op inc : Counter -> Counter "
    'op label : -> String eq label = "计数--器" . var C : Counter '
    "eq inc(inc(C)) = inc(C) .",
    "结束 } COUNTER",
    "视图 view CounterView from COUNTER to COUNTER {",
    "映射 sort Counter -> Counter, op zero -> zero",
    "结束 } CounterView",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_specification(tmp_path):
    path = _write_doc(tmp_path / "Counter.cafe")
    assert _lines(path) == _EXPECTED


def test_loose_module_params_and_star(tmp_path):
    document = (
        "mod* LIST[X :: TRIV] {\n"
        "  pr(TRIV)\n"
        "  [List]\n"
        "  op nil : -> List\n"
        "}\n"
        "module BOOL {\n"
        "  [Bool]\n"
        "  ops true false : -> Bool\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "List.cafe", document)
    lines = _lines(path)
    assert lines[0] == "CafeOBJ 规约 List"
    assert "模块 mod* LIST[X :: TRIV] {" in lines
    assert lines[-1] == "结束 } BOOL"


def test_gbk_cafeobj(tmp_path):
    document = _DOCUMENT.replace("-- 演示计数器", "-- 演示计数器（全部）")
    path = tmp_path / "Counter.cafe"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CafeOBJ 规约 Counter"
    assert lines[-1] == "结束 } CounterView"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.cafe": "",
        "plain.cafe": "这不是规约\n",
        "view-only.cafe": "view V from A to B { sort A -> B }\n",
        "dup-name.cafe": _DOCUMENT + _DOCUMENT,
        "unclosed.cafe": _DOCUMENT.rsplit("}", 1)[0],
        "empty-body.cafe": "mod! M { }\n",
        "no-decl.cafe": "mod! M { hello world }\n",
        "nested.cafe": "mod! M { op f : -> S mod! N { op g : -> S } }\n",
        "view-no-from.cafe": _DOCUMENT.replace(
            "view CounterView from COUNTER to COUNTER", "view CounterView"
        ),
        "view-no-arrow.cafe": _DOCUMENT.replace(
            "sort Counter -> Counter,", "sort Counter Counter,"
        ).replace("op zero -> zero", "op zero zero"),
        "keyword-name.cafe": "mod! eq { op f : -> S }\n",
        "trailing.cafe": _DOCUMENT + "garbage\n",
        "unbalanced.cafe": _DOCUMENT.replace("inc(C)", "inc(C))", 1),
        "unclosed-string.cafe": _DOCUMENT.replace('"计数--器"', '"计数'),
        "stray-close.cafe": _DOCUMENT + "}\n",
        "bad-header.cafe": "mod! { op f : -> S }\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.cafe")
    (folder / "3.cafe").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cafeobj_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.cafe")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.cafe")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cafeobj_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.cafe")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CafeOBJ .cafe" in usage_text("0.0.0")

    bad = tmp_path / "bad.cafe"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CafeOBJ里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CafeOBJ" in decision.stderr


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


def test_text_dialog_cafeobj_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.cafe")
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
    path = _write_doc(tmp_path / "Counter.CAFE")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
