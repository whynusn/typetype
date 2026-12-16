"""更新签名清单生成脚本目标测试（ADR-519）。

``scripts/gen_version_manifest.py`` 是 CI 发版链的签名一步：把构建产物
的 tag / assets / sha256 写成 ``version.json`` 并做 Ed25519 签名，客户端
``update_checker.py`` 凭公钥验签后才认新版本。生成侧此前零目标测试，
只有 ``test_builtin_default_source.py`` 断言文件名存在；验签侧
（``tests/test_update_checker.py``）则用手写 canonical JSON 自签，
生成与验签两端从未用同一份真实产物对过账。

本文件锁死生成侧全部行为，并以“脚本子进程生成 → 真实 UpdateChecker
验签”收口端到端：签名对象（剔除 signature 键的 canonical JSON，
sort_keys + ensure_ascii=False + 紧凑分隔符）两端必须同一口径，
任一端改口径都会让端到端测试失败。
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.integration.update_checker import UpdateChecker

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "gen_version_manifest.py"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "build-release.yml"

_spec = importlib.util.spec_from_file_location("gen_version_manifest", SCRIPT)
assert _spec is not None and _spec.loader is not None
gen = importlib.util.module_from_spec(_spec)
sys.modules["gen_version_manifest"] = gen
_spec.loader.exec_module(gen)

LINUX = "typetype-linux-amd64.tar.gz"
WINDOWS = "typetype-windows-amd64.zip"
LINUX_URL = "https://github.com/whynusn/typetype/releases/download/v0.5.0/" + LINUX
WINDOWS_URL = "https://github.com/whynusn/typetype/releases/download/v0.5.0/" + WINDOWS
HASH_LINUX = "ab" * 32
HASH_WINDOWS = "cd" * 32
ASSETS_ARG = f"{LINUX}={LINUX_URL},{WINDOWS}={WINDOWS_URL}"
HASHES_ARG = f"{LINUX}={HASH_LINUX},{WINDOWS}={HASH_WINDOWS}"


def _make_key() -> tuple[Ed25519PrivateKey, str, str]:
    """生成一对新 key，返回 (私钥对象, 私钥 hex, 公钥 hex)。"""
    private_key = Ed25519PrivateKey.generate()
    secret = private_key.private_bytes_raw().hex()
    pubkey = private_key.public_key().public_bytes_raw().hex()
    return private_key, secret, pubkey


def _run_main(monkeypatch, tmp_path, argv, secret, env_extra=None):
    """以给定 argv / 环境跑 ``main()``，返回 (out_path, capsys)。"""
    monkeypatch.setattr(sys, "argv", ["gen_version_manifest.py", *argv])
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", secret)
    for name in ("UPDATE_VERSION", "UPDATE_ASSETS", "UPDATE_SHA256", "UPDATE_OUT"):
        monkeypatch.delenv(name, raising=False)
    if env_extra:
        for name, value in env_extra.items():
            monkeypatch.setenv(name, value)
    out_path = tmp_path / "version.json"
    return out_path


def _happy_argv(tmp_path):
    return [
        "--version",
        "v0.5.0",
        "--assets",
        ASSETS_ARG,
        "--sha256",
        HASHES_ARG,
        "--out",
        str(tmp_path / "version.json"),
    ]


# ---- _normalize_sha256 ----


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (HASH_LINUX, HASH_LINUX),
        (HASH_LINUX.upper(), HASH_LINUX),  # 大写折小写
        ("sha256:" + HASH_LINUX, HASH_LINUX),  # 前缀剥离
        ("sha256:" + HASH_LINUX.upper(), HASH_LINUX),  # 前缀 + 大写
        ("  " + HASH_LINUX + "  ", HASH_LINUX),  # 两端空白
        ("ab" * 31, ""),  # 62 字符：太短
        ("ab" * 33, ""),  # 66 字符：太长
        ("zz" * 32, ""),  # 非 hex
        ("", ""),
        (None, ""),
    ],
)
def test_normalize_sha256(raw, expected):
    assert gen._normalize_sha256(raw) == expected


# ---- _parse_pairs ----


def test_parse_pairs_happy_and_value_with_equals():
    pairs = gen._parse_pairs("a=https://x/?q=1&v=2,b=plain")
    assert pairs == {"a": "https://x/?q=1&v=2", "b": "plain"}


def test_parse_pairs_skips_empty_items():
    assert gen._parse_pairs("a=1,,b=2,") == {"a": "1", "b": "2"}


@pytest.mark.parametrize("bad", ["no-equals", "=novalue", "noname=", "a=1,a=2"])
def test_parse_pairs_rejects(bad):
    with pytest.raises(SystemExit):
        gen._parse_pairs(bad)


# ---- _canonical_bytes ----


def test_canonical_bytes_sorted_compact_and_non_ascii():
    manifest = {"version": "v0.5.0", "assets": [{"name": "中文名"}]}
    raw = gen._canonical_bytes(manifest)
    assert raw == (
        b'{"assets":[{"name":"\xe4\xb8\xad\xe6\x96\x87\xe5\x90\x8d"}],'
        b'"version":"v0.5.0"}'
    )
    # 键序无关：同一内容换个插入顺序仍得同一字节串
    shuffled = {"assets": [{"name": "中文名"}], "version": "v0.5.0"}
    assert gen._canonical_bytes(shuffled) == raw


# ---- _load_private_key ----


def test_load_private_key_missing_env(monkeypatch, capsys):
    monkeypatch.delenv("UPDATE_SIGNING_SECRET_KEY", raising=False)
    with pytest.raises(SystemExit):
        gen._load_private_key()
    assert "UPDATE_SIGNING_SECRET_KEY" in capsys.readouterr().err


def test_load_private_key_bad_hex(monkeypatch):
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", "zz" * 32)
    with pytest.raises(SystemExit):
        gen._load_private_key()


@pytest.mark.parametrize("secret", ["ab" * 31, "ab" * 33])
def test_load_private_key_bad_length(monkeypatch, secret):
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", secret)
    with pytest.raises(SystemExit):
        gen._load_private_key()


def test_load_private_key_prefixed_and_round_trip(monkeypatch):
    _, secret, pubkey = _make_key()
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", f"ed25519:{secret}")
    key = gen._load_private_key()
    assert key.public_key().public_bytes_raw().hex() == pubkey


# ---- main() 正常路径 ----


def test_main_happy_path(monkeypatch, tmp_path, capsys):
    _, secret, pubkey = _make_key()
    out_path = _run_main(monkeypatch, tmp_path, _happy_argv(tmp_path), secret)
    gen.main()
    err = capsys.readouterr().err
    assert f"UPDATE_SIGNING_PUBKEY={pubkey}" in err
    assert "version=v0.5.0" in err
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["version"] == "v0.5.0"
    assert data["assets"] == [
        {"name": LINUX, "url": LINUX_URL, "sha256": HASH_LINUX},
        {"name": WINDOWS, "url": WINDOWS_URL, "sha256": HASH_WINDOWS},
    ]
    signature = data["signature"]
    assert len(signature) == 128
    assert bytes.fromhex(signature)
    # 自验：派生公钥验得过当次签名
    checker = UpdateChecker(client=MagicMock(), update_pubkey=pubkey)
    assert checker._verify_manifest_signature(data, signature)


def test_main_normalizes_sha256_in_output(monkeypatch, tmp_path):
    _, secret, _ = _make_key()
    argv = [
        "--version",
        "v0.5.0",
        "--assets",
        ASSETS_ARG,
        "--sha256",
        f"{LINUX}=sha256:{HASH_LINUX.upper()},{WINDOWS}={HASH_WINDOWS.upper()}",
        "--out",
        str(tmp_path / "version.json"),
    ]
    _run_main(monkeypatch, tmp_path, argv, secret)
    gen.main()
    data = json.loads((tmp_path / "version.json").read_text(encoding="utf-8"))
    assert [a["sha256"] for a in data["assets"]] == [HASH_LINUX, HASH_WINDOWS]


def test_main_env_fallback_and_cli_precedence(monkeypatch, tmp_path):
    _, secret, _ = _make_key()
    env_extra = {
        "UPDATE_VERSION": "v0.5.0",
        "UPDATE_ASSETS": ASSETS_ARG,
        "UPDATE_SHA256": HASHES_ARG,
        "UPDATE_OUT": str(tmp_path / "env-version.json"),
    }
    # 只给 --out 之外的全部走环境变量
    _run_main(monkeypatch, tmp_path, [], secret, env_extra)
    monkeypatch.setattr(sys, "argv", ["gen_version_manifest.py"])
    gen.main()
    assert (tmp_path / "env-version.json").exists()
    # CLI 优先于环境变量：--version 覆盖 UPDATE_VERSION
    argv = [
        "--version",
        "v0.6.0",
        "--out",
        str(tmp_path / "cli-version.json"),
    ]
    _run_main(monkeypatch, tmp_path, argv, secret, env_extra)
    gen.main()
    data = json.loads((tmp_path / "cli-version.json").read_text(encoding="utf-8"))
    assert data["version"] == "v0.6.0"


# ---- main() 报错路径 ----


def _expect_main_exit(monkeypatch, tmp_path, argv, secret, needle, capsys):
    _run_main(monkeypatch, tmp_path, argv, secret)
    with pytest.raises(SystemExit) as excinfo:
        gen.main()
    assert excinfo.value.code == 1
    assert needle in capsys.readouterr().err


def test_main_missing_version(monkeypatch, tmp_path, capsys):
    _, secret, _ = _make_key()
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        ["--assets", ASSETS_ARG, "--sha256", HASHES_ARG],
        secret,
        "--version",
        capsys,
    )


def test_main_missing_assets(monkeypatch, tmp_path, capsys):
    _, secret, _ = _make_key()
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        ["--version", "v0.5.0", "--sha256", HASHES_ARG],
        secret,
        "--assets",
        capsys,
    )


def test_main_missing_sha256(monkeypatch, tmp_path, capsys):
    _, secret, _ = _make_key()
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        ["--version", "v0.5.0", "--assets", ASSETS_ARG],
        secret,
        "--sha256",
        capsys,
    )


def test_main_rejects_http_and_relative_url(monkeypatch, tmp_path, capsys):
    _, secret, _ = _make_key()
    http_assets = f"{LINUX}=http://example.com/{LINUX},{WINDOWS}={WINDOWS_URL}"
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        [
            "--version",
            "v0.5.0",
            "--assets",
            http_assets,
            "--sha256",
            HASHES_ARG,
            "--out",
            str(tmp_path / "version.json"),
        ],
        secret,
        "https",
        capsys,
    )
    relative_assets = f"{LINUX}=releases/{LINUX},{WINDOWS}={WINDOWS_URL}"
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        [
            "--version",
            "v0.5.0",
            "--assets",
            relative_assets,
            "--sha256",
            HASHES_ARG,
            "--out",
            str(tmp_path / "version.json"),
        ],
        secret,
        "https",
        capsys,
    )


def test_main_sha256_set_mismatch(monkeypatch, tmp_path, capsys):
    _, secret, _ = _make_key()
    base = ["--version", "v0.5.0", "--assets", ASSETS_ARG]
    # 缺一个
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        [
            *base,
            "--sha256",
            f"{LINUX}={HASH_LINUX}",
            "--out",
            str(tmp_path / "version.json"),
        ],
        secret,
        f"缺少: {WINDOWS}",
        capsys,
    )
    # 多一个
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        [
            *base,
            "--sha256",
            HASHES_ARG + ",extra.tar.gz=" + HASH_LINUX,
            "--out",
            str(tmp_path / "version.json"),
        ],
        secret,
        "多余: extra.tar.gz",
        capsys,
    )


def test_main_illegal_sha256_value(monkeypatch, tmp_path, capsys):
    _, secret, _ = _make_key()
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        [
            "--version",
            "v0.5.0",
            "--assets",
            ASSETS_ARG,
            "--sha256",
            f"{LINUX}=zz{HASH_LINUX[2:]},{WINDOWS}={HASH_WINDOWS}",
            "--out",
            str(tmp_path / "version.json"),
        ],
        secret,
        f"资产 {LINUX} 的 sha256 非法",
        capsys,
    )


def test_main_unwritable_out(monkeypatch, tmp_path, capsys):
    _, secret, _ = _make_key()
    _expect_main_exit(
        monkeypatch,
        tmp_path,
        [
            "--version",
            "v0.5.0",
            "--assets",
            ASSETS_ARG,
            "--sha256",
            HASHES_ARG,
            "--out",
            str(tmp_path / "no-such-dir" / "version.json"),
        ],
        secret,
        "写入失败",
        capsys,
    )


# ---- 端到端：脚本子进程生成 → 真实 UpdateChecker 验签 ----


def _generate_via_subprocess(tmp_path, secret):
    out_path = tmp_path / "version.json"
    env = dict(os.environ)
    env["UPDATE_SIGNING_SECRET_KEY"] = secret
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--version",
            "v0.5.0",
            "--assets",
            ASSETS_ARG,
            "--sha256",
            HASHES_ARG,
            "--out",
            str(out_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, proc.stderr
    return out_path, proc.stderr


def test_end_to_end_generated_manifest_verifies(tmp_path):
    _, secret, pubkey = _make_key()
    out_path, stderr = _generate_via_subprocess(tmp_path, secret)
    assert f"UPDATE_SIGNING_PUBKEY={pubkey}" in stderr
    data = json.loads(out_path.read_text(encoding="utf-8"))
    checker = UpdateChecker(
        client=MagicMock(), update_pubkey=pubkey, current_version="0.1.0"
    )
    assert checker._verify_manifest_signature(data, data["signature"])
    info = checker._build_manifest_info(data, "https://example.invalid/v.json")
    assert info is not None
    assert info.version == "0.5.0"
    assert info.source == "manifest"
    assert [a["name"] for a in info.assets] == [LINUX, WINDOWS]


def test_end_to_end_tamper_and_wrong_key_rejected(tmp_path):
    _, secret, pubkey = _make_key()
    out_path, _ = _generate_via_subprocess(tmp_path, secret)
    data = json.loads(out_path.read_text(encoding="utf-8"))
    checker = UpdateChecker(
        client=MagicMock(), update_pubkey=pubkey, current_version="0.1.0"
    )
    # 篡改版本
    tampered = dict(data)
    tampered["version"] = "v9.9.9"
    assert not checker._verify_manifest_signature(tampered, data["signature"])
    # 篡改资产 URL
    tampered = json.loads(json.dumps(data))
    tampered["assets"][0]["url"] = "https://evil.example.invalid/x.tar.gz"
    assert not checker._verify_manifest_signature(tampered, data["signature"])
    # 错公钥
    _, _, other_pubkey = _make_key()
    wrong = UpdateChecker(
        client=MagicMock(), update_pubkey=other_pubkey, current_version="0.1.0"
    )
    assert not wrong._verify_manifest_signature(data, data["signature"])
    assert wrong._build_manifest_info(data, "https://example.invalid/v.json") is None


# ---- CI 接线锁定 ----


def test_build_release_invokes_generator_and_checks_pubkey():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "python scripts/gen_version_manifest.py" in text
    for flag in ("--version", "--assets", "--sha256", "--out"):
        assert flag in text
    # 工作流核对签名私钥派生公钥与 update_checker.py 内置公钥一致，
    # 否则 CI 生成的清单客户端验不过
    assert "UPDATE_PUBKEY" in text
    assert "UPDATE_SIGNING_SECRET_KEY" in text
    assert "sed -n 's/^UPDATE_PUBKEY" in text
