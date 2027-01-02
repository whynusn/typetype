"""TTCN-3 .ttcn3 导入（ADR-1068）。

盘点：形式化族已认至 DiVinE .dve
（ADR-1067），唯 TTCN-3 测试规约
.ttcn3 全路不认。严格对账单个
module 包裹与顶层定义头：import/
group/type/const/template/
function/altstep/testcase/control
等，未知定义头整份拒绝，定义抽成
单个纯文本 .txt 进同一缓存与文本
预览队列，只渲染不编译、不执行测
试；顶层拖放/粘贴/命令行/转发、
文本对话框、文件夹内成员都认；压
缩包内成员不递归。测试数据手写同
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


_DOCUMENT = """// 演示回声测试
/* 块注释 */
module EchoTests language "TTCN-3:2009" {
  import from CommonTypes all;
  type record Request {
    integer id,
    charstring text
  }
  type component CT {
    port P p;
  }
  const integer MaxRetries := 3;
  template Request tReq := { id := 1, text := "hi // 不是注释" }
  function fSend(in integer n) runs on CT {
    p.send(tReq);
  }
  testcase TC_Echo() runs on CT {
    fSend(1);
    setverdict(pass);
  }
  control {
    execute(TC_Echo());
  }
}
"""
_EXPECTED = [
    "TTCN-3 模块 EchoTests",
    "模块 module EchoTests",
    "导入 import from CommonTypes all;",
    "类型 type record Request { integer id, charstring text }",
    "类型 type component CT { port P p; }",
    "常量 const integer MaxRetries := 3;",
    '模板 template Request tReq := { id := 1, text := "hi // 不是注释" }',
    "函数 function fSend(in integer n) runs on CT { p.send(tReq); }",
    "测试用例 testcase TC_Echo() runs on CT { fSend(1); setverdict(pass); }",
    "控制 control { execute(TC_Echo()); }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_module(tmp_path):
    path = _write_doc(tmp_path / "EchoTests.ttcn3")
    assert _lines(path) == _EXPECTED


def test_type_and_control_only(tmp_path):
    document = (
        'module Q {\n  type integer Small (0 .. 9);\n  control { log("done"); }\n}\n'
    )
    path = _write_doc(tmp_path / "Q.ttcn3", document)
    lines = _lines(path)
    assert lines[0] == "TTCN-3 模块 Q"
    assert lines[-1] == '控制 control { log("done"); }'


def test_gbk_ttcn3(tmp_path):
    document = _DOCUMENT.replace("// 演示回声测试", "// 演示回声测试（全部）")
    path = tmp_path / "EchoTests.ttcn3"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "TTCN-3 模块 EchoTests"
    assert lines[-1] == "控制 control { execute(TC_Echo()); }"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.ttcn3": "",
        "plain.ttcn3": "这不是模块\n",
        "no-module.ttcn3": "type record R { integer x }\n",
        "unknown.ttcn3": _DOCUMENT.replace("  control {", "  widget foo;\n  control {"),
        "only-import.ttcn3": (
            "module Q {\n  import from A all;\n  import from B all;\n}\n"
        ),
        "one-unit.ttcn3": "module Q {\n  control { }\n}\n",
        "dup-name.ttcn3": _DOCUMENT.replace("testcase TC_Echo", "testcase fSend"),
        "unterminated.ttcn3": _DOCUMENT.rstrip()[:-1] + "\n",
        "unclosed-comment.ttcn3": _DOCUMENT + "/* 未闭合\n",
        "unclosed-string.ttcn3": _DOCUMENT.replace('"hi // 不是注释"', '"hi'),
        "trailing.ttcn3": _DOCUMENT + "garbage\n",
        "unbalanced.ttcn3": _DOCUMENT.replace(
            "execute(TC_Echo());", "execute(TC_Echo()];"
        ),
        "bad-import.ttcn3": _DOCUMENT.replace(
            "import from CommonTypes all;", "import CommonTypes;"
        ),
        "bad-template.ttcn3": _DOCUMENT.replace(
            "template Request tReq :=", "template Request tReq"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.ttcn3")
    (folder / "3.ttcn3").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_ttcn3_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "EchoTests.ttcn3")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "EchoTests.ttcn3")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_ttcn3_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "EchoTests.ttcn3")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "TTCN-3 .ttcn3" in usage_text("0.0.0")

    bad = tmp_path / "bad.ttcn3"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "TTCN-3里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个TTCN-3" in decision.stderr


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


def test_text_dialog_ttcn3_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "EchoTests.ttcn3")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["EchoTests.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "EchoTests.TTCN3")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
