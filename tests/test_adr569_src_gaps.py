"""ADR-569：ott_script_runner.py 受限 builtins 与白名单导入段剩余单点盲区目标测试收口（Part 3）。

范围：_make_safe_import._safe_import / _safe_print /
_import_allowed_module / _preload_allowed_modules；生产代码与 QML
一字未动。

Part 3 至此收口：ott_script_runner.py 剩余 101 缺失句中落在受限
builtins 与白名单导入段的 20 句（ADR-568 轮全量报告
coverage_adr568_src.txt：603-608、615-620、659、664-665、675-679）。

夹具：_safe_import 直接调用返回的闭包（绝不经 run_script 启动真实
脚本子进程）；_import_allowed_module 的“白名单内但不可导入”分支经
builtins.__import__ 注入只对 "json" 抛 ImportError 的假导入隔离
（其余名字委托真实导入，作用域仅限本则测试）；_preload_allowed_modules
经 monkeypatch 的记录桩观测调用序列（绝不真实预热全部模块）；
字面值断言纪律（ADR-567 B5 教训：自引用恒成立）——白名单成员断言
用字面值，排序首尾锚点用字面值。
"""

from __future__ import annotations

import builtins
import sys

import pytest

from src.backend.integration import ott_script_runner as runner


# ── A. _make_safe_import._safe_import ────────────────────────────────


def test_a1_exact_allowed_module_imported() -> None:
    """白名单内精确模块名导入成功，返回与 sys.modules 同一对象。"""
    safe_import = runner._make_safe_import()
    assert safe_import("json") is sys.modules["json"]


def test_a2_allowed_submodule_imported() -> None:
    """白名单前缀 + "." 的子模块放行：默认 fromlist 返回顶层包，
    带 fromlist 返回子模块本身（与真实 __import__ 语义一致）。"""
    safe_import = runner._make_safe_import()
    assert safe_import("json.decoder") is sys.modules["json"]
    assert (
        safe_import("json.decoder", fromlist=["JSONDecoder"]).__name__ == "json.decoder"
    )


def test_a3_non_allowed_module_raises_import_error() -> None:
    """白名单外模块抛 ImportError，消息含模块名与白名单提示。"""
    safe_import = runner._make_safe_import()
    with pytest.raises(ImportError, match="不在沙箱白名单中") as excinfo:
        safe_import("os")
    assert "'os'" in str(excinfo.value)


def test_a4_prefix_without_dot_is_rejected() -> None:
    """以白名单名为前缀但无 "." 分隔的名字（如 jsonx）同样被拒。"""
    safe_import = runner._make_safe_import()
    with pytest.raises(ImportError, match="不在沙箱白名单中"):
        safe_import("jsonx")


def test_a5_fromlist_is_forwarded() -> None:
    """fromlist 透传给真实 __import__：带 fromlist 返回子模块本身。"""
    safe_import = runner._make_safe_import()
    assert safe_import("urllib.parse", fromlist=["quote"]).__name__ == "urllib.parse"
    assert safe_import("urllib.parse", fromlist=()).__name__ == "urllib"


def test_a6_level_and_globals_are_forwarded() -> None:
    """level/globals 透传：level=1 且无包上下文时真实导入抛 ImportError。

    若 level 被丢掉（恒为 0），同一调用会成功返回 json 模块；若
    globals 被丢掉（None），则抛 TypeError 而非 ImportError。
    """
    safe_import = runner._make_safe_import()
    with pytest.raises(
        ImportError, match="attempted relative import with no known parent package"
    ):
        safe_import("json", globals={"__name__": "x"}, level=1)


def test_a7_dotted_non_allowed_module_raises() -> None:
    """白名单外模块的点分路径（如 os.path）同样被拒。"""
    safe_import = runner._make_safe_import()
    with pytest.raises(ImportError, match="不在沙箱白名单中"):
        safe_import("os.path")


# ── B. _safe_print ──────────────────────────────────────────────────


def test_b1_multiple_args_joined_with_prefix_and_newline(capsys) -> None:
    """多参数以空格拼接，写 stderr 时带 [ott-script] 前缀与换行。"""
    runner._safe_print("hello", "world")
    assert capsys.readouterr().err == "[ott-script] hello world\n"


def test_b2_no_args_writes_prefix_only(capsys) -> None:
    """无参数时只写前缀与换行，不抛错。"""
    runner._safe_print()
    assert capsys.readouterr().err == "[ott-script] \n"


def test_b3_non_string_args_are_strified(capsys) -> None:
    """非字符串参数经 str() 转换后拼接。"""
    runner._safe_print(42, None, True)
    assert capsys.readouterr().err == "[ott-script] 42 None True\n"


def test_b4_kwargs_are_accepted_and_ignored(capsys) -> None:
    """sep/end 等关键字参数被接受但不影响输出（恒为空格拼接 + 换行）。"""
    runner._safe_print("a", "b", sep="-", end="X")
    assert capsys.readouterr().err == "[ott-script] a b\n"


@pytest.mark.parametrize("raise_on", ["write", "flush"])
def test_b5_stderr_failure_is_swallowed(monkeypatch, raise_on: str) -> None:
    """stderr 写或刷失败时静默吞掉，不向脚本抛错。"""

    class _FailingStderr:
        def write(self, text: str) -> int:
            if raise_on == "write":
                raise RuntimeError("fake write failure")
            return len(text)

        def flush(self) -> None:
            if raise_on == "flush":
                raise RuntimeError("fake flush failure")

    monkeypatch.setattr(sys, "stderr", _FailingStderr())
    runner._safe_print("x")  # 不抛错


def test_b6_write_then_flush_called_once(monkeypatch) -> None:
    """正常路径：写一次精确文本，随后刷一次。"""
    calls: list = []

    class _RecordingStderr:
        def write(self, text: str) -> int:
            calls.append(("write", text))
            return len(text)

        def flush(self) -> None:
            calls.append(("flush",))

    monkeypatch.setattr(sys, "stderr", _RecordingStderr())
    runner._safe_print("hi")
    assert calls == [("write", "[ott-script] hi\n"), ("flush",)]


# ── C. _import_allowed_module ───────────────────────────────────────


def test_c1_allowed_module_returned() -> None:
    """白名单内模块返回与 sys.modules 同一对象。"""
    assert runner._import_allowed_module("json") is sys.modules["json"]


def test_c2_allowed_submodule_returned() -> None:
    """白名单前缀 + "." 的子模块返回子模块本身（fromlist 透传）。"""
    assert runner._import_allowed_module("json.decoder").__name__ == "json.decoder"


def test_c3_non_allowed_module_returns_none_without_importing() -> None:
    """白名单外模块返回 None，且不触发真实导入。"""
    assert "this" not in sys.modules
    assert runner._import_allowed_module("this") is None
    assert "this" not in sys.modules


def test_c4_allowed_but_unimportable_returns_none(monkeypatch) -> None:
    """白名单内但真实导入抛 ImportError 时返回 None。"""
    real_import = builtins.__import__

    def _fake_import(name, *args, **kwargs):
        if name == "json":
            raise ImportError("fake json missing")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)
    assert runner._import_allowed_module("json") is None


def test_c5_prefix_without_dot_returns_none(monkeypatch) -> None:
    """以白名单名为前缀但无 "." 分隔的名字（如 jsonx）返回 None，
    且不触发真实导入（仅断言 None 不够：白名单判定丢掉 "." 时
    __import__ 抛 ImportError 同样返回 None，会掩盖放行）。"""
    real_import = builtins.__import__
    calls: list[str] = []

    def _recording_import(name, *args, **kwargs):
        calls.append(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _recording_import)
    assert runner._import_allowed_module("jsonx") is None
    assert "jsonx" not in calls


def test_c6_dotted_non_allowed_module_returns_none() -> None:
    """白名单外模块的点分路径（如 os.path）返回 None。"""
    assert runner._import_allowed_module("os.path") is None


# ── D. _preload_allowed_modules ─────────────────────────────────────


def test_d1_preloads_every_allowed_module_in_sorted_order(monkeypatch) -> None:
    """预热遍历全部白名单模块，顺序为排序后顺序，每模块恰一次。"""
    calls: list[str] = []

    def _recording(name: str):
        calls.append(name)
        return None

    monkeypatch.setattr(runner, "_import_allowed_module", _recording)
    assert runner._preload_allowed_modules() is None
    assert calls == sorted(runner.ALLOWED_MODULES)
    assert calls[0] == "Crypto"  # 排序首锚点（字面值）
    assert calls[-1] == "urllib.parse"  # 排序尾锚点（字面值）


def test_d2_single_module_failure_does_not_stop_preload(monkeypatch) -> None:
    """单个模块预热抛错时不中断其余模块，不向外抛错。"""
    calls: list[str] = []

    def _flaky(name: str):
        calls.append(name)
        if name == "hashlib":
            raise RuntimeError("fake load failure")
        return None

    monkeypatch.setattr(runner, "_import_allowed_module", _flaky)
    runner._preload_allowed_modules()  # 不抛错
    assert calls == sorted(runner.ALLOWED_MODULES)


def test_d3_preload_returns_none(monkeypatch) -> None:
    """预热返回 None（幂等、无返回值语义）。"""
    monkeypatch.setattr(runner, "_import_allowed_module", lambda name: None)
    assert runner._preload_allowed_modules() is None
