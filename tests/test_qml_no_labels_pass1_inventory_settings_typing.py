"""“布局自己会说话”新主线 R4 第二遍（设置页 UI，ADR-447）+ R4 第一遍（功能确认，ADR-445）
+ S16 图表空态句收口（ADR-448）。

无需 Qt 的静态契约测试，分两组断言：

1. 状态机不断言文案：设置页（SettingsPage + settings/ 11 个区块）
   与打字页（TypingPage + typing/ 可见组件）的加载 / 空 / 错三种状态
   仍由状态属性驱动——第二遍删文字时这些条件必须原样保留。
2. 盘点 pin：盘点表中 verdict 为“删”或“改布局表达”的原文——
   设置页 43 条 ADR-447 已删（消项断言在
   INVENTORY_PINS_REMOVED_SETTINGS），打字页 10 条 ADR-446 已删
   （消项断言在 INVENTORY_PINS_REMOVED_TYPING），图表空态 7 条
   S16 由 ADR-448 收口（消项断言在 INVENTORY_PINS_REMOVED_CHARTS_S16；
   ADR-445 表中 S16 未计入 53 条 pin——它住在 7 个图表文件里，不在
   11 个区块文件范围内，按表计应为 54 条，见 ADR-447“遗留”）。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES_DIR = REPO_ROOT / "src/qml/pages"
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"
TYPING_DIR = REPO_ROOT / "src/qml/typing"
COMP_DIR = REPO_ROOT / "src/qml/components"

SETTINGS_PAGE = PAGES_DIR / "SettingsPage.qml"
TYPING_PAGE = PAGES_DIR / "TypingPage.qml"
APPEARANCE = SETTINGS_DIR / "AppearanceSection.qml"
NETWORK = SETTINGS_DIR / "NetworkSection.qml"
CHAR_STATS = SETTINGS_DIR / "CharStatsSyncSection.qml"
WENLAI = SETTINGS_DIR / "WenlaiSection.qml"
AI = SETTINGS_DIR / "AiSection.qml"
ZITI = SETTINGS_DIR / "ZitiSection.qml"
KEYBOARD = SETTINGS_DIR / "KeyboardDevicesSection.qml"
TYPING_SECTION = SETTINGS_DIR / "TypingSection.qml"
SCORE_TEXT = SETTINGS_DIR / "ScoreTextSection.qml"
UPDATE = SETTINGS_DIR / "UpdateSection.qml"
FONT_MANAGER = SETTINGS_DIR / "FontManagerDialog.qml"
CHART_ERROR_RATE = SETTINGS_DIR / "DailyCharHistoryChart.qml"
CHART_METRIC = SETTINGS_DIR / "DailyCharHistoryMetricChart.qml"
CHART_RANGE = SETTINGS_DIR / "DailyCharHistoryRangeChart.qml"
CHART_ERROR_COUNT = SETTINGS_DIR / "DailyCharHistoryErrorCountChart.qml"
CHART_CORRECT_COUNT = SETTINGS_DIR / "DailyCharHistoryCorrectCountChart.qml"
CHART_TOTAL_TIME = SETTINGS_DIR / "DailyCharHistoryTotalTimeChart.qml"
CHART_DELTA = SETTINGS_DIR / "DailyRangeComparisonDeltaChart.qml"
TOOL_LINE = TYPING_DIR / "ToolLine.qml"
SCORE_AREA = TYPING_DIR / "ScoreArea.qml"
TEXT_LOAD = TYPING_DIR / "TextLoadPanel.qml"
LIST_PANEL = TYPING_DIR / "TextSourceListPanel.qml"
SLICE_CRITERIA = TYPING_DIR / "SliceCriteriaPanel.qml"
SLICE_SETTINGS = TYPING_DIR / "SliceSettingsPanel.qml"
SLICE_STATUS = TYPING_DIR / "SliceStatusBar.qml"
SLICE_RESTORE = TYPING_DIR / "SliceProgressRestoreDialog.qml"
AI_LOADING = TYPING_DIR / "AiLoadingBar.qml"
HISTORY = TYPING_DIR / "HistoryArea.qml"
TOTALS_BAR = TYPING_DIR / "TypingTotalsBar.qml"
ZITI_HINT_BAR = TYPING_DIR / "ZitiHintBar.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉注释与 Accessible.name 行后的代码体。

    Accessible.name 是读屏名、不可见（ADR-795 起加载态语义
    收进转圈读屏名），不算可见文字残留，盘点消项不计入
    （ADR-794 在 inventory 同款口径）。
    """
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line
        for line in source.splitlines()
        if not line.strip().startswith("//")
        and not line.strip().startswith("Accessible.name:")
    )


# ---------------------------------------------------------------------------
# 1. 状态机：加载 / 空 / 错由状态属性驱动（断言状态，不断言文案）
# ---------------------------------------------------------------------------


def test_settings_page_composes_all_sections():
    code = _code(_read(SETTINGS_PAGE))
    for section in (
        "AppearanceSection",
        "NetworkSection",
        "CharStatsSyncSection",
        "WenlaiSection",
        "AiSection",
        "ZitiSection",
        "KeyboardDevicesSection",
        "TypingSection",
        "ScoreTextSection",
        "UpdateSection",
    ):
        assert section in code, f"missing {section}"
    assert 'title: qsTr("设置")' in code


def test_update_states_are_driven_by_state_properties():
    code = _code(_read(UPDATE))
    for prop in (
        "property bool updateChecking",
        "property bool updateDownloading",
        "property bool updateAvailable",
        "property string updateVersion",
        "property string updateErrorText",
        "property bool updateChecked",
    ):
        assert prop in code, f"missing {prop}"
    # 状态卡片只在“检查中 / 有新版 / 有错 / 下载中 / 已检查过”时出现；
    # 检查中行、已是最新行、新版行、错误行各挂自己的可见条件。
    assert (
        "visible: updateChecking || updateAvailable || updateErrorText.length > 0"
        in code
    )
    assert "visible: updateChecking" in code
    assert "visible: updateChecked && !updateChecking && !updateAvailable" in code
    # ADR-451（R4 第三遍，I12b）：下载行只禁用不消失——此前行
    # visible 绑 updateAvailable && !updateDownloading，一点下载整行
    # 消失、焦点滑走；本轮行常驻（visible: updateAvailable），按钮失能。
    assert "visible: updateAvailable\n" in code
    assert "enabled: !updateDownloading" in code
    assert "visible: updateErrorText.length > 0" in code
    # S52（ADR-447 已改布局表达）：检查中行只剩转圈，文字已删。
    assert "正在检查更新…" not in code
    assert "BusyIndicator" in code
    assert "running: updateChecking" in code


def test_char_stats_states_are_driven_by_state_properties():
    code = _code(_read(CHAR_STATS))
    for prop in (
        "property string snapshotExportStatusText",
        "property string snapshotImportStatusText",
        "property string snapshotRestoreStatusText",
        "property string reportStatusText",
        "property string dailyTrendStatusText",
        "property string dailyRankingStatusText",
        "property string dailyDetailStatusText",
        "property string dailyDetailRestoreStatusText",
        "property string dailyDetailDeleteStatusText",
        "property string dailyRangeSummaryStatusText",
        "property string dailyRangeRankingStatusText",
        "property string dailyRangeComparisonStatusText",
        "property string dailyCharHistoryStatusText",
        "property string dailyExportLedgerStatusText",
        "property string dailyImportReceiptsStatusText",
    ):
        assert prop in code, f"missing {prop}"
    # 四个不可逆确认弹窗在位，行内按钮只开弹窗、确认后才调后端。
    for dlg in (
        "id: restoreConfirmDialog",
        "id: dailyDetailConfirmDialog",
        "id: dailyDetailRestoreConfirmDialog",
        "id: dailyDetailDeleteConfirmDialog",
    ):
        assert dlg in code, f"missing {dlg}"
    # 导出 / 导入两路按钮分工在位（S11-1/S11-2 的布局承接点）。
    assert 'text: qsTr("导出全量快照")' in code
    assert 'text: qsTr("导出增量快照")' in code
    assert 'text: qsTr("预览导入")' in code
    assert 'text: qsTr("导入合并")' in code
    # 日期 placeholder 承载“留空为今天”（S11-14/S11-15 的布局承接点）。
    assert code.count('placeholderText: qsTr("YYYY-MM-DD，留空为今天")') == 2
    # 失败只改状态行（不断言文案内容，只断言失败分支存在）。
    # ADR-861：失败只改本卡状态行（三卡各一）
    assert 'snapshotExportStatusText = qsTr("同步失败：%1")' in code
    assert 'snapshotImportStatusText = qsTr("同步失败：%1")' in code
    assert 'snapshotRestoreStatusText = qsTr("同步失败：%1")' in code
    assert 'reportStatusText = qsTr("报告生成失败：%1")' in code
    # S12（ADR-447 已删 12 条）：初始状态行平时空着，有动作后才显示
    # 真实状态；删除卡那条含“删前备份”警告，例外保留（S12-7）。
    for prop in (
        'property string snapshotExportStatusText: ""',
        'property string snapshotImportStatusText: ""',
        'property string snapshotRestoreStatusText: ""',
        'property string reportStatusText: ""',
        'property string dailyTrendStatusText: ""',
        'property string dailyRankingStatusText: ""',
        'property string dailyDetailStatusText: ""',
        'property string dailyDetailRestoreStatusText: ""',
        'property string dailyRangeSummaryStatusText: ""',
        'property string dailyRangeRankingStatusText: ""',
        'property string dailyRangeComparisonStatusText: ""',
        'property string dailyCharHistoryStatusText: ""',
        'property string dailyExportLedgerStatusText: ""',
        'property string dailyImportReceiptsStatusText: ""',
    ):
        assert prop in code, f"missing {prop}"
    assert 'qsTr("尚未删除：填起止日期' in code
    # 状态行只在有文本时可见（空着时塌陷，不留空行）。
    for prop in (
        "snapshotExportStatusText",
        "snapshotImportStatusText",
        "snapshotRestoreStatusText",
        "reportStatusText",
        "dailyTrendStatusText",
        "dailyRankingStatusText",
        "dailyDetailStatusText",
        "dailyDetailRestoreStatusText",
        "dailyDetailDeleteStatusText",
        "dailyRangeSummaryStatusText",
        "dailyRangeRankingStatusText",
        "dailyRangeComparisonStatusText",
        "dailyCharHistoryStatusText",
        "dailyExportLedgerStatusText",
        "dailyImportReceiptsStatusText",
    ):
        assert f"visible: {prop}.length > 0" in code, f"missing visible {prop}"
    # S11（ADR-447 已删 11 条 description）：例外保留 4 条（破坏性操作）
    # 的描述仍在，卡片级警告先行说明后果。
    for keep in (
        "用全量快照整表替换本机统计",
        "导出最近 N 天的单字明细",
        "用按日明细文件原子替换其声明区间的日行",
        "原子删除起止日期闭区间内的日行",
    ):
        assert keep in code, f"missing kept description {keep}"


def test_ai_section_states_are_driven_by_state_properties():
    code = _code(_read(AI))
    assert "id: aiApiKeyStatus" in code
    # 保存反馈行初始不可见；成功 / 失败两路分支各写自己的状态。
    assert "aiApiKeyStatus.visible = true" in code
    assert 'aiApiKeyStatus.text = qsTr("已保存")' in code
    assert 'aiApiKeyStatus.text = qsTr("保存失败")' in code
    assert 'text: qsTr("保存")' in code
    # S36（ADR-447 已删）：API Key 字段 placeholder 已删，卡片标题
    # 「AI API Key」即字段说明。
    assert 'placeholderText: qsTr("输入 API Key")' not in code


def test_wenlai_section_states_are_driven_by_state_properties():
    code = _code(_read(WENLAI))
    # 登录态由 description 三元表达（S26 保留）；登录按钮只开弹窗。
    assert 'qsTr("已登录：")' in code
    assert 'qsTr("未登录")' in code
    assert "wenlaiLoginDialog.open()" in code
    assert 'placeholderText: qsTr("用户名")' in code
    assert 'placeholderText: qsTr("密码")' in code
    # S32（ADR-447 已改布局表达）：手动换段说明弹窗整体已删，快捷键
    # 由打字页分段导航按钮后缀表达（见 test_slice_status_states 的断言）。
    assert "wenlaiManualModeDialog" not in code
    assert "打完后不会自动发下一段" not in code


def test_ziti_keyboard_sections_states():
    ziti = _code(_read(ZITI))
    # S41（ADR-447 已删未加载句）：description 未加载时为空，已加载句
    # 仍是数据（方案名 + 字数）。
    assert "在跟打页显示当前字的编码提示" not in ziti
    assert "appBridge.zitiCurrentScheme" in ziti
    assert 'text: qsTr("刷新")' in ziti
    assert 'text: qsTr("导入方案")' in ziti
    kb = _code(_read(KEYBOARD))
    # 手动 / 自动两路标题在位（S43 保留）；管理按钮只开对话框。
    assert "title: appBridge && appBridge.hasManualKeyboardDevices" in kb
    assert "id: keyboardManagerDialog" in kb
    assert 'text: qsTr("恢复自动发现")' in kb
    # S45（ADR-447 已删）：对话框内重复标题已删，只剩标题栏。
    assert "text: keyboardManagerDialog.title" not in kb


def test_typing_score_sections_states():
    typing = _code(_read(TYPING_SECTION))
    assert 'title: qsTr("和弦模式")' in typing
    assert 'title: qsTr("错一罚五")' in typing
    assert 'text: qsTr("和弦模式")' in typing
    assert 'text: qsTr("错一罚五")' in typing
    # S47（ADR-447 已删）：和弦模式 description 整段已删，计数规则由
    # 开关下短规则行承载；S47b 缩成一行短规则。
    assert "多个物理按键组成的和弦只计一次逻辑击键" not in typing
    assert 'qsTr("一次提交按提交字符数计逻辑击键，退格单独计一次")' in typing
    # S48（ADR-447 已改布局表达）：公式缩成短公式行；S48b 缩成短警告行。
    assert 'qsTr("有效字数 = 已打字数 - 错字数 × 5（最低 0）")' in typing
    assert 'qsTr("速度、峰值与历史均按有效字数换算；旧分数不可比")' in typing
    score = _code(_read(SCORE_TEXT))
    # 可选项列表由桥接供给（S49：始终包含三项不在列表里，第二遍先补
    # 锁定行再删描述）；慢字词上限 SpinBox 在位。
    assert "appBridge.getScoreTextOptions()" in score
    assert 'text: qsTr("慢字词上限")' in score
    # S49（ADR-447 已改布局表达）：三项锁定行在位——标签 + 选中禁用开关。
    for label in ('qsTr("速度")', 'qsTr("击键")', 'qsTr("码长")'):
        assert label in score, f"missing locked row {label}"
    assert "checked: true" in score
    assert "enabled: false" in score


def test_font_manager_dialog_states():
    code = _code(_read(FONT_MANAGER))
    assert 'title: qsTr("管理阅读字体")' in code
    assert "standardButtons: Dialog.Close" in code
    # S57（ADR-447 已改布局表达）：「当前字体：」前缀已删，当前字体由
    # 选中行的 3px 主色条 + 加粗标签表达；未选时只显示「未选择」。
    assert 'qsTr("当前字体：")' not in code
    assert 'qsTr("未选择")' in code
    assert "font.bold: fontDlgDelegate.fontIndex === root.selectedFontIndex" in code


def test_typing_page_totals_and_tool_line():
    page = _code(_read(TYPING_PAGE))
    assert 'qsTr("今日字数: ")' in page
    assert 'qsTr("  总字数: ")' in page
    tool = _code(_read(TOOL_LINE))
    # 六个动作按钮在位，快捷键后缀是发现机制（T2 保留）。
    for label in (
        'qsTr("发文[C^D]")',
        'qsTr("剪贴板[C^V]")',
        'qsTr("重打[F3]")',
        'qsTr("乱序[C^L]")',
        '"晴发文[C^R]"',
        '"AI 推荐[^E]"',
    ):
        assert label in tool, f"missing {label}"
    score = _code(_read(SCORE_AREA))
    for metric in (
        'qsTr("速度: %1")',
        'qsTr("击键: %1")',
        'qsTr("码长: %1")',
        'qsTr("键准: %1")',
        'qsTr("字数: %1")',
        'qsTr("用时: %1")',
    ):
        assert metric in score, f"missing {metric}"


def test_list_panel_states_are_driven_by_state_properties():
    code = _code(_read(LIST_PANEL))
    for prop in (
        'property string title: qsTr("列表")',
        "property bool loading",
        'property string emptyText: qsTr("暂无项目")',
        'property string errorText: ""',
    ):
        assert prop in code, f"missing {prop}"
    # BusyIndicator 只在加载时转圈（T15 的布局承接点）；错误行 +
    # 「重试」只在 errorText 非空时出现；空态行只在非加载时显示空文本。
    assert "running: root.loading" in code
    assert "visible: running" in code
    assert 'text: qsTr("重试")' in code
    # T15（ADR-446 已删）：加载态只剩标题行转圈，居中空态行加载时隐藏。
    assert "text: root.emptyText" in code
    assert (
        "visible: listModel.count === 0 && root.errorText.length === 0 && !root.loading"
        in code
    )


def test_slice_criteria_states_are_driven_by_state_properties():
    code = _code(_read(SLICE_CRITERIA))
    assert (
        "readonly property string validationMessage: _buildValidationMessage()" in code
    )
    # 校验红字行只在非法时出现（T21 例外保留，7 条校验句各有分支）。
    assert 'visible: root.validationMessage !== ""' in code
    assert "text: root.validationMessage" in code
    for msg in (
        "击键阈值必须在 0 到 999 之间",
        "速度阈值必须在 0 到 999 之间",
        "键准阈值必须在 0 到 100 之间",
        "达标次数必须在 1 到 9999 之间",
        "击键降低值必须在 0 到 100 之间",
        "速度降低值必须在 0 到 999 之间",
        "键准降低值必须在 0 到 100 之间",
    ):
        assert msg in code, f"missing {msg}"
    # T19（ADR-446 已改布局表达）：「无错字」收进「连达标」行旁短标记，
    # 整句已删；推进模式下拉与未达标下拉仍在位。
    assert 'qsTr("无错字")' in code
    # 达标条件区只在「开启」时出现；未达标下拉三选项在位。
    assert "id: onFailActionCombo" in code
    assert 'qsTr("乱序重打")' in code
    assert 'qsTr("重打")' in code
    assert 'qsTr("无动作")' in code
    assert 'qsTr("顺序下一段")' in code
    assert 'qsTr("随机下一段")' in code


def test_slice_status_states_are_driven_by_state_properties():
    code = _code(_read(SLICE_STATUS))
    for prop in (
        'property string primaryText: ""',
        'property string secondaryText: ""',
        'property string criteriaText: ""',
        "property int passCount: 0",
        "property bool sliceMode: false",
    ):
        assert prop in code, f"missing {prop}"
    # 副文本只在有值时出现（T23 默认句 ADR-446 已删）；达标次数只在分片
    # 模式出现；上一段 / 下一段按钮各有自己的使能条件。
    assert "text: root.secondaryText" in code
    assert "visible: root.secondaryText.length > 0" in code
    assert 'text: "达标次数: " + root.passCount' in code
    assert "visible: root.sliceMode" in code
    assert "enabled: root.sliceIndex > 1" in code
    assert "enabled: root.sliceIndex < root.totalSliceCount" in code
    # S32（ADR-447 已改布局表达）：换段快捷键由三个导航按钮的后缀表达
    # （手动换段说明弹窗已删，见 WenlaiSection）。
    assert 'qsTr("上一段[C^O]")' in code
    assert 'qsTr("随机段[C^R]")' in code
    assert 'qsTr("下一段[C^P]")' in code


def test_slice_restore_dialog_states():
    code = _code(_read(SLICE_RESTORE))
    assert 'title: qsTr("发现历史进度")' in code
    assert 'text: qsTr("取消")' in code
    assert 'text: qsTr("重新开始")' in code
    assert 'text: qsTr("继续上次进度")' in code
    assert 'text: qsTr("恢复点: 第 %1 / %2 段")' in code


def test_ai_loading_and_history_states():
    ai = _code(_read(AI_LOADING))
    # BusyIndicator 在位（T28 的布局承接点）；文字已删，条内只剩转圈。
    assert "BusyIndicator" in ai
    assert "running: parent.parent.visible" in ai
    assert "Text {" not in ai
    history = _code(_read(HISTORY))
    assert "QQC.HorizontalHeaderView" in history
    assert '"segmentNo"' in history
    assert 'qsTr("已复制到剪贴板")' in history
    totals = _code(_read(TOTALS_BAR))
    assert "text: root.titleText" in totals
    assert "text: root.statsText" in totals
    ziti_bar = _code(_read(ZITI_HINT_BAR))
    assert "text: root.schemeText" in ziti_bar
    assert "text: root.hintText" in ziti_bar
    settings = _code(_read(SLICE_SETTINGS))
    assert 'text: qsTr("共 %1 段")' in settings
    assert 'text: qsTr("范围 1-%1")' in settings


# ---------------------------------------------------------------------------
# 2. 盘点 pin：ADR-445 表中“删 / 改布局表达”的 53 条原文。
#    设置页 43 条 ADR-447 已删，打字页 10 条 ADR-446 已删，原文均已
#    不在代码体里（第二遍消项断言）。
# ---------------------------------------------------------------------------

# (盘点编号, 文件, 原文针)——针取自 ADR-445 盘点表原文。
INVENTORY_PINS_REMOVED_SETTINGS = [
    # -- 设置页：删（29 条）--
    ("S1", APPEARANCE, "在亮色和暗色主题之间切换，或跟随系统设置"),
    ("S2", APPEARANCE, "选择打字练习区域使用的字体，可添加自定义字体文件"),
    ("S7", NETWORK, "开源文库远程脚本开关"),
    ("S29", WENLAI, "字数、难度、分类和换段模式"),
    ("S34", AI, "API 地址、模型和请求格式"),
    ("S36", AI, "输入 API Key"),
    ("S38", AI, "生成文本的目标字数"),
    ("S41", ZITI, "在跟打页显示当前字的编码提示"),
    ("S44", KEYBOARD, "勾选要监听的输入设备"),
    ("S45", KEYBOARD, "text: keyboardManagerDialog.title"),
    (
        "S47",
        TYPING_SECTION,
        "多个物理按键组成的和弦只计一次逻辑击键，不再随物理按键数重复累加；关闭保持普通统计",
    ),
    ("S51", UPDATE, "检查并安装新版本（自动检查默认开启，可随时手动检查）"),
    ("S11-7", CHAR_STATS, "只读聚合起止日期闭区间内的按日明细：区间天数"),
    ("S11-8", CHAR_STATS, "只读聚合起止日期闭区间内的单字三榜"),
    ("S11-9", CHAR_STATS, "只读对比基准区间与对比区间的按日明细"),
    ("S11-10", CHAR_STATS, "只读查看某字在闭区间内的逐日轨迹"),
    ("S11-13", CHAR_STATS, "只读聚合本机统计：总量 + 三榜 + 错误率分桶"),
    ("S12-1", CHAR_STATS, "尚未同步：导出快照后拿到另一台设备导入即可合并"),
    ("S12-2", CHAR_STATS, "尚未生成：点“查看学习报告”即可只读聚合本机统计"),
    ("S12-3", CHAR_STATS, "尚未生成：点“查看按日趋势”即可只读聚合最近 30 天"),
    ("S12-4", CHAR_STATS, "尚未生成：点“查看今日单字榜单”即可只读聚合今日单字三榜"),
    (
        "S12-5",
        CHAR_STATS,
        "尚未传输：导出按日明细后拿到另一台设备导入即可加法合并单字明细",
    ),
    (
        "S12-6",
        CHAR_STATS,
        "尚未恢复：选一个按日明细文件（通常是导入前导出的备份），可把其声明区间的日行写回文件值",
    ),
    (
        "S12-8",
        CHAR_STATS,
        "尚未查看：填起止日期（YYYY-MM-DD，闭区间），点“查看区间汇总”即可只读聚合该区间的总量与覆盖天数",
    ),
    (
        "S12-9",
        CHAR_STATS,
        "尚未查看：填起止日期（YYYY-MM-DD，闭区间），点“查看区间单字榜单”即可只读聚合该区间的弱字三榜",
    ),
    (
        "S12-10",
        CHAR_STATS,
        "尚未查看：填基准区间与对比区间（各为 YYYY-MM-DD 闭区间），点“查看区间对比”即可只读聚合两区间总量差与逐字错误率变化榜",
    ),
    (
        "S12-11",
        CHAR_STATS,
        "尚未查看：填一个字与起止日期（各为 YYYY-MM-DD 闭区间），点“查看单字轨迹”即可只读聚合该字逐日击键与错误率",
    ),
    (
        "S12-12",
        CHAR_STATS,
        "尚未查看：点“查看导出区间账本”列出本机已记账的守卫导出区间",
    ),
    (
        "S12-13",
        CHAR_STATS,
        "尚未查看：点“查看导入回执”列出本机已记下的按日明细导入回执",
    ),
    # -- 设置页：改布局表达（14 条）--
    ("S5", NETWORK, "最多保留的历史记录条数，超出后自动截断旧记录"),
    ("S32", WENLAI, "打完后不会自动发下一段"),
    (
        "S47b",
        TYPING_SECTION,
        "开启后一次提交按实际提交字符数计逻辑击键，退格单独计一次；开关实时生效，已完成会话不重新换算",
    ),
    (
        "S48",
        TYPING_SECTION,
        "速度改用有效字数计算：已打字数 - 错字数 × 5，最低为 0；关闭保持原速度口径",
    ),
    (
        "S48b",
        TYPING_SECTION,
        "开启后速度、峰值与历史记录均按有效字数换算；开关实时生效，已完成会话不重新换算，旧分数与开启后不可比",
    ),
    ("S49", SCORE_TEXT, "复制或分享成绩时包含的可选项；速度、击键、码长始终包含"),
    ("S52", UPDATE, "正在检查更新…"),
    ("S57", FONT_MANAGER, "当前字体："),
    (
        "S11-1",
        CHAR_STATS,
        "把本机字符统计导出为快照 JSON；增量导出只含上次同步后变化的字，并推进同步水位",
    ),
    (
        "S11-2",
        CHAR_STATS,
        "从另一台设备导出的快照合并进本机（同字取极值、重复导入幂等）；先预览可只看变化不写盘",
    ),
    ("S11-11", CHAR_STATS, "只读列出本机守卫导出账本"),
    ("S11-12", CHAR_STATS, "只读列出本机按日明细导入回执"),
    ("S11-14", CHAR_STATS, "只读聚合最近 N 天的每日总量"),
    ("S11-15", CHAR_STATS, "只读聚合今日单字三榜"),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS_REMOVED_SETTINGS)
def test_inventory_pin_removed_settings(item_id, path, needle):
    """ADR-447 盘点消项 pin：设置页 43 条原文已不在代码体（第二遍已删）。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（第二遍漏删？）"
    )


# 打字页 10 条：ADR-446（R4 第二遍）已删，原文已不在代码体里。
INVENTORY_PINS_REMOVED_TYPING = [
    ("T7", TEXT_LOAD, 'qsTr("文本内容")'),
    ("T9", TEXT_LOAD, "在此输入或粘贴文本..."),
    ("T12", LIST_PANEL, "搜索..."),
    ("T15", LIST_PANEL, "加载中..."),
    ("T17", SLICE_CRITERIA, "每段达标后自动跳转下一段，达标条件与未达标行为如下："),
    ("T23", SLICE_STATUS, "分段模式下的成绩仅本地记录，不提交排行榜"),
    ("T28", AI_LOADING, "AI 正在生成文本"),
    ("T33a", SLICE_CRITERIA, 'qsTr("推进模式")'),
    ("T33b", SLICE_CRITERIA, 'qsTr("达标条件")'),
    ("T19", SLICE_CRITERIA, "击键、速度、键准均达标且无错字算一次合格"),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS_REMOVED_TYPING)
def test_inventory_pin_removed_typing(item_id, path, needle):
    """ADR-446 盘点消项 pin：打字页 10 条原文已不在代码体（第二遍已删）。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（第二遍漏删？）"
    )


def test_inventory_pin_count_matches_adr445():
    """pin 数与 ADR-445 盘点表一致：设置页已删 43 条 + 打字页已删 10 条
    + 图表空态 S16 7 条（ADR-448）= 60 条。S16 是 ADR-445 表的第 54 条
    删项（见 ADR-447“遗留”），当时未计入 53 条 pin。"""
    assert len(INVENTORY_PINS_REMOVED_SETTINGS) == 43
    assert len(INVENTORY_PINS_REMOVED_TYPING) == 10
    assert len(INVENTORY_PINS_REMOVED_CHARTS_S16) == 7
    assert (
        len(INVENTORY_PINS_REMOVED_SETTINGS)
        + len(INVENTORY_PINS_REMOVED_TYPING)
        + len(INVENTORY_PINS_REMOVED_CHARTS_S16)
        == 60
    )


# 图表空态 7 条：S16（ADR-448）已删，原文已不在代码体里（原句原样移入
# 各图表文件根部注释，Phase 30–36 的 in-text 断言仍在位）。
INVENTORY_PINS_REMOVED_CHARTS_S16 = [
    (
        "S16-1",
        CHART_ERROR_RATE,
        "暂无有记录天，折线图无点可画（无记录天不画成 0%）",
    ),
    ("S16-2", CHART_METRIC, "暂无有记录天，折线图无点可画（无记录天不画成 0）"),
    ("S16-3", CHART_RANGE, "暂无有记录天，折线图无点可画（无记录天不画成 0）"),
    (
        "S16-4",
        CHART_ERROR_COUNT,
        "暂无有记录天，折线图无点可画（无记录天不画成 0）",
    ),
    (
        "S16-5",
        CHART_CORRECT_COUNT,
        "暂无有记录天，折线图无点可画（无记录天不画成 0）",
    ),
    (
        "S16-6",
        CHART_TOTAL_TIME,
        "暂无有记录天，折线图无点可画（无记录天不画成 0）",
    ),
    (
        "S16-7",
        CHART_DELTA,
        "暂无达标字（需两区间均达标且错误率有变化）",
    ),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS_REMOVED_CHARTS_S16)
def test_inventory_pin_removed_charts_s16(item_id, path, needle):
    """S16 盘点消项 pin：图表空态 7 条原文已不在代码体（ADR-448 已删）。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（S16 漏删？）"
    )


def test_chart_empty_state_collapses():
    """S16（ADR-448）：无数据时图表整体不占位——不画空轴、不留空槽；
    空态由下方保留的短句承接（单字历史轨迹的 S15「暂无轨迹」、
    区间对比变化榜的「暂无达标字」）。"""
    for path in (
        CHART_ERROR_RATE,
        CHART_METRIC,
        CHART_RANGE,
        CHART_ERROR_COUNT,
        CHART_CORRECT_COUNT,
        CHART_TOTAL_TIME,
    ):
        code = _code(_read(path))
        assert "\n    visible: hasData\n" in code, f"{path.name} 根 Item 未塌陷"
        assert "visible: !hasData" not in code, f"{path.name} 仍有空态占位"
    delta = _code(_read(CHART_DELTA))
    assert "\n    visible: hasData\n" in delta, "发散图根 Item 未塌陷"
    assert "visible: !hasData" not in delta, "发散图仍有空态占位"
    assert (
        "property int preferredChartHeight: hasData ? 30 + displayEntries.length * rowHeight : 0"
        in delta
    ), "发散图空榜高度未归零"


def test_network_history_limit_layout():
    """S5（ADR-447 已改布局表达）：上限值并进「当前 N / 上限 M 条」一行，
    SpinBox 的数值即上限；原长句与独立「条」字已删。"""
    code = _code(_read(NETWORK))
    assert 'qsTr("当前 %1 / 上限 %2 条")' in code
    assert "appBridge.typingHistoryCount" in code
    assert "historyMaxSpinBox.value" in code
    assert "最多保留的历史记录条数" not in code
