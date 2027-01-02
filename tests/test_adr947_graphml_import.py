"""GraphML 图 .graphml 导入（ADR-947）。

盘点：GraphML 是图交换标准格式
（graphml 根、key 声明属性、graph
里 node/edge 以 data 载标签，yEd 的
y:NodeLabel/y:EdgeLabel 同形），全路
不认——节点与边标签只能在图编辑器里
逐个复制；.xml 已走结构化口径
（ADR-926），只认专用扩展名。改：
ElementTree 有界解析（图题作卷首、
节点标签各成一行、边拼两端关系行、
数值属性与坐标不进正文），抽单个纯
文本 .txt 进同一缓存与文本预览队列，
顶层拖放/粘贴/命令行/转发、文本对
话框、文件夹内成员都认；根不是
graphml/只有图题不认，压缩包内成员
不递归。测试数据手写 GraphML（与真
实文件同形）。
"""

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

_BASIC = """<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns">
<key id="g0" for="graph" attr.name="title" attr.type="string"/>
<key id="n0" for="node" attr.name="label" attr.type="string"/>
<key id="n1" for="node" attr.name="weight" attr.type="double"/>
<key id="n2" for="node" attr.name="color" attr.type="string"/>
<key id="e0" for="edge" attr.name="label" attr.type="string"/>
<graph id="G" edgedefault="directed">
<data key="g0">知识图谱</data>
<node id="a"><data key="n0">打字练习</data>
<data key="n1">3.5</data><data key="n2">#ff0000</data></node>
<node id="b"><data key="n0">速度提升</data></node>
<edge source="a" target="b"><data key="e0">促进</data></edge>
</graph>
</graphml>
"""
_BASIC_LINES = ["知识图谱", "打字练习", "速度提升", "打字练习 → 速度提升：促进"]


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _lines(path):
    groups = classify_import_urls([path.as_uri()])
    assert len(groups) == 1 and groups[0][0] == "text"
    return (
        Path(file_url_to_path(groups[0][1][0])).read_text(encoding="utf-8").splitlines()
    )


def test_title_nodes_edge_and_non_text_attrs_skipped(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(_BASIC, encoding="utf-8")
    assert _lines(path) == _BASIC_LINES


def test_yed_labels_and_geometry_skipped(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns" '
        'xmlns:y="http://www.yworks.com/xml/graphml">'
        '<key id="d6" for="node" yfiles.type="nodegraphics"/>'
        '<key id="d10" for="edge" yfiles.type="edgegraphics"/>'
        '<graph id="G" edgedefault="directed">'
        '<node id="n0"><data key="d6"><y:ShapeNode>'
        '<y:Geometry x="10" y="20" width="80" height="30"/>'
        "<y:NodeLabel>起点概念</y:NodeLabel>"
        "</y:ShapeNode></data></node>"
        '<node id="n1"><data key="d6"><y:ShapeNode>'
        "<y:NodeLabel>终点概念</y:NodeLabel>"
        "</y:ShapeNode></data></node>"
        '<edge source="n0" target="n1"><data key="d10"><y:PolyLineEdge>'
        "<y:EdgeLabel>推导</y:EdgeLabel>"
        "</y:PolyLineEdge></data></edge>"
        "</graph></graphml>",
        encoding="utf-8",
    )
    assert _lines(path) == ["起点概念", "终点概念", "起点概念 → 终点概念：推导"]


def test_notes_follow_nodes_and_edges(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        '<key id="n1" for="node" attr.name="description" attr.type="string"/>'
        '<key id="e0" for="edge" attr.name="label" attr.type="string"/>'
        '<key id="e1" for="edge" attr.name="comment" attr.type="string"/>'
        '<graph id="G" edgedefault="directed">'
        '<node id="a"><data key="n0">概念甲</data>'
        '<data key="n1">甲的说明文字。</data></node>'
        '<node id="b"><data key="n0">概念乙</data></node>'
        '<edge source="a" target="b"><data key="e0">关联</data>'
        '<data key="e1">关联的备注。</data></edge>'
        "</graph></graphml>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "概念甲",
        "甲的说明文字。",
        "概念乙",
        "概念甲 → 概念乙：关联",
        "关联的备注。",
    ]


def test_nested_graph_and_hyperedge(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        '<key id="h0" for="hyperedge" attr.name="label" attr.type="string"/>'
        '<graph id="G" edgedefault="undirected">'
        '<node id="outer"><data key="n0">外层组</data>'
        '<graph id="inner" edgedefault="undirected">'
        '<node id="x"><data key="n0">内层甲</data></node>'
        '<node id="y"><data key="n0">内层乙</data></node>'
        "</graph></node>"
        '<node id="z"><data key="n0">组外节点</data></node>'
        '<hyperedge id="he"><data key="h0">共同主题</data>'
        '<endpoint node="x"/><endpoint node="y"/><endpoint node="z"/>'
        "</hyperedge>"
        "</graph></graphml>",
        encoding="utf-8",
    )
    assert _lines(path) == [
        "外层组",
        "内层甲",
        "内层乙",
        "组外节点",
        "内层甲、内层乙、组外节点：共同主题",
    ]


def test_default_fallback_and_present_value_wins(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string">'
        "<default>未命名节点</default></key>"
        '<graph id="G" edgedefault="directed">'
        '<node id="a"/>'
        '<node id="b"><data key="n0">有名节点</data></node>'
        '<edge source="a" target="b"/>'
        "</graph></graphml>",
        encoding="utf-8",
    )
    assert _lines(path) == ["未命名节点", "有名节点", "未命名节点 → 有名节点"]


def test_uppercase_suffix_and_gbk_fallback(tmp_path):
    path = tmp_path / "A.GRAPHML"
    path.write_text(
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        '<graph id="G"><node id="a"><data key="n0">只有节点</data></node>'
        "</graph></graphml>",
        encoding="utf-8",
    )
    assert _lines(path) == ["只有节点"]

    xml = (
        '<?xml version="1.0" encoding="GBK"?>'
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        '<graph id="G"><node id="a"><data key="n0">中文节点</data></node>'
        "</graph></graphml>"
    )
    path = tmp_path / "b.graphml"
    path.write_bytes(xml.encode("gbk"))
    assert _lines(path) == ["中文节点"]


def test_wrong_root_bad_xml_and_entity_rejected(tmp_path):
    wrong = tmp_path / "a.graphml"
    wrong.write_text(
        "<graph><node id='a'/></graph>",
        encoding="utf-8",
    )
    assert classify_import_urls([wrong.as_uri()]) == []

    bad = tmp_path / "b.graphml"
    bad.write_text("<graphml><graph><node", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []

    entity = tmp_path / "c.graphml"
    entity.write_text(
        '<?xml version="1.0"?><!DOCTYPE graphml [<!ENTITY x "标签">]>'
        "<graphml><graph><node id='a'>&x;</node></graph></graphml>",
        encoding="utf-8",
    )
    assert classify_import_urls([entity.as_uri()]) == []


def test_title_only_unlabeled_and_empty_rejected(tmp_path):
    title_only = tmp_path / "a.graphml"
    title_only.write_text(
        "<graphml>"
        '<key id="g0" for="graph" attr.name="title" attr.type="string"/>'
        '<graph id="G"><data key="g0">空图</data></graph></graphml>',
        encoding="utf-8",
    )
    assert classify_import_urls([title_only.as_uri()]) == []

    unlabeled = tmp_path / "b.graphml"
    unlabeled.write_text(
        "<graphml><graph id='G'><node id='a'/><node id='b'/>"
        "<edge source='a' target='b'/></graph></graphml>",
        encoding="utf-8",
    )
    assert classify_import_urls([unlabeled.as_uri()]) == []

    empty = tmp_path / "c.graphml"
    empty.write_bytes(b"")
    assert classify_import_urls([empty.as_uri()]) == []


def test_edge_variants_and_duplicate_labels_kept(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        '<key id="e0" for="edge" attr.name="label" attr.type="string"/>'
        '<graph id="G" edgedefault="directed">'
        '<node id="a"><data key="n0">同名</data></node>'
        '<node id="b"><data key="n0">同名</data></node>'
        '<edge source="a" target="b"/>'
        '<edge source="a" target="missing">'
        '<data key="e0">悬空边标签</data></edge>'
        "</graph></graphml>",
        encoding="utf-8",
    )
    assert _lines(path) == ["同名", "同名", "同名 → 同名", "悬空边标签"]


def test_folder_position_bad_skipped_and_dedupe(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    graph_path = folder / "2.graphml"
    graph_path.write_text(
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        '<graph id="G"><node id="a"><data key="n0">夹内节点</data></node>'
        "</graph></graphml>",
        encoding="utf-8",
    )
    (folder / "3.graphml").write_text("<graphml><graph><node", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]
    groups = classify_import_urls([folder.as_uri(), graph_path.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "2.txt"])]


def test_graphml_inside_archive_not_recursive(tmp_path):
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("a.graphml", _BASIC)
        bundle.writestr("b.txt", "正文")
    groups = classify_import_urls([archive.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_line_cap_keeps_front_part(tmp_path):
    nodes = "".join(
        f'<node id="n{i}"><data key="n0">节点{i}</data></node>' for i in range(120_000)
    )
    path = tmp_path / "big.graphml"
    path.write_text(
        "<graphml>"
        '<key id="g0" for="graph" attr.name="title" attr.type="string"/>'
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        f'<graph id="G"><data key="g0">大图</data>{nodes}</graph></graphml>',
        encoding="utf-8",
    )
    lines = _lines(path)
    assert len(lines) == 100_000
    assert lines[0] == "大图"
    assert lines[-1] == "节点99998"


def test_cli_graphml_accepted_bad_and_cap(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(_BASIC, encoding="utf-8")
    decision = evaluate_cli_args([str(path)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(path),)
    assert "GraphML 图 .graphml" in usage_text("0.0.0")

    bad = tmp_path / "bad.graphml"
    bad.write_text("<graphml><graph><node", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "GraphML 图里没有可导入的文本" in decision.stderr

    decision = evaluate_cli_args([str(path)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个GraphML 图" in decision.stderr


class _FakeFileDialog:
    exec_value = True
    files_value: list[str] = []
    filters: list[str] = []

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setFileMode(self, mode):
        pass

    def setNameFilter(self, name_filter):
        _FakeFileDialog.filters.append(name_filter)

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        return list(_FakeFileDialog.files_value)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch):
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.filters = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    yield


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    bridge._font_adapter = MagicMock()
    return bridge


def test_text_dialog_graphml_expands_and_filter_lists_it(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(_BASIC, encoding="utf-8")
    _FakeFileDialog.files_value = [str(path)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    assert "*.dbk *.abw *.zabw *.graphml" in _FakeFileDialog.filters[0]
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["a.txt"]
    assert Bridge._dialog_import_paths([str(path)], "font") == []


def test_bridge_open_import_url_accepts_graphml(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(_BASIC, encoding="utf-8")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(path)) == path.resolve().as_uri()


def test_cjk_spaces_and_undeclared_key_skipped(tmp_path):
    path = tmp_path / "a.graphml"
    path.write_text(
        "<graphml>"
        '<key id="n0" for="node" attr.name="label" attr.type="string"/>'
        '<graph id="G">'
        '<node id="a"><data key="n0">汉字 折行 与 English 空格</data>'
        '<data key="unknown">未声明不进</data></node>'
        "</graph></graphml>",
        encoding="utf-8",
    )
    assert _lines(path) == ["汉字折行与 English 空格"]
