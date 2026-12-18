"""ADR-842：全窗口拖放 .txt 导入。

ADR-841 的拖放区只覆盖导入文本页，应用默认停在跟打页，
把 .txt 拖到窗口上仍毫无反应。本轮把同一 UploadDropArea
提升到窗口级（shell/MainDropImport）：任意页拖入松手先
push 导入页（激活清表单）再调桥接填预览；已在导入页时
push 同页早退不清除；push 后核对 currentPage 才调桥接。
页级 DropArea 移除，窗口级是唯一拖放区。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_main_wires_window_drop_import():
    s = _read("src/qml/Main.qml")
    assert "MainDropImport {" in s
    assert "navigationView: root.navigationView" in s
    qmldir = _read("src/qml/shell/qmldir")
    assert "MainDropImport 254.0 MainDropImport.qml" in qmldir


def test_drop_import_covers_window_and_orders_push_before_load():
    s = _read("src/qml/shell/MainDropImport.qml")
    assert "UploadDropArea {" in s
    assert "anchors.fill: parent" in s
    # 先 push（激活清表单）后回流填预览，顺序不可换
    push = s.index("root.navigationView.push(uploadPage)")
    load = s.index("appBridge.loadDroppedTextFile(urls[0])")  # ADR-844
    assert push < load
    # push 后核对真到了导入页才调桥接，创建失败不白读文件
    assert "root.navigationView.currentPage !== uploadPage.toString()" in s
    # 与载文页「导入」入口解析到同一绝对 URL，共用页面缓存
    assert 'Qt.resolvedUrl("../pages/UploadTextPage.qml")' in s
    # 桥接缺失/旧桥接无此槽时静默不崩
    assert 'typeof appBridge.loadDroppedTextFile !== "function"' in s
    # 布局自己会说话：接线层无提示文字
    assert "qsTr" not in s


def test_single_drop_area_in_whole_qml_tree():
    hits = [
        p
        for p in (ROOT / "src/qml").rglob("*.qml")
        if "DropArea {" in p.read_text(encoding="utf-8")
    ]
    # UploadDropArea 本体一处 + MainDropImport 实例化一处；
    # 页级实例已移除，不存在双触发
    assert sorted(p.name for p in hits) == [
        "MainDropImport.qml",
        "UploadDropArea.qml",
    ]
    page = _read("src/qml/pages/UploadTextPage.qml")
    assert "DropArea" not in page.replace("不再自带 DropArea", "")
