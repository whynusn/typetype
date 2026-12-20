"""分发包数据清单清查（Phase 4-part47）。

只用标准库，不依赖仓库代码、不跑 Nuitka、不联网：解析
``.github/workflows/build-release.yml`` 中三个打包任务的 Nuitka
``--include-data-dir`` / ``--include-data-files`` 参数，把每项展开
成磁盘文件并汇总体积，同时报告两类门禁问题：

- workflow 里列出但磁盘上不存在的包含项（发版时会静默缺失或报错）；
- 磁盘上存在于 ``resources/`` 但未被任何包含项覆盖的文件（只占
  检出体积、不进分发包；全量字体是子集源，属于有意未进包，
  见 ADR-118，测试中显式认领）。

三任务的数据包含项必须一致（平台相关的 ``--noinclude-dlls``
模式除外：Windows 用 ``Qt6WebEngine*``、Linux 用
``libQt6WebEngine*``，这是平台命名差异，不是漂移），且每任务
都必须带 ``--noinclude-qt-translations``（应用不加载 Qt 翻译，
见 ADR-118）。

用法：``python scripts/packaging_inventory.py [--root PATH] [--json]``
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

WORKFLOW_REL = Path(".github/workflows/build-release.yml")
RESOURCES_REL = Path("resources")

# ADR-730：任务名带数字/连字符（build-plan9）也要认，否则未知任务静默漏检。
_JOB_RE = re.compile(r"^  (build-[A-Za-z0-9-]+):\s*$", re.MULTILINE)
_DATA_RE = re.compile(r"--include-data-(dir|files)=(\S+?)=(\S+?)(?:\s|$)")
_NOINCLUDE_RE = re.compile(r"--noinclude-([A-Za-z0-9_.\-*]+)")


@dataclass
class DataInclude:
    kind: str  # "dir" 或 "files"
    source: str
    dest: str

    def key(self) -> tuple[str, str, str]:
        return (self.kind, self.source, self.dest)


@dataclass
class JobInventory:
    name: str
    includes: list[DataInclude] = field(default_factory=list)
    noincludes: list[str] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def total_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.files if p.is_file())


def parse_workflow(text: str) -> dict[str, dict]:
    """按打包任务切分 workflow 文本，抽出数据包含项与排除项。"""
    jobs: dict[str, dict] = {}
    matches = list(_JOB_RE.finditer(text))
    for i, match in enumerate(matches):
        section = text[
            match.start() : matches[i + 1].start()
            if i + 1 < len(matches)
            else len(text)
        ]
        includes = [
            DataInclude(kind, src, dest.rstrip("\\`"))
            for kind, src, dest in _DATA_RE.findall(section)
        ]
        jobs[match.group(1)] = {
            "includes": includes,
            "noincludes": _NOINCLUDE_RE.findall(section),
        }
    return jobs


def expand_includes(
    root: Path, includes: list[DataInclude]
) -> tuple[list[Path], list[str]]:
    """把包含项展开为磁盘文件（相对 root）与缺失项。"""
    files: list[Path] = []
    missing: list[str] = []
    for item in includes:
        target = root / item.source
        if item.kind == "dir":
            if not target.is_dir():
                missing.append(item.source)
                continue
            files.extend(sorted(p for p in target.rglob("*") if p.is_file()))
        else:
            if not target.is_file():
                missing.append(item.source)
                continue
            files.append(target)
    return files, missing


def unshipped_resource_files(root: Path, includes: list[DataInclude]) -> list[Path]:
    """resources/ 下未被任何包含项覆盖的文件（相对 root 排序）。

    全量字体会被列在这里：它们是子集源，有意不进包（ADR-118），
    调用方（测试）须显式认领，不能当成死文件删掉。
    """
    covered_dirs = [root / i.source for i in includes if i.kind == "dir"]
    covered_files = {root / i.source for i in includes if i.kind == "files"}
    resources = root / RESOURCES_REL
    if not resources.is_dir():
        return []
    dead = []
    for path in sorted(p for p in resources.rglob("*") if p.is_file()):
        if path in covered_files:
            continue
        if any(path.is_relative_to(d) for d in covered_dirs):
            continue
        dead.append(path)
    return dead


def build_inventory(root: Path) -> dict:
    """对仓库根目录做一次完整清查，返回可 JSON 化的报告。"""
    workflow_path = root / WORKFLOW_REL
    workflow_text = workflow_path.read_text(encoding="utf-8")
    jobs = parse_workflow(workflow_text)
    report_jobs: dict[str, JobInventory] = {}
    for name, parsed in jobs.items():
        files, missing = expand_includes(root, parsed["includes"])
        report_jobs[name] = JobInventory(
            name=name,
            includes=parsed["includes"],
            noincludes=parsed["noincludes"],
            files=files,
            missing=missing,
        )
    first = next(iter(report_jobs.values()), None)
    dead = unshipped_resource_files(root, first.includes) if first is not None else []
    # ADR-730：零任务 / 缺任务 / 重名任务 / 空包含 / 缺 Qt 翻译排除
    # 都不许绿灯——此前零任务也报「三任务一致」exit 0。
    problems: list[str] = []
    expected = {"build-linux", "build-windows", "build-macos"}
    for name in sorted(expected - set(report_jobs)):
        problems.append(f"缺少打包任务 {name}")
    for name in sorted(set(report_jobs) - expected):
        problems.append(f"未知打包任务 {name}")
    headers = _JOB_RE.findall(workflow_text)
    if len(headers) != len(set(headers)):
        problems.append("打包任务重名，后者覆盖前者")
    for name, job in report_jobs.items():
        if not job.includes:
            problems.append(f"{name} 无数据包含项")
        elif not job.files and not job.missing:
            problems.append(f"{name} 数据包含项展开为零文件")
        if "qt-translations" not in job.noincludes:
            problems.append(f"{name} 缺 --noinclude-qt-translations")
        for item in job.includes:
            for label, value in (("源", item.source), ("目标", item.dest)):
                parts = Path(value).parts
                if Path(value).is_absolute() or ".." in parts or not value.strip():
                    problems.append(f"{name} 包含项{label}路径逃逸：{value!r}")
    include_sets = {
        name: {i.key() for i in job.includes} for name, job in report_jobs.items()
    }
    reference = next(iter(include_sets.values()), set())
    drift = {
        name: sorted(keys - reference)
        for name, keys in include_sets.items()
        if keys != reference
    }
    return {
        "jobs": {
            name: {
                "includes": [i.key() for i in job.includes],
                "noincludes": job.noincludes,
                "file_count": len(job.files),
                "total_bytes": job.total_bytes,
                "missing": job.missing,
            }
            for name, job in report_jobs.items()
        },
        "drift": drift,
        "problems": problems,
        "unshipped_resource_files": [p.relative_to(root).as_posix() for p in dead],
        "unshipped_resource_bytes": sum(p.stat().st_size for p in dead),
    }


def format_report(report: dict) -> str:
    lines = []
    for name, job in report["jobs"].items():
        lines.append(
            f"{name}: {job['file_count']} 个文件，"
            f"{job['total_bytes'] / 1_048_576:.1f} MiB，"
            f"缺失 {len(job['missing'])} 项"
        )
        for missing in job["missing"]:
            lines.append(f"  MISSING {missing}")
    for problem in report.get("problems", []):
        lines.append(f"PROBLEM {problem}")
    if report["drift"]:
        lines.append(f"DRIFT {report['drift']}")
    elif len(report["jobs"]) == 3 and not report.get("problems"):
        lines.append("三任务数据包含项一致，无漂移。")
    else:
        lines.append("数据包含项无跨任务漂移（任务集见 PROBLEM）。")
    lines.append(
        f"resources/ 未进包文件 {len(report['unshipped_resource_files'])} 个，"
        f"{report['unshipped_resource_bytes'] / 1_048_576:.2f} MiB"
    )
    for dead in report["unshipped_resource_files"]:
        lines.append(f"  UNSHIPPED {dead}")
    return "\n".join(lines) + "\n"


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
    parser = argparse.ArgumentParser(description="清查 Nuitka 分发包数据清单")
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.root.is_dir() or not (args.root / WORKFLOW_REL).is_file():
        print(f"错误：仓库根或 workflow 不存在：{args.root}", file=sys.stderr)
        return 2
    report = build_inventory(args.root)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report), end="")
    failed = (
        any(job["missing"] for job in report["jobs"].values())
        or bool(report["drift"])
        or bool(report.get("problems"))
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
