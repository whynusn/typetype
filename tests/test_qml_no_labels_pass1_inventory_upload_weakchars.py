"""“布局自己会说话”新主线 R4 第一遍（功能确认，ADR-453）：导入文本页与薄弱字页盘点。

无需 Qt 的静态契约测试，分两组断言：

1. 状态机不断言文案：导入文本页（UploadTextPage + upload/ 全部组件）
   与薄弱字页（WeakCharsPage + weakchars/ 全部组件）的加载 / 空 / 错三种状态
   仍由状态属性驱动——第二遍删文字时这些条件必须原样保留。
2. 盘点 pin：盘点表中 verdict 为“删”或“改布局表达”的原文——
   导入文本页 8 条、薄弱字页 6 条，共 14 条；ADR-454（R4 第二遍）
   已全部删 / 改，消项断言在 INVENTORY_PINS_REMOVED_UPLOAD 与
   INVENTORY_PINS_REMOVED_WEAKCHARS。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES_DIR = REPO_ROOT / "src/qml/pages"
UPLOAD_DIR = REPO_ROOT / "src/qml/upload"
WEAKCHARS_DIR = REPO_ROOT / "src/qml/weakchars"

UPLOAD_PAGE = PAGES_DIR / "UploadTextPage.qml"
WEAKCHARS_PAGE = PAGES_DIR / "WeakCharsPage.qml"
TITLE_CARD = UPLOAD_DIR / "UploadTitleCard.qml"
CONTENT_CARD = UPLOAD_DIR / "UploadContentCard.qml"
CONTENT_AREA = UPLOAD_DIR / "UploadContentArea.qml"
PROGRESS = UPLOAD_DIR / "UploadProgressSection.qml"
ACTION_BAR = UPLOAD_DIR / "UploadActionBar.qml"
SUBMIT = UPLOAD_DIR / "UploadSubmitHandler.qml"
NOTIFIER = UPLOAD_DIR / "UploadNotifier.qml"
BRIDGE_SYNC = UPLOAD_DIR / "UploadBridgeSync.qml"
SORT_BAR = WEAKCHARS_DIR / "WeakCharsSortBar.qml"
WEIGHT_PANEL = WEAKCHARS_DIR / "WeakCharsWeightPanel.qml"
CHAR_CARD = WEAKCHARS_DIR / "WeakCharsCharCard.qml"
RELOADER = WEAKCHARS_DIR / "WeakCharsReloader.qml"
GENERATOR = WEAKCHARS_DIR / "WeakPracticeGenerator.qml"
BREAKDOWN = WEAKCHARS_DIR / "WeakPracticeBreakdown.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# 1a. 导入文本页：加载 / 空 / 错由状态属性驱动（断言状态，不断言文案）
# ---------------------------------------------------------------------------


def test_upload_page_composes_all_components():
    code = _code(_read(UPLOAD_PAGE))
    for component in (
        "UploadNotifier",
        "UploadTitleCard",
        "UploadContentCard",
        "UploadContentArea",
        "UploadSubmitHandler",
        "UploadProgressSection",
        "UploadActionBar",
        "UploadBridgeSync",
    ):
        assert component in code, f"missing {component}"
    assert 'title: qsTr("导入文本")' in code
    # 手动输入字数上限 10000 由页面持有、两处组件以绑定传入（内容显示区 +
    # 提交校验；内容卡 ADR-458 起不再接收，见 test_content_card_emits_import_request）。
    assert "property int maxContentLength: 10000" in code


def test_upload_submit_validation_order_and_dispatch():
    code = _code(_read(SUBMIT))
    # 三段校验顺序不可调换：标题空 → 无文件且无内容 → 手动输入超限。
    title_pos = code.index('validationFailed(qsTr("验证失败"), qsTr("请输入标题"))')
    empty_pos = code.index(
        'validationFailed(qsTr("验证失败"), qsTr("请选择文件或输入内容"))'
    )
    over_pos = code.index(
        'validationFailed(qsTr("验证失败"), qsTr("内容超出字数限制，请精简内容或使用文件导入"))'
    )
    assert title_pos < empty_pos < over_pos
    # 通过后按有无文件二选一分发，绝不双发。
    assert "if (hasFile) {" in code
    assert "uploadFromFileRequested(title, filePath);" in code
    assert "uploadFromTextRequested(title, contentText.trim());" in code
    # 超限判长取未 trim 的原文本（与原实现一致）。
    assert (
        "CodePointText.codePointCount(contentText) > maxContentLength" in code
    )  # ADR-690 码点口径


def test_upload_content_area_states():
    code = _code(_read(CONTENT_AREA))
    # 文件提示 + 预览框只在有文件时出现；手动输入区只在无文件时出现。
    assert 'visible: filePath !== ""' in code
    assert 'visible: filePath === ""' in code
    # 字数统计 N/上限常驻；上限由计数行自身变色承接（ADR-454：≥90%
    # 警告色、100% critical 色；两句上限提示已删）。
    assert (
        'text: CodePointText.codePointCount(contentArea.text) + "/" + maxContentLength'
        in code
    )  # ADR-690
    assert (
        "CodePointText.codePointCount(contentArea.text) >= maxContentLength * 0.9 ? Theme.currentTheme.colors.systemCautionColor"
        in code
    )
    assert (
        "CodePointText.codePointCount(contentArea.text) >= maxContentLength ? Theme.currentTheme.colors.systemCriticalColor"
        in code
    )
    assert "已达字数上限" not in code
    assert "即将达到字数上限" not in code
    # 截断只发信号，页面负责弹提示；截断后光标取 min(原光标, 上限）。
    assert "signal limitReached()" in code
    assert "cursorPosition = Math.min(cursorPos, text.length);" in code  # ADR-690


def test_upload_progress_and_action_bar_states():
    progress = _code(_read(PROGRESS))
    # 上传中：不确定进度条出现；按钮行始终顶到底部（填充不动）。
    assert "visible: root.uploading" in progress
    assert "indeterminate: true" in progress
    bar = _code(_read(ACTION_BAR))
    # 导入按钮上传中禁用（不消失）；取消 / 导入只发信号。
    assert "enabled: !uploading" in bar
    assert "signal cancelRequested()" in bar
    assert "signal uploadRequested()" in bar
    assert 'text: qsTr("取消")' in bar
    assert 'text: qsTr("导入")' in bar


def test_upload_bridge_sync_result_branches():
    code = _code(_read(UPLOAD_PAGE))
    # 上传结果先清 uploading 再按成败分支；成功清空三处输入。
    assert "uploadPage.uploading = false;" in code
    assert 'uploadNotifier.show(Severity.Success, qsTr("导入成功")' in code
    assert 'uploadNotifier.show(Severity.Error, qsTr("导入失败"), message);' in code
    # 文件回包按有无预览分支；无预览是错误，有预览写预览区。
    assert "contentArea.previewText = preview;" in code
    assert (
        'uploadNotifier.show(Severity.Error, qsTr("导入失败"), qsTr("无法读取文件内容"));'
        in code
    )


def test_upload_notifier_duration_rule():
    code = _code(_read(NOTIFIER))
    # 验证类错误停留较久（5000ms），其余 2500ms；规则收敛于此一处。
    assert "severity === Severity.Error ? 5000 : 2500" in code
    assert (
        "Window.window.appNotificationManager.show(severity, title, text, duration)"
        in code
    )


def test_upload_pages_keyboard_reachability_default():
    # 两页 + 全部组件均无 focusPolicy: NoFocus：标题框 / 内容区 /
    # 排序下拉 / 按钮默认进 Tab 链（第三遍再逐项核对焦点顺序）。
    for path in (
        UPLOAD_PAGE,
        TITLE_CARD,
        CONTENT_CARD,
        CONTENT_AREA,
        ACTION_BAR,
        PROGRESS,
        SUBMIT,
        NOTIFIER,
        BRIDGE_SYNC,
    ):
        assert "focusPolicy" not in _code(_read(path)), f"{path.name} 改了焦点策略"


# ---------------------------------------------------------------------------
# 1b. 薄弱字页：加载 / 空 / 错由状态属性驱动（断言状态，不断言文案）
# ---------------------------------------------------------------------------


def test_weakchars_page_composes_all_components():
    code = _code(_read(WEAKCHARS_PAGE))
    for component in (
        "WeakCharsReloader",
        "WeakCharsSortBar",
        "WeakCharsWeightPanel",
        "WeakPracticeGenerator",
        "WeakCharsCharCard",
    ):
        assert component in code, f"missing {component}"
    assert 'title: qsTr("薄弱字")' in code
    # 空态只在成功回包且模型为空时出现（ADR-629 三态门控）；激活时重载。
    assert "visible: weakCharsLoadStatus.showEmptyState" in code
    assert "weakCharsReloader.reload();" in code
    # 打字结束自动重载薄弱字。
    assert "function onTypingEnded()" in code


def test_weakchars_reloader_semantics():
    code = _code(_read(RELOADER))
    # 桥接为空静默不做；取前 10 条；weighted 时传权重对象否则传空对象。
    # ADR-725：桥接方法须为 function、sortBy 只认三档（异形回落
    # error_rate）、权重只认非数组对象，合法语义不变。
    assert 'if (bridge && typeof bridge.loadWeakChars === "function") {' in code
    assert "bridge.loadWeakChars(10, cleanSortBy, w);" in code
    assert 'var w = cleanSortBy === "weighted"' in code
    assert 'typeof sortWeights === "object"' in code


def test_weakchars_sort_bar_options():
    code = _code(_read(SORT_BAR))
    # 三档排序：错误率 / 错误次数 / 加权评分；索引由 sortBy 派生；
    # 切换且与当前值不同时才发信号。
    for option in (
        'ListElement { text: "按错误率"; value: "error_rate" }',
        'ListElement { text: "按错误次数"; value: "error_count" }',
        'ListElement { text: "加权评分"; value: "weighted" }',
    ):
        assert option in code, f"missing {option}"
    assert "if (newSort !== sortBy) {" in code
    # 权重面板只在加权评分时可见（页面绑定）。
    page = _code(_read(WEAKCHARS_PAGE))
    assert 'visible: weakCharsPage.sortBy === "weighted"' in page


def test_weakchars_weight_panel_models():
    code = _code(_read(WEIGHT_PANEL))
    # 三组权重下拉：模型 0~1 步进 0.1；初始索引 6/2/2。
    assert (
        code.count(
            'model: ["0", "0.1", "0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "1"]'
        )
        == 3
    )
    assert "currentIndex: 6" in code
    assert code.count("currentIndex: 2") == 2
    for label in ('qsTr("错误率")', 'qsTr("出现频率")', 'qsTr("错误次数")'):
        assert label in code, f"missing {label}"


def test_weakchars_char_card_thresholds():
    code = _code(_read(CHAR_CARD))
    # 错误率阈值 >20 严重、>10 注意；卡片高 72；进度条 0~100。
    assert "errorRate > 20" in code
    assert "errorRate > 10" in code
    assert "height: 72" in code
    assert "from: 0" in code
    assert "to: 100" in code
    assert "value: errorRate" in code
    # 总耗时展示在第二行错误率之后、lastSeen 之前（Phase 46-part1）。
    assert 'qsTr("总耗时 %1 ms")' in code
    assert "visible: lastSeen.length > 0" in code


def test_weak_practice_generator_states():
    code = _code(_read(GENERATOR))
    # 默认参数 10 字 / 每字 5 遍 / 每行 20 字 / 种子 -1（随机）。
    assert "property int practiceCharCount: 10" in code
    assert "property int repetitionsPerChar: 5" in code
    assert "property int lineLength: 20" in code
    assert "property int practiceSeed: -1" in code
    # 生成中置禁用、转圈，重复点击不重复发请求。
    assert "if (bridge && !generating) {" in code
    assert "generating = true;" in code
    assert "enabled: !root.generating" in code
    assert "running: root.generating" in code
    # 空材料清旧预览；失败只复位 generating 并记错误文案，不清旧预览。
    assert 'practiceText = "";' in code
    # ADR-725：失败文案只认非空 string（异形/空用通用文案兜底）并截断。
    assert 'if (typeof message !== "string" || !message)' in code
    assert 'message = qsTr("生成薄弱字练习失败，请重试")' in code
    assert "practiceError = message.slice(0, 2000);" in code
    # 开始练习先跳跟打页再调既有全文载入，不新增后端槽。
    assert "navigateToTyping();" in code
    assert (
        'bridge.loadFullText(practiceText, "weak_practice", qsTr("薄弱字练习"));'
        in code
    )
    # 复制成功切文案，下一轮生成或新材料落地时清零。
    assert 'text: root.materialCopied ? qsTr("已复制") : qsTr("复制材料")' in code
    # 过期横幅只在有材料且过期时出现；错误行只在有错误文案时出现。
    assert "visible: root.materialStale && root.hasMaterial" in code
    assert "visible: root.practiceError.length > 0" in code
    # 预览框只在有材料时出现。
    assert "visible: root.hasMaterial" in code


def test_weak_practice_breakdown_format():
    code = _code(_read(BREAKDOWN))
    # 无字时整体不可见，不占行高；明细按错误率降序、格式“字 错误率%×遍数遍”。
    assert "visible: chars.length > 0" in code
    assert 'return ch + " " + Math.round(rate) + "%×" + count + "遍";' in code
    assert '.join(" · ");' in code


def test_weakchars_pages_keyboard_reachability_default():
    for path in (
        WEAKCHARS_PAGE,
        SORT_BAR,
        WEIGHT_PANEL,
        CHAR_CARD,
        RELOADER,
        GENERATOR,
        BREAKDOWN,
    ):
        assert "focusPolicy" not in _code(_read(path)), f"{path.name} 改了焦点策略"


# ---------------------------------------------------------------------------
# 2. 盘点 pin（已删）：ADR-454 第二遍把 14 条原文逐条删 / 改，第二遍
#    收口时翻为消项断言——原文不得再出现在代码体里。
# ---------------------------------------------------------------------------


# 导入文本页 8 条：删 4（U1/U2/U6/U12 正文）+ 改布局表达 4（U3/U5/U8a/U8b）。
INVENTORY_PINS_REMOVED_UPLOAD = [
    ("U1", TITLE_CARD, "文本的显示名称"),
    ("U2", TITLE_CARD, "请输入文本标题"),
    ("U3", CONTENT_CARD, "文件导入无大小限制，手动输入限 "),
    ("U5", CONTENT_AREA, "已导入文件（仅显示前 20 行预览，上传时直接传输文件）"),
    ("U6", CONTENT_AREA, "请输入文本内容"),
    ("U8a", CONTENT_AREA, "已达字数上限，请精简内容或使用文件导入"),
    ("U8b", CONTENT_AREA, "即将达到字数上限"),
    ("U12", UPLOAD_PAGE, "已显示前 20 行预览，上传时直接传输文件"),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS_REMOVED_UPLOAD)
def test_inventory_pin_removed_upload(item_id, path, needle):
    """ADR-454 盘点 pin（已删）：导入文本页 8 条原文已不在代码体。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（ADR-454 应已删）"
    )


# 薄弱字页 6 条：删 4（W1 后半句/W6/W14a/W14c）+ 改布局表达 2（W9 定义句/W11）。
INVENTORY_PINS_REMOVED_WEAKCHARS = [
    ("W1", WEAKCHARS_PAGE, "开始打字练习吧！"),
    ("W6", BREAKDOWN, "逐字明细"),
    ("W9", GENERATOR, "同一种子生成顺序相同"),
    ("W11", GENERATOR, "开启后错得越多的字练得越多，遍数在基准的一半到一倍间缩放"),
    ("W14a", GENERATOR, "正在生成…"),
    ("W14c", GENERATOR, "按当前排序取前 "),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS_REMOVED_WEAKCHARS)
def test_inventory_pin_removed_weakchars(item_id, path, needle):
    """ADR-454 盘点 pin（已删）：薄弱字页 6 条原文已不在代码体。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（ADR-454 应已删）"
    )


def test_inventory_pin_count_matches_adr453():
    """pin 数与 ADR-453 盘点表一致：导入文本页 8 条 + 薄弱字页 6 条 = 14 条。"""
    assert len(INVENTORY_PINS_REMOVED_UPLOAD) == 8
    assert len(INVENTORY_PINS_REMOVED_WEAKCHARS) == 6
    assert (
        len(INVENTORY_PINS_REMOVED_UPLOAD) + len(INVENTORY_PINS_REMOVED_WEAKCHARS) == 14
    )


def test_pass2_layout_expressions_carry_information():
    """ADR-454 改布局表达的承接点：删掉的文字由布局本身接住。"""
    content_area = _code(_read(CONTENT_AREA))
    # U5：文件提示行改只放文件名（basename，组件内取，不新增桥接）。
    assert "filePath.split(/[/\\\\]/).pop()" in content_area
    # U3：内容卡 description 整体删，上限由计数行表达。
    assert "description:" not in _code(_read(CONTENT_CARD))
    # W1：空态只剩前半句状态词。
    assert 'text: qsTr("暂无薄弱字记录")' in _code(_read(WEAKCHARS_PAGE))
    generator = _code(_read(GENERATOR))
    # W9：定义句删，只留短状态词。
    assert 'qsTr("固定种子 %1").arg(root.practiceSeed)' in generator
    # W11：说明缩成短公式行（同 S48）。
    assert 'qsTr("遍数 = 基准 × 0.5～1，错得越多越接近 1 倍")' in generator
    # W14a/W14c：状态行只在有材料且不在生成时出现，其余时间空着。
    assert "visible: root.hasMaterial && !root.generating" in generator
