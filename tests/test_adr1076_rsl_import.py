"""RAISE .rsl 导入（ADR-1076）。

盘点：CASL .casl（ADR-1075）
已认，唯同族的 RAISE 规约语言
RSL .rsl 全路不认。严格对账单
元：scheme/theory Name =
class 声明 end、object Name
: Scheme，-- 行注释，形不符整
份拒绝，规约抽成单个纯文本
.txt 进同一缓存与文本预览队
列，只渲染不调 RAISE 工具、不
验证；顶层拖放/粘贴/命令行/转
发、文本对话框、文件夹内成员
都认；压缩包内成员不递归。测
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
scheme Counter =
  class
    type Counter
    value zero : Counter,
          inc : Counter -> Counter,
          val : Counter -> Int
    axiom forall c : Counter :-
      val(inc(c)) is val(c) + 1
  end
object Main : Counter
"""
_EXPECTED = [
    "RAISE 规约 Counter",
    "模式 scheme Counter = class",
    "定义 type Counter value zero : Counter, inc : Counter -> Counter, "
    "val : Counter -> Int axiom forall c : Counter :- "
    "val(inc(c)) is val(c) + 1",
    "结束 end Counter",
    "对象 object Main : Counter",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_specification(tmp_path):
    path = _write_doc(tmp_path / "Counter.rsl")
    assert _lines(path) == _EXPECTED


def test_theory_and_variable_channel(tmp_path):
    document = (
        "theory OrderTheory =\n"
        "  class\n"
        "    type Elem\n"
        "    value le : Elem >< Elem -> Bool\n"
        "    axiom forall x : Elem :- le(x, x)\n"
        "  end\n"
        "scheme Buffer =\n"
        "  class\n"
        "    variable buf : Int\n"
        "    channel put : Int\n"
        "  end\n"
    )
    path = _write_doc(tmp_path / "Buffer.rsl", document)
    lines = _lines(path)
    assert lines[0] == "RAISE 规约 Buffer"
    assert "理论 theory OrderTheory = class" in lines
    assert "模式 scheme Buffer = class" in lines
    assert lines[-1] == "结束 end Buffer"


def test_gbk_rsl(tmp_path):
    document = _DOCUMENT.replace("-- 演示计数器", "-- 演示计数器（全部）")
    path = tmp_path / "Counter.rsl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "RAISE 规约 Counter"
    assert lines[-1] == "对象 object Main : Counter"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.rsl": "",
        "plain.rsl": "这不是规约\n",
        "object-only.rsl": "object Main : Counter\n",
        "dup-name.rsl": _DOCUMENT + _DOCUMENT,
        "unclosed.rsl": _DOCUMENT.replace("  end\n", "", 1),
        "empty-body.rsl": "scheme M =\n  class\n  end\n",
        "no-decl.rsl": "scheme M =\n  class\n    hello world\n  end\n",
        "nested.rsl": (
            "scheme M =\n  class\n    type T\n"
            "    scheme N =\n      class\n        type U\n      end\n  end\n"
        ),
        "object-no-scheme.rsl": _DOCUMENT.replace(
            "object Main : Counter", "object Main"
        ),
        "object-keyword-scheme.rsl": _DOCUMENT.replace(
            "object Main : Counter", "object Main : class"
        ),
        "keyword-name.rsl": "scheme type =\n  class\n    type T\n  end\n",
        "trailing.rsl": _DOCUMENT + "garbage\n",
        "unbalanced.rsl": _DOCUMENT.replace("val(inc(c))", "val(inc(c)))", 1),
        "stray-end.rsl": _DOCUMENT + "end\n",
        "bad-header.rsl": "scheme =\n  class\n    type T\n  end\n",
        "no-class.rsl": "scheme M =\n    type T\n  end\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.rsl")
    (folder / "3.rsl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_rsl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Counter.rsl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Counter.rsl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_rsl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Counter.rsl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "RAISE .rsl" in usage_text("0.0.0")

    bad = tmp_path / "bad.rsl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "RAISE里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个RAISE" in decision.stderr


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


def test_text_dialog_rsl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Counter.rsl")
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
    path = _write_doc(tmp_path / "Counter.RSL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
