# ADR-520: 验签侧镜像降级链目标测试收口 + 空清单禁用修复

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`src/backend/integration/update_checker.py` 验签侧镜像降级链目标测试收口（`tests/test_update_checker.py` 新增 19 则）+ `manifest_urls=[]` 构造器修复（`or` 掩盖导致空清单守卫不可达）+ 文档同步；生成侧（ADR-519）、QML、运行时门禁一字未动
> 前置：ADR-014（OTA 更新链路：`version.json` Ed25519 签名 + 客户端验签 + 镜像下载）。两条门禁链已于 ADR-518 闭合（478→518），ADR-519 收口了 OTA 签名链的生成侧；本轮收口验签侧的另一半：镜像降级链（`_check_version_manifest` / `_ordered_candidates` / `_build_manifest_info` + API→manifest 的 sha256 补齐）此前只有单候选 happy path 测试，逐级回退、路由器容错、hash 补齐边界均无目标测试。

## 背景

- 降级链逐级回退无测试：`_check_version_manifest` 按序试 5 个 `version.json` 候选（raw → jsDelivr → 3 个 ghproxy 系），此前测试只覆盖“主清单一次成功”与“单候选坏签名拒绝”。主清单不可达 / 坏签名 / 版本不新 / 缺 version 键 / 非 dict 响应 / 拉取抛错时是否继续试下一镜像，全部无断言——回退循环一旦被改成只试首个候选（如切片 `[:1]`），全量仍绿，但一个镜像挂掉就断更。
- 坏签名不得毒化整条链：单个镜像被投毒（返回坏签名清单）时，旧行为无测试锁定——若实现改成“验签失败即整体拒绝”，攻击者控制任一镜像即可 DoS 全部更新；正确语义是“该候选作废、继续下一镜像”，本轮把它锁进测试。
- API→manifest 的 sha256 补齐无边界测试：`check_for_update` 在 API 资产缺 hash 时用同版本已验签清单补齐（ADR-014 决策 2）。同版本补齐 / 版本不一致不补 / API 已有 hash 时不查清单 / 清单链全灭时仍返回 API 结果，四条边界此前均无测试。
- 写测试时抓到一个真 bug：构造器 `self._manifest_urls = list(manifest_urls or VERSION_MANIFEST_PATHS)` 把显式空列表 `[]` 当 falsy 换成默认链——`_check_version_manifest` 开头的 `if not self._manifest_urls: return None` 空守卫因此不可达，显式传 `[]` 想禁用 manifest 链实际仍在查 5 个默认 URL。与 ADR-519 的 `--out` 默认值掩盖同款：`or` 把“显式空”与“未传”混为一谈。本轮先写测试、再修 bug：空清单测试先按“禁用链”写，跑红后定位到 `or`，改一字（`is not None` 区分）后全绿。
- `download_mirrors` 的同款 `or` 不动：`update.mirrors` 默认 `[]` 在配置层即表示“用内置链”（`docs/reference/config.md`），且生产调用方 `container.py` 已显式 `mirrors or None`，无不可达守卫，语义一致。

## 决定

1. **新测试 `tests/test_update_checker.py` +19 则**（41 则：原 22 则 + 新增 19 则），分四组：
   - 降级链逐级回退 ×10：主清单不可达→下一镜像接受（含 API→主→镜像的调用顺序断言）；主清单坏签名→下一镜像接受（投毒不毒化整条链）；主清单版本不新→下一镜像的新版本接受；主清单缺 version 键→下一镜像接受（`_make_manifest_raw` 对任意 payload 签名）；主清单非 dict 响应→下一镜像接受；主清单拉取抛 `ConnectError`→下一镜像接受；全部镜像失败→`None`；全部镜像版本相同→`None`；显式空清单禁用链（见决定 2）；`manifest_urls=None` 用默认链（首候选即 `VERSION_MANIFEST_PATHS[0]`）。
   - 候选排序与路由器容错 ×3：无路由器时 `_ordered_candidates` 保留固定顺序；路由器 `ordered_candidates` 抛错→退回固定顺序、主清单仍接受；路由器 `record` 抛错→检查结果不受影响（统计失败不影响更新流程）。
   - API→manifest 的 sha256 补齐 ×4：API 资产缺 hash + 同版本清单→补齐且保留 API 的 source / release_notes；清单版本与 API 不一致→不补（不同版本资产集合不可混用）；API 已有 hash→不查清单（调用记录里无 manifest URL）；API 有新版但清单链全灭→仍返回 API 结果（hash 为空，下载时再由 sha256 校验拒绝）。
   - 清单资产结构过滤 ×2：`assets` 非 list→接受且资产为空；资产项非 dict / 无 name / 空白 name 跳过，`sha256:` 前缀 + 大写归一化为小写裸 hex、`None` 归一化为空串。
2. **修 `manifest_urls` 构造器**：`list(manifest_urls or VERSION_MANIFEST_PATHS)` 改为 `manifest_urls is not None` 时 `list(manifest_urls)`、否则默认链；docstring 同步注明“显式空列表表示禁用 manifest 链”。生产调用方从不传 `manifest_urls`（`container.py` 只传 `download_mirrors` 与 `router`），行为不变；显式 `[]` 至此真正禁用链，`_check_version_manifest` 的空守卫可达。
3. **其余验签逻辑一字不动**：降级顺序、验签口径（canonical JSON + Ed25519）、版本比较、下载 sha256 校验均未改；本轮只加测试与一个构造器分支。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `src/backend/integration/update_checker.py` | `manifest_urls` 构造器：`or` → `is not None` 区分（1 处）+ docstring 注明空列表禁用链 |
| `tests/test_update_checker.py` | +19 则：降级链逐级回退×10、候选排序与路由器容错×3、API→manifest sha256 补齐×4、清单资产结构过滤×2 |
| `docs/decisions/520-manifest-fallback-chain-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 520 行） |
| `docs/ARCHITECTURE.md` | “OTA 更新”节：`UpdateChecker` 行补降级链目标测试与 `manifest_urls=[]` 禁用语义说明 |

## 验证

- 目标测试：`tests/test_update_checker.py` **41 passed**；与生成侧合跑（`tests/test_gen_version_manifest.py`）**76 passed**。
- 变异探针（新测试对回归的抓获能力，改后恢复、恢复后 41 全过）：
  - 变异 1：`_check_version_manifest` 只试首个候选（`[:1]`，模拟回退循环被砍）→ 6 则失败（6 条逐级回退测试），其余 35 则通过。
  - 变异 2：构造器改回 `manifest_urls or VERSION_MANIFEST_PATHS`（复现本轮修掉的 bug）→ 空清单禁用测试 1 则失败，其余 40 则通过。
  - 首次跑通前：空清单禁用测试直接跑红定位（`_manifest_urls` 是 5 个默认 URL 而非 `[]`），不是事后复盘发现。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（520 行）；编号 001–520 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr520.txt`）：**7680 passed / 0 failed**（上轮 7661/0，+19 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `UPDATE_PUBKEY` 仍是测试密钥占位（ADR-014 决策：正式发布前换正式发布 key，私钥存 GitHub secret `UPDATE_SIGNING_SECRET_KEY`）；本轮测试用现生 keypair，与占位符解耦，换 key 不影响测试。
- 降级链“首个新版清单即接受”：若主清单版本陈旧、镜像清单版本更新，接受镜像的新版本；各镜像版本不一致时不做跨镜像取最新——与既有行为一致，本轮只锁定、不改策略。
- 路由器排序只影响候选尝试顺序，不影响验签：任何候选的清单都必须过同一 Ed25519 验签，坏签名镜像无论排第几都只会被跳过、不会被接受。
- `download_mirrors` 仍用 `or` 语义：显式空列表即默认内置下载镜像链（配置文档口径），与 `manifest_urls=[]` 禁用链的语义不同，两处已在 ADR 正文与 docstring 各自注明。
