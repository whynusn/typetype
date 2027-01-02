"""ADR-861：快照导出/导入/恢复状态行归位到各自卡内。

此前三卡共用一个 statusText，Text 挂在全部 15 张卡与确认
弹窗之后——在顶部点导出/预览/恢复，结果要滚到区块最底
才看得见（ADR-860 探针须滚到底部状态行才入镜）；其余
12 张卡的状态都在卡内。改：三卡各有状态属性与卡内状态
行（按钮下方），结果信号只写本卡状态，互不覆盖；读屏
播报同 ADR-808 口径（announceOnChange，空时塌陷）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTION = ROOT / "src/qml/settings/CharStatsSyncSection.qml"


def _code() -> str:
    return SECTION.read_text(encoding="utf-8")


def _card(code: str, title: str) -> str:
    start = code.index(f'title: qsTr("{title}")')
    nxt = code.find("    SettingCard {", start)
    return code[start:] if nxt < 0 else code[start:nxt]


def test_three_status_properties_replace_shared():
    code = _code()
    for prop in (
        "snapshotExportStatusText",
        "snapshotImportStatusText",
        "snapshotRestoreStatusText",
    ):
        assert f'property string {prop}: ""' in code
    # 共用 statusText 已退役（注释里提及旧名不算）
    body = "\n".join(ln for ln in code.split("\n") if not ln.strip().startswith("//"))
    assert "statusText" not in body.replace("StatusText", "")


def test_status_text_inside_own_card():
    code = _code()
    for title, prop in (
        ("导出快照", "snapshotExportStatusText"),
        ("导入快照", "snapshotImportStatusText"),
        ("恢复快照", "snapshotRestoreStatusText"),
    ):
        card = _card(code, title)
        assert f"text: {prop}" in card, title
        assert f"visible: {prop}.length > 0" in card, title
        assert "announceOnChange: true" in card, title


def test_handlers_write_only_own_card_status():
    code = _code()
    expect = {
        "onCharStatsSyncExported": "snapshotExportStatusText",
        "onCharStatsSyncExportFailed": "snapshotExportStatusText",
        "onCharStatsSyncImported": "snapshotImportStatusText",
        "onCharStatsSyncBatchImported": "snapshotImportStatusText",
        "onCharStatsSyncImportFailed": "snapshotImportStatusText",
        "onCharStatsSyncRestoreFailed": "snapshotRestoreStatusText",
        "onCharStatsSyncRestored": "snapshotRestoreStatusText",
    }
    for handler, prop in expect.items():
        start = code.index(f"function {handler}")
        nxt = code.find("\n        function on", start + 10)
        seg = code[start:nxt]
        assert f"{prop} = " in seg, handler
        for other in (
            "snapshotExportStatusText",
            "snapshotImportStatusText",
            "snapshotRestoreStatusText",
        ):
            if other != prop:
                assert f"{other} = " not in seg, (handler, other)


def test_no_status_text_after_last_card():
    code = _code()
    # 状态行不再挂在区块末尾：最后一个 SettingCard 之后
    # 不得再有状态 Text（确认弹窗与 Connections 除外）
    tail = code[code.rindex("    SettingCard {") :]
    assert "announceOnChange" in tail  # 今日单字榜单卡内状态
    after_dialogs = code[code.index("    Connections {") :]
    assert "announceOnChange" not in after_dialogs
