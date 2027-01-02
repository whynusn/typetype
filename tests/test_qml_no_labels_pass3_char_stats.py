"""“布局自己会说话”新主线 R4 第三遍（I15，ADR-452）+ I15a（ADR-459）。

无需 Qt 的静态契约测试，断言状态与接线、不断言文案：

- I15：字符统计同步 15 张卡片进行中守卫——此前 43 个按钮全无
  进行中守卫，桥接调用全是 GUI 线程同步（文件对话框 + 同步文件
  I/O，信号在调用内同步发出），操作期间无即时反馈、快速双击可
  重复触发导出 / 导入。改：每卡一个标志，按钮禁用 + 行内 20px
  固定占位转圈（ADR-451 I14 同款）；调用经 Qt.callLater 递延一帧。
- I15a（ADR-459）：入口走 worker 后信号不再在调用内同步发出，
  标志改由结果信号清——成功 / 失败信号处理器首行即清本卡标志。
  对话框槽返回是否派发（取消 / 未选 / 无桥接不发信号）：callLater
  内见 dispatched 为假才立即清标志；直通槽恒派发，callLater 内只
  在无桥接时清标志（否则无信号可清，标志卡死）。ADR-461：失败信号
  按卡拆分（ExportFailed / ImportFailed / RestoreFailed），各处理
  器只清本卡标志——此前共用 charStatsSyncFailed 时其一失败会提前
  清掉另一在飞卡的标志。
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
# ADR-459：每卡标志 → 该卡对话框按钮数（callLater 内取 dispatched，
# 未派发才立即清标志）。合计 20 个。ADR-845：导入卡合并按钮改
# 混合形（已预览直达/未预览对话框），仍计对话框形 1 个。
DIALOG_BUTTONS_PER_FLAG = {
    "snapshotBusy": 2,
    "snapshotImportBusy": 2,
    "snapshotRestoreBusy": 1,
    "dailyDetailBusy": 3,
    "dailyDetailRestoreBusy": 1,
    "dailyDetailDeleteBusy": 0,
    "dailyRangeSummaryBusy": 1,
    "dailyRangeRankingBusy": 1,
    "dailyRangeComparisonBusy": 1,
    "dailyCharHistoryBusy": 1,
    "dailyExportLedgerBusy": 1,
    "dailyImportReceiptsBusy": 1,
    "reportBusy": 1,
    "dailyTrendBusy": 2,
    "dailyRankingBusy": 2,
}
# ADR-459：每卡标志 → 该卡直通按钮数（callLater 内只在无桥接时清
# 标志）。合计 17 个；对话框 + 直通 = 该卡按钮数。
DIRECT_BUTTONS_PER_FLAG = {
    "snapshotBusy": 0,
    "snapshotImportBusy": 0,
    "snapshotRestoreBusy": 1,
    "dailyDetailBusy": 2,
    "dailyDetailRestoreBusy": 1,
    "dailyDetailDeleteBusy": 2,
    "dailyRangeSummaryBusy": 1,
    "dailyRangeRankingBusy": 1,
    "dailyRangeComparisonBusy": 1,
    "dailyCharHistoryBusy": 1,
    "dailyExportLedgerBusy": 1,
    "dailyImportReceiptsBusy": 1,
    "reportBusy": 1,
    "dailyTrendBusy": 2,
    "dailyRankingBusy": 2,
}
# ADR-459：每卡标志 → 结果处理器里清它的次数。ADR-461：失败信号
# 按卡拆分后每卡仍各多一次（各走本卡专用失败信号），次数不变。
HANDLER_CLEARS_PER_FLAG = {
    "snapshotBusy": 2,  # Exported + ExportFailed
    "snapshotImportBusy": 3,  # Imported + ImportFailed + BatchImported（ADR-860）
    "snapshotRestoreBusy": 3,  # RestorePreviewed + Restored + RestoreFailed
    "dailyDetailBusy": 8,
    "dailyDetailRestoreBusy": 3,
    "dailyDetailDeleteBusy": 3,
    "dailyRangeSummaryBusy": 4,
    "dailyRangeRankingBusy": 4,
    "dailyRangeComparisonBusy": 4,
    "dailyCharHistoryBusy": 4,
    "dailyExportLedgerBusy": 4,
    "dailyImportReceiptsBusy": 4,
    "reportBusy": 4,
    "dailyTrendBusy": 4,
    "dailyRankingBusy": 4,
}
# ADR-459：结果处理器 → 该处理器首行清的标志。ADR-461：失败信号
# 按卡拆分，每卡失败处理器只清本卡标志（此前共用
# onCharStatsSyncFailed 一次清三卡）。
HANDLER_FLAGS = {
    "onCharStatsSyncExported": ["snapshotBusy"],
    "onCharStatsSyncImported": ["snapshotImportBusy"],
    "onCharStatsSyncExportFailed": ["snapshotBusy"],
    "onCharStatsSyncImportFailed": ["snapshotImportBusy"],
    "onCharStatsSyncRestoreFailed": ["snapshotRestoreBusy"],
    "onCharStatsSyncRestorePreviewed": ["snapshotRestoreBusy"],
    "onCharStatsSyncRestored": ["snapshotRestoreBusy"],
    "onCharStatsReportLoaded": ["reportBusy"],
    "onCharStatsReportFailed": ["reportBusy"],
    "onCharStatsReportExported": ["reportBusy"],
    "onCharStatsReportExportFailed": ["reportBusy"],
    "onCharStatsDailyTrendLoaded": ["dailyTrendBusy"],
    "onCharStatsDailyTrendFailed": ["dailyTrendBusy"],
    "onCharStatsDailyTrendExported": ["dailyTrendBusy"],
    "onCharStatsDailyTrendExportFailed": ["dailyTrendBusy"],
    "onCharStatsDailyRankingLoaded": ["dailyRankingBusy"],
    "onCharStatsDailyRankingFailed": ["dailyRankingBusy"],
    "onCharStatsDailyRankingExported": ["dailyRankingBusy"],
    "onCharStatsDailyRankingExportFailed": ["dailyRankingBusy"],
    "onCharStatsDailyDetailExported": ["dailyDetailBusy"],
    "onCharStatsDailyDetailExportFailed": ["dailyDetailBusy"],
    "onCharStatsDailyDetailGuardedExported": ["dailyDetailBusy"],
    "onCharStatsDailyDetailGuardBlocked": ["dailyDetailBusy"],
    "onCharStatsDailyDetailGuardedExportFailed": ["dailyDetailBusy"],
    "onCharStatsDailyDetailImportPreviewed": ["dailyDetailBusy"],
    "onCharStatsDailyDetailImported": ["dailyDetailBusy"],
    "onCharStatsDailyDetailFailed": ["dailyDetailBusy"],
    "onCharStatsDailyDetailRestorePreviewed": ["dailyDetailRestoreBusy"],
    "onCharStatsDailyDetailRestored": ["dailyDetailRestoreBusy"],
    "onCharStatsDailyDetailRestoreFailed": ["dailyDetailRestoreBusy"],
    "onCharStatsDailyDetailDeletePreviewed": ["dailyDetailDeleteBusy"],
    "onCharStatsDailyDetailDeleted": ["dailyDetailDeleteBusy"],
    "onCharStatsDailyDetailDeleteFailed": ["dailyDetailDeleteBusy"],
    "onCharStatsDailyExportLedgerLoaded": ["dailyExportLedgerBusy"],
    "onCharStatsDailyExportLedgerFailed": ["dailyExportLedgerBusy"],
    "onCharStatsDailyExportLedgerExported": ["dailyExportLedgerBusy"],
    "onCharStatsDailyExportLedgerExportFailed": ["dailyExportLedgerBusy"],
    "onCharStatsDailyImportReceiptsLoaded": ["dailyImportReceiptsBusy"],
    "onCharStatsDailyImportReceiptsFailed": ["dailyImportReceiptsBusy"],
    "onCharStatsDailyImportReceiptsExported": ["dailyImportReceiptsBusy"],
    "onCharStatsDailyImportReceiptsExportFailed": ["dailyImportReceiptsBusy"],
    "onCharStatsDailyRangeSummaryLoaded": ["dailyRangeSummaryBusy"],
    "onCharStatsDailyRangeSummaryFailed": ["dailyRangeSummaryBusy"],
    "onCharStatsDailyRangeSummaryExported": ["dailyRangeSummaryBusy"],
    "onCharStatsDailyRangeSummaryExportFailed": ["dailyRangeSummaryBusy"],
    "onCharStatsDailyRangeRankingLoaded": ["dailyRangeRankingBusy"],
    "onCharStatsDailyRangeRankingFailed": ["dailyRangeRankingBusy"],
    "onCharStatsDailyRangeRankingExported": ["dailyRangeRankingBusy"],
    "onCharStatsDailyRangeRankingExportFailed": ["dailyRangeRankingBusy"],
    "onCharStatsDailyRangeComparisonLoaded": ["dailyRangeComparisonBusy"],
    "onCharStatsDailyRangeComparisonFailed": ["dailyRangeComparisonBusy"],
    "onCharStatsDailyRangeComparisonExported": ["dailyRangeComparisonBusy"],
    "onCharStatsDailyRangeComparisonExportFailed": ["dailyRangeComparisonBusy"],
    "onCharStatsDailyCharHistoryLoaded": ["dailyCharHistoryBusy"],
    "onCharStatsDailyCharHistoryFailed": ["dailyCharHistoryBusy"],
    "onCharStatsDailyCharHistoryExported": ["dailyCharHistoryBusy"],
    "onCharStatsDailyCharHistoryExportFailed": ["dailyCharHistoryBusy"],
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
    # 37 个调桥接按钮各恰一个禁用绑定、一次置标志；清标志分三处：
    # 对话框按钮在 callLater 内见 dispatched 为假才清（ADR-459），
    # 直通按钮在 callLater 内只在无桥接时清，其余由结果信号清。
    # ADR-458 I15b：25 个参数输入各绑本卡标志禁用，enabled 绑定
    # 总数 62（37 按钮 + 25 输入）；置标志计数不变。
    assert code.count("Qt.callLater(function() {") == 37
    assert code.count("enabled: !root.") == 37 + sum(INPUTS_PER_FLAG.values())
    assert sum(INPUTS_PER_FLAG.values()) == 25
    assert sum(DIALOG_BUTTONS_PER_FLAG.values()) == 20
    assert sum(DIRECT_BUTTONS_PER_FLAG.values()) == 17
    for flag, buttons in BUTTONS_PER_FLAG.items():
        assert code.count(f"enabled: !root.{flag}") == buttons + INPUTS_PER_FLAG.get(
            flag, 0
        )
        assert code.count(f"if (root.{flag}) return") == buttons
        # ADR-845：导入卡另有拖放预览 started 信号置标志一次。
        extra_true = 1 if flag == "snapshotImportBusy" else 0
        assert code.count(f"root.{flag} = true") == buttons + extra_true
        # 清标志总数 = 对话框未派发清 + 直通无桥接清 + 处理器清。
        assert code.count(f"root.{flag} = false") == (
            DIALOG_BUTTONS_PER_FLAG[flag]
            + DIRECT_BUTTONS_PER_FLAG[flag]
            + HANDLER_CLEARS_PER_FLAG[flag]
        )
        assert (
            code.count(f"if (!dispatched) root.{flag} = false")
            == (DIALOG_BUTTONS_PER_FLAG[flag])
        )
        assert (
            code.count(f"else root.{flag} = false") == (DIRECT_BUTTONS_PER_FLAG[flag])
        )
        # 转圈：每卡一个，20px 固定占位，running 绑本卡标志、出现才可见。
        assert code.count(f"running: root.{flag}") == 1
        assert f'objectName: "{flag}Indicator"' in code
    assert code.count("BusyIndicator {") == 15
    assert code.count("Layout.preferredWidth: 20") == 15
    assert code.count("visible: running") == 15
    # ADR-845：合并按钮混合形不再是单行三元，19 个纯对话框形。
    assert code.count("var dispatched = appBridge ? appBridge.") == 19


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


def test_signal_handlers_clear_own_card_flag_first():
    code = _code(_read(SECTION))
    # ADR-459：每个结果处理器首行即清本卡标志（成功 / 失败都清）；
    # callLater 内只剩“未派发 / 无桥接”两条兜底清标志。
    connections = code.split("Connections {", 1)[1]
    assert len(HANDLER_FLAGS) == 57
    for handler, flags in HANDLER_FLAGS.items():
        m = re.search(
            rf"function {handler}\((?:data|message)\) {{\n((?:.|\n)*?)\n        }}",
            connections,
        )
        assert m, handler
        body = m.group(1)
        # 首行即清标志：每处理器只清本卡标志（ADR-461 拆分后无一
        # 处理器清多卡，旧共用失败信号首三行已不存在）。
        first_lines = [ln.strip() for ln in body.strip().splitlines()[: len(flags)]]
        assert first_lines == [f"root.{f} = false" for f in flags], (
            handler,
            first_lines,
        )
        # 处理器内不得清别的卡的标志。
        assert len(re.findall(r"root\.(\w+Busy) = false", body)) == len(flags)
