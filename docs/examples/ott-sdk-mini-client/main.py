"""OTT SDK mini-client（Phase 3b 验收，约 50 行）。

用法（仓库根目录）：
    python docs/examples/ott-sdk-mini-client/main.py \
        file://<仓库>/tests/fixtures/hub/ott-repo.json \
        file://<仓库>/tests/fixtures/ott-static
不带参数时默认用上述两个 fixture。第一步订阅真实形态的 hub 清单
（只枚举源：rule / bridge / script 动态源由应用层联邦执行，本客户端
不执行它们）；第二步对一个 OTT Core v1 静态实例拉取条目与分段。
信任判定只打印不阻塞：首次有效签名是 pending_new_key，属正常 TOFU
流程（应用内需用户确认后才算 verified，L3 脚本亦只在 verified 后执行）。
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from src.backend.ott_sdk.hub_client import (  # noqa: E402 - sys.path 须先插 REPO_ROOT
    InstanceClient,
    default_fetch_json,
    default_fetch_text,
    subscribe,
)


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


def main() -> int:
    _ensure_utf8_stdio()
    hub_url = (
        sys.argv[1]
        if len(sys.argv) > 1
        else (f"file://{REPO_ROOT / 'tests' / 'fixtures' / 'hub' / 'ott-repo.json'}")
    )
    instance_url = (
        sys.argv[2]
        if len(sys.argv) > 2
        else (f"file://{REPO_ROOT / 'tests' / 'fixtures' / 'ott-static'}")
    )
    sub = subscribe(hub_url)
    if sub is None:
        print("订阅失败：manifest 取不到或校验不过")
        return 1
    print(f"仓库：{sub.name}（{sub.repo_id}）")
    print(f"信任判定：{sub.trust_decision.verdict}（签名有效={sub.signature_valid}）")
    for source in sub.sources():
        label = source.get("label", "")
        print(f"源：{source.get('type')} {label}")
    client = InstanceClient(
        "demo",
        [{"url": instance_url, "profile": "static", "priority": 1}],
        default_fetch_json(),
        default_fetch_text(),
    )
    entries = client.list_entries()
    if not entries:
        print("实例无条目或不可达")
        return 1
    first = entries[0]
    print(f"条目：{first['title']}（{first['entry_id']}，{len(entries)} 条）")
    segment = client.get_segment(
        first["entry_id"], first.get("current_revision_id", ""), 1
    )
    if segment is not None:
        print(f"分段 1：{segment['content'][:40]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
