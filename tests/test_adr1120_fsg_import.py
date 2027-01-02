"""FSG .fsg 导入（ADR-1120）。

盘点：语音文法族已认
GRXML .grxml（ADR-1011）
与 JSGF .jsgf
（ADR-1119），解析器生
成器族已认 ANTLR/JavaCC/
Bison/Flex/Menhir/
ocamllex/Jison/Coco/R/
SableCC/LALRPOP/BNFC/
SDF3/Rascal/Alex/JJTree/
Lezer/Lemon/Pegen/Marpa/
Pegex/Treetop/Citrus 等，
唯 CMU Sphinx/
PocketSphinx 的有限状态
文法 .fsg 全路不认。严
格对账单元：FSG_BEGIN
可带文法名、NUM_STATES/
START_STATE/FINAL_STATE
（或短形 N/S/F）依次声
明、状态号落在状态数
内、TRANSITION（或短形
T）转移源/目标/概率
(0, 1]/可选词（无词是
空转移）、转移不许重
复、至少一条带词转移且
终止状态可达、# 整行注
释、FSG_END 收尾；形不
符整份拒绝，文法抽成单
个纯文本 .txt 进同一缓
存与文本预览队列，不做
识别；顶层拖放/粘贴/命
令行/转发、文本对话框、
文件夹内成员都认；压缩
包内成员不递归。测试数
据手写同形结构（含注释/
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


_DOCUMENT = """FSG_BEGIN commands
NUM_STATES 4
START_STATE 0
FINAL_STATE 3
TRANSITION 0 1 1.0 open
TRANSITION 1 2 0.6 the
TRANSITION 1 2 0.4 a
TRANSITION 2 3 1.0 file
FSG_END
"""
_EXPECTED = [
    "FSG 文法 commands",
    "文法名 commands",
    "状态数 4",
    "起始状态 0",
    "终止状态 3",
    "转移 0 → 1（概率 1.0）: open",
    "转移 1 → 2（概率 0.6）: the",
    "转移 1 → 2（概率 0.4）: a",
    "转移 2 → 3（概率 1.0）: file",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_grammar(tmp_path):
    path = _write_doc(tmp_path / "commands.fsg")
    assert _lines(path) == _EXPECTED


def test_short_forms_and_epsilon(tmp_path):
    document = (
        "# 演示文法\n"
        "FSG_BEGIN\n"
        "N 3\n"
        "S 0\n"
        "F 2\n"
        "# 转移\n"
        "T 0 1 0.5\n"
        "T 0 1 .5 <s>\n"
        "T 1 2 1 don't-stop\n"
        "FSG_END\n"
        "# 尾注\n"
    )
    path = _write_doc(tmp_path / "short.fsg", document)
    assert _lines(path) == [
        "FSG 文法 short",
        "状态数 3",
        "起始状态 0",
        "终止状态 2",
        "转移 0 → 1（概率 0.5）: （空）",
        "转移 0 → 1（概率 .5）: <s>",
        "转移 1 → 2（概率 1）: don't-stop",
    ]


def test_minimal_grammar(tmp_path):
    document = (
        "FSG_BEGIN bare\n"
        "NUM_STATES 2\n"
        "START_STATE 0\n"
        "FINAL_STATE 1\n"
        "TRANSITION 0 1 1.0 hello\n"
        "FSG_END\n"
    )
    path = _write_doc(tmp_path / "bare.fsg", document)
    assert _lines(path) == [
        "FSG 文法 bare",
        "文法名 bare",
        "状态数 2",
        "起始状态 0",
        "终止状态 1",
        "转移 0 → 1（概率 1.0）: hello",
    ]


def test_gbk_fsg(tmp_path):
    document = _DOCUMENT.replace("TRANSITION 0 1", "# 命令文法（全部）\nTRANSITION 0 1")
    path = tmp_path / "commands.fsg"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "FSG 文法 commands"
    assert lines[-1] == _EXPECTED[-1]


_HEAD = "FSG_BEGIN g\nNUM_STATES 2\nSTART_STATE 0\nFINAL_STATE 1\n"
_MOVE = "TRANSITION 0 1 1.0 hello\n"
_TAIL = "FSG_END\n"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.fsg": "",
        "comments-only.fsg": "# 只有注释\n",
        "prose.fsg": "这不是 文法\nhello world\n",
        "no-begin.fsg": "NUM_STATES 2\nSTART_STATE 0\nFINAL_STATE 1\n" + _MOVE + _TAIL,
        "begin-extra.fsg": "FSG_BEGIN g extra\n"
        + _HEAD.split("\n", 1)[1]
        + _MOVE
        + _TAIL,
        "bad-name.fsg": "FSG_BEGIN <g>\n" + _HEAD.split("\n", 1)[1] + _MOVE + _TAIL,
        "no-end.fsg": _HEAD + _MOVE,
        "trailing.fsg": _HEAD + _MOVE + _TAIL + "hello\n",
        "end-extra.fsg": _HEAD + _MOVE + "FSG_END extra\n",
        "no-num.fsg": "FSG_BEGIN g\nSTART_STATE 0\nFINAL_STATE 1\n" + _MOVE + _TAIL,
        "zero-states.fsg": _HEAD.replace("NUM_STATES 2", "NUM_STATES 0")
        + _MOVE
        + _TAIL,
        "leading-zero.fsg": _HEAD.replace("NUM_STATES 2", "NUM_STATES 02")
        + _MOVE
        + _TAIL,
        "negative-states.fsg": _HEAD.replace("NUM_STATES 2", "NUM_STATES -2")
        + _MOVE
        + _TAIL,
        "huge-states.fsg": _HEAD.replace("NUM_STATES 2", "NUM_STATES 1000001")
        + _MOVE
        + _TAIL,
        "start-out.fsg": _HEAD.replace("START_STATE 0", "START_STATE 2")
        + _MOVE
        + _TAIL,
        "final-out.fsg": _HEAD.replace("FINAL_STATE 1", "FINAL_STATE 9")
        + _MOVE
        + _TAIL,
        "dup-num.fsg": _HEAD + "NUM_STATES 2\n" + _MOVE + _TAIL,
        "order.fsg": "FSG_BEGIN g\nSTART_STATE 0\nNUM_STATES 2\nFINAL_STATE 1\n"
        + _MOVE
        + _TAIL,
        "no-transition.fsg": _HEAD + _TAIL,
        "epsilon-only.fsg": _HEAD + "TRANSITION 0 1 1.0\n" + _TAIL,
        "unreachable.fsg": _HEAD.replace("NUM_STATES 2", "NUM_STATES 3")
        + "TRANSITION 0 2 1.0 hello\n"
        + _TAIL,
        "source-out.fsg": _HEAD + "TRANSITION 2 1 1.0 hello\n" + _TAIL,
        "target-out.fsg": _HEAD + "TRANSITION 0 2 1.0 hello\n" + _TAIL,
        "zero-prob.fsg": _HEAD + "TRANSITION 0 1 0 hello\n" + _TAIL,
        "over-prob.fsg": _HEAD + "TRANSITION 0 1 1.5 hello\n" + _TAIL,
        "word-prob.fsg": _HEAD + "TRANSITION 0 1 high hello\n" + _TAIL,
        "dup-transition.fsg": _HEAD + _MOVE + _MOVE + _TAIL,
        "extra-word.fsg": _HEAD + "TRANSITION 0 1 1.0 hello world\n" + _TAIL,
        "comment-word.fsg": _HEAD + "TRANSITION 0 1 1.0 #hello\n" + _TAIL,
        "unknown-row.fsg": _HEAD + "STATE 0\n" + _MOVE + _TAIL,
        "lowercase.fsg": (_HEAD + _MOVE + _TAIL).lower(),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.fsg")
    (folder / "3.fsg").write_text("坏 行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_fsg_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "commands.fsg")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "commands.fsg")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_fsg_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "commands.fsg")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "FSG .fsg" in usage_text("0.0.0")

    bad = tmp_path / "bad.fsg"
    bad.write_text("坏 行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "FSG里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个FSG" in decision.stderr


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


def test_text_dialog_fsg_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "commands.fsg")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.lean *.v *.thy *.agda *.idr *.dfy *.fst *.dats *.pvs *.bpl *.vpr "
        "*.mlw *.maude *.k *.mch *.vdmsl *.lus *.xta *.pnml *.bum *.buc "
        "*.spthy *.pv *.ec *.spdl *.hlpsl *.vp *.anb *.cv *.p *.dve *.ttcn3 "
        "*.strl *.sdl *.msc *.vdmpp *.lotos *.cafe *.casl *.rsl *.aadl "
        "*.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne "
        "*.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex "
        "*.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll "
        "*.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt "
        "*.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf "
        "*.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["commands.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "commands.FSG")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
