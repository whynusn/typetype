"""薄弱字练习材料生成器 QML 入口测试（Phase 5-part2）。

无需 Qt 的静态接口交叉检查：Phase 5-part1 只落地了后端链路
（ADR-120），QML 入口留待本轮。本轮新建 weakchars/
WeakPracticeGenerator.qml，WeakCharsPage 只做实例化、输入供给
与 weakPracticeGenerated 接线。

关键语义：
- 生成：取前 practiceCharCount 个薄弱字、每字 repetitionsPerChar 遍、
  每行 lineLength 字（默认值 10 / 5 / 20，与 part2 固定值一致），
  weighted 时传权重对象否则传空对象（与 WeakCharsReloader.reload()
  的参数规则一致）；进行中置 generating、按钮禁用，重复点击不重复
  发请求；结果经 receiveMaterial(data) 落地，空材料清旧预览；
- 参数面板（part3）：三组 SpinBox 直写上述三个属性，范围分别为
  1–50 / 1–20 / 5–100；参数持久化（part5）：创建时经桥接读回
  config.json 的 weak_practice 段，变更时经桥接写回，无存量配置
  时读回默认值；
- 种子控制（part6）：practiceSeed 为 -1 时每次随机、>= 0 时固定种子
  （同一种子同字集恒得同一材料），种子输入框（0–999999）改值即选
  固定种子，模式按钮在随机 / 固定间切换，种子本身参与持久化，
  QML 传 -1、Bridge 在槽边界翻译为后端 None；状态行明示当前预览
  所用的种子模式（失败不覆盖旧预览的种子说明）；
- 失败路径（part4）：Worker 失败经 Adapter weakPracticeFailed -> Bridge
  转发 -> 页面 Connections -> 生成器 receiveFailure，复位 generating
  并展示错误文案，不清旧预览；下一轮生成或成功落地清掉文案；
- 材料过期（part7）：参数 / 排序 / 种子变更后旧预览标 materialStale
  并出黄字横幅提示重新生成，开始练习不拦截；权重原地变异由页面
  onWeightChanged 直调 markMaterialStale() 补标记；生成途中改参数
  由落地 pending 快照比对判定，失败不碰过期标志；
- 载入：复用既有全文载入路径，不新增后端槽——先跳跟打页
  （与载文中心“先进入打字页再载文”顺序一致），再调
  loadFullText(practiceText, "weak_practice", "薄弱字练习")；
- 页面预算：WeakCharsPage 仍在预算内（ADR-725 形状守卫后 133 行），
  且页面不定义根级具名函数、不直接调 generateWeakPractice /
  loadFullText（本体在组件内）。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WEAK_DIR = REPO_ROOT / "src/qml/weakchars"
PAGE = REPO_ROOT / "src/qml/pages/WeakCharsPage.qml"
GENERATOR = WEAK_DIR / "WeakPracticeGenerator.qml"
QMLDIR = WEAK_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert GENERATOR.is_file(), "missing WeakPracticeGenerator.qml"
    qmldir = _read(QMLDIR)
    assert "module weakchars" in qmldir
    assert re.search(
        r"^WeakPracticeGenerator 254\.0 WeakPracticeGenerator\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for WeakPracticeGenerator"


def test_generator_holds_generate_body():
    code = _code(_read(GENERATOR))
    assert "ColumnLayout {" in code
    assert "property var bridge: null" in code
    assert 'property string sortBy: "error_rate"' in code
    assert "property var sortWeights" in code
    assert "property string practiceText" in code
    assert "property bool generating" in code
    assert "property bool hasMaterial: practiceText.length > 0" in code
    assert "property int practiceCharCount: 10" in code
    assert "property int repetitionsPerChar: 5" in code
    assert "property int lineLength: 20" in code
    assert "property int practiceSeed: -1" in code
    assert "property int seedDraft: 0" in code
    assert "function generate() {" in code
    assert "if (bridge && !generating) {" in code
    assert "generating = true;" in code
    assert 'var w = sortBy === "weighted" ? sortWeights : {}' in code
    assert (
        "bridge.generateWeakPractice(practiceCharCount, sortBy, w, "
        "repetitionsPerChar, lineLength, practiceSeed, weightedRepetitions);" in code
    )
    assert 'text: qsTr("生成薄弱字练习")' in code
    assert "enabled: !root.generating" in code


def test_generator_holds_receive_and_launch_body():
    code = _code(_read(GENERATOR))
    assert "function receiveMaterial(data) {" in code
    assert "generating = false;" in code
    assert 'practiceText = data.text || ""' in code
    assert "practiceChars = data.chars || []" in code
    assert "totalChars = data.totalChars || 0" in code
    assert "usedSeed = pendingSeed;" in code
    assert "function startPractice() {" in code
    assert "if (bridge && practiceText.length > 0) {" in code
    assert "navigateToTyping();" in code
    assert 'bridge.loadFullText(practiceText, "weak_practice"' in code
    assert "function navigateToTyping() {" in code
    assert 'Qt.resolvedUrl("../pages/TypingPage.qml")' in code
    assert 'text: qsTr("开始练习")' in code
    assert "enabled: root.hasMaterial" in code
    assert "visible: root.hasMaterial" in code
    for forbidden in (
        "appBridge",
        "weakCharsPage",
        "weakCharsModel",
        "sortModeModel",
    ):
        assert forbidden not in code, f"generator must not reference {forbidden}"


def test_generator_parameter_panel():
    code = _code(_read(GENERATOR))
    for label, prop, frm, to in (
        ("字数", "practiceCharCount", 1, 50),
        ("每字遍数", "repetitionsPerChar", 1, 20),
        ("每行字数", "lineLength", 5, 100),
    ):
        assert f'text: qsTr("{label}")' in code
        assert f"onValueChanged: root.{prop} = value" in code
        assert f"value: root.{prop}" in code
    assert "from: 1\n" in code and "to: 50" in code
    assert "to: 20" in code and "to: 100" in code
    assert "stepSize: 5" in code
    # 参数持久化（part5）：变更经桥接写回，页面仍不持有参数属性。
    assert "bridge.setWeakPracticeParams(" in code
    page_code = _code(_read(PAGE))
    for prop in ("practiceCharCount", "repetitionsPerChar", "lineLength"):
        assert prop not in page_code, "参数属性只属于生成器组件，不上浮到页面"
    # W14c（ADR-454 已删）：无材料状态行删，状态行无材料时空着；
    # 状态行只在有材料且不在生成时出现（同 S12）。
    assert 'qsTr("按当前排序取前 %1 个薄弱字，每字练 %2 遍")' not in code
    assert "visible: root.hasMaterial && !root.generating" in code


def test_page_only_wires_generator():
    code = _code(_read(PAGE))
    assert "WeakPracticeGenerator {" in code
    assert "id: weakPracticeGenerator" in code
    assert "bridge: appBridge" in code
    assert "sortBy: weakCharsPage.sortBy" in code
    assert "sortWeights: weakCharsPage.sortWeights" in code
    assert "function onWeakPracticeGenerated(data) {" in code
    assert "weakPracticeGenerator.receiveMaterial(data)" in code
    # 本体在组件内：页面不直接调后端槽、不定义根级具名函数。
    assert "generateWeakPractice(" not in code
    assert "loadFullText(" not in code
    assert "receiveMaterial(" not in code.replace(
        "weakPracticeGenerator.receiveMaterial(data)", ""
    )
    root_functions = [
        line.strip()
        for line in code.splitlines()
        if re.match(r"^    function [A-Za-z_]", line)
    ]
    assert root_functions == [], (
        f"page still defines root-level named functions: {root_functions}"
    )


def test_generator_failure_path_resets_and_reports():
    # Phase 5-part4：失败信号链 Adapter -> Bridge -> 页面 Connections ->
    # 生成器 receiveFailure；失败只复位 generating 并记文案，不清旧预览。
    adapter = _read(
        REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
    )
    assert "weakPracticeFailed = Signal(str)" in adapter
    assert "self.weakPracticeFailed.emit(bounded or" in adapter  # ADR-717 有界文案
    bridge = _read(REPO_ROOT / "src/backend/presentation/bridge.py")
    assert "weakPracticeFailed = Signal(str)" in bridge
    assert "self._char_stats_adapter.weakPracticeFailed.connect(" in bridge
    assert "self.weakPracticeFailed.emit" in bridge
    code = _code(_read(GENERATOR))
    assert 'property string practiceError: ""' in code
    assert "function receiveFailure(message) {" in code
    assert "generating = false;" in code
    assert "practiceError = message" in code
    assert (
        "practiceText"
        not in code.split("function receiveFailure(message) {")[1].split("}")[0]
    )
    assert "visible: root.practiceError.length > 0" in code
    assert "systemCriticalColor" in code
    # 新一轮生成与成功落地清掉旧错误文案。
    assert 'generating = true;\n            practiceError = "";' in code
    page_code = _code(_read(PAGE))
    assert "onWeakPracticeFailed(message)" in page_code
    assert "weakPracticeGenerator.receiveFailure(message)" in page_code
    assert "receiveFailure(" not in page_code.replace(
        "weakPracticeGenerator.receiveFailure(message)", ""
    )


def test_page_stays_within_phase4_budget():
    count = len(_read(PAGE).splitlines())
    # ADR-725 形状守卫使页面增至 133 行，预算调至当前行数。
    assert count <= 133, f"WeakCharsPage {count} 行 > 预算 133 行"


def test_generator_params_persist_and_restore():
    # Phase 5-part5：创建时读回、变更时写回；读回批量赋值期间抑制
    # 写回，避免一次启动连写三次中间值；无桥接时两路均静默返回。
    code = _code(_read(GENERATOR))
    assert "property bool _restoringParams: false" in code
    assert "function loadPersistedParams() {" in code
    assert "if (!bridge)" in code
    assert "bridge.getWeakPracticeParams()" in code
    assert "_restoringParams = true;" in code
    assert "practiceCharCount = p.charCount;" in code
    assert "repetitionsPerChar = p.repetitionsPerChar;" in code
    assert "lineLength = p.lineLength;" in code
    assert "practiceSeed = p.seed;" in code
    # seedDraft 是编辑缓冲：随机模式（seed=-1）不覆盖（ADR-725 回归守卫）
    assert "if (p.seed >= 0)" in code
    assert "seedDraft = p.seed;" in code
    assert "weightedRepetitions = p.weightedRepetitions;" in code
    assert "_restoringParams = false;" in code
    assert "function persistParams() {" in code
    assert (
        "bridge.setWeakPracticeParams(practiceCharCount, repetitionsPerChar, lineLength, practiceSeed, weightedRepetitions);"
        in code
    )
    assert "onPracticeCharCountChanged:" in code
    assert "onRepetitionsPerCharChanged:" in code
    assert "onLineLengthChanged:" in code
    assert "onPracticeSeedChanged:" in code
    assert "onWeightedRepetitionsChanged:" in code
    # Phase 5-part7 起：参数处理器在写回之外兼记过期（见
    # test_generator_material_stale_marking），故为带 noteParamChanged
    # 的复合形态，不再是单句 persistParams()；part9 起共五组。
    assert (
        code.count("if (!_restoringParams) { persistParams(); noteParamChanged(); }")
        == 5
    )
    assert "Component.onCompleted: loadPersistedParams()" in code
    # 页面零改动：接线与预算测试已覆盖，参数属性仍不上浮页面。
    page_code = _code(_read(PAGE))
    for token in ("getWeakPracticeParams", "setWeakPracticeParams", "persistParams"):
        assert token not in page_code, "参数持久化本体在组件内，不在页面"
    for prop in ("practiceSeed", "seedDraft", "usedSeed"):
        assert prop not in page_code, "种子属性只属于生成器组件，不上浮到页面"


def test_generator_seed_control():
    # Phase 5-part6：种子输入框 + 模式切换按钮 + 状态行种子说明；
    # 输入框改值即选固定种子，按钮在随机 / 固定间切换（固定时沿用
    # 输入框的 seedDraft），生成时记 pendingSeed、落地时记 usedSeed。
    code = _code(_read(GENERATOR))
    assert "property int practiceSeed: -1" in code
    assert "property int seedDraft: 0" in code
    assert "property int pendingSeed: -1" in code
    assert "property int usedSeed: -1" in code
    assert "pendingSeed = practiceSeed;" in code
    assert "usedSeed = pendingSeed;" in code
    assert 'text: qsTr("种子")' in code
    assert "value: root.seedDraft" in code
    assert "from: 0" in code
    assert "to: 999999" in code
    assert (
        "onValueChanged: { root.seedDraft = value; root.practiceSeed = value }" in code
    )
    assert 'text: root.practiceSeed >= 0 ? qsTr("随机顺序") : qsTr("固定顺序")' in code
    assert (
        "onClicked: root.practiceSeed = root.practiceSeed >= 0 ? -1 : root.seedDraft"
        in code
    )
    # W9（ADR-454）：定义句删，只留短状态词「固定种子 N」。
    assert 'qsTr("固定种子 %1").arg(root.practiceSeed)' in code
    assert "同一种子生成顺序相同" not in code
    assert 'qsTr("每次随机顺序")' in code
    assert 'qsTr(" · 固定种子 %1")' in code
    assert 'qsTr(" · 随机顺序")' in code
    # W14c 的无材料分支已删，「· 每次随机」只在该分支出现，随之消失。
    assert 'qsTr(" · 每次随机")' not in code


def test_generator_material_stale_marking():
    # Phase 5-part7：材料过期提示——参数 / 排序 / 种子变更后旧预览标
    # 过期并出黄字横幅，权重原地变异由页面直调补标记；开始练习不
    # 拦截旧材料；失败不碰过期标志；生成途中改参数由落地 pending
    # 比对判定，改回原值不误标。
    code = _code(_read(GENERATOR))
    # 快照属性与过期标志。
    assert "property bool materialStale: false" in code
    assert "property bool _weightsStalePending: false" in code
    assert "property int pendingCharCount: 10" in code
    assert "property int pendingRepetitions: 5" in code
    assert "property int pendingLineLength: 20" in code
    assert 'property string pendingSortBy: "error_rate"' in code
    assert "property int usedCharCount: 10" in code
    assert "property int usedRepetitions: 5" in code
    assert "property int usedLineLength: 20" in code
    assert 'property string usedSortBy: "error_rate"' in code
    # generate() 记请求快照、清过期与待处理权重标志。
    assert "pendingCharCount = practiceCharCount;" in code
    assert "pendingRepetitions = repetitionsPerChar;" in code
    assert "pendingLineLength = lineLength;" in code
    assert "pendingSortBy = sortBy;" in code
    assert "materialStale = false;" in code
    assert "_weightsStalePending = false;" in code
    # receiveMaterial() 记落地快照并按 pending 比对判定过期。
    assert "usedCharCount = pendingCharCount;" in code
    assert "usedRepetitions = pendingRepetitions;" in code
    assert "usedLineLength = pendingLineLength;" in code
    assert "usedSortBy = pendingSortBy;" in code
    assert "practiceCharCount !== pendingCharCount" in code
    assert "repetitionsPerChar !== pendingRepetitions" in code
    assert "lineLength !== pendingLineLength" in code
    assert "sortBy !== pendingSortBy" in code
    assert "practiceSeed !== pendingSeed" in code
    assert "|| _weightsStalePending" in code
    # 参数 / 排序变更处理器与权重补标记函数。
    assert "onSortByChanged: { noteParamChanged(); }" in code
    assert "function noteParamChanged() {" in code
    assert "if (root.hasMaterial && !root.generating)" in code
    assert "function markMaterialStale() {" in code
    assert "if (root.hasMaterial)" in code
    assert "if (root.generating)" in code
    # 失败路径不碰过期标志：receiveFailure 体内无 materialStale。
    failure_body = code.split("function receiveFailure(message) {")[1]
    failure_body = failure_body.split("function navigateToTyping()")[0]
    assert "materialStale" not in failure_body
    assert "_weightsStalePending" not in failure_body
    # 过期横幅：有材料且过期时可见，黄字（caution）提示重新生成。
    assert "visible: root.materialStale && root.hasMaterial" in code
    assert "systemCautionColor" in code
    assert 'qsTr("参数或排序已变更，当前预览为旧参数生成，请重新生成")' in code
    # 旧材料仍可开始练习：开始按钮只守 hasMaterial，不守过期标志。
    assert "enabled: root.hasMaterial" in code
    # 页面：权重变更直调补标记，页面仍在预算内、无根级具名函数。
    page_code = _code(_read(PAGE))
    assert "weakPracticeGenerator.markMaterialStale()" in page_code
    assert "weakCharsReloader.reload()" in page_code
    # ADR-725 形状守卫后预算 133 行（当前行数）。
    assert len(_read(PAGE).splitlines()) <= 133
    root_functions = [
        line.strip()
        for line in page_code.splitlines()
        if re.match(r"^    function [A-Za-z_]", line)
    ]
    assert root_functions == []
    for prop in ("materialStale", "pendingCharCount", "usedCharCount"):
        assert prop not in page_code, "过期状态只属于生成器组件，不上浮到页面"


def test_generator_material_copy():
    # Phase 5-part8：练习材料复制——经既有 Bridge copyToClipboard 槽，
    # 不新增后端槽；复制按钮只守 hasMaterial，复制成功后文案切为
    # “已复制”，下一轮生成或新材料落地时清零，失败不碰该标志。
    code = _code(_read(GENERATOR))
    assert "property bool materialCopied: false" in code
    assert "function copyMaterial() {" in code
    copy_body = code.split("function copyMaterial() {")[1].split("\n    }", 1)[0]
    assert "if (bridge && practiceText.length > 0) {" in copy_body
    # ADR-639：已复制状态只认复制真落地，不再无条件置真。
    assert "materialCopied = bridge.copyToClipboard(practiceText);" in copy_body
    # 复制按钮：文案随已复制状态切换，只守 hasMaterial（生成途中仍可
    # 复制旧预览），不守过期标志。
    assert 'text: root.materialCopied ? qsTr("已复制") : qsTr("复制材料")' in code
    assert "onClicked: root.copyMaterial()" in code
    # 清零点：generate() 与 receiveMaterial() 顶部清零；失败体不碰标志。
    generate_body = code.split("function generate() {")[1].split(
        "function receiveMaterial"
    )[0]
    assert "materialCopied = false;" in generate_body
    receive_body = code.split("function receiveMaterial(data) {")[1].split(
        "function receiveFailure"
    )[0]
    assert "materialCopied = false;" in receive_body
    failure_body = code.split("function receiveFailure(message) {")[1]
    failure_body = failure_body.split("function navigateToTyping()")[0]
    assert "materialCopied" not in failure_body
    # 复制不改过期 / 错误语义：复制体不碰 materialStale 与 practiceError。
    assert "materialStale" not in copy_body
    assert "practiceError" not in copy_body
    # 页面零改动：不持有复制状态与复制调用，仍在预算内。
    page_code = _code(_read(PAGE))
    assert "materialCopied" not in page_code
    assert "copyMaterial" not in page_code
    assert "copyToClipboard" not in page_code
    # ADR-725 形状守卫后预算 133 行（当前行数）。
    assert len(_read(PAGE).splitlines()) <= 133


def test_generator_weighted_repetitions():
    # Phase 5-part9：按错误率加权遍数——开关直写 weightedRepetitions
    # 属性，generate() 七参透传、持久化五参写回、过期判定与种子同款
    # pending / used 快照，状态行明示当前预览是否加权；页面零改动。
    code = _code(_read(GENERATOR))
    assert "property bool weightedRepetitions: false" in code
    assert "property bool pendingWeighted: false" in code
    assert "property bool usedWeighted: false" in code
    assert "pendingWeighted = weightedRepetitions;" in code
    assert "usedWeighted = pendingWeighted;" in code
    assert "weightedRepetitions !== pendingWeighted" in code
    # 开关行：Switch 直写属性 + 标签 + 缩放说明。
    assert "checked: root.weightedRepetitions" in code
    assert "onCheckedChanged: root.weightedRepetitions = checked" in code
    assert 'qsTr("按错误率加权遍数")' in code
    # W11（ADR-454）：说明缩成短公式行，同 S48。
    assert 'qsTr("遍数 = 基准 × 0.5～1，错得越多越接近 1 倍")' in code
    assert "开启后错得越多的字练得越多" not in code
    # 状态行：有材料时展示落地快照的加权模式；无材料分支已删（W14c），
    # 其「· 按错误率加权 / · 每字等遍」随之消失。
    assert 'qsTr(" · 加权遍数")' in code
    assert 'qsTr(" · 等遍数")' in code
    assert 'qsTr(" · 按错误率加权")' not in code
    assert 'qsTr(" · 每字等遍")' not in code
    # 加权开关变更不碰复制 / 失败语义：复制体与失败体均无该属性。
    copy_body = code.split("function copyMaterial() {")[1].split("\n    }", 1)[0]
    assert "weightedRepetitions" not in copy_body
    failure_body = code.split("function receiveFailure(message) {")[1]
    failure_body = failure_body.split("function navigateToTyping()")[0]
    assert "weightedRepetitions" not in failure_body
    assert "pendingWeighted" not in failure_body
    # 页面零改动：不持有加权属性与开关调用，仍在预算内。
    page_code = _code(_read(PAGE))
    for token in ("weightedRepetitions", "pendingWeighted", "usedWeighted"):
        assert token not in page_code, "加权状态只属于生成器组件，不上浮到页面"
    # ADR-725 形状守卫后预算 133 行（当前行数）。
    assert len(_read(PAGE).splitlines()) <= 133
