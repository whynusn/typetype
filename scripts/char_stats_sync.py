"""字符统计离线快照同步 CLI（Phase 6-part1，见 ADR-131）。

用法：
    uv run python scripts/char_stats_sync.py export [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py export --delta [--no-mark-synced] [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py import --file FILE [--db PATH]

说明：
- 不依赖服务器、不启动 UI、不 import Qt：导出本机字符统计库为
  快照 JSON，拿到另一台设备上 import 即可合并（max 语义、幂等）。
- --db 缺省为本机字符统计库（src/backend/config/app_paths
  char_stats_db_path）；--out 缺省写 stdout。
- import 先整包校验再写盘：文件非法、版本不符、条目非法时
  返回码 2 且不写库；成功时在 stdout 打印合并报告 JSON。
- export --delta（Phase 6-part2，见 ADR-132）：只导出 is_dirty=1
  的行，缺省同时推进水位（标已同步）；--no-mark-synced 只预览
  不推进水位。import 对 full / delta 一视同仁，合并行经
  save_batch 自动标脏，可继续向第三台设备传播。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# 让脚本能从项目根导入 src 包
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.backend.config.app_paths import char_stats_db_path  # noqa: E402
from src.backend.domain.services.char_stats_sync import (  # noqa: E402
    merge_stats,
    snapshot_from_dict,
    snapshot_to_dict,
)
from src.backend.integration.sqlite_char_stats_repository import (  # noqa: E402
    SqliteCharStatsRepository,
)


def _default_db() -> str:
    return str(char_stats_db_path())


def _cmd_export(args: argparse.Namespace) -> int:
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        if args.delta:
            dirty = repo.get_dirty()
            exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            payload = snapshot_to_dict(dirty, exported_at=exported_at, kind="delta")
            if not args.no_mark_synced and dirty:
                repo.mark_synced([stat.char for stat in dirty], exported_at)
        else:
            payload = snapshot_to_dict(repo.get_all())
    finally:
        repo.close()
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    # 先读文件、整包校验，再开库：非法快照零写盘。
    try:
        with Path(args.file).open(encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：无法读取快照文件 {args.file}：{exc}", file=sys.stderr)
        return 2
    try:
        incoming = snapshot_from_dict(raw)
    except ValueError as exc:
        print(f"错误：快照校验失败：{exc}", file=sys.stderr)
        return 2
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        existing = repo.get_batch([stat.char for stat in incoming])
        affected, report = merge_stats(existing, incoming)
        if affected:
            repo.save_batch(affected)
    finally:
        repo.close()
    print(json.dumps(report, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="字符统计离线快照同步")
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export", help="导出字符统计快照 JSON")
    export.add_argument("--db", default=_default_db(), help="字符统计库路径")
    export.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    export.add_argument(
        "--delta", action="store_true", help="只导出自上次同步以来变更的行（增量快照）"
    )
    export.add_argument(
        "--no-mark-synced",
        action="store_true",
        help="增量导出时不推进同步水位（可重复导出同一增量）",
    )
    export.set_defaults(func=_cmd_export)
    importer = sub.add_parser("import", help="导入快照 JSON 并合并")
    importer.add_argument("--file", required=True, help="快照 JSON 文件")
    importer.add_argument("--db", default=_default_db(), help="字符统计库路径")
    importer.set_defaults(func=_cmd_import)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
