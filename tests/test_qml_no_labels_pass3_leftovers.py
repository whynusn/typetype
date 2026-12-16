"""“布局自己会说话”新主线 R4 第三遍剩余遗留收口（ADR-458）。

无需 Qt 的静态契约测试，断言状态与接线、不断言文案：

- I15b：字符统计同步 9 张有参数卡的 25 个参数输入（SpinBox /
  TextField），进行中与本卡按钮同绑标志禁用——调用已在 callLater 内
  取值，一帧窗口内改值不影响本次调用，但进行中可编辑会误导用户以为
  能改本次参数；输入另补 objectName（与 id 同名）供探针定位。
- I18(b)：上 pane 高度拖动柄上下键 Shift 加速——按住 Shift 时步长 ×5，
  从默认 4 行调到上限不再需要按几十次；无 Shift 时仍是一行一步。
- maxContentLength 死属性：UploadContentCard 的上限属性自始未被卡片
  自身使用，删属性、页面不再传入；上限仍由页面持有，只传给内容显示区
  （截断 + 计数）与提交校验（超限校验）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
LAYOUT = REPO_ROOT / "src/qml/typing/TypingMainLayout.qml"
CARD = REPO_ROOT / "src/qml/upload/UploadContentCard.qml"
PAGE = REPO_ROOT / "src/qml/pages/UploadTextPage.qml"
AREA = REPO_ROOT / "src/qml/upload/UploadContentArea.qml"
SUBMIT = REPO_ROOT / "src/qml/upload/UploadSubmitHandler.qml"

# 参数输入 id → 本卡进行中标志（ADR-452 的 15 标志之一）。
INPUTS_PER_FLAG = {
    "dailyDetailDaysSpinBox": "dailyDetailBusy",
    "dailyDetailDeleteStartDayTextField": "dailyDetailDeleteBusy",
    "dailyDetailDeleteEndDayTextField": "dailyDetailDeleteBusy",
    "dailyRangeSummaryStartDayTextField": "dailyRangeSummaryBusy",
    "dailyRangeSummaryEndDayTextField": "dailyRangeSummaryBusy",
    "dailyRangeRankingStartDayTextField": "dailyRangeRankingBusy",
    "dailyRangeRankingEndDayTextField": "dailyRangeRankingBusy",
    "dailyRangeRankingTopNSpinBox": "dailyRangeRankingBusy",
    "dailyRangeRankingMinCountSpinBox": "dailyRangeRankingBusy",
    "dailyRangeComparisonBaseStartDayTextField": "dailyRangeComparisonBusy",
    "dailyRangeComparisonBaseEndDayTextField": "dailyRangeComparisonBusy",
    "dailyRangeComparisonCompareStartDayTextField": "dailyRangeComparisonBusy",
    "dailyRangeComparisonCompareEndDayTextField": "dailyRangeComparisonBusy",
    "dailyRangeComparisonTopNSpinBox": "dailyRangeComparisonBusy",
    "dailyRangeComparisonMinCountSpinBox": "dailyRangeComparisonBusy",
    "dailyCharHistoryCharTextField": "dailyCharHistoryBusy",
    "dailyCharHistoryStartDayTextField": "dailyCharHistoryBusy",
    "dailyCharHistoryEndDayTextField": "dailyCharHistoryBusy",
    "reportTopNSpinBox": "reportBusy",
    "reportMinCountSpinBox": "reportBusy",
    "dailyTrendDaysSpinBox": "dailyTrendBusy",
    "dailyTrendEndDayTextField": "dailyTrendBusy",
    "dailyRankingTopNSpinBox": "dailyRankingBusy",
    "dailyRankingMinCountSpinBox": "dailyRankingBusy",
    "dailyRankingDayTextField": "dailyRankingBusy",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_all_param_inputs_bound_to_card_busy_flag():
    code = _read(SECTION)
    # 区块内 SpinBox / TextField 有且只有这 25 个参数输入，逐个锁死：
    # id 后紧跟同名 objectName（供探针定位）与本卡标志禁用绑定。
    assert len(INPUTS_PER_FLAG) == 25
    assert code.count("SpinBox {") + code.count("TextField {") == 25
    for input_id, flag in INPUTS_PER_FLAG.items():
        pattern = (
            rf"id: {input_id}\s*\n"
            rf"\s*objectName: \"{input_id}\"\s*\n"
            rf"\s*enabled: !root\.{flag}\s*\n"
        )
        matches = re.findall(pattern, code)
        assert len(matches) == 1, f"{input_id} 应恰有一处标志禁用绑定"


def test_param_inputs_disabled_only_by_own_card_flag():
    code = _read(SECTION)
    # 每卡输入只跟本卡标志走：禁用绑定里出现的标志必须恰好是本卡标志。
    for input_id, flag in INPUTS_PER_FLAG.items():
        block = re.search(
            rf"id: {input_id}\s*\n\s*objectName: \"{input_id}\"\s*\n\s*enabled: !root\.(\w+)",
            code,
        )
        assert block is not None, f"{input_id} 缺禁用绑定"
        assert block.group(1) == flag


def test_resize_handle_shift_accelerates_by_five_lines():
    source = _read(LAYOUT)
    # ADR-804：上下键收进 _adjustByKeyboard 共用入口，Shift
    # 判定只剩一处，步长 = 行高（为 0 时退 10px）× 5；无
    # Shift 时乘 1，与 ADR-452 行为一致；钳制仍走
    # setUpperPaneHeight，方向由 ±1 传入。
    assert source.count("Qt.ShiftModifier") == 1
    assert source.count("* (modifiers & Qt.ShiftModifier ? 5 : 1)") == 1
    assert source.count("var step = (root.lineHeight > 0 ? root.lineHeight : 10)") == 1
    assert "root.setUpperPaneHeight(before + direction * step)" in source
    assert "_adjustByKeyboard(-1, event.modifiers)" in source
    assert "_adjustByKeyboard(1, event.modifiers)" in source
    # 事件仍受理，不冒泡到页面快捷键。
    assert source.count("event.accepted = true") >= 2


def test_content_card_no_longer_holds_max_content_length():
    card = _read(CARD)
    assert "property int maxContentLength" not in card
    # 卡片只剩导入信号与文件导入按钮；上限权属写进注释，不再是属性。
    assert "signal importRequested()" in card
    assert "onClicked: importRequested()" in card


def test_upload_page_passes_limit_only_to_area_and_submit():
    page = _read(PAGE)
    # 页面仍持有上限属性，只传给内容显示区与提交校验，不再传给内容卡。
    assert "property int maxContentLength: 10000" in page
    assert page.count("maxContentLength: uploadPage.maxContentLength") == 2
    card_block = re.search(
        r"UploadContentCard \{\n(.*?)\n    \}", page, flags=re.DOTALL
    )
    assert card_block is not None
    assert "maxContentLength" not in card_block.group(1)
    # 两处接收方仍持有上限：内容显示区截断 + 计数、提交校验超限校验。
    assert "property int maxContentLength: 10000" in _read(AREA)
    assert "property int maxContentLength: 10000" in _read(SUBMIT)
