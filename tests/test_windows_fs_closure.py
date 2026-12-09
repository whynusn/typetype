"""ADR-650：Windows 文件系统面收口锁死（行尾 / 文件锁 / symlink）。

ADR-649 点名的下一批平台假设：路径分隔符、文件锁、symlink 权限。
本轮逐项盘点后真问题三类：

1. 仓库无 .gitattributes：Windows 检出（core.autocrlf 默认开）把
   全部文本转 CRLF，updater.sh 亦然；updater.bat 反而是 LF-only，
   cmd.exe 对 LF-only 批处理的标签/goto 解析不可靠。
2. runtime_config 的文件锁只有 fcntl 一条路：Windows 上 fcntl 缺失
   即完全无锁，config.json「读-合并-写」临界区裸奔。改走
   _lock_file_exclusive 双路（fcntl / msvcrt）。
3. 两则测试裸建 symlink：Windows 无管理员/开发者模式时抛
   WinError 1314，测试会以环境错误报红而非跳过。

本文件把修复逐项断言并扫描同类面，新写即报红。
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def test_gitattributes_pins_line_endings() -> None:
    """.gitattributes 锁死：文本 LF、bat CRLF、二进制不转换。"""
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    rules = {
        line.split()[0]: line.split()[1:]
        for line in attrs.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert rules["*"] == ["text=auto", "eol=lf"]
    assert rules["*.bat"] == ["text", "eol=crlf"]
    assert rules["*.cmd"] == ["text", "eol=crlf"]
    for pattern in ("*.png", "*.ttf", "*.qm"):
        assert rules[pattern] == ["binary"], pattern


def test_lock_helper_prefers_fcntl(monkeypatch, tmp_path: Path) -> None:
    """fcntl 在位时走 lockf(LOCK_EX)，不碰 msvcrt。"""
    import src.backend.config.runtime_config as rc

    calls: list[tuple[int, int]] = []
    fake_fcntl = SimpleNamespace(LOCK_EX=2, lockf=lambda fd, op: calls.append((fd, op)))
    fake_msvcrt = SimpleNamespace(
        LK_LOCK=1,
        locking=lambda fd, op, n: (_ for _ in ()).throw(
            AssertionError("不应走 msvcrt")
        ),
    )
    monkeypatch.setattr(rc, "fcntl", fake_fcntl)
    monkeypatch.setattr(rc, "msvcrt", fake_msvcrt)
    target = tmp_path / "config.json"
    with target.open("a+", encoding="utf-8") as f:
        rc._lock_file_exclusive(f)
        assert calls == [(f.fileno(), 2)]


def test_lock_helper_falls_back_to_msvcrt(monkeypatch, tmp_path: Path) -> None:
    """fcntl 缺失（Windows）时走 msvcrt：先 seek(0) 再锁第 0 字节。"""
    import src.backend.config.runtime_config as rc

    calls: list[tuple[int, int, int, int]] = []
    target = tmp_path / "config.json"
    target.write_text("{}", encoding="utf-8")
    with target.open("a+", encoding="utf-8") as f:
        f.seek(2)  # 指针不在 0，验证助手先复位再锁同一区间

        def fake_locking(fd: int, op: int, nbytes: int) -> None:
            calls.append((fd, op, nbytes, f.tell()))

        monkeypatch.setattr(rc, "fcntl", None)
        monkeypatch.setattr(
            rc, "msvcrt", SimpleNamespace(LK_LOCK=1, locking=fake_locking)
        )
        rc._lock_file_exclusive(f)
        assert calls == [(f.fileno(), 1, 1, 0)]


def test_lock_helper_degrades_without_any_backend(monkeypatch, tmp_path: Path) -> None:
    """双后端皆缺失时静默无锁，不抛、不动文件指针。"""
    import src.backend.config.runtime_config as rc

    monkeypatch.setattr(rc, "fcntl", None)
    monkeypatch.setattr(rc, "msvcrt", None)
    target = tmp_path / "config.json"
    target.write_text("{}", encoding="utf-8")
    with target.open("a+", encoding="utf-8") as f:
        f.seek(2)
        rc._lock_file_exclusive(f)
        assert f.tell() == 2


def test_lock_helper_swallows_lock_failure(monkeypatch, tmp_path: Path) -> None:
    """锁失败（OSError / AttributeError）同级降级，不阻断配置读写。"""
    import src.backend.config.runtime_config as rc

    def raise_oserror(fd: int, op: int) -> None:
        raise OSError("lock unavailable")

    monkeypatch.setattr(rc, "fcntl", SimpleNamespace(LOCK_EX=2, lockf=raise_oserror))
    target = tmp_path / "config.json"
    with target.open("a+", encoding="utf-8") as f:
        rc._lock_file_exclusive(f)  # 不抛即过

    monkeypatch.setattr(rc, "fcntl", None)
    monkeypatch.setattr(rc, "msvcrt", SimpleNamespace(LK_LOCK=1))  # 无 locking
    with target.open("a+", encoding="utf-8") as f:
        rc._lock_file_exclusive(f)  # AttributeError 亦降级


def test_lock_backends_import_fallback() -> None:
    """子进程挡住 fcntl/msvcrt 导入，顶层回退分支双双置 None。"""
    code = (
        "import sys\n"
        "class _Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name in ('fcntl', 'msvcrt'):\n"
        "            raise ImportError('blocked for test')\n"
        "        return None\n"
        "sys.meta_path.insert(0, _Block())\n"
        "import src.backend.config.runtime_config as rc\n"
        "assert rc.fcntl is None and rc.msvcrt is None\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stderr


def test_no_bare_fcntl_lock_sites() -> None:
    """生产面加锁只许走 _lock_file_exclusive，防新写 fcntl-only 站点。"""
    offenders: list[str] = []
    for path in sorted((ROOT / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("lockf", "locking")
                and path.name != "runtime_config.py"
            ):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_symlink_creation_is_guarded() -> None:
    """测试面建 symlink 必须在 try 内（Windows 无权限时跳过不报红）。"""
    offenders: list[str] = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        guarded: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                for sub in ast.walk(node):
                    guarded.add(id(sub))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "symlink_to"
                and id(node) not in guarded
            ):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_upload_filename_part_is_length_capped() -> None:
    """上传文件名段截断至 60 字符，整名远离 255 字节/MAX_PATH 上限。"""
    from src.backend.presentation.adapters.upload_text_adapter import (
        UploadTextAdapter,
    )

    safe = UploadTextAdapter._safe_filename_part
    assert safe("题" * 200, "untitled") == "题" * 60
    assert safe("a" * 59 + "." + "b" * 50, "untitled") == "a" * 59
    assert safe("CON", "custom") == "CON"  # 整名带前缀+.txt，非保留名
    assert safe("///", "untitled") == "untitled"
