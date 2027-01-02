"""CASL .casl 导入（ADR-1075）。

盘点：CafeOBJ .cafe（ADR-1074）
已认，唯同族的 CASL 代数规约
.casl 全路不认。严格对账单元：
spec/arch spec/unit spec Name
[参数] = 声明 end、view Name
: A to B = 映射 end，% 行注
释，形不符整份拒绝，规约抽成
单个纯文本 .txt 进同一缓存与文
本预览队列，只渲染不调
CASL/Hets 工具、不验证；顶层
拖放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；压缩
包内成员不递归。测试数据手写
同形结构（含注释/GBK）。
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


_DOCUMENT = """% 演示自然数
spec Nat =
  sort Nat
  ops 0 : Nat;
      succ : Nat -> Nat
  pred positive : Nat
  forall x : Nat
  . not x = 0 => positive(succ(x))
end
view NatView : Nat to Nat =
  sort Nat |-> Nat,
  op succ |-> succ
end
"""
_EXPECTED = [
    "CASL 规约 Nat",
    "规约 spec Nat =",
    "定义 sort Nat ops 0 : Nat; succ : Nat -> Nat pred positive : Nat "
    "forall x : Nat . not x = 0 => positive(succ(x))",
    "结束 end Nat",
    "视图 view NatView : Nat to Nat =",
    "映射 sort Nat |-> Nat, op succ |-> succ",
    "结束 end NatView",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_specification(tmp_path):
    path = _write_doc(tmp_path / "Nat.casl")
    assert _lines(path) == _EXPECTED


def test_arch_unit_and_params(tmp_path):
    document = (
        "spec List[Elem] =\n"
        "  sort List[Elem]\n"
        "  op nil : List[Elem]\n"
        "end\n"
        "unit spec StackUnit =\n"
        "  sort Stack\n"
        "  op empty : Stack\n"
        "end\n"
        "arch spec App =\n"
        "  units U : StackUnit\n"
        "  result U\n"
        "end\n"
    )
    path = _write_doc(tmp_path / "App.casl", document)
    lines = _lines(path)
    assert lines[0] == "CASL 规约 App"
    assert "规约 spec List[Elem] =" in lines
    assert "单元规约 unit spec StackUnit =" in lines
    assert "架构规约 arch spec App =" in lines
    assert lines[-1] == "结束 end App"


def test_gbk_casl(tmp_path):
    document = _DOCUMENT.replace("% 演示自然数", "% 演示自然数（全部）")
    path = tmp_path / "Nat.casl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "CASL 规约 Nat"
    assert lines[-1] == "结束 end NatView"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.casl": "",
        "plain.casl": "这不是规约\n",
        "view-only.casl": "view V : A to B =\n  sort A |-> B\nend\n",
        "dup-name.casl": _DOCUMENT + _DOCUMENT,
        "unclosed.casl": _DOCUMENT.rsplit("end", 1)[0],
        "empty-body.casl": "spec M =\nend\n",
        "no-decl.casl": "spec M =\n  hello world\nend\n",
        "nested.casl": "spec M =\n  sort S\n  spec N =\n    sort T\n  end\nend\n",
        "view-no-to.casl": _DOCUMENT.replace(
            "view NatView : Nat to Nat =", "view NatView ="
        ),
        "view-no-map.casl": _DOCUMENT.replace("|->", "->"),
        "keyword-name.casl": "spec sort =\n  sort S\nend\n",
        "trailing.casl": _DOCUMENT + "garbage\n",
        "unbalanced.casl": _DOCUMENT.replace(
            "positive(succ(x))", "positive(succ(x)))", 1
        ),
        "stray-end.casl": _DOCUMENT + "end\n",
        "bad-header.casl": "spec =\n  sort S\nend\n",
        "no-equals.casl": "spec M\n  sort S\nend\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.casl")
    (folder / "3.casl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_casl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Nat.casl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Nat.casl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_casl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Nat.casl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "CASL .casl" in usage_text("0.0.0")

    bad = tmp_path / "bad.casl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "CASL里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个CASL" in decision.stderr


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


def test_text_dialog_casl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Nat.casl")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Nat.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Nat.CASL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
