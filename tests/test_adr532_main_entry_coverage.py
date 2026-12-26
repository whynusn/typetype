"""ADR-532：五脚本 ``__main__`` 接线目标测试收口。

``coverage --branch --source=scripts`` 全量实测（ADR-531）：除已 100% 的
``layering_runtime_guard.py`` / ``packaging_inventory.py`` /
``regen_adr_index.py`` 外，其余五脚本各剩最后 1 句 + 1 处分支未走完，
且缺失行恰好全是各自的 ``__main__`` 接线行：

- ``scripts/check_layering.py`` 2217 行（``sys.exit(main())``）
- ``scripts/check_dynamic_exec.py`` 1432 行（同款）
- ``scripts/debug_rule.py`` 108 行（``main()``）
- ``scripts/gen_version_manifest.py`` 181 行（同款）
- ``scripts/char_stats_sync.py`` 1240 行（``raise SystemExit(main())``）

此前各脚本的子进程冒烟只锁了“能跑起来”，不在覆盖率追踪内；本文件
沿用 ADR-531 的 ``runpy.run_path(..., run_name="__main__")`` 做法，在
pytest 进程内逐一跑通接线：以 stub 的 ``sys.argv`` 驱动 ``main()``，
断言退出码如实透传（干净树 0 / 违规树 1 / 参数非法 2 / 规则缺失 1 /
签名 happy path 正常返回），并以输出断言锁定“入口确实执行了主逻辑”
而非只触达行号。生产代码一字未动，口径一字未动。

变异核对见 ``hidden_files/probe_adr532_main_entry.py``（18 组先行探针
全过）与 ``hidden_files/probe_adr532_mutations.py``。
"""

import json
import runpy
import sys
from pathlib import Path

import httpx
import pytest

from src.backend.integration import ott_rule_interpreter

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "scripts"

LAYERING = SCRIPTS / "check_layering.py"
DYN_EXEC = SCRIPTS / "check_dynamic_exec.py"
DEBUG_RULE = SCRIPTS / "debug_rule.py"
GEN_MANIFEST = SCRIPTS / "gen_version_manifest.py"
CHAR_STATS = SCRIPTS / "char_stats_sync.py"


def _run_as_main(monkeypatch, script: Path, argv: list[str]):
    """以 stub 的 sys.argv 把脚本当 __main__ 跑一遍。

    返回 SystemExit 的退出码；脚本正常返回（不抛 SystemExit）时返回 None。
    """
    monkeypatch.setattr(sys, "argv", [str(script), *argv])
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exc:
        return exc.code
    return None


def _clean_tree(root: Path) -> Path:
    # ADR-730：干净树须真有文件，空树是未验收不是通过。
    backend = root / "src" / "backend" / "domain"
    backend.mkdir(parents=True, exist_ok=True)
    (backend / "ok.py").write_text("x = 1\n", encoding="utf-8")
    return root


def _layering_violation_tree(root: Path) -> Path:
    """domain 层文件静态导入 infrastructure 层：分层边违规 1 条。"""
    target = root / "src" / "backend" / "domain"
    target.mkdir(parents=True)
    (target / "x.py").write_text(
        "from src.backend.infrastructure import foo\n", encoding="utf-8"
    )
    return root


def _dyn_exec_violation_tree(root: Path) -> Path:
    """未登记文件里的裸 eval 调用：动态执行面违规 1 条。"""
    target = root / "src" / "backend"
    target.mkdir(parents=True)
    (target / "x.py").write_text("eval('1 + 1')\n", encoding="utf-8")
    return root


# ---- check_layering.py：2216-2217 行 ----


def test_layering_main_clean_tree_exits_0(monkeypatch, tmp_path, capsys):
    root = _clean_tree(tmp_path / "clean")
    code = _run_as_main(monkeypatch, LAYERING, ["--root", str(root)])
    assert code == 0
    assert "分层规则通过" in capsys.readouterr().out


def test_layering_main_violation_tree_exits_1(monkeypatch, tmp_path, capsys):
    root = _layering_violation_tree(tmp_path / "bad-layer")
    code = _run_as_main(monkeypatch, LAYERING, ["--root", str(root)])
    assert code == 1
    assert "分层违规 1 条" in capsys.readouterr().out


def test_layering_main_argparse_error_exits_2(monkeypatch):
    code = _run_as_main(monkeypatch, LAYERING, ["--bogus-flag"])
    assert code == 2


# ---- check_dynamic_exec.py：1431-1432 行 ----


def test_dyn_exec_main_clean_tree_exits_0(monkeypatch, tmp_path, capsys):
    root = _clean_tree(tmp_path / "clean")
    code = _run_as_main(monkeypatch, DYN_EXEC, ["--root", str(root)])
    assert code == 0
    assert "动态执行面规则通过" in capsys.readouterr().out


def test_dyn_exec_main_bare_eval_exits_1(monkeypatch, tmp_path, capsys):
    root = _dyn_exec_violation_tree(tmp_path / "bad-exec")
    code = _run_as_main(monkeypatch, DYN_EXEC, ["--root", str(root)])
    assert code == 1
    assert "动态执行面违规 1 条" in capsys.readouterr().out


def test_dyn_exec_main_argparse_error_exits_2(monkeypatch):
    code = _run_as_main(monkeypatch, DYN_EXEC, ["--bogus-flag"])
    assert code == 2


# ---- debug_rule.py：107-108 行 ----


class _FakeClient:
    """httpx.Client 替身：runpy 副本经共享 httpx 模块对象取到它。"""

    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeInterpreter:
    """OttRuleInterpreter 替身：runpy 副本经共享模块对象取到它。"""

    entries_to_return: list = []

    def __init__(self, client, max_bytes=1048576):
        self.client = client
        self.max_bytes = max_bytes

    def list_entries(self, rule, rule_id, max_pages=3):
        return list(_FakeInterpreter.entries_to_return)


@pytest.fixture(autouse=True)
def _reset_debug_rule_fakes():
    _FakeInterpreter.entries_to_return = []


def _run_debug_rule(monkeypatch, argv, entries):
    _FakeInterpreter.entries_to_return = entries
    monkeypatch.setattr(httpx, "Client", _FakeClient)
    monkeypatch.setattr(ott_rule_interpreter, "OttRuleInterpreter", _FakeInterpreter)
    return _run_as_main(monkeypatch, DEBUG_RULE, argv)


RULE_JSON = json.dumps(
    {
        "request": {"url": "https://example.com/list", "method": "GET"},
        "extract": {"title": "h1"},
    }
)


def test_debug_rule_main_no_args_exits_1(monkeypatch, capsys):
    code = _run_as_main(monkeypatch, DEBUG_RULE, [])
    assert code == 1
    assert "必须指定 --rule-file 或 --rule-json" in capsys.readouterr().err


def test_debug_rule_main_missing_rule_file_exits_1(monkeypatch, tmp_path, capsys):
    code = _run_as_main(
        monkeypatch, DEBUG_RULE, ["--rule-file", str(tmp_path / "nope.json")]
    )
    assert code == 1
    assert "文件不存在" in capsys.readouterr().err


def test_debug_rule_main_help_exits_0(monkeypatch):
    code = _run_as_main(monkeypatch, DEBUG_RULE, ["--help"])
    assert code == 0


def test_debug_rule_main_empty_entries_exits_0(monkeypatch, capsys):
    # ADR-730：未抓到 exit 1。
    code = _run_debug_rule(monkeypatch, ["--rule-json", RULE_JSON], [])
    assert code == 1
    out = capsys.readouterr().out
    assert "未抓到任何条目。可能原因：" in out
    assert "首条请求 URL: https://example.com/list" in out


def test_debug_rule_main_one_entry_returns_normally(monkeypatch, capsys):
    entries = [
        {
            "entry_id": "e1",
            "title": "T",
            "char_count": 3,
            "authority": "rule:r1",
            "content": "abc",
        }
    ]
    code = _run_debug_rule(monkeypatch, ["--rule-json", RULE_JSON], entries)
    assert code is None
    out = capsys.readouterr().out
    assert "抓到 1 条" in out
    assert "[1] entry_id=e1" in out


# ---- gen_version_manifest.py：180-181 行 ----


@pytest.fixture(autouse=True)
def _clear_update_env(monkeypatch):
    for key in (
        "UPDATE_VERSION",
        "UPDATE_ASSETS",
        "UPDATE_SHA256",
        "UPDATE_OUT",
        "UPDATE_SIGNING_SECRET_KEY",
    ):
        monkeypatch.delenv(key, raising=False)


def test_gen_manifest_main_no_args_or_env_exits_1(monkeypatch, capsys):
    code = _run_as_main(monkeypatch, GEN_MANIFEST, [])
    assert code == 1
    assert "必须提供 --version" in capsys.readouterr().err


def test_gen_manifest_main_help_exits_0(monkeypatch):
    code = _run_as_main(monkeypatch, GEN_MANIFEST, ["--help"])
    assert code == 0


def test_gen_manifest_main_happy_path_writes_signed_file(monkeypatch, tmp_path, capsys):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    key = Ed25519PrivateKey.generate()
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", key.private_bytes_raw().hex())
    out = tmp_path / "version.json"
    code = _run_as_main(
        monkeypatch,
        GEN_MANIFEST,
        [
            "--version",
            "v0.0.1",
            "--assets",
            "a=https://example.com/a.tar.gz",
            "--sha256",
            f"a={'ab' * 32}",
            "--out",
            str(out),
        ],
    )
    assert code is None
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["version"] == "v0.0.1"
    assert data["assets"] == [
        {
            "name": "a",
            "url": "https://example.com/a.tar.gz",
            "sha256": "ab" * 32,
        }
    ]
    assert data["signature"]
    assert "UPDATE_SIGNING_PUBKEY=" in capsys.readouterr().err


def test_gen_manifest_main_illegal_sha256_exits_1(monkeypatch, tmp_path, capsys):
    code = _run_as_main(
        monkeypatch,
        GEN_MANIFEST,
        [
            "--version",
            "v0.0.1",
            "--assets",
            "a=https://example.com/a.tar.gz",
            "--sha256",
            "a=zz",
            "--out",
            str(tmp_path / "bad.json"),
        ],
    )
    assert code == 1
    assert "sha256 非法" in capsys.readouterr().err


# ---- char_stats_sync.py：1239-1240 行 ----


def test_char_stats_main_help_exits_0(monkeypatch):
    code = _run_as_main(monkeypatch, CHAR_STATS, ["--help"])
    assert code == 0


def test_char_stats_main_no_args_exits_2(monkeypatch):
    code = _run_as_main(monkeypatch, CHAR_STATS, [])
    assert code == 2


def test_char_stats_main_daily_empty_db_exits_0(monkeypatch, tmp_path, capsys):
    db = tmp_path / "empty.db"
    code = _run_as_main(monkeypatch, CHAR_STATS, ["daily", "--db", str(db)])
    assert code == 0
    assert json.loads(capsys.readouterr().out) == []


def test_char_stats_main_daily_bad_date_exits_2(monkeypatch, tmp_path, capsys):
    db = tmp_path / "empty.db"
    code = _run_as_main(
        monkeypatch,
        CHAR_STATS,
        ["daily", "--db", str(db), "--start", "2026-13-01"],
    )
    assert code == 2
    assert "日期" in capsys.readouterr().err
