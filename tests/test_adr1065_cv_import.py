"""CryptoVerif .cv 导入（ADR-1065）。

盘点：形式化族已认至 Alice & Bob .anb
（ADR-1064），唯 CryptoVerif 计算模型
协议证明脚本 .cv 全路不认。格式是
type/const/fun/reduc/equation/channel/
query/event/let/process 等声明以句点
结尾、(* *) 注释。改：严格对账声明头、
须有具名声明与查询或过程、过程至多一
个且在末尾、未知声明整份拒绝，声明/
查询/过程抽成单个纯文本 .txt 进同一缓
存与文本预览队列，只渲染不调
CryptoVerif、不证明；顶层拖放/粘贴/
命令行/转发、文本对话框、文件夹内成
员都认；压缩包内成员不递归。测试数据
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


_DOCUMENT = """(* 演示协议 (* 嵌套注释 *) *)
type key [fixed].
type seed [large].
const c: channel.
fun senc(bitstring, key): bitstring.
reduc forall m: bitstring, k: key; sdec(senc(m, k), k) = m.
event accept(bitstring).
query secret seed.
let client(k: key) =
  new na: seed;
  out(c, senc(na, k)).
process client(skey)
"""
# process needs terminating dot in real file; appended below
_DOCUMENT = _DOCUMENT.rstrip() + ".\n"
_EXPECTED = [
    "CryptoVerif 模型 Demo",
    "类型 type key [fixed].",
    "类型 type seed [large].",
    "常量 const c: channel.",
    "函数 fun senc(bitstring, key): bitstring.",
    "归约 reduc forall m: bitstring, k: key; sdec(senc(m, k), k) = m.",
    "事件 event accept(bitstring).",
    "查询 query secret seed.",
    "定义 let client(k: key) = new na: seed; out(c, senc(na, k)).",
    "过程 process client(skey).",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_model(tmp_path):
    path = _write_doc(tmp_path / "Demo.cv")
    assert _lines(path) == _EXPECTED


def test_query_only_no_process(tmp_path):
    document = "type key [fixed].\nquery secret key.\n"
    path = _write_doc(tmp_path / "Q.cv", document)
    lines = _lines(path)
    assert lines[0] == "CryptoVerif 模型 Q"
    assert lines[-1] == "查询 query secret key."


def test_gbk_cv(tmp_path):
    document = _DOCUMENT.replace("client(skey)", "client(skey) (* 全部 *)")
    path = tmp_path / "Demo.cv"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CryptoVerif 模型 Demo"
    assert lines[-1] == "过程 process client(skey)."


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.cv": "",
        "plain.cv": "这不是模型\n",
        "unknown.cv": _DOCUMENT + "widget foo.\n",
        "no-query-process.cv": "type key [fixed].\nfun f(key): bitstring.\n",
        "no-named.cv": "query secret x.\n",
        "two-process.cv": _DOCUMENT + "process client(skey).\n",
        "process-not-last.cv": _DOCUMENT + "query secret seed.\n",
        "unterminated.cv": _DOCUMENT.rstrip()[:-1] + "\n",
        "unclosed-comment.cv": "(* 未闭合\n" + _DOCUMENT,
        "stray-comment-end.cv": _DOCUMENT + "*)\n",
        "include.cv": "include other.\n" + _DOCUMENT,
        "unbalanced.cv": _DOCUMENT.replace("senc(na, k)", "senc(na, k"),
        "empty-decl.cv": _DOCUMENT.replace("type key [fixed].", "type."),
        "trailing.cv": _DOCUMENT + "garbage\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.cv")
    (folder / "3.cv").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_cv_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Demo.cv")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Demo.cv")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_cv_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Demo.cv")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CryptoVerif .cv" in usage_text("0.0.0")

    bad = tmp_path / "bad.cv"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CryptoVerif 里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CryptoVerif" in decision.stderr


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


def test_text_dialog_cv_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Demo.cv")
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
    path = _write_doc(tmp_path / "Demo.CV")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
