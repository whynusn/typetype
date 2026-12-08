"""ADR-620：tools/ui_probe snapshot.py 目标测试收口。

范围：snapshot.py（129 句）；定向基线 --source=tools 实测 26%
（88 缺失 + 1 未走完弧，ADR-619 时点快照；本轮先重测新鲜基线确认）。

生产代码一字未动：只加测试锁定结构化快照（normalize_type /
_read_prop / _jsonable / _scene_bounds / snapshot_node /
snapshot_target / build_snapshot_report / main / __main__ 守卫）
的全部进程内可测分支。

四组测试、三种手段（探针实测，非推测）：
- 纯单元组：normalize_type / _jsonable / SnapshotOptions 默认值 /
  SnapshotResult.to_dict / build_snapshot_report 直测；_read_prop
  用鸭子类型替身覆盖不存在属性 / 读异常 / 正常读回三弧（无需 Qt 应用）。
- 真实组：进程内构造一次真实 OffscreenHarness（ADR-619 同款模块级
  单例），加载小 QML 覆盖 snapshot_node 全分支：树形/路径/几何/
  文本提升（text 优先于 title）/extra_props / 可见与可用与透明度
  取整 / max_depth 与 max_nodes 截断 / 共享 counter 累计 / 显式
  path 与 depth；snapshot_target 全路径：仓库内相对目标 / 仓库外
  绝对目标 / 坏 QML / 缺失文件 / size_root 开关 / max_nodes 截断 /
  fixture 注入 / QtObject 根跳过尺寸化；ok 但 _instances 为空的
  防御弧用替身 harness 覆盖。
- CLI 组：main() 直调——无目标返回 2、--all（discover_targets 用
  monkeypatch 钉住，免得全量扫仓）/ --target / --out / --pretty /
  --root-width 与 --root-height / 多目标 / 失败目标返回 1。
- 守卫组：runpy.run_module(..., run_name="__main__") 跑
  `if __name__ == "__main__"` 弧（无目标 argv → SystemExit(2)）。
"""

from __future__ import annotations

import json
import runpy
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.snapshot as snapshot_mod  # noqa: E402
from ui_probe.loader import LoadResult, OffscreenHarness  # noqa: E402
from ui_probe.snapshot import (  # noqa: E402
    SnapshotOptions,
    SnapshotResult,
    _jsonable,
    _read_prop,
    build_snapshot_report,
    main,
    normalize_type,
    snapshot_node,
    snapshot_target,
)

_TREE_QML = (
    "import QtQuick\n"
    "Item {\n"
    '    objectName: "root"\n'
    "    width: 100; height: 50\n"
    '    Text { objectName: "t1"; text: "hello"; x: 10; y: 20 }\n'
    "    Rectangle { width: 10; height: 20; opacity: 0.5 }\n"
    "    Item { Item { width: 5; height: 5 } }\n"
    "}\n"
)
_TITLE_TEXT_QML = (
    'import QtQuick\nItem { property string title: "T"; property string text: "X" }\n'
)
_HIDDEN_QML = (
    "import QtQuick\nItem { visible: false; enabled: false; opacity: 0.12345 }\n"
)
_LABEL_QML = 'import QtQuick\nItem { property string label: "x" }\n'
_OBJ_QML = (
    "import QtQuick\n"
    "QtObject {\n"
    '    property string label: "hi"\n'
    '    property QtObject kid: QtObject { objectName: "kid" }\n'
    "}\n"
)
_BAD_QML = "import QtQuick\nItem { property string label: }\n"

_MAIN_QML_NAME = "ui-probe-adr620-main.qml"


# ---------------------------------------------------------------------------
# A 组：纯单元（无需 Qt 应用）
# ---------------------------------------------------------------------------


def test_normalize_type_strips_qmltype_suffix() -> None:
    assert normalize_type("WeakCharsPage_QMLTYPE_92") == "WeakCharsPage"
    assert normalize_type("Item_QMLTYPE_3") == "Item"


def test_normalize_type_strips_qml_suffix() -> None:
    assert normalize_type("QQuickItem_QML_35") == "QQuickItem"


def test_normalize_type_plain_and_empty() -> None:
    assert normalize_type("QQuickItem") == "QQuickItem"
    assert normalize_type("") == ""
    assert normalize_type(None) == ""


def test_jsonable_none() -> None:
    assert _jsonable(None) is None


def test_jsonable_scalars_passthrough() -> None:
    assert _jsonable(True) is True
    assert _jsonable(3) == 3
    assert _jsonable(2.5) == 2.5
    assert _jsonable("s") == "s"


def test_jsonable_other_becomes_str() -> None:
    assert _jsonable([1, 2]) == "[1, 2]"
    assert _jsonable(Path("x")) == "x"


class _FakeMetaObject:
    def __init__(self, index: int) -> None:
        self._index = index

    def indexOfProperty(self, name: str) -> int:  # noqa: N802
        return self._index


class _FakeObject:
    def __init__(self, index: int, value) -> None:
        self._meta = _FakeMetaObject(index)
        self._value = value

    def metaObject(self):  # noqa: N802
        return self._meta

    def property(self, name: str):
        return self._value


def test_read_prop_returns_value() -> None:
    assert _read_prop(_FakeObject(0, "v"), "label") == "v"


def test_read_prop_missing_property_returns_none() -> None:
    assert _read_prop(_FakeObject(-1, "v"), "nope") is None


def test_read_prop_exception_returns_none() -> None:
    class _Boom:
        def metaObject(self):  # noqa: N802
            raise RuntimeError("boom")

    assert _read_prop(_Boom(), "label") is None


def test_snapshot_options_defaults() -> None:
    options = SnapshotOptions()
    assert options.root_width == 1280
    assert options.root_height == 800
    assert options.size_root is True
    assert options.max_depth == 32
    assert options.max_nodes == 4000
    assert options.extra_props == ()


def test_snapshot_result_to_dict_defaults() -> None:
    assert SnapshotResult(target="a.qml").to_dict() == {
        "target": "a.qml",
        "root": None,
        "truncated": False,
        "node_count": 0,
        "load_errors": [],
    }


def test_snapshot_result_to_dict_custom() -> None:
    result = SnapshotResult(
        target="b.qml",
        root={"type": "QQuickItem"},
        truncated=True,
        node_count=7,
        load_errors=[{"message": "x", "line": 1, "column": 2}],
    )
    assert result.to_dict() == {
        "target": "b.qml",
        "root": {"type": "QQuickItem"},
        "truncated": True,
        "node_count": 7,
        "load_errors": [{"message": "x", "line": 1, "column": 2}],
    }


def test_build_snapshot_report_empty() -> None:
    assert build_snapshot_report([], REPO_ROOT) == {
        "schema": "ui-probe/snapshot@1",
        "repo_root": str(REPO_ROOT),
        "targets": [],
        "summary": {"total": 0, "failed": 0, "nodes": 0},
    }


def test_build_snapshot_report_mixed() -> None:
    ok = SnapshotResult(target="a.qml", root={"type": "QQuickItem"}, node_count=5)
    failed = SnapshotResult(
        target="b.qml", load_errors=[{"message": "boom", "line": 1, "column": 1}]
    )
    report = build_snapshot_report([ok, failed], REPO_ROOT)
    assert report["schema"] == "ui-probe/snapshot@1"
    assert report["summary"] == {"total": 2, "failed": 1, "nodes": 5}
    assert [t["target"] for t in report["targets"]] == ["a.qml", "b.qml"]


# ---------------------------------------------------------------------------
# B 组：snapshot_node（真实 harness 加载的小 QML）
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def harness():
    h = OffscreenHarness(REPO_ROOT)
    yield h
    h.close()


@pytest.fixture(scope="module")
def main_qml():
    path = REPO_ROOT / _MAIN_QML_NAME
    path.write_text(_TREE_QML, encoding="utf-8")
    yield path
    path.unlink(missing_ok=True)


def _load_tree(harness, tmp_path, qml_text=_TREE_QML, name="tree.qml"):
    qml = tmp_path / name
    qml.write_text(qml_text, encoding="utf-8")
    assert harness.load(qml).ok is True
    return harness._instances[-1]


def test_node_tree_shape_paths_and_geometry(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path)
    node = snapshot_node(root)
    assert node["type"] == "QQuickItem"
    assert node["objectName"] == "root"
    assert node["path"] == "0"
    assert node["bounds"] == {"x": 0.0, "y": 0.0, "w": 100.0, "h": 50.0}
    assert node["visible"] is True
    assert node["enabled"] is True
    assert node["opacity"] == 1.0
    assert "text" not in node and "props" not in node

    text, rect, nested = node["children"]
    assert text["type"] == "QQuickText"
    assert text["objectName"] == "t1"
    assert text["path"] == "0/0"
    assert text["bounds"]["x"] == 10.0
    assert text["bounds"]["y"] == 20.0
    assert text["bounds"]["w"] > 0 and text["bounds"]["h"] > 0
    assert text["text"] == "hello"
    assert "text" not in text.get("props", {})

    assert rect["type"] == "QQuickRectangle"
    assert rect["path"] == "0/1"
    assert rect["bounds"] == {"x": 0.0, "y": 0.0, "w": 10.0, "h": 20.0}
    assert rect["opacity"] == 0.5
    assert "text" not in rect and "props" not in rect
    assert "children" not in rect and "children" not in text

    assert nested["path"] == "0/2"
    assert nested["children"][0]["path"] == "0/2/0"
    assert nested["children"][0]["bounds"] == {
        "x": 0.0,
        "y": 0.0,
        "w": 5.0,
        "h": 5.0,
    }


def test_node_text_promoted_first_match_only(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path, _TITLE_TEXT_QML, "title.qml")
    node = snapshot_node(root)
    # _TEXT_PROPS 顺序 text 在 title 之前：text 提升、title 留在 props。
    assert node["text"] == "X"
    assert node["props"] == {"title": "T"}


def test_node_extra_props_captured(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path)
    node = snapshot_node(root, options=SnapshotOptions(extra_props=("width",)))
    assert node["props"] == {"width": 100.0}


def test_node_hidden_disabled_opacity_rounded(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path, _HIDDEN_QML, "hidden.qml")
    node = snapshot_node(root)
    assert node["visible"] is False
    assert node["enabled"] is False
    assert node["opacity"] == 0.123
    assert node["objectName"] == ""


def test_node_non_item_uses_children() -> None:
    parent = QObject()
    parent.setObjectName("p")
    child = QObject(parent)
    child.setObjectName("c")
    node = snapshot_node(parent)
    assert node["type"] == "QObject"
    assert node["objectName"] == "p"
    assert "bounds" not in node
    assert "visible" not in node
    assert node["children"] == [{"type": "QObject", "objectName": "c", "path": "0/0"}]


def test_node_max_depth_truncates_children(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path)
    assert "children" not in snapshot_node(root, options=SnapshotOptions(max_depth=0))
    node = snapshot_node(root, options=SnapshotOptions(max_depth=1))
    assert len(node["children"]) == 3
    assert "children" not in node["children"][2]


def test_node_max_nodes_truncates_descent(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path)
    counter = [0]
    node = snapshot_node(root, options=SnapshotOptions(max_nodes=2), counter=counter)
    # 根（1）→ Text（2，达上限不再下钻）→ Rectangle（3）→ Item（4，下钻被截）。
    assert counter[0] == 4
    assert len(node["children"]) == 3
    assert "children" not in node["children"][2]


def test_node_shared_counter_accumulates(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path)
    counter = [10]
    node = snapshot_node(root, counter=counter)
    assert node["path"] == "0"
    assert counter[0] == 15  # 10 + 全树 5 个节点


def test_node_explicit_path_and_depth(harness, tmp_path) -> None:
    root = _load_tree(harness, tmp_path)
    nested = root.childItems()[2]
    node = snapshot_node(nested, path="7/3", depth=0)
    assert node["path"] == "7/3"
    assert node["children"][0]["path"] == "7/3/0"


# ---------------------------------------------------------------------------
# C 组：snapshot_target（真实 harness）
# ---------------------------------------------------------------------------


def test_target_in_repo_relative_name_and_root_size(harness) -> None:
    qml = REPO_ROOT / "ui-probe-adr620-tmp.qml"
    qml.write_text(_TREE_QML, encoding="utf-8")
    try:
        result = snapshot_target(harness, qml)
    finally:
        qml.unlink(missing_ok=True)
    assert result.target == "ui-probe-adr620-tmp.qml"
    assert result.root is not None
    assert result.root["bounds"] == {"x": 0.0, "y": 0.0, "w": 1280.0, "h": 800.0}
    assert result.node_count == 5
    assert result.truncated is False
    assert result.load_errors == []


def test_target_out_of_repo_absolute_name(harness, tmp_path) -> None:
    qml = tmp_path / "tree.qml"
    qml.write_text(_TREE_QML, encoding="utf-8")
    result = snapshot_target(harness, qml)
    assert result.target == str(qml)
    assert result.root is not None
    assert result.node_count == 5


def test_target_broken_qml_returns_no_root(harness, tmp_path) -> None:
    qml = tmp_path / "bad.qml"
    qml.write_text(_BAD_QML, encoding="utf-8")
    result = snapshot_target(harness, qml)
    assert result.root is None
    assert result.node_count == 0
    assert result.truncated is False
    assert result.load_errors
    assert result.load_errors[0]["message"] == "Expected token `;'"


def test_target_missing_file_returns_no_root(harness, tmp_path) -> None:
    result = snapshot_target(harness, tmp_path / "missing.qml")
    assert result.root is None
    assert result.node_count == 0
    assert result.load_errors


def test_target_size_root_false_keeps_content_size(harness, tmp_path) -> None:
    qml = tmp_path / "tree.qml"
    qml.write_text(_TREE_QML, encoding="utf-8")
    result = snapshot_target(harness, qml, options=SnapshotOptions(size_root=False))
    assert result.root["bounds"] == {"x": 0.0, "y": 0.0, "w": 100.0, "h": 50.0}


def test_target_max_nodes_truncated(harness, tmp_path) -> None:
    qml = tmp_path / "tree.qml"
    qml.write_text(_TREE_QML, encoding="utf-8")
    result = snapshot_target(harness, qml, options=SnapshotOptions(max_nodes=1))
    assert result.truncated is True
    assert result.node_count == 1
    assert "children" not in result.root


def test_target_fixture_injected_text(harness, tmp_path) -> None:
    qml = tmp_path / "label.qml"
    qml.write_text(_LABEL_QML, encoding="utf-8")
    result = snapshot_target(harness, qml, fixture_specs={"label": "from-fixture"})
    assert result.root is not None
    assert result.root["text"] == "from-fixture"


def test_target_qtobject_root_skips_sizing(harness, tmp_path) -> None:
    qml = tmp_path / "obj.qml"
    qml.write_text(_OBJ_QML, encoding="utf-8")
    result = snapshot_target(harness, qml)
    assert result.root is not None
    assert result.root["type"] == "QObject"
    assert "bounds" not in result.root
    assert result.root["text"] == "hi"
    assert result.node_count == 2
    assert result.root["children"][0]["objectName"] == "kid"


def test_target_ok_but_no_instances_returns_no_root(tmp_path) -> None:
    qml = tmp_path / "ok.qml"
    qml.write_text(_TREE_QML, encoding="utf-8")
    stub = SimpleNamespace(
        repo_root=REPO_ROOT,
        _instances=[],
        load=lambda *a, **k: LoadResult(target="ok.qml", ok=True),
    )
    result = snapshot_target(stub, qml)
    assert result.root is None
    assert result.target == str(qml)
    assert result.load_errors == []


# ---------------------------------------------------------------------------
# D 组：main() CLI（直调，discover_targets 钉住免全量扫仓）
# ---------------------------------------------------------------------------


def test_main_no_targets_returns_2(tmp_path, capsys) -> None:
    assert main(["--repo-root", str(tmp_path)]) == 2
    assert "未指定目标" in capsys.readouterr().err


def _stdout_report(capsys) -> dict:
    """stdout 里取 main() 打印的 JSON 报告。

    OffscreenHarness 构造时会向 stdout 打一条 RinUI 初始化横幅
    （"✨ RinUIWindow Initializing"），JSON 不在输出开头——从第一个
    "{" 起解析。
    """
    out = capsys.readouterr().out
    return json.loads(out[out.index("{") :])


def test_main_all_with_patched_discover_returns_0(
    monkeypatch, main_qml, capsys
) -> None:
    monkeypatch.setattr(snapshot_mod, "discover_targets", lambda root: [main_qml])
    assert main(["--repo-root", str(REPO_ROOT), "--all"]) == 0
    report = _stdout_report(capsys)
    assert report["schema"] == "ui-probe/snapshot@1"
    assert report["summary"] == {"total": 1, "failed": 0, "nodes": 5}
    assert report["targets"][0]["target"] == _MAIN_QML_NAME
    assert report["targets"][0]["root"]["bounds"]["w"] == 1280.0


def test_main_target_out_pretty_and_custom_size(main_qml, tmp_path) -> None:
    out = tmp_path / "snap.json"
    assert (
        main(
            [
                "--repo-root",
                str(REPO_ROOT),
                "--target",
                _MAIN_QML_NAME,
                "--out",
                str(out),
                "--pretty",
                "--root-width",
                "640",
                "--root-height",
                "480",
            ]
        )
        == 0
    )
    text = out.read_text(encoding="utf-8")
    assert "\n  " in text  # pretty 缩进
    report = json.loads(text)
    assert report["summary"]["total"] == 1
    assert report["targets"][0]["root"]["bounds"] == {
        "x": 0.0,
        "y": 0.0,
        "w": 640.0,
        "h": 480.0,
    }


def test_main_multiple_targets_total_2(main_qml, capsys) -> None:
    assert (
        main(
            [
                "--repo-root",
                str(REPO_ROOT),
                "--target",
                _MAIN_QML_NAME,
                "--target",
                _MAIN_QML_NAME,
            ]
        )
        == 0
    )
    report = _stdout_report(capsys)
    assert report["summary"]["total"] == 2
    assert report["summary"]["nodes"] == 10


def test_main_failing_target_returns_1(capsys) -> None:
    assert (
        main(
            [
                "--repo-root",
                str(REPO_ROOT),
                "--target",
                "does-not-exist-adr620.qml",
            ]
        )
        == 1
    )
    report = _stdout_report(capsys)
    assert report["summary"] == {"total": 1, "failed": 1, "nodes": 0}
    assert report["targets"][0]["root"] is None


def test_main_all_empty_discover_returns_2(monkeypatch) -> None:
    monkeypatch.setattr(snapshot_mod, "discover_targets", lambda root: [])
    assert main(["--repo-root", str(REPO_ROOT), "--all"]) == 2


# ---------------------------------------------------------------------------
# E 组：__main__ 守卫
# ---------------------------------------------------------------------------


def test_module_main_guard_invokes_main(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(sys, "argv", ["snapshot", "--repo-root", str(tmp_path)])
    # runpy 以 __main__ 重跑已导入的模块时 CPython 会发 RuntimeWarning
    # （sys.modules 里已有 ui_probe.snapshot）：行为本身就是被测对象，
    # 警告无信息量，在此屏蔽，免得全量跑多一条新警告。
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as exc:
            runpy.run_module("ui_probe.snapshot", run_name="__main__")
    assert exc.value.code == 2
