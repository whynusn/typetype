"""OTA 清单发布单调守卫（ADR-737）。

用法：
    python scripts/guard_manifest_publish.py \
        --existing <main 上现 version.json，可不存在> \
        --new <本次生成的 version.json>

口径：新清单版本必须 >= 现清单版本才放行（相等放行，同 tag
重跑修复资产哈希）；现清单版本更高则退出 1——热修复旧版 tag
或两个 release 并行时旧版后完成，都会把 main 上的 OTA 清单
降级，旧版用户被引向旧版本、新版清单被静默覆盖。确需回滚
清单时手动提交 main，不走发布流水线。

现清单不存在或不可解析（坏 JSON / 无 version）时放行并警告：
客户端本就用不了坏清单，本次发布即修复。新清单不可解析则
退出 1（生成侧出问题，不得发布）。版本比较与客户端共用
``src/backend/utils/version_compare.py`` 单点。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.backend.utils.safe_json import bounded_json_loads  # noqa: E402
from src.backend.utils.version_compare import version_gt  # noqa: E402


def _ensure_utf8_stdio() -> None:
    """stdout/stderr 切 UTF-8：非 UTF-8 locale 下中文 print 不崩（ADR-649）。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def _manifest_version(path: Path) -> str | None:
    """读清单 version 字段；文件不存在/不可解析返回 None。"""
    try:
        data = bounded_json_loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    version = data.get("version")
    return version if isinstance(version, str) and version.strip() else None


def check(existing: Path, new: Path) -> int:
    """返回进程退出码：0 放行，1 拦截。"""
    new_version = _manifest_version(new)
    if new_version is None:
        print(f"错误：新清单 {new} 不可解析或缺 version，拒绝发布", file=sys.stderr)
        return 1
    if not existing.exists():
        print(f"现清单不存在，首次发布 {new_version}")
        return 0
    existing_version = _manifest_version(existing)
    if existing_version is None:
        print(f"警告：现清单不可解析，本次发布 {new_version} 即修复，放行")
        return 0
    if version_gt(existing_version, new_version):
        print(
            f"错误：现清单版本 {existing_version} 高于新清单 {new_version}，"
            "发布会降级 OTA 清单，拒绝。确需回滚请手动提交 main。",
            file=sys.stderr,
        )
        return 1
    print(f"清单单调检查通过：{existing_version} -> {new_version}")
    return 0


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(description="OTA 清单发布单调守卫")
    parser.add_argument("--existing", required=True, help="main 上现 version.json")
    parser.add_argument("--new", required=True, help="本次生成的 version.json")
    args = parser.parse_args(argv)
    return check(Path(args.existing), Path(args.new))


if __name__ == "__main__":
    sys.exit(main())
