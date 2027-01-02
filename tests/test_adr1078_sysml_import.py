"""SysML .sysml 导入（ADR-1078）。

盘点：AADL .aadl（ADR-1077）
已认，唯同族的 OMG SysML v2
文本记法 .sysml 全路不认。严
格对账单元：package Name
{ … } 内 part/attribute/
item/port/action/state/
requirement 等 def 定义与
usage 用法、import/alias/
doc/comment，可见性与
abstract/variation/in/out/
ref 前缀，// 与 /* */ 注释
（doc/comment 正文保留）、双
引号字符串，形不符整份拒绝，
模型抽成单个纯文本 .txt 进同
一缓存与文本预览队列，只渲染
不调 SysML 工具、不验证；顶
层拖放/粘贴/命令行/转发、文
本对话框、文件夹内成员都认；
压缩包内成员不递归。测试数据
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


_DOCUMENT = """// 温度传感器模型
package Sensors {
    doc /* 传感器包说明 */
    private import ScalarValues::*;
    attribute def Temperature :> Real;
    part def Sensor {
        attribute reading : Temperature;
        port output : SensorPort;
    }
    port def SensorPort {
        out attribute value : Temperature;
    }
    part sensor : Sensor {
        attribute label : String = "温度";
    }
    requirement def Accuracy {
        subject sensor : Sensor;
        attribute tolerance : Temperature;
    }
}
"""
_EXPECTED = [
    "SysML 模型 Sensors",
    "包 package Sensors {",
    '  文档 doc "传感器包说明"',
    "  导入 private import ScalarValues::*;",
    "  属性定义 attribute def Temperature :> Real;",
    "  部件定义 part def Sensor {",
    "    属性 attribute reading : Temperature;",
    "    端口 port output : SensorPort;",
    "  结束 }",
    "  端口定义 port def SensorPort {",
    "    属性 out attribute value : Temperature;",
    "  结束 }",
    "  部件 part sensor : Sensor {",
    '    属性 attribute label : String = "温度";',
    "  结束 }",
    "  需求定义 requirement def Accuracy {",
    "    主体 subject sensor : Sensor;",
    "    属性 attribute tolerance : Temperature;",
    "  结束 }",
    "结束 }",
]


def _write_doc(path, document=_DOCUMENT):
    path.write_text(document, encoding="utf-8")
    return path


def test_demo_model(tmp_path):
    path = _write_doc(tmp_path / "Sensors.sysml")
    assert _lines(path) == _EXPECTED


def test_kinds_enum_alias_and_comment(tmp_path):
    document = (
        "package Demo {\n"
        "    comment about Demo /* 演示注释 */\n"
        "    alias Temp for ScalarValues::Real;\n"
        "    enum def Color {\n"
        "        red;\n"
        "        green;\n"
        "    }\n"
        "    abstract part def Vehicle;\n"
        "    action def Drive {\n"
        "        in item key;\n"
        "        perform start;\n"
        "    }\n"
        "    state def Modes {\n"
        "        state idle;\n"
        "        transition first idle then running;\n"
        "        state running;\n"
        "    }\n"
        "    view def Overview;\n"
        "    view overview : Overview {\n"
        "        expose Demo::Vehicle;\n"
        "    }\n"
        "}\n"
    )
    path = _write_doc(tmp_path / "Demo.sysml", document)
    lines = _lines(path)
    assert lines[0] == "SysML 模型 Demo"
    assert '  注释 comment about Demo "演示注释"' in lines
    assert "  别名 alias Temp for ScalarValues::Real;" in lines
    assert "  枚举定义 enum def Color {" in lines
    assert "    枚举值 red;" in lines
    assert "  部件定义 abstract part def Vehicle;" in lines
    assert "    条目 in item key;" in lines
    assert "    迁移 transition first idle then running;" in lines
    assert "    暴露 expose Demo::Vehicle;" in lines
    assert lines[-1] == "结束 }"


def test_gbk_sysml(tmp_path):
    document = _DOCUMENT.replace("// 温度传感器模型", "// 温度传感器模型（全部）")
    path = tmp_path / "Sensors.sysml"
    path.write_bytes(document.encode("gbk"))
    lines = _lines(path)
    assert lines[0] == "SysML 模型 Sensors"
    assert lines[-1] == "结束 }"


def test_bad_shape_rejected(tmp_path):
    cases = {
        "empty.sysml": "",
        "plain.sysml": "这不是模型\n",
        "no-package.sysml": "part def Sensor;\n",
        "empty-package.sysml": "package P {}\n",
        "dup-member.sysml": _DOCUMENT.replace(
            "    part sensor : Sensor {",
            "    part def Sensor;\n    part sensor : Sensor {",
        ),
        "dup-package.sysml": _DOCUMENT + _DOCUMENT,
        "unclosed.sysml": _DOCUMENT.rsplit("}\n", 1)[0],
        "unknown-member.sysml": _DOCUMENT.replace(
            "    attribute def Temperature :> Real;",
            "    hello world;",
        ),
        "keyword-name.sysml": "package P {\n    part def state;\n}\n",
        "def-no-name.sysml": "package P {\n    part def;\n}\n",
        "package-no-name.sysml": "package {\n    part def S;\n}\n",
        "import-bad.sysml": "package P {\n    import ;\n    part def S;\n}\n",
        "alias-bad.sysml": "package P {\n    alias T Real;\n    part def S;\n}\n",
        "doc-no-text.sysml": "package P {\n    doc\n    part def S;\n}\n",
        "unclosed-string.sysml": _DOCUMENT.replace('"温度"', '"温度'),
        "unclosed-comment.sysml": _DOCUMENT + "/* 未闭合\n",
        "trailing.sysml": _DOCUMENT + "garbage\n",
        "unbalanced.sysml": _DOCUMENT.replace(
            "attribute label : String = ",
            "attribute label : String = (",
        ),
        "stray-brace.sysml": _DOCUMENT + "}\n",
        "enum-dup.sysml": (
            "package P {\n    enum def C {\n        red;\n        red;\n    }\n}\n"
        ),
    }
    for name, document in cases.items():
        path = _write_doc(tmp_path / name, document)
        assert classify_import_urls([path.as_uri()]) == [], name


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    doc_path = _write_doc(folder / "2.sysml")
    (folder / "3.sysml").write_text("坏行\n", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), doc_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_sysml_inside_archive_not_recursive(tmp_path):
    inner = _write_doc(tmp_path / "Sensors.sysml")
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "Sensors.sysml")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_sysml_accepted_bad_and_cap(tmp_path):
    path = _write_doc(tmp_path / "Sensors.sysml")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "SysML .sysml" in usage_text("0.0.0")

    bad = tmp_path / "bad.sysml"
    bad.write_text("坏行\n", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "SysML里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个SysML" in decision.stderr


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


def test_text_dialog_sysml_expands_and_filter_lists_it(tmp_path):
    path = _write_doc(tmp_path / "Sensors.sysml")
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
        "*.sysml *.g4 *.abnf *.ebnf *.bnf *.peg *.lark *.pest *.ne *.pegjs *.peggy *.ohm *.langium *.xtext *.tx *.jj *.cup *.flex *.jflex *.y *.ypp *.l *.lex *.re *.rl *.rh *.gperf *.mly *.mll *.jison *.atg *.sablecc *.lalrpop *.cf *.sdf3 *.rsc *.x *.jjt *.grammar *.lemon *.gram *.slif *.pgx *.treetop *.citrus *.jsgf *.fsg *.arpa *.mlf *.ctm *.stm *.rttm *.uem *.trn *.textgrid *.eaf *.exb *.cha *.trs *.anvil *.lab *.phn *.wrd *.flextext *.lift *.sfm *.conllu *.ann *.naf *.folia *.gate *.tcf *.conll *.mrg *.conllx *.conll09 *.iob *.iob2 *.bioes *.bilou *.conllup *.conll03 *.conll12 *.penman *.sdp *.bio *.bmes *.conll02 *.m2 *.a1 *.a2 *.pubtator *.fasta *.fastq *.sam *.gff3 *.bed *.gtf *.gb *.gbk *.embl *.gfa *.pdb *.xyz *.mol *.sdf *.mol2 *.cif *.gro *.psf *.prmtop *.parm7 *.top *.itp *.inpcrd *.rst7 *.lammpstrj *.dump *.poscar *.contcar *.xsf *.cell *.param *.fdf *.txt.gz"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["Sensors.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_and_uppercase(tmp_path):
    path = _write_doc(tmp_path / "Sensors.SYSML")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
    assert _lines(path) == _EXPECTED
