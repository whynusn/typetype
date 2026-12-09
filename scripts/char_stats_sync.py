"""字符统计离线快照同步 CLI（Phase 6-part1，见 ADR-131）。

用法：
    uv run python scripts/char_stats_sync.py export [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py export --delta [--no-mark-synced] [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py import --file FILE [--db PATH] [--dry-run] [--backup-to FILE]
    uv run python scripts/char_stats_sync.py restore --file FILE [--db PATH] [--backup-to FILE]
    uv run python scripts/char_stats_sync.py report [--db PATH] [--out FILE] [--top-n N] [--min-count N]
    uv run python scripts/char_stats_sync.py daily [--db PATH] [--out FILE] [--start YYYY-MM-DD] [--end YYYY-MM-DD]
    uv run python scripts/char_stats_sync.py daily-ranking [--db PATH] [--out FILE] [--day YYYY-MM-DD] [--top-n N] [--min-count N]
    uv run python scripts/char_stats_sync.py daily-export [--db PATH] [--out FILE] [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--guarded] [--allow-overlap]
    uv run python scripts/char_stats_sync.py daily-export-ledger [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py daily-import --file FILE [--db PATH] [--dry-run] [--backup-to FILE]
    uv run python scripts/char_stats_sync.py daily-restore --file FILE [--db PATH]
    uv run python scripts/char_stats_sync.py daily-import-receipts [--db PATH] [--out FILE]
    uv run python scripts/char_stats_sync.py daily-delete --start DAY --end DAY [--db PATH] [--dry-run] [--backup-to FILE]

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
  增量快照拒绝恢复（会误删非增量行）。restore 亦有 --backup-to
  （Phase 20-part1，见 ADR-182）：整表替换前先把当前全库备份
  为全量快照，备份写失败则取消恢复、库严格不变，备份文件
  本身可再作 restore 的输入。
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
from src.backend.utils.safe_json import bounded_json_load  # noqa: E402
from src.backend.domain.services.char_daily_report import (  # noqa: E402
    build_daily_char_history,
    build_daily_char_ranking,
    build_daily_range_comparison,
    build_daily_range_ranking,
    build_daily_range_summary,
    build_daily_totals,
    check_day_range,
)
from src.backend.domain.services.char_daily_export_ledger import (  # noqa: E402
    DailyExportLedgerEntry,
    find_overlapping_ranges,
)
from src.backend.domain.services.char_daily_transfer import (  # noqa: E402
    daily_detail_fingerprint,
    daily_detail_from_dict,
    daily_detail_to_dict,
    merge_daily_rows,
    receipt_overlap_days,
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
from src.backend.utils.atomic_write import atomic_write_text  # noqa: E402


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
                    atomic_write_text(Path(args.out), text + "\n")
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
            try:
                if args.out:
                    atomic_write_text(Path(args.out), text + "\n")
                else:
                    print(text)
            except OSError as exc:
                print(f"错误：无法写入快照：{exc}", file=sys.stderr)
                return 2
    finally:
        repo.close()
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    # 先读文件、整包校验，再开库：非法快照零写盘。
    try:
        with Path(args.file).open(encoding="utf-8") as f:
            raw = bounded_json_load(f)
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
                atomic_write_text(
                    Path(args.backup_to),
                    json.dumps(backup, ensure_ascii=False, indent=2) + "\n",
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
            raw = bounded_json_load(f)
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
        if getattr(args, "backup_to", None):
            # 整表替换前先备份当前全库（Phase 20-part1，见 ADR-182）：
            # 与 import --backup-to 同款语义——备份写失败则取消恢复，
            # 库严格不变；备份本身为全量快照，可再作 restore 的输入。
            try:
                backup = snapshot_to_dict(repo.get_all())
                atomic_write_text(
                    Path(args.backup_to),
                    json.dumps(backup, ensure_ascii=False, indent=2) + "\n",
                )
            except OSError as exc:
                print(
                    f"错误：无法写入备份文件 {args.backup_to}：{exc}，恢复已取消",
                    file=sys.stderr,
                )
                return 2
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
                atomic_write_text(Path(args.out), text + "\n")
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
                # 空库也不得绕过单端日期的校验（与双端齐给分支同款理由）：
                # 先校验给定的那一端，非法即拒绝，不静默出空汇总。
                for given in (args.start, args.end):
                    if given is not None:
                        try:
                            check_day_range(given, given)
                        except ValueError as exc:
                            print(f"错误：日期参数非法：{exc}", file=sys.stderr)
                            return 2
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
                atomic_write_text(Path(args.out), text + "\n")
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
                atomic_write_text(Path(args.out), text + "\n")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入单字榜单：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    return 0


def _cmd_daily_summary(args: argparse.Namespace) -> int:
    """daily-summary 子命令（Phase 25-part1，见 ADR-193）：区间汇总 JSON。

    只读：init_db 仅在库缺日表时补建表（幂等），不改累计表、
    不改快照、不推进水位。区间缺省语义与 daily / daily-export
    同款（复用 _resolve_daily_range：双端皆无取全部有记录的天、
    只给一端取同侧极值、无记录时以今天为两端出零汇总）；日期
    非法或写失败时返回码 2。汇总口径与 Service daily_range_summary
    同源（build_daily_range_summary），设置页 QML 入口属 part2 候选。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        resolved = _resolve_daily_range(repo, args.start, args.end)
        if resolved is None:
            return 2
        rows, start, end = resolved
        summary = build_daily_range_summary(rows, start, end)
        text = json.dumps(summary, ensure_ascii=False, indent=2)
        try:
            if args.out:
                atomic_write_text(Path(args.out), text + "\n")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入区间汇总：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    return 0


def _cmd_daily_range_ranking(args: argparse.Namespace) -> int:
    """daily-range-ranking 子命令（Phase 27-part1，见 ADR-198）：区间单字榜单 JSON。

    只读：init_db 仅在库缺日表时补建表（幂等），不改累计表、
    不改快照、不推进水位、不记账、不记回执。区间缺省语义与
    daily-summary 同款（复用 _resolve_daily_range）；日期、top_n
    或 min_count 非法、写失败时返回码 2 且不写输出文件。无记录
    的区间不是错误：输出该区间的空榜结构。榜单口径与 Service
    daily_range_ranking 同源（build_daily_range_ranking），设置页
    QML 入口属 part2 候选。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        resolved = _resolve_daily_range(repo, args.start, args.end)
        if resolved is None:
            return 2
        rows, start, end = resolved
        try:
            ranking = build_daily_range_ranking(
                rows, start, end, top_n=args.top_n, min_count=args.min_count
            )
        except ValueError as exc:
            print(f"错误：区间榜单参数非法：{exc}", file=sys.stderr)
            return 2
        text = json.dumps(ranking, ensure_ascii=False, indent=2)
        try:
            if args.out:
                atomic_write_text(Path(args.out), text + "\n")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入区间榜单：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    return 0


def _cmd_daily_range_comparison(args: argparse.Namespace) -> int:
    """daily-range-comparison 子命令（Phase 28-part1，见 ADR-201）：双区间对比 JSON。

    只读：init_db 仅在库缺日表时补建表（幂等），不改累计表、
    不改快照、不推进水位、不记账、不记回执。四个日期均为必填
    （对比无缺省语义：缺省取“全部有记录的天”无法定义第二区间），
    各自先校验为合法闭区间；top_n 或 min_count 非法、写失败时
    返回码 2 且不写输出文件。无记录的区间不是错误：输出该区间
    的空汇总与空变化榜。对比口径与 Service daily_range_comparison
    同源（build_daily_range_comparison），设置页 QML 入口属 part2
    候选。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        rows = repo.get_daily_range(
            min(args.base_start, args.compare_start),
            max(args.base_end, args.compare_end),
        )
        try:
            comparison = build_daily_range_comparison(
                rows,
                args.base_start,
                args.base_end,
                args.compare_start,
                args.compare_end,
                top_n=args.top_n,
                min_count=args.min_count,
            )
        except ValueError as exc:
            print(f"错误：区间对比参数非法：{exc}", file=sys.stderr)
            return 2
        text = json.dumps(comparison, ensure_ascii=False, indent=2)
        try:
            if args.out:
                atomic_write_text(Path(args.out), text + "\n")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入区间对比：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    return 0


def _cmd_daily_char_history(args: argparse.Namespace) -> int:
    """daily-char-history 子命令（Phase 29-part1，见 ADR-204）：某字逐日轨迹 JSON。

    只读：init_db 仅在库缺日表时补建表（幂等），不改累计表、
    不改快照、不推进水位、不记账、不记回执。三个参数均为必填
    （轨迹无缺省语义：缺省取“全部有记录的天”无法定义单字区间
    端点，且单字必须显式指定）；char 非单字、日期非法或写失败
    时返回码 2 且不写输出文件。无记录的区间不是错误：输出该字
    该区间的占位 series 与零 totals。轨迹口径与 Service
    daily_char_history 同源（build_daily_char_history），设置页
    QML 入口属 part2 候选。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        rows = repo.get_daily_range(args.start, args.end)
        try:
            history = build_daily_char_history(rows, args.char, args.start, args.end)
        except ValueError as exc:
            print(f"错误：单字轨迹参数非法：{exc}", file=sys.stderr)
            return 2
        text = json.dumps(history, ensure_ascii=False, indent=2)
        try:
            if args.out:
                atomic_write_text(Path(args.out), text + "\n")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入单字轨迹：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    return 0


def _resolve_daily_range(repo, start, end):
    """解析 daily-export 的区间：与 _cmd_daily 同款缺省语义。

    双端齐给时先校验（空库也不得绕过 start > end 的拒绝）；只给
    一端时另一端取同侧极值；双端皆无时取全部有记录的天；无记录
    时返回空行与空区间标记（调用方输出 entries 为空的合法载体，
    但 start_day / end_day 仍需合法值——无记录时用今天作两端，
    载体本身不含任何条目，指纹为固定空集指纹）。
    """
    from datetime import date as _date

    if start is not None and end is not None:
        try:
            start, end = check_day_range(start, end)
        except ValueError as exc:
            print(f"错误：日期参数非法：{exc}", file=sys.stderr)
            return None
        return repo.get_daily_range(start, end), start, end
    all_rows = repo.get_daily_range("0000-01-01", "9999-12-31")
    days = sorted({row.day for row in all_rows})
    if not days:
        # 空库也不得绕过单端日期的校验（与双端齐给分支同款理由）：
        # 先校验给定的那一端，非法即拒绝，不静默出空载体。
        for given in (start, end):
            if given is not None:
                try:
                    check_day_range(given, given)
                except ValueError as exc:
                    print(f"错误：日期参数非法：{exc}", file=sys.stderr)
                    return None
        today = _date.today().isoformat()
        return [], today, today
    start = start or days[0]
    end = end or days[-1]
    try:
        start, end = check_day_range(start, end)
    except ValueError as exc:
        print(f"错误：日期参数非法：{exc}", file=sys.stderr)
        return None
    return repo.get_daily_range(start, end), start, end


def _cmd_daily_export(args: argparse.Namespace) -> int:
    """daily-export 子命令（Phase 11-part1，见 ADR-162；守卫见 ADR-165）。

    缺省只读：init_db 仅在库缺表时补建表（幂等），不改日行、
    不推进水位、不记回执、不记账本。日期非法或写失败时返回码 2。
    --guarded（Phase 12-part1）：导出前查本机账本，区间与已记
    区间重叠时拒绝（返回码 2，不写输出文件、不记账）；--allow-overlap
    显式放行。写盘成功后才记账（两段提交同款理由），写盘失败
    不记账；空导出恒放行且不记账；stdout 输出时同样先写盘（打印
    成功）后记账——打印失败（BrokenPipe 等）不记账。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        resolved = _resolve_daily_range(repo, args.start, args.end)
        if resolved is None:
            return 2
        rows, start, end = resolved
        guarded = bool(getattr(args, "guarded", False))
        allow_overlap = bool(getattr(args, "allow_overlap", False))
        overlapping: list[dict] = []
        if guarded and rows:
            entries = [
                DailyExportLedgerEntry(
                    fingerprint=str(row["fingerprint"]),
                    start_day=str(row["start_day"]),
                    end_day=str(row["end_day"]),
                    row_count=int(row["row_count"]),
                    exported_at=str(row["exported_at"]),
                )
                for row in repo.list_daily_export_ledger()
            ]
            overlapping = [
                {
                    "fingerprint": entry.fingerprint,
                    "start_day": entry.start_day,
                    "end_day": entry.end_day,
                    "row_count": entry.row_count,
                    "exported_at": entry.exported_at,
                }
                for entry in find_overlapping_ranges(entries, start, end)
            ]
            if overlapping and not allow_overlap:
                print(
                    "错误：导出区间与本机账本中已导区间重叠，"
                    "为防止对方重复加法已拒绝导出；"
                    "确认无误后用 --allow-overlap 显式放行："
                    f"{json.dumps(overlapping, ensure_ascii=False)}",
                    file=sys.stderr,
                )
                return 2
        payload = daily_detail_to_dict(rows, start, end)
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        try:
            if args.out:
                atomic_write_text(Path(args.out), text + "\n")
            else:
                print(text)
        except OSError as exc:
            print(f"错误：无法写入按日明细：{exc}", file=sys.stderr)
            return 2
        if guarded and rows:
            repo.record_daily_export(
                daily_detail_fingerprint(rows),
                start,
                end,
                len(rows),
                payload["exported_at"],
            )
    finally:
        repo.close()
    return 0


def _emit_audit_payload(payload: dict, out: str | None, label: str) -> int:
    """审计视图输出：缺省 stdout（紧凑 JSON），--out 写盘。

    写盘格式与 daily / daily-ranking 等 --out 同款：indent=2 +
    末尾换行。写盘失败返回码 2 且不向 stdout 打印载荷；
    stdout 与写盘载荷为同一 dict（entries 行含完整指纹），
    与 QML 导出文件的 entries 部分同口径（QML 文件外层另含
    ledger_supported / receipt_supported 标记，CLI 不附带）。
    """
    if out:
        try:
            atomic_write_text(
                Path(out),
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            )
        except OSError as exc:
            print(f"错误：无法写入{label}：{exc}", file=sys.stderr)
            return 2
    else:
        print(json.dumps(payload, ensure_ascii=False))
    return 0


def _cmd_daily_export_ledger(args: argparse.Namespace) -> int:
    """daily-export-ledger 子命令（Phase 12-part1；--out 见 ADR-180）。

    只读：init_db 仅补建表。stdout 打印 {"entries": [...]} JSON，
    空账本打印空列表。日期与区间不作过滤——账本本身就是审计视图。
    --out 写盘时载荷与 stdout 相同、格式为 indent=2 + 末尾换行，
    写盘失败返回码 2 且不改库。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        return _emit_audit_payload(
            {"entries": repo.list_daily_export_ledger()},
            getattr(args, "out", None),
            "账本文件",
        )
    finally:
        repo.close()


def _cmd_daily_import_receipts(args: argparse.Namespace) -> int:
    """daily-import-receipts 子命令（Phase 19-part1，见 ADR-180）。

    只读：与 daily-export-ledger 同款语义，init_db 仅补建表。
    stdout 打印 {"entries": [...]} JSON，每行 fingerprint /
    imported_at / row_count，指纹为完整指纹（QML 回执卡缺省
    只展示前 12 位，CLI 不截断）；空回执表打印空列表。
    --out 写盘时载荷与 stdout 相同、格式为 indent=2 + 末尾换行，
    写盘失败返回码 2 且不改库、不记回执。
    """
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        return _emit_audit_payload(
            {"entries": repo.list_daily_import_receipts()},
            getattr(args, "out", None),
            "回执文件",
        )
    finally:
        repo.close()


def _cmd_daily_import(args: argparse.Namespace) -> int:
    """daily-import 子命令（Phase 11-part1，见 ADR-162）：按日明细求和导入。

    先读文件、整包校验，再开库：非法载体返回码 2 且零写盘。
    --dry-run 只打印合并预览（报告 + changed_rows + already_imported），
    不写库、不记回执。真实导入经仓库同一事务写库 + 记回执：
    已导入过的文件整包拒绝写入，报告 already_imported 且返回码 0
    （重复导入是成功的 no-op，不是错误，调用方以报告为准）。
    注意：加法导入不可逆——导错文件无法靠“再导一次”撤销，调用方
    导入前应先用 --dry-run 核对区间与 changed_rows，见 ADR-162。
    Phase 23-part1（见 ADR-188）：干跑报告另附 overlap_days /
    overlap_receipt_count（待导入天与既往回执区间的重叠预警，只
    提示、不拦截；已导入文件按 no-op 计、重叠字段置空）。
    --backup-to（Phase 20-part1，见 ADR-182）：真实导入前先把
    导入区间内的当前日行备份为按日明细载体（indent=2 + 末尾换行），
    备份写失败返回码 2 且不写库、不记回执；备份区间外的日行、
    回执与账本一律不动；--dry-run 与 --backup-to 不能同用
    （与 import 同款冲突语义）。备份是导入区间的“事前快照”，
    导错后用 daily-restore 把它写回该区间即可还原区间日行；
    恢复不碰回执——恢复后重导同一文件仍被回执挡为
    already_imported，不得把恢复说成“撤销导入”。
    """
    try:
        with Path(args.file).open(encoding="utf-8") as f:
            raw = bounded_json_load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：无法读取按日明细文件 {args.file}：{exc}", file=sys.stderr)
        return 2
    try:
        incoming = daily_detail_from_dict(raw)
    except ValueError as exc:
        print(f"错误：按日明细校验失败：{exc}", file=sys.stderr)
        return 2
    if args.dry_run and getattr(args, "backup_to", None):
        print("错误：--dry-run 与 --backup-to 不能同用", file=sys.stderr)
        return 2
    fingerprint = daily_detail_fingerprint(incoming)
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        already = repo.has_daily_import_receipt(fingerprint)
        # Phase 23-part1：重叠预警与 Service.preview_daily_import
        # 同款纯函数、同款 already 优先规则（已导入文件置空）。
        if already:
            overlap_days: list[str] = []
            overlap_receipt_count = 0
        else:
            intervals = [
                (str(row.get("start_day", "")), str(row.get("end_day", "")))
                for row in repo.list_daily_import_receipts()
                if isinstance(row, dict)
            ]
            overlap_days, overlap_receipt_count = receipt_overlap_days(
                sorted({stat.day for stat in incoming}), intervals
            )
        if not incoming:
            report = {
                "imported": 0,
                "new": 0,
                "merged": 0,
                "changed": 0,
                "already_imported": already,
                "applied_rows": 0,
                "receipt_guarded": True,
                "fingerprint": fingerprint,
                "changed_rows": [],
                "overlap_days": [],
                "overlap_receipt_count": 0,
            }
            print(json.dumps(report, ensure_ascii=False))
            return 0
        days = sorted({stat.day for stat in incoming})
        existing = repo.get_daily_range(days[0], days[-1])
        _affected, report = merge_daily_rows(existing, incoming)
        if already:
            report = {
                "imported": len(incoming),
                "new": 0,
                "merged": 0,
                "changed": 0,
            }
            changed_rows: list[str] = []
        else:
            existing_by_key = {(s.day, s.char): s for s in existing}
            changed_rows = []
            for stat in incoming:
                current = existing_by_key.get((stat.day, stat.char))
                if current is None:
                    changed_rows.append(f"{stat.day}:{stat.char}")
                    continue
                merged_copy = type(current)(
                    day=current.day,
                    char=current.char,
                    char_count=current.char_count,
                    error_char_count=current.error_char_count,
                    total_ms=current.total_ms,
                    min_ms=current.min_ms,
                    max_ms=current.max_ms,
                )
                merged_copy.add(stat)
                if (
                    merged_copy.char_count != current.char_count
                    or merged_copy.error_char_count != current.error_char_count
                    or merged_copy.total_ms != current.total_ms
                    or merged_copy.min_ms != current.min_ms
                    or merged_copy.max_ms != current.max_ms
                ):
                    changed_rows.append(f"{stat.day}:{stat.char}")
        if args.dry_run:
            print(
                json.dumps(
                    {
                        **report,
                        "already_imported": already,
                        "applied_rows": 0,
                        "receipt_guarded": True,
                        "fingerprint": fingerprint,
                        "changed_rows": sorted(changed_rows),
                        "overlap_days": overlap_days,
                        "overlap_receipt_count": overlap_receipt_count,
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        if already:
            print(
                json.dumps(
                    {
                        **report,
                        "already_imported": True,
                        "applied_rows": 0,
                        "receipt_guarded": True,
                        "fingerprint": fingerprint,
                        "changed_rows": [],
                        "overlap_days": [],
                        "overlap_receipt_count": 0,
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        if getattr(args, "backup_to", None):
            # 真实导入前先备份导入区间的当前日行（Phase 20-part1）：
            # 备份写失败则取消导入，库与回执严格不变；空导入与
            # already_imported 早已在上游返回，走到这里必有真实写盘。
            try:
                backup = daily_detail_to_dict(existing, days[0], days[-1])
                atomic_write_text(
                    Path(args.backup_to),
                    json.dumps(backup, ensure_ascii=False, indent=2) + "\n",
                )
            except OSError as exc:
                print(
                    f"错误：无法写入备份文件 {args.backup_to}：{exc}，导入已取消",
                    file=sys.stderr,
                )
                return 2
        applied = repo.apply_daily_import(
            incoming, fingerprint, datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        # apply 在回执已存在时返回 False；本函数已先查回执，applied
        # 为 False 只可能发生在并发导入竞态下，同样按 no-op 报告。
        print(
            json.dumps(
                {
                    **(
                        report
                        if applied
                        else {
                            "imported": len(incoming),
                            "new": 0,
                            "merged": 0,
                            "changed": 0,
                        }
                    ),
                    "already_imported": not applied,
                    "applied_rows": len(incoming) if applied else 0,
                    "receipt_guarded": True,
                    "fingerprint": fingerprint,
                    "changed_rows": sorted(changed_rows) if applied else [],
                    "overlap_days": overlap_days if applied else [],
                    "overlap_receipt_count": overlap_receipt_count if applied else 0,
                },
                ensure_ascii=False,
            )
        )
        return 0
    finally:
        repo.close()


def _cmd_daily_restore(args: argparse.Namespace) -> int:
    """daily-restore 子命令（Phase 20-part1，见 ADR-182）：按日区间恢复。

    先读文件、整包校验，再开库：非法载体返回码 2 且零写盘。
    载体即 daily-import --backup-to 产出的事前快照格式
    （kind="daily-detail"，与 daily-export 同款）：以载体声明区间
    为准，原子替换该区间的日行（删旧行 + 写载体行，同一事务；
    载体行集为空即清空该区间）。回执与账本一律不动：恢复只改
    日行，不删除“曾经导入过”的事实，恢复后重导同一文件仍被
    回执挡为 already_imported；累计快照表、同步水位一律不动。
    成功时 stdout 打印恢复报告 JSON。
    """
    try:
        with Path(args.file).open(encoding="utf-8") as f:
            raw = bounded_json_load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"错误：无法读取按日明细文件 {args.file}：{exc}", file=sys.stderr)
        return 2
    try:
        incoming = daily_detail_from_dict(raw)
    except ValueError as exc:
        print(f"错误：按日明细校验失败：{exc}", file=sys.stderr)
        return 2
    # from_dict 已校验 start_day / end_day 合法且 start <= end、
    # 全部条目落在区间内，此处直接取声明区间，不再二次校验。
    start_day = str(raw["start_day"])
    end_day = str(raw["end_day"])
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        try:
            repo.replace_daily_range(incoming, start_day, end_day)
        except ValueError as exc:
            print(f"错误：按日区间恢复失败：{exc}", file=sys.stderr)
            return 2
    finally:
        repo.close()
    print(
        json.dumps(
            {
                "restored": len(incoming),
                "start_day": start_day,
                "end_day": end_day,
                "row_count": len(incoming),
            },
            ensure_ascii=False,
        )
    )
    return 0


def _cmd_daily_delete(args: argparse.Namespace) -> int:
    """daily-delete 子命令（Phase 24-part1，见 ADR-190）：按日区间删除。

    先校验区间（非法返回码 2 且不开库、零写盘），再开库：--dry-run
    只打印删除预览（区间内现有行数与有记录的天，不写库）；真实删除
    先 flush 语义等价地读区间现行（CLI 无会话缓存，直接读库），经
    仓库 replace_daily_range([], start, end) 原子删区间旧行（复用
    Phase 20 底座，不新增删除 SQL）。--backup-to（与 --dry-run 不能
    同用）：删除前先把区间当前日行写为按日明细载体（indent=2 +
    末尾换行，空区间亦写空载体），备份写失败返回码 2 且不删库；
    备份文件本身可作 daily-restore 的输入，即删除可逆。回执与账本
    一律不动：删除不是撤销导入，删后重导同一文件仍被回执挡为
    already_imported；累计快照表与同步水位一律不动。
    成功时 stdout 打印删除报告 JSON。
    """
    try:
        start_day, end_day = check_day_range(args.start, args.end)
    except ValueError as exc:
        print(f"错误：按日删除区间非法：{exc}", file=sys.stderr)
        return 2
    if args.dry_run and getattr(args, "backup_to", None):
        print("错误：--dry-run 与 --backup-to 不能同用", file=sys.stderr)
        return 2
    repo = SqliteCharStatsRepository(db_path=args.db)
    try:
        repo.init_db()
        existing = repo.get_daily_range(start_day, end_day)
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "deleted": 0,
                        "start_day": start_day,
                        "end_day": end_day,
                        "existing_rows": len(existing),
                        "days_with_rows": sorted({stat.day for stat in existing}),
                        "dry_run": True,
                        "backup_to": None,
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        if getattr(args, "backup_to", None):
            try:
                backup = daily_detail_to_dict(existing, start_day, end_day)
                atomic_write_text(
                    Path(args.backup_to),
                    json.dumps(backup, ensure_ascii=False, indent=2) + "\n",
                )
            except OSError as exc:
                print(
                    f"错误：无法写入删除前备份文件 {args.backup_to}：{exc}，删除已取消",
                    file=sys.stderr,
                )
                return 2
        repo.replace_daily_range([], start_day, end_day)
    finally:
        repo.close()
    print(
        json.dumps(
            {
                "deleted": len(existing),
                "start_day": start_day,
                "end_day": end_day,
                "backup_to": getattr(args, "backup_to", None),
            },
            ensure_ascii=False,
        )
    )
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
    restorer.add_argument(
        "--backup-to",
        default=None,
        help="恢复前把当前全库备份为全量快照写入该文件（写失败则取消恢复）",
    )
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
    daily_summary = sub.add_parser(
        "daily-summary", help="按日明细区间汇总 JSON（只读，不改库）"
    )
    daily_summary.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily_summary.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    daily_summary.add_argument(
        "--start", default=None, help="起始日期 YYYY-MM-DD（缺省为最早记录日）"
    )
    daily_summary.add_argument(
        "--end", default=None, help="结束日期 YYYY-MM-DD（缺省为最晚记录日）"
    )
    daily_summary.set_defaults(func=_cmd_daily_summary)
    range_ranking = sub.add_parser(
        "daily-range-ranking", help="按日明细区间单字榜单 JSON（只读，不改库）"
    )
    range_ranking.add_argument("--db", default=_default_db(), help="字符统计库路径")
    range_ranking.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    range_ranking.add_argument(
        "--start", default=None, help="起始日期 YYYY-MM-DD（缺省为最早记录日）"
    )
    range_ranking.add_argument(
        "--end", default=None, help="结束日期 YYYY-MM-DD（缺省为最晚记录日）"
    )
    range_ranking.add_argument(
        "--top-n", type=int, default=10, help="每榜单最多条目数（缺省 10）"
    )
    range_ranking.add_argument(
        "--min-count",
        type=int,
        default=5,
        help="进榜/进分桶的最少练习次数（缺省 5，防单样本噪声）",
    )
    range_ranking.set_defaults(func=_cmd_daily_range_ranking)
    range_comparison = sub.add_parser(
        "daily-range-comparison", help="按日明细双区间对比 JSON（只读，不改库）"
    )
    range_comparison.add_argument("--db", default=_default_db(), help="字符统计库路径")
    range_comparison.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    range_comparison.add_argument(
        "--base-start", required=True, help="基准区间起始日期 YYYY-MM-DD"
    )
    range_comparison.add_argument(
        "--base-end", required=True, help="基准区间结束日期 YYYY-MM-DD"
    )
    range_comparison.add_argument(
        "--compare-start", required=True, help="对比区间起始日期 YYYY-MM-DD"
    )
    range_comparison.add_argument(
        "--compare-end", required=True, help="对比区间结束日期 YYYY-MM-DD"
    )
    range_comparison.add_argument(
        "--top-n", type=int, default=10, help="每变化榜最多条目数（缺省 10）"
    )
    range_comparison.add_argument(
        "--min-count",
        type=int,
        default=5,
        help="进变化榜的最少练习次数（两区间均须达标，缺省 5）",
    )
    range_comparison.set_defaults(func=_cmd_daily_range_comparison)
    char_history = sub.add_parser(
        "daily-char-history", help="某字按日明细逐日轨迹 JSON（只读，不改库）"
    )
    char_history.add_argument("--db", default=_default_db(), help="字符统计库路径")
    char_history.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    char_history.add_argument(
        "--char", required=True, help="要查轨迹的单字（恰好一个字符）"
    )
    char_history.add_argument("--start", required=True, help="起始日期 YYYY-MM-DD")
    char_history.add_argument("--end", required=True, help="结束日期 YYYY-MM-DD")
    char_history.set_defaults(func=_cmd_daily_char_history)
    daily_export = sub.add_parser(
        "daily-export", help="导出按日明细载体 JSON（只读，不改库）"
    )
    daily_export.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily_export.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    daily_export.add_argument(
        "--start", default=None, help="起始日期 YYYY-MM-DD（缺省为最早记录日）"
    )
    daily_export.add_argument(
        "--end", default=None, help="结束日期 YYYY-MM-DD（缺省为最晚记录日）"
    )
    daily_export.add_argument(
        "--guarded",
        action="store_true",
        help="守卫导出：区间与本机账本重叠时拒绝（Phase 12-part1），写盘成功后记账",
    )
    daily_export.add_argument(
        "--allow-overlap",
        action="store_true",
        help="与 --guarded 联用：显式放行重叠导出（同一指纹不重复记账）",
    )
    daily_export.set_defaults(func=_cmd_daily_export)
    daily_ledger = sub.add_parser(
        "daily-export-ledger", help="打印本机按日明细导出账本 JSON（只读）"
    )
    daily_ledger.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily_ledger.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    daily_ledger.set_defaults(func=_cmd_daily_export_ledger)
    daily_receipts = sub.add_parser(
        "daily-import-receipts", help="打印本机按日明细导入回执 JSON（只读）"
    )
    daily_receipts.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily_receipts.add_argument("--out", default=None, help="输出文件（缺省 stdout）")
    daily_receipts.set_defaults(func=_cmd_daily_import_receipts)
    daily_import = sub.add_parser("daily-import", help="导入按日明细载体并求和合并")
    daily_import.add_argument("--file", required=True, help="按日明细 JSON 文件")
    daily_import.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily_import.add_argument(
        "--dry-run",
        action="store_true",
        help="干跑：只打印合并预览，不写库、不记回执",
    )
    daily_import.add_argument(
        "--backup-to",
        default=None,
        help="导入前把导入区间的当前日行备份为按日明细载体写入该文件（写失败则取消导入；与 --dry-run 不能同用）",
    )
    daily_import.set_defaults(func=_cmd_daily_import)
    daily_restore = sub.add_parser(
        "daily-restore", help="用按日明细载体原子替换其声明区间的日行"
    )
    daily_restore.add_argument("--file", required=True, help="按日明细 JSON 文件")
    daily_restore.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily_restore.set_defaults(func=_cmd_daily_restore)
    daily_delete = sub.add_parser(
        "daily-delete", help="删除按日明细闭区间的日行（可先备份，见 ADR-190）"
    )
    daily_delete.add_argument("--start", required=True, help="起始日期 YYYY-MM-DD")
    daily_delete.add_argument("--end", required=True, help="结束日期 YYYY-MM-DD")
    daily_delete.add_argument("--db", default=_default_db(), help="字符统计库路径")
    daily_delete.add_argument(
        "--dry-run",
        action="store_true",
        help="干跑：只打印删除预览，不删库",
    )
    daily_delete.add_argument(
        "--backup-to",
        default=None,
        help="删除前把区间当前日行备份为按日明细载体写入该文件（写失败则取消删除；与 --dry-run 不能同用）",
    )
    daily_delete.set_defaults(func=_cmd_daily_delete)
    return parser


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


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
