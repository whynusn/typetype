# ADR-522: 检查侧目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`src/backend/integration/update_checker.py` 检查侧目标测试收口（`tests/test_update_checker.py` 新增 16 则）+ 文档同步；生成侧（ADR-519）、验签侧（ADR-520）、下载侧（ADR-521）、QML、运行时门禁一字未动
> 前置：ADR-014（OTA 更新链路：`version.json` Ed25519 签名 + 客户端验签 + 镜像下载）。ADR-519 收口了 OTA 签名链的生成侧，ADR-520 收口了验签侧的镜像降级链，ADR-521 收口了下载侧；本轮收口 OTA 链的最后一段：检查侧（`_get_json` 真实 httpx 路径、`_check_github_api` tag 处理与版本判定、`_parse_api_assets` 资产解析、`_verify_manifest_signature` 密钥与签名拒绝分支）此前只有注入路径与 happy path 测试，真实客户端路径与边界语义均无目标测试。

## 背景

- 真实 httpx 路径无测试：`_get_json` 的注入分支（`fetch_json`）有完整覆盖，但未注入时走的 `self._client.get` 路径——`get` 抛错、`raise_for_status` 报 HTTP 错误、`response.json()` 抛 `ValueError`、返回非 dict——此前均无断言。一旦某次重构把 `except httpx.HTTPError` 收窄或把 `isinstance(data, dict)` 守卫删掉，全量仍绿，但真实客户端会在一次坏响应后把 list 当 dict 取 `tag_name` 而崩溃，或把解析失败误报成“无更新”。
- API tag 缺失语义无测试：`_check_github_api` 对 `tag_name` 缺失 / 非字符串 / 空白的处理是“续试下一候选”，此前只有“主站失败降级 manifest”的测试，没有“主站返回了响应、但 tag 不可用时续试 API 镜像”的断言——若有人把 `continue` 改成 `return None`，镜像候选形同虚设，全量仍绿。
- API“版本不新”的短路语义无测试：首候选报“版本不新”时 `_check_github_api` 直接返回 `None`（不续试下一候选），再由 `check_for_update` 降级 manifest 链。此前只有“同版本返回 None”的测试，没有“首候选不新、镜像有新版、manifest 也有新版时取 manifest 而非镜像新版”的断言——若有人把 `return None` 改成 `continue`，API 镜像的新版会越过 manifest 降级链被直接采纳，绕过“API 权威、manifest 降级”的分层。
- 资产 `url` 键回退无测试：`_parse_api_assets` 的 `browser_download_url` 缺失时回退 `url` 键、两键皆无时为空串，此前只有 `browser_download_url` 主路径测试——GitHub 企业版 / 代理返回的 release 若只给 `url`，资产会静默变成空链接，下载永远失败。
- 资产过滤边界无测试：`_parse_api_assets` 对非 list 输入、非 dict 项、无名 / 空白名项的跳过，此前只有 manifest 侧资产过滤（ADR-520）的测试，API 侧同款过滤无断言。
- 验签拒绝分支无测试：`_verify_manifest_signature` 的空公钥、畸形公钥 hex、长度不足的公钥、畸形签名 hex、空签名此前只有“合法 hex 但错 key 的签名被拒”（ADR-520 继承的坏签名测试）的断言——若有人把 `except (ValueError, TypeError, InvalidSignature)` 收窄，畸形 hex 会直接抛到调用方，`_check_version_manifest` 的逐级回退被异常打断，整条 manifest 链一次坏签名就全灭。

## 决定

1. **新测试 `tests/test_update_checker.py` +16 则**（77 则：原 61 则 + 新增 16 则），分四组：
   - `_get_json` 真实 httpx 路径 ×5：`client.get` 抛 `httpx.ConnectError`→None（API 主站 + 5 条 manifest 候选逐一尝试，`get` 调用 6 次）；`raise_for_status` 报 `HTTPStatusError`→None；`response.json()` 抛 `ValueError`→None；`response.json()` 返回非 dict（list）→None；注入真实形态的 mock 客户端返回合法 release→正常返回 `github_api` 信息（锁真实路径本身可用）。
   - `_check_github_api` tag 处理与版本判定 ×6：tag 缺失 / 非字符串 / 空白→续试下一候选（镜像返回新版即采纳）；全部候选 tag 缺失→`_check_github_api` 与 `check_for_update` 均返回 None（manifest 链显式禁用）；`V0.6.0` 大写前缀正常解析为 `0.6.0`；首候选报“版本不新”→`_check_github_api` 直接返回 None（镜像的 0.7.0 绝不被续试），`check_for_update` 降级 manifest 链取 0.6.0（锁“API 权威、manifest 降级”的分层）。
   - `_parse_api_assets` 资产解析 ×2：仅 `url` 键→取该值、两键并存→`browser_download_url` 优先、两键皆无→空串（端到端）；非 list / 非 dict 输入→`[]`、非 dict 项 / 无名 / 空白名项跳过、`sha256` 键前缀与大小写归一化（直接调静态方法）。
   - `_verify_manifest_signature` 拒绝分支 ×3：空公钥 / 畸形公钥 hex / 长度不足公钥（16 字节）/ 畸形签名 hex / 空签名 / 合法 hex 错 key 签名一律 False，正签与 `ed25519:` 前缀公钥 / 签名一律 True（直接调方法）；畸形公钥 hex 与畸形签名 hex 经 `check_for_update` 端到端同样拒绝（各镜像逐一拒绝后返回 None）。
2. **生产代码一字不动**：检查逻辑、候选构造、验签口径均未改；本轮只加测试与文档同步。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_update_checker.py` | +16 则：真实 httpx 路径×5、API tag 处理与版本判定×6、资产解析×2、验签拒绝分支×3（含 `_router_with_api_mirror` / `_mock_client_response` 两个局部 helper） |
| `docs/decisions/522-check-side-target-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 522 行） |
| `docs/ARCHITECTURE.md` | “OTA 更新”节：`UpdateChecker` 行补检查侧目标测试说明 |

## 验证

- 目标测试：`tests/test_update_checker.py` **77 passed**（原 61 则 + 新增 16 则）。
- 变异探针（`hidden_files/probe_adr522_check_side.py`，改后恢复、恢复后 77 全过）：
  - 变异 M1：`_get_json` 客户端路径去掉 `isinstance(data, dict)` 守卫→非 dict 响应测试 1 则失败，其余 76 则通过。
  - 变异 M2：`_check_github_api` tag 缺失 `continue` 改 `return None`→续试测试 3 则失败，其余 74 则通过。
  - 变异 M3：版本不新 `return None` 改 `continue`→不新降级 manifest 测试 1 则失败，其余 76 则通过。
  - 变异 M4：`_parse_api_assets` 去掉 `url` 键回退→url 回退测试 1 则失败，其余 76 则通过。
  - 变异 M5：`_verify_manifest_signature` 的 `except` 只留 `InvalidSignature`→验签拒绝测试 3 则失败（畸形 hex 直接抛错），其余 74 则通过。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`.venv`）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（522 行）；编号 001–522 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr522.txt`）：**7716 passed / 0 failed**（上轮 7700/0，+16 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 无路由器时 API 镜像候选不启用：`_check_github_api` 的候选是 `GITHUB_API_MIRRORS if self._router is not None else []`——无路由器时只有主站，主站不可达即直接降级 manifest，不试 API 镜像。这是既有设计（镜像排序依赖路由器），本轮只锁定现有语义（续试发生在有路由器时）；是否让无路由器时也固定顺序试 API 镜像，待后续决策。
- `_check_github_api` 的非字符串 `body`（如数字 / dict）→ `release_notes` 为 `""` 的分支未单独立项（现有测试只覆盖字符串 body 与缺 body）；`_build_manifest_info` 的 `version` 非字符串 / 空白分支已由 ADR-520 覆盖。
- `download()` 的镜像重试编排（调用方换下一镜像的循环）在 `UpdateAdapter` 侧，仍无目标测试——下轮候选。
- `scripts/debug_rule.py`（102 行，无目标测试）与 `scripts/char_stats_sync.py`（1222 行，脚本入口形态）等剩余无测试脚本——后续自洽收口点候选。
