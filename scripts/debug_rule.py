"""OTT Repo L1 声明式规则调试工具。

用法：
    uv run python scripts/debug_rule.py --rule-file rule.json [--max-pages 3]
    uv run python scripts/debug_rule.py --rule-json '{"request":{...}, "extract":{...}}'

功能：
    1. 从文件或 CLI 参数加载 rule JSON
    2. 实例化 OttRuleInterpreter
    3. 执行 list_entries
    4. 打印每条 entry 的 entry_id / title / char_count / content 前 80 字
    5. 打印错误（URL 校验失败、提取失败、网络错误）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

# 让脚本能从项目根导入 src 包
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.backend.utils.safe_json import bounded_json_load, bounded_json_loads  # noqa: E402


def load_rule(args: argparse.Namespace) -> tuple[dict, str]:
    """从 --rule-file 或 --rule-json 加载规则。"""
    if args.rule_file and args.rule_json:
        # ADR-730：两者同给不许静默以文件为准。
        print("错误：--rule-file 与 --rule-json 只能选一", file=sys.stderr)
        sys.exit(1)
    if args.rule_file:
        path = Path(args.rule_file)
        if not path.is_file():
            print(f"错误：文件不存在 {path}", file=sys.stderr)
            sys.exit(1)
        try:
            with path.open(encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (OSError, ValueError) as exc:
            print(f"错误：规则文件读不了/JSON 非法 {path}: {exc}", file=sys.stderr)
            sys.exit(1)
        if not isinstance(data, dict):
            print(f"错误：{path} 的规则必须是 JSON 对象", file=sys.stderr)
            sys.exit(1)
        # 支持两种格式：直接 rule 对象，或包含 rule + rule_id 的 source 对象
        if "rule" in data and isinstance(data["rule"], dict):
            rule = data["rule"]
            rule_id = data.get("rule_id", path.stem)
            if not isinstance(rule_id, str) or not rule_id.strip():
                print("错误：rule_id 必须是非空字符串", file=sys.stderr)
                sys.exit(1)
        else:
            rule = data
            rule_id = path.stem
        return rule, rule_id

    if args.rule_json:
        try:
            data = bounded_json_loads(args.rule_json)
        except ValueError as exc:
            print(f"错误：--rule-json JSON 非法: {exc}", file=sys.stderr)
            sys.exit(1)
        if not isinstance(data, dict):
            print("错误：--rule-json 的规则必须是 JSON 对象", file=sys.stderr)
            sys.exit(1)
        if "rule" in data and isinstance(data["rule"], dict):
            rule_id = data.get("rule_id", "cli-rule")
            if not isinstance(rule_id, str) or not rule_id.strip():
                print("错误：rule_id 必须是非空字符串", file=sys.stderr)
                sys.exit(1)
            return data["rule"], rule_id
        return data, "cli-rule"

    print("错误：必须指定 --rule-file 或 --rule-json", file=sys.stderr)
    sys.exit(1)


def _ensure_utf8_stdio() -> None:
    """stdout/stderr 切 UTF-8：非 UTF-8 locale（Windows cp1252/C）下中文 print 不崩（ADR-649）。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def _positive_int(value: str) -> int:
    # ADR-730：负数/零上限此前照跑并以「未抓到」exit 0 收尾。
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"不是整数: {value}") from None
    if number <= 0:
        raise argparse.ArgumentTypeError(f"必须为正整数: {value}")
    return number


def main() -> None:
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(description="OTT Repo L1 规则调试工具")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--rule-file", help="rule JSON 文件路径")
    group.add_argument("--rule-json", help="rule JSON 字符串")
    parser.add_argument(
        "--max-pages", type=_positive_int, default=3, help="最大分页数（默认 3）"
    )
    parser.add_argument(
        "--max-bytes",
        type=_positive_int,
        default=1_048_576,
        help="单页最大字节（默认 1MB）",
    )
    args = parser.parse_args()

    rule, rule_id = load_rule(args)

    print(f"rule_id: {rule_id}")
    print(f"request: {rule.get('request', {})}")
    print(f"extract: {rule.get('extract', {})}")
    print(f"transform: {rule.get('transform', [])}")
    print(f"pagination: {rule.get('pagination', {})}")
    print("-" * 60)

    from src.backend.integration.ott_rule_interpreter import OttRuleInterpreter

    with httpx.Client(timeout=10.0, trust_env=False) as client:
        interpreter = OttRuleInterpreter(client, max_bytes=args.max_bytes)
        entries = interpreter.list_entries(rule, rule_id, max_pages=args.max_pages)

    if not entries:
        print("未抓到任何条目。可能原因：")
        print("  - URL 校验失败（file:/环回/私有地址被拒绝）")
        print("  - 网络请求失败")
        print("  - extract 规则未匹配到任何字段")
        request = rule.get("request")
        url = request.get("url", "N/A") if isinstance(request, dict) else "N/A"
        print(f"  - 首条请求 URL: {url}")
        # ADR-730：一条没抓到是调试失败，不许 exit 0。
        sys.exit(1)

    print(f"抓到 {len(entries)} 条：\n")
    for i, entry in enumerate(entries, 1):
        content = entry.get("content")
        content_preview = (content if isinstance(content, str) else "")[:80].replace(
            "\n", " "
        )
        print(f"[{i}] entry_id={entry.get('entry_id', '')}")
        print(f"    title={entry.get('title', '')!r}")
        print(f"    char_count={entry.get('char_count', 0)}")
        print(f"    authority={entry.get('authority', '')}")
        print(f"    content={content_preview!r}")
        print()


if __name__ == "__main__":
    main()
