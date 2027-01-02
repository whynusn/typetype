"""DiVinE .dve 导入（ADR-1067）。

盘点：形式化族已认至 P语言 .p
（ADR-1066），唯 DiVinE 分布式验
证模型 .dve 全路不认。严格对账声
明头：const/byte/int/bool/channel/
process/system，进程须有 state/
init/trans 且 init 指向已声明状
态、system async|sync 在末尾，未
知声明整份拒绝，进程/系统抽成单
个纯文本 .txt 进同一缓存与文本预
览队列，只渲染不调 DiVinE、不做
模型检查；顶层拖放/粘贴/命令行/
转发、文本对话框、文件夹内成员都
认；压缩包内成员不递归。测试数据
手写同形结构（含注释/GBK）。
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


_DOCUMENT = """// 演示缓冲
/* 块注释 */
const int N = 3;
byte count = 0;
channel put, get;
process Producer {
  state idle, busy;
  init idle;
  trans
    idle -> busy { guard count < N; sync put!; effect count = count + 1; },
    busy -> idle { sync get?; };
}
process Consumer {
  state wait, done;
  init wait;
  trans wait -> done { guard count > 0; effect count = count - 1; };
}
system async;
"""
_EXPECTED = [
    "DiVinE 模型 Demo",
    "常量 const int N = 3;",
    "变量 byte count = 0;",
    "通道 channel put, get;",
    (
        "进程 process Producer { state idle, busy; init idle; trans "
        "idle -> busy { guard count < N; sync put!; effect count = "
        "count + 1; }, busy -> idle { sync get?; }; }"
    ),
    (
        "进程 process Consumer { state wait, done; init wait; trans "
        "wait -> done { guard count > 0; effect count = count - 1; }; }"
    ),
    "系统 system async;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_model(tmp_path):
    path = _write_doc(tmp_path / "Demo.dve")
    assert _lines(path) == _EXPECTED


def test_process_and_system_only(tmp_path):
    document = (
        "process Solo { state a, b; init a; "
        "trans a -> b { effect x = 1; }; }\n"
        "system sync;\n"
    )
    path = _write_doc(tmp_path / "Q.dve", document)
    lines = _lines(path)
    assert lines[0] == "DiVinE 模型 Q"
    assert lines[-1] == "系统 system sync;"


def test_gbk_dve(tmp_path):
    document = _DOCUMENT.replace("// 演示缓冲", "// 演示缓冲（全部）")
    path = tmp_path / "Demo.dve"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "DiVinE 模型 Demo"
    assert lines[-1] == "系统 system async;"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.dve": "",
        "plain.dve": "这不是模型\n",
        "unknown.dve": _DOCUMENT + "widget foo;\n",
        "no-process.dve": "byte count = 0;\nsystem async;\n",
        "no-system.dve": _DOCUMENT.replace("system async;\n", ""),
        "system-not-last.dve": "system async;\n"
        + _DOCUMENT.replace("system async;\n", ""),
        "bad-system.dve": _DOCUMENT.replace("system async;", "system foo;"),
        "no-state.dve": _DOCUMENT.replace("state idle, busy;", ""),
        "bad-init.dve": _DOCUMENT.replace("init idle;", "init missing;"),
        "no-trans.dve": _DOCUMENT.replace("trans\n    idle -> busy", "idle -> busy"),
        "dup-process.dve": _DOCUMENT.replace("process Consumer", "process Producer"),
        "unterminated.dve": _DOCUMENT.rstrip()[:-1] + "\n",
        "unclosed-comment.dve": _DOCUMENT + "/* 未闭合\n",
        "include.dve": "include other;\n" + _DOCUMENT,
        "unbalanced.dve": _DOCUMENT.replace("guard count < N;", "guard count < N];"),
        "empty-channel.dve": _DOCUMENT.replace("channel put, get;", "channel;"),
        "trailing.dve": _DOCUMENT + "garbage\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.dve")
    (folder / "3.dve").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_dve_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.dve")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.dve")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_dve_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.dve")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "DiVinE .dve" in usage_text("0.0.0")

    bad = tmp_path / "bad.dve"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "DiVinE里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个DiVinE" in decision.stderr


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


def test_text_dialog_dve_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.dve")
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
    path = _write_doc(tmp_path / "Demo.DVE")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
