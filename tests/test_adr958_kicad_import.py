"""KiCad 设计文件导入（ADR-958）。

盘点：.kicad_sch/.kicad_pcb/
.kicad_sym/.kicad_mod 是 KiCad
电子设计文件，全路不认——标题
栏、文字标签与元件说明只能在
KiCad 里逐个复制。改：S 表达
式解析抽取（标题栏题名与注释
先行，文字/标签/元件值与说明/
符号名/封装说明与用户文字按文
档序、同文去重；库定义/位号/
封装路径/坐标几何不进），抽单
个纯文本 .txt 进同一缓存与文本
预览队列，顶层拖放/粘贴/命令
行/转发、文本对话框、文件夹内
成员都认；只有标题栏不认，压
缩包内成员不递归。测试数据手
写 KiCad 文件（与真实文件同
形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_SCH = """(kicad_sch (version 20230121) (generator eeschema)
  (uuid "11111111-2222-3333-4444-555555555555") (paper "A4")
  (title_block (title "电源板原理图") (company "示例公司") (rev "1")
    (comment 1 "输入 12V 转 5V") (comment 2 "输入 12V 转 5V"))
  (lib_symbols
    (symbol "Device:R" (property "Value" "R" (at 0 0 0))
      (property "Description" "库定义说明不进" (at 0 0 0))))
  (symbol (lib_id "Device:R") (at 100 50 0) (uuid "aaaa")
    (property "Reference" "R1" (at 100 48 0))
    (property "Value" "10k" (at 100 52 0))
    (property "Footprint" "Resistor_SMD:R_0603" (at 0 0 0))
    (property "Datasheet" "https://example.invalid/r.pdf" (at 0 0 0))
    (property "Description" "上拉电阻" (at 0 0 0)))
  (text "注意：先断电再焊接\\n第二行说明" (at 80 40 0) (effects (font (size 1.27 1.27))))
  (label "SDA" (at 90 50 0))
  (global_label "VCC_5V" (shape input) (at 60 50 180))
  (global_label "VCC_5V" (shape output) (at 140 50 0))
  (hierarchical_label "UART_TX" (shape output) (at 150 60 0))
  (sheet (at 160 40) (size 40 30)
    (property "Sheet name" "子电路" (at 160 39 0))
    (property "Sheet file" "sub.kicad_sch" (at 160 71 0)))
)
"""
_SCH_LINES = [
    "电源板原理图",
    "输入 12V 转 5V",
    "10k",
    "上拉电阻",
    "注意：先断电再焊接",
    "第二行说明",
    "SDA",
    "VCC_5V",
    "UART_TX",
    "子电路",
]

_PCB = """(kicad_pcb (version 20221018) (generator pcbnew)
  (general (thickness 1.6)) (page "A4")
  (title_block (title "电源板 PCB") (comment 1 "四层板"))
  (footprint "Resistor_SMD:R_0603" (layer "F.Cu") (at 100 50)
    (property "Reference" "R1") (property "Value" "10k")
    (fp_text reference "R1" (at 0 -1) (layer "F.SilkS"))
    (fp_text value "10k" (at 0 1) (layer "F.Fab"))
    (fp_text user "REV A" (at 0 2) (layer "F.SilkS")))
  (gr_text "丝印说明文字" (at 90 60) (layer "F.SilkS"))
)
"""

_SYM = """(kicad_symbol_lib (version 20211014) (generator kicad_symbol_editor)
  (symbol "LM7805" (pin_names (offset 1.016))
    (property "Reference" "U" (at 0 0 0))
    (property "Value" "LM7805" (at 0 0 0))
    (property "Footprint" "Package_TO_SOT_SMD:TO-220" (at 0 0 0))
    (property "Description" "三端稳压器" (at 0 0 0))
    (symbol "LM7805_0_1" (rectangle (start -7.62 7.62) (end 7.62 -7.62))))
)
"""

_MOD = """(footprint "R_0603_1608Metric" (version 20221018) (generator pcbnew)
  (layer "F.Cu") (descr "贴片电阻封装 0603") (tags "resistor smd")
  (fp_text reference "REF**" (at 0 -1.43) (layer "F.SilkS"))
  (fp_text value "R_0603_1608Metric" (at 0 1.43) (layer "F.Fab"))
  (fp_text user "手工焊接版" (at 0 2.5) (layer "F.SilkS"))
  (pad "1" smd roundrect (at -0.825 0) (size 0.8 0.95) (layers "F.Cu"))
)
"""


def _write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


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


def test_schematic_title_text_labels_and_values(tmp_path):
    path = _write(tmp_path / "a.kicad_sch", _SCH)
    assert _lines(path) == _SCH_LINES


def test_pcb_title_user_text_and_gr_text(tmp_path):
    path = _write(tmp_path / "a.kicad_pcb", _PCB)
    assert _lines(path) == ["电源板 PCB", "四层板", "10k", "REV A", "丝印说明文字"]


def test_symbol_lib_name_and_description(tmp_path):
    path = _write(tmp_path / "a.kicad_sym", _SYM)
    assert _lines(path) == ["LM7805", "三端稳压器"]


def test_footprint_name_descr_and_user_text(tmp_path):
    path = _write(tmp_path / "a.kicad_mod", _MOD)
    assert _lines(path) == ["R_0603_1608Metric", "贴片电阻封装 0603", "手工焊接版"]


def test_legacy_module_root_and_uppercase_suffix(tmp_path):
    path = _write(tmp_path / "A.KICAD_MOD", _MOD.replace('(footprint "', '(module "'))
    assert _lines(path) == ["R_0603_1608Metric", "贴片电阻封装 0603", "手工焊接版"]


def test_garbage_wrong_root_and_unbalanced_rejected(tmp_path):
    bad = _write(tmp_path / "bad.kicad_sch", "不是设计文件")
    assert classify_import_urls([bad.as_uri()]) == []
    wrong = _write(tmp_path / "wrong.kicad_sch", _PCB)
    assert classify_import_urls([wrong.as_uri()]) == []
    unbalanced = _write(tmp_path / "open.kicad_sch", '(kicad_sch (text "正文")')
    assert classify_import_urls([unbalanced.as_uri()]) == []
    trailing = _write(tmp_path / "tail.kicad_sch", _SCH + "(extra)")
    assert classify_import_urls([trailing.as_uri()]) == []


def test_title_only_and_geometry_only_rejected(tmp_path):
    title_only = _write(
        tmp_path / "title.kicad_sch",
        '(kicad_sch (title_block (title "只有题名") (comment 1 "注释")))',
    )
    assert classify_import_urls([title_only.as_uri()]) == []
    geometry = _write(
        tmp_path / "geo.kicad_pcb",
        '(kicad_pcb (segment (start 0 0) (end 10 0) (layer "F.Cu")))',
    )
    assert classify_import_urls([geometry.as_uri()]) == []


def test_escaped_quotes_and_backslash(tmp_path):
    path = _write(
        tmp_path / "a.kicad_sch",
        '(kicad_sch (text "他说 \\"注意\\" 路径 C:\\\\temp" (at 0 0 0)))',
    )
    assert _lines(path) == ['他说 "注意" 路径 C:\\temp']


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    sch_path = _write(folder / "2.kicad_sch", _SCH)
    (folder / "3.kicad_sch").write_text("不是设计文件", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), sch_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_kicad_inside_archive_not_recursive(tmp_path):
    inner = _write(tmp_path / "a.kicad_sch", _SCH)
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(inner, "a.kicad_sch")
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    texts = "".join(f'(text "段{i}" (at 0 0 0))' for i in range(120_000))
    path = _write(tmp_path / "big.kicad_sch", f"(kicad_sch {texts})")
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "段0"
    assert lines[-1] == "段99999"


def test_cli_kicad_accepted_bad_and_cap(tmp_path):
    path = _write(tmp_path / "a.kicad_sch", _SCH)
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "KiCad 设计文件 .kicad_sch" in usage_text("0.0.0")

    bad = _write(tmp_path / "bad.kicad_sch", "不是设计文件")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "KiCad 设计文件里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个KiCad 设计文件" in decision.stderr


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


def test_text_dialog_kicad_expands_and_filter_lists_it(tmp_path):
    path = _write(tmp_path / "a.kicad_sch", _SCH)
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert (
        "*.kra *.krz *.kicad_sch *.kicad_pcb *.kicad_sym *.kicad_mod"
        in (_FakeFileDialog.filters[0])
    )
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_kicad(tmp_path):
    path = _write(tmp_path / "a.kicad_pcb", _PCB)
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()
