"""Regenerate typetype docs/decisions/README.md ADR index (001..N) from ADR files.

Extraction rules (must reproduce the existing 001-016 rows exactly):
  - title:  `# ADR-NNN: <title>` (first H1)
  - status/date, in priority order:
    1. `<!-- 状态: S | 决策日期: D | ... -->`  -> status S, date D
    2. `<!-- 状态: S | 最后验证: D -->`       -> status S, date D (ADR-001..007)
    3. `> 日期：D ｜ 状态：S ｜ ...`          -> date D, status S (ADR-415..424)
  - status normalization: 已接受 -> accepted; anything else kept verbatim.

Usage:
  python3 scripts/regen_adr_index.py --check   # dry run: report diffs vs current index, exit 1 if any
  python3 scripts/regen_adr_index.py --apply   # rewrite the index table + freshness stamp

The script lives in the repo (``scripts/``) so CI can run ``--check`` as a
mechanical gate; it derives the repo root from its own location.
"""

import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# Fallback: allow explicit repo path as argv.
if "--repo" in sys.argv:
    REPO = Path(sys.argv[sys.argv.index("--repo") + 1])

DECISIONS = REPO / "docs" / "decisions"
README = DECISIONS / "README.md"
# 原子写单点（ADR-658）：按脚本自身位置找仓根导入，不受 --repo 影响
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.backend.utils.atomic_write import atomic_write_text  # noqa: E402

# 项目按 CST（Asia/Shanghai，UTC+8）记日期；本机系统时区是 UTC，date.today()
# 在 00:00–08:00 CST 会晚一天，故显式取 UTC+8 日期。
TODAY = datetime.now(timezone(timedelta(hours=8))).date().isoformat()

STATUS_MAP = {"已接受": "accepted"}


def parse_adr(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^# ADR-(\d+):\s*(.+?)\s*$", text, re.MULTILINE)
    assert m, f"no H1 in {path.name}"
    num, title = m.group(1), m.group(2)
    assert "|" not in title, f"title contains | in {path.name}"

    c1 = re.search(
        r"<!--\s*状态:\s*([^|]+?)\s*\|\s*决策日期:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", text
    )
    if c1:
        return (
            num,
            title,
            STATUS_MAP.get(c1.group(1).strip(), c1.group(1).strip()),
            c1.group(2),
        )
    c2 = re.search(
        r"<!--\s*状态:\s*([^|]+?)\s*\|\s*最后验证:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})", text
    )
    if c2:
        return (
            num,
            title,
            STATUS_MAP.get(c2.group(1).strip(), c2.group(1).strip()),
            c2.group(2),
        )
    c3 = re.search(
        r">\s*日期：\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*｜\s*状态：\s*([^｜\n]+)", text
    )
    if c3:
        return (
            num,
            title,
            STATUS_MAP.get(c3.group(2).strip(), c3.group(2).strip()),
            c3.group(1),
        )
    raise AssertionError(f"no status/date found in {path.name}")


def collect():
    files = sorted(DECISIONS.glob("[0-9]*.md"))
    rows = [parse_adr(f) for f in files]
    nums = [int(r[0]) for r in rows]
    assert nums == list(range(1, len(rows) + 1)), "ADR numbers not contiguous 001..N"
    assert len({r[0] for r in rows}) == len(rows), "duplicate ADR numbers"
    return rows, {r[0]: f for r, f in zip(rows, files)}


def render(rows, files_by_num):
    out = ["| 编号 | 标题 | 日期 | 状态 |", "|:---|:---|:---|:---|"]
    for num, title, status, date in rows:
        fname = files_by_num[num].name
        out.append(f"| {num} | [{title}](./{fname}) | {date} | {status} |")
    return out


def current_rows():
    text = README.read_text(encoding="utf-8")
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("| 编号 |"))
    end = start
    while end + 1 < len(lines) and lines[end + 1].startswith("|"):
        end += 1
    return lines, start, end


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


def main():
    _ensure_utf8_stdio()
    rows, files_by_num = collect()
    new_table = render(rows, files_by_num)
    lines, start, end = current_rows()
    old_table = lines[start : end + 1]
    diffs = [line for line in new_table if line not in old_table]
    print(f"ADRs parsed: {len(rows)} (001..{rows[-1][0]})")
    print(
        f"current index rows: {len(old_table) - 2}, new index rows: {len(new_table) - 2}"
    )
    print(
        f"rows 001-016 identical to existing: {old_table == new_table[: len(old_table)]}"
    )
    if "--check" in sys.argv:
        print(f"new/changed rows: {len(diffs)}")
        for d in diffs[:5]:
            print("  +", d)
        sys.exit(0 if old_table == new_table else 1)
    if "--apply" in sys.argv:
        # Existing rows may carry hand-shortened titles; only title text may differ.
        def cells(r):
            return [c.strip() for c in r.strip().strip("|").split("|")]

        for o, n in zip(old_table[2:], new_table[2 : 2 + len(old_table) - 2]):
            oc, nc = cells(o), cells(n)
            assert oc[0] == nc[0] and oc[2] == nc[2] and oc[3] == nc[3], (
                f"non-title diff: {o} vs {n}"
            )
            assert oc[1].split("](")[1] == nc[1].split("](")[1], (
                f"link diff: {o} vs {n}"
            )
        new_lines = lines[:start] + new_table + lines[end + 1 :]
        text = "\n".join(new_lines) + "\n"
        text = re.sub(
            r"<!-- 状态: active \| 最后验证: [0-9-]+ -->",
            f"<!-- 状态: active | 最后验证: {TODAY} -->",
            text,
            count=1,
        )
        atomic_write_text(README, text)
        print(f"rewrote {README} (+{len(new_table) - len(old_table)} rows)")
        # verify by re-reading
        lines2, s2, e2 = current_rows()
        assert len(lines2[s2 : e2 + 1]) - 2 == len(rows), (
            "row count mismatch after write"
        )
        for row in lines2[s2 + 2 : e2 + 1]:
            link = re.search(r"\((\./[^)]+)\)", row).group(1)
            assert (DECISIONS / link[2:]).exists(), f"broken link {link}"
        print("verify OK: all links resolve, row count matches")


if __name__ == "__main__":
    main()
