"""订阅 tag 钉扎 UI 控件接口测试（D2-part2，D2 收口）。

无需 Qt 的静态接口交叉检查：Bridge 必须把 ``setRepoPinnedRef`` 槽位
暴露给 QML（D2-part1 只落了 RegistryAdapter 槽位，QML 调不到）；
RepoConfigDialog 是钉扎的唯一写入口——展示当前钉扎值、输入新 tag、
“更新到新 tag”/清除钉扎、失败文案、不可钉扎地址不给输入框
（ADR-441：状态词「跟随默认分支」+ 无钉扎入口即说明）；
SubscriptionsDialog 每行展示 pinned_ref 徽章（改钉仍走「管理」弹窗）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖，file:// 订阅的不可钉扎提示由场景
app-open-library-subscriptions 在真机上断言。
"""

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/registry_adapter.py"
REPO_CONFIG = REPO_ROOT / "src/qml/components/RepoConfigDialog.qml"
SUBSCRIPTIONS = REPO_ROOT / "src/qml/components/SubscriptionsDialog.qml"
SCENARIO = REPO_ROOT / "tools/ui_probe/scenarios/app_open_library_subscriptions.yaml"
PINNING = REPO_ROOT / "src/backend/ott_sdk/pinning.py"
PIN_FORMAT_SCENARIO = (
    REPO_ROOT / "tools/ui_probe/scenarios/component_repo_config_pinning_format.yaml"
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_bridge_exposes_set_repo_pinned_ref_slot():
    code = _read(BRIDGE)
    assert re.search(
        r"@Slot\(str, str\)\s+def setRepoPinnedRef\(self, url: str, ref: str\)",
        code,
    ), "Bridge 缺少 setRepoPinnedRef(str, str) 槽位"
    assert "self._registry_adapter.setRepoPinnedRef(url, ref)" in code
    # 适配器侧槽位仍在（D2-part1），Bridge 只是薄转发，不另立逻辑。
    assert "def setRepoPinnedRef(self, url: str, ref: str)" in _read(ADAPTER)


def test_repo_config_dialog_has_pinning_controls():
    code = _code(_read(REPO_CONFIG))
    # 当前钉扎值展示 + 可钉扎判定（仅 raw.githubusercontent.com）。
    assert "pinned_ref" in code
    assert "raw.githubusercontent.com" in code
    assert "已钉扎 @" in code and "跟随默认分支" in code
    # 输入框 + 钉扎/更新按钮 + 清除钉扎按钮（objectName 供场景断言）。
    assert 'objectName: "pinRefField"' in code
    assert 'objectName: "pinRefApplyButton"' in code
    assert 'objectName: "pinRefClearButton"' in code
    assert "钉扎到该 tag" in code and "更新到该 tag" in code
    assert "清除钉扎" in code
    # 写入口唯一：经 Bridge.setRepoPinnedRef，空 ref = 清除。
    assert "appBridge.setRepoPinnedRef(root.repoUrl, ref)" in code
    assert 'appBridge.setRepoPinnedRef(root.repoUrl, "")' in code
    # 失败文案：非法 ref / 地址不支持钉扎经 reposLoadFailed 回写展示，
    # 成功刷新摘要后清除；空输入本地拦截，不调后端。
    assert "onReposLoadFailed" in code
    assert "_pinError" in code
    assert "请输入要钉扎的 tag" in code
    # 输入框与摘要回写互不打断：用户正在输入时不覆盖。
    assert "!pinRefInput.activeFocus" in code
    # 不可钉扎地址不给输入框（ADR-441：H8 人话说明句已删，状态词
    # 「跟随默认分支」+ 无钉扎入口即说明不可钉，截图复核）。
    assert "只有地址是 raw.githubusercontent.com 开头的订阅才能钉版本" not in code
    assert "visible: root._pinnable" in code
    assert "visible: !root._pinnable" not in code


def test_subscriptions_dialog_shows_pinned_ref_badge():
    code = _code(_read(SUBSCRIPTIONS))
    # 行属性透传摘要 pinned_ref（ui-probe 可按行断言）。
    assert "readonly property string pinnedRef:" in code
    assert (
        'typeof modelData.pinned_ref === "string" ? modelData.pinned_ref : ""' in code
    )
    # 钉扎徽章：有钉扎才显示，文案带 @ref；无钉扎的行不占位。
    assert 'objectName: "subscriptionPinBadge"' in code
    assert "钉扎 @%1" in code
    assert "visible: row.pinnedRef" in code
    # 列表只展示：改钉仍走「管理」弹窗，不在此调写操作。
    assert "setRepoPinnedRef(" not in code
    # 既有状态文案单一事实源不动（场景按 statusText 断言）。
    assert "readonly property string statusText: root.statusText(modelData)" in code


def test_scenario_covers_unpinnable_subscription():
    scenario = _read(SCENARIO)
    # 真机场景：打开 file:// 订阅的管理弹窗，断言不可钉扎状态——
    # 钉扎输入框不可见 + 状态词「跟随默认分支」（ADR-441 已删说明文案，
    # R5：断言状态不断言文案），Escape 关闭后继续跑原有“无新增 QML
    # 噪声”断言。
    assert "subscriptionManageButton" in scenario
    assert "pinRefField" in scenario
    assert "跟随默认分支" in scenario
    assert "不支持 tag 钉扎" not in scenario
    assert "key: Escape" in scenario


def test_repo_config_dialog_pinning_format_validation_h7():
    """HCI H7（ADR-431，退化方案）：钉扎即时格式校验 + Releases 指引。

    后端无“列出某订阅可用 tag”的接口（附录项 3 已核实：ott_sdk 只有
    内容条目的 tags，没有 git tag 列表能力），故不做 tag 下拉；钉扎
    仍为自由文本，格式在前端即时拦、非法不调后端，并给 Releases 指引。
    """
    code = _code(_read(REPO_CONFIG))
    # 对话框根 objectName，供 ui-probe 场景锚定。
    assert 'objectName: "repoConfigDialog"' in code
    # 即时校验函数与状态：输入时重算，红字行在输入框下方。
    assert "function _pinFormatErrorFor(ref)" in code
    assert "property string _pinFormatError" in code
    assert 'objectName: "pinRefFormatErrorText"' in code
    assert '_pinFormatError !== ""' in code
    # 输入即校验：改到合法即清红字；换了输入，上次后端失败红字失效。
    assert "_pinFormatErrorFor(pinRefInput.text.trim())" in code
    assert "onTextChanged" in code
    # 校验口径与后端 is_valid_repo_ref 一致（单段 git ref）：长度上限、
    # 首尾禁字符、斜杠、空白、禁用子串——分支名与短 SHA 不误拦。
    assert "ref.length > 128" in code
    assert '"tag 太长了，最多 128 个字符"' in code
    assert '"tag 不能以 - 或 . 开头"' in code
    assert '"tag 不能以 . 或 .lock 结尾"' in code
    assert '"tag 是一段名字，不能含 /' in code
    assert '"tag 里不能有空格"' in code
    assert r'"tag 里不能含 .. ~ ^ : ? * [ \\ @{ # % 这些字符"' in code  # ADR-724
    # 提交守卫：格式非法写红字返回，setRepoPinnedRef 在守卫之后才调到。
    apply_start = code.index("function _applyPin()")
    clear_start = code.index("function _clearPin()")
    apply_body = code[apply_start:clear_start]
    assert '_pinFormatError !== ""' in apply_body
    assert apply_body.index('_pinFormatError !== ""') < apply_body.index(
        "appBridge.setRepoPinnedRef(root.repoUrl, ref)"
    )
    assert "_pinError = root._pinFormatError" in apply_body
    # Releases 指引：由订阅地址派生 github.com/<owner>/<repo>/releases，
    # 点按钮走系统浏览器打开（与 WenlaiSection 同款 Qt.openUrlExternally）。
    # ADR-441：问句与说明已删，链接本身做成独立行内按钮（文字只剩动作本身）。
    assert "_releasesUrl" in code
    assert "github.com" in code and "/releases" in code
    assert "Qt.openUrlExternally" in code
    assert 'objectName: "pinRefReleasesButton"' in code
    assert "pinRefReleasesHint" not in code
    assert "不知道该填哪个 tag" not in code
    assert 'qsTr("查看 Releases 里的可用版本")' in code
    # 钉扎语义小字已删（ADR-441 E25）：语义由「已钉扎 @x」状态词 +
    # 钉扎 / 更新 / 清除三按钮并存表达。
    assert "钉住后，这个订阅只用你钉住的版本的内容" not in code


def test_pinning_format_forbidden_list_matches_backend():
    """QML 即时校验的禁用子串表与后端 is_valid_repo_ref 同源，防漂移。"""
    qml = _read(REPO_CONFIG)
    match = re.search(r"var bad = \[(.*?)\]", qml, flags=re.DOTALL)
    assert match, "QML 钉扎校验缺少 bad 禁用子串表"
    qml_items = {
        item.encode().decode("unicode_escape")
        for item in re.findall(r'"((?:\\.|[^"\\])*)"', match.group(1))
    }
    backend = _read(PINNING)
    backend_match = re.search(
        r"_FORBIDDEN_SUBSTRINGS = \((.*?)\)", backend, flags=re.DOTALL
    )
    assert backend_match, "后端 pinning.py 缺少 _FORBIDDEN_SUBSTRINGS"
    backend_items = set(ast.literal_eval(f"({backend_match.group(1)})"))
    assert qml_items == backend_items, (
        f"QML 与后端禁用子串表不一致：QML 多 {qml_items - backend_items}，"
        f"后端多 {backend_items - qml_items}"
    )


def test_scenario_covers_pinning_format_validation():
    scenario = _read(PIN_FORMAT_SCENARIO)
    # 组件场景：非法格式（斜杠 / 双点）各一路即时红字 + 点钉扎记红字；
    # 合法 tag（v1.2.3 / 分支名 / 短 SHA）放行；空输入原有拦截仍在；
    # Releases 链接由订阅地址派生。
    assert "component-repo-config-pinning-format" in scenario
    assert "repoConfigDialog" in scenario
    assert "feature/x" in scenario
    assert "v1..2" in scenario
    assert "v1.2.3" in scenario
    assert "github.com/owner/repo/releases" in scenario
    assert "_applyPin" in scenario
    assert "请输入要钉扎的 tag" in scenario
    assert "no_new_messages" in scenario
