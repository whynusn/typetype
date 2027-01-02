"""OTT Repo L1 规则调试脚本目标测试（ADR-524）。

``scripts/debug_rule.py`` 是 L1 声明式规则的手动调试入口：从文件或 CLI
参数加载 rule JSON，实例化 ``OttRuleInterpreter`` 执行 ``list_entries``，
打印每条 entry 的 entry_id / title / char_count / authority / content
前 80 字；无条目时打印四条可能原因并以 0 退出。此前零目标测试，只有
ADR-013 在“删除孤儿脚本”时把它记录为合法调试工具。

本文件锁死加载侧的全部形态与 main() 的打印/透传/退出语义，并以
``--rule-json`` 子进程冒烟收口 ``__main__`` 接线；非 dict 规则此前在
``main()`` 的 ``rule.get(...)`` 处抛 ``AttributeError``（文件侧 JSON
数字还会让 ``"rule" in data`` 抛 ``TypeError``），ADR-524 起
``load_rule`` 直接以退出码 1 干净拒绝。
"""

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "debug_rule.py"

_spec = importlib.util.spec_from_file_location("debug_rule", SCRIPT)
assert _spec is not None and _spec.loader is not None
debug = importlib.util.module_from_spec(_spec)
sys.modules["debug_rule"] = debug
_spec.loader.exec_module(debug)

RULE = {
    "request": {"url": "https://example.com/list?page={page}", "method": "GET"},
    "extract": {"title": "h1"},
    "transform": [{"op": "strip"}],
    "pagination": {"page_param": "page"},
}
RULE_JSON = json.dumps(RULE, ensure_ascii=False)


def _args(rule_file=None, rule_json=None):
    return argparse.Namespace(rule_file=rule_file, rule_json=rule_json)


def _write_rule_file(tmp_path, data, name="my-rule.json"):
    path = tmp_path / name
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


# ---- load_rule：--rule-file ----


def test_load_rule_file_direct_rule_uses_path_stem(tmp_path):
    path = _write_rule_file(tmp_path, RULE)
    rule, rule_id = debug.load_rule(_args(rule_file=str(path)))
    assert rule == RULE
    assert rule_id == "my-rule"


def test_load_rule_file_source_object_unwraps_rule_and_rule_id(tmp_path):
    path = _write_rule_file(tmp_path, {"rule": RULE, "rule_id": "src-1"})
    rule, rule_id = debug.load_rule(_args(rule_file=str(path)))
    assert rule == RULE
    assert rule_id == "src-1"


def test_load_rule_file_source_object_without_rule_id_falls_back_to_stem(tmp_path):
    path = _write_rule_file(tmp_path, {"rule": RULE})
    _, rule_id = debug.load_rule(_args(rule_file=str(path)))
    assert rule_id == "my-rule"


def test_load_rule_file_rule_key_not_dict_treated_as_direct_rule(tmp_path):
    data = {"rule": "not-a-dict", "rule_id": "x"}
    path = _write_rule_file(tmp_path, data)
    rule, rule_id = debug.load_rule(_args(rule_file=str(path)))
    assert rule == data
    assert rule_id == "my-rule"


def test_load_rule_file_missing_exits_1(tmp_path, capsys):
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_file=str(tmp_path / "nope.json")))
    assert excinfo.value.code == 1
    assert "文件不存在" in capsys.readouterr().err


def test_load_rule_file_invalid_json_raises(tmp_path):
    # ADR-730：坏 JSON 干净 exit 1，不裸抛。
    path = _write_rule_file(tmp_path, "{not json")
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_file=str(path)))
    assert excinfo.value.code == 1


def test_load_rule_file_non_dict_json_exits_1(tmp_path, capsys):
    path = _write_rule_file(tmp_path, "[1, 2]")
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_file=str(path)))
    assert excinfo.value.code == 1
    assert "必须是 JSON 对象" in capsys.readouterr().err


def test_load_rule_file_non_dict_scalar_json_exits_1(tmp_path, capsys):
    path = _write_rule_file(tmp_path, "5")
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_file=str(path)))
    assert excinfo.value.code == 1
    assert "必须是 JSON 对象" in capsys.readouterr().err


# ---- load_rule：--rule-json ----


def test_load_rule_json_direct_rule_defaults_to_cli_rule():
    rule, rule_id = debug.load_rule(_args(rule_json=RULE_JSON))
    assert rule == RULE
    assert rule_id == "cli-rule"


def test_load_rule_json_source_object_unwraps_rule_and_rule_id():
    payload = json.dumps({"rule": RULE, "rule_id": "cli-1"}, ensure_ascii=False)
    rule, rule_id = debug.load_rule(_args(rule_json=payload))
    assert rule == RULE
    assert rule_id == "cli-1"


def test_load_rule_json_source_object_without_rule_id_defaults_to_cli_rule():
    payload = json.dumps({"rule": RULE}, ensure_ascii=False)
    _, rule_id = debug.load_rule(_args(rule_json=payload))
    assert rule_id == "cli-rule"


def test_load_rule_json_non_dict_exits_1(capsys):
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_json="[1, 2]"))
    assert excinfo.value.code == 1
    assert "必须是 JSON 对象" in capsys.readouterr().err


def test_load_rule_json_invalid_json_raises():
    # ADR-730：坏 JSON 干净 exit 1，不裸抛。
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args(rule_json="{not json"))
    assert excinfo.value.code == 1


def test_load_rule_neither_source_exits_1(capsys):
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(_args())
    assert excinfo.value.code == 1
    assert "必须指定 --rule-file 或 --rule-json" in capsys.readouterr().err


def test_load_rule_file_wins_when_both_given(tmp_path):
    # ADR-730：两者同给干净拒绝，不静默以文件为准。
    path = _write_rule_file(tmp_path, RULE)
    with pytest.raises(SystemExit) as excinfo:
        debug.load_rule(
            _args(rule_file=str(path), rule_json=json.dumps({"request": {}}))
        )
    assert excinfo.value.code == 1


# ---- main()：解释器与 httpx 均以 fake 替身 ----


class _FakeClient:
    """记录构造参数的 httpx.Client 替身（上下文管理器）。"""

    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        _FakeClient.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeHttpx:
    Client = _FakeClient


class _FakeInterpreter:
    """记录构造与调用参数的 OttRuleInterpreter 替身。"""

    instances = []
    entries_to_return = []

    def __init__(self, client, max_bytes=1048576):
        self.client = client
        self.max_bytes = max_bytes
        _FakeInterpreter.instances.append(self)

    def list_entries(self, rule, rule_id, max_pages=3):
        self.called = (rule, rule_id, max_pages)
        if _FakeInterpreter.entries_to_return is None:
            return None
        return list(_FakeInterpreter.entries_to_return)


@pytest.fixture(autouse=True)
def _reset_fakes():
    _FakeClient.instances.clear()
    _FakeInterpreter.instances.clear()
    _FakeInterpreter.entries_to_return = []


def _run_main(monkeypatch, argv, entries):
    """以给定 argv 跑 main()，解释器返回 entries；返回 capsys 捕获前的调用记录。"""
    from src.backend.integration import ott_rule_interpreter

    _FakeInterpreter.entries_to_return = entries
    monkeypatch.setattr(sys, "argv", ["debug_rule.py", *argv])
    monkeypatch.setattr(debug, "httpx", _FakeHttpx)
    monkeypatch.setattr(ott_rule_interpreter, "OttRuleInterpreter", _FakeInterpreter)
    return _FakeInterpreter, _FakeClient


def _entry(
    entry_id="e1",
    title="标题一",
    char_count=42,
    authority="rule:r1",
    content="正文内容",
):
    return {
        "entry_id": entry_id,
        "title": title,
        "char_count": char_count,
        "authority": authority,
        "content": content,
    }


def test_main_happy_path_prints_rule_and_entries(monkeypatch, capsys):
    _run_main(monkeypatch, ["--rule-json", RULE_JSON], [_entry()])
    debug.main()
    out = capsys.readouterr().out
    assert "rule_id: cli-rule" in out
    assert (
        "request: {'url': 'https://example.com/list?page={page}', 'method': 'GET'}"
        in out
    )
    assert "extract: {'title': 'h1'}" in out
    assert "transform: [{'op': 'strip'}]" in out
    assert "pagination: {'page_param': 'page'}" in out
    assert "-" * 60 in out
    assert "抓到 1 条" in out
    assert "[1] entry_id=e1" in out
    assert "title='标题一'" in out
    assert "char_count=42" in out
    assert "authority=rule:r1" in out
    assert "content='正文内容'" in out
    interpreter = _FakeInterpreter.instances[0]
    assert interpreter.called == (RULE, "cli-rule", 3)
    assert interpreter.max_bytes == 1048576
    assert _FakeClient.instances[0].kwargs == {
        "timeout": 10.0,
        "trust_env": False,
    }


def test_main_passes_max_pages_and_max_bytes_through(monkeypatch, capsys):
    _run_main(
        monkeypatch,
        ["--rule-json", RULE_JSON, "--max-pages", "7", "--max-bytes", "512"],
        [_entry()],
    )
    debug.main()
    capsys.readouterr()
    interpreter = _FakeInterpreter.instances[0]
    assert interpreter.called[2] == 7
    assert interpreter.max_bytes == 512


def test_main_empty_entries_prints_reasons_and_exits_1(monkeypatch, capsys):
    _run_main(monkeypatch, ["--rule-json", RULE_JSON], [])
    with pytest.raises(SystemExit) as excinfo:
        debug.main()
    assert excinfo.value.code == 1  # ADR-730：未抓到不许绿灯
    out = capsys.readouterr().out
    assert "未抓到任何条目。可能原因：" in out
    assert "URL 校验失败" in out
    assert "网络请求失败" in out
    assert "extract 规则未匹配到任何字段" in out
    assert "首条请求 URL: https://example.com/list?page={page}" in out


def test_main_none_entries_takes_empty_path(monkeypatch, capsys):
    _run_main(monkeypatch, ["--rule-json", RULE_JSON], None)
    with pytest.raises(SystemExit) as excinfo:
        debug.main()
    assert excinfo.value.code == 1  # ADR-730：未抓到不许绿灯
    assert "未抓到任何条目" in capsys.readouterr().out


def test_main_empty_entries_without_request_url_shows_na(monkeypatch, capsys):
    rule_json = json.dumps({"extract": {}}, ensure_ascii=False)
    _run_main(monkeypatch, ["--rule-json", rule_json], [])
    with pytest.raises(SystemExit) as excinfo:
        debug.main()
    assert excinfo.value.code == 1  # ADR-730：未抓到不许绿灯
    assert "首条请求 URL: N/A" in capsys.readouterr().out


def test_main_content_preview_truncates_to_80_and_flattens_newlines(
    monkeypatch, capsys
):
    long_content = "a" * 70 + "\n" + "b" * 30
    _run_main(monkeypatch, ["--rule-json", RULE_JSON], [_entry(content=long_content)])
    debug.main()
    out = capsys.readouterr().out
    assert "content='" + "a" * 70 + " " + "b" * 9 + "'" in out


def test_main_entry_missing_keys_use_defaults(monkeypatch, capsys):
    _run_main(monkeypatch, ["--rule-json", RULE_JSON], [{}])
    debug.main()
    out = capsys.readouterr().out
    assert "[1] entry_id=" in out
    assert "title=''" in out
    assert "char_count=0" in out
    assert "authority=" in out
    assert "content=''" in out


def test_main_numbers_multiple_entries(monkeypatch, capsys):
    _run_main(
        monkeypatch,
        ["--rule-json", RULE_JSON],
        [_entry(entry_id="a"), _entry(entry_id="b", title="标题二")],
    )
    debug.main()
    out = capsys.readouterr().out
    assert "抓到 2 条" in out
    assert "[1] entry_id=a" in out
    assert "[2] entry_id=b" in out
    assert "title='标题二'" in out


def test_main_rule_file_path(monkeypatch, tmp_path, capsys):
    path = _write_rule_file(tmp_path, RULE)
    _run_main(monkeypatch, ["--rule-file", str(path)], [_entry()])
    debug.main()
    out = capsys.readouterr().out
    assert "rule_id: my-rule" in out
    assert _FakeInterpreter.instances[0].called[1] == "my-rule"


# ---- 子进程冒烟：__main__ 接线 ----


def test_cli_no_args_exits_1():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 1
    assert "必须指定 --rule-file 或 --rule-json" in proc.stderr


def test_cli_help_exits_0():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0
    assert "--rule-file" in proc.stdout
    assert "--max-pages" in proc.stdout
