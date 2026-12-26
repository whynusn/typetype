"""结构化报告：AI agent 的唯一消费接口（ADR-015 决策 4）。

schema 版本化，纯 JSON：可 grep、可 diff、可被 agent 直接读取。
``build_ui_report`` 产出跨层汇总的 ``ui-probe/report@1``（即 ui_report.json）。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .loader import LoadResult


REPORT_SCHEMA = "ui-probe/report@1"


@dataclass
class SmokeReport:
    schema: str
    repo_root: str
    targets: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> SmokeReport:
        """从 JSON 报告还原（子进程跑冒烟、父进程断言的传输格式）。

        形状不对直接抛 ValueError（ADR-729）：缺键裸崩 KeyError 与
        targets 非列表时后续判定假绿，都是把「报告坏了」伪装成别的
        失败形态。
        """
        if not isinstance(data, dict):
            raise ValueError("冒烟报告不是 JSON 对象")
        schema = data.get("schema")
        repo_root = data.get("repo_root")
        targets = data.get("targets", [])
        summary = data.get("summary", {})
        if not isinstance(schema, str) or not schema:
            raise ValueError("冒烟报告缺 schema")
        if not isinstance(repo_root, str):
            raise ValueError("冒烟报告缺 repo_root")
        if not isinstance(targets, list) or not all(
            isinstance(t, dict) for t in targets
        ):
            raise ValueError("冒烟报告 targets 不是对象列表")
        if not isinstance(summary, dict):
            raise ValueError("冒烟报告 summary 不是对象")
        return cls(
            schema=schema,
            repo_root=repo_root,
            targets=targets,
            summary=summary,
        )

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)

    def write(self, path: Path) -> None:
        path.write_text(self.to_json() + "\n", encoding="utf-8", newline="\n")

    @property
    def failed_targets(self) -> list[dict]:
        return [t for t in self.targets if t["load_errors"]]

    @property
    def binding_loop_targets(self) -> list[dict]:
        return [
            t
            for t in self.targets
            if any("Binding loop" in m["message"] for m in t["messages"])
        ]


UI_REPORT_SCHEMA = "ui-probe/report@1"
"""统一报告 ``ui_report.json`` 的 schema（ADR-015 决策 4）。

AI agent 的**唯一**消费入口：把冒烟 / 快照 / 真机 / 场景 / 静态规则五层的
结果汇成一份可 grep、可 diff 的 JSON。
"""


_KNOWN_SEVERITIES = ("debug", "info", "warning", "critical", "fatal")
_ALERT_SEVERITIES = ("warning", "critical", "fatal")


def _is_count(value: object) -> bool:
    """计数只认非负真 int：bool/str/None/负数都是形状异常，不是 0。"""
    return type(value) is int and value >= 0


def _summary_counts(
    label: str, section: dict, keys: tuple[str, ...], failures: list[str]
) -> dict[str, int]:
    """读 summary 计数：出现但形状不对记失败，缺失按未提供处理。"""
    summary = section.get("summary")
    counts: dict[str, int] = {}
    if summary is None:
        return counts
    if not isinstance(summary, dict):
        failures.append(f"{label}报告形状异常：summary 不是对象")
        return counts
    for key in keys:
        if key not in summary:
            continue
        value = summary[key]
        if not _is_count(value):
            failures.append(f"{label}报告形状异常：summary.{key} 不是非负整数")
        else:
            counts[key] = value
    return counts


def _check_smoke(smoke: object, failures: list[str]) -> None:
    if not isinstance(smoke, dict):
        failures.append("冒烟报告形状异常：不是对象")
        return
    if smoke.get("stage_error") and "targets" not in smoke:
        return  # 层没跑起来：suite 已把 stage_error 记进 failures
    targets = smoke.get("targets")
    if not isinstance(targets, list) or not targets:
        failures.append("冒烟层无目标（未验收）")
        targets = targets if isinstance(targets, list) else []
    observed = {"load_failed": 0, "binding_loops": 0, "warnings": 0}
    for target in targets:
        if not isinstance(target, dict):
            failures.append("冒烟报告形状异常：target 不是对象")
            continue
        name = target.get("target")
        name = name if isinstance(name, str) and name else "<未知目标>"
        load_errors = target.get("load_errors", [])
        if not isinstance(load_errors, list):
            failures.append(f"冒烟报告形状异常：{name} load_errors 不是列表")
            load_errors = []
        if load_errors or target.get("ok") is False:
            observed["load_failed"] += 1
            failures.append(f"冒烟加载失败：{name}")
        messages = target.get("messages", [])
        if not isinstance(messages, list):
            failures.append(f"冒烟报告形状异常：{name} messages 不是列表")
            continue
        looped = False
        for message in messages:
            if not isinstance(message, dict):
                failures.append(f"冒烟报告形状异常：{name} message 不是对象")
                continue
            severity = message.get("severity")
            severity = severity.lower() if isinstance(severity, str) else ""
            text = message.get("message")
            text = text if isinstance(text, str) else ""
            if severity not in _KNOWN_SEVERITIES:
                failures.append(f"冒烟报告形状异常：{name} 未知 severity {severity!r}")
                continue
            if "Binding loop" in text:
                looped = True
            if severity in _ALERT_SEVERITIES:
                observed["warnings"] += 1
                failures.append(f"冒烟 {severity}：{name} — {text[:120]}")
        if looped:
            observed["binding_loops"] += 1
    counts = _summary_counts(
        "冒烟", smoke, ("load_failed", "binding_loops", "warnings"), failures
    )
    for key, value in counts.items():
        if value > observed[key]:
            failures.append(
                f"冒烟 summary {key}={value} 与目标明细不一致（明细 {observed[key]}）"
            )


def _check_snapshot(snapshot: object, failures: list[str]) -> None:
    if not isinstance(snapshot, dict):
        failures.append("快照报告形状异常：不是对象")
        return
    if snapshot.get("stage_error") and "targets" not in snapshot:
        return  # 层没跑起来：suite 已把 stage_error 记进 failures
    targets = snapshot.get("targets")
    if not isinstance(targets, list) or not targets:
        failures.append("快照层无目标（未验收）")
        targets = targets if isinstance(targets, list) else []
    observed_failed = 0
    for target in targets:
        if not isinstance(target, dict):
            failures.append("快照报告形状异常：target 不是对象")
            continue
        name = target.get("target")
        name = name if isinstance(name, str) and name else "<未知目标>"
        root = target.get("root")
        load_errors = target.get("load_errors", [])
        if not isinstance(load_errors, list):
            failures.append(f"快照报告形状异常：{name} load_errors 不是列表")
            load_errors = []
        if not isinstance(root, dict) or not root or load_errors:
            observed_failed += 1
            failures.append(f"快照失败：{name}")
    counts = _summary_counts("快照", snapshot, ("failed",), failures)
    if counts.get("failed", 0) > observed_failed:
        failures.append(
            f"快照 summary failed={counts['failed']} 与目标明细不一致"
            f"（明细 {observed_failed}）"
        )


def _check_app_run(app_run: object, failures: list[str]) -> None:
    if not isinstance(app_run, dict):
        failures.append("真机报告形状异常：不是对象")
        return
    if app_run.get("stage_error") and "summary" not in app_run:
        return  # 层没跑起来：suite 已把 stage_error 记进 failures
    if not app_run:
        failures.append("真机层报告为空（未验收）")
        return
    window = app_run.get("window")
    tree = app_run.get("tree")
    visible = isinstance(window, dict) and window.get("visible") is True
    sized = isinstance(window, dict) and all(
        isinstance(window.get(key), (int, float))
        and not isinstance(window.get(key), bool)
        and window[key] > 0
        for key in ("width", "height")
    )
    if not visible or not sized or not isinstance(tree, dict) or not tree:
        failures.append("真机窗口未可见、尺寸为零或对象树为空（未验收）")
    counts = _summary_counts(
        "真机", app_run, ("errors", "warnings", "binding_loops"), failures
    )
    for key in ("errors", "warnings", "binding_loops"):
        if key not in counts and isinstance(app_run.get("summary"), dict):
            if key not in app_run["summary"]:
                failures.append(f"真机报告形状异常：summary 缺 {key}")
        if counts.get(key):
            failures.append(f"真机 {key}={counts[key]}")


def _check_scenarios(scenarios: object, failures: list[str]) -> None:
    if not isinstance(scenarios, dict):
        failures.append("场景报告形状异常：不是对象")
        return
    if scenarios.get("stage_error") and "scenarios" not in scenarios:
        return  # 层没跑起来：suite 已把 stage_error 记进 failures
    items = scenarios.get("scenarios")
    if not isinstance(items, list) or not items:
        failures.append("场景层无场景（未验收）")
        items = items if isinstance(items, list) else []
    observed_failed_items = 0
    for item in items:
        if not isinstance(item, dict):
            failures.append("场景报告形状异常：scenario 不是对象")
            continue
        name = item.get("name")
        name = name if isinstance(name, str) and name else "<未知场景>"
        item_failed = False
        setup_error = item.get("setup_error")
        if setup_error:
            item_failed = True
            failures.append(f"场景 {name} 装配失败：{str(setup_error)[:160]}")
        steps = item.get("steps", [])
        if not isinstance(steps, list):
            failures.append(f"场景报告形状异常：{name} steps 不是列表")
            steps = []
        if not steps and not setup_error:
            item_failed = True
            failures.append(f"场景 {name} 无步骤（未验收）")
        observed_failed_steps = 0
        for step in steps:
            if not isinstance(step, dict):
                failures.append(f"场景报告形状异常：{name} step 不是对象")
                continue
            status = step.get("status")
            step_name = step.get("name")
            step_name = step_name if isinstance(step_name, str) else "<未知步骤>"
            if status == "fail":
                item_failed = True
                observed_failed_steps += 1
                failures.append(
                    f"场景 {name} 步骤失败：{step_name} — "
                    f"{json.dumps(step.get('detail', {}), ensure_ascii=False, default=str)[:160]}"
                )
            elif status != "pass":
                item_failed = True
                failures.append(
                    f"场景 {name} 步骤状态异常：{step_name} status={status!r}"
                )
        counts = _summary_counts(
            f"场景 {name} ",
            item,
            ("failed", "errors", "warnings", "binding_loops"),
            failures,
        )
        if counts.get("failed", 0) > observed_failed_steps:
            item_failed = True
            failures.append(
                f"场景 {name} summary failed={counts['failed']} 与步骤明细不一致"
                f"（明细 {observed_failed_steps}）"
            )
        for key in ("errors", "warnings", "binding_loops"):
            if counts.get(key):
                item_failed = True
                failures.append(f"场景 {name} {key}={counts[key]}")
        if item_failed:
            observed_failed_items += 1
    counts = _summary_counts("场景层", scenarios, ("total", "failed"), failures)
    if "total" in counts and counts["total"] != len(items):
        failures.append(
            f"场景层 summary total={counts['total']} 与场景明细不一致（明细 {len(items)}）"
        )
    if counts.get("failed", 0) > observed_failed_items:
        failures.append(
            f"场景层 summary failed={counts['failed']} 与场景明细不一致"
            f"（明细 {observed_failed_items}）"
        )


def build_ui_report(
    repo_root: Path,
    smoke: dict | None = None,
    snapshot: dict | None = None,
    app_run: dict | None = None,
    scenarios: dict | None = None,
    lint: list[dict] | None = None,
) -> dict:
    """聚合各层结果为 ``ui-probe/report@1``。

    判定口径（ADR-729）：``None`` = 该层被显式跳过；提供了报告的层
    必须形状完整且真的验收了东西——空报告、零目标、零场景、summary
    与明细不一致、未知状态一律判 FAIL，畸形形状记失败行而不是裸崩
    或静默绿灯。全部层都未提供（lint 也未提供）同样判 FAIL。
    """
    failures: list[str] = []

    if smoke is not None:
        _check_smoke(smoke, failures)
    if snapshot is not None:
        _check_snapshot(snapshot, failures)
    if app_run is not None:
        _check_app_run(app_run, failures)
    if scenarios is not None:
        _check_scenarios(scenarios, failures)
    if lint is not None:
        if not isinstance(lint, list):
            failures.append("静态规则报告形状异常：不是列表")
        else:
            for finding in lint:
                if not isinstance(finding, dict) or not all(
                    key in finding for key in ("file", "line", "message")
                ):
                    failures.append(
                        "静态规则报告形状异常：finding 缺 file/line/message"
                    )
                    continue
                failures.append(
                    f"静态规则：{finding['file']}:{finding['line']} — {finding['message']}"
                )
    if (
        smoke is None
        and snapshot is None
        and app_run is None
        and scenarios is None
        and lint is None
    ):
        failures.append("没有任何验收层被运行（未验收）")

    return {
        "schema": UI_REPORT_SCHEMA,
        "repo_root": str(repo_root),
        "sections": {
            "smoke": smoke,
            "snapshot": snapshot,
            "app_run": app_run,
            "scenarios": scenarios,
            "lint": lint or [],
        },
        "verdict": {"passed": not failures, "failures": failures},
    }


def load_report(path: Path) -> SmokeReport:
    """从 JSON 报告文件还原 SmokeReport。"""
    return SmokeReport.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def build_report(repo_root: Path, results: list[LoadResult]) -> SmokeReport:
    targets = []
    for result in results:
        targets.append(
            {
                "target": result.target,
                "ok": result.ok,
                "load_errors": result.load_errors,
                "fixtures": result.fixtures,
                "messages": [
                    {
                        "severity": m.severity,
                        "category": m.category,
                        "message": m.message,
                        "file": m.file,
                        "line": m.line,
                    }
                    for m in result.messages
                ],
            }
        )
    report = SmokeReport(
        schema=REPORT_SCHEMA,
        repo_root=str(repo_root),
        targets=targets,
    )
    report.summary = {
        "total": len(targets),
        "load_failed": len(report.failed_targets),
        "binding_loops": len(report.binding_loop_targets),
        "warnings": sum(
            1
            for t in targets
            for m in t["messages"]
            if m["severity"] in ("warning", "critical", "fatal")
        ),
    }
    return report
