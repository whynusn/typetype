"""AADL .aadl 导入（ADR-1077）。

盘点：RAISE .rsl（ADR-1076）
已认，唯同族的 SAE AADL 架构
描述 .aadl 全路不认。严格对账
单元：package Name public/
private 节内 with/renames/附
注库与组件声明（类别可带
implementation/extends），或
property set Name is …
applies to … end Name;，--
行注释、双引号字符串，形不符
整份拒绝，架构抽成单个纯文本
.txt 进同一缓存与文本预览队
列，只渲染不调 AADL 工具、不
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


_DOCUMENT = """-- 温度传感器
package Sensors
public
  with Base_Types;
  system sensor
    features
      temp: out data port Base_Types::Float;
    properties
      Period => 100 ms;
  end sensor;
  system implementation sensor.impl
    subcomponents
      probe: device probe.impl;
      ctrl: process ctrl.impl;
    connections
      c1: port probe.temp -> ctrl.temp_in;
  end sensor.impl;
  device probe
    features
      temp: out data port Base_Types::Float;
  end probe;
  device implementation probe.impl
    properties
      Source_Text => "probe.c";
  end probe.impl;
private
  process ctrl
    features
      temp_in: in data port Base_Types::Float;
  end ctrl;
end Sensors;
"""
_EXPECTED = [
    "AADL 架构 Sensors",
    "包 package Sensors",
    "公开 public",
    "引用 with Base_Types;",
    "系统 system sensor",
    "定义 features temp: out data port Base_Types::Float; properties Period => 100 ms;",
    "结束 end sensor;",
    "系统实现 system implementation sensor.impl",
    "定义 subcomponents probe: device probe.impl; "
    "ctrl: process ctrl.impl; connections "
    "c1: port probe.temp -> ctrl.temp_in;",
    "结束 end sensor.impl;",
    "设备 device probe",
    "定义 features temp: out data port Base_Types::Float;",
    "结束 end probe;",
    "设备实现 device implementation probe.impl",
    '定义 properties Source_Text => "probe.c";',
    "结束 end probe.impl;",
    "私有 private",
    "进程 process ctrl",
    "定义 features temp_in: in data port Base_Types::Float;",
    "结束 end ctrl;",
    "结束 end Sensors;",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_architecture(tmp_path):
    path = _write_doc(tmp_path / "Sensors.aadl")
    assert _lines(path) == _EXPECTED


def test_property_set_and_categories(tmp_path):
    document = (
        "property set Timing is\n"
        "  Deadline: aadlinteger applies to (thread, system);\n"
        "  Jitter: aadlinteger applies to (thread);\n"
        "end Timing;\n"
        "package Demo::Pkg\n"
        "public\n"
        "  annex EMV2 {** error types {Failure}; **};\n"
        "  data Packet\n"
        "    properties\n"
        "      Data_Size => 64 Bytes;\n"
        "  end Packet;\n"
        "  feature group IO\n"
        "    features\n"
        "      input: in data port Packet;\n"
        "  end IO;\n"
        "  thread worker extends base_worker\n"
        "    features\n"
        "      io: feature group IO;\n"
        "  end worker;\n"
        "  virtual processor vp\n"
        "  end vp;\n"
        "end Demo::Pkg;\n"
    )
    path = _write_doc(tmp_path / "Demo.aadl", document)
    lines = _lines(path)
    assert lines[0] == "AADL 架构 Demo"
    assert "属性集 property set Timing is" in lines
    assert "包 package Demo::Pkg" in lines
    assert "附注 annex EMV2 {** error types {Failure}; **};" in lines
    assert "数据 data Packet" in lines
    assert "特性组 feature group IO" in lines
    assert "线程 thread worker extends base_worker" in lines
    assert "虚拟处理器 virtual processor vp" in lines
    assert lines[-1] == "结束 end Demo::Pkg;"


def test_gbk_aadl(tmp_path):
    document = _DOCUMENT.replace("-- 温度传感器", "-- 温度传感器（全部）")
    path = tmp_path / "Sensors.aadl"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "AADL 架构 Sensors"
    assert lines[-1] == "结束 end Sensors;"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.aadl": "",
        "plain.aadl": "这不是架构\n",
        "no-component.aadl": "package P\npublic\n  with Q;\nend P;\n",
        "no-section.aadl": "package P\n  system s\n  end s;\nend P;\n",
        "dup-component.aadl": _DOCUMENT.replace(
            "  device probe\n", "  system sensor\n  end sensor;\n  device probe\n"
        ),
        "dup-package.aadl": _DOCUMENT + _DOCUMENT,
        "end-mismatch.aadl": _DOCUMENT.replace("end Sensors;", "end Other;"),
        "comp-end-mismatch.aadl": _DOCUMENT.replace(
            "  end sensor;\n", "  end other;\n", 1
        ),
        "unclosed.aadl": _DOCUMENT.replace("end Sensors;\n", ""),
        "body-garbage.aadl": _DOCUMENT.replace(
            "    features\n      temp: out data port Base_Types::Float;\n"
            "    properties\n      Period => 100 ms;\n",
            "    hello world;\n",
            1,
        ),
        "keyword-name.aadl": "package P\npublic\n  system features\n  end features;\nend P;\n",
        "section-order.aadl": (
            "package P\nprivate\n  system s\n  end s;\n"
            "public\n  system t\n  end t;\nend P;\n"
        ),
        "section-dup.aadl": (
            "package P\npublic\n  system s\n  end s;\n"
            "public\n  system t\n  end t;\nend P;\n"
        ),
        "unknown-in-section.aadl": (
            "package P\npublic\n  hello world;\n  system s\n  end s;\nend P;\n"
        ),
        "nested-package.aadl": (
            "package P\npublic\n  package Q\n  public\n"
            "    system s\n    end s;\n  end Q;\nend P;\n"
        ),
        "property-no-applies.aadl": ("property set T is\n  X: aadlinteger;\nend T;\n"),
        "with-bad.aadl": _DOCUMENT.replace("with Base_Types;", "with ;"),
        "unclosed-string.aadl": _DOCUMENT.replace('"probe.c"', '"probe.c'),
        "trailing.aadl": _DOCUMENT + "garbage\n",
        "unbalanced.aadl": _DOCUMENT.replace("100 ms;", "100 ms);", 1),
        "stray-end.aadl": _DOCUMENT + "end P;\n",
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.aadl")
    (folder / "3.aadl").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_aadl_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Sensors.aadl")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Sensors.aadl")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_aadl_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Sensors.aadl")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "AADL .aadl" in usage_text("0.0.0")

    bad = tmp_path / "bad.aadl"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "AADL里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个AADL" in decision.stderr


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


def test_text_dialog_aadl_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Sensors.aadl")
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
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Sensors.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Sensors.AADL")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
