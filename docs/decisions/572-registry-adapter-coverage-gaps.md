# ADR-572: registry_adapter 剩余单点盲区目标测试收口（82%→100%）

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`registry_adapter.py`（OTT Repo 联邦目录适配层）剩余单点盲区目标测试收口（`tests/test_adr572_src_gaps.py` 新增 59 则）；生产代码零改动；QML 一字未动
> 前置：ADR-571（其“下轮候选”点名 `registry_adapter.py` 87 缺失；本轮全部收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-571 轮，`hidden_files/coverage_adr571_src.txt`）显示 `src/` 整体 88%（19783 句、2060 缺失、341 未走完弧），其中 `src/backend/presentation/adapters/registry_adapter.py` 82%（590 句 / 87 缺失 / 36 未走完弧）。
- 本轮只收 `registry_adapter.py`；该文件至此全文件收口。
- 本轮缺口逐项（ADR-571 轮全量报告），按方法分组：
- 订阅入口：`previewRepoManifest` 空地址分支（152-153）、`addRepo` 空地址（183-184）/ 未注入配置（187-189）/ 写配置异常（198-199）。
- `_registry_hub_ipfs_cid`：hubs 非列表（214）、hub 非 dict / manifest_url 非字符串 / manifest_url 不匹配三处 `continue`（217、220、222）、无匹配 hub 收尾（227）。
- `removeRepo`：取 repo_id 异常（253-254 属 `setRepoPinnedRef`——见“复核补遗”）、钉扎扫描配置缺失弧（271->276）/ 订阅不匹配弧（273->272）、未删跳过清理弧（281->293）、删除后重发快照异常吞掉（290-291）、删除异常（294-295）。
- `setRepoEnabled`：配置缺失弧（304->306）、写配置异常（311-312）。
- `confirmRepoTrust` / `rejectRepoTrust`：整函数从未被直接调用——此前只有 QML 静态引用测试，两个函数体（319-327、334-342）全部缺失。
- `_emit_cached_entries` 读快照异常（351-352）；`refreshRepo` 空地址（383）与循环两条弧（空配置 390->394、不匹配 391->390）。
- `_on_repos_load_failed`（426-427）、`_set_repos_loading` 同值不发信号弧（430->exit）、`repos_loading` 属性（436）。
- `refreshRegistryIndex` 加载中守卫（458）、`_load` 的 fetcher=None 分支（469）。
- `_claims_lookup` claims 非列表（511）；`_annotate_claims` 非 dict 条目保留（541-542）。
- `_sync_subscribed_ipfs_cids`：配置缺失（558）、hub 非 dict（561）、manifest_url 非字符串/空串（565）。
- `registry_loading` 属性（583）；`loadFederatedEntries` 读缓存异常（604-607）；`_revalidate_entries` 的 catalog=None 回退（621）。
- `_clear_refreshing_repo_if` 序号不匹配弧（680->exit）；`_stop_revalidate_timeout_if_idle` 进行中不停车弧（711->exit）。
- `_set_refreshing_authority` 两分支（769-772）、`_begin_refreshing_authority` 空 authority（777）/ 重复 begin 两条弧（779->782、783->786、786->exit）、`_end_refreshing_authority` 未在集合（792）/ 序号不匹配（794）、`_clear_all_refreshing_authorities` 本体（806-810）、`refreshing_authorities` 属性（820）。
- `refreshSourceEntries` 空 authority（836）、`_on_source_entries_refresh_failed` 整函数（898-910）、`refreshRepoEntries` 空 repo_id（925）、`refreshAllSources` 加载中守卫（988）。
- `source_statuses`：未装配（1060-1061）与读失败（1064-1066）。

## 决定

1. **新测试 `tests/test_adr572_src_gaps.py` +59 则**，分 14 组：
- A 订阅入口 ×4：预览空地址（A1）、添加空地址（A2）、添加未注入配置（A3）、添加写配置异常（A4）。
- B `_registry_hub_ipfs_cid` ×5：hubs 非列表（B1）、hub 非 dict 跳过（B2）、manifest_url 非字符串跳过（B3）、manifest_url 不匹配跳过（B4）、无匹配 hub 收尾（B5）。
- C `removeRepo` ×5：未注入配置跳过清理仍刷新（C1）、不匹配订阅钉扎保持空串（C2）、未删跳过清理（C3）、重发快照异常吞掉（C4）、取 repo_id 异常（C5）。
- D 启用/信任 ×8：启用未注入配置（D1）、启用写配置异常（D2）、确认信任成功（D3）、确认信任未注入配置（D4）、确认信任异常（D5）、拒绝信任成功（D6）、拒绝信任未注入配置（D7）、拒绝信任异常（D8）。
- E `_emit_cached_entries` ×1：读快照异常吞掉（E1）。
- F `refreshRepo` / repos 回调 ×6：空地址（F1）、空配置循环零次（F2）、不匹配订阅跳过 manifest 刷新（F3）、`_on_repos_load_failed`（F4）、同值不发信号（F5）、`repos_loading` 属性（F6）。
- G 注册表索引 ×5：加载中守卫（G1）、fetcher=None 走标准库抓取分支（G2）、claims 非列表（G3）、非 dict 条目保留 + 匹配条目注认领且原 dict 不污染（G4）、`registry_loading` 属性（G5）。
- H `_sync_subscribed_ipfs_cids` ×3：未注入配置（H1）、hub 非 dict 跳过（H2）、manifest_url 非字符串/空串跳过（H3）。
- I 条目加载 ×2：读缓存异常发失败（I1）、revalidate 未装配 catalog 走 federation（I2）。
- J 序号/超时守卫 ×2：repo 序号不匹配不清标记（J1）、revalidate 进行中不停车（J2）。
- K refreshing authority 集合 ×7：非空进集合/空串清空（K1）、begin 空串（K2）、重复 begin 只更新序号不重发信号（K3）、end 未在集合（K4）、end 序号不匹配（K5）、清空全部发两信号（K6）、`refreshing_authorities` 返回副本（K7）。
- L 源/repo 级刷新 ×4：源级刷新失败只发源状态（L1）、空 authority（L2）、空 repo_id（L3）、全部刷新加载中守卫（L4）。
- M `source_statuses` ×2：未装配（M1）、读失败（M3）。
- N 全量复核补遗 ×5：钉扎异常（N1）、CID 同步 hubs 非列表（N2）、revalidate 已装配 catalog 路径（N3）、`_registry_hub_ipfs_cid` 非字符串 CID 短路弧（N4）、CID 同步非字符串 CID 跳过（N5）。
2. **测试夹具**：复用 `tests/test_registry_adapter.py` 的 `DummyThreadPool`（捕获 worker 不真执行）与 `_build_adapter`；`runtime_config` 用 `MagicMock` + `SimpleNamespace` 订阅条目（`url`/`pinned_ref` 显式赋值）；worker 同步执行走 `pool.started_workers[i].run()`；QTimer 在无事件循环的测试线程里无法真正激活（Qt 警告 "Timers can only be used with threads started with QThread"），J2 不断言 `isActive()`、改记 `stop()` 调用（进行中不停、结束后停）；G2 经 `monkeypatch.setattr(adapter_mod, "fetch_registry_index",...)` 隔离真实抓取；M1 的可观测点是日志——`source_statuses` 的 try/except 本身已兜底 catalog 为 None（AttributeError 也返回 `{}`），显式守卫丢掉后行为上只多一条警告，故 M1 经 `monkeypatch.setattr(adapter_mod, "log_warning",...)` 断言未注入时零警告；字面值断言纪律（ADR-567 B5 教训）——期望值一律用字面值。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。`confirmRepoTrust` / `rejectRepoTrust` 整函数此前只有 QML 静态引用、从未被直接调用——本轮 D3–D8 首次直接驱动，行为与文档一致，无偏差。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr572_src_gaps.py` **59 passed**（首轮 54 全过后全量复核发现 3 处残缺，补 N1–N3；另补 N4–N5 两则短路弧锁定；随后 ruff check 全过，ruff format 后复跑仍 59 全过）。
- 变异探针（`hidden_files/probe_adr572_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr572_src_gaps.log`）：
- 变异 **53 个：抓获 53，预期无操作 0，问题 0**。首轮 48 个抓获 46：B1 与 M1 漏网——B1 的 `hubs="not-a-list"` 是字符串、可迭代、逐字符都被“非 dict 跳过”，丢检查后行为不变；M1 的显式守卫被 try/except 兜底、返回值不可观测。已修复：B1 与 N2 的 hubs 改取不可迭代的 123（丢检查即抛 TypeError）；M1 改断言零警告调用（见“决定”第 2 条）。K5 变异（序号检查丢掉）一次抓获 2 则（K4 end 未在集合 + K5 end 序号不匹配：未知 authority 调 `.remove` 抛错、旧序号也清标记），属同一语义点的两次观测。
- 全量：**9250 passed / 0 failed**（上轮 9191，+59 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`registry_adapter.py` 82%→**100%**（87→0 缺失，36→0 未走完弧），该文件收口；`src/` 整体 88%→**89%**（19783 句、2060→1973 缺失、341→305 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- B1/N2 的防御分支只在 hubs 取到非列表值时触发：真实调用方传的 payload 恒为 dict、`hubs` 恒为列表；若未来上游改形状，这两则测试即为回归锁。
- G2 的 `_load` 成功路径经 monkeypatch 的假索引断言：真实抓取（标准库直抓）不在本轮断言内，由 `ott_sdk.registry` 自身测试覆盖。
- J2 的超时表只断言 `stop()` 调用与否：QTimer 在无事件循环的测试线程里不真正激活，真实 45s 到点行为由既有超时测试（`test_refresh_repo_timeout_*` 等）覆盖。
- M1 的守卫可观测点只是日志：返回值层面 try/except 已兜底；若未来有人删掉 try/except，M1 的零警告断言即为回归锁。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准（本轮定向子集曾报 96%、21 缺失，均为其他测试文件覆盖的分支，全量口径下全部落袋）。

## 下轮候选

- 按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-572 轮：`bridge.py` 975 缺失需分段、`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
