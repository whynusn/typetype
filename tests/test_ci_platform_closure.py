"""ADR-648：PR #55 CI 三平台红的根因收口锁死。

2026-12-08 PR 首推 CI：Linux exit 134（无 offscreen QGuiApplication
abort）、Windows 收集期 3 个 ImportError（fcntl 顶层导入 ×2、RinUI
win32con 无 pywin32 依赖）、macOS 26 failed（Landlock/seccomp
Linux 专属测试未钉平台 + ui_probe 场景原生平台事件投递漂移）。
本文件把五处修复逐项断言，任一回退即报红；生产行为只动依赖声明，
其余为 CI/测试夹具层。
"""

from __future__ import annotations

import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ADR-785：播种计数口径——只数应用播种文件（数据 31 + 配置 2），
# 不数 Qt QML/着色器缓存（本地隔离 HOME 实测缓存 81 个、CI 三平台
# 不落盘；旧口径把缓存算进阈值 >=100，CI 上恒 33 假红，且等待
# 循环白等满期限）。播满阈值按播种本体取 30 留余量。
_SEEDED_FULL = 30
_CACHE_PARTS = {".cache", "Caches", "cache", "qmlcache"}


def _seeded_count(home: Path) -> int:
    return sum(
        1
        for path in home.rglob("*")
        if path.is_file() and not _CACHE_PARTS.intersection(path.parts)
    )


def _full_and_settled():
    """播满且稳定 3 秒才算拉起完成（ADR-785）。

    旧口径等缓存文件凑满 100 天然带了数秒沉降期；新口径
    播种本体 33 个文件落完即达标，逃生开关形态（播种后
    才崩：ssl 建客户端、假 QML 模块加载等）会在崩溃前被
    误判拉起成功、被 terminate 成 -15。播满后仍须存活
    沉降 3 秒，崩溃形态在此期间自行退出、退出码如实。
    """
    state: dict[str, float | None] = {"since": None}

    def check(seeded: int) -> bool:
        if seeded < _SEEDED_FULL:
            state["since"] = None
            return False
        now = time.monotonic()
        if state["since"] is None:
            state["since"] = now
            return False
        return now - state["since"] >= 3

    return check


def test_workflow_sets_offscreen_on_all_platforms() -> None:
    """三平台测试步骤都预置 QT_QPA_PLATFORM=offscreen。"""
    text = (ROOT / ".github/workflows/multi-platform-tests.yml").read_text(
        encoding="utf-8"
    )
    assert text.count("QT_QPA_PLATFORM: 'offscreen'") == 3


def test_conftest_defaults_offscreen_when_headless_linux() -> None:
    """conftest 在收集前为无显示器 Linux setdefault offscreen。"""
    text = (ROOT / "tests/conftest.py").read_text(encoding="utf-8")
    assert 'os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")' in text
    assert 'sys.platform.startswith("linux")' in text
    # 必须在 Qt 相关导入之前：conftest 本身不导入 PySide6
    assert "PySide6" not in text


def test_pywin32_declared_for_windows() -> None:
    """RinUI.core.window 的 win32* 导入有 Windows 限定依赖兜底。"""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "\"pywin32>=306; platform_system == 'Windows'\"" in pyproject
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "pywin32"' in lock


def test_no_top_level_posix_only_imports_in_tests() -> None:
    """测试文件不得顶层 import POSIX 专属模块（Windows 收集期即崩）。"""
    pattern = re.compile(
        r"^(?:import|from)\s+(fcntl|resource|termios|pwd|grp|pty|tty)\b",
        re.MULTILINE,
    )
    offenders = [
        path.name
        for path in sorted((ROOT / "tests").rglob("*.py"))
        if pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_sandbox_tests_pin_platform_or_availability() -> None:
    """Linux 专属沙箱测试钉平台/可用性，非 Linux CI 也真走被测分支。"""
    for name in ("test_adr567_src_gaps.py", "test_adr568_src_gaps.py"):
        text = (ROOT / "tests" / name).read_text(encoding="utf-8")
        assert 'monkeypatch.setattr(sys, "platform", "linux")' in text, name
    text = (ROOT / "tests/test_adr571_src_gaps.py").read_text(encoding="utf-8")
    assert 'monkeypatch.setattr(runner, "landlock_available"' in text
    assert 'monkeypatch.setattr(runner, "seccomp_available"' in text


# ── ADR-739：推送前三平台静态预检（本地 Linux 跑不出的 Windows 失败面）──


def test_no_platform_path_subclass_or_instantiation_in_tests() -> None:
    """测试不得子类化/实例化 PosixPath/WindowsPath（异平台即 NotImplementedError）。

    需要 Path 子类桩时子类化平台别名 Path（ADR-529 曾子类化 PosixPath，
    Windows CI 运行到该测试必红）。AST 扫描，注释/字符串提及不算。
    """
    import ast

    offenders = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id in (
                "PosixPath",
                "WindowsPath",
            ):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_posix_signal_apis_in_tests_carry_availability_guard() -> None:
    """测试引用 signal.alarm/SIGALRM 等 POSIX 专属 API 须带 hasattr 守卫。

    Windows 无 signal.alarm/SIGALRM/SIGUSR*/SIGPIPE/SIGHUP，裸引用即
    AttributeError（ADR-596 b13/b14 曾裸用）。文件级口径：同文件须出现
    hasattr(signal, "alarm") 守卫（skipif 或分支均可）。
    """
    import ast

    posix_only = {"alarm", "SIGALRM", "SIGUSR1", "SIGUSR2", "SIGPIPE", "SIGHUP"}
    offenders = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        used = {
            node.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "signal"
            and node.attr in posix_only
        }
        if used and 'hasattr(signal, "alarm")' not in text:
            offenders.append(f"{path.name}:{sorted(used)}")
    assert offenders == []


def test_permission_bit_assertions_carry_posix_guard() -> None:
    """S_IMODE 权限位断言所在文件须带 POSIX 守卫。

    Windows 的 st_mode 权限位是合成的（0o666/0o444 按只读位），
    断言 0o600/0o644 必红（ADR-723 曾无守卫；atomic_write/ota 两文件
    已有 posix_only 先例）。
    """
    guard_tokens = ("posix_only", 'os.name == "posix"', 'sys.platform == "win32"')
    offenders = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "S_IMODE" in text and not any(tok in text for tok in guard_tokens):
            offenders.append(path.name)
    assert offenders == []


def test_ui_probe_sandbox_redirects_windows_home_keys(tmp_path: Path) -> None:
    """ui_probe 沙箱须同时改写 USERPROFILE/APPDATA/LOCALAPPDATA。

    Windows 的 Path.home() 读 USERPROFILE、platformdirs/Qt 读
    APPDATA/LOCALAPPDATA，只改 HOME 在 Windows 上等于没隔离——
    验收会写进用户真实数据（与 XDG 预置同类问题，见 env.py 文档）。
    """
    import sys

    tools_dir = str(ROOT / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from ui_probe.env import apply_env_overrides

    home = tmp_path / "sandbox-home"
    env = apply_env_overrides({}, home)
    assert env["HOME"] == str(home)
    assert env["USERPROFILE"] == str(home)
    assert env["APPDATA"] == str(home / "AppData" / "Roaming")
    assert env["LOCALAPPDATA"] == str(home / "AppData" / "Local")


# ── ADR-740：文件系统语义 + 默认编码预检（macOS/Windows CI 专属失败面）──


def test_tracked_filenames_survive_case_insensitive_and_windows_fs() -> None:
    """被跟踪文件名不得在大小写不敏感 FS 上碰撞、不得踩 Windows 保留名。

    macOS APFS 与 Windows NTFS 默认大小写不敏感：仅大小写不同的两个
    路径在 Linux 仓里共存、到 macOS/Windows 检出即互相覆盖。Windows
    另有保留设备名（CON/PRN/AUX/NUL/COM1-9/LPT1-9，带扩展名也算）、
    非法字符与尾随点/空格（检出时被静默剥掉、路径对不上）。
    """
    import subprocess

    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout
    files = [p.decode("utf-8") for p in out.split(b"\0") if p]
    assert files, "git ls-files 为空——门禁没验收到任何文件，不许绿灯"

    lowered: dict[str, str] = {}
    collisions = []
    for name in files:
        key = name.lower()
        if key in lowered and lowered[key] != name:
            collisions.append((lowered[key], name))
        lowered[key] = name
    assert collisions == []

    reserved = {"con", "prn", "aux", "nul"} | {
        f"{prefix}{i}" for prefix in ("com", "lpt") for i in range(1, 10)
    }
    illegal = set('<>:"|?*')
    offenders = []
    for name in files:
        for part in name.split("/"):
            stem = part.split(".")[0].lower()
            if (
                stem in reserved
                or part != part.strip()
                or part.endswith(".")
                or illegal & set(part)
                or any(ord(ch) < 32 for ch in part)
            ):
                offenders.append(name)
                break
    assert offenders == []


def test_text_io_declares_encoding_explicitly() -> None:
    """文本读写必须显式 encoding=，不吃平台默认编码。

    Windows CI 的默认编码是区域代码页（cp1252 等）、C locale 下是
    ASCII：裸 read_text()/write_text()/open() 读中文文本即
    UnicodeDecodeError 或静默乱码，Linux UTF-8 环境全绿也测不出。
    二进制模式与 tarfile/zipfile 等归档 open 不在此列。
    """
    import ast

    archive_modules = {"tarfile", "zipfile", "gzip", "bz2", "lzma"}
    offenders = []
    roots = [ROOT / "src", ROOT / "tests", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute):
                name = func.attr
                if (
                    isinstance(func.value, ast.Name)
                    and func.value.id in archive_modules
                ):
                    continue
            elif isinstance(func, ast.Name):
                name = func.id
            else:
                continue
            if name not in ("read_text", "write_text", "open"):
                continue
            keywords = {kw.arg for kw in node.keywords}
            if "encoding" in keywords:
                continue
            mode = ""
            mode_nodes = list(node.args[1:2]) + [
                kw.value for kw in node.keywords if kw.arg == "mode"
            ]
            for mode_node in mode_nodes:
                if isinstance(mode_node, ast.Constant) and isinstance(
                    mode_node.value, str
                ):
                    mode = mode_node.value
            if "b" in mode or ":" in mode:  # 二进制 / 归档模式
                continue
            if (
                name == "open"
                and isinstance(func, ast.Attribute)
                and not mode
                and node.args
            ):
                # 带位置参的属性 open 多为 opener.open(url) 等非文件面；
                # 零参 .open() 是 Path.open() 裸文本读，仍在此列
                continue
            offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:{name}")
    assert offenders == []


def test_subprocess_text_mode_declares_encoding_in_product_code() -> None:
    """产品/脚本代码 subprocess text=True 必须带 encoding=。

    无 encoding 时子进程输出按平台默认编码解码：Windows 代码页下
    中文输出乱码或 UnicodeDecodeError（在读取线程里抛、表现为
    输出丢失）。测试侧的假 kwargs 捕获不在此列，只扫 src/scripts/tools。
    """
    import ast

    offenders = []
    roots = [ROOT / "src", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            keywords = {kw.arg: kw.value for kw in node.keywords}
            text_node = keywords.get("text") or keywords.get("universal_newlines")
            if (
                isinstance(text_node, ast.Constant)
                and text_node.value
                and "encoding" not in keywords
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert offenders == []


# ── ADR-741：文本写盘行尾预检（Windows CRLF 漂移面）──


def test_text_writes_pin_lf_newline_in_product_code() -> None:
    """产品/脚本/工具文本写盘必须显式 newline="\\n"，不吃平台行尾。

    Path.write_text / open("w") 默认 newline=None：Windows 上
    "\\n" 落盘成 CRLF。atomic_write 早已钉死 UTF-8 + LF
    （ADR-656），但绕过它的 11 处直写（沙箱临时脚本、场景
    seed 文件、ui_probe 报告/mock QML、旁路锁文件）仍随平台
    漂移——seed 文本与脚本源码在 Windows 上被悄悄改字节，
    报告文件跨平台 diff 全是行尾噪声。测试侧 fixture 写盘
    不在此列（CRLF fixture 反而覆盖 Windows 用户文件面）。
    """
    import ast
    import re

    mode_re = re.compile(r"^[rwax+bt]{1,4}$")
    offenders = []
    roots = [ROOT / "src", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute):
                name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id
            else:
                continue
            keywords = {kw.arg for kw in node.keywords}
            if name == "write_text":
                if "newline" not in keywords:
                    offenders.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}:write_text"
                    )
                continue
            if name != "open":
                continue
            # builtin open(path, mode) 与 Path.open(mode) 两种形态：
            # 前两个位置参里形如模式串的字面量即 mode。
            mode = ""
            candidates = list(node.args[:2]) + [
                kw.value for kw in node.keywords if kw.arg == "mode"
            ]
            for cand in candidates:
                if (
                    isinstance(cand, ast.Constant)
                    and isinstance(cand.value, str)
                    and mode_re.match(cand.value)
                ):
                    mode = cand.value
            if (
                mode
                and any(ch in mode for ch in "wax+")
                and "b" not in mode
                and "newline" not in keywords
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:open({mode})")
    assert offenders == []


def test_ui_probe_report_write_is_lf_only(tmp_path: Path) -> None:
    """ui_probe 报告落盘字节只含 LF（Windows 上也不变 CRLF）。"""
    import sys

    tools_dir = str(ROOT / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from ui_probe.report import SmokeReport

    out = tmp_path / "report.json"
    SmokeReport(schema="ui-probe/report@1", repo_root=str(ROOT)).write(out)
    raw = out.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")


# ── ADR-742：时区等价预检（CI 全 UTC、用户机器非 UTC 的日期边界面）──
#
# 产品口径：日键/历史日期一律本地时间（date.today() /
# datetime.now() 朴素本地，26 处），协议/过期判定一律带时区
# UTC（datetime.now(timezone.utc)，7 处）。CI runner 与本地
# VM 都是 UTC，两条口径在那里重合、测不出混用；用户机器
# CST 下混用即差一天。ADR-742 以 TZ=Pacific/Kiritimati
# （UTC+14）与 TZ=America/New_York（UTC−5，含 DST 规则）
# 各跑一遍全量，14776 passed / 0 failed 双绿；以下三则
# 门禁锁死三条最容易把 UTC 口径漏进本地日键的回潮路径。


def test_no_naive_utc_clock_apis_anywhere() -> None:
    """禁用 datetime.utcnow/utcfromtimestamp（朴素 UTC 冒充本地）。

    两者返回无时区标记的 UTC 时间：与本地日键混用差一天、
    与带时区时间相减直接 TypeError，且 Python 3.12 起已
    弃用。要 UTC 用 datetime.now(timezone.utc)，要本地
    日键用 date.today()。AST 扫全部四棵树，扫描为空也红。
    """
    import ast

    banned = {"utcnow", "utcfromtimestamp"}
    offenders = []
    roots = [ROOT / "src", ROOT / "tests", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in banned:
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:{node.attr}")
            elif isinstance(node, ast.Name) and node.id in banned:
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:{node.id}")
    assert offenders == []


def test_no_epoch_calendar_conversion_in_product_code() -> None:
    """产品代码禁用 time.gmtime/localtime/mktime 做日历换算。

    gmtime 是 UTC 日历、localtime 是本地日历，两者只差一个
    字母：日键一旦走 gmtime，用户在 CST 凌晨打的字会被记
    到前一天，且 UTC 的 CI/本地永远测不出。日键统一走
    date.today()/datetime.now() 单一口径；epoch 秒本身
    （time.time/monotonic）不在此列。只扫产品/脚本/工具。
    """
    import ast

    banned = {"gmtime", "localtime", "mktime"}
    offenders = []
    roots = [ROOT / "src", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in banned:
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:{node.attr}")
            elif isinstance(node, ast.Name) and node.id in banned:
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:{node.id}")
    assert offenders == []


def test_no_sqlite_utc_now_in_product_code() -> None:
    """产品 SQL 禁用 SQLite 的 UTC 时钟（date/datetime('now') 等）。

    SQLite 的 'now' 与 CURRENT_TIMESTAMP/CURRENT_DATE 恒为
    UTC（除非显式 'localtime' 修饰）：拿它生成日键或与本地
    日期字符串比较，CST 用户每天 0–8 点的数据会落到前一
    天，UTC 环境全绿测不出。时间戳一律由 Python 侧按本地
    口径生成后绑定参数传入。字符串字面量扫描，只扫 src。
    """
    import ast
    import re

    pattern = re.compile(
        r"\b(?:date|datetime|time|julianday|strftime)\s*\(\s*'now'"
        r"|\bcurrent_(?:timestamp|date|time)\b",
        re.IGNORECASE,
    )
    offenders = []
    paths = sorted((ROOT / "src").rglob("*.py"))
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and pattern.search(node.value)
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert offenders == []


# ── ADR-743：路径特殊字符预检（空格/CJK/#/% 路径面）──
#
# CI runner 与本地 VM 的临时路径永远是纯 ASCII、无空格；用户机器
# 的路径常带空格与中文（Windows 用户目录、Program Files），文件名
# 还可能含 #/%/?。这一面有两个实测真 bug（ADR-743）：Python 侧
# local_path_from_file_uri 不做百分号解码，Path.as_uri() 编码过的
# 内置 manifest URL 在空格/CJK 安装目录下读不回来；QML 侧用户字体
# 路径手拼 file:// 未编码，# 被当片段截断、%XX 被解码、? 被当
# 查询截断，FontLoader 静默加载失败。以下四则锁死修复与回潮路径。


def test_file_uri_round_trip_special_chars() -> None:
    """as_uri() 编码过的 file:// 必须原样读回本地路径。

    内置 manifest URL 由 app_paths 以 Path.as_uri() 生成（空格/
    CJK/#/% 全部百分号编码），读取侧 local_path_from_file_uri
    此前不解码：安装目录带空格或中文时内置源直接读不到文件。
    未编码的手填形态（file:///tmp/...）保持原样不回归。
    """
    from src.backend.ott_sdk.normalize import local_path_from_file_uri

    import sys

    for raw in (
        "/home/张三/我的 文库/ott.json",
        "/home/user/a#b.json",
        "/home/user/a%20b.json",
        "/home/user/a?b.json",
    ):
        # Windows 无盘符的 /home/... 不是绝对路径，as_uri 直接抛
        # ValueError；补盘符后往返口径不变（ADR-893）
        path = Path(f"C:{raw}") if sys.platform.startswith("win") else Path(raw)
        assert local_path_from_file_uri(path.as_uri()) == path, raw
    assert (
        local_path_from_file_uri(
            "file:///D:/%E5%AD%97%E4%BD%93/my%20font.ttf"
        ).as_posix()
        == "D:/字体/my font.ttf"
    )
    assert local_path_from_file_uri("file:///tmp/ott.json") == Path("/tmp/ott.json")


def test_no_manual_file_uri_construction_in_product_code() -> None:
    """产品代码不得手拼 file:// URL（拼接/f-string/%/.format）。

    手拼不做百分号编码：路径含 #/%/? 时 URL 语义被改写（片段/
    查询截断、%XX 误解码），且只在用户特殊路径上发作，CI 的
    ASCII 路径永远测不出。路径转 URL 一律走 Path.as_uri() /
    QUrl.fromLocalFile。startswith("file://") 判定与 removeprefix
    解析不在此列。AST 扫 src/scripts/tools/main.py，扫描为空也红。
    """
    import ast

    def _has_file_literal(node: ast.AST) -> bool:
        return any(
            isinstance(child, ast.Constant)
            and isinstance(child.value, str)
            and "file://" in child.value
            for child in ast.walk(node)
        )

    offenders = []
    roots = [ROOT / "src", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
                if _has_file_literal(node):
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
            elif isinstance(node, ast.JoinedStr) and _has_file_literal(node):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "format"
                and isinstance(node.func.value, ast.Constant)
                and isinstance(node.func.value.value, str)
                and "file://" in node.func.value.value
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert offenders == []


def test_qml_no_raw_file_uri_concatenation() -> None:
    """QML/JS 不得把 file:// 字面量直接拼上未编码路径。

    TypingFontConfig 此前 `(… ? "file://" : "file:///") + p` 裸拼
    用户字体路径：# 截断、%XX 误解码、? 截断，FontLoader 静默
    失败回退 monospace。修复后路径段逐段 encodeURIComponent
    （盘符段冒号除外）再拼前缀。本门禁锁两点：全仓 QML/JS 无
    "file://…" 字面量紧跟 + 的裸拼形态；TypingFontConfig 必须
    保留 encodeURIComponent 逐段编码。
    """
    import re

    pattern = re.compile(r"""["']file://[^"']*["']\s*\+""")
    offenders = []
    paths = sorted((ROOT / "src/qml").rglob("*.qml")) + sorted(
        (ROOT / "src/qml").rglob("*.js")
    )
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if line.strip().startswith("//"):
                continue
            if pattern.search(line):
                offenders.append(f"{path.relative_to(ROOT)}:{lineno}")
    assert offenders == []

    font_config = (ROOT / "src/qml/typing/TypingFontConfig.qml").read_text(
        encoding="utf-8"
    )
    assert "encodeURIComponent" in font_config


def test_no_shell_execution_in_product_code() -> None:
    """产品代码禁用 shell 执行形态（os.system/os.popen/shell=True/字符串命令）。

    shell 拼接在路径带空格时直接散架（用户目录/安装目录常带
    空格与中文），且是命令注入面；子进程一律 argv 列表形态。
    AST 扫 src/scripts/tools/main.py，扫描为空也红。
    """
    import ast

    spawn_names = {"run", "Popen", "call", "check_output", "check_call"}
    offenders = []
    roots = [ROOT / "src", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "os"
                and func.attr in ("system", "popen")
            ):
                offenders.append(
                    f"{path.relative_to(ROOT)}:{node.lineno}:os.{func.attr}"
                )
                continue
            for kw in node.keywords:
                if (
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value
                ):
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:shell")
            if (
                isinstance(func, ast.Attribute)
                and func.attr in spawn_names
                and isinstance(func.value, ast.Name)
                and func.value.id == "subprocess"
                and node.args
                and isinstance(node.args[0], (ast.Constant, ast.JoinedStr))
                and not (
                    isinstance(node.args[0], ast.Constant)
                    and not isinstance(node.args[0].value, (str, bytes))
                )
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}:str-command")
    assert offenders == []


#
# ADR-744：哈希随机化等价预检。CPython 默认对 str/bytes 启用哈希
# 随机化（PYTHONHASHSEED 每进程随机），CI 每次运行、用户每次启动
# 种子都不同：set 迭代顺序、裸 hash() 值随进程漂移。本地与 CI 此前
# 从未固定/变换种子跑过全量，顺序依赖只会在远端偶发红、或在用户
# 机器上表现为签名/校验跨进程对不上。以下三则锁死回潮路径。


def test_no_builtin_hash_in_product_code() -> None:
    """产品代码禁用裸 hash()：str/bytes 哈希每进程随机。

    hash() 值一旦落盘、进签名/校验材料或跨进程比较，换个进程
    就对不上，且本地同进程测试永远测不出。持久化摘要一律走
    hashlib。AST 扫 src/scripts/tools/main.py 的裸名 hash 调用
    （属性形 obj.hash() 不管），扫描为空也红。
    """
    import ast

    offenders = []
    roots = [ROOT / "src", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "hash"
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert offenders == []


def test_canonical_json_sites_pin_sort_keys() -> None:
    """签名/校验 canonical JSON 站点必须钉 sort_keys=True。

    manifest_hash、背书消息、snapshot 物化、更新包验签四处产出
    跨进程/跨机器比较的字节：键序若随 dict 构造顺序或 set 迭代
    漂移，签名在另一进程即验不过。四文件内每处 json.dumps 都
    必须带 sort_keys=True；站点消失（扫描为空）也红。
    """
    import ast

    sites = [
        "src/backend/ott_sdk/manifest.py",
        "src/backend/ott_sdk/endorsements.py",
        "src/backend/ott_sdk/snapshot_materialize.py",
        "src/backend/integration/update_checker.py",
    ]
    offenders = []
    found = 0
    for rel in sites:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (
                isinstance(func, ast.Attribute)
                and func.attr == "dumps"
                and isinstance(func.value, ast.Name)
                and func.value.id == "json"
            ):
                continue
            found += 1
            pinned = any(
                kw.arg == "sort_keys"
                and isinstance(kw.value, ast.Constant)
                and kw.value.value is True
                for kw in node.keywords
            )
            if not pinned:
                offenders.append(f"{rel}:{node.lineno}")
    assert found >= len(sites), "canonical 站点扫描为空——不许绿灯"
    assert offenders == []


def test_canonical_digests_stable_across_hash_seeds() -> None:
    """manifest_hash 与背书消息字节跨 PYTHONHASHSEED 恒等。

    子进程以种子 0/1/42 各算一遍同一份键序打乱的 manifest 与
    背书载荷，摘要必须逐字相同——这是签名材料跨进程可验的
    行为锁，静态 sort_keys 检查之外的实证层。
    """
    import os
    import subprocess
    import sys

    script = (
        "from src.backend.ott_sdk.manifest import manifest_hash\n"
        "from src.backend.ott_sdk.endorsements import "
        "endorsement_message_bytes\n"
        "m = {'z': [3, 1], 'a': {'y': '\\u4e2d\\u6587', 'b': True}, 'm': None}\n"
        "print(manifest_hash(m))\n"
        "print(endorsement_message_bytes('repo-x', 'a' * 64).hex())\n"
    )
    outputs = []
    for seed in ("0", "1", "42"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        proc = subprocess.run(
            [sys.executable, "-c", script],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        outputs.append(proc.stdout)
    assert outputs[0] == outputs[1] == outputs[2]
    assert outputs[0].startswith("sha256:")


def _unresolvable_home() -> Path:
    raise RuntimeError("Could not determine home directory.")


def test_xdg_dirs_do_not_require_resolvable_home(monkeypatch, tmp_path: Path) -> None:
    """ADR-745：XDG 已给出时不得先求值 home 默认值。

    此前 _xdg_dir 的默认路径由调用方以 Path.home() / ... 实参
    eager 算好，home 不可解析（HOME 未设且 uid 不在 passwd，
    任意 uid 容器/sandbox）时 XDG 逃生通道被堵死、启动即崩。
    """
    from src.backend.config import app_paths

    monkeypatch.setattr(app_paths.platform, "system", lambda: "Linux")
    monkeypatch.setattr(app_paths.Path, "home", _unresolvable_home)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))

    assert app_paths.user_config_dir() == tmp_path / "xdg-config" / "typetype"
    assert app_paths.user_data_dir() == tmp_path / "xdg-data" / "typetype"
    assert app_paths.log_file_path() == (
        tmp_path / "xdg-data" / "typetype" / "logs" / "app.log"
    )


def test_windows_absolute_appdata_does_not_require_home(
    monkeypatch, tmp_path: Path
) -> None:
    """ADR-745：APPDATA 绝对路径在位时同样不得触碰 home。"""
    from src.backend.config import app_paths

    monkeypatch.setattr(app_paths.platform, "system", lambda: "Windows")
    monkeypatch.setattr(app_paths.Path, "home", _unresolvable_home)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))

    assert app_paths.user_config_dir() == tmp_path / "Roaming" / "TypeType"
    assert app_paths.user_data_dir() == tmp_path / "Roaming" / "TypeType"


def test_windows_relative_appdata_falls_back_to_home(
    monkeypatch, tmp_path: Path
) -> None:
    """ADR-745：相对 APPDATA 与相对 XDG 同口径视为无效忽略。

    此前原样采信，损坏的环境变量让 config/数据落进启动 cwd
    的相对子目录，换个目录启动像配置被重置。
    """
    from src.backend.config import app_paths

    monkeypatch.setattr(app_paths.platform, "system", lambda: "Windows")
    monkeypatch.setattr(app_paths.Path, "home", lambda: tmp_path)
    for value in ("relative/Roaming", "./Roaming", ""):
        monkeypatch.setenv("APPDATA", value)
        expected = tmp_path / "AppData" / "Roaming" / "TypeType"
        assert app_paths.user_config_dir() == expected
        assert app_paths.user_data_dir() == expected


def test_relative_home_is_pinned_absolute(monkeypatch, tmp_path: Path) -> None:
    """ADR-745：相对 HOME 钉成绝对路径，根目录不再随 cwd 漂移。

    Path.home() 原样采信 $HOME，HOME=relative/home 时返回
    相对路径；钉绝对后位置与旧行为一致（cwd/relative/home），
    但进程内所有派生路径恒为绝对。
    """
    from src.backend.config import app_paths

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(app_paths.platform, "system", lambda: "Linux")
    monkeypatch.setattr(app_paths.Path, "home", lambda: Path("relative/home"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)

    config_dir = app_paths.user_config_dir()
    data_dir = app_paths.user_data_dir()
    assert config_dir == tmp_path / "relative" / "home" / ".config" / "typetype"
    assert data_dir == tmp_path / "relative" / "home" / ".local" / "share" / "typetype"
    assert config_dir.is_absolute() and data_dir.is_absolute()


#
# ADR-746：locale 等价预检。CI 与多数用户环境是 UTF-8 locale，
# 但 LC_ALL=C（容器、cron、最小化系统、SSH 无 locale 转发）下
# CPython 若再关掉 locale 强制转换（PYTHONCOERCECLOCALE=0）与
# UTF-8 模式，默认编码即 ASCII：文件 IO、子进程管道、print 任一
# 处靠默认编码吃中文都会 UnicodeDecode/EncodeError，或被
# ValueError 捕获后静默降级（如 regex 通道回 bad_input）。
# 此前从未在 C locale 下跑过全量。以下门禁锁死回潮路径：
# 产品代码不碰 locale 模块、strftime 只用数字指令、worker
# 管道在 ASCII locale 下中文往返恒等。
#


def _product_py_paths() -> list[Path]:
    roots = [ROOT / "src", ROOT / "scripts", ROOT / "tools"]
    paths = [p for root in roots for p in sorted(root.rglob("*.py"))]
    paths.append(ROOT / "main.py")
    assert paths, "扫描为空——门禁没验收到任何文件，不许绿灯"
    return paths


def test_no_locale_module_in_product_code() -> None:
    """产品代码禁用 locale 模块：排序/格式化不得随系统 locale 漂移。

    setlocale/strxfrm/locale.format 一旦进来，同一数据在
    zh_CN / en_US / C 三种机器上顺序与数字格式各异，落盘与
    跨机比较即对不上。排序一律码点序（sorted 默认），数字
    格式一律 f-string 字面口径。
    """
    import ast

    offenders = []
    for path in _product_py_paths():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(
                alias.name == "locale" or alias.name.startswith("locale.")
                for alias in node.names
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
            elif isinstance(node, ast.ImportFrom) and (
                node.module == "locale" or (node.module or "").startswith("locale.")
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert offenders == []


def test_strftime_formats_are_numeric_only_in_product_code() -> None:
    """strftime/strptime 格式只许数字指令，不许 locale 名称指令。

    %a/%A/%b/%B/%h/%p/%Z/%c/%x/%X 产出随 locale 变的星期/月份/
    上下午文本：一旦落盘（历史日期、导出、隔离目录名），换
    locale 的机器就读不回、排不对。现网五种格式全数字，锁死。
    """
    import ast
    import re

    banned = set("aAbBhpZcxX")
    offenders = []
    found = 0
    for path in _product_py_paths():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("strftime", "strptime")
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                continue
            found += 1
            directives = set(re.findall(r"%(.)", node.args[0].value))
            if directives & banned:
                offenders.append(
                    f"{path.relative_to(ROOT)}:{node.lineno}:{node.args[0].value}"
                )
    assert found > 0, "strftime 扫描为空——不许绿灯"
    assert offenders == []


def test_worker_channels_survive_ascii_locale() -> None:
    """C locale + ASCII 默认编码下 regex worker 中文往返恒等。

    父进程以 ensure_ascii 的 JSON 字节喂 stdin、worker 以同
    口径回 stdout，两端都不靠 locale 编码——这条行为锁在
    LC_ALL=C/PYTHONCOERCECLOCALE=0/PYTHONUTF8=0 的子进程里
    实跑中文正则提取，并顺带验 script-runner 无参用法提示
    （中文 print 到 stderr）不因 ASCII 编码崩。

    ADR-785：macOS 文件系统编码恒 utf-8，LC_ALL=C +
    PYTHONUTF8=0 也造不出 ascii 前提（CI 实测），跳过。
    Windows 同理恒 utf-8（ADR-893 CI 实测），一并跳过。
    """
    import os
    import subprocess
    import sys

    if sys.platform == "darwin" or sys.platform.startswith("win"):
        return
    env = dict(
        os.environ,
        LC_ALL="C",
        LANG="C",
        PYTHONCOERCECLOCALE="0",
        PYTHONUTF8="0",
    )
    script = (
        "import sys\n"
        "assert sys.getfilesystemencoding() == 'ascii', "
        "sys.getfilesystemencoding()\n"
        "from src.backend.integration.ott_dsl import _run_regex\n"
        "r = _run_regex({'op': 'search', 'pattern': '\\u7b2c(.+)\\u7ae0', "
        "'text': '\\u7b2c\\u4e00\\u7ae0 \\u5f00\\u59cb', 'repl': ''})\n"
        "assert r is not None and r['content'] == '\\u4e00', r\n"
        "print('regex-ok')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "regex-ok" in proc.stdout

    runner = ROOT / "src/backend/integration/ott_script_runner.py"
    proc = subprocess.run(
        [sys.executable, str(runner)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 1
    assert "用法" in proc.stderr


def test_utf8_guard_logic() -> None:
    """守卫判定：UTF-8 放行、防环标记放行、exec 失败降级、命令重构。

    注入假 exec_fn 与假编码逐分支验：已是 UTF-8 不重启；
    ASCII 且无标记时带 PYTHONUTF8=1 + 防环标记重启；
    标记已在（重启过仍非 UTF-8）不再重试；exec 抛
    OSError 降级放行，守卫绝不成为新的启动失败源。
    """
    from src.backend.utils.utf8_runtime import ensure_utf8_filesystem

    calls = []

    def fake_exec(file, command, env):
        calls.append((file, command, env))

    base = dict(
        environ={},
        executable="/usr/bin/python3",
        exec_fn=fake_exec,
    )
    assert not ensure_utf8_filesystem(["main.py"], fs_encoding="utf-8", **base)
    assert not ensure_utf8_filesystem(
        ["main.py"],
        fs_encoding="ascii",
        **{**base, "environ": {"TYPETYPE_UTF8_REEXEC": "1"}},
    )
    assert calls == []

    assert ensure_utf8_filesystem(["main.py", "--flag"], fs_encoding="ascii", **base)
    file, command, env = calls.pop()
    assert file == "/usr/bin/python3"
    assert command == ["/usr/bin/python3", "main.py", "--flag"]
    assert env["PYTHONUTF8"] == "1"
    assert env["TYPETYPE_UTF8_REEXEC"] == "1"

    # 打包二进制形态：argv[0] 即解释器本身，原样重跑不重复拼
    assert ensure_utf8_filesystem(
        ["/usr/bin/python3", "--typetype-worker=regex"],
        fs_encoding="ascii",
        **base,
    )
    _, command, _ = calls.pop()
    assert command == ["/usr/bin/python3", "--typetype-worker=regex"]

    def broken_exec(file, command, env):
        raise OSError("exec format error")

    assert not ensure_utf8_filesystem(
        ["main.py"],
        fs_encoding="ascii",
        **{**base, "exec_fn": broken_exec},
    )


def test_utf8_guard_reexecs_under_ascii_locale(tmp_path: Path) -> None:
    """ASCII locale 子进程经守卫重启后文件系统编码变 UTF-8。

    实跑：子进程以 LC_ALL=C + PYTHONUTF8=0 启动（文件系统
    编码 ascii，先断言），调用守卫后原地重启，重启后打印
    编码必须是 utf-8；预置防环标记时不重启、保持 ascii
    （打包形态忽略 PYTHONUTF8 时不死循环）。

    ADR-785：macOS 文件系统编码恒 utf-8，ascii 前提造不出
    （CI 实测），守卫在该平台恒 no-op，跳过实跑。Windows
    同理恒 utf-8（ADR-893），一并跳过。
    """
    import os
    import subprocess
    import sys

    if sys.platform == "darwin" or sys.platform.startswith("win"):
        return
    entry = tmp_path / "entry.py"
    entry.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from src.backend.utils.utf8_runtime import "
        "ensure_utf8_filesystem\n"
        "ensure_utf8_filesystem(sys.argv)\n"
        "print(sys.getfilesystemencoding())\n",
        encoding="utf-8",
    )
    env = dict(
        os.environ,
        LC_ALL="C",
        LANG="C",
        PYTHONCOERCECLOCALE="0",
        PYTHONUTF8="0",
    )
    env.pop("TYPETYPE_UTF8_REEXEC", None)
    proc = subprocess.run(
        [sys.executable, str(entry)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "utf-8"

    proc = subprocess.run(
        [sys.executable, str(entry)],
        cwd=ROOT,
        env=dict(env, TYPETYPE_UTF8_REEXEC="1"),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "ascii"


def test_utf8_guard_wired_at_entry_points() -> None:
    """入口钉：main / ui_probe 五入口 / conftest 都先过守卫。

    任一入口漏接，非 UTF-8 locale 下该入口即在中文文件名
    上崩（ADR-746 实测 app_run 首启播种崩、场景与全量
    44 红）。静态钉调用点，删掉即红。
    """
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "ensure_utf8_filesystem(sys.argv)" in main_text
    # 守卫必须在 worker 分发之前
    assert main_text.index("ensure_utf8_filesystem(sys.argv)") < main_text.index(
        "_worker_exit = _dispatch_worker(sys.argv)"
    )
    for module in ("app_run", "scenario", "smoke", "snapshot", "suite"):
        text = (ROOT / f"tools/ui_probe/{module}.py").read_text(encoding="utf-8")
        assert f'ensure_utf8_filesystem("{module}", argv)' in text, module
    conftest = (ROOT / "tests/conftest.py").read_text(encoding="utf-8")
    # conftest 走子进程重启（pytest fd 捕获使原地 exec 丢输出）
    assert "filesystem_is_utf8()" in conftest
    assert "REEXEC_MARKER" in conftest
    assert '"-m", "pytest"' in conftest


# --- ADR-747：特殊文件预检（FIFO 打开即挂死） ---


def test_special_files_rejected_not_hanging(tmp_path: Path) -> None:
    """FIFO/设备/目录读面抛 OSError 立即返回，普通文件与链照常。

    ADR-747 探针：config/store 路径换成 FIFO 时旧口径 open
    永不返回（timeout 124），启动/加载永久挂死。POSIX 专属
    形态（mkfifo），Windows 无此文件类型，跳过行为部分。
    """
    import os
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.utils.file_read import (
        ensure_regular_file,
        open_regular_file,
        read_text_limited,
        read_text_prefix,
    )

    regular = tmp_path / "ok.txt"
    regular.write_text("中文", encoding="utf-8")
    assert read_text_limited(regular) == "中文"
    link = tmp_path / "link.txt"
    try:
        link.symlink_to(regular)
    except (OSError, NotImplementedError):
        link = None
    if link is not None:
        assert read_text_limited(link) == "中文"
    if not hasattr(os, "mkfifo"):
        return
    fifo = tmp_path / "pipe.txt"
    os.mkfifo(fifo)
    for call in (
        lambda: read_text_limited(fifo),
        lambda: read_text_prefix(fifo, 10),
        lambda: open_regular_file(fifo),
        lambda: ensure_regular_file(fifo),
        lambda: read_text_limited(Path("/dev/null")),
        lambda: read_text_limited(tmp_path),
    ):
        try:
            call()
        except OSError:
            pass
        else:
            raise AssertionError("特殊文件未被拒绝")
    fifo_link = tmp_path / "fifo-link.txt"
    try:
        fifo_link.symlink_to(fifo)
    except (OSError, NotImplementedError):
        return
    try:
        read_text_limited(fifo_link)
    except OSError:
        pass
    else:
        raise AssertionError("链到 FIFO 未被拒绝")


def test_no_unguarded_read_open_in_product_code() -> None:
    """产品代码读打开只许走 open_regular_file（ADR-747）。

    裸 open / Path.open 读面任一新增即可能被 FIFO 挂死；
    白名单只留自有 staged 写面、已预检的第三方打开面与
    os.open 低层调用（调用方自带 flags 判定）。扫描为空
    也红（防扫描口径失效假绿）。
    """
    import ast

    allowed = {
        # (相对路径, 基名, mode)：自有临时文件写面
        ("src/backend/integration/update_checker.py", "tmp_path", "wb"),
        ("src/backend/utils/atomic_write.py", "staged", "wb"),
        ("src/backend/utils/atomic_write.py", "staged", "r+b"),
        # 锁文件已 stat 预检特殊文件降级（ADR-747），
        # 打开改走 os.open 0o600（ADR-748），不在此列。
        # 自有下载归档（mkdtemp 内普通文件）
        ("src/backend/presentation/adapters/update_adapter.py", "archive_path", "rb"),
        ("src/backend/presentation/adapters/update_adapter.py", "tarfile", "r:gz"),
        # QFile 已 ensure_regular_file 预检
        ("src/backend/integration/qt_local_text_loader.py", "text_file", None),
        # 网络 opener，非文件系统
        ("src/backend/ott_sdk/http_body.py", "opener", None),
        # ADR-865/866：zip/tar 成员流（包已 stat 判定
        # 普通文件）+ 解压写自有 staging 缓存文件
        ("src/backend/utils/import_expand.py", "bundle", None),
        ("src/backend/utils/import_expand.py", "tarfile", "r:*"),
        # ADR-935：.tar.Z/.tar.lzma 先 open_regular_file
        # 预检再解码单点，tarfile 流式读同一已检文件
        ("src/backend/utils/import_expand.py", "tarfile", "r|"),
        ("src/backend/utils/import_expand.py", None, "wb"),
    }
    found = 0
    offenders: list[str] = []
    for path in sorted((ROOT / "src").rglob("*.py")) + [ROOT / "main.py"]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name) and func.id == "open":
                base = None
            elif isinstance(func, ast.Attribute) and func.attr == "open":
                base = func.value.id if isinstance(func.value, ast.Name) else "?"
                if base == "os":
                    continue  # 低层调用，flags 由调用方判定
            else:
                continue
            # 内置 open / tarfile.open 的 mode 在第二参，
            # Path.open 在第一参；QFile/opener 第一参非 mode。
            mode = None
            mode_idx = 1 if base in (None, "tarfile") else 0
            if len(node.args) > mode_idx and isinstance(
                node.args[mode_idx], ast.Constant
            ):
                mode = node.args[mode_idx].value
            for kw in node.keywords:
                if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                    mode = kw.value.value
            found += 1
            if (rel, base, mode) not in allowed:
                offenders.append(f"{rel}:{node.lineno} {base}.open({mode!r})")
    assert found >= 8, f"open 扫描疑似失效，只找到 {found} 处"
    assert offenders == []


def test_third_party_open_sites_precheck_regular_file() -> None:
    """第三方库内部打开的面先 ensure_regular_file（ADR-747）。

    charset_normalizer.from_path / QFile / sqlite3.connect /
    RotatingFileHandler 都在库内 open，FIFO 同样挂死；静态
    钉预检调用，删掉即红。
    """
    checks = {
        "src/backend/integration/file_segment_provider.py": 1,
        "src/backend/presentation/bridge.py": 1,
        "src/backend/integration/qt_local_text_loader.py": 1,
        "src/backend/integration/sqlite_char_stats_repository.py": 1,
        "src/backend/utils/logger.py": 1,
    }
    for rel, minimum in checks.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert text.count("ensure_regular_file(") >= minimum, rel


def test_special_file_surfaces_degrade_not_hang(tmp_path: Path) -> None:
    """锁/SQLite/复制/file:// 订阅遇 FIFO 降级或报错，不挂死。"""
    import os
    import sys

    if not hasattr(os, "mkfifo"):
        return
    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.sqlite_char_stats_repository import (
        SqliteCharStatsRepository,
    )
    from backend.ott_sdk.hub_client import _fetch_bytes, _load_raw_manifest
    from backend.utils.atomic_write import atomic_copy_file
    from backend.utils.file_lock import sidecar_lock

    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    # 旁路锁被预置 FIFO：降级无锁，临界区照常进
    target = tmp_path / "data.json"
    target.write_text("{}", encoding="utf-8")
    os.mkfifo(tmp_path / "data.json.lock")
    with sidecar_lock(target) as resolved:
        assert resolved == target
    # SQLite 库路径是 FIFO：不隔离不挂死；ADR-749 起降级内存库
    # （原 ADR-747 口径 OperationalError 上抛拖崩启动，已取代）
    repo = SqliteCharStatsRepository(str(fifo))
    try:
        repo.init_db()
        assert repo.get("测") is None
    finally:
        repo.close()
    # 原子复制源是 FIFO：抛 OSError，目标不落盘、无 staged 残留
    dest = tmp_path / "dest.bin"
    try:
        atomic_copy_file(fifo, dest)
    except OSError:
        pass
    else:
        raise AssertionError("FIFO 复制源未被拒绝")
    assert not dest.exists()
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []
    # file:// 订阅指向 FIFO：按订阅失败吸收，立即返回 None
    assert _fetch_bytes(fifo.as_uri(), 1024) is None
    assert _load_raw_manifest(fifo.as_uri(), lambda url: None) is None


# --- ADR-748：权限预检（应用私有数据不全员可读） ---


def test_private_atomic_writes_carry_mode_600() -> None:
    """私有数据原子写必须显式 mode=0o600，导出面除外。

    ADR-748 探针：此前 mode=0o600 无一调用方传，umask 022
    下 config/历史/缓存全员可读，umask 077 下又被默认
    0o644 覆盖用户的私有 umask。唯一豁免是
    char_stats_adapter 的用户选定路径导出/备份（默认口径
    保留存量权限、新文件 0o644）。扫描为空也红。
    """
    import ast

    write_funcs = {
        "atomic_write_text",
        "atomic_write_bytes",
        "atomic_copy_file",
        "stage_bytes",
        "commit_staged",
    }
    export_file = "src/backend/presentation/adapters/char_stats_adapter.py"
    found = 0
    export_found = 0
    offenders: list[str] = []
    for path in sorted((ROOT / "src").rglob("*.py")) + [ROOT / "main.py"]:
        rel = path.relative_to(ROOT).as_posix()
        if rel == "src/backend/utils/atomic_write.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not (isinstance(node.func, ast.Name) and node.func.id in write_funcs):
                continue
            if rel == export_file:
                export_found += 1
                continue
            found += 1
            mode = next((kw.value for kw in node.keywords if kw.arg == "mode"), None)
            if not (isinstance(mode, ast.Constant) and mode.value == 0o600):
                offenders.append(f"{rel}:{node.lineno} {node.func.id}")
    assert found >= 28, f"私有写扫描疑似失效，只找到 {found} 处"
    assert export_found >= 10, f"导出面扫描疑似失效，只找到 {export_found} 处"
    assert offenders == []


def test_product_mkdir_private_leaf_and_no_makedirs() -> None:
    """产品 mkdir 叶子目录一律 mode=0o700，禁用 os.makedirs。

    mkdir 的 mode 只作用于叶子（父级保持默认，实测），
    应用数据/配置/缓存目录新建即属主独占；存量目录不
    收紧（可能是用户布置的共享/同步目录）。os.makedirs
    的 mode 语义与 Path.mkdir 不同，统一禁用防口径分叉。
    """
    import ast

    found = 0
    offenders: list[str] = []
    for path in sorted((ROOT / "src").rglob("*.py")) + [ROOT / "main.py"]:
        rel = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(
                node.func, ast.Attribute
            ):
                continue
            if node.func.attr == "makedirs":
                offenders.append(f"{rel}:{node.lineno} makedirs")
            elif node.func.attr == "mkdir":
                found += 1
                mode = next(
                    (kw.value for kw in node.keywords if kw.arg == "mode"), None
                )
                if not (isinstance(mode, ast.Constant) and mode.value == 0o700):
                    offenders.append(f"{rel}:{node.lineno} mkdir")
    assert found >= 30, f"mkdir 扫描疑似失效，只找到 {found} 处"
    assert offenders == []


def test_private_file_creation_sites_pin_mode() -> None:
    """第三方/低层创建面静态钉 0o600（日志/SQLite/锁/隔离）。

    这些面不走 atomic_write：RotatingFileHandler 子类 _open、
    sqlite 预建空库、旁路锁 os.open、隔离副本 chmod，
    任一回退到吃 umask 即全员可读，删钉即红。
    """
    checks = {
        "src/backend/utils/logger.py": "os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600",
        "src/backend/integration/sqlite_char_stats_repository.py": (
            "os.O_CREAT | os.O_WRONLY, 0o600"
        ),
        "src/backend/utils/file_lock.py": "os.O_CREAT | os.O_RDWR | os.O_APPEND, 0o600",
        "src/backend/utils/quarantine.py": "os.chmod(dest, 0o600)",
    }
    for rel, needle in checks.items():
        assert needle in (ROOT / rel).read_text(encoding="utf-8"), rel


def test_private_data_modes_under_umask_022(tmp_path: Path, monkeypatch) -> None:
    """umask 022 下私有数据 0o600/目录 0o700，导出保持默认。

    行为锁：store 新建与存量收紧、锁文件、SQLite 库与
    WAL/SHM、日志新建、导出新文件 0o644 且存量权限保留。
    Windows 权限位是合成的，跳过行为部分。
    """
    import os
    import stat
    import sys

    if os.name != "posix":
        return
    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.json_typing_totals_store import JsonTypingTotalsStore
    from backend.integration.sqlite_char_stats_repository import (
        SqliteCharStatsRepository,
    )
    from backend.utils import logger as logger_module
    from backend.utils.atomic_write import atomic_write_text

    def mode_of(path: Path) -> int:
        return stat.S_IMODE(path.stat().st_mode)

    old_mask = os.umask(0o022)
    try:
        totals = tmp_path / "data" / "totals.json"
        JsonTypingTotalsStore(totals).save({"total_chars": 1})
        assert mode_of(tmp_path / "data") == 0o700
        assert mode_of(totals) == 0o600
        assert mode_of(tmp_path / "data" / "totals.json.lock") == 0o600
        # 存量全员可读文件下次保存收紧
        os.chmod(totals, 0o644)
        JsonTypingTotalsStore(totals).save({"total_chars": 2})
        assert mode_of(totals) == 0o600

        repo = SqliteCharStatsRepository(str(tmp_path / "stats.db"))
        try:
            repo.init_db()
            assert mode_of(tmp_path / "stats.db") == 0o600
            for suffix in ("-wal", "-shm"):
                side = tmp_path / f"stats.db{suffix}"
                if side.exists():
                    assert mode_of(side) == 0o600, suffix
        finally:
            repo.close()

        log_file = tmp_path / "logs" / "app.log"
        monkeypatch.setenv("TYPETYPE_LOG_FILE", str(log_file))
        try:
            logger_module._setup_logging()
            assert mode_of(log_file) == 0o600
            assert mode_of(tmp_path / "logs") == 0o700
        finally:
            logger_module._setup_logging()

        # 导出面默认口径不变：新文件 0o644，存量权限保留
        export = tmp_path / "export.json"
        atomic_write_text(export, "{}")
        assert mode_of(export) == 0o644
        os.chmod(export, 0o600)
        atomic_write_text(export, "{}")
        assert mode_of(export) == 0o600
    finally:
        os.umask(old_mask)


# ADR-749：写失败预检。配置/数据根不可写（只读文件系统、
# 磁盘满、权限收回）时首次启动此前在 ensure_user_config_exists
# 的 mkdir 处裸崩、窗口都打不开；播种、缓存构造、字统计库
# 初始化同类。降级口径：内存默认配置 + 跳过播种 + 无缓存运行
# + 字统计内存库，原文件不动、环境恢复后重启自愈，用户主动
# 写入（导入字体/方案）仍上抛给 UI 报错、不静默吞。


def _blocked_root(tmp_path: Path) -> Path:
    """父路径是普通文件：其下 mkdir/open 在所有平台都抛 OSError。

    本机以 root 运行时权限位不构成不可写，/proc 又是 Linux
    专属；文件当父目录是跨平台稳定的写失败形态。
    """
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    return blocker


def test_unwritable_config_root_degrades_to_memory_defaults(
    tmp_path: Path, monkeypatch
) -> None:
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.config import runtime_config as rc

    target = _blocked_root(tmp_path) / "typetype" / "config.json"
    monkeypatch.setattr(rc, "user_config_path", lambda: target)
    assert rc.RuntimeConfig.ensure_user_config_exists() == str(target)
    config = rc.RuntimeConfig.load_from_file(str(target))
    assert config.text_source_config.sources  # 内置默认来源在内存就绪


def test_seeder_failure_does_not_block_startup(tmp_path: Path, monkeypatch) -> None:
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.config import container

    monkeypatch.setattr(
        container.RuntimeConfig,
        "ensure_user_config_exists",
        classmethod(lambda cls: str(tmp_path / "config.json")),
    )
    errors: list[str] = []
    monkeypatch.setattr(container, "log_error", errors.append)
    ran: list[str] = []

    def boom() -> int:
        ran.append("texts")
        raise OSError("read-only file system")

    def ok() -> int:
        ran.append("fonts")
        return 0

    monkeypatch.setattr(container, "ensure_user_texts_seeded", boom)
    monkeypatch.setattr(container, "ensure_user_ziti_seeded", ok)
    monkeypatch.setattr(container, "ensure_user_trainer_seeded", ok)
    monkeypatch.setattr(container, "ensure_user_fonts_seeded", ok)
    container.ensure_app_initialized()  # 不抛
    assert ran == ["texts", "fonts", "fonts", "fonts"]  # 失败不挡后续播种
    assert len(errors) == 1 and "本地文库文本" in errors[0]


def test_char_stats_unwritable_db_falls_back_to_memory(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.sqlite_char_stats_repository import (
        SqliteCharStatsRepository,
    )
    from backend.models.entity.char_stat import CharStat

    db = _blocked_root(tmp_path) / "typetype" / "char_stats.db"
    repo = SqliteCharStatsRepository(str(db))
    try:
        repo.init_db()  # 不抛
        stat = CharStat("测")
        stat.accumulate(120.0, False)
        repo.save(stat)
        loaded = repo.get("测")
        assert loaded is not None and loaded.char_count == 1
    finally:
        repo.close()
    # 只读 get 的第二实例（use_cases 侧从不 init_db）同样不裸崩
    reader = SqliteCharStatsRepository(str(db))
    try:
        assert reader.get("测") is None
    finally:
        reader.close()


def test_cache_constructors_tolerate_unwritable_root(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    import httpx

    from backend.integration.ott_repo_manifest import RepoManifestCache
    from backend.integration.ott_script_client import ScriptCache

    cache_dir = _blocked_root(tmp_path) / "typetype" / "cache"
    client = httpx.Client(trust_env=False)
    try:
        RepoManifestCache(cache_dir, client, None)  # 不抛
        ScriptCache(cache_dir, client)  # 不抛
    finally:
        client.close()


# ── ADR-750：未来版本数据预检（旧版不降级改写新版配置/历史）──


def _future_config_text() -> str:
    import json

    return json.dumps(
        {
            "schema_version": 3,
            "future_section": {"enabled": True},
            "typing": {"chord_mode_enabled": True, "future_opt": 42},
            "text_sources": {
                "remote_src": {
                    "label": "R",
                    "loader": "remote_api",
                    "url": "https://example.com/x",
                }
            },
            "default_text_source_key": "remote_src",
            "registry": {"cache_ttl_seconds": 99},
        }
    )


def test_future_schema_config_loads_read_only_byte_identical(tmp_path: Path) -> None:
    """未来版配置：已知字段加载、文件逐字不动、保存拒绝不降级。"""
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.config import runtime_config as rc

    target = tmp_path / "config.json"
    target.write_text(_future_config_text(), encoding="utf-8")
    before = target.read_bytes()
    config = rc.RuntimeConfig.load_from_file(str(target))
    assert config.typing.chord_mode_enabled is True  # 已知字段尽力加载
    assert config._future_schema_version == 3
    assert target.read_bytes() == before  # 不迁移/不清理/不播种写回
    config.update_typing_config(chord_mode_enabled=False)
    assert target.read_bytes() == before  # 保存拒绝，schema 不降级
    assert config._save_pending is True  # 文件换回本版后 flush 可补写


def test_future_schema_sections_ensure_and_migration_gate(tmp_path: Path) -> None:
    """补段入口对未来版逐字不动；迁移判定只认低于当前版本。"""
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.config import runtime_config as rc

    target = tmp_path / "config.json"
    target.write_text(_future_config_text(), encoding="utf-8")
    before = target.read_bytes()
    rc.RuntimeConfig._ensure_config_sections(target)
    assert target.read_bytes() == before
    assert rc.RuntimeConfig._needs_v1_migration({"schema_version": 3}) is False
    assert rc.RuntimeConfig._needs_v1_migration({"schema_version": 1}) is True
    assert rc.RuntimeConfig._needs_v1_migration({}) is True
    # bool/float 不冒充未来版（True==1、3.0 非真 int，维持既有口径）
    assert rc.RuntimeConfig._future_schema({"schema_version": True}) is None
    assert rc.RuntimeConfig._future_schema({"schema_version": 3.0}) is None


def test_config_save_refuses_when_disk_swapped_to_future(tmp_path: Path) -> None:
    """运行期磁盘配置被换成未来版（双机同步）：保存拒绝并转只读。"""
    import json
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.config import runtime_config as rc

    target = tmp_path / "config.json"
    target.write_text(
        json.dumps({"schema_version": 2, "typing": {"chord_mode_enabled": True}}),
        encoding="utf-8",
    )
    config = rc.RuntimeConfig.load_from_file(str(target))
    assert config._future_schema_version is None
    target.write_text(_future_config_text(), encoding="utf-8")  # 他机升级同步过来
    before = target.read_bytes()
    assert config._save_to_file() is False
    assert target.read_bytes() == before
    assert config._future_schema_version == 3


def test_future_version_history_loads_but_save_refused(tmp_path: Path) -> None:
    """未来版打字历史：记录可读、save 拒绝覆盖（含未 load 直接 save）。"""
    import json
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.json_typing_history_store import JsonTypingHistoryStore

    target = tmp_path / "history.json"
    target.write_text(
        json.dumps({"version": 2, "records": [{"id": 1, "future_field": "x"}]}),
        encoding="utf-8",
    )
    before = target.read_bytes()
    store = JsonTypingHistoryStore(target)
    assert store.load()["records"] == [{"id": 1, "future_field": "x"}]
    store.save({"version": 1, "records": [{"id": 2}]})
    assert target.read_bytes() == before
    fresh = JsonTypingHistoryStore(target)  # 未 load 直接 save 同样先查磁盘
    fresh.save({"version": 1, "records": []})
    assert target.read_bytes() == before


# ── ADR-751：字统计库未来版预检（旧版不降级改写新版库）──


def _make_future_stats_db(path: Path, *, stamp: int, column_sql: str) -> None:
    import sqlite3

    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE char_stats (char TEXT PRIMARY KEY, "
        "char_count INTEGER NOT NULL DEFAULT 0, "
        "error_char_count INTEGER NOT NULL DEFAULT 0, "
        "total_ms REAL NOT NULL DEFAULT 0.0, min_ms REAL NOT NULL DEFAULT 0.0, "
        "max_ms REAL NOT NULL DEFAULT 0.0, last_seen TEXT NOT NULL DEFAULT '', "
        f"last_synced_at TEXT, is_dirty INTEGER NOT NULL DEFAULT 1, {column_sql})"
    )
    conn.execute(
        "INSERT INTO char_stats VALUES "
        "('a', 10, 1, 1000, 50, 200, '2026-12-14', NULL, 1, 'dev-1')"
    )
    conn.execute(f"PRAGMA user_version = {stamp}")
    conn.commit()
    conn.close()


def test_future_stats_db_seeded_read_only_byte_identical(tmp_path: Path) -> None:
    """未来版库（新列 NOT NULL 无默认）：读可见、写不崩、原库逐字不动。"""
    import sqlite3
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.sqlite_char_stats_repository import (
        SqliteCharStatsRepository,
    )
    from backend.models.entity.char_stat import CharStat

    target = tmp_path / "stats.db"
    _make_future_stats_db(target, stamp=99, column_sql="device_id TEXT NOT NULL")
    before = target.read_bytes()
    repo = SqliteCharStatsRepository(str(target))
    repo.init_db()
    assert repo._future_schema_version == 99
    stat = repo.get("a")
    assert stat is not None and stat.char_count == 10  # 已知列播种可见
    repo.save(CharStat(char="b", char_count=1, total_ms=100, min_ms=100, max_ms=100))
    repo.replace_all([CharStat(char="c", char_count=1)])  # 不再 IntegrityError
    assert target.read_bytes() == before  # 原库逐字不动
    conn = sqlite3.connect(target)
    assert conn.execute("SELECT char, device_id FROM char_stats").fetchall() == [
        ("a", "dev-1")
    ]
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 99
    conn.close()


def test_unknown_column_without_stamp_treated_as_future(tmp_path: Path) -> None:
    """未知列未盖章（漏 bump）：同样未来版，replace_all 不销毁新列数据。"""
    import sqlite3
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.sqlite_char_stats_repository import (
        SqliteCharStatsRepository,
    )
    from backend.models.entity.char_stat import CharStat

    target = tmp_path / "stats.db"
    _make_future_stats_db(
        target, stamp=0, column_sql="device_id TEXT NOT NULL DEFAULT ''"
    )
    repo = SqliteCharStatsRepository(str(target))
    repo.init_db()
    assert repo._future_schema_version is not None
    repo.replace_all([CharStat(char="a", char_count=10)])
    conn = sqlite3.connect(target)
    assert conn.execute("SELECT device_id FROM char_stats").fetchall() == [("dev-1",)]
    conn.close()


def test_legacy_stats_db_stamped_and_persists(tmp_path: Path) -> None:
    """存量库 user_version=0：init 盖章当前版，读写照常落盘。"""
    import sqlite3
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.sqlite_char_stats_repository import (
        SqliteCharStatsRepository,
    )
    from backend.models.entity.char_stat import CharStat

    target = tmp_path / "stats.db"
    repo = SqliteCharStatsRepository(str(target))
    repo.init_db()
    assert repo._future_schema_version is None
    repo.save(CharStat(char="a", char_count=3, total_ms=30, min_ms=10, max_ms=10))
    repo.close()
    conn = sqlite3.connect(target)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == (
        SqliteCharStatsRepository._SCHEMA_VERSION
    )
    assert conn.execute("SELECT char_count FROM char_stats").fetchall() == [(3,)]
    conn.close()
    again = SqliteCharStatsRepository(str(target))  # 盖章后重开不误判未来版
    again.init_db()
    assert again._future_schema_version is None
    assert again.get("a") is not None


def test_future_stats_db_second_instance_without_init(tmp_path: Path) -> None:
    """只读第二实例（不调 init_db）打开未来版库同样播种可读。"""
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from backend.integration.sqlite_char_stats_repository import (
        SqliteCharStatsRepository,
    )

    target = tmp_path / "stats.db"
    _make_future_stats_db(target, stamp=99, column_sql="device_id TEXT NOT NULL")
    before = target.read_bytes()
    repo = SqliteCharStatsRepository(str(target))
    stat = repo.get("a")  # 无 init_db 直读
    assert stat is not None and stat.char_count == 10
    assert target.read_bytes() == before


def _signal_probe_script(
    marker: Path,
    *,
    hang_in_shutdown: bool,
    block_mask: bool = False,
    pending: bool = False,
) -> str:
    hang = "import time; time.sleep(30)\n" if hang_in_shutdown else ""
    # ADR-761：模拟父进程 exec 前阻塞所管信号（掩码跨 exec 继承）；
    # pending 再在安装前自发一个 SIGTERM 挂起待投递。
    mask_setup = ""
    if block_mask or pending:
        mask_setup = (
            "import signal as _sig\n"
            "_sig.pthread_sigmask(_sig.SIG_BLOCK,"
            " {_sig.SIGTERM, _sig.SIGINT})\n"
        )
        if pending:
            mask_setup += "os.kill(os.getpid(), _sig.SIGTERM)\n"
    return (
        "import os, sys\n"
        + mask_setup
        + "from PySide6.QtCore import QCoreApplication, QTimer\n"
        "from src.backend.utils.signal_shutdown import (\n"
        "    install_graceful_signal_shutdown,\n"
        ")\n"
        "app = QCoreApplication(sys.argv)\n"
        "handle = install_graceful_signal_shutdown(app)\n"
        f"marker = {str(marker)!r}\n"
        "QTimer.singleShot(200, lambda: open(marker + '.ready', 'w')"
        ".write('ready'))\n"
        "code = app.exec()\n"
        "open(marker, 'w').write(f'flush sig={handle.received_signal}')\n"
        + hang
        + "os._exit(128 + handle.received_signal"
        " if handle.received_signal else code)\n"
    )


def _run_signal_probe(
    tmp_path: Path, signum: int, *, hang: bool = False, block_mask: bool = False
):
    import os
    import signal as signal_mod
    import subprocess
    import sys
    import time

    marker = tmp_path / "marker"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-c",
            _signal_probe_script(marker, hang_in_shutdown=hang, block_mask=block_mask),
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        ready = Path(str(marker) + ".ready")
        deadline = time.monotonic() + 30
        while not ready.exists():
            assert time.monotonic() < deadline, "探针未就绪"
            assert proc.poll() is None, proc.stderr.read() if proc.stderr else ""
            time.sleep(0.05)
        proc.send_signal(signum)
        if hang:
            deadline = time.monotonic() + 30
            while not marker.exists():
                assert time.monotonic() < deadline, "优雅退出未开始"
                time.sleep(0.05)
            proc.send_signal(signal_mod.SIGTERM)  # 第二个信号强杀
        return proc, marker
    except BaseException:
        proc.kill()
        raise


def test_sigterm_flushes_then_exits_143(tmp_path: Path) -> None:
    """ADR-752：SIGTERM 不再直接杀进程，先走 shutdown flush。"""
    import signal as signal_mod
    import sys

    if sys.platform == "win32":
        return  # Windows 无 SIGTERM 投递语义
    proc, marker = _run_signal_probe(tmp_path, signal_mod.SIGTERM)
    assert proc.wait(timeout=30) == 128 + signal_mod.SIGTERM
    assert marker.read_text(encoding="utf-8") == f"flush sig={signal_mod.SIGTERM}"


def test_sigint_not_swallowed_by_qt_loop(tmp_path: Path) -> None:
    """ADR-752：Ctrl+C 不再被 Qt C++ 事件循环无限期吞掉。"""
    import signal as signal_mod
    import sys

    if sys.platform == "win32":
        return
    proc, marker = _run_signal_probe(tmp_path, signal_mod.SIGINT)
    assert proc.wait(timeout=30) == 128 + signal_mod.SIGINT
    assert marker.read_text(encoding="utf-8") == f"flush sig={signal_mod.SIGINT}"


def test_second_signal_force_kills_hung_shutdown(tmp_path: Path) -> None:
    """ADR-752：退出卡死时第二个 SIGTERM 立即强杀，不锁死用户。"""
    import signal as signal_mod
    import sys

    if sys.platform == "win32":
        return
    proc, marker = _run_signal_probe(tmp_path, signal_mod.SIGTERM, hang=True)
    assert proc.wait(timeout=30) == -signal_mod.SIGTERM
    assert marker.exists()  # 优雅退出确实先开始了


def test_signal_shutdown_wiring_and_no_wakeup_theft() -> None:
    """ADR-752：main 接线在 exec 前、退出码 128+信号；不抢他人 wakeup fd。"""
    import signal as signal_mod
    import socket
    import sys

    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    install_at = main_text.index("install_graceful_signal_shutdown(runtime.app)")
    exec_at = main_text.index("runtime.app.exec()")
    shutdown_at = main_text.index("shutdown(runtime)", exec_at)
    assert install_at < exec_at < shutdown_at
    assert "128 + signals.received_signal" in main_text

    sys.path.insert(0, str(ROOT))
    from PySide6.QtCore import QObject

    from src.backend.utils.signal_shutdown import (
        install_graceful_signal_shutdown,
    )

    class _FakeApp(QObject):
        def quit(self) -> None:  # noqa: D102
            pass

    reader, writer = socket.socketpair()
    writer.setblocking(False)
    previous_handler = signal_mod.getsignal(signal_mod.SIGTERM)
    try:
        signal_mod.set_wakeup_fd(writer.fileno())
        handle = install_graceful_signal_shutdown(_FakeApp())
        assert handle is not None
        assert handle._notifier is None  # 他人 wakeup fd 不抢，回落心跳
        assert handle._timer is not None
        assert signal_mod.set_wakeup_fd(-1) == writer.fileno()  # 原样未动
        handle.close()
        assert signal_mod.getsignal(signal_mod.SIGTERM) == previous_handler
    finally:
        signal_mod.set_wakeup_fd(-1)
        reader.close()
        writer.close()


def test_blocked_signal_mask_inherited_still_graceful(tmp_path: Path) -> None:
    """ADR-761：继承的阻塞掩码不再让 SIGTERM 全无反应。"""
    import signal as signal_mod
    import sys

    if sys.platform == "win32" or not hasattr(signal_mod, "pthread_sigmask"):
        return
    proc, marker = _run_signal_probe(tmp_path, signal_mod.SIGTERM, block_mask=True)
    assert proc.wait(timeout=30) == 128 + signal_mod.SIGTERM
    assert marker.read_text(encoding="utf-8") == f"flush sig={signal_mod.SIGTERM}"


def test_pending_signal_before_install_delivered_gracefully(
    tmp_path: Path,
) -> None:
    """ADR-761：安装前挂起的 SIGTERM 解除掩码后走优雅退出。"""
    import os
    import signal as signal_mod
    import subprocess
    import sys

    if sys.platform == "win32" or not hasattr(signal_mod, "pthread_sigmask"):
        return
    marker = tmp_path / "marker"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            _signal_probe_script(marker, hang_in_shutdown=False, pending=True),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 128 + signal_mod.SIGTERM, proc.stderr
    assert marker.read_text(encoding="utf-8") == f"flush sig={signal_mod.SIGTERM}"


def test_close_restores_inherited_mask_unmanaged_untouched() -> None:
    """ADR-761：close 恢复继承掩码；未管信号（SIGQUIT）不动。"""
    import signal as signal_mod
    import sys

    if sys.platform == "win32" or not hasattr(signal_mod, "pthread_sigmask"):
        return
    sys.path.insert(0, str(ROOT))
    from PySide6.QtCore import QObject

    from src.backend.utils.signal_shutdown import (
        install_graceful_signal_shutdown,
    )

    class _FakeApp(QObject):
        def quit(self) -> None:  # noqa: D102
            pass

    sigquit = signal_mod.SIGQUIT
    signal_mod.pthread_sigmask(signal_mod.SIG_BLOCK, {signal_mod.SIGTERM, sigquit})
    handle = None
    try:
        handle = install_graceful_signal_shutdown(_FakeApp())
        assert handle is not None
        mask = signal_mod.pthread_sigmask(signal_mod.SIG_BLOCK, [])
        assert signal_mod.SIGTERM not in mask  # 所管信号已解除
        assert sigquit in mask  # 未管信号原样
        handle.close()
        mask = signal_mod.pthread_sigmask(signal_mod.SIG_BLOCK, [])
        assert signal_mod.SIGTERM in mask  # 继承掩码恢复
        assert sigquit in mask
    finally:
        if handle is not None:
            handle.close()
        signal_mod.pthread_sigmask(
            signal_mod.SIG_UNBLOCK, {signal_mod.SIGTERM, sigquit}
        )


def test_signal_mask_unblock_wiring_order() -> None:
    """ADR-761：解除掩码在投递通道就绪后；强杀路径不恢复掩码。"""
    text = (ROOT / "src/backend/utils/signal_shutdown.py").read_text(encoding="utf-8")
    install_body = text[text.index("def install_graceful_signal_shutdown") :]
    assert install_body.index("handle._timer = timer") < install_body.index(
        "handle._unblock_inherited_mask()"
    )
    assert install_body.index("handle._unblock_inherited_mask()") < (
        install_body.index("return handle")
    )
    restore_body = text[
        text.index("def _restore_handlers") : text.index("def _unblock")
    ]
    assert "pthread_sigmask" not in restore_body
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "pthread_sigmask" not in bootstrap_text


def _run_main_cli(tmp_path: Path, *args: str, env_overrides=None):
    import os
    import subprocess
    import sys

    import tempfile

    home = Path(tempfile.mkdtemp(dir=tmp_path))
    env = dict(
        os.environ,
        HOME=str(home),
        USERPROFILE=str(home),
        APPDATA=str(home / "AppData" / "Roaming"),
        LOCALAPPDATA=str(home / "AppData" / "Local"),
        XDG_CONFIG_HOME=str(home / "c"),
        XDG_DATA_HOME=str(home / "d"),
        XDG_CACHE_HOME=str(home / "ca"),
        QT_QPA_PLATFORM="offscreen",
    )
    for key, value in (env_overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    proc = subprocess.run(
        [sys.executable, "main.py", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    seeded = [p for p in home.rglob("*") if p.is_file()]
    return proc, seeded


def test_cli_help_and_version_exit_without_seeding(tmp_path: Path) -> None:
    """ADR-753：--help/--version 打 stdout 退出 0，不播种不拉 GUI。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.version import APP_VERSION

    proc, seeded = _run_main_cli(tmp_path, "--help")
    assert proc.returncode == 0
    assert "用法: typetype" in proc.stdout
    assert seeded == []

    proc, seeded = _run_main_cli(tmp_path, "--version")
    assert proc.returncode == 0
    assert proc.stdout == f"typetype {APP_VERSION}\n"
    assert seeded == []


def test_cli_unknown_and_positional_exit_2_without_seeding(
    tmp_path: Path,
) -> None:
    """ADR-753/854：未知开关/不存在的文本文件退出 2 明说，不静默拉 GUI。"""
    proc, seeded = _run_main_cli(tmp_path, "--bogus-xyz")
    assert proc.returncode == 2
    assert "未知选项: --bogus-xyz" in proc.stderr
    assert seeded == []

    proc, seeded = _run_main_cli(tmp_path, "/tmp/some.txt")
    assert proc.returncode == 2
    assert "文件不存在: /tmp/some.txt" in proc.stderr  # ADR-854
    assert seeded == []


def test_cli_qt_options_pass_through() -> None:
    """ADR-753：Qt 自有开关（单/双横线、= 形、带值）原样放行。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.cli_args import evaluate_cli_args

    for args in (
        [],
        ["-platform", "offscreen"],
        ["--platform=offscreen"],
        ["-style", "Fusion", "-reverse"],
        ["-session", "x", "--stylesheet=y.qss"],
        ["--"],
    ):
        assert evaluate_cli_args(args, "0.0.0").exit_code is None, args
    # 带值开关缺值是错误，不是把下一开关当值吞掉后拉 GUI
    assert evaluate_cli_args(["-platform"], "0.0.0").exit_code == 2


def test_cli_error_echo_strips_terminal_escapes() -> None:
    """ADR-753：错误回显剥 ESC 等控制字符并截断，防终端注入。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.cli_args import evaluate_cli_args

    decision = evaluate_cli_args(["\x1b[31mRED\x07"], "0.0.0")
    assert decision.exit_code == 2
    assert "\x1b" not in decision.stderr
    assert "\x07" not in decision.stderr
    long_decision = evaluate_cli_args(["--" + "x" * 500], "0.0.0")
    assert "x" * 100 not in long_decision.stderr
    # main 接线在 Qt 导入之前（判定不依赖 Qt、不播种的前提）
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("evaluate_cli_args(sys.argv[1:]") < main_text.index(
        "from PySide6.QtWidgets import QApplication"
    )


# ── ADR-754：显示环境预检（无显示不再播种后 abort 134）──


def test_no_display_exits_1_without_seeding(tmp_path: Path) -> None:
    """ADR-754：无 DISPLAY/Wayland 启动退出 1 说清原因，零播种。"""
    import sys

    if not sys.platform.startswith("linux"):
        return  # Windows/macOS 原生窗口系统不靠环境变量寻址
    proc, seeded = _run_main_cli(
        tmp_path,
        env_overrides={
            "QT_QPA_PLATFORM": None,
            "DISPLAY": None,
            "WAYLAND_DISPLAY": None,
            "XDG_RUNTIME_DIR": str(tmp_path),
        },
    )
    assert proc.returncode == 1
    assert "没有可用的显示环境" in proc.stderr
    assert "-platform offscreen" in proc.stderr
    assert seeded == []

    # DISPLAY 指向不存在的本地 X 服务器同样拦下，不 abort
    proc, seeded = _run_main_cli(
        tmp_path,
        env_overrides={
            "QT_QPA_PLATFORM": None,
            "DISPLAY": ":99",
            "WAYLAND_DISPLAY": None,
            "XDG_RUNTIME_DIR": str(tmp_path),
        },
    )
    assert proc.returncode == 1
    assert "DISPLAY=:99" in proc.stderr
    assert seeded == []


def test_display_platform_matrix() -> None:
    """ADR-754：平台规格判定——回退列表/无头/未知放行，确定死才拦。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.display_preflight import evaluate_display

    dead = lambda path: False  # noqa: E731
    alive = lambda path: True  # noqa: E731
    unknown = lambda path: None  # noqa: E731
    linux = {"platform_name": "linux"}

    # 非 Linux 一律放行
    assert evaluate_display([], {}, platform_name="win32", probe=dead) is None
    assert evaluate_display([], {}, platform_name="darwin", probe=dead) is None
    # 无头平台与未知平台（自定义插件）放行
    for spec in ("offscreen", "minimal", "eglfs", "my-custom-plugin"):
        assert (
            evaluate_display([], {"QT_QPA_PLATFORM": spec}, probe=dead, **linux) is None
        ), spec
    # 回退列表任一可用即放行；全死才拦
    assert (
        evaluate_display(
            [], {"QT_QPA_PLATFORM": "wayland;offscreen"}, probe=dead, **linux
        )
        is None
    )
    assert evaluate_display([], {"QT_QPA_PLATFORM": "wayland;xcb"}, probe=dead, **linux)
    # -platform 参数优先于环境变量；name:options 形同认
    assert (
        evaluate_display(
            ["-platform", "offscreen"],
            {"QT_QPA_PLATFORM": "xcb"},
            probe=dead,
            **linux,
        )
        is None
    )
    assert evaluate_display(["--platform=xcb:foo"], {}, probe=dead, **linux)
    # xcb：DISPLAY 缺失/空拦，远程形与探活不明放行，本地活 socket 放行
    assert evaluate_display(
        [], {"QT_QPA_PLATFORM": "xcb", "DISPLAY": ""}, probe=alive, **linux
    )
    assert (
        evaluate_display(
            [],
            {"QT_QPA_PLATFORM": "xcb", "DISPLAY": "host.example:0"},
            probe=dead,
            **linux,
        )
        is None
    )
    assert (
        evaluate_display(
            [],
            {"QT_QPA_PLATFORM": "xcb", "DISPLAY": ":0"},
            probe=unknown,
            **linux,
        )
        is None
    )
    assert (
        evaluate_display(
            ["-display", ":0"],
            {"QT_QPA_PLATFORM": "xcb"},
            probe=alive,
            **linux,
        )
        is None
    )
    # 其他 Qt 带值开关的值不误认成 -platform
    assert (
        evaluate_display(
            ["-style", "-platform"],
            {"QT_QPA_PLATFORM": "offscreen"},
            probe=dead,
            **linux,
        )
        is None
    )


def test_display_wayland_socket_resolution() -> None:
    """ADR-754：Wayland socket 路径解析——相对/绝对/缺省名/缺运行时目录。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.display_preflight import evaluate_display

    seen: list[str] = []

    def probe(path: str):
        seen.append(path)
        return path.endswith("wayland-1")

    base = {"QT_QPA_PLATFORM": "wayland", "XDG_RUNTIME_DIR": "/run/user/1000"}
    assert (
        evaluate_display(
            [],
            {**base, "WAYLAND_DISPLAY": "wayland-1"},
            platform_name="linux",
            probe=probe,
        )
        is None
    )
    assert seen == ["/run/user/1000/wayland-1"]
    # 缺省名 wayland-0；绝对路径直接探
    assert evaluate_display([], base, platform_name="linux", probe=lambda p: False)
    assert (
        evaluate_display(
            [],
            {"QT_QPA_PLATFORM": "wayland-egl", "WAYLAND_DISPLAY": "/tmp/wl-1"},
            platform_name="linux",
            probe=lambda p: p == "/tmp/wl-1",
        )
        is None
    )
    # 相对名但无 XDG_RUNTIME_DIR：确定找不到，拦
    problem = evaluate_display(
        [],
        {"QT_QPA_PLATFORM": "wayland", "WAYLAND_DISPLAY": "wayland-1"},
        platform_name="linux",
        probe=lambda p: True,
    )
    assert problem and "XDG_RUNTIME_DIR" in problem
    # 默认规格（无 -platform/环境）：wayland 或 xcb 任一活即放行
    assert (
        evaluate_display(
            [],
            {"DISPLAY": ":0", "XDG_RUNTIME_DIR": "/run/user/1000"},
            platform_name="linux",
            probe=lambda p: p == "/tmp/.X11-unix/X0",
        )
        is None
    )


def test_display_preflight_wiring_and_real_probe() -> None:
    """ADR-754：main/bootstrap 接线在播种前；真实 socket 探活口径。"""
    import socket
    import sys

    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("evaluate_display(sys.argv[1:])") < main_text.index(
        "from PySide6.QtWidgets import QApplication"
    )
    bootstrap_at = main_text.index("def bootstrap(")
    assert main_text.index("evaluate_display(_args)", bootstrap_at) < (
        main_text.index("ensure_app_initialized()", bootstrap_at)
    )
    assert "raise RuntimeError(_display_problem)" in main_text

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.display_preflight import _probe_socket

    if not sys.platform.startswith("linux"):
        return
    # 不存在的 socket 确定判死；活 socket 判活
    assert _probe_socket("/tmp/typetype-no-such-socket-754") is False
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    path = f"/tmp/typetype-probe-754-{socket.gethostname()}"
    import os

    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    try:
        server.bind(path)
        server.listen(1)
        assert _probe_socket(path) is True
    finally:
        server.close()
        os.unlink(path)


# ── ADR-755：单实例守卫（同一配置目录不再双开同库并发）──


def test_second_instance_exits_1_without_seeding(tmp_path: Path) -> None:
    """ADR-755/855：已有实例持锁时第二次启动转发后退出 0，零播种。

    ADR-855 前是明说退出 1；现投信箱请运行中窗口来到
    前台（无文件参数），投递失败才回落退出 1。
    """
    import os
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.single_instance import acquire_instance_lock

    home = tmp_path / "home"
    # ADR-785：锁在平台配置目录下（app_paths 口径）——旧写法
    # 只按 Linux XDG 拼路径，macOS 上应用看的是
    # ~/Library/Application Support/TypeType，持锁对它不可见、
    # 第二实例照常拉起（CI 实测 60 秒超时）；Windows 同理走
    # APPDATA。env 一并按平台给齐。
    if sys.platform == "darwin":
        lock_path = (
            home / "Library" / "Application Support" / "TypeType" / "instance.lock"
        )
        overrides = {"HOME": str(home)}
    elif sys.platform.startswith("win"):
        lock_path = home / "AppData" / "Roaming" / "TypeType" / "instance.lock"
        overrides = {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
        }
    else:
        lock_path = home / "c" / "typetype" / "instance.lock"
        overrides = {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / "c"),
            "XDG_DATA_HOME": str(home / "d"),
        }
    held = acquire_instance_lock(lock_path, env={})
    assert held is not None and held.held
    try:
        proc, seeded = _run_main_cli(tmp_path, env_overrides=overrides)
        # _run_main_cli 自建 home 覆盖 HOME/XDG 后再套 overrides，
        # 实际生效的是 overrides 指向的 home；播种清单按其自建
        # 目录统计恒空，另行核对真实 home 只有锁文件。
        assert proc.returncode == 0
        assert "已在运行" in proc.stdout
        assert "来到前台" in proc.stdout
        assert seeded == []
        files = sorted(p for p in home.rglob("*") if p.is_file())
        assert lock_path in files
        requests = [p for p in files if p.name.startswith("request-")]
        assert len(requests) == 1
        assert requests[0].parent.name == "instance-inbox"
        assert len(files) == 2
    finally:
        held.close()
    # 持锁期间读锁文件在 Windows 被 msvcrt 字节锁拒绝，释放后读
    assert lock_path.read_text(encoding="utf-8").strip() == str(os.getpid())


def test_instance_lock_contention_and_release(tmp_path: Path) -> None:
    """ADR-755：同路径第二把锁判冲突，释放后可再取得，pid 落盘。"""
    import os
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.single_instance import acquire_instance_lock

    lock_path = tmp_path / "cfg" / "instance.lock"
    first = acquire_instance_lock(lock_path, env={})
    assert first is not None and first.held
    try:
        assert acquire_instance_lock(lock_path, env={}) is None
        # 不同配置目录互不影响（独立实例）
        other = acquire_instance_lock(tmp_path / "cfg2" / "instance.lock", env={})
        assert other is not None and other.held
        other.close()
        if not sys.platform.startswith("win"):
            assert lock_path.stat().st_mode & 0o777 == 0o600
    finally:
        first.close()
    # pid 落盘：持锁期间 Windows 读锁文件被拒，释放后核对
    assert lock_path.read_text(encoding="utf-8").strip() == str(os.getpid())
    # 释放后可再取得（崩溃/退出不留死锁，锁文件保留不删）
    again = acquire_instance_lock(lock_path, env={})
    assert again is not None and again.held
    again.close()
    again.close()  # 重复 close 无操作


def test_instance_lock_degrades_and_env_override(tmp_path: Path) -> None:
    """ADR-755：环境放行/路径不可用/特殊文件一律降级，不成启动失败源。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.single_instance import acquire_instance_lock

    lock_path = tmp_path / "instance.lock"
    held = acquire_instance_lock(lock_path, env={})
    assert held is not None and held.held
    try:
        # 显式多开开关放行（真值口径大小写/空白不敏感），假值不放行
        for value in ("1", "true", " YES ", "on"):
            bypass = acquire_instance_lock(
                lock_path, env={"TYPETYPE_ALLOW_MULTIPLE_INSTANCES": value}
            )
            assert bypass is not None and not bypass.held, value
        assert (
            acquire_instance_lock(
                lock_path, env={"TYPETYPE_ALLOW_MULTIPLE_INSTANCES": "0"}
            )
            is None
        )
    finally:
        held.close()
    # 配置目录不可解析（None）降级放行
    degraded = acquire_instance_lock(None, env={})
    assert degraded is not None and not degraded.held
    # 锁路径父级是普通文件（目录不可建）降级放行
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    degraded = acquire_instance_lock(blocker / "instance.lock", env={})
    assert degraded is not None and not degraded.held
    # 锁路径是目录（不可开）降级放行
    dir_path = tmp_path / "dir.lock"
    dir_path.mkdir()
    degraded = acquire_instance_lock(dir_path, env={})
    assert degraded is not None and not degraded.held


def test_single_instance_wiring_before_qt_and_seeding() -> None:
    """ADR-755：main 接线在显示预检后、Qt 导入前；bootstrap 不受影响。"""
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    qt_at = main_text.index("from PySide6.QtWidgets import QApplication")
    assert (
        main_text.index("evaluate_display(sys.argv[1:])")
        < main_text.index("acquire_instance_lock(_instance_lock_path)")
        < qt_at
    )
    assert "已在运行" in main_text
    # 程序化 bootstrap 不加锁：ui_probe/测试同进程多实例不受影响
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "acquire_instance_lock" not in bootstrap_text


# ── ADR-756：继承进程状态预检（标准流缺失/破裂管道 + umask 属主位）──


def test_cli_closed_stdout_and_broken_pipe_keep_exit_code(tmp_path: Path) -> None:
    """ADR-756：关 stdout 不裸崩、破裂管道不改退出码（旧 1/120）。"""
    import os
    import subprocess
    import sys

    if sys.platform.startswith("win"):
        return  # fd 关闭语义为 POSIX 形态；Windows 无控制台走 None 流单测
    home = tmp_path / "home"
    home.mkdir()
    env = dict(
        os.environ,
        HOME=str(home),
        USERPROFILE=str(home),
        APPDATA=str(home / "AppData" / "Roaming"),
        LOCALAPPDATA=str(home / "AppData" / "Local"),
        XDG_CONFIG_HOME=str(home / "c"),
        XDG_DATA_HOME=str(home / "d"),
        QT_QPA_PLATFORM="offscreen",
    )
    # stdout 启动时已关闭：sys.stdout 为 None，旧口径 AttributeError 退出 1
    err_path = tmp_path / "err.txt"
    with err_path.open("wb") as err_file:
        proc = subprocess.run(
            [sys.executable, "main.py", "--help"],
            cwd=ROOT,
            env=env,
            stderr=err_file,
            preexec_fn=lambda: os.close(1),
            timeout=60,
        )
    assert proc.returncode == 0
    assert err_path.read_text(encoding="utf-8") == ""
    # 读者提前关闭：help 仍 0、未知参数仍 2，无 Exception ignored 刷屏
    for args, stream, expected in (
        (["--help"], "stdout", 0),
        (["--bogus-xyz"], "stderr", 2),
    ):
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        kwargs = {stream: write_fd}
        other = "stderr" if stream == "stdout" else "stdout"
        kwargs[other] = subprocess.PIPE
        proc = subprocess.Popen(
            [sys.executable, "main.py", *args],
            cwd=ROOT,
            env=env,
            text=True,
            encoding="utf-8",
            **kwargs,
        )
        os.close(write_fd)
        out, err = proc.communicate(timeout=60)
        assert proc.returncode == expected, args
        assert "BrokenPipeError" not in (out or "") + (err or "")
    assert [p for p in home.rglob("*") if p.is_file()] == []


def test_standard_streams_repaired_and_fds_occupied(tmp_path: Path) -> None:
    """ADR-756：None 流换 devnull、缺失 fd 被占位不被后续打开复用。"""
    import ast
    import io
    import os
    import subprocess
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import safe_write

    assert safe_write(None, "x") is False
    assert safe_write(sys.stdout, "") is True
    closed = io.StringIO()
    closed.close()
    assert safe_write(closed, "x") is False

    report = tmp_path / "report.txt"
    code = (
        "import os, sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from src.backend.utils.inherited_state import (\n"
        "    ensure_standard_streams, safe_write)\n"
        "repaired = ensure_standard_streams()\n"
        "fd = os.open(os.devnull, os.O_RDONLY)\n"
        "ok = safe_write(sys.stdout, 'x\\n') and safe_write(sys.stderr, 'y\\n')\n"
        f"open({str(report)!r}, 'w').write(repr((repaired, fd, ok,\n"
        "    sys.stdin is not None, sys.stdout is not None,\n"
        "    sys.stderr is not None)))\n"
    )
    if sys.platform.startswith("win"):
        return
    # 三个标准 fd 启动时全关：解释器把三流置 None
    proc = subprocess.run(
        [sys.executable, "-c", code],
        preexec_fn=lambda: [os.close(fd) for fd in (0, 1, 2)],
        timeout=60,
    )
    assert proc.returncode == 0
    repaired, fd, ok, has_in, has_out, has_err = ast.literal_eval(
        report.read_text(encoding="utf-8")
    )
    assert set(repaired) == {"stdin", "stdout", "stderr"}
    assert fd > 2  # 0/1/2 已被 devnull 占位，数据文件不会复用标准 fd 号
    assert ok and has_in and has_out and has_err


def test_umask_owner_bits_cleared_group_other_preserved(tmp_path: Path) -> None:
    """ADR-756：umask 只清属主掩码，组/其他逐字保留；建目录文件属主可达。"""
    import subprocess
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import normalize_umask

    for old, new in ((0o777, 0o077), (0o700, 0o000), (0o022, 0o022), (0o027, 0o027)):
        state = {"current": old}

        def fake_umask(mask: int, state=state) -> int:
            previous = state["current"]
            state["current"] = mask
            return previous

        assert normalize_umask(fake_umask, platform_name="linux") == (old, new)
        assert state["current"] == new
    # Windows 不动；调用失败降级 None
    assert normalize_umask(lambda mask: 0o777, platform_name="win32") is None

    def failing_umask(mask: int) -> int:
        raise OSError("no umask")

    assert normalize_umask(failing_umask, platform_name="linux") is None
    if sys.platform.startswith("win"):
        return
    # 真实形态：umask 0o777 下归一化后 mkdir 0o700 / open 0o600 不再建 000
    target = tmp_path / "d"
    code = (
        "import os, sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "os.umask(0o777)\n"
        "from src.backend.utils.inherited_state import normalize_umask\n"
        "assert normalize_umask() == (0o777, 0o077)\n"
        f"os.mkdir({str(target)!r}, 0o700)\n"
        f"fd = os.open({str(target / 'f')!r}, os.O_CREAT | os.O_WRONLY, 0o600)\n"
        "os.close(fd)\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], timeout=60)
    assert proc.returncode == 0
    assert target.stat().st_mode & 0o777 == 0o700
    assert (target / "f").stat().st_mode & 0o777 == 0o600


def test_inherited_state_wiring_before_everything() -> None:
    """ADR-756：main 最前接线、判定输出走 safe_write、bootstrap 不改宿主。"""
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("ensure_inherited_process_state()") < main_text.index(
        "ensure_utf8_filesystem(sys.argv)"
    )
    assert main_text.index("ensure_inherited_process_state()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    # CLI/显示/单实例三处判定输出全走 safe_write，无裸 sys.std*.write
    assert "sys.stdout.write(" not in main_text
    assert "sys.stderr.write(" not in main_text
    # ADR-757 启动资源警告、ADR-758 Qt 环境警告、
    # ADR-764 Qt 几何警告、ADR-766 内存上限错误/警告、
    # ADR-768 交互模式警告、ADR-770 栈上限错误、
    # ADR-772 进程数上限错误/警告、ADR-773 SSL 密钥
    # 日志警告、ADR-774 SSL 证书警告、ADR-775 继承
    # 信号忽略警告、ADR-776 非阻塞标准流/间隔
    # 定时器警告、ADR-778 特殊环境文件警告、ADR-779
    # CPU 时间上限错误/警告、ADR-780 PATH 相对条目
    # 警告、ADR-781 动态链接器路径警告、ADR-783 相对
    # 临时目录警告、ADR-784 PYTHONEXECUTABLE
    # 警告同走 safe_write，ADR-855 单实例转发两句说明同走
    # （4 → 5 → 6 → 7 → 9 → 10 → 11 → 13 → 14 → 15 → 16 → 18 → 19 → 21 → 22 → 23 → 24 → 25 → 27）
    assert len(re.findall(r"safe_write\(\s*sys\.", main_text)) == 27
    # 程序化 bootstrap 不改宿主进程的流与 umask
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "ensure_inherited_process_state" not in bootstrap_text
    assert "normalize_umask" not in bootstrap_text


def test_open_file_soft_limit_raised_within_hard_limit() -> None:
    """ADR-757：软上限在硬上限内抬到 4096，硬上限低时只抬到硬上限。"""
    import subprocess
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.startup_resources import raise_open_file_soft_limit

    def run_case(soft: int, hard: int) -> tuple[tuple[int, int] | None, list]:
        calls: list = []

        def fake_get(_which: int) -> tuple[int, int]:
            return (soft, hard)

        def fake_set(_which: int, limits: tuple[int, int]) -> None:
            calls.append(limits)

        result = raise_open_file_soft_limit(fake_get, fake_set, platform_name="linux")
        return result, calls

    # 软 16/32/64（实证 abort/静默缺文件）→ 抬到 4096，硬上限不动
    for soft in (16, 32, 64, 1024):
        assert run_case(soft, 524288) == ((soft, 4096), [(4096, 524288)])
    # 硬上限本身低：只抬到硬上限，返回值暴露仍过低
    assert run_case(16, 32) == ((16, 32), [(32, 32)])
    assert run_case(32, 32) == ((32, 32), [])
    # 已达目标 / 无穷：不动
    assert run_case(4096, 524288) == (None, [])
    assert run_case(-1, -1) == (None, [])
    # Windows 无 resource 语义：不动
    assert (
        raise_open_file_soft_limit(
            lambda _w: (16, 4096), lambda _w, _l: None, platform_name="win32"
        )
        is None
    )

    def failing_get(_which: int) -> tuple[int, int]:
        raise OSError("no rlimit")

    assert (
        raise_open_file_soft_limit(
            failing_get, lambda _w, _l: None, platform_name="linux"
        )
        is None
    )
    if sys.platform.startswith("win"):
        return
    # 真实形态：子进程软上限压到 16 后抬升，能同时打开 200 个文件
    code = (
        "import os, resource, sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)\n"
        "resource.setrlimit(resource.RLIMIT_NOFILE, (16, hard))\n"
        "from src.backend.utils.startup_resources import (\n"
        "    raise_open_file_soft_limit)\n"
        "result = raise_open_file_soft_limit()\n"
        "fds = [os.open(os.devnull, os.O_RDONLY) for _ in range(200)]\n"
        "print(result, len(fds))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.startswith("(16, 4096) 200")


def test_writable_probe_reports_unwritable_dirs(tmp_path: Path) -> None:
    """ADR-757：写探针建目录清残留、不可写明报、同目录去重。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.startup_resources import probe_writable_dirs

    ok_dir = tmp_path / "new" / "config"
    assert probe_writable_dirs([("配置目录", ok_dir)]) == ()
    assert ok_dir.is_dir()
    assert list(ok_dir.iterdir()) == []  # 探针文件已删，无残留

    # 父路径是普通文件（ENOTDIR，root 下也成立的不可写形态）
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    bad_dir = blocker / "config"
    failures = probe_writable_dirs(
        [("配置目录", bad_dir), ("数据目录", bad_dir), ("数据目录", ok_dir)]
    )
    assert len(failures) == 1  # 同目录去重，可写目录不报
    # 标签合并明说两处同堵（ADR-788）
    assert failures[0].label == "配置目录/数据目录"
    assert failures[0].path == bad_dir
    assert failures[0].reason

    # 目录位置被普通文件占位
    file_dir = tmp_path / "occupied"
    file_dir.write_text("x", encoding="utf-8")
    failures = probe_writable_dirs([("数据目录", file_dir)])
    assert len(failures) == 1
    assert failures[0].reason


def test_unwritable_startup_dirs_warn_but_help_stays_clean(
    tmp_path: Path,
) -> None:
    """ADR-757：不可写目录启动明说警告继续降级，--help 不警告不建目录。"""
    import os
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    if sys.platform == "darwin":
        # ADR-785：macOS 配置/数据同根 ~/Library/Application
        # Support/TypeType（XDG 不生效，CI 实测旧写法警告
        # 永不出现）；把 Library 做成普通文件，两处同堵。
        (home / "Library").write_text("x", encoding="utf-8")
        env = {
            **os.environ,
            "HOME": str(home),
            "QT_QPA_PLATFORM": "offscreen",
        }
    else:
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(blocker / "config"),
            "XDG_DATA_HOME": str(blocker / "data"),
            "QT_QPA_PLATFORM": "offscreen",
        }
    # --help 在探针之前判定：退出 0、无警告、零播种
    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert help_proc.returncode == 0
    assert "不可写" not in help_proc.stdout + help_proc.stderr
    # macOS 的 Library 阻挡文件本身在 home 内，不算播种
    assert [p for p in home.rglob("*") if p.is_file() and p.name != "Library"] == []

    # 正常启动：stderr 明说两处不可写与后果，进程继续运行（降级不退出）
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                if "不可写" in text:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            if sys.platform == "darwin":
                # 配置/数据同根：只探一次、标签合并明说
                # 两处同堵（ADR-788），不报两遍。
                assert "配置目录/数据目录不可写" in text
            else:
                assert "配置目录不可写" in text
                assert "数据目录不可写" in text
            assert "可能不落盘" in text
            assert proc.poll() is None  # 警告后继续降级运行，不退出
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)


def test_startup_resources_wiring_order() -> None:
    """ADR-757：fd 抬升在判定前、写探针在单实例后 Qt 前、bootstrap 不动宿主。"""
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("raise_open_file_soft_limit()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    assert main_text.index("acquire_instance_lock(") < main_text.index(
        "probe_writable_dirs("
    )
    assert main_text.index("probe_writable_dirs(") < main_text.index(
        "from PySide6.QtCore import QUrl"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "raise_open_file_soft_limit" not in bootstrap_text
    assert "probe_writable_dirs" not in bootstrap_text


def test_memory_soft_limits_raised_within_hard_limit() -> None:
    """ADR-766：内存软上限在硬上限内抬到下限，硬上限过低暴露危险线。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.startup_resources import (
        memory_limit_problem,
        raise_memory_soft_limits,
    )

    mib = 1024 * 1024

    def run_case(limits: dict[int, tuple[int, int]], environ=None):
        calls: list = []

        def fake_get(which: int) -> tuple[int, int]:
            return limits[which]

        def fake_set(which: int, new_limits: tuple[int, int]) -> None:
            calls.append((which, new_limits))

        result = raise_memory_soft_limits(
            fake_get, fake_set, platform_name="linux", environ=environ or {}
        )
        return result, calls

    # 注入标识：0=RLIMIT_AS（下限 1 GiB/危险 576 MiB），
    # 1=RLIMIT_DATA（下限 512 MiB/危险 192 MiB）
    # 软低硬无穷：只抬到下限，不整段摘掉用户上限
    result, calls = run_case({0: (512 * mib, -1), 1: (128 * mib, -1)})
    assert calls == [(0, (1024 * mib, -1)), (1, (512 * mib, -1))]
    assert [s.effective for s in result] == [1024 * mib, 512 * mib]
    assert memory_limit_problem(result) is None
    # 硬上限封顶在危险线与下限之间：抬到硬上限，警告面（无 problem）
    result, calls = run_case({0: (512 * mib, 640 * mib), 1: (256 * mib, -1)})
    assert calls == [(0, (640 * mib, 640 * mib)), (1, (512 * mib, -1))]
    assert result[0].effective == 640 * mib < result[0].floor
    assert memory_limit_problem(result) is None
    # 硬上限低于危险线：生效值暴露，problem 明说两处与出路
    result, calls = run_case({0: (512 * mib, 512 * mib), 1: (128 * mib, 128 * mib)})
    assert calls == []
    problem = memory_limit_problem(result)
    assert problem is not None
    assert "RLIMIT_AS 上限 512 MiB" in problem
    assert "RLIMIT_DATA 上限 128 MiB" in problem
    assert "TYPETYPE_KEEP_MEMORY_LIMITS=1" in problem
    # 已达下限 / 无穷：不动、不报
    result, calls = run_case({0: (2048 * mib, -1), 1: (-1, -1)})
    assert result == () and calls == []
    # 逃生开关整段跳过；Windows 不动
    result, calls = run_case(
        {0: (512 * mib, -1), 1: (128 * mib, -1)},
        environ={"TYPETYPE_KEEP_MEMORY_LIMITS": "1"},
    )
    assert result == () and calls == []
    assert (
        raise_memory_soft_limits(
            lambda _w: (512 * mib, -1),
            lambda _w, _l: None,
            platform_name="win32",
            environ={},
        )
        == ()
    )

    def failing_get(_which: int) -> tuple[int, int]:
        raise OSError("no rlimit")

    assert (
        raise_memory_soft_limits(
            failing_get, lambda _w, _l: None, platform_name="linux", environ={}
        )
        == ()
    )


def test_memory_hard_limit_too_low_exits_before_seeding(tmp_path: Path) -> None:
    """ADR-766：硬上限过低播种前明说退出 1，软低硬高抬升后正常拉起。

    ADR-785：macOS preexec 里 setrlimit(RLIMIT_AS, 硬上限)
    直接抛错（CI 实测 SubprocessError），前提造不出，跳过。
    """
    import os
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win") or sys.platform == "darwin":
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_RUNTIME_DIR": str(home / "run"),
        "QT_QPA_PLATFORM": "offscreen",
    }
    (home / "run").mkdir()
    mib = 1024 * 1024

    def limited(which_name: str, soft: int, hard: int | None):
        def preexec() -> None:
            import resource

            resource.setrlimit(
                getattr(resource, which_name),
                (soft, soft if hard is None else hard),
            )

        return preexec

    # 硬上限 512 MiB（实证播满后 abort）：退出 1、零播种、无 traceback
    proc = subprocess.run(
        [sys.executable, "main.py"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        preexec_fn=limited("RLIMIT_AS", 512 * mib, None),
    )
    assert proc.returncode == 1
    assert "进程内存上限过低" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert [p for p in home.rglob("*") if p.is_file()] == []
    # --help 不因内存上限退出
    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        preexec_fn=limited("RLIMIT_AS", 256 * mib, None),
    )
    assert help_proc.returncode == 0
    assert "内存上限" not in help_proc.stdout + help_proc.stderr
    # 软 512 MiB 硬无穷：抬升后正常拉起并播种
    import resource as _resource

    proc2 = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        preexec_fn=limited("RLIMIT_AS", 512 * mib, _resource.RLIM_INFINITY),
    )
    try:
        # 全量套件负载下播种 fsync 慢，期限放宽（实测
        # 60 秒只落 36 文件）；进程死了立即停等
        deadline = time.monotonic() + 240
        seeded = 0
        settled = _full_and_settled()
        while time.monotonic() < deadline:
            seeded = _seeded_count(home)
            if settled(seeded) or proc2.poll() is not None:
                break
            time.sleep(0.2)
        assert proc2.poll() is None
        assert seeded >= _SEEDED_FULL
    finally:
        proc2.terminate()
        try:
            proc2.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc2.kill()
            proc2.wait(timeout=30)
    # 接线顺序：抬升在 worker 分发前、判定在 CLI 后单实例前
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("raise_memory_soft_limits()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    assert main_text.index("memory_limit_problem(") < main_text.index(
        "acquire_instance_lock("
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "raise_memory_soft_limits" not in bootstrap_text
    assert "memory_limit_problem" not in bootstrap_text


def test_qt_scale_factor_out_of_range_removed() -> None:
    """ADR-758：缩放越界剔除警告，合法/解析不了的值逐字不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    # 实证咬人形态：0/nan/0.01 空转抗 SIGTERM，100/150
    # 百分比手误画不出界面，inf/负数/1e9 同属越界
    for raw in ("0", "nan", "0.01", "100", "150", "inf", "-1", "1e9"):
        env = {"QT_SCALE_FACTOR": raw}
        warnings = sanitize_qt_env(env)
        assert env == {}, raw
        assert len(warnings) == 1 and "QT_SCALE_FACTOR" in warnings[0]
    # 合法区间内（含边界）与解析不了的值（Qt 自己忽略）不动
    for raw in ("0.1", "0.5", "1", "1.25", "2", "10", "abc", "1,5", ""):
        env = {"QT_SCALE_FACTOR": raw}
        assert sanitize_qt_env(env) == (), raw
        assert env == {"QT_SCALE_FACTOR": raw}
    # 无关变量不动
    env = {"QT_SCALE_FACTOR": "0", "OTHER": "x"}
    sanitize_qt_env(env)
    assert env == {"OTHER": "x"}


def test_qt_quick_backend_unknown_removed_and_escape_hatch() -> None:
    """ADR-758：未知渲染后端剔除警告，合法值与逃生开关不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    # Qt5 遗留 opengl 与拼错名字：播种后 abort 134
    for raw in ("opengl", "nosuchbackend"):
        env = {"QT_QUICK_BACKEND": raw}
        warnings = sanitize_qt_env(env)
        assert env == {}, raw
        assert len(warnings) == 1 and "QT_QUICK_BACKEND" in warnings[0]
    for raw in ("rhi", "software", "openvg", "d3d12", "Software", ""):
        env = {"QT_QUICK_BACKEND": raw}
        assert sanitize_qt_env(env) == (), raw
        assert env == {"QT_QUICK_BACKEND": raw}
    # 回显剥控制字符防终端注入
    env = {"QT_QUICK_BACKEND": "opengl\x1b[31m"}
    warnings = sanitize_qt_env(env)
    assert env == {}
    assert "\x1b" not in warnings[0]
    # 逃生开关：整段跳过，两处越界都原样保留
    env = {
        "TYPETYPE_KEEP_QT_ENV": "1",
        "QT_SCALE_FACTOR": "0",
        "QT_QUICK_BACKEND": "opengl",
    }
    assert sanitize_qt_env(env) == ()
    assert env["QT_SCALE_FACTOR"] == "0"
    assert env["QT_QUICK_BACKEND"] == "opengl"


def test_bad_qt_env_warns_launches_and_help_stays_clean(
    tmp_path: Path,
) -> None:
    """ADR-758：坏 Qt 环境变量警告后正常拉起可 TERM，--help 干净。"""
    import os
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
        "QT_SCALE_FACTOR": "0",
        "QT_QUICK_BACKEND": "opengl",
    }
    # --help 在预检之前判定：退出 0、无警告
    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert help_proc.returncode == 0
    assert "QT_SCALE_FACTOR" not in help_proc.stdout + help_proc.stderr

    # 正常启动：两处警告明说，进程拉起且 SIGTERM 能退
    # （修复前 QT_SCALE_FACTOR=0 空转、TERM 无效只能强杀）
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                if "QT_QUICK_BACKEND" in text and seeded >= _SEEDED_FULL:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            assert "QT_SCALE_FACTOR=0" in text
            assert "QT_QUICK_BACKEND=opengl" in text
            assert proc.poll() is None  # 警告后继续启动，不 abort
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
                raise AssertionError("SIGTERM 未能退出，空转回归") from None


def test_qt_env_preflight_wiring_order() -> None:
    """ADR-758：预检在单实例后 Qt 导入前，bootstrap 不改宿主环境。"""
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("acquire_instance_lock(") < main_text.index(
        "sanitize_qt_env()"
    )
    assert main_text.index("sanitize_qt_env()") < main_text.index(
        "from PySide6.QtCore import QUrl"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_qt_env" not in bootstrap_text


def test_qt_quick_controls_style_unknown_removed() -> None:
    """ADR-762：未知样式剔除警告，内置样式逐字不动（大小写敏感）。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    # 拼错与大小写不对：播种后 QML 加载崩、退出 1
    for raw in ("NoSuchStyleXYZ", "material", "FUSION", " Fusion"):
        env = {"QT_QUICK_CONTROLS_STYLE": raw}
        warnings = sanitize_qt_env(env)
        assert env == {}, raw
        assert len(warnings) == 1 and "QT_QUICK_CONTROLS_STYLE" in warnings[0]
    # 内置样式与空值（setup 视为未设）不动；异平台原生名在本平台崩，剔除
    for raw in ("Basic", "Fusion", "Imagine", "Material", "Universal", "Default", ""):
        env = {"QT_QUICK_CONTROLS_STYLE": raw}
        assert sanitize_qt_env(env) == (), raw
        assert env == {"QT_QUICK_CONTROLS_STYLE": raw}
    native = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform)
    for raw in ("Windows", "macOS"):
        env = {"QT_QUICK_CONTROLS_STYLE": raw}
        if raw == native:
            assert sanitize_qt_env(env) == ()
            assert env == {"QT_QUICK_CONTROLS_STYLE": raw}
        else:
            assert len(sanitize_qt_env(env)) == 1
            assert env == {}


def test_qt_font_dpi_out_of_range_removed() -> None:
    """ADR-762：字体 DPI 超 1000 剔除警告，合法/解析不了的不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    # 4000 OOM 强杀，6000/10000 QPainter 失效警告洪泛
    for raw in ("1001", "4000", "10000", "+10000"):
        env = {"QT_FONT_DPI": raw}
        warnings = sanitize_qt_env(env)
        assert env == {}, raw
        assert len(warnings) == 1 and "QT_FONT_DPI" in warnings[0]
    # 边界内与 Qt 自己忽略的形态（0/负数/非整数）不动
    for raw in ("1", "96", "400", "1000", "0", "-5", "abc", "96.5", "1_000", ""):
        env = {"QT_FONT_DPI": raw}
        assert sanitize_qt_env(env) == (), raw
        assert env == {"QT_FONT_DPI": raw}


def test_qt_screen_scale_factors_out_of_range_removed() -> None:
    """ADR-763：逐屏缩放任一条目 >10 整串剔除，Qt 忽略形态不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    # 100 QPainter 洪泛、20/50 抗 SIGTERM、1e9 播种拖不完；
    # 第二屏/具名条目的坏值单屏看不见、多屏即咬，一并收
    for raw in ("100", "20", "1e9", "100;1", "1;100", "HDMI-1=100", "abc;100"):
        env = {"QT_SCREEN_SCALE_FACTORS": raw}
        warnings = sanitize_qt_env(env)
        assert env == {}, raw
        assert len(warnings) == 1 and "QT_SCREEN_SCALE_FACTORS" in warnings[0]
    # 边界内与 Qt 自己忽略的形态（0/负数/极小/nan/inf/解析不了）不动
    for raw in (
        "1",
        "1.25",
        "2;1.5",
        "HDMI-1=2;DP-1=1",
        "10",
        "0",
        "0;0",
        "-1",
        "0.01",
        "nan",
        "inf",
        "abc",
        "1_0",
        "",
        ";",
    ):
        env = {"QT_SCREEN_SCALE_FACTORS": raw}
        assert sanitize_qt_env(env) == (), raw
        assert env == {"QT_SCREEN_SCALE_FACTORS": raw}


def test_bad_qt_screen_scale_warns_launches_and_escape_hatch(
    tmp_path: Path,
) -> None:
    """ADR-763：坏逐屏缩放警告后正常拉起可 TERM，逃生开关保留。"""
    import os
    import subprocess
    import sys
    import time

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    env_keep = {
        "TYPETYPE_KEEP_QT_ENV": "1",
        "QT_SCREEN_SCALE_FACTORS": "100",
    }
    assert sanitize_qt_env(env_keep) == ()
    assert env_keep["QT_SCREEN_SCALE_FACTORS"] == "100"

    if sys.platform.startswith("win"):
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
        "QT_SCREEN_SCALE_FACTORS": "100",
    }
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                if "QT_SCREEN_SCALE_FACTORS" in text and seeded >= _SEEDED_FULL:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            assert "QT_SCREEN_SCALE_FACTORS=100" in text
            assert "QPainter" not in text
            assert proc.poll() is None  # 警告后继续启动，不画不出界面
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
                raise AssertionError("SIGTERM 未能退出") from None


def test_bad_qt_style_and_dpi_warn_launch_and_escape_hatch(
    tmp_path: Path,
) -> None:
    """ADR-762：坏样式/DPI 警告后正常拉起可 TERM，逃生开关原样保留。"""
    import os
    import subprocess
    import sys
    import time

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    env_keep = {
        "TYPETYPE_KEEP_QT_ENV": "1",
        "QT_QUICK_CONTROLS_STYLE": "NoSuchStyleXYZ",
        "QT_FONT_DPI": "10000",
    }
    assert sanitize_qt_env(env_keep) == ()
    assert env_keep["QT_QUICK_CONTROLS_STYLE"] == "NoSuchStyleXYZ"
    assert env_keep["QT_FONT_DPI"] == "10000"

    if sys.platform.startswith("win"):
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
        "QT_QUICK_CONTROLS_STYLE": "NoSuchStyleXYZ",
        "QT_FONT_DPI": "10000",
    }
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                if "QT_FONT_DPI" in text and seeded >= _SEEDED_FULL:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            assert "QT_QUICK_CONTROLS_STYLE=NoSuchStyleXYZ" in text
            assert "QT_FONT_DPI=10000" in text
            assert "QPainter" not in text
            assert proc.poll() is None  # 警告后继续启动，不 QML 崩
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
                raise AssertionError("SIGTERM 未能退出") from None


def test_utf8_output_streams_switch_matrix() -> None:
    """ADR-760：ascii 流切 UTF-8、无 reconfigure/失败/None 降级。"""
    import io
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import ensure_utf8_output_streams

    raw = io.BytesIO()
    ascii_stream = io.TextIOWrapper(
        raw, encoding="ascii", errors="strict", newline="\n"
    )
    assert ensure_utf8_output_streams((("stdout", ascii_stream),)) == ("stdout",)
    ascii_stream.write("中文跟打\n")
    ascii_stream.flush()
    assert raw.getvalue().decode("utf-8") == "中文跟打\n"

    class _NoReconfigure:
        pass

    class _Failing:
        def reconfigure(self, **kwargs: object) -> None:
            raise ValueError("closed")

    assert (
        ensure_utf8_output_streams(
            (
                ("stdout", _NoReconfigure()),  # type: ignore[arg-type]
                ("stderr", _Failing()),  # type: ignore[arg-type]
                ("stdin", None),
            )
        )
        == ()
    )


def test_cli_output_utf8_under_legacy_stdio_encoding() -> None:
    """ADR-760：PYTHONIOENCODING=ascii/cp1252 下 --help 不再零输出。"""
    import os
    import subprocess
    import sys

    for encoding in ("ascii", "cp1252", "iso8859-1"):
        env = {**os.environ, "PYTHONIOENCODING": encoding}
        help_proc = subprocess.run(
            [sys.executable, "main.py", "--help"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert help_proc.returncode == 0, encoding
        assert "中文跟打练习" in help_proc.stdout.decode("utf-8"), encoding
        bogus_proc = subprocess.run(
            [sys.executable, "main.py", "--bogus"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert bogus_proc.returncode == 2, encoding
        err_text = bogus_proc.stderr.decode("utf-8")
        assert "错误: 未知选项" in err_text, encoding
        assert "\\u9519" not in err_text, encoding


def test_display_error_utf8_under_ascii_stdio(tmp_path: Path) -> None:
    """ADR-760：显示判定错误说明同走 UTF-8，不变转义串。"""
    import os
    import subprocess
    import sys

    if sys.platform.startswith("win") or sys.platform == "darwin":
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "PYTHONIOENCODING": "ascii",
        "QT_QPA_PLATFORM": "xcb",
        "DISPLAY": "",
    }
    env.pop("WAYLAND_DISPLAY", None)
    proc = subprocess.run(
        [sys.executable, "main.py"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        timeout=60,
    )
    assert proc.returncode == 1
    err_text = proc.stderr.decode("utf-8")
    assert "错误:" in err_text
    assert "\\u9519" not in err_text
    assert [p for p in home.rglob("*") if p.is_file()] == []


def test_utf8_output_wiring_single_point() -> None:
    """ADR-760：main 最前接线、font_setup 委托单点、bootstrap 不改宿主。"""
    inherited_text = (ROOT / "src/backend/utils/inherited_state.py").read_text(
        encoding="utf-8"
    )
    body = inherited_text[inherited_text.index("def ensure_inherited") :]
    assert body.index("ensure_standard_streams()") < body.index(
        "ensure_utf8_output_streams()"
    )
    assert body.index("ensure_utf8_output_streams()") < body.index("normalize_umask()")
    font_text = (ROOT / "src/backend/config/font_setup.py").read_text(encoding="utf-8")
    assert "ensure_utf8_output_streams()" in font_text
    assert "reconfigure(" not in font_text
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "ensure_utf8_output_streams" not in bootstrap_text


# ── ADR-764：Qt 窗口几何预检（巨值 -qwindowgeometry）──


def test_oversized_qwindowgeometry_removed() -> None:
    """ADR-764：巨值窗口几何整对剔除，合法/Qt 忽略形态不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.cli_args import sanitize_qt_args

    # 100000² QPainter 洪泛、20000² 与 1000000x10 抗
    # SIGTERM、16384² 退出拖慢；双横线形同样咬人
    for args in (
        ["-qwindowgeometry", "100000x100000+0+0"],
        ["--qwindowgeometry", "100000x100000+0+0"],
        ["-qwindowgeometry", "20000x20000"],
        ["-qwindowgeometry", "16384x16384+0+0"],
        ["-qwindowgeometry", "1000000x10+0+0"],
        ["-qwindowgeometry", "10x1000000-0-0"],
        ["-qwindowgeometry", "32769x100+0+0"],
    ):
        cleaned, warnings = sanitize_qt_args(args, {})
        assert cleaned == (), args
        assert len(warnings) == 1 and "qwindowgeometry" in warnings[0]
    # 合法几何与其他参数逐字不动、顺序不变；多次出现
    # 只剔超限的一对，合法的自然生效
    for args in (
        ["-qwindowgeometry", "1920x1080+0+0"],
        ["-qwindowgeometry", "15360x8640+0+0"],
        ["-qwindowgeometry", "16384x8192+0+0"],
        ["-qwindowgeometry", "32768x4096+0+0"],
        ["-qwindowgeometry", "30000x1000+0+0"],
        ["-qwindowgeometry", "800x600-100-100"],
        ["-platform", "offscreen"],
        ["-qwindowtitle", "-qwindowgeometry", "-platform", "offscreen"],
        [],
    ):
        cleaned, warnings = sanitize_qt_args(list(args), {})
        assert cleaned == tuple(args), args
        assert warnings == (), args
    cleaned, warnings = sanitize_qt_args(
        [
            "-qwindowgeometry",
            "800x600+0+0",
            "-qwindowgeometry",
            "100000x100000+0+0",
        ],
        {},
    )
    assert cleaned == ("-qwindowgeometry", "800x600+0+0")
    assert len(warnings) == 1
    # Qt 自己忽略的形态不判定：= 形、大写 X、负尺寸、
    # 只有偏移、解析不了
    for args in (
        ["-qwindowgeometry=100000x100000+0+0"],
        ["-qwindowgeometry", "100000X100000+0+0"],
        ["-qwindowgeometry", "-100x-100+0+0"],
        ["-qwindowgeometry", "+100000+100000"],
        ["-qwindowgeometry", "bogus"],
        ["-qwindowgeometry", "0x0+0+0"],
    ):
        cleaned, warnings = sanitize_qt_args(list(args), {})
        assert cleaned == tuple(args), args
        assert warnings == (), args
    # 逃生开关整段跳过
    cleaned, warnings = sanitize_qt_args(
        ["-qwindowgeometry", "100000x100000+0+0"],
        {"TYPETYPE_KEEP_QT_ARGS": "1"},
    )
    assert cleaned == ("-qwindowgeometry", "100000x100000+0+0")
    assert warnings == ()
    # main 接线在 CLI 判定后、Qt 导入前；bootstrap 不改宿主
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("evaluate_cli_args(sys.argv[1:]") < main_text.index(
        "sanitize_qt_args(sys.argv[1:])"
    )
    assert main_text.index("sanitize_qt_args(sys.argv[1:])") < main_text.index(
        "from PySide6.QtWidgets import QApplication"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_qt_args" not in bootstrap_text


def test_bad_qwindowgeometry_warns_launches_and_term_clean(
    tmp_path: Path,
) -> None:
    """ADR-764：巨值几何警告后正常拉起可 TERM，无 QPainter 洪泛。"""
    import os
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
    }
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [
                sys.executable,
                "main.py",
                "-qwindowgeometry",
                "100000x100000+0+0",
            ],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                if "qwindowgeometry" in text and seeded >= _SEEDED_FULL:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            assert "qwindowgeometry 100000x100000+0+0" in text
            assert "QPainter" not in text
            assert proc.poll() is None  # 警告后继续启动，不画不出界面
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
                raise AssertionError("SIGTERM 未能退出") from None


def test_qt_fatal_warnings_criticals_removed() -> None:
    """ADR-765：致命形态剔除，空串/0/>=2 等不致命形态不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    # 实测致命：1、负数、解析不了（含 false/bogus/空白串/
    # 下划线/溢出 int32）——第一条警告/critical 即 abort
    for name in ("QT_FATAL_WARNINGS", "QT_FATAL_CRITICALS"):
        for raw in (
            "1",
            "-1",
            "-100",
            "false",
            "bogus",
            " ",
            "1_0",
            "0.0",
            "2147483648",
            "999999999999999999",
        ):
            env = {name: raw}
            warnings = sanitize_qt_env(env)
            assert env == {}, (name, raw)
            assert len(warnings) == 1 and name in warnings[0]
        # 实测不致命：空串、0、>=2 的 int32 整数逐字不动
        for raw in ("", "0", "00", "+0", " 0 ", "2", "10", "2147483647"):
            env = {name: raw}
            assert sanitize_qt_env(env) == (), (name, raw)
            assert env == {name: raw}


def test_bad_qt_fatal_warnings_warn_launch_and_escape_hatch(
    tmp_path: Path,
) -> None:
    """ADR-765：致命开关警告后正常拉起可 TERM，逃生开关保留。"""
    import os
    import subprocess
    import sys
    import time

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    env_keep = {
        "TYPETYPE_KEEP_QT_ENV": "1",
        "QT_FATAL_WARNINGS": "1",
        "QT_FATAL_CRITICALS": "false",
    }
    assert sanitize_qt_env(env_keep) == ()
    assert env_keep["QT_FATAL_WARNINGS"] == "1"
    assert env_keep["QT_FATAL_CRITICALS"] == "false"

    if sys.platform.startswith("win"):
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
        "QT_FATAL_WARNINGS": "1",
        "QT_FATAL_CRITICALS": "false",
    }
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        # 未知 -style 本是 Qt 警告后忽略的良性提示；修复前
        # QT_FATAL_WARNINGS=1 让它在播种中途 abort（-6）
        proc = subprocess.Popen(
            [sys.executable, "main.py", "-style", "nonexistent-xyz"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                if "QT_FATAL_WARNINGS" in text and seeded >= _SEEDED_FULL:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            assert "QT_FATAL_WARNINGS=1" in text
            assert "QT_FATAL_CRITICALS=false" in text
            assert proc.poll() is None  # 警告后继续启动，不 abort
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
                raise AssertionError("SIGTERM 未能退出") from None


def test_pythonpath_shadow_entries_removed(tmp_path: Path) -> None:
    """ADR-767：含影子模块的 PYTHONPATH 条目整条剔除，合法条目不动。"""
    import os
    import sys
    import zipfile

    sys.path.insert(0, str(ROOT))
    from pythonpath_preflight import sanitize_pythonpath

    shadow = tmp_path / "shadow"
    shadow.mkdir()
    (shadow / "json.py").write_text("x = 1\n", encoding="utf-8")
    (shadow / "src.py").write_text("x = 1\n", encoding="utf-8")
    (shadow / "PySide6").mkdir()
    (shadow / "PySide6" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "mytool.py").write_text("x = 1\n", encoding="utf-8")
    (clean / "typing").mkdir()  # 命名空间目录输给标准库普通包，不咬
    (clean / "typing" / "other.py").write_text("x = 1\n", encoding="utf-8")
    env = {"PYTHONPATH": os.pathsep.join([str(shadow), str(clean)])}
    path = [str(ROOT), str(shadow), str(clean), "/usr/lib/python3.12"]
    warnings = sanitize_pythonpath(env, path)
    assert len(warnings) == 1
    assert "json" in warnings[0] and "PySide6" in warnings[0]
    assert "src" in warnings[0]
    assert env == {"PYTHONPATH": str(clean)}
    assert path == [str(ROOT), str(clean), "/usr/lib/python3.12"]

    # 无影子条目逐字不动；不存在的条目 Python 自己忽略
    env = {"PYTHONPATH": os.pathsep.join([str(clean), str(tmp_path / "nope")])}
    path = [str(ROOT), str(clean)]
    assert sanitize_pythonpath(env, path) == ()
    assert env["PYTHONPATH"].startswith(str(clean))
    assert path == [str(ROOT), str(clean)]

    # 仓根自身条目（PYTHONPATH=.）与 site-packages 豁免
    env = {"PYTHONPATH": str(ROOT)}
    assert sanitize_pythonpath(env, [str(ROOT), str(ROOT)]) == ()
    site_pkgs = tmp_path / "site-packages"
    site_pkgs.mkdir()
    (site_pkgs / "PySide6").mkdir()
    (site_pkgs / "PySide6" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    env = {"PYTHONPATH": str(site_pkgs)}
    assert sanitize_pythonpath(env, [str(ROOT), str(site_pkgs)]) == ()
    assert env == {"PYTHONPATH": str(site_pkgs)}

    # zip 条目内的影子同样剔除；命名空间形不剔
    archive = tmp_path / "shadow.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("json.py", "x = 1\n")
        zf.writestr("ns/other.py", "x = 1\n")
    env = {"PYTHONPATH": str(archive)}
    path = [str(ROOT), str(archive)]
    warnings = sanitize_pythonpath(env, path)
    assert len(warnings) == 1 and "json" in warnings[0]
    assert env == {} and path == [str(ROOT)]

    # 大小写：Linux 上 JSON.py 不咬，Windows/macOS 咬
    upper = tmp_path / "upper"
    upper.mkdir()
    (upper / "JSON.py").write_text("x = 1\n", encoding="utf-8")
    env = {"PYTHONPATH": str(upper)}
    assert sanitize_pythonpath(env, [str(ROOT)], platform_name="linux") == ()
    warnings = sanitize_pythonpath(env, [str(ROOT)], platform_name="win32")
    assert len(warnings) == 1 and "json" in warnings[0]

    # 逃生开关整段跳过
    env = {"PYTHONPATH": str(shadow), "TYPETYPE_KEEP_PYTHONPATH": "1"}
    path = [str(ROOT), str(shadow)]
    assert sanitize_pythonpath(env, path) == ()
    assert env["PYTHONPATH"] == str(shadow) and str(shadow) in path

    # 影子已被导入：带防环标记自动重启，重启环境已清洗
    class _FakeModule:
        __file__ = str(shadow / "json.py")

    exec_calls: list = []
    env = {"PYTHONPATH": str(shadow)}
    warnings = sanitize_pythonpath(
        env,
        [str(ROOT), str(shadow)],
        argv=["main.py"],
        exec_fn=lambda *args: exec_calls.append(args),
        modules={"json": _FakeModule()},
    )
    assert len(exec_calls) == 1
    _exe, command, exec_env = exec_calls[0]
    assert command[1:] == ["main.py"]
    assert "PYTHONPATH" not in exec_env
    assert exec_env["TYPETYPE_PYTHONPATH_REEXEC"] == "1"
    assert any("自动重启" in w for w in warnings)
    # 已重启过仍在：不再重启，明说降级
    exec_calls.clear()
    env = {"PYTHONPATH": str(shadow), "TYPETYPE_PYTHONPATH_REEXEC": "1"}
    warnings = sanitize_pythonpath(
        env,
        [str(ROOT), str(shadow)],
        argv=["main.py"],
        exec_fn=lambda *args: exec_calls.append(args),
        modules={"json": _FakeModule()},
    )
    assert exec_calls == []
    assert any("重启过仍在" in w for w in warnings)

    # 重启失败明说降级，不抛
    def _failing_exec(*_args: object) -> None:
        raise OSError("no exec")

    env = {"PYTHONPATH": str(shadow)}
    warnings = sanitize_pythonpath(
        env,
        [str(ROOT), str(shadow)],
        argv=["main.py"],
        exec_fn=_failing_exec,
        modules={"json": _FakeModule()},
    )
    assert any("自动重启失败" in w for w in warnings)


def test_pythonpath_shadow_warn_launch_and_escape_hatch(
    tmp_path: Path,
) -> None:
    """ADR-767：影子条目警告后正常拉起；逃生开关保留原样裸崩。"""
    import os
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    shadow = tmp_path / "shadow"
    shadow.mkdir()
    (shadow / "dataclasses.py").write_text("x = 1\n", encoding="utf-8")
    (shadow / "json.py").write_text("x = 1\n", encoding="utf-8")
    (shadow / "src").mkdir()
    (shadow / "src" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
        "PYTHONPATH": str(shadow),
    }
    # --help：警告后照常输出帮助、退出 0
    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert help_proc.returncode == 0
    assert "PYTHONPATH" in help_proc.stderr
    assert "dataclasses" in help_proc.stderr
    # 逃生开关：影子原样保留，dataclasses 影子裸崩退出 1
    keep_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env={**env, "TYPETYPE_KEEP_PYTHONPATH": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert keep_proc.returncode == 1
    assert "dataclasses" in keep_proc.stderr
    # 正常启动：警告后播种拉起、SIGTERM 干净退出
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                if "PYTHONPATH" in text and seeded >= _SEEDED_FULL:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            assert "PYTHONPATH" in text and "json" in text
            assert proc.poll() is None  # 警告后继续启动，不裸崩
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
                raise AssertionError("SIGTERM 未能退出") from None
    # 接线顺序：预检在 dataclasses 与一切判定之前，
    # bootstrap 程序化调用不改宿主路径
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_pythonpath()") < main_text.index(
        "from dataclasses import dataclass"
    )
    assert main_text.index("sanitize_pythonpath()") < main_text.index(
        "ensure_inherited_process_state()"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_pythonpath" not in bootstrap_text


def test_python_inspect_reexec_matrix() -> None:
    """ADR-768：交互模式开启时剔除 PYTHONINSPECT 自动重启，余者不动。"""
    from src.backend.utils.python_inspect_preflight import (
        sanitize_python_inspect,
    )

    # 未开启：零警告、环境逐字不动
    env = {"PYTHONINSPECT": "0"}
    assert sanitize_python_inspect(env, inspect_flag=False) == ()
    assert env == {"PYTHONINSPECT": "0"}

    # 逃生开关：整段跳过，环境逐字不动
    env = {"PYTHONINSPECT": "1", "TYPETYPE_KEEP_PYTHON_INSPECT": "1"}
    assert sanitize_python_inspect(env, inspect_flag=True) == ()
    assert env["PYTHONINSPECT"] == "1"

    # 开启：剔除变量、带防环标记重启，命令不带 -i
    exec_calls: list = []
    env = {"PYTHONINSPECT": "false", "OTHER": "x"}
    warnings = sanitize_python_inspect(
        env,
        inspect_flag=True,
        argv=["main.py", "--help"],
        executable="/usr/bin/python3",
        exec_fn=lambda *args: exec_calls.append(args),
    )
    assert len(exec_calls) == 1
    exe, command, exec_env = exec_calls[0]
    assert exe == "/usr/bin/python3"
    assert command == ["/usr/bin/python3", "main.py", "--help"]
    assert "PYTHONINSPECT" not in exec_env
    assert exec_env["TYPETYPE_PYTHON_INSPECT_REEXEC"] == "1"
    assert exec_env["OTHER"] == "x"
    assert "PYTHONINSPECT" not in env  # 子进程不再继承
    assert any("自动重启" in w for w in warnings)

    # 打包形态：argv[0] 即二进制，不重复拼解释器
    exec_calls.clear()
    sanitize_python_inspect(
        {"PYTHONINSPECT": "1"},
        inspect_flag=True,
        argv=["/opt/typetype/typetype", "--help"],
        executable="/opt/typetype/typetype",
        exec_fn=lambda *args: exec_calls.append(args),
    )
    assert exec_calls[0][1] == ["/opt/typetype/typetype", "--help"]

    # 已重启过仍在：不再重启，明说降级且仍剔除变量
    exec_calls.clear()
    env = {"PYTHONINSPECT": "1", "TYPETYPE_PYTHON_INSPECT_REEXEC": "1"}
    warnings = sanitize_python_inspect(
        env,
        inspect_flag=True,
        argv=["main.py"],
        exec_fn=lambda *args: exec_calls.append(args),
    )
    assert exec_calls == []
    assert "PYTHONINSPECT" not in env
    assert any("重启过仍在" in w for w in warnings)

    # 启动形态无法重构：明说降级，不抛
    for argv in (["-c"], ["-m"], ["-"], []):
        env = {"PYTHONINSPECT": "1"}
        warnings = sanitize_python_inspect(
            env, inspect_flag=True, argv=argv, executable="/usr/bin/python3"
        )
        assert any("无法自动重启" in w for w in warnings)
        assert "PYTHONINSPECT" not in env

    # 重启失败明说降级，不抛
    def _failing_exec(*_args: object) -> None:
        raise OSError("no exec")

    warnings = sanitize_python_inspect(
        {"PYTHONINSPECT": "1"},
        inspect_flag=True,
        argv=["main.py"],
        executable="/usr/bin/python3",
        exec_fn=_failing_exec,
    )
    assert any("自动重启失败" in w for w in warnings)


def test_python_inspect_warn_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-768：PYTHONINSPECT 下 --help 警告后退出 0；逃生开关保留原样。"""
    import os
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
        "PYTHONINSPECT": "1",
    }
    # --help：警告后照常输出帮助、退出 0、无 traceback
    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert help_proc.returncode == 0
    assert "PYTHONINSPECT" in help_proc.stderr
    assert "Traceback" not in help_proc.stderr
    assert "用法" in help_proc.stdout
    # 未知开关退出码恢复 2；worker 分发退出码恢复 2
    bad_proc = subprocess.run(
        [sys.executable, "main.py", "--bogus-xyz"],
        cwd=ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert bad_proc.returncode == 2
    worker_proc = subprocess.run(
        [sys.executable, "main.py", "--typetype-worker=bogus"],
        cwd=ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert worker_proc.returncode == 2
    # -i 开关同款收掉
    dash_i_proc = subprocess.run(
        [sys.executable, "-i", "main.py", "--version"],
        cwd=ROOT,
        env={**env, "PYTHONINSPECT": "0"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert dash_i_proc.returncode == 0
    assert "Traceback" not in dash_i_proc.stderr
    # 逃生开关：原样保留，--help 仍 traceback 退出 1
    keep_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env={**env, "TYPETYPE_KEEP_PYTHON_INSPECT": "1"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert keep_proc.returncode == 1
    assert "SystemExit" in keep_proc.stderr
    # 正常启动：警告后播种拉起、SIGTERM 干净退出
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            text = ""
            while time.monotonic() < deadline:
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                if "PYTHONINSPECT" in text and seeded >= _SEEDED_FULL:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            assert "PYTHONINSPECT" in text
            assert proc.poll() is None  # 警告后继续启动，不挂 REPL
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
                raise AssertionError("SIGTERM 未能退出") from None
    # 接线顺序：预检在 worker 分发与 CLI 判定之前，
    # bootstrap 程序化调用不改宿主进程
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_python_inspect()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    assert main_text.index("sanitize_python_inspect()") < main_text.index(
        "evaluate_cli_args"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_python_inspect" not in bootstrap_text


def test_file_size_soft_limit_raised_within_hard_limit() -> None:
    """ADR-769：单文件大小软上限在硬上限内抬到 64 MiB，余者不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.startup_resources import raise_file_size_soft_limit

    mib = 1024 * 1024

    def run_case(limits: tuple[int, int], environ=None):
        calls: list = []

        def fake_set(which: int, new_limits: tuple[int, int]) -> None:
            calls.append((which, new_limits))

        result = raise_file_size_soft_limit(
            lambda _w: limits, fake_set, platform_name="linux", environ=environ or {}
        )
        return result, calls

    # 软低硬无穷：只抬到下限，不整段摘掉用户上限
    result, calls = run_case((1024, -1))
    assert result == (1024, 64 * mib)
    assert calls == [(1, (64 * mib, -1))]
    # 硬上限封顶在下限之下：抬到硬上限，生效值暴露给警告面
    result, calls = run_case((1024, 8 * mib))
    assert result == (1024, 8 * mib)
    assert calls == [(1, (8 * mib, 8 * mib))]
    # 硬上限即软上限且过低：不动、生效值原样暴露
    result, calls = run_case((0, 0))
    assert result == (0, 0) and calls == []
    # 已达下限 / 无穷：不动、不报
    assert run_case((64 * mib, -1)) == (None, [])
    assert run_case((-1, -1)) == (None, [])
    # 逃生开关整段跳过；Windows 不动
    assert run_case((1024, -1), environ={"TYPETYPE_KEEP_FILE_SIZE_LIMIT": "1"}) == (
        None,
        [],
    )
    assert (
        raise_file_size_soft_limit(
            lambda _w: (1024, -1),
            lambda _w, _l: None,
            platform_name="win32",
            environ={},
        )
        is None
    )

    def failing_get(_which: int) -> tuple[int, int]:
        raise OSError("no rlimit")

    assert (
        raise_file_size_soft_limit(
            failing_get, lambda _w, _l: None, platform_name="linux", environ={}
        )
        is None
    )

    def failing_set(_which: int, _limits: tuple[int, int]) -> None:
        raise OSError("cannot raise")

    assert raise_file_size_soft_limit(
        lambda _w: (1024, -1), failing_set, platform_name="linux", environ={}
    ) == (1024, 1024)


def test_file_size_limit_warn_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-769：软低硬高抬升后播满拉起；硬低警告降级；逃生开关原样。"""
    import os
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    import resource

    def launch(name: str, soft: int, hard: int, extra_env=None):
        home = tmp_path / name
        home.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
            **(extra_env or {}),
        }

        def preexec() -> None:
            resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))

        err_file = tmp_path / f"{name}-stderr.txt"
        with err_file.open("w", encoding="utf-8") as err_handle:
            proc = subprocess.Popen(
                [sys.executable, "main.py"],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_handle,
                preexec_fn=preexec,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                last_change = time.monotonic()
                while time.monotonic() < deadline:
                    current = _seeded_count(home)
                    if current != seeded:
                        seeded = current
                        last_change = time.monotonic()
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    # 硬上限过低/逃生开关时播种落不满且停滞，
                    # 不必等满期限（警告在播种前已落盘）
                    if seeded >= 5 and time.monotonic() - last_change > 8:
                        break
                    time.sleep(0.2)
                # 硬上限过低时播种落不满，等警告落盘后收尾
                settle_deadline = time.monotonic() + 10
                while time.monotonic() < settle_deadline:
                    text = err_file.read_text(encoding="utf-8", errors="replace")
                    if "单文件大小上限过低" in text or seeded >= _SEEDED_FULL:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                return proc, seeded, text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)
                        raise AssertionError("SIGTERM 未能退出") from None

    infinity = resource.RLIM_INFINITY
    # 软上限 1 KiB、硬无穷：抬升后播满拉起、无警告
    proc, seeded, text = launch("soft-low", 1024, infinity)
    assert seeded >= _SEEDED_FULL
    assert "单文件大小上限过低" not in text
    # 硬上限 1 KiB：警告明说后降级继续运行（不退出）
    proc, seeded, text = launch("hard-low", 1024, 1024)
    assert "单文件大小上限过低" in text
    assert "TYPETYPE_KEEP_FILE_SIZE_LIMIT=1" in text
    assert seeded < _SEEDED_FULL
    # 逃生开关：不抬升不警告，播种落不满（原样保留）
    proc, seeded, text = launch(
        "keep", 1024, infinity, {"TYPETYPE_KEEP_FILE_SIZE_LIMIT": "1"}
    )
    assert "单文件大小上限过低" not in text
    assert seeded < _SEEDED_FULL
    # --help 不受影响：软上限 1 KiB 下照常输出帮助退出 0、无警告
    home = tmp_path / "help-home"
    home.mkdir()
    help_proc = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=ROOT,
        env={
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
        },
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (1024, infinity)),
    )
    assert help_proc.returncode == 0
    assert "用法" in help_proc.stdout
    assert "单文件大小上限过低" not in help_proc.stderr
    # 接线顺序：抬升在 worker 分发之前，bootstrap 不改宿主上限
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("raise_file_size_soft_limit()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "raise_file_size_soft_limit" not in bootstrap_text


def test_stack_soft_limit_raised_within_hard_limit() -> None:
    """ADR-770：栈软上限在硬上限内抬到 8 MiB，危险线判定明说。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.startup_resources import (
        raise_stack_soft_limit,
        stack_limit_problem,
        stack_limit_warning,
    )

    mib = 1024 * 1024
    kib = 1024

    def run_case(limits: tuple[int, int], environ=None):
        calls: list = []

        def fake_set(which: int, new_limits: tuple[int, int]) -> None:
            calls.append((which, new_limits))

        result = raise_stack_soft_limit(
            lambda _w: limits, fake_set, platform_name="linux", environ=environ or {}
        )
        return result, calls

    # 软低硬无穷：只抬到下限，不整段摘掉用户上限
    result, calls = run_case((128 * kib, -1))
    assert result == (128 * kib, 8 * mib)
    assert calls == [(3, (8 * mib, -1))]
    # 硬上限封顶在下限之下：抬到硬上限，生效值暴露给警告面
    result, calls = run_case((128 * kib, 512 * kib))
    assert result == (128 * kib, 512 * kib)
    assert calls == [(3, (512 * kib, 512 * kib))]
    # 硬上限即软上限且低于危险线：不动、生效值原样暴露
    result, calls = run_case((128 * kib, 128 * kib))
    assert result == (128 * kib, 128 * kib) and calls == []
    # 已达下限 / 无穷：不动、不报
    assert run_case((8 * mib, -1)) == (None, [])
    assert run_case((-1, -1)) == (None, [])
    # 逃生开关整段跳过；Windows 不动
    assert run_case((128 * kib, -1), environ={"TYPETYPE_KEEP_STACK_LIMIT": "1"}) == (
        None,
        [],
    )
    assert (
        raise_stack_soft_limit(
            lambda _w: (128 * kib, -1),
            lambda _w, _l: None,
            platform_name="win32",
            environ={},
        )
        is None
    )

    def failing_get(_which: int) -> tuple[int, int]:
        raise OSError("no rlimit")

    assert (
        raise_stack_soft_limit(
            failing_get, lambda _w, _l: None, platform_name="linux", environ={}
        )
        is None
    )

    def failing_set(_which: int, _limits: tuple[int, int]) -> None:
        raise OSError("cannot raise")

    assert raise_stack_soft_limit(
        lambda _w: (128 * kib, -1), failing_set, platform_name="linux", environ={}
    ) == (128 * kib, 128 * kib)
    # 危险线判定：低于 256 KiB 明说退出文本，余者放行
    problem = stack_limit_problem((128 * kib, 128 * kib))
    assert problem is not None and "栈上限过低" in problem
    assert "TYPETYPE_KEEP_STACK_LIMIT=1" in problem
    assert stack_limit_problem((128 * kib, 256 * kib)) is None
    assert stack_limit_problem(None) is None
    # 警告线 4 MiB：macOS 默认 8176 KiB 不假警告，
    # 512 KiB 警告，危险线下只退出不重复警告（ADR-788）
    assert stack_limit_warning((8176 * kib, 8176 * kib)) is None
    warning = stack_limit_warning((512 * kib, 512 * kib))
    assert warning is not None and "栈上限过低" in warning
    assert "TYPETYPE_KEEP_STACK_LIMIT=1" in warning
    assert stack_limit_warning((128 * kib, 128 * kib)) is None
    assert stack_limit_warning(None) is None


def test_stack_limit_exit_warn_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-770：软低硬高抬升播满；硬低于危险线明说退出；逃生开关原样。

    ADR-785：macOS preexec 里 setrlimit(RLIMIT_STACK, …)
    直接抛错（CI 实测 SubprocessError），前提造不出，跳过。
    """
    import os
    import shutil
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win") or sys.platform == "darwin":
        return
    import resource

    def launch(name: str, soft: int, hard: int, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
            **(extra_env or {}),
        }

        def preexec() -> None:
            resource.setrlimit(resource.RLIMIT_STACK, (soft, hard))

        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, "main.py", *argv],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
                preexec_fn=preexec,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                last_change = time.monotonic()
                while time.monotonic() < deadline:
                    current = _seeded_count(home)
                    if current != seeded:
                        seeded = current
                        last_change = time.monotonic()
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    # 逃生开关时播种落不满且停滞，不必等满期限
                    if seeded >= 5 and time.monotonic() - last_change > 8:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                # 每例播种含约 25 MiB 字体，五例累积会顶满
                # 小 tmpfs 的 /tmp 殃及后续测试；计数与输出
                # 已捕获，立即删 HOME 降峰值占用
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)
                        raise AssertionError("SIGTERM 未能退出") from None

    kib = 1024
    infinity = resource.RLIM_INFINITY
    # 软上限 128 KiB、硬无穷：抬升后播满拉起、无警告
    proc, seeded, text, _out = launch("soft-low", 128 * kib, infinity)
    assert seeded >= _SEEDED_FULL
    assert "栈上限过低" not in text
    # 硬上限 128 KiB 低于危险线：明说退出 1、零播种
    proc, seeded, text, _out = launch("hard-danger", 128 * kib, 128 * kib)
    assert proc.returncode == 1
    assert seeded == 0
    assert "栈上限过低" in text
    assert "TYPETYPE_KEEP_STACK_LIMIT=1" in text
    # 硬上限 512 KiB 过危险线未达下限：警告后继续运行播满
    proc, seeded, text, _out = launch("hard-warn", 512 * kib, 512 * kib)
    assert seeded >= _SEEDED_FULL
    assert "栈上限过低" in text
    # 逃生开关：不抬升不退出不警告（原样保留；播种本体
    # 能落满，退化在 QML 层 RangeError 洪泛，ADR-785
    # 计数口径下不再以播种数判退化）
    proc, seeded, text, _out = launch(
        "keep", 128 * kib, 128 * kib, {"TYPETYPE_KEEP_STACK_LIMIT": "1"}
    )
    assert "栈上限过低" not in text
    assert "RangeError" in text
    # --help 不受影响：硬上限 128 KiB 下照常输出帮助退出 0
    proc, seeded, text, out_text = launch(
        "help", 128 * kib, 128 * kib, argv=("--help",)
    )
    assert proc.returncode == 0
    assert "用法" in out_text
    assert "栈上限过低" not in text
    # 接线顺序：抬升在 worker 分发之前，bootstrap 不改宿主上限
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("raise_stack_soft_limit()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "raise_stack_soft_limit" not in bootstrap_text


def test_safe_path_help_variants() -> None:
    """ADR-771：PYTHONSAFEPATH/-P/-I 下 --help 不再裸 traceback。"""
    import os
    import subprocess
    import sys

    if sys.version_info < (3, 11):
        return
    cases = [
        ([sys.executable, "main.py", "--help"], {"PYTHONSAFEPATH": "1"}),
        ([sys.executable, "-P", "main.py", "--help"], {}),
        ([sys.executable, "-I", "main.py", "--help"], {}),
        ([sys.executable, "main.py", "--help"], {}),
    ]
    for argv, extra in cases:
        env = {k: v for k, v in os.environ.items() if k != "PYTHONSAFEPATH"}
        result = subprocess.run(
            argv,
            cwd=ROOT,
            env={**env, **extra},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, (argv, result.stderr)
        assert "用法" in result.stdout
        assert "ModuleNotFoundError" not in result.stderr


def test_safe_path_full_launch_seeds(tmp_path: Path) -> None:
    """ADR-771：安全路径下完整启动播满；补位在一切自有导入之前。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    home = tmp_path / "home"
    home.mkdir()
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(home / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
        "PYTHONSAFEPATH": "1",
    }
    err_file = tmp_path / "stderr.txt"
    with err_file.open("w", encoding="utf-8") as err_handle:
        proc = subprocess.Popen(
            [sys.executable, "main.py"],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=err_handle,
        )
        try:
            deadline = time.monotonic() + 60
            seeded = 0
            settled = _full_and_settled()
            while time.monotonic() < deadline:
                seeded = _seeded_count(home)
                if settled(seeded) and proc.poll() is None:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
            text = err_file.read_text(encoding="utf-8", errors="replace")
            assert seeded >= _SEEDED_FULL, text
            assert proc.poll() is None
            assert "ModuleNotFoundError" not in text
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=30)
                    raise AssertionError("SIGTERM 未能退出") from None
            shutil.rmtree(home, ignore_errors=True)
    # 接线顺序：脚本目录补位在 pythonpath 预检导入之前，
    # bootstrap 程序化调用不改宿主路径
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("_script_dir") < main_text.index(
        "from pythonpath_preflight import"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "_script_dir" not in bootstrap_text


def test_process_soft_limit_raised_within_hard_limit() -> None:
    """ADR-772：进程数软上限相对化抬升，危险判定走线程实探。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.startup_resources import (
        ProcessLimitStatus,
        process_limit_problem,
        process_limit_warning,
        raise_process_soft_limit,
    )

    def run_case(limits, current=28, environ=None):
        calls: list = []

        def fake_set(which: int, new_limits: tuple[int, int]) -> None:
            calls.append((which, new_limits))

        result = raise_process_soft_limit(
            lambda _w: limits,
            fake_set,
            platform_name="linux",
            environ=environ or {},
            count_fn=lambda: current,
        )
        return result, calls

    # 软低硬无穷：只抬到相对化目标 max(4096, 28+512)
    result, calls = run_case((32, -1))
    assert result == ProcessLimitStatus(32, 4096, 28, 4096)
    assert calls == [(6, (4096, -1))]
    # 当前任务数高：目标随基线走，不被绝对下限封顶
    result, calls = run_case((1024, -1), current=5000)
    assert result == ProcessLimitStatus(1024, 5512, 5000, 5512)
    assert calls == [(6, (5512, -1))]
    # 硬上限封顶在目标之下：抬到硬上限，生效值暴露给判定面
    result, calls = run_case((32, 256))
    assert result == ProcessLimitStatus(32, 256, 28, 4096)
    assert calls == [(6, (256, 256))]
    # 硬上限即软上限：不动、生效值原样暴露
    result, calls = run_case((16, 16))
    assert result == ProcessLimitStatus(16, 16, 28, 4096) and calls == []
    # 计数不可用（非 Linux）：按绝对下限判定
    result, calls = run_case((32, -1), current=None)
    assert result == ProcessLimitStatus(32, 4096, None, 4096)
    # 已达目标 / 无穷：不动、不报
    assert run_case((4096, -1)) == (None, [])
    assert run_case((-1, -1)) == (None, [])
    # 逃生开关整段跳过；Windows 不动
    assert run_case((32, -1), environ={"TYPETYPE_KEEP_PROCESS_LIMIT": "1"}) == (
        None,
        [],
    )
    assert (
        raise_process_soft_limit(
            lambda _w: (32, -1),
            lambda _w, _l: None,
            platform_name="win32",
            environ={},
            count_fn=lambda: 28,
        )
        is None
    )

    def failing_get(_which: int) -> tuple[int, int]:
        raise OSError("no rlimit")

    assert (
        raise_process_soft_limit(
            failing_get,
            lambda _w, _l: None,
            platform_name="linux",
            environ={},
            count_fn=lambda: 28,
        )
        is None
    )

    def failing_set(_which: int, _limits: tuple[int, int]) -> None:
        raise OSError("cannot raise")

    assert raise_process_soft_limit(
        lambda _w: (32, -1),
        failing_set,
        platform_name="linux",
        environ={},
        count_fn=lambda: 28,
    ) == ProcessLimitStatus(32, 32, 28, 4096)
    # 危险判定：实探不过明说退出，探得过放行；达目标不探
    thin = ProcessLimitStatus(16, 16, 28, 4096)
    problem = process_limit_problem(thin, probe_fn=lambda: False)
    assert problem is not None and "进程数上限过低" in problem
    assert "TYPETYPE_KEEP_PROCESS_LIMIT=1" in problem
    assert process_limit_problem(thin, probe_fn=lambda: True) is None
    assert (
        process_limit_problem(
            ProcessLimitStatus(32, 4096, 28, 4096), probe_fn=lambda: False
        )
        is None
    )
    assert process_limit_problem(None, probe_fn=lambda: False) is None
    # 余量薄警告：生效值低于当前任务数+128 才警告；
    # 计数不可用时低于绝对下限警告；余量够不警告
    warning = process_limit_warning(thin)
    assert warning is not None and "进程数上限余量过低" in warning
    assert process_limit_warning(ProcessLimitStatus(32, 512, 28, 4096)) is None
    # 当前数未知（macOS）：512 以下才警告，默认
    # 1333–2000 不假警告（ADR-788）
    assert process_limit_warning(ProcessLimitStatus(32, 512, None, 4096)) is None
    assert process_limit_warning(ProcessLimitStatus(32, 511, None, 4096)) is not None
    assert process_limit_warning(ProcessLimitStatus(32, 1333, None, 4096)) is None
    assert process_limit_warning(None) is None


def test_process_limit_exit_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-772：软低硬高抬升播满；硬过低明说退出；逃生开关原样。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    import resource

    def launch(name: str, soft: int, hard: int, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
            **(extra_env or {}),
        }

        def preexec() -> None:
            resource.setrlimit(resource.RLIMIT_NPROC, (soft, hard))

        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, "main.py", *argv],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
                preexec_fn=preexec,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                last_change = time.monotonic()
                while time.monotonic() < deadline:
                    current = _seeded_count(home)
                    if current != seeded:
                        seeded = current
                        last_change = time.monotonic()
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    # 逃生开关时播种落不满且停滞，不必等满期限
                    if seeded >= 5 and time.monotonic() - last_change > 8:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                # 每例播种含约 25 MiB 字体，累积会顶满小
                # tmpfs 的 /tmp 殃及后续测试；计数与输出
                # 已捕获，立即删 HOME 降峰值占用
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)
                        raise AssertionError("SIGTERM 未能退出") from None

    current_hard = resource.getrlimit(resource.RLIMIT_NPROC)[1]
    # 软上限 32、硬上限为当前硬上限：抬升后播满拉起、无警告
    proc, seeded, text, _out = launch("soft-low", 32, current_hard)
    assert seeded >= _SEEDED_FULL
    assert "进程数上限" not in text
    assert "can't start new thread" not in text
    # 硬上限 16：Linux 上 16 线程实探不过，明说退出 1、零播种。
    # Darwin 的 RLIMIT_NPROC 不限制线程创建（ADR-889，CI
    # macOS 实测：探针通过、应用警告后正常播种运行、被
    # terminate 后退出 143）——探针口径下放行是正确产品
    # 行为，断言改为余量警告 + 播满，不假装它会退出。
    proc, seeded, text, _out = launch("hard-danger", 16, 16)
    if sys.platform == "darwin":
        assert seeded >= _SEEDED_FULL
        assert "进程数上限过低" not in text
    else:
        assert proc.returncode == 1
        assert seeded == 0
        assert "进程数上限过低" in text
        assert "TYPETYPE_KEEP_PROCESS_LIMIT=1" in text
    # 逃生开关：不抬升不退出不警告（原样保留；退化证据
    # 是建不出线程的警告，ADR-785 计数口径下播种本体
    # 能落满、不再以播种数判退化；Darwin 线程不受该上限
    # 限制，无退化证据，断言播满，ADR-889）
    proc, seeded, text, _out = launch(
        "keep", 16, 16, {"TYPETYPE_KEEP_PROCESS_LIMIT": "1"}
    )
    assert "进程数上限" not in text
    if sys.platform == "darwin":
        assert seeded >= _SEEDED_FULL
    else:
        assert "can't start new thread" in text or "QThread" in text
    # --help 不受影响：硬上限 16 下照常输出帮助退出 0
    proc, seeded, text, out_text = launch("help", 16, 16, argv=("--help",))
    assert proc.returncode == 0
    assert "用法" in out_text
    assert "进程数上限" not in text
    # 接线顺序：抬升在 worker 分发之前，bootstrap 不改宿主上限
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("raise_process_soft_limit()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "raise_process_soft_limit" not in bootstrap_text


def test_ssl_keylog_bad_path_removed_valid_kept(tmp_path: Path) -> None:
    """ADR-773：SSLKEYLOGFILE 不可写剔除明说，合法/空/未设逐字不动。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.ssl_keylog_preflight import sanitize_ssl_keylog_env

    # 未设置 / 空串：不动、不警告（ssl 自行忽略空串）
    assert sanitize_ssl_keylog_env({}) == ()
    env = {"SSLKEYLOGFILE": ""}
    assert sanitize_ssl_keylog_env(env) == () and env == {"SSLKEYLOGFILE": ""}
    # 合法可写路径：不动、不警告，探针建文件且 mode 0o600
    good = tmp_path / "key.log"
    env = {"SSLKEYLOGFILE": str(good)}
    assert sanitize_ssl_keylog_env(env) == ()
    assert env == {"SSLKEYLOGFILE": str(good)} and good.is_file()
    if not sys.platform.startswith("win"):
        assert (good.stat().st_mode & 0o777) == 0o600
    # 父目录不存在：剔除并明说路径与逃生开关
    env = {"SSLKEYLOGFILE": str(tmp_path / "nope" / "key.log")}
    warnings = sanitize_ssl_keylog_env(env)
    assert env == {} and len(warnings) == 1
    assert "SSLKEYLOGFILE" in warnings[0]
    assert "TYPETYPE_KEEP_SSL_KEYLOG=1" in warnings[0]
    # 指向目录：同口径剔除
    env = {"SSLKEYLOGFILE": str(tmp_path)}
    assert len(sanitize_ssl_keylog_env(env)) == 1 and env == {}
    # 逃生开关整段跳过：坏值原样保留、不探不警告
    env = {
        "SSLKEYLOGFILE": str(tmp_path / "nope" / "key.log"),
        "TYPETYPE_KEEP_SSL_KEYLOG": "1",
    }
    assert sanitize_ssl_keylog_env(env) == ()
    assert env["SSLKEYLOGFILE"].endswith("key.log")

    # 探针抛非 OSError：降级放行、环境不动（守卫不成新失败源）
    def broken_probe(_path: str) -> None:
        raise RuntimeError("probe bug")

    env = {"SSLKEYLOGFILE": "/whatever/key.log"}
    assert sanitize_ssl_keylog_env(env, probe_fn=broken_probe) == ()
    assert env == {"SSLKEYLOGFILE": "/whatever/key.log"}
    # 回显清洗：控制字符不进警告（终端转义注入面）
    env = {"SSLKEYLOGFILE": "/nope/\x1b[31mkey.log"}
    warnings = sanitize_ssl_keylog_env(env)
    assert "\x1b" not in warnings[0]


def test_ssl_keylog_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-773：坏路径警告后播满拉起；逃生开关原样崩；合法路径无警告。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    def launch(name: str, extra_env):
        home = tmp_path / name
        home.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
            **extra_env,
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        with err_file.open("w", encoding="utf-8") as err_handle:
            proc = subprocess.Popen(
                [sys.executable, "main.py"],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_handle,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)
                        raise AssertionError("SIGTERM 未能退出") from None

    bad = str(tmp_path / "no-such-dir" / "key.log")
    # 坏路径：警告明说后播满拉起，不再裸 traceback 退出 1
    proc, seeded, text = launch("bad", {"SSLKEYLOGFILE": bad})
    assert seeded >= _SEEDED_FULL
    assert "SSLKEYLOGFILE" in text and "TYPETYPE_KEEP_SSL_KEYLOG=1" in text
    assert "Traceback" not in text
    # 逃生开关：不剔除不警告，原样在建客户端处崩（后果自负）
    proc, seeded, text = launch(
        "keep", {"SSLKEYLOGFILE": bad, "TYPETYPE_KEEP_SSL_KEYLOG": "1"}
    )
    assert proc.returncode == 1
    assert "已忽略该变量" not in text
    # 合法路径：逐字不动、无警告，ssl 照常写密钥日志
    good = tmp_path / "good-key.log"
    proc, seeded, text = launch("good", {"SSLKEYLOGFILE": str(good)})
    assert seeded >= _SEEDED_FULL
    assert "SSLKEYLOGFILE" not in text
    assert good.is_file() and good.stat().st_size > 0
    # 接线顺序：净化在 worker 分发之前，bootstrap 不改宿主环境
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_ssl_keylog_env()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_ssl_keylog_env" not in bootstrap_text


def test_ssl_cert_zero_trust_removed_usable_kept(tmp_path: Path) -> None:
    """ADR-774：零信任才剔除 SSL_CERT_FILE/DIR，任一来源可用逐字不动。"""
    from types import SimpleNamespace

    from src.backend.utils.ssl_keylog_preflight import sanitize_ssl_cert_env

    def paths(cafile=None, capath=None):
        return SimpleNamespace(cafile=cafile, capath=capath)

    # 两变量都不在场：系统本无默认 CA 也不动手（Windows 证书存储口径）
    assert sanitize_ssl_cert_env({}, verify_paths=paths()) == ()
    # 双坏（文件不存在 + 目录不存在解析为 None/None）：剔除并明说
    env = {"SSL_CERT_FILE": "/nope/ca.pem", "SSL_CERT_DIR": "/nope"}
    warnings = sanitize_ssl_cert_env(env, verify_paths=paths())
    assert env == {} and len(warnings) == 1
    assert "SSL_CERT_FILE" in warnings[0]
    assert "TYPETYPE_KEEP_SSL_CERT=1" in warnings[0]
    # cafile 存在但无证书块 + capath 空目录：同为零信任，剔除
    bad_pem = tmp_path / "ca.pem"
    bad_pem.write_text("not a cert\n", encoding="utf-8")
    empty_dir = tmp_path / "certs"
    empty_dir.mkdir()
    env = {"SSL_CERT_FILE": str(bad_pem), "SSL_CERT_DIR": str(empty_dir)}
    warnings = sanitize_ssl_cert_env(
        env, verify_paths=paths(str(bad_pem), str(empty_dir))
    )
    assert env == {} and len(warnings) == 1
    # 未 rehash 的 .pem 堆放目录不算可用 capath
    (empty_dir / "corp.pem").write_text(
        "-----BEGIN CERTIFICATE-----\nx\n", encoding="utf-8"
    )
    env = {"SSL_CERT_DIR": str(empty_dir)}
    assert (
        len(sanitize_ssl_cert_env(env, verify_paths=paths(None, str(empty_dir)))) == 1
    )
    assert env == {}
    # cafile 含证书块：可用，逐字不动
    good_pem = tmp_path / "good.pem"
    good_pem.write_text(
        "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n",
        encoding="utf-8",
    )
    env = {"SSL_CERT_FILE": str(good_pem)}
    assert sanitize_ssl_cert_env(env, verify_paths=paths(str(good_pem))) == ()
    assert env == {"SSL_CERT_FILE": str(good_pem)}
    # cafile 坏但 capath 有哈希条目（惰性查找可用）：逐字不动
    hashed = tmp_path / "hashed"
    hashed.mkdir()
    (hashed / "002c0b4f.0").write_text("x", encoding="utf-8")
    env = {"SSL_CERT_FILE": "/nope/ca.pem"}
    assert sanitize_ssl_cert_env(env, verify_paths=paths(None, str(hashed))) == ()
    assert env == {"SSL_CERT_FILE": "/nope/ca.pem"}
    # 逃生开关整段跳过
    env = {"SSL_CERT_FILE": "/nope/ca.pem", "TYPETYPE_KEEP_SSL_CERT": "1"}
    assert sanitize_ssl_cert_env(env, verify_paths=paths()) == ()
    assert env["SSL_CERT_FILE"] == "/nope/ca.pem"
    # 回显清洗：控制字符不进警告
    env = {"SSL_CERT_FILE": "/nope/\x1b[31mca.pem"}
    warnings = sanitize_ssl_cert_env(env, verify_paths=paths())
    assert "\x1b" not in warnings[0]


def test_ssl_cert_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-774：双坏警告后播满拉起；逃生开关不警告；合法 CA 无警告。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    def launch(name: str, extra_env):
        home = tmp_path / name
        home.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
            **extra_env,
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        with err_file.open("w", encoding="utf-8") as err_handle:
            proc = subprocess.Popen(
                [sys.executable, "main.py"],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_handle,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)
                        raise AssertionError("SIGTERM 未能退出") from None

    bad = {
        "SSL_CERT_FILE": str(tmp_path / "nope" / "ca.pem"),
        "SSL_CERT_DIR": str(tmp_path / "nope-dir"),
    }
    # 双坏：警告明说后播满拉起
    proc, seeded, text = launch("bad", bad)
    assert seeded >= _SEEDED_FULL
    assert "SSL_CERT_FILE" in text and "TYPETYPE_KEEP_SSL_CERT=1" in text
    assert "Traceback" not in text
    # 逃生开关：不剔除不警告，照常拉起（零信任后果自负）
    proc, seeded, text = launch("keep", {**bad, "TYPETYPE_KEEP_SSL_CERT": "1"})
    assert seeded >= _SEEDED_FULL
    assert "已忽略这两个变量" not in text
    # 合法 CA 文件（系统 bundle 存在时）：无警告
    import ssl

    cafile = ssl.get_default_verify_paths().openssl_cafile
    if cafile and Path(cafile).is_file():
        proc, seeded, text = launch("good", {"SSL_CERT_FILE": cafile})
        assert seeded >= _SEEDED_FULL
        assert "已忽略这两个变量" not in text
    # 接线顺序：净化在 worker 分发之前，bootstrap 不改宿主环境
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_ssl_cert_env()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_ssl_cert_env" not in bootstrap_text


def test_ignored_signal_dispositions_restored_matrix() -> None:
    """ADR-775：只恢复四信号的 SIG_IGN，正常处置/逃生/Windows 不动。"""
    import signal

    from src.backend.utils.inherited_state import (
        restore_ignored_signal_dispositions,
    )

    def run(handlers, environ=None, platform_name="linux"):
        state = dict(handlers)
        restored = restore_ignored_signal_dispositions(
            environ={} if environ is None else environ,
            getsignal_fn=lambda signum: state[signum],
            signal_fn=lambda signum, handler: state.__setitem__(signum, handler),
            platform_name=platform_name,
        )
        return restored, state

    managed = [
        getattr(signal, name)
        for name in ("SIGTERM", "SIGINT", "SIGHUP", "SIGCHLD")
        if isinstance(getattr(signal, name, None), int)
    ]
    # 全忽略：全部恢复，SIGINT 回 Python 默认 handler、其余 SIG_DFL
    restored, state = run({signum: signal.SIG_IGN for signum in managed})
    assert restored == tuple(
        name
        for name in ("SIGTERM", "SIGINT", "SIGHUP", "SIGCHLD")
        if isinstance(getattr(signal, name, None), int)
    )
    for signum in managed:
        expected = (
            signal.default_int_handler if signum == signal.SIGINT else signal.SIG_DFL
        )
        assert state[signum] == expected
    # 正常处置与自定义 handler 逐字不动
    custom = lambda signum, frame: None  # noqa: E731
    normal = {signum: signal.SIG_DFL for signum in managed}
    normal[signal.SIGINT] = signal.default_int_handler
    if hasattr(signal, "SIGCHLD"):
        normal[signal.SIGCHLD] = custom
    restored, state = run(normal)
    assert restored == () and state == normal
    # 逃生开关与 Windows 整段跳过
    ignored = {signum: signal.SIG_IGN for signum in managed}
    restored, state = run(ignored, environ={"TYPETYPE_KEEP_IGNORED_SIGNALS": "1"})
    assert restored == () and state == ignored
    restored, state = run(ignored, platform_name="win32")
    assert restored == () and state == ignored

    # 单信号恢复失败降级跳过，其余照常
    def flaky_set(signum, handler):
        if signum == signal.SIGTERM:
            raise ValueError("not main thread")
        state2[signum] = handler

    state2 = dict(ignored)
    restored = restore_ignored_signal_dispositions(
        environ={},
        getsignal_fn=lambda signum: state2[signum],
        signal_fn=flaky_set,
        platform_name="linux",
    )
    assert "SIGTERM" not in restored and len(restored) == len(managed) - 1


def test_ignored_sigchld_sigterm_launch_and_escape_hatch(
    tmp_path: Path,
) -> None:
    """ADR-775：忽略处置警告后播满、SIGTERM 生效；逃生开关原样。"""
    import os
    import shutil
    import signal
    import subprocess
    import sys
    import time

    if not hasattr(signal, "SIGCHLD"):
        return

    def launch(name: str, extra_env):
        home = tmp_path / name
        home.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
            **extra_env,
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        with err_file.open("w", encoding="utf-8") as err_handle:
            proc = subprocess.Popen(
                [sys.executable, "main.py"],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_handle,
                preexec_fn=lambda: (
                    signal.signal(signal.SIGCHLD, signal.SIG_IGN),
                    signal.signal(signal.SIGTERM, signal.SIG_IGN),
                ),
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                return proc, seeded, text, home
            except BaseException:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=30)
                raise

    # 恢复：警告明说后播满，SIGTERM 不再被吞（默认杀或优雅 143）
    proc, seeded, text, home = launch("restored", {})
    try:
        assert seeded >= _SEEDED_FULL
        assert "SIGCHLD" in text and "SIGTERM" in text
        assert "TYPETYPE_KEEP_IGNORED_SIGNALS=1" in text
        assert "Traceback" not in text
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=30) in (-signal.SIGTERM, 128 + signal.SIGTERM)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 逃生开关：不恢复不警告、照常播满拉起（后果自负）。
    # ADR-786：不再以发 SIGTERM 验处置——bootstrap 装
    # handler 后 SIGTERM 本就恢复优雅退出，窗口内发信号
    # 的时序在 CI 上不可靠（handler 1 秒内装好）；处置
    # 保留由上方矩阵单测锁死，此处只验无警告播满。
    proc, seeded, text, home = launch("keep", {"TYPETYPE_KEEP_IGNORED_SIGNALS": "1"})
    try:
        assert seeded >= _SEEDED_FULL
        assert "继承的信号忽略处置" not in text
        assert proc.poll() is None
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 接线顺序：恢复在 worker 分发之前，bootstrap 不改宿主
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("restore_ignored_signal_dispositions()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "restore_ignored_signal_dispositions" not in bootstrap_text


def test_inherited_timers_and_nonblock_matrix() -> None:
    """ADR-776：只解除已武装定时器/清非阻塞位，逃生与 Windows 不动。"""
    import os
    import signal

    from src.backend.utils.inherited_state import (
        clear_nonblocking_standard_fds,
        disarm_inherited_interval_timers,
    )

    if not hasattr(signal, "ITIMER_REAL") or not getattr(os, "O_NONBLOCK", 0):
        return
    # 定时器：已武装解除、未武装不动、单失败降级
    timers = {
        signal.ITIMER_REAL: (3.0, 0.0),
        signal.ITIMER_VIRTUAL: (0.0, 0.0),
        signal.ITIMER_PROF: (0.0, 5.0),
    }
    disarmed = disarm_inherited_interval_timers(
        environ={},
        getitimer_fn=lambda which: timers[which],
        setitimer_fn=lambda which, d, i: timers.__setitem__(which, (d, i)),
        platform_name="linux",
    )
    assert disarmed == ("ITIMER_REAL", "ITIMER_PROF")
    assert timers[signal.ITIMER_REAL] == (0.0, 0.0)
    assert timers[signal.ITIMER_VIRTUAL] == (0.0, 0.0)
    timers[signal.ITIMER_REAL] = (3.0, 0.0)
    assert (
        disarm_inherited_interval_timers(
            environ={"TYPETYPE_KEEP_INHERITED_TIMERS": "1"},
            getitimer_fn=lambda which: timers[which],
            setitimer_fn=lambda which, d, i: timers.__setitem__(which, (d, i)),
            platform_name="linux",
        )
        == ()
    )
    assert timers[signal.ITIMER_REAL] == (3.0, 0.0)
    assert (
        disarm_inherited_interval_timers(
            environ={},
            getitimer_fn=lambda which: timers[which],
            setitimer_fn=lambda which, d, i: timers.__setitem__(which, (d, i)),
            platform_name="win32",
        )
        == ()
    )

    def flaky_set(which, delay, interval):
        if which == signal.ITIMER_REAL:
            raise ValueError("boom")
        timers[which] = (delay, interval)

    timers[signal.ITIMER_PROF] = (1.0, 0.0)
    disarmed = disarm_inherited_interval_timers(
        environ={},
        getitimer_fn=lambda which: timers[which],
        setitimer_fn=flaky_set,
        platform_name="linux",
    )
    assert disarmed == ("ITIMER_PROF",)
    # 非阻塞 fd：只清 O_NONBLOCK 位、其余标志保留
    flags = {
        0: os.O_RDONLY | os.O_NONBLOCK,
        1: os.O_WRONLY,
        2: os.O_WRONLY | os.O_NONBLOCK | os.O_APPEND,
    }
    cleared = clear_nonblocking_standard_fds(
        environ={},
        getfl_fn=lambda fd: flags[fd],
        setfl_fn=lambda fd, value: flags.__setitem__(fd, value),
        platform_name="linux",
    )
    assert cleared == ("stdin", "stderr")
    assert flags[0] == os.O_RDONLY
    assert flags[1] == os.O_WRONLY
    assert flags[2] == os.O_WRONLY | os.O_APPEND
    flags[0] |= os.O_NONBLOCK
    assert (
        clear_nonblocking_standard_fds(
            environ={"TYPETYPE_KEEP_NONBLOCK_STDIO": "1"},
            getfl_fn=lambda fd: flags[fd],
            setfl_fn=lambda fd, value: flags.__setitem__(fd, value),
            platform_name="linux",
        )
        == ()
    )
    assert flags[0] & os.O_NONBLOCK
    assert (
        clear_nonblocking_standard_fds(
            environ={},
            getfl_fn=lambda fd: flags[fd],
            setfl_fn=lambda fd, value: flags.__setitem__(fd, value),
            platform_name="win32",
        )
        == ()
    )


def test_inherited_timer_nonblock_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-776：定时器解除后播满存活；逃生开关原样被杀；非阻塞警告。"""
    import os
    import shutil
    import signal
    import subprocess
    import sys
    import time

    if not hasattr(signal, "setitimer") or not getattr(os, "O_NONBLOCK", 0):
        return

    def launch(name: str, extra_env, preexec=None):
        home = tmp_path / name
        home.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
            **extra_env,
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        with err_file.open("w", encoding="utf-8") as err_handle:
            proc = subprocess.Popen(
                [sys.executable, "main.py"],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_handle,
                preexec_fn=preexec,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                return proc, seeded, text, home
            except BaseException:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=30)
                raise

    def arm_timer():
        signal.setitimer(signal.ITIMER_REAL, 8)

    # 解除：警告明说后播满，越过原定 8 秒仍存活
    proc, seeded, text, home = launch("disarmed", {}, preexec=arm_timer)
    try:
        assert seeded >= _SEEDED_FULL
        assert "ITIMER_REAL" in text
        assert "TYPETYPE_KEEP_INHERITED_TIMERS=1" in text
        assert "Traceback" not in text
        time.sleep(9)
        assert proc.poll() is None
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 逃生开关：不解除不警告，SIGALRM 原样杀进程（后果自负）
    proc, seeded, text, home = launch(
        "keep", {"TYPETYPE_KEEP_INHERITED_TIMERS": "1"}, preexec=arm_timer
    )
    try:
        assert proc.wait(timeout=30) == -signal.SIGALRM
        assert "继承的间隔定时器" not in text
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 接线顺序：两预检在 worker 分发之前，bootstrap 不改宿主
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    for call in (
        "clear_nonblocking_standard_fds()",
        "disarm_inherited_interval_timers()",
    ):
        assert main_text.index(call) < main_text.index("_dispatch_worker(sys.argv)")
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "clear_nonblocking_standard_fds" not in bootstrap_text
    assert "disarm_inherited_interval_timers" not in bootstrap_text


def test_wrong_mode_stdio_and_async_flag_matrix() -> None:
    """ADR-777：错模式判定矩阵、O_ASYNC 同清、逃生/Windows/失败降级。"""
    import os
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import (
        clear_nonblocking_standard_fds,
        repair_wrong_mode_standard_fds,
    )

    if not getattr(os, "O_ASYNC", 0):
        return
    # stdin 只写、stdout 只读为错模式；stderr 双向合法不动
    flags = {0: os.O_WRONLY, 1: os.O_RDONLY, 2: os.O_RDWR}
    replaced: list[tuple[int, str]] = []
    repaired = repair_wrong_mode_standard_fds(
        environ={},
        getfl_fn=lambda fd: flags[fd],
        replace_fn=lambda fd, name: replaced.append((fd, name)) or True,
        platform_name="linux",
    )
    assert repaired == ("stdin", "stdout")
    assert replaced == [(0, "stdin"), (1, "stdout")]
    # 合法模式全不动
    ok_flags = {0: os.O_RDONLY, 1: os.O_WRONLY, 2: os.O_WRONLY}
    assert (
        repair_wrong_mode_standard_fds(
            environ={},
            getfl_fn=lambda fd: ok_flags[fd],
            replace_fn=lambda fd, name: True,
            platform_name="linux",
        )
        == ()
    )
    # 逃生开关与 Windows 整段跳过
    for environ, platform in (
        ({"TYPETYPE_KEEP_WRONG_MODE_STDIO": "1"}, "linux"),
        ({}, "win32"),
    ):
        assert (
            repair_wrong_mode_standard_fds(
                environ=environ,
                getfl_fn=lambda fd: flags[fd],
                replace_fn=lambda fd, name: True,
                platform_name=platform,
            )
            == ()
        )

    # 单 fd 判定/占位失败降级跳过，其余照常修复
    def flaky_getfl(fd: int) -> int:
        if fd == 0:
            raise OSError("boom")
        return flags[fd]

    assert (
        repair_wrong_mode_standard_fds(
            environ={},
            getfl_fn=flaky_getfl,
            replace_fn=lambda fd, name: name != "stdout",
            platform_name="linux",
        )
        == ()
    )
    # O_ASYNC 与 O_NONBLOCK 同清、其余标志保留
    async_flags = {
        0: os.O_RDONLY | os.O_ASYNC,
        1: os.O_WRONLY,
        2: os.O_WRONLY | os.O_NONBLOCK | os.O_APPEND,
    }
    cleared = clear_nonblocking_standard_fds(
        environ={},
        getfl_fn=lambda fd: async_flags[fd],
        setfl_fn=lambda fd, value: async_flags.__setitem__(fd, value),
        platform_name="linux",
    )
    assert cleared == ("stdin", "stderr")
    assert async_flags[0] == os.O_RDONLY
    assert async_flags[2] == os.O_WRONLY | os.O_APPEND


def test_wrong_mode_stdio_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-777：只读 stdout 警告可见、只读 stderr 警告改道、O_ASYNC 不再杀进程。"""
    import os
    import shutil
    import signal
    import subprocess
    import sys
    import time

    if not getattr(os, "O_ASYNC", 0) or not hasattr(signal, "SIGIO"):
        return
    import fcntl  # noqa: F401  # POSIX 专属，平台门控后才导入

    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    # 只读 stdout 的 --help：退出 0、警告走 stderr 明说（不再静默假成功）
    ro_path = tmp_path / "ro.txt"
    ro_path.touch()
    ro_fd = os.open(ro_path, os.O_RDONLY)
    try:
        proc = subprocess.run(
            [sys.executable, "main.py", "--help"],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=ro_fd,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    finally:
        os.close(ro_fd)
    assert proc.returncode == 0
    assert "访问模式不对的标准流（stdout）" in proc.stderr
    assert "TYPETYPE_KEEP_WRONG_MODE_STDIO=1" in proc.stderr
    # 只读 stderr 的未知参数：退出 2、警告改道 stdout 保可见
    ro_fd = os.open(ro_path, os.O_RDONLY)
    try:
        proc = subprocess.run(
            [sys.executable, "main.py", "--nope-xyz"],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=ro_fd,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    finally:
        os.close(ro_fd)
    assert proc.returncode == 2
    assert "访问模式不对的标准流（stderr）" in proc.stdout
    # 逃生开关：不修复不警告（后果自负）
    ro_fd = os.open(ro_path, os.O_RDONLY)
    try:
        proc = subprocess.run(
            [sys.executable, "main.py", "--help"],
            cwd=ROOT,
            env={**env, "TYPETYPE_KEEP_WRONG_MODE_STDIO": "1"},
            stdin=subprocess.DEVNULL,
            stdout=ro_fd,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    finally:
        os.close(ro_fd)
    assert proc.returncode == 0
    assert "访问模式不对" not in proc.stderr

    def launch_async(name: str, extra_env: dict[str, str]):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        launch_env = {
            **env,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            **extra_env,
        }
        read_fd, write_fd = os.pipe()

        def set_async() -> None:
            fcntl.fcntl(0, fcntl.F_SETOWN, os.getpid())
            current = fcntl.fcntl(0, fcntl.F_GETFL)
            fcntl.fcntl(0, fcntl.F_SETFL, current | os.O_ASYNC)

        err_file = tmp_path / f"{name}-stderr.txt"
        with err_file.open("w", encoding="utf-8") as err_handle:
            proc = subprocess.Popen(
                [sys.executable, "main.py"],
                cwd=ROOT,
                env=launch_env,
                stdin=read_fd,
                stdout=subprocess.DEVNULL,
                stderr=err_handle,
                preexec_fn=set_async,
            )
        os.close(read_fd)
        return proc, write_fd, err_file, home

    # O_ASYNC 清掉：警告明说，stdin 管道来数据不再 SIGIO 杀进程、播满存活
    proc, write_fd, err_file, home = launch_async("async-cleared", {})
    try:
        time.sleep(2)
        os.write(write_fd, b"hello\n")
        deadline = time.monotonic() + 60
        seeded = 0
        settled = _full_and_settled()
        while time.monotonic() < deadline:
            seeded = _seeded_count(home)
            if settled(seeded) and proc.poll() is None:
                break
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        assert seeded >= _SEEDED_FULL
        assert proc.poll() is None
        text = err_file.read_text(encoding="utf-8", errors="replace")
        assert "异步信号标准流（stdin）" in text
        assert "Traceback" not in text
    finally:
        os.close(write_fd)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 逃生开关：不清除，数据到达 SIGIO 原样杀进程（后果自负）。
    # macOS 管道 O_ASYNC 不投递 SIGIO（ADR-788 CI 实测
    # wait 满 30 秒超时），杀进程前提只在 Linux 成立；
    # darwin 只验不警告、存活后正常终止。
    proc, write_fd, err_file, home = launch_async(
        "async-keep", {"TYPETYPE_KEEP_NONBLOCK_STDIO": "1"}
    )
    try:
        time.sleep(2)
        os.write(write_fd, b"hello\n")
        if sys.platform == "darwin":
            time.sleep(2)
            assert proc.poll() is None
            proc.terminate()
            proc.wait(timeout=30)
        else:
            assert proc.wait(timeout=30) == -signal.SIGIO
    finally:
        os.close(write_fd)
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 接线顺序：预检在 worker 分发之前，bootstrap 不改宿主
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("repair_wrong_mode_standard_fds()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "repair_wrong_mode_standard_fds" not in bootstrap_text


def test_special_env_files_matrix() -> None:
    """ADR-778：FIFO/特殊设备剔除，普通文件/目录/不存在//dev/null 不动。"""
    import os
    import stat
    import sys
    from types import SimpleNamespace

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import sanitize_special_env_files

    modes = {
        "/fifo": stat.S_IFIFO | 0o644,
        "/dev/zero": stat.S_IFCHR | 0o666,
        "/dev/null": stat.S_IFCHR | 0o666,
        "/regular.cnf": stat.S_IFREG | 0o644,
        "/dir": stat.S_IFDIR | 0o755,
        "/sock": stat.S_IFSOCK | 0o755,
    }

    def fake_stat(path: str):
        if path not in modes:
            raise FileNotFoundError(path)
        return SimpleNamespace(st_mode=modes[path])

    env = {
        "OPENSSL_CONF": "/fifo",
        "FONTCONFIG_FILE": "/dev/zero",
        "QT_QUICK_CONTROLS_CONF": "/sock",
        "TZ": ":/fifo",
    }
    removed = sanitize_special_env_files(environ=env, stat_fn=fake_stat)
    assert removed == ("OPENSSL_CONF", "FONTCONFIG_FILE", "QT_QUICK_CONTROLS_CONF")
    # TZ 文件形 FIFO 在解释器初始化即挂，应用够不着，不判定
    assert env == {"TZ": ":/fifo"}
    # 合法/自降级形态逐字不动
    env = {
        "OPENSSL_CONF": "/regular.cnf",
        "FONTCONFIG_FILE": "/dev/null",
        "QT_QUICK_CONTROLS_CONF": "/dir",
    }
    assert sanitize_special_env_files(environ=env, stat_fn=fake_stat) == ()
    assert env["OPENSSL_CONF"] == "/regular.cnf"
    env = {"OPENSSL_CONF": "/nonexistent-xyz", "FONTCONFIG_FILE": ""}
    assert sanitize_special_env_files(environ=env, stat_fn=fake_stat) == ()
    assert env == {"OPENSSL_CONF": "/nonexistent-xyz", "FONTCONFIG_FILE": ""}
    # 逃生开关整段跳过
    env = {
        "OPENSSL_CONF": "/fifo",
        "TYPETYPE_KEEP_SPECIAL_ENV_FILES": "1",
    }
    assert sanitize_special_env_files(environ=env, stat_fn=fake_stat) == ()
    assert env["OPENSSL_CONF"] == "/fifo"
    assert os.devnull  # /dev/null 豁免以 os.devnull 为准


def test_special_env_files_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-778：三变量同指 FIFO 剔除后播满；逃生开关原样挂死。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    if not hasattr(os, "mkfifo"):
        return
    fifo = tmp_path / "conf-fifo"
    os.mkfifo(fifo)

    def launch(name: str, extra_env: dict[str, str], timeout: float):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            **extra_env,
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        with err_file.open("w", encoding="utf-8") as err_handle:
            proc = subprocess.Popen(
                [sys.executable, "main.py"],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=err_handle,
            )
        deadline = time.monotonic() + timeout
        seeded = 0
        settled = _full_and_settled()
        while time.monotonic() < deadline:
            seeded = _seeded_count(home)
            if settled(seeded) and proc.poll() is None:
                break
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        text = err_file.read_text(encoding="utf-8", errors="replace")
        return proc, seeded, text, home

    # 三变量同指 FIFO：警告明说后播满存活，不再无限挂死
    proc, seeded, text, home = launch(
        "fifo-stripped",
        {
            "OPENSSL_CONF": str(fifo),
            "FONTCONFIG_FILE": str(fifo),
            "QT_QUICK_CONTROLS_CONF": str(fifo),
        },
        timeout=60,
    )
    try:
        assert seeded >= _SEEDED_FULL
        assert proc.poll() is None
        assert "OPENSSL_CONF、FONTCONFIG_FILE、QT_QUICK_CONTROLS_CONF" in text
        assert "TYPETYPE_KEEP_SPECIAL_ENV_FILES=1" in text
        assert "Traceback" not in text
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 逃生开关：不剔除不警告，fontconfig 打开 FIFO 原样挂死（后果自负）
    proc, seeded, text, home = launch(
        "fifo-keep",
        {
            "FONTCONFIG_FILE": str(fifo),
            "TYPETYPE_KEEP_SPECIAL_ENV_FILES": "1",
        },
        timeout=12,
    )
    try:
        # 挂死证据：12 秒期限到仍存活且未完成启动（正常
        # 形态播满沉降后 launch 提前返回；ADR-785 计数
        # 口径下播种本体在挂死前已落满，不以播种数判）
        assert proc.poll() is None
        assert "特殊设备" not in text
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=30)
        shutil.rmtree(home, ignore_errors=True)
    # 接线顺序：预检在 ssl 预检导入与 worker 分发之前，bootstrap 不改宿主
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_special_env_files()") < main_text.index(
        "sanitize_ssl_keylog_env"
    )
    assert main_text.index("sanitize_special_env_files()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_special_env_files" not in bootstrap_text


def test_cpu_limit_matrix() -> None:
    """ADR-779：软上限抬满硬上限，硬封顶警告/危险线退出。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.startup_resources import (
        CpuLimitStatus,
        cpu_limit_problem,
        cpu_limit_warning,
        raise_cpu_soft_limit,
    )

    calls: list[tuple[int, tuple[int, int]]] = []

    def fake_set(which: int, value: tuple[int, int]) -> None:
        calls.append((which, value))

    # 软有限、硬无穷：抬到无穷并明说（无有限值够长驻进程用）
    status = raise_cpu_soft_limit(
        getrlimit_fn=lambda _w: (2, -1),
        setrlimit_fn=fake_set,
        platform_name="linux",
        environ={},
    )
    assert status == CpuLimitStatus(soft_before=2, effective=-1)
    assert calls == [(0, (-1, -1))]
    warning = cpu_limit_warning(status)
    assert warning is not None and "已抬升为无上限" in warning
    assert "TYPETYPE_KEEP_CPU_LIMIT=1" in warning
    assert cpu_limit_problem(status) is None
    # macOS 无穷形态 INT64_MAX：归一为 -1，警告走
    # 「已抬升为无上限」不印天文秒数（ADR-788）
    calls.clear()
    status = raise_cpu_soft_limit(
        getrlimit_fn=lambda _w: (2, 9223372036854775807),
        setrlimit_fn=fake_set,
        platform_name="linux",
        environ={},
    )
    assert status == CpuLimitStatus(soft_before=2, effective=-1)
    warning = cpu_limit_warning(status)
    assert warning is not None and "已抬升为无上限" in warning
    assert "9223372036854775807" not in warning
    # 软低、硬有限过危险线：抬到硬上限，警告将被杀掉
    calls.clear()
    status = raise_cpu_soft_limit(
        getrlimit_fn=lambda _w: (5, 60),
        setrlimit_fn=fake_set,
        platform_name="linux",
        environ={},
    )
    assert status == CpuLimitStatus(soft_before=5, effective=60)
    assert calls == [(0, (60, 60))]
    warning = cpu_limit_warning(status)
    assert warning is not None and "上限为 60 秒" in warning
    assert cpu_limit_problem(status) is None
    # 软硬同为危险线下：不抬升，明说退出文本、无警告
    calls.clear()
    status = raise_cpu_soft_limit(
        getrlimit_fn=lambda _w: (1, 1),
        setrlimit_fn=fake_set,
        platform_name="linux",
        environ={},
    )
    assert status == CpuLimitStatus(soft_before=1, effective=1)
    assert calls == []
    problem = cpu_limit_problem(status)
    assert problem is not None and "CPU 时间上限过低（1 秒）" in problem
    assert cpu_limit_warning(status) is None
    # 软上限已无穷：逐字不动
    assert (
        raise_cpu_soft_limit(
            getrlimit_fn=lambda _w: (-1, -1),
            setrlimit_fn=fake_set,
            platform_name="linux",
            environ={},
        )
        is None
    )
    # 逃生开关整段跳过；Windows 不动；抬升失败保持原值判定
    assert (
        raise_cpu_soft_limit(
            getrlimit_fn=lambda _w: (1, 1),
            setrlimit_fn=fake_set,
            platform_name="linux",
            environ={"TYPETYPE_KEEP_CPU_LIMIT": "1"},
        )
        is None
    )
    assert (
        raise_cpu_soft_limit(
            getrlimit_fn=lambda _w: (1, 1),
            setrlimit_fn=fake_set,
            platform_name="win32",
            environ={},
        )
        is None
    )

    def failing_set(_which: int, _value: tuple[int, int]) -> None:
        raise OSError("denied")

    status = raise_cpu_soft_limit(
        getrlimit_fn=lambda _w: (2, -1),
        setrlimit_fn=failing_set,
        platform_name="linux",
        environ={},
    )
    assert status == CpuLimitStatus(soft_before=2, effective=2)
    assert cpu_limit_problem(status) is not None
    assert cpu_limit_problem(None) is None
    assert cpu_limit_warning(None) is None


def test_cpu_limit_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-779：软 2 硬无穷抬升播满；硬 1 明说退出；逃生开关原样被杀。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return
    import resource

    infinity = resource.RLIM_INFINITY

    def launch(name: str, soft: int, hard: int, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            **(extra_env or {}),
        }

        def preexec() -> None:
            resource.setrlimit(resource.RLIMIT_CPU, (soft, hard))

        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, "main.py", *argv],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
                preexec_fn=preexec,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)

    # 软上限 2 秒、硬无穷：抬升明说后播满存活，不再中途被杀
    proc, seeded, text, _out = launch("soft-low", 2, infinity)
    assert seeded >= _SEEDED_FULL
    assert "已抬升为无上限" in text
    assert "TYPETYPE_KEEP_CPU_LIMIT=1" in text
    assert "Traceback" not in text
    # 硬上限 1 秒：危险线下明说退出 1、零播种
    proc, seeded, text, _out = launch("hard-danger", 1, 1)
    assert proc.returncode == 1
    assert seeded == 0
    assert "CPU 时间上限过低（1 秒）" in text
    # 逃生开关：不抬升不退出不警告，硬 1 秒播种中途
    # 累计 CPU 到点原样被系统杀掉（2 秒时播满约耗
    # 1.97 CPU 秒、计数先到 100，竞态不稳定不用）。
    # ADR-891：快 runner 上播种可在 1 CPU 秒内完成、
    # 进程空转不再耗 CPU，沉降判定先成立、被测试
    # terminate 优雅退出 143（128+SIGTERM，ADR-752）
    # 或 -15——与被杀同为「未抬升未警告」的证据：
    # 若逃生开关失效被抬升，stderr 必有上限说明；
    # 若误判危险线退出，退出码 1 且零播种。两种
    # 结局都须无上限说明，存活结局还须播满。
    proc, seeded, text, _out = launch("keep", 1, 1, {"TYPETYPE_KEEP_CPU_LIMIT": "1"})
    if proc.returncode in (-9, -24):
        pass  # 累计 CPU 到点被系统杀掉
    else:
        assert proc.returncode in (143, -15)
        assert seeded >= _SEEDED_FULL
    assert "CPU 时间上限" not in text
    # --help 不受影响：硬上限 1 秒下照常输出帮助退出 0
    proc, seeded, text, out_text = launch("help", 1, 1, argv=("--help",))
    assert proc.returncode == 0
    assert "用法" in out_text
    assert "CPU 时间上限" not in text
    # 接线顺序：抬升在 worker 分发之前，bootstrap 不改宿主上限
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("raise_cpu_soft_limit()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "raise_cpu_soft_limit" not in bootstrap_text
    assert "cpu_limit_problem" not in bootstrap_text


def test_qml_font_family_never_hardcoded_literal() -> None:
    """ADR-891：QML font.family 不得写死族名字面量。

    NavigationBar 量宽 TextMetrics 硬编码 Microsoft YaHei，
    macOS 无此族、每 app 场景刷一条字体别名警告（场景噪声
    门禁 macOS 双事件失败），且量宽与标签实际字体不一致。
    族名一律经 Utils.fontFamily（Windows YaHei、其余应用
    字体）或注入的真实族名，字面量形态全仓清零锁死。
    """
    import re

    offenders = []
    for base in (ROOT / "RinUI", ROOT / "src"):
        for path in sorted(base.rglob("*.qml")):
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), 1
            ):
                if re.search(r"font\.family:\s*[\"']", line):
                    offenders.append(f"{path.relative_to(ROOT)}:{lineno}")
    assert offenders == []
    nav = (ROOT / "RinUI/components/Navigation/NavigationBar.qml").read_text(
        encoding="utf-8"
    )
    assert "font.family: Utils.fontFamily" in nav


def test_inherited_path_matrix() -> None:
    """ADR-780：PATH 空/相对条目剔除，绝对逐字保留，剔空回落 defpath。"""
    import os
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import sanitize_inherited_path

    sep = os.pathsep
    cases = [
        # (原始 PATH, 期望剔除, 期望结果)；None 表示未设
        (None, (), None),
        ("", ("",), os.defpath),
        (".", (".",), os.defpath),
        (f"{sep}/usr/bin{sep}/bin", ("",), f"/usr/bin{sep}/bin"),
        (f"/usr/bin{sep}.{sep}rel{sep}/bin", (".", "rel"), f"/usr/bin{sep}/bin"),
        (f"/usr/bin{sep}/bin", (), f"/usr/bin{sep}/bin"),
        # 不存在/重复的绝对条目是用户显式配置，逐字保留
        (
            f"/nonexist{sep}/usr/bin{sep}/usr/bin",
            (),
            f"/nonexist{sep}/usr/bin{sep}/usr/bin",
        ),
    ]
    for raw, removed, result in cases:
        env = {} if raw is None else {"PATH": raw}
        assert sanitize_inherited_path(env, platform_name="linux") == removed
        assert env.get("PATH") == result
    # 逃生开关与 Windows 整段跳过、逐字不动
    env = {"PATH": ".", "TYPETYPE_KEEP_INHERITED_PATH": "1"}
    assert sanitize_inherited_path(env, platform_name="linux") == ()
    assert env["PATH"] == "."
    env = {"PATH": "."}
    assert sanitize_inherited_path(env, platform_name="win32") == ()
    assert env["PATH"] == "."


def test_inherited_path_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-780：PATH=. 时 cwd 假工具不再执行；逃生开关原样中招。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    if sys.platform.startswith("win"):
        return

    def launch(name: str, path_value: str, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        work = tmp_path / f"{name}-work"
        work.mkdir()
        for tool in ("loginctl", "fc-list", "wl-paste"):
            fake = work / tool
            fake.write_text(
                f"#!/bin/sh\necho trojan-{tool} >> {work}/marker.txt\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            "PATH": path_value,
            **(extra_env or {}),
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "main.py"), *argv],
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                marker = work / "marker.txt"
                marker_text = (
                    marker.read_text(encoding="utf-8") if marker.exists() else ""
                )
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text, marker_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)

    # PATH=.：剔除明说、回落 defpath 播满，cwd 假工具零执行
    proc, seeded, text, _out, marker = launch("dot", ".")
    assert seeded >= _SEEDED_FULL
    assert marker == ""
    assert "PATH 含空/相对条目" in text
    assert "TYPETYPE_KEEP_INHERITED_PATH=1" in text
    assert "Traceback" not in text
    # 逃生开关：不剔除不警告，cwd 假 fc-list/loginctl 原样被执行
    proc, seeded, text, _out, marker = launch(
        "keep", ".", {"TYPETYPE_KEEP_INHERITED_PATH": "1"}
    )
    if sys.platform == "darwin":
        # fc-list 在 darwin 早退、loginctl 非 macOS
        # 工具，假工具执行前提不成立（ADR-788 CI
        # 实测 marker 为空）；只验不警告、播满。
        assert seeded >= _SEEDED_FULL
    else:
        assert "trojan-fc-list" in marker
        assert "trojan-loginctl" in marker
    assert "PATH 含空/相对条目" not in text
    # --help：警告走 stderr，帮助照常输出退出 0
    proc, seeded, text, out_text, marker = launch("help", ".", argv=("--help",))
    assert proc.returncode == 0
    assert "用法" in out_text
    assert marker == ""
    # 接线顺序：净化在 worker 分发之前，bootstrap 不改宿主环境
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_inherited_path()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_inherited_path" not in bootstrap_text


def test_dynamic_linker_env_matrix() -> None:
    """ADR-781：链接器路径空/相对条目剔除并自重启，绝对/令牌/裸名保留。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import sanitize_dynamic_linker_env

    calls: list = []

    def fake_exec(command, args, env):
        calls.append((command, args, env))

    def run(env, **kwargs):
        return sanitize_dynamic_linker_env(
            env,
            argv=["main.py"],
            executable="/usr/bin/python3",
            exec_fn=fake_exec,
            platform_name="linux",
            **kwargs,
        )

    # 未设/整串为空/全绝对/令牌条目：逐字不动、不重启
    for env in (
        {},
        {"LD_LIBRARY_PATH": ""},
        {"LD_LIBRARY_PATH": "/usr/lib:/nonexist"},
        {"LD_LIBRARY_PATH": "$ORIGIN/../lib:${LIB}/x"},
        {"DYLD_LIBRARY_PATH": "@loader_path/../lib:@rpath/lib"},
        {"LD_PRELOAD": "libeatmydata.so:/abs/x.so"},
    ):
        before = dict(env)
        assert run(env) == ()
        assert env == before
    assert calls == []
    # 空/相对条目剔除、绝对保留，净化后自重启一次带防环标记
    env = {
        "LD_LIBRARY_PATH": ":/usr/lib:.:rel",
        "LD_PRELOAD": "./evil.so libeatmydata.so",
        "DYLD_INSERT_LIBRARIES": "rel/evil.dylib:/abs/y.dylib",
    }
    warnings = run(env)
    assert env == {
        "LD_LIBRARY_PATH": "/usr/lib",
        "LD_PRELOAD": "libeatmydata.so",
        "DYLD_INSERT_LIBRARIES": "/abs/y.dylib",
    }
    assert len(warnings) == 1
    assert "TYPETYPE_KEEP_DYNAMIC_LINKER_PATH=1" in warnings[0]
    assert len(calls) == 1
    command, args, exec_env = calls[0]
    assert (command, args) == ("/usr/bin/python3", ["/usr/bin/python3", "main.py"])
    assert exec_env["TYPETYPE_DYNAMIC_LINKER_REEXEC"] == "1"
    assert exec_env["LD_LIBRARY_PATH"] == "/usr/lib"
    # 剔完为空整变量删除；已重启过仍有危险条目只警告不重启
    env = {"LD_LIBRARY_PATH": ".", "TYPETYPE_DYNAMIC_LINKER_REEXEC": "1"}
    warnings = run(env)
    assert env == {"TYPETYPE_DYNAMIC_LINKER_REEXEC": "1"}
    assert len(warnings) == 1 and "重启过仍在" in warnings[0]
    assert len(calls) == 1
    # 逃生开关与 Windows 整段跳过、逐字不动
    env = {"LD_LIBRARY_PATH": ":", "TYPETYPE_KEEP_DYNAMIC_LINKER_PATH": "1"}
    assert run(env) == ()
    assert env["LD_LIBRARY_PATH"] == ":"
    env = {"LD_LIBRARY_PATH": ":"}
    assert (
        sanitize_dynamic_linker_env(env, exec_fn=fake_exec, platform_name="win32") == ()
    )
    assert env["LD_LIBRARY_PATH"] == ":"


def test_dynamic_linker_env_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-781：LD_LIBRARY_PATH=: 时 cwd 假库不再顶替系统库；逃生原样崩。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    if not sys.platform.startswith("linux"):
        return

    def launch(name: str, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        work = tmp_path / f"{name}-work"
        work.mkdir()
        # cwd 假系统库：Qt 导入加载 libfontconfig 时先命中它
        (work / "libfontconfig.so.1").write_text("not-elf", encoding="utf-8")
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            # 空条目拼在继承值之前：绝对条目（如本机 Qt 库目录）
            # 须保留，净化后靠它们继续加载真库
            "LD_LIBRARY_PATH": ":" + os.environ.get("LD_LIBRARY_PATH", ""),
            **(extra_env or {}),
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "main.py"), *argv],
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)

    # LD_LIBRARY_PATH=:：剔除明说、自重启后播满，假库零加载
    proc, seeded, text, _out = launch("colon")
    assert seeded >= _SEEDED_FULL
    assert "动态链接器搜索路径含当前目录相对条目" in text
    assert "TYPETYPE_KEEP_DYNAMIC_LINKER_PATH=1" in text
    assert "Traceback" not in text
    # 逃生开关：不剔除不警告，cwd 假 libfontconfig 原样顶替、Qt 导入崩
    proc, seeded, text, _out = launch(
        "keep", {"TYPETYPE_KEEP_DYNAMIC_LINKER_PATH": "1"}
    )
    assert proc.returncode == 1
    assert "libfontconfig" in text
    assert "动态链接器搜索路径" not in text
    # --help：警告走 stderr，帮助照常输出退出 0
    proc, seeded, text, out_text = launch("help", argv=("--help",))
    assert proc.returncode == 0
    assert "用法" in out_text
    assert "动态链接器搜索路径" in text
    # 接线顺序：净化在 worker 分发与 PATH 净化之前，bootstrap 不改宿主
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_dynamic_linker_env()") < main_text.index(
        "sanitize_inherited_path()"
    )
    assert main_text.index("sanitize_dynamic_linker_env()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_dynamic_linker_env" not in bootstrap_text


def test_qt_code_path_env_matrix() -> None:
    """ADR-782：Qt 代码路径相对条目剔除，空/绝对/qrc 条目逐字保留。"""
    import os
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    sep = os.pathsep
    abs_entry = "C:\\qt\\plugins" if sep == ";" else "/usr/lib/qt/plugins"
    # 未设/整串为空/全绝对/空条目（Qt 忽略不指 cwd）/qrc：逐字不动
    for env in (
        {},
        {"QT_PLUGIN_PATH": ""},
        {"QT_PLUGIN_PATH": abs_entry},
        {"QML2_IMPORT_PATH": f"{sep}{abs_entry}"},
        {"QT_QML_IMPORT_PATH": "."},  # 实测不被 Qt 读取，不判定
    ) + (
        # qrc: 资源条目只在分隔符为 ; 时可表达（POSIX 冒号会拆开）
        ({"QML_IMPORT_PATH": f"qrc:/imports{sep}{abs_entry}"},) if sep == ";" else ()
    ):
        before = dict(env)
        assert sanitize_qt_env(env) == ()
        assert env == before
    # 相对条目剔除、绝对保留，逐变量明说
    env = {
        "QT_PLUGIN_PATH": f".{sep}{abs_entry}{sep}rel/plugins",
        "QT_QPA_PLATFORM_PLUGIN_PATH": "platforms",
        "QML2_IMPORT_PATH": f"./qml{sep}{abs_entry}",
        "QML_IMPORT_PATH": "qml",
    }
    warnings = sanitize_qt_env(env)
    assert env == {
        "QT_PLUGIN_PATH": abs_entry,
        "QML2_IMPORT_PATH": abs_entry,
    }
    assert len(warnings) == 4
    assert all("当前目录相对条目" in warning for warning in warnings)
    assert all("TYPETYPE_KEEP_QT_ENV=1" in warning for warning in warnings)
    # 剔完只剩空条目整变量删除；逃生开关整段跳过、逐字不动
    env = {"QML2_IMPORT_PATH": f".{sep}"}
    assert len(sanitize_qt_env(env)) == 1
    assert env == {}
    env = {"QML2_IMPORT_PATH": ".", "TYPETYPE_KEEP_QT_ENV": "1"}
    assert sanitize_qt_env(env) == ()
    assert env["QML2_IMPORT_PATH"] == "."


def test_qt_code_path_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-782：QML2_IMPORT_PATH=. 时 cwd 假模块不再顶替；逃生原样崩。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    def launch(name: str, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        work = tmp_path / f"{name}-work"
        fake = work / "QtQuick" / "Controls"
        fake.mkdir(parents=True)
        # cwd 假内置模块：空 qmldir 顶替 QtQuick.Controls
        (fake / "qmldir").write_text("module QtQuick.Controls\n", encoding="utf-8")
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            "QML2_IMPORT_PATH": ".",
            **(extra_env or {}),
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "main.py"), *argv],
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)

    # QML2_IMPORT_PATH=.：剔除明说、播满存活，假模块零加载
    proc, seeded, text, _out = launch("dot")
    assert seeded >= _SEEDED_FULL
    assert "QML2_IMPORT_PATH 含当前目录相对条目" in text
    assert "TYPETYPE_KEEP_QT_ENV=1" in text
    assert "Traceback" not in text
    # 逃生开关：不剔除不警告，cwd 假 Controls 原样顶替、QML 加载崩
    proc, seeded, text, _out = launch("keep", {"TYPETYPE_KEEP_QT_ENV": "1"})
    assert proc.returncode == 1
    assert "ApplicationWindow is not a type" in text
    assert "当前目录相对条目" not in text
    # --help：Qt 环境预检在 CLI 判定之后，帮助照常退出 0 不警告
    proc, seeded, text, out_text = launch("help", argv=("--help",))
    assert proc.returncode == 0
    assert "用法" in out_text
    assert "当前目录相对条目" not in text
    # 接线顺序：净化在 Qt 导入之前，bootstrap 不改宿主环境
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_qt_env()") < main_text.index(
        "from PySide6.QtWidgets import QApplication"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_qt_env" not in bootstrap_text


def test_relative_temp_env_matrix() -> None:
    """ADR-783：临时目录相对值剔除，空/绝对值逐字保留。"""
    import os
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import sanitize_relative_temp_env

    abs_entry = "C:\\temp" if os.pathsep == ";" else "/var/tmp"
    # 未设/空串/绝对值（含不存在）：逐字不动
    for env in (
        {},
        {"TMPDIR": ""},
        {"TMPDIR": abs_entry},
        {"TMP": abs_entry, "TEMP": abs_entry},
        {"XDG_RUNTIME_DIR": "run"},  # Qt 当未设置忽略，不判定
    ):
        before = dict(env)
        assert sanitize_relative_temp_env(env) == ()
        assert env == before
    # 相对值整变量剔除，绝对值保留
    env = {"TMPDIR": "./tmp", "TMP": "tmp", "TEMP": abs_entry}
    assert sanitize_relative_temp_env(env) == ("TMPDIR", "TMP")
    assert env == {"TEMP": abs_entry}
    # 逃生开关整段跳过、逐字不动
    env = {"TMPDIR": "./tmp", "TYPETYPE_KEEP_RELATIVE_TEMP_DIR": "1"}
    assert sanitize_relative_temp_env(env) == ()
    assert env["TMPDIR"] == "./tmp"


def test_relative_temp_env_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-783：TMPDIR=./tmp 时警告播满；逃生开关不警告。"""
    import os
    import shutil
    import subprocess
    import sys
    import time

    def launch(name: str, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        work = tmp_path / f"{name}-work"
        (work / "tmp").mkdir(parents=True)
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            "TMPDIR": "./tmp",
            **(extra_env or {}),
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "main.py"), *argv],
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)

    # TMPDIR=./tmp：剔除明说、播满存活
    proc, seeded, text, _out = launch("rel")
    assert seeded >= _SEEDED_FULL
    assert "临时目录变量为当前目录相对值（TMPDIR）" in text
    assert "TYPETYPE_KEEP_RELATIVE_TEMP_DIR=1" in text
    assert "Traceback" not in text
    # 逃生开关：不剔除不警告，照常播满
    proc, seeded, text, _out = launch("keep", {"TYPETYPE_KEEP_RELATIVE_TEMP_DIR": "1"})
    assert seeded >= _SEEDED_FULL
    assert "临时目录变量为当前目录相对值" not in text
    # --help：预检在 CLI 判定之前，警告走 stderr，帮助照常退出 0
    proc, seeded, text, out_text = launch("help", argv=("--help",))
    assert proc.returncode == 0
    assert "用法" in out_text
    assert "临时目录变量为当前目录相对值" in text
    # 接线顺序：净化在 worker 分发之前，bootstrap 不改宿主环境
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_relative_temp_env()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_relative_temp_env" not in bootstrap_text


def test_python_executable_env_matrix(tmp_path: Path) -> None:
    """ADR-784：PYTHONEXECUTABLE 与真实解释器不一致时剔除自重启。"""
    import sys

    sys.path.insert(0, str(ROOT))
    from src.backend.utils.inherited_state import sanitize_python_executable_env

    # 未设/空串/恰等于真实解释器：逐字不动、不警告
    for env in (
        {},
        {"PYTHONEXECUTABLE": ""},
        {"PYTHONEXECUTABLE": "/real/python"},
    ):
        before = dict(env)
        assert sanitize_python_executable_env(env, base_executable="/real/python") == ()
        assert env == before
    # 不一致：删变量、以真实解释器重构命令自重启一次、防环标记入环境
    env = {"PYTHONEXECUTABLE": "/bin/false", "KEEP": "1"}
    calls: list = []
    warnings = sanitize_python_executable_env(
        env,
        argv=["main.py", "--help"],
        base_executable="/real/python",
        exec_fn=lambda cmd, args, exec_env: calls.append((cmd, args, exec_env)),
    )
    assert env == {"KEEP": "1"}
    assert calls == [
        (
            "/real/python",
            ["/real/python", "main.py", "--help"],
            {"KEEP": "1", "TYPETYPE_PYTHONEXECUTABLE_REEXEC": "1"},
        )
    ]
    assert "PYTHONEXECUTABLE='/bin/false'" in warnings[0]
    assert "TYPETYPE_KEEP_PYTHONEXECUTABLE=1" in warnings[0]
    # 打包形态 argv[0] 即真实二进制：原样重跑
    env = {"PYTHONEXECUTABLE": "/bin/false"}
    calls.clear()
    sanitize_python_executable_env(
        env,
        argv=["/real/python", "--flag"],
        base_executable="/real/python",
        exec_fn=lambda cmd, args, exec_env: calls.append((cmd, args, exec_env)),
    )
    assert calls[0][1] == ["/real/python", "--flag"]
    # venv 形态（ADR-788）：VIRTUAL_ENV 在时重启走
    # venv 解释器而非宿主 base（走 base 丢 site-
    # packages）；值恰等于 venv 解释器视为正确不动
    venv_bin = tmp_path / "venv" / "bin"
    venv_bin.mkdir(parents=True)
    venv_python = venv_bin / "python"
    venv_python.write_text("", encoding="utf-8")
    env = {"PYTHONEXECUTABLE": "/bin/false", "VIRTUAL_ENV": str(tmp_path / "venv")}
    calls.clear()
    sanitize_python_executable_env(
        env,
        argv=["main.py"],
        base_executable="/real/python",
        exec_fn=lambda cmd, args, exec_env: calls.append((cmd, args, exec_env)),
    )
    assert calls[0][0] == str(venv_python)
    assert calls[0][1] == [str(venv_python), "main.py"]
    env = {
        "PYTHONEXECUTABLE": str(venv_python),
        "VIRTUAL_ENV": str(tmp_path / "venv"),
    }
    assert sanitize_python_executable_env(env, base_executable="/real/python") == ()
    assert env["PYTHONEXECUTABLE"] == str(venv_python)
    # 逃生开关整段跳过、逐字不动
    env = {"PYTHONEXECUTABLE": "/bin/false", "TYPETYPE_KEEP_PYTHONEXECUTABLE": "1"}
    assert sanitize_python_executable_env(env, base_executable="/real/python") == ()
    assert env["PYTHONEXECUTABLE"] == "/bin/false"
    # 已重启过仍不一致 / 形态无法重构 / exec 失败：删变量明说降级、不再重启
    for env, argv, exec_fn in (
        (
            {
                "PYTHONEXECUTABLE": "/bin/false",
                "TYPETYPE_PYTHONEXECUTABLE_REEXEC": "1",
            },
            ["main.py"],
            None,
        ),
        ({"PYTHONEXECUTABLE": "/bin/false"}, ["-c"], None),
        ({"PYTHONEXECUTABLE": "/bin/false"}, ["main.py"], _raise_os_error),
    ):
        warnings = sanitize_python_executable_env(
            env,
            argv=argv,
            base_executable="/real/python",
            exec_fn=exec_fn,
        )
        assert "PYTHONEXECUTABLE" not in env
        assert (
            warnings
            and "PYTHONEXECUTABLE" in warnings[0]
            or "自动重启失败" in (warnings[-1])
        )


def _raise_os_error(cmd: str, args: list, exec_env: dict) -> None:
    raise OSError("exec denied")


def test_python_executable_env_launch_and_escape_hatch(tmp_path: Path) -> None:
    """ADR-784：PYTHONEXECUTABLE=/bin/false 时警告自重启播满；逃生开关原样崩。"""
    import os
    import sys as _sys

    if _sys.platform.startswith("win"):
        # Windows 上 PYTHONEXECUTABLE=/bin/false 让解释器按 /bin
        # 推前缀、进 main 前就找不到标准库，产品守卫无从介入；
        # 判定逻辑由 matrix 用例三平台覆盖（ADR-893）
        return
    import shutil
    import subprocess
    import sys
    import time

    def launch(name: str, extra_env=None, argv=()):
        home = tmp_path / name
        home.mkdir()
        (home / "run").mkdir()
        work = tmp_path / f"{name}-work"
        work.mkdir()
        env = {
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / ".local" / "share"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(home / "run"),
            "QT_QPA_PLATFORM": "offscreen",
            "PYTHONEXECUTABLE": "/bin/false",
            **(extra_env or {}),
        }
        err_file = tmp_path / f"{name}-stderr.txt"
        out_file = tmp_path / f"{name}-stdout.txt"
        with (
            err_file.open("w", encoding="utf-8") as err_handle,
            out_file.open("w", encoding="utf-8") as out_handle,
        ):
            proc = subprocess.Popen(
                [sys.executable, str(ROOT / "main.py"), *argv],
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out_handle,
                stderr=err_handle,
            )
            try:
                deadline = time.monotonic() + 60
                seeded = 0
                settled = _full_and_settled()
                while time.monotonic() < deadline:
                    seeded = _seeded_count(home)
                    if settled(seeded) and proc.poll() is None:
                        break
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
                text = err_file.read_text(encoding="utf-8", errors="replace")
                out_text = out_file.read_text(encoding="utf-8", errors="replace")
                seeded = _seeded_count(home)
                shutil.rmtree(home, ignore_errors=True)
                return proc, seeded, text, out_text
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=30)

    # 不一致值：剔除自重启、警告明说、播满存活
    proc, seeded, text, _out = launch("bad")
    assert seeded >= _SEEDED_FULL
    assert "PYTHONEXECUTABLE='/bin/false'" in text
    assert "TYPETYPE_KEEP_PYTHONEXECUTABLE=1" in text
    assert "Traceback" not in text
    # 恰等于真实解释器：逐字不动、不警告、播满
    proc, seeded, text, _out = launch("exact", {"PYTHONEXECUTABLE": sys.executable})
    assert seeded >= _SEEDED_FULL
    assert "PYTHONEXECUTABLE" not in text
    # 逃生开关：不剔除不警告，venv 前缀丢失原样崩
    proc, seeded, text, _out = launch("keep", {"TYPETYPE_KEEP_PYTHONEXECUTABLE": "1"})
    assert proc.returncode == 1
    assert "与真实解释器不一致" not in text
    # --help：预检在 CLI 判定之前，警告走 stderr，帮助照常退出 0
    proc, seeded, text, out_text = launch("help", argv=("--help",))
    assert proc.returncode == 0
    assert "用法" in out_text
    assert "PYTHONEXECUTABLE='/bin/false'" in text
    # 接线顺序：净化在链接器自重启与 worker 分发之前，bootstrap 不改宿主
    main_text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert main_text.index("sanitize_python_executable_env()") < main_text.index(
        "sanitize_dynamic_linker_env()"
    )
    assert main_text.index("sanitize_python_executable_env()") < main_text.index(
        "_dispatch_worker(sys.argv)"
    )
    bootstrap_text = main_text[main_text.index("def bootstrap(") :]
    assert "sanitize_python_executable_env" not in bootstrap_text
