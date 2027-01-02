"""历史记录子系统组件化接口测试（Phase 4-part10）。

无需 Qt 的静态接口交叉检查：TypingHistoryHandler 组件声明的信号与
handleRecord 判定，必须与 TypingPage.qml 的实例接线与
onHistoryRecordUpdated 转发一一对应；组件不得直引 appBridge /
upperPane / lowerPane / typingPage / historyArea（接口契约：判定输入
由调用方传入，动作由信号接线执行，见 ADR-072 至 080 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingHistoryHandler.qml"
SIGNAL_CONNECTIONS = TYPING_DIR / "TypingSignalConnections.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingHistoryHandler.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingHistoryHandler 254\.0 TypingHistoryHandler\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_declares_signals_function_and_record_decision():
    source = _read(COMPONENT)
    assert "property int maxRows: 200" in source
    assert "signal insertRecordRequested(var record)" in source
    assert "signal trimRecordsRequested(int maxRows)" in source
    assert "function handleRecord(newRecord)" in source
    # 归一化必须在插入之前：缺失 segmentNo 先补 ""，再发插入信号
    assert "if (newRecord.segmentNo === undefined)" in source
    assert 'newRecord.segmentNo = "";' in source
    assert source.index('newRecord.segmentNo = "";') < source.index(
        "root.insertRecordRequested(newRecord);"
    )
    # 插入在前、截断在后，与原内联 insertRow + while 顺序一致
    assert "root.insertRecordRequested(newRecord);" in source
    assert "root.trimRecordsRequested(root.maxRows);" in source
    assert source.index("root.insertRecordRequested(newRecord);") < source.index(
        "root.trimRecordsRequested(root.maxRows);"
    )
    # 判定组件不碰业务对象：只发信号，动作由调用方执行
    code = "\n".join(_code_lines(source))
    for forbidden in (
        "appBridge",
        "upperPane",
        "lowerPane",
        "typingPage",
        "historyArea",
        "tableModel",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_wires_signals_and_forwards_record():
    page = _read(PAGE)
    assert "TypingHistoryHandler {" in page
    assert "id: typingHistoryHandler" in page
    block = re.search(r"TypingHistoryHandler \{(.*?)\n    \}", page, re.DOTALL)
    assert block, "page has no TypingHistoryHandler instance"
    body = block.group(1)
    # 两路信号接线与原内联动作逐一对应
    assert "onInsertRecordRequested:" in body
    assert "historyArea.tableModel.insertRow(0, record);" in body
    assert "onTrimRecordsRequested:" in body
    assert "historyArea.tableModel.rows.length > maxRows" in body
    assert (
        "historyArea.tableModel.removeRow(historyArea.tableModel.rows.length - 1);"
        in body
    )
    # onHistoryRecordUpdated 只做转发，不再直写归一化与截断：桥接
    # 处理函数在 TypingSignalConnections 内（Phase 4-part40），页面
    # 只剩一行信号接线。
    signal_component = _read(SIGNAL_CONNECTIONS)
    assert "function onHistoryRecordUpdated(newRecord)" in signal_component
    assert "root.historyRecordUpdated(newRecord);" in signal_component
    assert "function onHistoryRecordUpdated" not in page
    wiring = re.search(r"onHistoryRecordUpdated: (.*)", page)
    assert wiring, "page has no onHistoryRecordUpdated wiring"
    assert "typingHistoryHandler.handleRecord(newRecord)" in wiring.group(1)
    assert "segmentNo" not in wiring.group(1)
    assert "insertRow" not in wiring.group(1)
    assert "removeRow" not in wiring.group(1)
    # 页面不再持有历史上限常量（已迁入组件）
    assert "historyMaxRows" not in page
