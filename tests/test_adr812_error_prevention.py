"""ADR-812：错误预防/识别收口（WCAG 3.3.4/3.3.1）。

盘点实证（全仓破坏性动作）：
- 已有确认：删除订阅（RepoConfigDialog 确认弹窗）、删除本地文章
  （HubDeleteArticleDialog）、按日明细删除/恢复/导入（预览 + 确认）。
- 唯一漏网：删除阅读字体——行内按钮与 Delete 键都直调 removeFont，
  后端 unlink 本机字体文件（含同主干双份，ADR-686），不可撤销，
  单击/单键即删。行内删除按钮 Accessible.name 还是多行同名的
  「删除此字体」，ToolTip visible 用裸 hovered（作用域解析不到，
  探针 ReferenceError，提示从未显示）。
- 可逆例外（不确认，理由记 ADR-812）：退出登录（可重登）、清除
  固定 tag/信任拒绝（可重固定/重信任）、重置键盘自动检测、
  清除刷新覆盖——后果可逆，确认只添摩擦。
- 错误识别漏网：晴发文登录错误行是命令式赋值 + visible 切换，
  ADR-808 的 38 处清单漏了它，读屏用户提交后不知为何失败。

决策：字体删除改走嵌套确认弹窗（RepoConfigDialog 同款：modal、
Ok|Cancel、打开获焦、Esc 关、取消焦点回列表）；两条入口统一经
_requestDeleteFont；删除按钮读屏名带字体标签；ToolTip 改
parent.hovered；登录错误行补 announceOnChange Assertive，隐藏/
重开清文案保证同句错误再现仍播。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


FONT = "src/qml/settings/FontManagerDialog.qml"
WENLAI = "src/qml/settings/WenlaiSection.qml"


def test_font_delete_only_from_confirm_accept():
    code = _read(FONT)
    # removeFont 全文件只剩一处，且在确认弹窗 onAccepted 内
    assert code.count("appBridge.removeFont(") == 1
    assert "appBridge.removeFont(root._pendingDeleteFontName)" in code
    # 两条入口（Delete 键 / 行内按钮）都只打开确认，不直删
    assert "root._requestDeleteFont(item.fontName, item.fontLabel)" in code
    assert "root._requestDeleteFont(" in code
    assert "fontDlgDelegate.fontName," in code
    # 内置字体仍跳过、空名/无 bridge 不开弹窗
    assert "item.fontIsBundled === true) return" in code
    assert 'typeof name !== "string" || name.length === 0' in code
    # 进行中标志改在确认后置位（ADR-451 状态机不变）
    assert "root._deletingFontName = root._pendingDeleteFontName" in code


def test_font_delete_confirm_dialog_shape():
    code = _read(FONT)
    idx = code.index('objectName: "deleteFontConfirmDialog"')
    block = code[idx : idx + 2200]
    assert 'title: qsTr("确认删除字体")' in block
    assert "modal: true" in block
    assert "standardButtons: Dialog.Ok | Dialog.Cancel" in block
    assert "focus: true" in block
    assert "closePolicy: QQC.Popup.CloseOnEscape" in block
    # 后果文案带字体标签 + 不可撤销（R2 例外：不可逆确认保留文字）
    assert "确定删除字体「%1」吗？字体文件将从本机删除，此操作不可撤销。" in block
    assert ".arg(root._pendingDeleteFontLabel)" in block
    # 取消/Esc：清待确认 + 焦点回字体列表
    assert "onRejected:" in block
    assert 'root._pendingDeleteFontName = ""' in block
    assert "fontListView.forceActiveFocus()" in block


def test_font_delete_button_name_and_tooltip():
    code = _read(FONT)
    # 读屏名带标签，多行可区分；旧同名不再出现
    assert 'Accessible.name: qsTr("删除字体「%1」")' in code
    assert 'qsTr("删除此字体")' in code  # ToolTip 可见文案保留
    assert 'Accessible.name: qsTr("删除此字体")' not in code
    # ToolTip visible 走 parent.（裸 hovered 解析不到，探针实证）
    assert (
        "visible: (parent.hovered || parent.activeFocus"
        " || deleteFontTip.hovered) && !parent.pressed" in code
    )
    assert "visible: (hovered" not in code


def test_other_irreversible_deletes_still_confirm():
    # 盘点基线锁死：其余不可逆删除的确认入口不回退
    repo = _read("src/qml/components/RepoConfigDialog.qml")
    assert "onClicked: removeConfirmDialog.open()" in repo
    assert "appBridge.removeRepo(root.repoUrl)" in repo
    article = _read("src/qml/hub/HubDeleteArticleDialog.qml")
    assert 'objectName: "deleteArticleDialog"' in article
    assert "此操作不可撤销" in article
    sync = _read("src/qml/settings/CharStatsSyncSection.qml")
    assert 'objectName: "dailyDetailDeleteConfirmDialog"' in sync or (
        "dailyDetailDeleteConfirmDialog" in sync
    )


def test_wenlai_login_error_announced():
    code = _read(WENLAI)
    idx = code.index('objectName: "wenlaiLoginErrorText"')
    window = code[idx - 400 : idx + 400]
    assert "announceOnChange: true" in window
    assert "announcePriority: Accessible.Assertive" in window
    # 隐藏/重开清文案：同句错误再现走文案变化通道仍播（ADR-808 机制）
    assert code.count('wenlaiLoginErrorText.text = ""') == 2
