# ADR-547: src/ 五处 88%+ 近失叶模块剩余单点盲区目标测试收口（+ 两处不可达分支定性）

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：src/ 五处 88%+ 近失叶模块剩余单点盲区目标测试收口（`tests/test_adr547_src_gaps.py` 新增 55 则）+ 两处不可达分支定性 + 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-546（src/ 三处叶模块收口，其摘要点名下一处缺口即本轮五处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-546 轮，`hidden_files/coverage_adr546_src.txt`）显示 `src/` 整体 81%（19780 句、3237 缺失、5950 分支、665 未走完），其中仅余五处 88%+ 叶模块带缺失行/弧：
- `ott_sdk/normalize.py` 88%（132 句 / 58 分支）：`_read_varint` 的 shift 超限回 None（126-129 行）与 `is_valid_ipfs_cid` 的三处 varint 缺失回 False（158、164、170 行）、`raw[0]` 非 0x01 回 False（155 行）、`ipfs_path_from_github_url` 的 raw 段不足回 None（207 行）、`redact_url` 的 urlparse 抛错回 `<invalid-url>`（222-223 行）未走过——既有测试只覆盖 CIDv0/v1 正常校验与网关派生主路径，varint 截断/超限、短 raw、段不足、非法 IPv6 四类边缘输入语义从未验证。
- `ott_sdk/manifest.py` 88%（215 句 / 112 分支）：`_normalize_revocations` 的非 dict 跳过（81 行）与 pubkey 保留（88 行）、mirrors 的非 dict 跳过（116 行）与无效 url 跳过（119 行）、全无效 mirrors 拒收（129 行）、sources 非 list 回空（145 行）、trust 无 pubkey（156->158 弧）、maintainer 无 name（211->213 弧）、五类 source 的缺字段拒收（286、299、328、345、364、367 行）、`_normalize_source` 末尾 return None（382 行）、`_normalize_endpoints` 的非 list 回空（387 行）、非 dict 跳过（391 行）、无效 url 跳过（394 行）、profile 非法回 static（397 行）、priority 转 int 失败回 1（401-402 行）未走过——既有测试只覆盖最小 manifest 接受与签名往返，撤销/镜像/源条目/端点的脏输入归一化语义从未验证。
- `ott_sdk/rule.py` 87%（209 句 / 136 分支）：`parse_numeric_ip_literal` 的 int() ValueError 吸收（94-95 行）、`url_allowed_by_permissions` 的空条目跳过（160 行）、`stringify_value` 的 dict 无键回空（209 行）与兜底 str()（210 行）、`_navigate_index_only` 的缺 ]（221 行）、中途 current 为 None（224 行）、[*] 非 list/空表（226-227 行）与非空表回首元素（228 行）、int() ValueError 吸收（236-237 行）、`_navigate_parts` 的中途 current 为 None（247 行）、[*] 空 key（253->258 弧）、key 在非 dict 上（257 行）、[*] 后非 list（259 行）、after 非空进 remaining（264 行）、remaining 为空回首元素（267 行）、无元素产出回 None（272 行）、list 索引导航（276-278 行）与 int() 失败（279-280 行）、标量中途（281-282 行）、`extract_json_path` 的无 $ 前缀（298->300 弧）与 "$" 本身（299 行）、`apply_transforms_to_entry` 的 truncate（352 行）与 replace 无 map（353->348 弧）未走过——既有测试只覆盖 JSON path 主路径与变换主路径，导航守卫、空 key、after 拼接、截断、空 map 五类语义从未验证。
- `ott_sdk/refresh_policy.py` 88%（37 句 / 12 分支）：`__post_init__` 的非法 mode 回 on_demand（32 行）与非法 interval 回 0（34 行）、`from_dict` 的非 dict 回缺省（57 行）未走过——既有测试只覆盖三模式到期计算主路径，构造期容错语义从未验证。
- `integration/text_slice_progress_store.py` 88%（36 句 / 4 分支）：`load()` 的读失败回空（29-30 行）、`get_progress` 的非 dict 条目回 None（41-42 行）、`delete_by_hash_key` 的缺 key 不写盘（47->exit 弧）未走过——既有测试只覆盖存取主路径，损坏文件与缺 key 守卫语义从未验证。
- 选取理由：五处均为 88%+ 近失叶模块，每处缺口都是截断/回空/跳过/守卫/拒收/容错语义盲区，全部可在进程内无网络收口；一次收口五处，符合 ADR-532 的做法。`rule.py` 为 87%（低于 90% 门槛三格），但只差 24 行且与 ADR-546 点名的缺口清单同批，顺带收口。

## 决定

1. **新测试 `tests/test_adr547_src_gaps.py` +55 则**，分五组：
- 归一化 ×8：
- `_read_varint`：10 个续读字节把 shift 冲到 70 → 127-128 行回 None，CID 判 False（手工拼 15 字节 raw，`b"\x01\x70" + b"\x80"*10 + b"\x00"*3`，base32 无 padding 前缀恰为 `baf`）。
- `_read_varint`：第二处 varint 数据耗尽 → 129 行 return None，`bafyibaea`（raw `01 70 80 80 80`）164 行回 False。
- `is_valid_ipfs_cid`：cid `"baf"`（body `af` 解码恰为单字节 0x01）首个 varint 无字节可读，158 行回 False。
- `is_valid_ipfs_cid`：mh_code 0x71 不在 (0x12, 0x13) 内，167 行回 False。
- `is_valid_ipfs_cid`：第三处 varint 数据耗尽，170 行回 False。
- 阳性对照：`01 70 12 20 + 32 字节摘要` 的合法 CIDv1 回 True，证明手工拼 CID 的 helper 本身没错。
- `ipfs_path_from_github_url`：raw 形 URL 只有 owner/repo 两段，207 行回 None。
- `redact_url`：`"http://[::1"` 使 urlparse 抛 ValueError，222-223 行回 `<invalid-url>`。
- 刷新策略 ×4：
- `RefreshPolicy(mode="bogus")` → mode 回 `on_demand`（32 行）。
- `interval_seconds=-5` 与 `"60"` → 0（34 行）。
- `from_dict(None)` 与 `from_dict("nope")` → 缺省策略（57 行）。
- 分片进度存储 ×4：
- `load()`：文件内容非 JSON → {}；路径本身是目录（IsADirectoryError）→ {}（29-30 行）。
- `get_progress`：hash 下条目为非 dict → None（41-42 行）。
- `delete_by_hash_key`：缺 key 时文件字节一字不动（47->exit 弧，不写盘）。
- manifest ×19：
- `_normalize_revocations`：非 dict 条目跳过、pubkey 去空白保留、空 content_hash 条目丢弃（81、88 行）。
- mirrors：非 dict 跳过、空白 url 跳过、priority 字符串 "3" 转 int 3（116、119 行）；全无效 mirrors 时整份 manifest 拒收（129 行）。
- sources 非 list（42 与 "nope"）→ []（145 行；42 令变异探针可观测，见“验证”）。
- trust 只有 signature 无 pubkey → 只留 signature 与 required=False（156->158 弧）。
- maintainer 只有 homepage 无 name → 只留 homepage（211->213 弧）。
- 五类 source 缺字段拒收：repository-ref 空白 url（286 行）、ott-script 空 url（299 行）、ott-instance 有效 authority 但 endpoints 为空（328 行）、ott-rule 空白 rule_id（345 行）、ott-bridge 空白 bridge_kind（364 行）与空白 endpoint（367 行）——各条目被丢弃、同批合法源保留。
- `_normalize_endpoints`：endpoints 非 list（42）→ 整源丢弃（387 行）。
- endpoints：非 dict 跳过、空白 url 跳过（391、394 行）；profile "bogus" → "static"（397 行）；priority "abc"（ValueError）与 dict（TypeError）→ 1（401-402 行）。
- 规则解释器 ×19：
- `parse_numeric_ip_literal`：5000 位十进制串过正则、int() 触 4300 位上限抛 ValueError，94-95 行吸收回 None。
- `url_allowed_by_permissions`："..." 条目剥点后为空 → 160 行 continue，后一条 example.com 仍能匹配；全空条目 → False。
- `stringify_value`：无 title/name/text/content/value 键的 dict → ""（209 行）；元组兜底 str() → "(1, 2)"（210 行）。
- `_navigate_index_only`：缺 ]（`$[0`）→ ""（221 行）；中途 current 为 None（`$[0][0]` 在 [None] 上）→ ""（224 行）；[*] 在非 list 与空表上 → ""（226-227 行）、在非空表上回首元素 "10"（228 行）；`$[abc]` 的 int() ValueError → ""（236-237 行）。
- `_navigate_parts`：中途 current 为 None（`$.a.b` 在 {"a": None} 上）→ ""（247 行）；part "[*]" 本身 key 为空 → 253->258 弧，直接对列表取剩余路径得 "T1"；key 在非 dict 上（`$.a.b[*]`）→ ""（257 行）；[*] 后非 list → ""（259 行）；part "items[*]title" 里 [*] 后紧跟 title → 264 行进 remaining，该条目无 title 键 → ""（同时锁定 272 行的回 None）；`$.items[*]` remaining 为空回首元素 "5"（267 行）；两条目 title 均空 → ""（272 行）；list 索引导航 `$.a.1` → "20"（276-278 行）；`$.a.x` 的 int() 失败 → ""（279-280 行）；标量中途 `$.a.b` 在 {"a": 5} 上 → ""（281-282 行）。
- `extract_json_path`：无 $ 前缀的 "a.b" 照常取 "V"（298->300 弧）；"$" 本身 stringify 整体，"hello" → "hello"（299 行）。
- `apply_transforms_to_entry`：2500 字 truncate 到 2000 字（352 行）；replace 且无 replace_map 时值不动（353->348 弧）。
2. **不可达定性（不改生产代码）**：
- `normalize.py` 155 行（`if not raw or raw[0] != 0x01` 的回 False 体）：`"baf"` 前缀强制 body 前两字符为 `af`，base32 前 10 比特恒为 `0000000101`，解码首字节恒为 0x01；空 raw 须 body 为空、即 cid 为 `"b"`，过不了 `startswith("baf")`。该分支恒不可达，是纵深防御，不删。
- `manifest.py` 382 行（`_normalize_source` 末尾 return None）：顶层 kind 检查已限定五种，五个分支各自 return，控制流恒不到达末尾；该行是纵深防御，不删。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr547_src_gaps.py` **55 passed**（首轮 54 passed 一次全过；全量覆盖发现 `rule.py` 余 228 行一处，补 1 则后复核 55 passed；ruff check / format --check 过，首轮 1 处未用导入已删、format 后仍 55 passed）。
- 覆盖率：定向覆盖跑（119 则：新测试 55 则 + 五模块既有测试文件 64 则）后五模块的目标行/弧全部命中（`refresh_policy.py` 100%；`rule.py` 97%——仅余 151、373、375、385-386 行，他处口径由全量其他测试文件覆盖；`normalize.py` 仅余 155 行、`manifest.py` 仅余 382 行，见“已知局限”）；全量 `coverage --branch`（`hidden_files/coverage_adr547_full_run.log`，见下）后五模块：refresh_policy.py 100%、rule.py 100%、text_slice_progress_store.py 100%、normalize.py 99%（仅余 155 行）、manifest.py 99%（仅余 382 行）；`src/` 整体 82%（19780 句、3177 缺失、5950 分支、619 未走完，见 `hidden_files/coverage_adr547_src.txt`）。与 ADR-546 轮相比行缺失 −60（3237→3177）、未走完弧 −46（665→619）；本轮缺口清单的目标行/弧除 155 与 382 两处不可达外已全部消除。
- 变异探针（`hidden_files/probe_adr547_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr547_src_gaps.log`）：
- 变异 **55 个：抓获 48，预期无操作 7，问题 0**。
- 7 处预期无操作：N1–N5（`_read_varint` 的 None 回退被下游 False 校验掩盖：任意替代值仍走 codec/mh_code/mh_len 校验回 False）、U2（空条目 continue 与直落比对等价：host 恒非空、尾点已剥）、U22（replace 无 map 时循环体是空 dict 上的空操作）；行覆盖由定向覆盖跑证明，不删生产代码。
- 探针教训：变异锚点须按源码实测写——U4 的 `return str(value)` 是 197 行的 8 空格版的子串（count 2 次）、U18 的 16/20 空格 else 形在 234-235 行（`_navigate_index_only` 的内层 else）还有一处；断言先行如实拦下两处错锚，改锚后重跑全过。
- 全量：**8389 passed / 0 failed**（上轮 8334/0，+55 恰为本轮新增测试），compare_full_run.py 新增失败 0；覆盖跑（8389 passed）与无覆盖跑（8389 passed）结果一致，无覆盖引入的时序抖动；唯一 warning 为既有 tarfile DeprecationWarning。
- 推送导出已刷新到本轮提交（6 批），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `normalize.py` 155 行与 `manifest.py` 382 行不可达，见“决定”第 2 条；本轮不删、不改生产代码。
- `_read_varint` 的 None 回退（N1–N5）与两处弧（U2、U22）无可观测行为差异：变异探针 7 处预期无操作已证实掏空/改判后行为不变；行覆盖由定向覆盖跑证明，不删生产代码。
- `src/` 整体仍约 81%：下一处缺口须以本轮全量覆盖表再选（如 88%+ 近失模块的下一处单点盲区，或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
