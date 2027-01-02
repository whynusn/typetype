"""ADR-571：ott_script_runner.py run_script/main 段剩余单点盲区目标测试收口（Part 5）。

范围：run_script 整段（双沙箱不可用拒绝已由既有测试覆盖；本轮只收
剩余盲区：DNS pin 安装条件 / secrets 注入条件 / 预导入循环的 builtins
跳过与导入失败分支 / 读脚本 OSError / 编译 SyntaxError /
fetch_entries 缺失与非列表）与 main() 全段（含 reconfigure 三路：
成功 / AttributeError / ValueError、argv 不足、脚本不存在、stdin
配置读入、try 块成功与异常、__main__ 入口）；QML 一字未动。

Part 5 至此收口：ott_script_runner.py 剩余 41 缺失句（ADR-570 轮
全量报告 coverage_adr570_src.txt：1033、1043、1048、1050->1046、
1062-1063、1068-1069、1076、1080、1088-1130、1134）。

夹具：run_script 会把 sys.modules["httpx"] 换成门控替身，模块级
autouse fixture 在每则测试后恢复原 httpx（否则后续测试的 httpx
导入被污染）；_install_dns_pin 在 A8 经记录桩隔离，不碰真实
socket.getaddrinfo（真实 pin 函数本身 ADR-570 已收）；main 的重
操作（_set_resource_limits / _apply_landlock / _apply_seccomp /
_preload_allowed_modules / run_script）在 B 组经 monkeypatch 隔离，
绝不在测试进程内设 RLIMIT_NPROC=0 或真实加 Landlock/seccomp；
main 的 stdin 经 StringIO/桩隔离；子进程方式跑 __main__ 不计入父
进程 coverage，C2 改用 runpy 以 __main__ 之名在进程内执行模块，
只走 argv 不足分支即退出，不触重操作；安全 builtins 禁了
globals/dir/getattr（见 _build_safe_builtins 的 banned 集），脚本内
无法自省 globals；A2/A3 的注入与否改用裸名引用观测：名字被注入进
safe_globals 时解析成功、未注入时 NameError。字面值断言纪律
（ADR-567 B5 教训：自引用恒成立）——期望值一律用字面值。
"""

from __future__ import annotations

import io
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from src.backend.integration import ott_script_runner as runner


@pytest.fixture(autouse=True)
def _sandbox_available(monkeypatch):
    """run_script 的双沙箱可用性门禁钉为可用（ADR-648）。

    Landlock/seccomp 是 Linux 专属：macOS/Windows 上两者皆不可用，
    run_script 按设计拒绝执行，A 组测的脚本执行分支根本走不到。
    本文件测的是门禁之后的执行逻辑，门禁拒绝路径由既有测试覆盖；
    钉可用后三平台都真走被测分支。
    """
    monkeypatch.setattr(runner, "landlock_available", lambda: True)
    monkeypatch.setattr(runner, "seccomp_available", lambda: True)


@pytest.fixture(autouse=True)
def _restore_httpx():
    """run_script 会替换 sys.modules["httpx"]，每则测试后恢复原模块。"""
    original = sys.modules.get("httpx")
    try:
        yield
    finally:
        if original is not None:
            sys.modules["httpx"] = original
        else:
            sys.modules.pop("httpx", None)


def _write_script(tmp_path: Path, name: str, source: str) -> Path:
    script = tmp_path / name
    script.write_text(source, encoding="utf-8")
    return script


# ── A. run_script ────────────────────────────────────────────────────


def test_a1_secrets_injected_into_script_globals(tmp_path) -> None:
    """secrets 非空时脚本 globals 注入 sandbox，可读一次性凭据（1043）。"""
    script = _write_script(
        tmp_path,
        "secret.py",
        "def fetch_entries():\n    return [{'token': sandbox.get_secret('k')}]\n",
    )
    r, w = os.pipe()
    os.write(w, b"api-token-123")
    os.close(w)
    result = runner.run_script(str(script), secrets={"k": r})
    assert result == [{"token": "api-token-123"}]


def test_a2_builtins_module_skipped_in_preimport_loop(tmp_path, monkeypatch) -> None:
    """预导入循环遇 builtins 跳过、不注入进脚本 globals（1048）。"""
    monkeypatch.setattr(runner, "ALLOWED_MODULES", frozenset({"builtins", "json"}))
    script = _write_script(
        tmp_path,
        "builtins_probe.py",
        "def fetch_entries():\n"
        "    try:\n"
        "        builtins\n"
        "        return [{'leaked': True}]\n"
        "    except NameError:\n"
        "        return [{'leaked': False}]\n",
    )
    result = runner.run_script(str(script))
    assert result == [{"leaked": False}]


def test_a3_failed_import_skipped_in_preimport_loop(tmp_path, monkeypatch) -> None:
    """预导入循环遇导入失败模块（返回 None）跳过、不注入 None（1050->1046）。"""
    monkeypatch.setattr(
        runner, "ALLOWED_MODULES", frozenset({"no_such_mod_xyz", "json"})
    )
    script = _write_script(
        tmp_path,
        "import_none_probe.py",
        "def fetch_entries():\n"
        "    try:\n"
        "        no_such_mod_xyz\n"
        "        return [{'injected_none': True}]\n"
        "    except NameError:\n"
        "        return [{'injected_none': False}]\n",
    )
    result = runner.run_script(str(script))
    assert result == [{"injected_none": False}]


def test_a4_unreadable_script_raises_runtime_error() -> None:
    """读脚本抛 OSError 时转 RuntimeError（1062-1063）。"""
    with pytest.raises(RuntimeError, match="无法读取脚本"):
        runner.run_script("/nonexistent/no_such_script.py")


def test_a5_syntax_error_raises_runtime_error(tmp_path) -> None:
    """脚本语法错误时转 RuntimeError（1068-1069）。"""
    script = _write_script(tmp_path, "bad_syntax.py", "def fetch_entries(:\n")
    with pytest.raises(RuntimeError, match="脚本语法错误"):
        runner.run_script(str(script))


def test_a6_missing_fetch_entries_raises_runtime_error(tmp_path) -> None:
    """脚本未定义 fetch_entries() 时报 RuntimeError（1076）。"""
    script = _write_script(tmp_path, "no_fetch.py", "x = 1\n")
    with pytest.raises(RuntimeError, match="脚本未定义 fetch_entries"):
        runner.run_script(str(script))


def test_a7_non_list_result_raises_runtime_error(tmp_path) -> None:
    """fetch_entries() 返回非列表时报 RuntimeError（1080）。"""
    script = _write_script(
        tmp_path,
        "non_list.py",
        "def fetch_entries():\n    return {'a': 1}\n",
    )
    with pytest.raises(RuntimeError, match="fetch_entries.*必须返回列表"):
        runner.run_script(str(script))


def test_a8_dns_pin_installed_only_with_nonempty_allowlist(
    tmp_path, monkeypatch
) -> None:
    """白名单非空时安装 DNS pin、空时不安装（1033）。"""
    calls: list[None] = []
    monkeypatch.setattr(runner, "_install_dns_pin", lambda: calls.append(None))
    script = _write_script(
        tmp_path,
        "ok.py",
        "def fetch_entries():\n    return [{'title': 'T', 'content': 'C'}]\n",
    )
    runner.run_script(str(script))
    assert calls == []
    runner.run_script(str(script), network_allowlist=["example.com"])
    assert calls == [None]


# ── B. main()（重操作全部隔离）────────────────────────────────────────


@pytest.fixture
def _main_stubs(monkeypatch):
    """隔离 main 的重操作：资源限制 / Landlock / seccomp / 预导入 / 执行。"""
    calls: dict[str, list] = {"run_script": []}
    monkeypatch.setattr(runner, "_preload_allowed_modules", lambda: None)
    monkeypatch.setattr(runner, "_set_resource_limits", lambda: None)
    monkeypatch.setattr(runner, "_apply_landlock", lambda *a, **k: None)
    monkeypatch.setattr(runner, "_apply_seccomp", lambda: None)

    def _fake_run_script(path, secrets=None, allowlist=None):
        calls["run_script"].append((path, secrets, allowlist))
        return [{"title": "T", "content": "C"}]

    monkeypatch.setattr(runner, "run_script", _fake_run_script)
    return calls


class _TtyStdin(io.StringIO):
    """isatty() 为真的 stdin 桩：read 被调用即证明 TTY 分支被错走。"""

    def isatty(self) -> bool:
        return True

    def read(self, *args, **kwargs):  # type: ignore[override]
        raise AssertionError("TTY stdin must not be read")


class _ValueErrorStream:
    """reconfigure 抛 ValueError 的流桩：write 只记录，不真写。"""

    def __init__(self) -> None:
        self.written: list[str] = []

    def reconfigure(self, **kwargs) -> None:
        raise ValueError("no reconfigure")

    def write(self, s: str) -> int:
        self.written.append(s)
        return len(s)

    def flush(self) -> None:
        pass


class _RecordingTextStream(io.TextIOWrapper):
    """记录 reconfigure 调用的真实文本流（成功路径）。"""

    def __init__(self) -> None:
        super().__init__(io.BytesIO(), encoding="utf-8", write_through=True)
        self.reconfigure_calls: list[dict] = []

    def reconfigure(self, *args, **kwargs):
        self.reconfigure_calls.append(kwargs)
        return super().reconfigure(*args, **kwargs)

    def text(self) -> str:
        self.flush()
        return self.buffer.getvalue().decode("utf-8")


def test_b1_no_argv_returns_1(monkeypatch, _main_stubs) -> None:
    """argv 不足 2 个时打印用法、返回 1（1094-1096）。"""
    err = io.StringIO()
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", err)
    assert runner.main([]) == 1
    assert "用法" in err.getvalue()


def test_b2_missing_script_returns_1(monkeypatch, _main_stubs) -> None:
    """脚本文件不存在时打印提示、返回 1（1099-1101）。"""
    err = io.StringIO()
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", err)
    assert runner.main(["prog", "/nonexistent/x.py"]) == 1
    assert "脚本不存在" in err.getvalue()


def test_b3_stdin_json_config_passed_to_run_script(
    tmp_path, monkeypatch, _main_stubs
) -> None:
    """非 TTY stdin 时读 JSON 配置、传给 run_script，成功返回 0（1106-1107、1110-1127）。"""
    script = _write_script(
        tmp_path,
        "ok.py",
        "def fetch_entries():\n    return [{'title': 'T', 'content': 'C'}]\n",
    )
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({"secrets": {}, "network_allowlist": ["example.com"]})),
    )
    assert runner.main(["prog", str(script)]) == 0
    assert json.loads(out.getvalue()) == [{"title": "T", "content": "C"}]
    assert _main_stubs["run_script"] == [(str(script), None, ["example.com"])]


def test_b4_tty_stdin_skips_config_read(tmp_path, monkeypatch, _main_stubs) -> None:
    """TTY stdin 时不读配置，run_script 拿到空 secrets 与空白名单（1106 假分支）。"""
    script = _write_script(
        tmp_path,
        "ok.py",
        "def fetch_entries():\n    return [{'title': 'T', 'content': 'C'}]\n",
    )
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    monkeypatch.setattr(sys, "stdin", _TtyStdin())
    assert runner.main(["prog", str(script)]) == 0
    assert _main_stubs["run_script"] == [(str(script), None, [])]


def test_b5_reconfigure_value_error_is_swallowed(
    tmp_path, monkeypatch, _main_stubs
) -> None:
    """流 reconfigure 抛 ValueError 时吞掉、照常返回 0（1091-1092）。"""
    script = _write_script(
        tmp_path,
        "ok.py",
        "def fetch_entries():\n    return [{'title': 'T', 'content': 'C'}]\n",
    )
    out = _ValueErrorStream()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", _ValueErrorStream())
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert runner.main(["prog", str(script)]) == 0
    assert '"title"' in "".join(out.written)


def test_b6_run_script_exception_returns_1(tmp_path, monkeypatch, _main_stubs) -> None:
    """run_script 抛错时打 traceback、返回 1（1128-1130）。"""
    monkeypatch.setattr(
        runner,
        "run_script",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    script = _write_script(
        tmp_path,
        "ok.py",
        "def fetch_entries():\n    return [{'title': 'T', 'content': 'C'}]\n",
    )
    err = io.StringIO()
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", err)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert runner.main(["prog", str(script)]) == 1
    assert "Traceback" in err.getvalue()
    assert "boom" in err.getvalue()


def test_b7_reconfigure_success_on_both_streams(
    tmp_path, monkeypatch, _main_stubs
) -> None:
    """流支持 reconfigure 时两路都被强制 UTF-8、结果照常输出（1088-1092 成功路）。"""
    script = _write_script(
        tmp_path,
        "ok.py",
        "def fetch_entries():\n    return [{'title': 'T', 'content': 'C'}]\n",
    )
    out = _RecordingTextStream()
    err = _RecordingTextStream()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert runner.main(["prog", str(script)]) == 0
    assert out.reconfigure_calls == [{"encoding": "utf-8"}]
    assert err.reconfigure_calls == [{"encoding": "utf-8"}]
    assert json.loads(out.text()) == [{"title": "T", "content": "C"}]


# ── C. __main__ 入口 ──────────────────────────────────────────────────


def test_c1_main_entry_exits_1_without_args() -> None:
    """以脚本方式无参运行：__main__ 行走 sys.exit(main(argv))，退出 1（1133-1134）。"""
    proc = subprocess.run(
        [sys.executable, str(Path(runner.__file__).resolve())],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 1
    assert "用法" in proc.stderr


def test_c2_main_entry_executes_in_process_via_runpy(monkeypatch) -> None:
    """runpy 以 __main__ 之名在进程内执行模块：走 sys.exit(main(argv)) 行（1134）。

    子进程方式（C1）不计入父进程 coverage；本则只走 argv 不足分支即
    退出，不触重操作，补上 1134 行的进程内覆盖。
    """
    monkeypatch.setattr(sys, "argv", ["ott_script_runner.py"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(Path(runner.__file__).resolve()), run_name="__main__")
    assert exc.value.code == 1
