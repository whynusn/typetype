"""字符统计离线快照同步 CLI（Phase 6-part1，见 ADR-131）。

用法：
    uv run python scripts/char_stats_sync.py export [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py export --delta [--no-mark-synced] [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py import --file FILE [--db PATH] [--dry-run] [--backup-to FILE]
    uv run python scripts/char_stats_sync.py restore --file FILE [--db PATH]
    uv run python scripts/char_stats_sync.py report [--db PATH] [--out FILE] [--top-n N] [--min-count N]
    uv run python scripts/char_stats_sync.py daily [--db PATH] [--out FILE] [--start YYYY-MM-DD] [--end YYYY-MM-DD]
    uv run python scripts/char_stats_sync.py daily-ranking [--db PATH] [--out FILE] [--day YYYY-MM-DD] [--top-n N] [--min-count N]

说明：
- 不依赖服务器、不启动 UI、不 import Qt：导出本机字符统计库为
  快照 JSON，拿到另一台设备上 import 即可合并（max 语义、幂等）。
- --db 缺省为本机字符统计库（src/backend/config/app_paths
  char_stats_db_path）；--out 缺省写 stdout。
- import 先整包校验再写盘：文件非法、版本不符、条目非法时
  返回码 2 且不写库；成功时在 stdout 打印合并报告 JSON。
- export --delta（Phase 6-part2，见 ADR-132；两段提交见 ADR-136）：
  只导出 is_dirty=1 的行，缺省在写盘成功后才推进水位（标已
  同步）；写盘失败返回码 2 且水位不动。--no-mark-synced 只预览
  不推进水位。import 对 full / delta 一视同仁，合并行经
  save_batch 自动标脏，可继续向第三台设备传播。
- import --dry-run / --backup-to 与 restore（Phase 6-part3，见 ADR-133）：
  干跑只算合并预览不写盘；导入前可把当前全库备份为全量快照
  （备份写失败则取消导入）；restore 从全量快照整表替换恢复，
  增量快照拒绝恢复（会误删非增量行）。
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
from src.backend.domain.services.char_daily_report import (  # noqa: E402
    build_daily_char_ranking,
    build_daily_totals,
    check_day_range,
)
from src.backend.domain.services.char_stats_report import (  # noqa: E402
    build_char_stats_report,
)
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
            # 两段提交（Phase 7-part2，见 ADR-136）：先写盘、写盘
            # 成功后才推进水位。写盘失败（返回码 2）时水位不动，
            # 脏行仍在，下次增量导出会再次含它们，不会丢增量。
            # 旧顺序（先标水位、后写盘）在写盘失败时丢增量，勿恢复。
            dirty = repo.get_dirty()
            exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            payload = snapshot_to_dict(dirty, exported_at=exported_at, kind="delta")
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            try:
                if args.out:
                    Path(args.out).write_text(text + "\n", encoding="utf-8")
                else:
                    print(text)
            except OSError as exc:
                print(f"错误：无法写入快照：{exc}，水位未推进", file=sys.stderr)
                return 2
            if not args.no_mark_synced and dirty:
                repo.mark_synced([stat.char for stat in dirty], exported_at)
        else:
            payload = snapshot_to_dict(repo.get_all())
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            if args.out:
                Path(args.out).write_text(text + "\n", encoding="utf-8")
            else:
                print(text)
    finally:
        repo.close()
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
    if args.dry_run and args.backup_to:
        print("错误：--dry-run 与 --backup-to 不能同用", file=sys.stderr)
        return 2
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        if args.dry_run:
            # 干跑：只算合并结果，不 save、不改水位、不写盘。
            existing = repo.get_batch([stat.char for stat in incoming])
            _affected, report = merge_stats(existing, incoming)
            before = {stat.char: stat for stat in existing}
            changed_chars = sorted(
                stat.char
                for stat in _affected
                if stat.char not in before or before[stat.char] != stat
            )
            print(
                json.dumps(
                    {**report, "changed_chars": changed_chars}, ensure_ascii=False
                )
            )
            return 0
        if args.backup_to:
            # 先备份当前全库再合并：备份写失败则放弃导入，库严格不变。
            # 备份复用全量快照格式，可直接作 restore 的输入。
            try:
                backup = snapshot_to_dict(repo.get_all())
                Path(args.backup_to).write_text(
                    json.dumps(backup, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            except OSError as exc:
                print(
                    f"错误：无法写入备份文件 {args.backup_to}：{exc}，导入已取消",
                    file=sys.stderr,
                )
                return 2
        existing = repo.get_batch([stat.char for stat in incoming])
        affected, report = merge_stats(existing, incoming)
        if affected:
            repo.save_batch(affected)
    finally:
        repo.close()
    print(json.dumps(report, ensure_ascii=False))
    return 0


def _cmd_restore(args: argparse.Namespace) -> int:
    # 先读文件、整包校验，再开库：非法快照零写盘；增量快照拒绝恢复
    # （用局部包整表替换会误删全部非增量行，见 ADR-133）。
    try:
        with Path(args.file).open(encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：无法读取快照文件 {args.file}：{exc}", file=sys.stderr)
        return 2
    if not isinstance(raw, dict) or raw.get("kind", "full") != "full":
        kind = raw.get("kind") if isinstance(raw, dict) else type(raw).__name__
        print(
            f"错误：恢复只接受全量快照，当前 kind={kind!r}",
            file=sys.stderr,
        )
        return 2
    try:
        incoming = snapshot_from_dict(raw)
    except ValueError as exc:
        print(f"错误：快照校验失败：{exc}", file=sys.stderr)
        return 2
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        repo.replace_all(incoming)
    finally:
        repo.close()
    print(json.dumps({"restored": len(incoming)}, ensure_ascii=False))
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    """report 子命令（Phase 8-part1，见 ADR-139）：只读生成报告。

    参数非法（top_n / min_count < 1）或输出写失败时返回码 2，
    且不写盘、不改库——先算出报告再写输出，写失败时文件不产生
    半成品（写文件本身失败则文件可能已部分写入属 OS 层行为，
    但库严格不变；调用方应以返回码为准）。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        try:
            report = build_char_stats_report(
                repo.get_all(), top_n=args.top_n, min_count=args.min_count
            )
        except ValueError as exc:
            print(f"错误：报告参数非法：{exc}", file=sys.stderr)
            return 2
        text = json.dumps(report, ensure_ascii=False, indent=2)
        try:
            if args.out:
                Path(args.out).write_text(text + "\n", encoding="utf-8")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入报告：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    return 0


def _cmd_daily(args: argparse.Namespace) -> int:
    """daily 子命令（Phase 9-part1，见 ADR-153）：按天汇总总量。

    只读：init_db 仅在库缺日表时补建表（幂等），不改累计表、
    不改快照、不推进水位。--start / --end 缺省时取全部有记录
    的天（起止取库中最小 / 最大 day，无记录时输出空列表）；
    只给一端时另一端取同侧极值；日期非法或 start > end 时
    返回码 2，写失败同样返回码 2。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        if args.start is None and args.end is None:
            rows = repo.get_daily_range("0000-01-01", "9999-12-31")
        elif args.start is not None and args.end is not None:
            # 双端齐给时先校验：空库也不得绕过 start > end 的拒绝。
            try:
                start, end = check_day_range(args.start, args.end)
            except ValueError as exc:
                print(f"错误：日期参数非法：{exc}", file=sys.stderr)
                return 2
            rows = repo.get_daily_range(start, end)
        else:
            all_rows = repo.get_daily_range("0000-01-01", "9999-12-31")
            days = sorted({row.day for row in all_rows})
            if not days:
                rows = []
            else:
                start = args.start or days[0]
                end = args.end or days[-1]
                try:
                    start, end = check_day_range(start, end)
                except ValueError as exc:
                    print(f"错误：日期参数非法：{exc}", file=sys.stderr)
                    return 2
                rows = repo.get_daily_range(start, end)
        totals = build_daily_totals(rows)
        text = json.dumps(totals, ensure_ascii=False, indent=2)
        try:
            if args.out:
                Path(args.out).write_text(text + "\n", encoding="utf-8")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入日汇总：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    return 0


def _cmd_daily_ranking(args: argparse.Namespace) -> int:
    """daily-ranking 子命令（Phase 9-part3，见 ADR-155）：某日单字榜单。

    只读：init_db 仅在库缺日表时补建表（幂等），不改累计表、
    不改快照、不推进水位。--day 缺省为今天（本地日期）；日期、
    top_n 或 min_count 非法、写失败时返回码 2。无记录的某日
    不是错误：输出该日的空榜结构（totals 全 0、三榜与分桶全空）。
    """
    from datetime import date as _date

    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        day = args.day or _date.today().isoformat()
        try:
            ranking = build_daily_char_ranking(
                repo.get_daily_range(day, day),
                day,
                top_n=args.top_n,
                min_count=args.min_count,
            )
        except ValueError as exc:
            print(f"错误：单字榜单参数非法：{exc}", file=sys.stderr)
            return 2
        text = json.dumps(ranking, ensure_ascii=False, indent=2)
        try:
            if args.out:
                Path(args.out).write_text(text + "\n", encoding="utf-8")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入单字榜单：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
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
    importer.add_argument(
        "--dry-run",
        action="store_true",
        help="干跑：只打印合并预览（报告 + changed_chars），不写盘",
    )
    importer.add_argument(
        "--backup-to",
        default=None,
        help="导入前把当前全库备份为全量快照写入该文件（写失败则取消导入）",
    )
    importer.set_defaults(func=_cmd_import)
    restorer = sub.add_parser(
        "restore", help="从全量快照恢复整库（整表替换，不是合并）"
    )
    restorer.add_argument("--file", required=True, help="全量快照 JSON 文件")
    restorer.add_argument("--db", default=_default_db(), help="字符统计库路径")
    restorer.set_defaults(func=_cmd_restore)
    reporter = sub.add_parser(
        "report", help="生成本地学习分析报告 JSON（只读，不改库）"
    )
    reporter.add_argument("--db", default=_default_db(), help="字符统计库路径")
    reporter.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    reporter.add_argument(
        "--top-n", type=int, default=10, help="每榜单最多条目数（缺省 10）"
    )
    reporter.add_argument(
        "--min-count",
        type=int,
        default=5,
        help="进榜/进分桶的最少练习次数（缺省 5，防单样本噪声）",
    )
    reporter.set_defaults(func=_cmd_report)
    daily = sub.add_parser("daily", help="按天汇总字符统计总量 JSON（只读，不改库）")
    daily.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    daily.add_argument(
        "--start", default=None, help="起始日期 YYYY-MM-DD（缺省为最早记录日）"
    )
    daily.add_argument(
        "--end", default=None, help="结束日期 YYYY-MM-DD（缺省为最晚记录日）"
    )
    daily.set_defaults(func=_cmd_daily)
    ranking = sub.add_parser("daily-ranking", help="某日单字榜单 JSON（只读，不改库）")
    ranking.add_argument("--db", default=_default_db(), help="字符统计库路径")
    ranking.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    ranking.add_argument("--day", default=None, help="日期 YYYY-MM-DD（缺省为今天）")
    ranking.add_argument(
        "--top-n", type=int, default=10, help="每榜单最多条目数（缺省 10）"
    )
    ranking.add_argument(
        "--min-count",
        type=int,
        default=5,
        help="进榜/进分桶的最少练习次数（缺省 5，防单样本噪声）",
    )
    ranking.set_defaults(func=_cmd_daily_ranking)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
