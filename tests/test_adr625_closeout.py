"""ADR-625：ui_probe 收口线已知局限收口（ADR-618/619/620/624 遗留四项）。

范围：tools/ui_probe/interact.py（method_name 的 QByteArray 解码修复，
生产代码改动，见 ADR-618 已知局限）；其余只加测试锁定，不动生产代码。

手段（探针实测，非推测）：
- A 组：假 metaObject + 替身 QMetaObject.invokeMethod——QML 真实对象上
  metaObject 的全部方法均可经 getattr 拿到（ADR-625 探针 A3：60 个方法
  0 隐藏），metaObject 路径无真实触发对象，只能用替身钉住解码与选重逻辑。
- B 组：发散绑定环 QML（width: height + 1 / height: width + 1）真实加载——
  MessageCollector 当场收到 "Binding loop detected" 警告（ADR-625 探针 B2）；
  ADR-619 的“抓不到”只是非发散环（width: height / height: width，0→0
  无变化、环根本不触发）的 fixture 选错，binding_loops 属性本身是活的。
- C 组：main([]) 直调 + discover_scenarios 替身抛错——M67 类互换（--all/
  --scenario 分支对调）改走断言抓获，不再依赖探针 60 秒超时兜底。
- D 组：snapshot_target 的 `or not harness._instances` 防御弧——ADR-620
  已用替身 harness 覆盖（tests/test_adr620_snapshot.py
  test_target_ok_but_no_instances_returns_no_root），本轮只核实、不重复加测。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QByteArray

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe.interact as interact_mod  # noqa: E402
import ui_probe.scenario as scenario_mod  # noqa: E402
from ui_probe.interact import invoke_callable  # noqa: E402
from ui_probe.loader import OffscreenHarness  # noqa: E402
from ui_probe.scenario import main  # noqa: E402


# ---------------------------------------------------------------------------
# A 组：假 metaObject——method_name 解码与候选选择
# ---------------------------------------------------------------------------


class _FakeMethod:
    """QMetaMethod 替身：name() 返回真实 QByteArray，parameterCount 可配。"""

    def __init__(self, name: bytes, params: int) -> None:
        self._name = QByteArray(name)
        self._params = params

    def name(self) -> QByteArray:
        return self._name

    def parameterCount(self) -> int:
        return self._params


class _FakeStrMethod:
    """name() 直接返回 str 的方法替身：走 method_name 的 str() 兜底。"""

    def __init__(self, name: str, params: int) -> None:
        self._name = name
        self._params = params

    def name(self) -> str:
        return self._name

    def parameterCount(self) -> int:
        return self._params


class _FakeMeta:
    def __init__(self, methods: list) -> None:
        self._methods = list(methods)

    def methodCount(self) -> int:
        return len(self._methods)

    def method(self, index: int) -> _FakeMethod:
        return self._methods[index]

    def className(self) -> str:
        return "Fake_QMLTYPE"


class _FakeObj:
    """getattr 拿不到方法名的对象：只经 metaObject() 暴露方法。"""

    def __init__(self, methods: list) -> None:
        self._meta = _FakeMeta(methods)

    def metaObject(self) -> _FakeMeta:
        return self._meta


class _FakeMetaObject:
    """QMetaObject 替身：只录调用，不调真实引擎。"""

    calls: list[tuple[str, int]] = []

    @staticmethod
    def invokeMethod(obj, name, conn, ret, *args):  # noqa: ARG004
        _FakeMetaObject.calls.append((name, len(args)))
        return "invoked"


@pytest.fixture
def _stubbed_meta(monkeypatch):
    _FakeMetaObject.calls.clear()
    monkeypatch.setattr(interact_mod, "QMetaObject", _FakeMetaObject)
    return _FakeMetaObject


def test_metaobject_path_decodes_qbytearray_name(_stubbed_meta) -> None:
    # 修前：method_name 对 QByteArray 取 str 得 "b'doThing'"，候选为空、
    # 报 AttributeError；修后按字节解码，真实名匹配、invokeMethod 被调起。
    obj = _FakeObj([_FakeMethod(b"doThing", 1)])
    assert invoke_callable(obj, "doThing", ["x"]) == "invoked"
    assert _FakeMetaObject.calls == [("doThing", 1)]


def test_metaobject_path_selects_matching_arity(_stubbed_meta) -> None:
    # 同名两重载（参数个数 2 与 5）：按实参数量挑中对应重载。
    obj = _FakeObj([_FakeMethod(b"calc", 2), _FakeMethod(b"calc", 5)])
    assert invoke_callable(obj, "calc", [1, 2]) == "invoked"
    assert invoke_callable(obj, "calc", [1, 2, 3, 4, 5]) == "invoked"
    assert _FakeMetaObject.calls == [("calc", 2), ("calc", 5)]


def test_metaobject_path_falls_back_to_first_candidate(_stubbed_meta) -> None:
    # 实参 3 个、无 parameterCount==3 的候选：走 candidates[0] 兜底
    # （参数个数 2），args 截断为 2 个后调 invokeMethod。
    obj = _FakeObj([_FakeMethod(b"calc", 2), _FakeMethod(b"calc", 5)])
    assert invoke_callable(obj, "calc", [1, 2, 3]) == "invoked"
    assert _FakeMetaObject.calls == [("calc", 2)]


def test_metaobject_path_plain_str_name_uses_str_fallback(_stubbed_meta) -> None:
    # name() 直接返回 str 的候选：走 method_name 的 str() 兜底，同样匹配。
    obj = _FakeObj([_FakeStrMethod("plainName", 0)])
    assert invoke_callable(obj, "plainName", []) == "invoked"
    assert _FakeMetaObject.calls == [("plainName", 0)]


def test_metaobject_path_unknown_name_raises() -> None:
    # 无匹配候选：报 AttributeError（不调 invokeMethod，替身不用装）。
    obj = _FakeObj([_FakeMethod(b"doThing", 1)])
    with pytest.raises(AttributeError, match="上没有方法 nope"):
        invoke_callable(obj, "nope", [])


def test_metaobject_path_non_callable_attribute_falls_through(_stubbed_meta) -> None:
    # 非可调用属性 ro=7：getattr 返值但不可调，落到 metaObject 扫描；
    # 扫描不到同名方法 → AttributeError（不调 invokeMethod）。
    obj = _FakeObj([_FakeMethod(b"doThing", 1)])
    obj.ro = 7
    with pytest.raises(AttributeError, match="上没有方法 ro"):
        invoke_callable(obj, "ro", [])
    assert _FakeMetaObject.calls == []


# ---------------------------------------------------------------------------
# B 组：binding_loops 真实加载
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def harness():
    h = OffscreenHarness(REPO_ROOT)
    yield h
    h.close()


_LOOP_QML = "import QtQuick\nItem {\n    width: height + 1\n    height: width + 1\n}\n"


def test_binding_loop_real_load_reports_loop(harness, tmp_path) -> None:
    # ADR-619 已知局限收口：发散环真实加载即报 "Binding loop detected"，
    # binding_loops 属性是活的；此前“抓不到”只是非发散环 fixture（0→0
    # 无变化、环不触发）选错，不是属性失效。
    qml = tmp_path / "loop.qml"
    qml.write_text(_LOOP_QML, encoding="utf-8")
    result = harness.load(qml)
    assert result.ok
    assert result.load_errors == []
    assert len(result.binding_loops) == 1
    assert result.binding_loops[0].severity == "warning"
    assert result.binding_loops[0].message.endswith(
        'Binding loop detected for property "width"'
    )


# ---------------------------------------------------------------------------
# C 组：M67 加固——无场景 argv 不应调 discover_scenarios
# ---------------------------------------------------------------------------


def test_main_no_scenario_does_not_discover(monkeypatch) -> None:
    # ADR-624 已知局限收口：M67（--all/--scenario 分支互换）在 runpy 守卫
    # 测试里曾改走真实 discover + 真实子进程，只能靠探针 60 秒超时抓获。
    # 本则直调 main([])：未给 --scenario/--all 时 paths 本就是空列表，
    # discover_scenarios 根本不应被调；互换后必调替身、断言即抓获。
    def _must_not_discover(root):  # noqa: ARG001
        raise AssertionError("未给 --scenario/--all 时不应调 discover_scenarios")

    monkeypatch.setattr(scenario_mod, "discover_scenarios", _must_not_discover)
    assert main([]) == 2
