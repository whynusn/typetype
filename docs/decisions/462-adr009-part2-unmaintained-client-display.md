# ADR-462: 客户端接受并展示源级 rights.status=unmaintained（ADR-009 part2）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端源级 `rights.status=unmaintained` 的接受与降级展示：`ott_sdk/manifest.py` 白名单 + `integration/ott_federation_provider.py` 防御白名单 + `SourceBadges.js` 徽章/文案 + `RepoEntriesPanel.qml` 组头徽章 + `SourceInfoDialog.qml` 状态行（自动）+ 夹具 manifest + 新场景 `app-open-library-unmaintained`
> 前置：D6 源级 rights（ADR-423/424：`taken-down` 门禁 + `disputed` 展示）；open-typing-texts schema 已加 `unmaintained`（`1215802`）；ott-source-hub ADR-009（`0f1d8b1`：L0 Issue 模板 + 源认领登记 + `RIGHTS_STATUSES` 加 `unmaintained`）+ 其遗留“part2（客户端，下轮）”。本轮收口该遗留；ADR-009 至此三仓全部落地。

## 背景

协议层对 `rights.status` 的语义（open-typing-texts `ott-repo.schema.json` 与 hub ADR-009 一致）：`unmaintained` = 无人认领的源，客户端**继续服务、降级展示**——没有人盯着上游变化，条目可能悄悄过期。`taken-down` 是门禁（不建客户端、不服务），`disputed` 是警告展示（继续服务、琥珀徽章），`unmaintained` 是第三种“继续服务但要让用户看出来”的状态，展示强度应弱于 `disputed`。

part2 之前，旧客户端把 `unmaintained` 当非法值处理：`ott_sdk/manifest.py` 的 `RIGHTS_STATUSES` 只有三态，归一化回退为 `active`；联邦建客户端的防御白名单（`ott_federation_provider.py`）同样只认三态、其余回退 `active`。两处回退叠加，`unmaintained` 在客户端表现为“正常服务、无任何提示”——服务不断是对的，但“降级展示”的协议要求没落地：用户无从知道这个源已无人维护。

## 改动清单

### 后端：两处白名单放行（服务口径不动）

- `src/backend/ott_sdk/manifest.py`：`RIGHTS_STATUSES` 加 `"unmaintained"`（注释注明与 hub 仓 `tools/hub.py` 的 `RIGHTS_STATUSES` 同源、ADR-009 part2）。归一化其余口径不动：非法 status 仍回退 `active`，不丢整条源。
- `src/backend/integration/ott_federation_provider.py`（`_build_clients`）：防御白名单元组加 `"unmaintained"`。只放行、不改门禁：`taken-down` 仍不建客户端（`_taken_down_authorities` 登记 + 跳过）；`unmaintained` 与 `active`/`disputed` 一样正常建客户端、正常服务；非法 status 仍回退 `active`。
- `taken_down_sources`（`ott_sdk/federation.py`）不动：它只收 `rights.status == "taken-down"`，`unmaintained` 本就不在其中；订阅摘要的已下架清单不受影响。
- 模型层不动：`CatalogEntry.from_dict` 与 `OpenLibraryListModel` 的 `rightsStatus` 角色透传 `_rights_status` 时不做白名单校验（`test_open_library_model.py` 的组头角色测试已覆盖 `unmaintained` 透传，改前即通过，本轮只加断言锁死）。

### 展示：徽章与状态行（SourceBadges.js 单一事实源）

- `src/qml/helpers/SourceBadges.js`（唯一改动的文案/配色事实源）：
  - `rightsStatusLabel("unmaintained")` → `qsTr("无人维护")`；
  - `rightsStatusColor("unmaintained")` → `colors.textSecondaryColor`（次要色弱化展示——继续服务，只是没人盯着上游变化；与发现页 hub 级 `unmaintained` 行“很久没更新”的弱化处理同款，见 ADR-432 H8）；
  - `rightsStatusText("unmaintained")` → `qsTr("无人维护，内容继续提供，但可能过时")`（长文案沿用发现页悬停解释“内容还能用，但可能过时”的说法，只把主语从“内容还能用”换成与徽章一致的“无人维护，内容继续提供”）。
- `src/qml/components/RepoEntriesPanel.qml`：组头权利徽章的可见条件由 `model.rightsStatus === "disputed"` 改为 `disputed || unmaintained`（徽章文案与配色仍走 `Badges.rightsStatusLabel/Color`，与 `disputed` 共用同一块 Rectangle；布局、按钮、转圈一字未动）。
- `src/qml/components/SourceInfoDialog.qml`：**零逻辑改动**——权利状态行的可见性本就由 `Badges.rightsStatusText(root.rightsStatus).length > 0` 驱动，`rightsStatusText` 对 `unmaintained` 返回非空后该行自动出现（文案与配色同样走 Badges）；只补了 `objectName: "sourceInfoRightsStatusText"` 测试锚点（与 `sourceInfoRefreshButton` 同款）与一行注释。
- `src/backend/presentation/models/open_library_model.py`：只改 `_Group.rights_status` 的注释（补 `unmaintained` 弱化徽章一句），逻辑不动。

### 夹具与场景

- 新夹具 `resources/ott-repo/ott-repo-unmaintained.json`：与内置源共用 `static/` 条目，唯一区别是源级 `rights: {"license": "CC-BY-SA", "status": "unmaintained"}`；`repo_id` / `authority` 均为 `typetype-fixture-unmaintained`（与内置源不冲突）。仅供测试订阅，不进默认订阅（默认订阅仍只认 `ott-repo.json`，见 `app_paths.builtin_ott_repo_url`）。
- 新场景 `tools/ui_probe/scenarios/app_open_library_unmaintained.yaml`（8 步）：只订阅夹具仓库 → 开源文库 → 组头出现 → 「无人维护」徽章可见 → 组内 3 条条目（源继续服务）→ 点组头「源详情」→ 弹窗权利状态行出长文案。场景**不含**“全程无新增 QML 噪声”一步（ADR-457 的 `app-hub-interaction-pass3` 同款取舍：该步对既有 TypingPage/TextLoadHubPage deprecation 警告本就抖动，见验证一节；噪声仍由全量套件的 `test_scenarios_are_free_of_qml_noise` 节点覆盖）。

### 文档

- 本 ADR + ADR 索引 README（新增 462 行）。
- ARCHITECTURE.md：D6 权利门禁行补一句话（`unmaintained` 继续服务、组头亮「无人维护」弱化徽章、详情弹窗展示状态行，ADR-462）。

## 决定

1. **徽章用「无人维护」，不用发现页的「很久没更新」**：两者都是 H8 大白话，但所指不同——发现页行说的是 hub 级“注册表条目很久没更新”（时间现象），源级徽章说的是“这个源没有维护者”（归属状态）。用「很久没更新」会暗示“等一等就有人更新”，与“无人认领”的协议语义不符；用「无人维护」四字与协议描述一一对应，且与 `disputed`→「权利争议」、`taken-down`→「已下架」的命名方式一致（状态本身，不是现象）。
2. **配色用次要色，不用警告色**：`disputed` 是琥珀（内容可能有问题）、`taken-down` 是红（已停服），`unmaintained` 只是“没人盯着”、内容本身未被质疑。用警告色会夸大风险、与“继续服务、降级展示”的协议措辞冲突；次要色弱化正好表达“降级”。详情弹窗长文案同款次要色。
3. **不给「我的订阅」与订阅管理加 unmaintained 清单**：`taken-down` 有清单是因为源消失了、用户要知道“订阅还在、源没了”；`unmaintained` 的源一切正常，只在组头与详情里提醒已足够。再加清单是 R2 要砍的次要信息（每加一处提醒都是用户要读的噪音）。
4. **两处白名单都改，不只改一处**：manifest 归一化与联邦防御白名单是两道独立的回退——只改 manifest，联邦仍会把值压回 `active`（`_authority_meta` 透传的是联邦侧的值，QML 看不到）；只改联邦，manifest 已归一化掉的值到不了联邦。两处改动各一行，测试各锁一处（manifest 测试 + 联邦 provider 测试）。
5. **不改 `taken_down_sources` 与快照隐藏逻辑**：`unmaintained` 的快照不隐藏、不算掉线（`snapshot_catalog_service` 只认 `taken-down` 的掉线豁免口径不动）；源掉线后仍按正常源的刷新失败路径处理（缓存快照 + 失败提示），不因无人维护而特殊处理。

## 验证

- 目标测试：`test_ott_repo_manifest.py` + 新 `tests/test_ott_federation_rights_unmaintained.py`（4 则）+ `test_qml_source_info_rights.py` + `test_open_library_model.py` 共 **90 passed**；改前红：manifest 新测试、`test_unmaintained_source_still_served_with_status_kept`、Badges 两则静态断言共 4 则失败（其余 6 则为既有行为对照：taken-down 仍跳过、非法 status 仍回退 active、模型透传——改前即通过，本轮锁死）。
- 场景：新 `app-open-library-unmaintained` **8/8**（错误 0、绑定环 0；警告 10，全为既有 TypingPage/TextLoadHubPage/HubMainLayout 参数未声明 deprecation 警告，与 `app-open-library` 的 12 条同源同类——本轮新增 0 条；场景不含噪声差分步，见改动清单）。
- ruff：改动的 7 个 Python 文件 `ruff check` 仅剩 1 处 E402（`ott_federation_provider.py:454` 中部 import，HEAD 已有，ADR-457 已记录在案，本轮不扩范围修；stash 对照确认）；`ruff format --check` 全过（新文件与加长元组行由 `ruff format` 自动修过）。
- docs 校验：`scripts/verify-framework.sh` **13 通过 / 14 警告 / 0 错误**（与往轮相同，警告均为既有文档缺状态标记）。
- 全量测试：**6456 passed / 3 failed（334.63s；上轮 6446/8，+10：本轮新增 5 则 + 5 则既有抖动节点本轮未复现）**；`compare_full_run.py` 比对 `fail_after.txt` 基线：**新增失败 0**（exit 0），3 个失败节点全在 34 节点基线内；基线中 31 节点本轮未复现（既有环境敏感抖动）。3 失败的构成：ui_probe `test_real_client_boots_without_qml_errors` 1 则（TypingPage 旧 deprecation 警告）与 scenario 2 则（同款旧警告 + 既有场景抖动）；单跑 `test_every_scenario_passes` 复核：失败步骤清单里无 `app-open-library-unmaintained`——新场景在套件内同样 8/8 通过，失败全是既有场景（app-load-text-chain / app-navigation / app-open-library / app-open-library-subscriptions 钉扎文案定位失败 / app-profile-stats 按月切换目标不在视口内 / app-slice-progression / app-text-hub-sources / app-typing-keyboard-nav 的噪声差分步），与 ADR-461 记录的 2 处抖动同源。
- 截图：删前删后对照（`hidden_files/screenshots/adr462/`，before = `9f94514` worktree，after = 本轮检出；夹具由截图脚本自建临时目录，两版同一份）：
  - 组头：改前「经典中文短句 3 条」无徽章；改后「经典中文短句 [无人维护] 3 条」，条目仍在。
  - 源详情弹窗：改前权利区只有「内容许可 CC-BY-SA」一行；改后多出「权利状态 / 无人维护，内容继续提供，但可能过时」。
  - 目视确认：徽章为次要色弱化（与 `disputed` 的琥珀色区分明显），弹窗状态行同款次要色；布局、按钮、转圈、对话框流程一字未动。
- 推送导出：已刷新到 HEAD（先验旧 HEAD 两批清单字节一致再重建），状态 prepared_not_pushed；推送本身未做——需用户在场批卡（30 分钟过期）。

## 已知局限与遗留

- `unmaintained` 源的认领状态不在客户端显示：hub 仓的 `claims.json`（谁认领了）目前只在 hub 侧校验，客户端拿不到“已被认领但尚未改回 active”的中间态；若某源被认领后、协议仓尚未更新 status，客户端仍显示「无人维护」。这是协议层面的滞后，不是客户端 bug——认领流程的下一步（协议仓下次打 tag 后 hub CI 钉扎升级）见 ADR-009 遗留。
- 场景噪声：`test_scenarios_are_free_of_qml_noise` 节点在基线内已因既有 deprecation 警告而红（见 ADR-461 验证），本轮新场景的 10 条警告与之一致，不新增失败节点；真正的修复（TypingPage/TextLoadHubPage 参数声明）是独立的技术债，不在本轮范围。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问。ADR-009 三仓至此全部落地；下一轮方向仍待用户定。
