"""ADR-547：src/ 五处 88%+ 近失叶模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage --branch --source=src（ADR-546 轮，
hidden_files/coverage_adr546_src.txt）——src/ 整体 81%，仅余五处
88%+ 叶模块带缺失行/弧：

- ott_sdk/normalize.py 88%（132 句 / 58 分支）：_read_varint 的
  shift 超限回 None（126-129 行）与 is_valid_ipfs_cid 的三处
  varint 缺失回 False（158、164、170 行）、raw[0] 非 0x01 回 False
  （155 行）、ipfs_path_from_github_url 的 raw 段不足回 None
  （207 行）、redact_url 的 urlparse 抛错回 <invalid-url>
  （222-223 行）未走过。
- ott_sdk/manifest.py 88%（215 句 / 112 分支）：_normalize_revocations
  的非 dict 跳过（81 行）与 pubkey 保留（88 行）、mirrors 的非 dict
  跳过（116 行）与无效 url 跳过（119 行）、全无效 mirrors 拒收
  （129 行）、sources 非 list 回空（145 行）、trust 无 pubkey
  （156->158 弧）、maintainer 无 name（211->213 弧）、五类 source
  的缺字段拒收（286、299、328、345、364、367 行）、_normalize_source
  末尾 return None（382 行）、_normalize_endpoints 的非 list 回空
  （387 行）、非 dict 跳过（391 行）、无效 url 跳过（394 行）、
  profile 非法回 static（397 行）、priority 转 int 失败回 1
  （401-402 行）未走过。
- ott_sdk/rule.py 87%（209 句 / 136 分支）：parse_numeric_ip_literal
  的 int() ValueError 吸收（94-95 行）、url_allowed_by_permissions
  的空条目跳过（160 行）、stringify_value 的 dict 无键回空
  （209 行）与兜底 str()（210 行）、_navigate_index_only 的缺 ]
  （221 行）、中途 current 为 None（224 行）、[*] 非 list/空表
  （226-228 行）、int() ValueError 吸收（236-237 行）、
  _navigate_parts 的中途 current 为 None（247 行）、[*] 空 key
  （253->258 弧）、key 在非 dict 上（257 行）、[*] 后非 list
  （259 行）、after 非空进 remaining（264 行）、remaining 为空
  回首元素（267 行）、无元素产出回 None（272 行）、list 索引
  导航（276-278 行）与 int() 失败（279-280 行）、标量中途
  （281-282 行）、extract_json_path 的无 $ 前缀（298->300 弧）
  与 "$" 本身（299 行）、apply_transforms_to_entry 的 truncate
  （352 行）与 replace 无 map（353->348 弧）未走过。
- ott_sdk/refresh_policy.py 88%（37 句 / 12 分支）：
  __post_init__ 的非法 mode 回 on_demand（32 行）与非法
  interval 回 0（34 行）、from_dict 的非 dict 回缺省（57 行）
  未走过。
- integration/text_slice_progress_store.py 88%（36 句 / 4 分支）：
  load() 的读失败回空（29-30 行）、get_progress 的非 dict
  条目回 None（41-42 行）、delete_by_hash_key 的缺 key 不写盘
  （47->exit 弧）未走过。

生产代码一字未动，QML 一字未动；全部进程内无网络收口。
"""

from __future__ import annotations

import base64
import hashlib
import json

from src.backend.integration.text_slice_progress_store import (
    TextSliceProgressStore,
)
from src.backend.ott_sdk.manifest import validate_repo_manifest
from src.backend.ott_sdk.normalize import (
    ipfs_path_from_github_url,
    is_valid_ipfs_cid,
    redact_url,
)
from src.backend.ott_sdk.refresh_policy import MODE_ON_DEMAND, RefreshPolicy
from src.backend.ott_sdk.rule import (
    apply_transforms_to_entry,
    extract_json_path,
    parse_numeric_ip_literal,
    stringify_value,
    url_allowed_by_permissions,
)


def _cid(raw: bytes) -> str:
    """手工拼 CIDv1：multibase base32 无 padding（与 is_valid_ipfs_cid 的
    补 padding 解码口径一致）；raw[0]=0x01、raw[1]=0x70 时前缀恰为 baf。"""
    return "b" + base64.b32encode(raw).decode().rstrip("=").lower()


# ---------------------------------------------------------------------------
# ott_sdk/normalize.py
# ---------------------------------------------------------------------------


def test_read_varint_shift_over_63_returns_none():
    # raw = 01 | 70（codec）| 80×10（mh_code varint 一直续读，shift 冲到 70）
    #      | 00×3（补齐 15 字节、免 padding）；127-128 行回 None → False。
    raw = b"\x01\x70" + b"\x80" * 10 + b"\x00" * 3
    assert len(raw) == 15
    assert _cid(raw).startswith("baf")
    assert is_valid_ipfs_cid(_cid(raw)) is False


def test_read_varint_truncated_returns_none():
    # raw = 01 | 70 | 80×3：第二处 varint 在数据耗尽时仍续读，
    # 129 行 return None → 164 行回 False。
    assert is_valid_ipfs_cid("bafyibaea") is False


def test_cid_first_varint_missing_returns_false():
    # cid "baf"：body "af" 解码恰为单字节 0x01，首个 varint 无字节可读，
    # 158 行回 False。
    assert is_valid_ipfs_cid("baf") is False


def test_cid_bad_multihash_code_returns_false():
    # raw = 01 | 70 | 71（mh_code 不在 0x12/0x13 内）| 00×2：167 行回 False。
    assert is_valid_ipfs_cid(_cid(b"\x01\x70\x71\x00\x00")) is False


def test_cid_third_varint_missing_returns_false():
    # raw = 01 | 70 | 12 | 80×2：第三处 varint 数据耗尽，170 行回 False。
    assert is_valid_ipfs_cid(_cid(b"\x01\x70\x12\x80\x80")) is False


def test_cid_valid_control_is_true():
    # 阳性对照：01 | 70 | 12 | 20 | 32 字节摘要，合法 CIDv1 回 True，
    # 证明手工拼 CID 的 helper 本身没错。
    raw = b"\x01\x70\x12\x20" + bytes(range(32))
    assert is_valid_ipfs_cid(_cid(raw)) is True


def test_ipfs_path_raw_url_too_few_parts_is_none():
    # raw 形 URL 只有 owner/repo 两段（<3），207 行回 None。
    assert (
        ipfs_path_from_github_url("https://raw.githubusercontent.com/owner/repo")
        is None
    )


def test_redact_url_invalid_ipv6_is_invalid():
    # urlparse 对 "[::1" 抛 ValueError，222-223 行回 <invalid-url>。
    assert redact_url("http://[::1") == "<invalid-url>"


# ---------------------------------------------------------------------------
# ott_sdk/refresh_policy.py
# ---------------------------------------------------------------------------


def test_refresh_policy_invalid_mode_falls_back_to_on_demand():
    assert RefreshPolicy(mode="bogus").mode == MODE_ON_DEMAND


def test_refresh_policy_negative_interval_falls_back_to_zero():
    assert RefreshPolicy(interval_seconds=-5).interval_seconds == 0


def test_refresh_policy_non_int_interval_falls_back_to_zero():
    assert RefreshPolicy(interval_seconds="60").interval_seconds == 0


def test_refresh_policy_from_dict_non_dict_returns_default():
    assert RefreshPolicy.from_dict(None) == RefreshPolicy()
    assert RefreshPolicy.from_dict("nope") == RefreshPolicy()


# ---------------------------------------------------------------------------
# integration/text_slice_progress_store.py
# ---------------------------------------------------------------------------


def test_slice_progress_load_corrupt_json_returns_empty(tmp_path):
    path = tmp_path / "progress.json"
    path.write_text("{not json", encoding="utf-8")
    assert TextSliceProgressStore(path).load() == {}


def test_slice_progress_load_directory_path_returns_empty(tmp_path):
    path = tmp_path / "progress.json"
    path.mkdir()
    assert TextSliceProgressStore(path).load() == {}


def test_slice_progress_get_progress_non_dict_entry_is_none(tmp_path):
    path = tmp_path / "progress.json"
    text = "锄禾日当午"
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()
    path.write_text(
        json.dumps({key: "not-a-dict"}, ensure_ascii=False), encoding="utf-8"
    )
    assert TextSliceProgressStore(path).get_progress(text) is None


def test_slice_progress_delete_missing_key_does_not_rewrite(tmp_path):
    path = tmp_path / "progress.json"
    path.write_text(
        json.dumps({"abc": {"total_slices": 1}}, ensure_ascii=False), encoding="utf-8"
    )
    before = path.read_bytes()
    TextSliceProgressStore(path).delete_by_hash_key("missing-key")
    assert path.read_bytes() == before


# ---------------------------------------------------------------------------
# ott_sdk/manifest.py
# ---------------------------------------------------------------------------


def _manifest(**overrides) -> dict:
    base: dict = {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "texts.example.org",
        "name": "Demo",
        "mirrors": [{"url": "https://texts.example.org/ott-repo.json", "priority": 1}],
        "sources": [],
    }
    base.update(overrides)
    return base


def test_manifest_revocations_skip_non_dict_and_keep_pubkey():
    out = validate_repo_manifest(
        _manifest(
            revocations=[
                42,
                {"content_hash": "abc"},
                {"pubkey": "  pk1  "},
                {"content_hash": "  "},
                "junk",
                {},
            ]
        )
    )
    assert out is not None
    assert out["revocations"] == [{"content_hash": "abc"}, {"pubkey": "pk1"}]


def test_manifest_mirrors_skip_non_dict_and_bad_url():
    out = validate_repo_manifest(
        _manifest(
            mirrors=[
                42,
                {"url": "  "},
                {"url": "https://a.example/m.json", "priority": "3"},
                {"url": "https://b.example/m.json"},
            ]
        )
    )
    assert out is not None
    assert [m["url"] for m in out["mirrors"]] == [
        "https://a.example/m.json",
        "https://b.example/m.json",
    ]
    assert out["mirrors"][0]["priority"] == 3


def test_manifest_all_mirrors_invalid_is_rejected():
    assert validate_repo_manifest(_manifest(mirrors=[{"url": ""}, 42])) is None


def test_manifest_sources_non_list_is_empty():
    out = validate_repo_manifest(_manifest(sources=42))
    assert out is not None
    assert out["sources"] == []
    out = validate_repo_manifest(_manifest(sources="nope"))
    assert out is not None
    assert out["sources"] == []


def test_manifest_trust_without_pubkey_keeps_signature_only():
    out = validate_repo_manifest(_manifest(trust={"signature": "  sig  "}))
    assert out is not None
    assert out["trust"] == {"signature": "sig", "required": False}


def test_manifest_maintainer_without_name_keeps_homepage_only():
    out = validate_repo_manifest(
        _manifest(maintainer={"homepage": " https://x.example/ "})
    )
    assert out is not None
    assert out["maintainer"] == {"homepage": "https://x.example/"}


def _valid_instance_source() -> dict:
    return {
        "type": "ott-instance",
        "authority": "texts.example.org",
        "endpoints": [{"url": "https://texts.example.org/ott/", "profile": "static"}],
    }


def test_manifest_repository_ref_bad_url_is_dropped():
    out = validate_repo_manifest(
        _manifest(
            sources=[{"type": "repository-ref", "url": "   "}, _valid_instance_source()]
        )
    )
    assert out is not None
    assert len(out["sources"]) == 1
    assert out["sources"][0]["type"] == "ott-instance"


def test_manifest_script_bad_url_is_dropped():
    out = validate_repo_manifest(
        _manifest(sources=[{"type": "ott-script", "url": ""}, _valid_instance_source()])
    )
    assert out is not None
    assert len(out["sources"]) == 1


def test_manifest_instance_no_valid_endpoints_is_dropped():
    src = _valid_instance_source()
    src["endpoints"] = []
    out = validate_repo_manifest(_manifest(sources=[src]))
    assert out is not None
    assert out["sources"] == []


def test_manifest_rule_bad_rule_id_is_dropped():
    out = validate_repo_manifest(
        _manifest(
            sources=[{"type": "ott-rule", "rule_id": "  "}, _valid_instance_source()]
        )
    )
    assert out is not None
    assert len(out["sources"]) == 1


def test_manifest_bridge_bad_kind_is_dropped():
    out = validate_repo_manifest(
        _manifest(
            sources=[
                {
                    "type": "ott-bridge",
                    "bridge_kind": "",
                    "endpoint": "https://x.example/",
                },
                _valid_instance_source(),
            ]
        )
    )
    assert out is not None
    assert len(out["sources"]) == 1


def test_manifest_bridge_bad_endpoint_is_dropped():
    out = validate_repo_manifest(
        _manifest(
            sources=[
                {"type": "ott-bridge", "bridge_kind": "http", "endpoint": "  "},
                _valid_instance_source(),
            ]
        )
    )
    assert out is not None
    assert len(out["sources"]) == 1


def test_manifest_endpoints_non_list_is_dropped():
    src = _valid_instance_source()
    src["endpoints"] = 42
    out = validate_repo_manifest(_manifest(sources=[src]))
    assert out is not None
    assert out["sources"] == []


def test_manifest_endpoints_skip_non_dict_and_bad_url():
    src = _valid_instance_source()
    src["endpoints"] = [42, {"url": " "}, {"url": "https://e.example/ott/"}]
    out = validate_repo_manifest(_manifest(sources=[src]))
    assert out is not None
    assert out["sources"][0]["endpoints"] == [
        {"url": "https://e.example/ott", "profile": "static", "priority": 1}
    ]


def test_manifest_endpoint_bad_profile_falls_back_to_static():
    src = _valid_instance_source()
    src["endpoints"] = [{"url": "https://e.example/ott/", "profile": "bogus"}]
    out = validate_repo_manifest(_manifest(sources=[src]))
    assert out is not None
    assert out["sources"][0]["endpoints"][0]["profile"] == "static"


def test_manifest_endpoint_bad_priority_falls_back_to_one():
    src = _valid_instance_source()
    src["endpoints"] = [
        {"url": "https://a.example/ott/", "priority": "abc"},
        {"url": "https://b.example/ott/", "priority": {"x": 1}},
    ]
    out = validate_repo_manifest(_manifest(sources=[src]))
    assert out is not None
    assert [e["priority"] for e in out["sources"][0]["endpoints"]] == [1, 1]


# ---------------------------------------------------------------------------
# ott_sdk/rule.py
# ---------------------------------------------------------------------------


def test_parse_numeric_ip_literal_huge_digits_is_none():
    # 5000 位十进制串过正则、int() 触 4300 位上限抛 ValueError，94-95 行吸收回 None。
    assert parse_numeric_ip_literal("9" * 5000) is None


def test_url_allowed_skips_blank_entries():
    # "..." 剥点后为空 → 160 行 continue；后一条 example.com 仍能匹配。
    assert (
        url_allowed_by_permissions(
            "https://api.example.com/x", {"network": ["...", "example.com"]}
        )
        is True
    )
    assert (
        url_allowed_by_permissions(
            "https://api.example.com/x", {"network": ["...", ".", 42]}
        )
        is False
    )


def test_stringify_value_dict_without_known_keys_is_empty():
    assert stringify_value({"other": 1}) == ""


def test_stringify_value_fallback_is_str():
    assert stringify_value((1, 2)) == ""  # ADR-724 对象 repr 不驻留


def test_navigate_index_only_missing_bracket_is_empty():
    assert extract_json_path({"a": 1}, "$[0") == ""


def test_navigate_index_only_current_none_midway_is_empty():
    assert extract_json_path([None], "$[0][0]") == ""


def test_navigate_index_only_star_on_non_list_and_empty_is_empty():
    assert extract_json_path({}, "$[*]") == ""
    assert extract_json_path([], "$[*]") == ""


def test_navigate_index_only_star_returns_first_element():
    assert extract_json_path([10, 20], "$[*]") == "10"


def test_navigate_index_only_bad_index_is_empty():
    assert extract_json_path([1, 2], "$[abc]") == ""


def test_navigate_parts_current_none_midway_is_empty():
    assert extract_json_path({"a": None}, "$.a.b") == ""


def test_navigate_parts_star_empty_key_takes_remaining():
    # part "[*]" 本身 key 为空 → 253->258 弧：跳过取 key，直接对列表取剩余路径。
    data = {"items": [{"title": "T1"}, {"title": "T2"}]}
    assert extract_json_path(data, "$.items.[*].title") == "T1"


def test_navigate_parts_star_key_on_non_dict_is_empty():
    assert extract_json_path({"a": [[1, 2]]}, "$.a.b[*]") == ""


def test_navigate_parts_star_on_non_list_is_empty():
    assert extract_json_path({"items": "notalist"}, "$.items[*].title") == ""


def test_navigate_parts_star_after_text_is_kept():
    # part "items[*]title" 里 [*] 之后紧跟 title（无点分隔）→ 264 行进 remaining。
    # 该条目无 title 键：走通 remaining 后取不到 → ""（同时锁定 272 行的回 None）。
    assert extract_json_path({"items": [{"name": "N1"}]}, "$.items[*]title") == ""


def test_navigate_parts_star_no_remaining_returns_first():
    assert extract_json_path({"items": [5, 6]}, "$.items[*]") == "5"


def test_navigate_parts_star_no_item_yields_is_empty():
    data = {"items": [{"title": ""}, {"title": ""}]}
    assert extract_json_path(data, "$.items[*].title") == ""


def test_navigate_parts_list_index_navigation():
    assert extract_json_path({"a": [10, 20, 30]}, "$.a.1") == "20"


def test_navigate_parts_list_index_bad_part_is_empty():
    assert extract_json_path({"a": [10, 20]}, "$.a.x") == ""


def test_navigate_parts_scalar_midway_is_empty():
    assert extract_json_path({"a": 5}, "$.a.b") == ""


def test_extract_json_path_plain_path_without_dollar():
    # 无 $ 前缀：298 行 elif 为假 → 298->300 弧，照常按点分路径取。
    assert extract_json_path({"a": {"b": "V"}}, "a.b") == "V"


def test_extract_json_path_dollar_alone_stringifies_whole():
    # "$" 本身：299 行 raw 置空 → stringify 整体。
    assert extract_json_path("hello", "$") == "hello"


def test_apply_transforms_truncate_clips_to_2000():
    out = apply_transforms_to_entry({"t": "x" * 2500}, ["truncate"])
    assert out["t"] == "x" * 2000


def test_apply_transforms_replace_without_map_is_noop():
    # replace 且无 replace_map → 353 行条件为假 → 下一轮变换，值不动。
    assert apply_transforms_to_entry({"t": "aaa"}, ["replace"]) == {"t": "aaa"}
