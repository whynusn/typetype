"""ADR-533：OTT 联邦纯核心剩余分支盲区目标测试收口。

全量 ``coverage --branch --source=src``（ADR-532 后的首测，``src/`` 整体
80%）显示 ``src/backend/ott_sdk/federation.py`` 仅剩最后 2 处未走完
（282 句、1 句缺失、138 分支、2 处分支未走完，99%）：

- 263->265：``normalize_bridge_response`` 里
  ``if len(encoded) > max_content_bytes:`` 的 False 分支（内容在上限内、
  无需截断）从未走过——既有调用要么不限（``max_content_bytes=0``），
  要么内容必超限（``"a中b"`` 5 字节 / 上限 4；``"甲乙丙丁"`` 12 字节 /
  上限 8）。上限恰好等于内容字节数、内容短于上限这两种边界从未被锁定。
- 530 行：``manifest_source_authorities`` 里
  ``if not isinstance(source, dict): continue`` 的 ``continue`` 从未执行
  ——既有 manifest 测试的 ``sources`` 全是 dict，畸形元素（字符串 /
  None / 数字 / 列表）与 ``sources`` 本身不是 list 时的防御口径无人锁定。

本文件在进程内逐一收口上述盲区（生产代码一字未动），并以
``hidden_files/probe_adr533_federation_gaps.py`` 变异核对回归抓取能力。
"""

import hashlib

from src.backend.ott_sdk.federation import (
    manifest_source_authorities,
    normalize_bridge_response,
)


def _bridge_id(content: str) -> str:
    return "bridge:" + hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# normalize_bridge_response：上限内不截断（263->265）与截断边界
# ---------------------------------------------------------------------------


def test_truncation_limit_exact_fit_keeps_content():
    # 内容字节数恰好等于上限：len(encoded) > max 为 False，不截断。
    entries = normalize_bridge_response({"content": "a中"}, max_content_bytes=4)
    assert len(entries) == 1
    assert entries[0]["content"] == "a中"
    assert entries[0]["char_count"] == 2
    assert entries[0]["entry_id"] == _bridge_id("a中")
    assert entries[0]["preview"] == "a中"


def test_truncation_limit_above_content_keeps_content():
    # 内容短于上限：同样走 False 分支，hash 与 char_count 按原文算。
    entries = normalize_bridge_response({"content": "a中b"}, max_content_bytes=6)
    assert entries[0]["content"] == "a中b"
    assert entries[0]["char_count"] == 3
    assert entries[0]["entry_id"] == _bridge_id("a中b")


def test_truncation_one_byte_over_ascii():
    # 超限 1 字节的纯 ASCII：截到上限整字节，hash 按截断后内容算。
    entries = normalize_bridge_response({"content": "abcde"}, max_content_bytes=4)
    assert entries[0]["content"] == "abcd"
    assert entries[0]["char_count"] == 4
    assert entries[0]["entry_id"] == _bridge_id("abcd")
    assert entries[0]["preview"] == "abcd"


def test_truncation_multibyte_char_straddling_boundary():
    # 上限切在多字节字符中间：errors="ignore" 丢弃半个字符，不产出乱码。
    # "a中b" = b"a" + b"\xe4\xb8\xad" + b"b"；上限 2 切到 "中" 的首字节。
    entries = normalize_bridge_response({"content": "a中b"}, max_content_bytes=2)
    assert entries[0]["content"] == "a"
    assert entries[0]["char_count"] == 1
    assert entries[0]["entry_id"] == _bridge_id("a")


def test_truncation_limit_smaller_than_first_char_empties_content():
    # 上限小于首字符字节数：截断后 content 为空串——函数不对截断结果
    # 再做空内容检查，条目仍产出（与“空 content 条目丢弃”只在截断前
    # 检查的口径一致）。此处只锁定现状，不“修正”为丢弃。
    entries = normalize_bridge_response({"content": "中"}, max_content_bytes=1)
    assert len(entries) == 1
    assert entries[0]["content"] == ""
    assert entries[0]["char_count"] == 0
    assert entries[0]["entry_id"] == _bridge_id("")
    assert entries[0]["preview"] == ""


def test_truncation_applies_per_item_in_entries_list():
    # entries 列表形态：超限项截断、未超限项原样，顺序不变。
    entries = normalize_bridge_response(
        {"entries": [{"content": "a中b"}, {"content": "xy"}]},
        max_content_bytes=4,
    )
    assert [e["content"] for e in entries] == ["a中", "xy"]
    assert entries[0]["char_count"] == 2
    assert entries[0]["entry_id"] == _bridge_id("a中")
    # preview 缺省回退取截断后 content 的前 80 字符。
    assert entries[0]["preview"] == "a中"
    assert entries[1]["entry_id"] == _bridge_id("xy")


def test_truncation_long_content_preview_uses_truncated_content():
    # 长内容被截断后：preview 缺省仍为截断后 content 的前 80 字符，
    # 不是原文的前 80 字符；显式 preview 与显式 entry_id 不受截断影响。
    content = "汉" * 50  # 150 字节、50 字符
    entries = normalize_bridge_response(
        {
            "entries": [
                {"content": content},
                {"content": content, "preview": "P", "entry_id": "keep-me"},
            ]
        },
        max_content_bytes=30,
    )
    assert entries[0]["content"] == "汉" * 10
    assert entries[0]["char_count"] == 10
    assert entries[0]["entry_id"] == _bridge_id("汉" * 10)
    assert entries[0]["preview"] == "汉" * 10
    assert entries[1]["content"] == "汉" * 10
    assert entries[1]["preview"] == "P"
    assert entries[1]["entry_id"] == "keep-me"


# ---------------------------------------------------------------------------
# manifest_source_authorities：非 dict 源元素跳过（530 行）
# ---------------------------------------------------------------------------


def test_non_dict_sources_skipped_in_order():
    # sources 混入字符串 / None / 数字 / 列表：逐一跳过，其余源按顺序收集。
    manifest = {
        "repo_id": "repo-1",
        "sources": [
            {"type": "ott-instance", "authority": "inst-a"},
            "junk",
            None,
            42,
            ["nested"],
            {"type": "ott-rule", "rule_id": "r1"},
            {"type": "ott-script", "url": ""},
            {"type": "ott-bridge", "endpoint": ""},
        ],
    }
    assert manifest_source_authorities(manifest) == [
        "inst-a",
        "rule:repo-1:r1",
        "script",
        "bridge",
    ]


def test_sources_only_non_dict_yields_empty():
    # sources 全是非 dict：全部跳过，返回 []（不是抛错）。
    assert (
        manifest_source_authorities({"repo_id": "r", "sources": [None, 1, "x"]}) == []
    )


def test_sources_not_a_list_iterates_elements():
    # sources 本身不是 list（如误传字符串）：逐字符迭代、逐一跳过，返回 []。
    assert manifest_source_authorities({"repo_id": "r", "sources": "abc"}) == []


def test_sources_key_missing_yields_empty():
    # manifest 缺 sources 键：get 默认 []，循环不执行，返回 []。
    assert manifest_source_authorities({"repo_id": "r"}) == []
