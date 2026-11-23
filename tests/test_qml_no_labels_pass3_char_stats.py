"""“布局自己会说话”新主线 R4 第三遍（I15，ADR-452）。

无需 Qt 的静态契约测试，断言状态与接线、不断言文案：

- I15：字符统计同步 15 张卡片进行中守卫——此前 43 个按钮全无
  进行中守卫，桥接调用全是 GUI 线程同步（文件对话框 + 同步文件
  I/O，信号在调用内同步发出），操作期间无即时反馈、快速双击可
  重复触发导出 / 导入。改：每卡一个标志，按钮禁用 + 行内 20px
  固定占位转圈（ADR-451 I14 同款）；调用经 Qt.callLater 递延一帧，
  调用返回即清标志——成功 / 失败 / 对话框取消三路都在调用返回内
  收口，不另走信号清标志（对话框取消不发信号，信号清会留标志卡死）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"

# 每卡标志 → 该卡参数输入数（ADR-458 I15b：SpinBox / TextField 绑同一标志
# 禁用）。无参数的卡（快照 / 恢复 / 账本 / 回执）为 0；合计 25 个输入。
INPUTS_PER_FLAG = {
    "dailyDetailBusy": 1,
    "dailyDetailDeleteBusy": 2,
    "dailyRangeSummaryBusy": 2,
    "dailyRangeRankingBusy": 4,
    "dailyRangeComparisonBusy": 6,
    "dailyCharHistoryBusy": 3,
    "reportBusy": 2,
    "dailyTrendBusy": 2,
    "dailyRankingBusy": 3,
}
# 每卡标志 → 该卡调桥接的按钮数（含确认对话框按钮）与转圈数。
# 合计 37 个按钮（33 卡内 + 4 确认）与 15 个转圈；两处纯本地指纹开关
# 不调桥接，不进守卫（见 test_fingerprint_toggles_stay_unguarded）。
BUTTONS_PER_FLAG = {
    "snapshotBusy": 2,
    "snapshotImportBusy": 2,
    "snapshotRestoreBusy": 2,
    "dailyDetailBusy": 5,
    "dailyDetailRestoreBusy": 2,
    "dailyDetailDeleteBusy": 2,
    "dailyRangeSummaryBusy": 2,
    "dailyRangeRankingBusy": 2,
    "dailyRangeComparisonBusy": 2,
    "dailyCharHistoryBusy": 2,
    "dailyExportLedgerBusy": 2,
    "dailyImportReceiptsBusy": 2,
    "reportBusy": 2,
    "dailyTrendBusy": 4,
    "dailyRankingBusy": 4,
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_section_root_has_id_and_object_name():
    code = _code(_read(SECTION))
    assert "id: root" in code
    assert 'objectName: "charStatsSyncSection"' in code


def test_all_fifteen_busy_flags_exist_default_false():
    code = _code(_read(SECTION))
    assert len(BUTTONS_PER_FLAG) == 15
    for flag in BUTTONS_PER_FLAG:
        assert f"property bool {flag}: false" in code


def test_every_bridge_button_disabled_while_busy_and_guarded():
    code = _code(_read(SECTION))
    # 37 个调桥接按钮各恰一个禁用绑定、一次置标志、一次 callLater 内清标志；
    # 清标志只在 callLater 内（信号处理器里不碰标志——对话框取消不发信号，
    # 信号清会留标志卡死）。ADR-458 I15b：25 个参数输入各绑本卡标志禁用，
    # enabled 绑定总数 62（37 按钮 + 25 输入）；置标志 / 清标志计数不变。
    assert code.count("Qt.callLater(function() {") == 37
    assert code.count("enabled: !root.") == 37 + sum(INPUTS_PER_FLAG.values())
    assert sum(INPUTS_PER_FLAG.values()) == 25
    for flag, buttons in BUTTONS_PER_FLAG.items():
        assert code.count(f"enabled: !root.{flag}") == buttons + INPUTS_PER_FLAG.get(
            flag, 0
        )
        assert code.count(f"if (root.{flag}) return") == buttons
        assert code.count(f"root.{flag} = true") == buttons
        assert code.count(f"root.{flag} = false") == buttons
        # 转圈：每卡一个，20px 固定占位，running 绑本卡标志、出现才可见。
        assert code.count(f"running: root.{flag}") == 1
        assert f'objectName: "{flag}Indicator"' in code
    assert code.count("BusyIndicator {") == 15
    assert code.count("Layout.preferredWidth: 20") == 15
    assert code.count("visible: running") == 15


def test_confirm_buttons_share_card_flag_and_close_after_call():
    code = _code(_read(SECTION))
    # 四个确认按钮与所属卡共用标志；对话框关闭仍在递延调用之外（先关窗，
    # 操作一帧后执行；关窗不在 callLater 内，不因递延而滞留）。
    assert "enabled: !root.snapshotRestoreBusy" in code
    assert "enabled: !root.dailyDetailBusy" in code
    assert "enabled: !root.dailyDetailRestoreBusy" in code
    assert "enabled: !root.dailyDetailDeleteBusy" in code
    for close in (
        "restoreConfirmDialog.close()",
        "dailyDetailConfirmDialog.close()",
        "dailyDetailRestoreConfirmDialog.close()",
        "dailyDetailDeleteConfirmDialog.close()",
    ):
        assert code.count(close) == 3  # Esc 兜底 + 取消按钮 + 确认按钮各一行


def test_fingerprint_toggles_stay_unguarded():
    code = _code(_read(SECTION))
    # 两处指纹开关只翻本地展示位、不调桥接，不进守卫；enabled 绑定总数 62
    # 已在上一测试中锁死（多一个 enabled 绑定即失败），此处再锁开关本体未动。
    assert (
        "dailyExportLedgerFullFingerprint = !dailyExportLedgerFullFingerprint" in code
    )
    assert (
        "dailyImportReceiptsFullFingerprint = !dailyImportReceiptsFullFingerprint"
        in code
    )
    # 取消按钮只关窗，同样不进守卫。
    assert code.count("onClicked: restoreConfirmDialog.close()") == 1
    assert code.count("onClicked: dailyDetailConfirmDialog.close()") == 1
    assert code.count("onClicked: dailyDetailRestoreConfirmDialog.close()") == 1
    assert code.count("onClicked: dailyDetailDeleteConfirmDialog.close()") == 1


def test_no_signal_handler_clears_busy_flags():
    code = _code(_read(SECTION))
    # 全部清标志都在 callLater 块内：Connections 段里不得出现标志赋值。
    connections = code.split("Connections {", 1)[1]
    for flag in BUTTONS_PER_FLAG:
        assert f"root.{flag} = " not in connections
