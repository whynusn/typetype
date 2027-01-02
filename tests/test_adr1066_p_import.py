"""P语言 .p 导入（ADR-1066）。

盘点：形式化族已认至 CryptoVerif .cv
（ADR-1065），唯 P 状态机建模语言 .p
全路不认。.p 与 Prolog 同后缀，故严格
对账声明头：type/event/machine/spec/
fun/interface/module/test/enum 等，
须有带 start state 的机器，未知声明
整份拒绝，事件/机器/规格抽成单个纯
文本 .txt 进同一缓存与文本预览队列，
只渲染不调 P 编译器、不做模型检查；
顶层拖放/粘贴/命令行/转发、文本对话
框、文件夹内成员都认；压缩包内成员
不递归。测试数据手写同形结构（含注
释/GBK）。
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


_DOCUMENT = """// 演示协议
/* 块注释 */
type payload = (id: int, body: string);
event eHello: payload;
event eBye;
machine Hello {
  var seen: int;
  start state Init {
    entry {
      seen = 0;
      send this, eHello, (id = 1, body = "hi // there");
    }
    on eBye goto Done;
  }
  state Done {
    entry { raise halt; }
  }
}
spec NoByeFirst observes eHello, eBye {
  start state WaitHello {
    on eBye do { assert false, "bye first"; }
    on eHello goto WaitBye;
  }
  state WaitBye {
    ignore eHello;
  }
}
"""
_EXPECTED = [
    "P语言 模型 Demo",
    "类型 type payload = (id: int, body: string);",
    "事件 event eHello: payload;",
    "事件 event eBye;",
    (
        "机器 machine Hello { var seen: int; start state Init { entry { "
        'seen = 0; send this, eHello, (id = 1, body = "hi // there"); } '
        "on eBye goto Done; } state Done { entry { raise halt; } } }"
    ),
    (
        "规格 spec NoByeFirst observes eHello, eBye { start state WaitHello { "
        'on eBye do { assert false, "bye first"; } on eHello goto WaitBye; } '
        "state WaitBye { ignore eHello; } }"
    ),
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_model(tmp_path):
    path = _write_doc(tmp_path / "Demo.p")
    assert _lines(path) == _EXPECTED


def test_machine_and_event_only(tmp_path):
    document = (
        "event ePing;\n"
        "machine Pinger { start state Init { entry { send this, ePing; } } }\n"
    )
    path = _write_doc(tmp_path / "Q.p", document)
    lines = _lines(path)
    assert lines[0] == "P语言 模型 Q"
    assert lines[-1].startswith("机器 machine Pinger {")


def test_gbk_p(tmp_path):
    document = _DOCUMENT.replace("// 演示协议", "// 演示协议（全部）")
    path = tmp_path / "Demo.p"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "P语言 模型 Demo"
    assert lines[-1].startswith("规格 spec NoByeFirst")


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.p": "",
        "plain.p": "这不是模型\n",
        "prolog.p": "parent(tom, bob).\nancestor(X, Y) :- parent(X, Y).\n",
        "unknown.p": _DOCUMENT + "widget foo;\n",
        "no-machine.p": "event eHello;\nevent eBye;\n",
        "machine-only.p": "machine Solo { start state Init { } }\n",
        "no-start-state.p": _DOCUMENT.replace("start state Init", "state Init"),
        "spec-no-observes.p": _DOCUMENT.replace(
            "spec NoByeFirst observes eHello, eBye", "spec NoByeFirst"
        ),
        "unterminated.p": _DOCUMENT.rstrip()[:-1] + "\n",
        "unclosed-comment.p": _DOCUMENT + "/* 未闭合\n",
        "unclosed-string.p": _DOCUMENT.replace('"hi // there"', '"hi'),
        "include.p": "include other;\n" + _DOCUMENT,
        "unbalanced.p": _DOCUMENT.replace(
            'body = "hi // there");', 'body = "hi // there";'
        ),
        "empty-decl.p": _DOCUMENT.replace("event eBye;", "event;"),
        "trailing.p": _DOCUMENT + "garbage\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.p")
    (folder / "3.p").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_p_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.p")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.p")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_p_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.p")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "P语言 .p" in usage_text("0.0.0")

    bad = tmp_path / "bad.p"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "P语言里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个P语言" in decision.stderr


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


def test_text_dialog_p_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.p")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc "
        "*.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 *.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl *.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Demo.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Demo.P")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
