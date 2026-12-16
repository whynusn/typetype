# ADR-528: 无路由器时 API 镜像候选固定顺序启用

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/integration/update_checker.py` 的 `_check_github_api` 无路由器时 API 镜像候选固定顺序启用（生产代码 1 处调用 + 注释）+ `tests/test_update_checker.py` 目标测试（新增 6 则、3 则旧测试按新语义更新、4 则计数更新）+ 文档同步；manifest 链、下载候选、验签口径、路由器排序、QML、运行时门禁一字未动
> 前置：ADR-014（OTA 更新链路：`version.json` Ed25519 签名 + 客户端验签 + 镜像下载）；ADR-519（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-520（manifest 链收口：`manifest_urls=[]` 显式禁用，`_ordered_candidates` 无路由器时保留固定 fallback 顺序）；ADR-521（下载侧收口）；ADR-522（检查侧收口，其已知局限第一条即本轮决策点：无路由器时 API 镜像候选不启用，待后续决策）；ADR-523（编排侧收口，OTA 链五段闭合）。

## 背景

- 孤立的例外：`_check_github_api` 的候选是 `GITHUB_API_MIRRORS if self._router is not None else []`——无路由器时只有主站，主站不可达即直接降级 manifest，不试 API 镜像。而同模块另两处无路由器时都已按固定顺序试全部镜像：`_check_version_manifest` 把完整 `mirrors` 传给 `_ordered_candidates`（无路由器返回 `[primary, *mirrors]`）；`build_download_candidates` 无路由器直接返回直链 + 全部镜像前缀。`_ordered_candidates` 自己的文档也声明“无路由器时保留旧的固定 fallback 顺序”。只有 API 检查这一处把镜像列表清成 `[]`，与模块自身的回退口径自相矛盾。
- 影响面：生产 `create_providers` 恒传 `router=smart_router`，`UpdateChecker` 经 `providers.router` 拿到它，所以生产主路径本来就带镜像；无路由器路径只在直接构造（脚本/测试/降级初始化）与路由器为 `None` 的兜底时出现。本轮改动不改变生产主路径的行为，只补上兜底路径的 API 镜像——路由器挂了也不丢 API 镜像。
- 陈旧镜像不构成漏更新风险：`_check_github_api` 的“版本不新”短路语义（ADR-522 已锁）是首个有可用 tag 的候选即定 verdict，随后 `check_for_update` 仍降级 manifest 链；陈旧镜像报“不新”只会让版本取自已验签的 manifest，不会漏掉更新；镜像返回新版时与主站同款采纳（release notes / 资产同款处理）。
- 成本：仅在主站无响应或 tag 不可用时多一次镜像请求；主站成功时零额外请求。
- 顺带收口的 ADR-522 已知局限第二条：`_check_github_api` 的非字符串 `body`（如数字 / dict）→ `release_notes` 为 `""` 的分支此前未单独立项（现有测试只覆盖字符串 body 与缺 body）。

## 决定

1. **决策：无路由器时 API 镜像候选按 `GITHUB_API_MIRRORS` 声明顺序固定启用**（与 manifest 链 / 下载候选的无路由器回退口径一致）。生产改动 1 处：`_check_github_api` 把 `GITHUB_API_MIRRORS if self._router is not None else []` 改为无条件传 `GITHUB_API_MIRRORS`；`_ordered_candidates` 无路由器时返回 `[主站, *镜像]`（固定顺序），有路由器时仍由路由器排序；模块注释同步（“仅作为 SmartRouteSelector 的显式候选”→ 有路由器时显式候选、无路由器时固定顺序启用）。
2. **其余语义一字不动**：“版本不新”短路（首候选报不新即返回 None、不续试下一候选，由 `check_for_update` 降级 manifest 链）、tag 缺失 / 非字符串 / 空白续试下一候选、非字符串 `body` → `release_notes` 为 `""`、验签与下载口径均不变。
3. **新测试 `tests/test_update_checker.py` +6 则**（77 → 83 则），新增“无路由器 API 镜像收口（ADR-528）”组：
   - 主站无响应→镜像被试且采纳（调用序 `[主站, 镜像]`）×1；主站无 tag→续试镜像×1；主站成功→镜像零额外请求（调用序仅 `[主站]`）×1；首候选报“不新”→镜像绝不被续试、降级 manifest 链取 0.6.0（无路由器版 ADR-522 同款）×1；非字符串 body（数字 / dict / list / 缺失）→ `release_notes` 一律 `""` ×1；主站与镜像均失败→ API 侧返回 None（调用序 `[主站, 镜像]`，manifest 显式禁用）×1。
4. **3 则旧测试按新语义有意更新**（此前锁死“无路由器时 API 只有主站”的旧行为）：`test_api_failure_falls_back_to_manifest`（调用序补镜像为第 2 次）、`test_manifest_primary_unreachable_falls_to_next_mirror`（调用序 `[主站, 镜像, M1, M2]`）、`test_manifest_urls_none_uses_defaults`（调用序补镜像）；另 4 则 `test_get_json_client_*` 的真实 httpx 路径计数由 `1 + len(VERSION_MANIFEST_PATHS)` 改为 `2 + len(VERSION_MANIFEST_PATHS)`（主站 + 镜像 + 5 条 manifest）。
5. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 528 行）+ `docs/ARCHITECTURE.md` 的 OTA 更新行补 ADR-528 说明。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/integration/update_checker.py` | `_check_github_api` 无条件传 `GITHUB_API_MIRRORS`（1 处调用）；`GITHUB_API_MIRRORS` 模块注释同步（+1 行） |
| `tests/test_update_checker.py` | +6 则新测试；3 则旧测试调用序按新语义更新；4 则真实 httpx 路径计数 `1 +` → `2 +` |
| `docs/decisions/528-no-router-api-mirror-fixed-order.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 528 行） |
| `docs/ARCHITECTURE.md` | OTA 更新行补 ADR-528 说明 |

## 验证

- 目标测试：`tests/test_update_checker.py` **83 passed**（原 77 则 + 新增 6 则；首轮 3 则旧测试因锁死旧调用序而失败，逐一核对为行为变更的预期影响后按新语义更新，无静默放宽）。
- 变异探针（`hidden_files/probe_adr528_no_router_api_mirror.py`，改后恢复、恢复后 83 全过）：
  - 变异 M1：无路由器镜像门控恢复（只留主站）→10 则失败（无路由器镜像 3 则 + 真实 httpx 计数 4 则 + 调用序 3 则）。
  - 变异 M2：版本不新 `return None` 改 `continue`→2 则失败（无路由器与有路由器两版不新降级测试）。
  - 变异 M3：`release_notes` 改无条件 `str(body)`→1 则失败（非字符串 body 测试）。
  - 变异 M4：`release_notes` 改恒为空串→4 则失败（字符串 body 正常路径 3 则：`test_api_newer_version_returns_update` / `test_api_without_sha256_completed_from_same_version_manifest` / `test_get_json_client_happy_path_returns_release`；无路由器镜像采纳 1 则：`test_api_mirror_tried_without_router_when_main_unreachable`）。
  - 4 变异全 OK。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（528 行）；编号 001–528 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0（首轮曾报 13/14/1，未定位到具体阶段、输出仅截取尾部；随后两遍完整运行均为 14/14/0，未复现，记为抖动）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr528.txt`）：**7987 passed / 0 failed**（上轮 7981/0，+6 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- ADR-522 已知局限至此全部收口（无路由器镜像候选、非字符串 body 分支）；`load_rule` 的非法 JSON 仍抛 `JSONDecodeError` traceback（ADR-524 已知局限，调试工具定位用，暂不收敛）。
- OTA 链五段（生成 ADR-519、验签 ADR-520、下载 ADR-521、检查 ADR-522、编排 ADR-523）+ 本轮决策收口后，OTA 链暂无已知未收口项；后续候选：剩余无测试脚本的目标测试收口（以 coverage --branch 实测为准）。
