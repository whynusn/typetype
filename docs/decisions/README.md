<!-- 状态: active | 最后验证: 2027-01-02 -->
# 架构决策记录

> 记录重要的架构决策及其上下文。每个 ADR 包含：背景、选项、决策、影响。

## 📍 文档导航卡

| 当前文档 | 快速链接 |
|:---|:---|
| **本文** — 架构决策索引 | [AGENTS.md](../../AGENTS.md) — 开发规则<br>[ARCHITECTURE.md](../ARCHITECTURE.md) — 架构权威 |

---

## 索引

索引行由生成器从各 ADR 文件头机械生成（标题逐字取文件 H1，含反引号代码段；编号/日期/状态与文件头一致），不要手改；改标题请改 ADR 文件本身，改后重跑生成器。

| 编号 | 标题 | 日期 | 状态 |
|:---|:---|:---|:---|
| 001 | [统一低内存载文管线](./001-unified-low-memory-text-loading.md) | 2026-05-30 | proposed |
| 002 | [打字会话状态机（TypingSessionContext）](./002-typing-session-context.md) | 2026-06-04 | accepted |
| 003 | [NavView 单实例页面切换](./003-single-instance-page-navigation.md) | 2026-06-04 | accepted |
| 004 | [载文分片机制（Slice Typing）](./004-slice-typing-mechanism.md) | 2026-06-04 | accepted |
| 005 | [文本加载统一走 Worker（禁止主线程同步加载）](./005-all-text-load-via-worker.md) | 2026-06-04 | accepted |
| 006 | [成绩展示格式统一与 sliceStatusBar 导航](./006-score-format-unification.md) | 2026-06-04 | accepted |
| 007 | [回改/退格统计指标](./007-backspace-correction-stats.md) | 2026-06-04 | accepted |
| 008 | [文本源三层模型（本地文件 / Registry 脚本 / 即时拉取）](./008-text-source-three-layer-model.md) | 2026-07-05 | accepted |
| 009 | [OTT Core v1 与 typetype 客户端演进](./009-ott-adapter-v2-and-large-text-distribution.md) | 2026-07-09 | accepted |
| 010 | [去中心化文本源生态（OTT Repo 控制面）](./010-decentralized-source-ecosystem.md) | 2026-07-26 | accepted |
| 011 | [OTT 源生态加固与去中心化适配器执行方案](./011-ott-source-ecosystem-hardening-plan.md) | 2026-08-07 | proposed |
| 012 | [去中心化排行榜（本地优先 + 可选联邦 board）](./012-decentralized-leaderboard.md) | 2026-08-07 | proposed |
| 013 | [收敛到三仓模型并移除 typetype-server 耦合](./013-converge-to-three-repo-model.md) | 2026-08-13 | accepted |
| 014 | [OTA 更新检查与镜像加速下载（GitHub Releases）](./014-ota-update-check-and-mirror-download.md) | 2026-08-13 | accepted |
| 015 | [前端验收自动化工具（UI Acceptance Harness，AI-agent 亲和）](./015-ui-acceptance-harness.md) | 2026-10-14 | accepted |
| 016 | [源仓库与前端验收机制的架构收敛](./016-source-repo-and-ui-probe-convergence.md) | 2026-10-18 | accepted |
| 017 | [成绩指标注册表](./017-metrics-registry.md) | 2026-10-24 | accepted |
| 018 | [打字引擎事件溯源（Phase 2a：绞杀式引入）](./018-typing-event-sourcing.md) | 2026-10-24 | accepted |
| 019 | [按键计量单一来源与平台分工](./019-key-metering-single-source.md) | 2026-10-24 | accepted |
| 020 | [分片进度存储下沉（Bridge 域拆分 3a，方案 B）](./020-slice-progress-sink.md) | 2026-10-24 | accepted |
| 021 | [加密双库收敛——第一方代码统一用 cryptography（Phase 3c）](./021-crypto-convergence.md) | 2026-10-24 | accepted |
| 022 | [OTT SDK 抽取首批——manifest 纯核心独立包（Phase 3b-part1）](./022-ott-sdk-manifest-core.md) | 2026-10-27 | accepted |
| 023 | [OTT SDK 抽取第二批——TOFU 信任状态机纯核心（Phase 3b-part2）](./023-ott-sdk-trust-state-machine.md) | 2026-10-27 | accepted |
| 024 | [OTT SDK 抽取第三批——L1 规则纯核心（Phase 3b-part3）](./024-ott-sdk-rule-pure-core.md) | 2026-10-27 | accepted |
| 025 | [OTT SDK 抽取第四批——执行管线纯核心（Phase 3b-part4）](./025-ott-sdk-pipeline-pure-core.md) | 2026-10-27 | accepted |
| 026 | [OTT SDK 抽取第五批——统一执行门控（Phase 3b-part5）](./026-ott-sdk-execution-gate.md) | 2026-10-27 | accepted |
| 027 | [OTT SDK 抽取第六批——快照目录读取模型（Phase 3b-part6）](./027-ott-sdk-snapshot-read-model.md) | 2026-10-27 | accepted |
| 028 | [OTT SDK 抽取第七批——规则请求 URL 纯语法校验（Phase 3b-part7）](./028-ott-sdk-url-syntax.md) | 2026-10-27 | accepted |
| 029 | [OTT SDK 抽取第八批——DNS 结果校验与 HTTP pin 纯核心（Phase 3b-part8）](./029-ott-sdk-dns-pin-core.md) | 2026-10-27 | accepted |
| 030 | [OTT SDK 抽取第九批——extract_spec 分派判定纯核心（Phase 3b-part9）](./030-ott-sdk-extract-dispatch-core.md) | 2026-10-27 | accepted |
| 031 | [OTT SDK 抽取第十批——DNS 失败归因纯核心（Phase 3b-part10）](./031-ott-sdk-dns-failure-core.md) | 2026-10-27 | accepted |
| 032 | [OTT SDK 抽取第十一批——通用归一化 / 脱敏纯核心（Phase 3b-part11）](./032-ott-sdk-normalize-core.md) | 2026-10-27 | accepted |
| 033 | [OTT SDK 抽取第十二批——entry 拼装纯核心（Phase 3b-part12）](./033-ott-sdk-entry-build-core.md) | 2026-10-28 | accepted |
| 034 | [OTT SDK 抽取第十三批——ott-script AST 安全检查纯核心（Phase 3b-part13）](./034-ott-sdk-script-safety-core.md) | 2026-10-28 | accepted |
| 035 | [OTT SDK 抽取第十四批——流式响应截断纯核心（Phase 3b-part14）](./035-ott-sdk-stream-truncate-core.md) | 2026-10-28 | accepted |
| 036 | [OTT SDK 抽取第十五批——联邦层纯决策核心（Phase 3b-part15）](./036-ott-sdk-federation-core.md) | 2026-10-28 | accepted |
| 037 | [OTT SDK 抽取第十六批——OTT Core v1 客户端路由纯核心（Phase 3b-part16）](./037-ott-sdk-client-core.md) | 2026-10-28 | accepted |
| 038 | [OTT SDK 抽取第十七批——ott-script 下载校验纯核心（Phase 3b-part17）](./038-ott-sdk-script-download-core.md) | 2026-10-28 | accepted |
| 039 | [OTT SDK 抽取第十八批——ott-script 执行结果整形纯核心（Phase 3b-part18）](./039-ott-sdk-script-entries-core.md) | 2026-10-28 | accepted |
| 040 | [OTT SDK 抽取第十九批——ott-script 执行前 API level 门控纯核心（Phase 3b-part19）](./040-ott-sdk-script-gate-core.md) | 2026-10-28 | accepted |
| 041 | [OTT SDK 抽取第二十批——ott-script 子进程输出整形纯核心（Phase 3b-part20）](./041-ott-sdk-script-output-core.md) | 2026-10-28 | accepted |
| 042 | [OTT SDK 抽取第二十一批——ott-script 下载流式字节累计纯核心（Phase 3b-part21）](./042-ott-sdk-script-stream-core.md) | 2026-10-28 | accepted |
| 043 | [OTT SDK 抽取第二十二批——桥接 generic-http 响应归一化纯核心（Phase 3b-part22）](./043-ott-sdk-bridge-response-core.md) | 2026-10-28 | accepted |
| 044 | [OTT SDK 抽取第二十三批——联邦 endpoint 排序与 profile 声明纯核心（Phase 3b-part23）](./044-ott-sdk-endpoint-order-core.md) | 2026-10-28 | accepted |
| 045 | [OTT SDK 抽取第二十四批——快照存储写路径纯核心（Phase 3b-part24）](./045-ott-sdk-snapshot-store-core.md) | 2026-10-28 | accepted |
| 046 | [OTT SDK 抽取第二十五批——快照物化判定纯核心（Phase 3b-part25）](./046-ott-sdk-snapshot-materialize-core.md) | 2026-10-28 | accepted |
| 047 | [OTT SDK 抽取第二十六批——快照调度纯核心（Phase 3b-part26）](./047-ott-sdk-snapshot-schedule-core.md) | 2026-10-28 | accepted |
| 048 | [OTT SDK 抽取第二十七批——联邦条目装饰与终态过滤纯核心（Phase 3b-part27）](./048-ott-sdk-federation-entries-core.md) | 2026-10-28 | accepted |
| 049 | [OTT SDK 抽取第二十八批——联邦订阅归属注入纯核心（Phase 3b-part28）](./049-ott-sdk-federation-repo-meta-core.md) | 2026-10-28 | accepted |
| 050 | [OTT SDK 抽取第二十九批——manifest 源 authority 收集纯核心（Phase 3b-part29）](./050-ott-sdk-manifest-authorities-core.md) | 2026-10-28 | accepted |
| 051 | [OTT SDK 抽取第三十批——authority 元信息查询纯核心（Phase 3b-part30）](./051-ott-sdk-authority-meta-core.md) | 2026-10-28 | accepted |
| 052 | [OTT SDK 抽取第三十一批——屏蔽 content_hash 集纯核心（Phase 3b-part31）](./052-ott-sdk-blocked-hashes-core.md) | 2026-10-28 | accepted |
| 053 | [OTT SDK 抽取第三十二批——预览 repository-ref 提取纯核心（Phase 3b-part32）](./053-ott-sdk-preview-refs-core.md) | 2026-10-28 | accepted |
| 054 | [OTT SDK 抽取第三十三批——预览摘要组装纯核心（Phase 3b-part33）](./054-ott-sdk-preview-summary-core.md) | 2026-10-28 | accepted |
| 055 | [OTT SDK 抽取第三十四批——订阅摘要组装纯核心（Phase 3b-part34）](./055-ott-sdk-repo-summary-core.md) | 2026-10-28 | accepted |
| 056 | [OTT SDK 抽取第三十五批——本地分段切片纯核心（Phase 3b-part35）](./056-ott-sdk-local-segment-core.md) | 2026-10-28 | accepted |
| 057 | [OTT SDK 抽取第三十六批——动态源条目装饰纯核心（Phase 3b-part36）](./057-ott-sdk-source-entries-core.md) | 2026-10-28 | accepted |
| 058 | [OTT SDK 抽取第三十七批——实例端点合并纯核心（Phase 3b-part37）](./058-ott-sdk-instance-endpoint-merge-core.md) | 2026-10-29 | accepted |
| 059 | [OTT SDK 抽取第三十八批——物化结果聚合纯核心（Phase 3b-part38）](./059-ott-sdk-materialized-aggregate-core.md) | 2026-10-29 | accepted |
| 060 | [OTT SDK 抽取第三十九批——详情屏蔽判定纯核心（Phase 3b-part39）](./060-ott-sdk-blocked-detail-core.md) | 2026-10-29 | accepted |
| 061 | [OTT SDK 抽取第四十批——按 entry_id 查找条目纯核心（Phase 3b-part40）](./061-ott-sdk-find-entry-core.md) | 2026-10-29 | accepted |
| 062 | [OTT SDK 抽取第四十一批——实例缓存目录后缀纯核心（Phase 3b-part41）](./062-ott-sdk-instance-cache-suffix-core.md) | 2026-10-29 | accepted |
| 063 | [OTT SDK 抽取第四十二批——DSL 值类型归一化与基础算术纯核心（Phase 3b-part42）](./063-ott-sdk-dsl-value-core.md) | 2026-10-29 | accepted |
| 064 | [OTT SDK 抽取第四十三批——DSL 编解码原语纯核心（Phase 3b-part43）](./064-ott-sdk-dsl-encode-core.md) | 2026-10-29 | accepted |
| 065 | [OTT SDK 抽取第四十四批——DSL 哈希与异或原语纯核心（Phase 3b-part44）](./065-ott-sdk-dsl-hash-core.md) | 2026-10-29 | accepted |
| 066 | [OTT SDK 抽取第四十五批——DSL 容器与 URL 拼装原语纯核心（Phase 3b-part45）](./066-ott-sdk-dsl-collection-core.md) | 2026-10-29 | accepted |
| 067 | [OTT SDK 抽取第四十六批——DSL AES-CBC 原语纯核心（Phase 3b-part46）](./067-ott-sdk-dsl-crypto-core.md) | 2026-10-29 | accepted |
| 068 | [OTT SDK 抽取第四十七批——DSL 求值引擎纯核心（Phase 3b-part47）](./068-ott-sdk-dsl-engine-core.md) | 2026-10-29 | accepted |
| 069 | [OTT SDK 抽取第四十八批——缓存过期判定纯核心（Phase 3b-part48）](./069-ott-sdk-cache-expiry-core.md) | 2026-10-29 | accepted |
| 070 | [OTT SDK 抽取第四十九批——DSL 效应原语纯判定核心，DSL 子系统收尾（Phase 3b-part49）](./070-ott-sdk-dsl-effects-core.md) | 2026-10-29 | accepted |
| 071 | [OTT SDK 组装订阅客户端与 mini-client 验收，Phase 3b 宣告完成（Phase 3b-part50）](./071-ott-sdk-hub-client-acceptance.md) | 2026-10-29 | accepted |
| 072 | [Phase 4 首个组件化——跟打页分段状态条抽成 SliceStatusBar（Phase 4-part1）](./072-phase4-slice-status-bar-component.md) | 2026-10-29 | accepted |
| 073 | [Phase 4 剩余状态条组件化——跟打页四块内联条抽成组件（Phase 4-part2）](./073-phase4-typing-status-bars-component.md) | 2026-10-29 | accepted |
| 074 | [Phase 4 键盘快捷键子系统组件化——跟打页 Shortcut 与按键分发抽成 TypingShortcuts（Phase 4-part3）](./074-phase4-typing-shortcuts-component.md) | 2026-10-29 | accepted |
| 075 | [Phase 4 字体配置组件化——跟打页 FontLoader 与 FontMetrics 抽成 TypingFontConfig（Phase 4-part4）](./075-phase4-typing-font-config-component.md) | 2026-10-29 | accepted |
| 076 | [Phase 4 通知与发文格式组件化——跟打页通知辅助与发文组装抽成 TypingNotifier / TypingShareFormatter（Phase 4-part5）](./076-phase4-typing-notifier-share-component.md) | 2026-10-29 | accepted |
| 077 | [Phase 4 跟打结束处理组件化——onTypingEnded 分支判定抽成 TypingEndedHandler（Phase 4-part6）](./077-phase4-typing-ended-handler-component.md) | 2026-10-29 | accepted |
| 078 | [Phase 4 分片导航触发组件化——trigger* 三函数抽成 TypingSegmentNavigator（Phase 4-part7）](./078-phase4-typing-segment-navigator-component.md) | 2026-10-29 | accepted |
| 079 | [Phase 4 载文结果处理组件化——六路 Connections 抽成 TypingLoadResultHandler（Phase 4-part8）](./079-phase4-typing-load-result-handler-component.md) | 2026-10-29 | accepted |
| 080 | [Phase 4 页面激活恢复组件化——onActiveChanged 抽成 TypingActivationHandler（Phase 4-part9）](./080-phase4-typing-activation-handler-component.md) | 2026-10-29 | accepted |
| 081 | [Phase 4 历史记录组件化——onHistoryRecordUpdated 抽成 TypingHistoryHandler（Phase 4-part10）](./081-phase4-typing-history-handler-component.md) | 2026-10-30 | accepted |
| 082 | [Phase 4 pane 文本生命周期组件化——四路 pane 操作抽成 TypingPaneTextHandler（Phase 4-part11）](./082-phase4-typing-pane-text-handler-component.md) | 2026-10-30 | accepted |
| 083 | [Phase 4 分片配置跳转与分片状态同步组件化——抽成 TypingHubNavigator 与 TypingSliceStatus（Phase 4-part12）](./083-phase4-typing-hub-navigator-slice-status-component.md) | 2026-10-30 | accepted |
| 084 | [Phase 4 字帖提示与工具栏请求转发组件化——抽成 TypingZitiHint 与 TypingToolRequests，TypingPage 具名函数区清零（Phase 4-part13）](./084-phase4-typing-ziti-hint-tool-requests-component.md) | 2026-10-30 | accepted |
| 085 | [Phase 4 桥接同步接线组件化——抽成 TypingBridgeSync，跟打页同步型 Connections 清零（Phase 4-part14）](./085-phase4-typing-bridge-sync-component.md) | 2026-10-30 | accepted |
| 086 | [Phase 4 光标/字帖同步组件化——抽成 TypingCursorSync，两路重复刷新体合并为一路信号（Phase 4-part15）](./086-phase4-typing-cursor-sync-component.md) | 2026-10-30 | accepted |
| 087 | [Phase 4 载文中心启动编排组件化——抽成 HubLaunchHandler，页面只剩实例与信号接线（Phase 4-part16）](./087-phase4-hub-launch-handler-component.md) | 2026-10-30 | accepted |
| 088 | [Phase 4 载文中心桥接同步接线组件化——抽成 HubBridgeSync，页面只剩实例与信号接线（Phase 4-part17）](./088-phase4-hub-bridge-sync-component.md) | 2026-10-30 | accepted |
| 089 | [Phase 4 载文中心常驻联邦接线组件化——抽成 HubFederatedSync，页面只剩实例与信号接线（Phase 4-part18）](./089-phase4-hub-federated-sync-component.md) | 2026-10-30 | accepted |
| 090 | [Phase 4 载文中心添加订阅对话框组件化——抽成 HubAddRepoDialog，页面只剩实例与信号接线（Phase 4-part19）](./090-phase4-hub-add-repo-dialog-component.md) | 2026-10-30 | accepted |
| 091 | [Phase 4 载文中心本地文章管理对话框组件化——抽成 HubDeleteArticleDialog / HubRenameArticleDialog，页面只剩实例与打开入口（Phase 4-part20）](./091-phase4-hub-local-article-dialogs-component.md) | 2026-10-30 | accepted |
| 092 | [Phase 4 载文中心进度恢复对话框组件化——抽成 HubProgressRestoreDialog，页面只剩实例、输入供给与信号接线（Phase 4-part21）](./092-phase4-hub-progress-restore-dialog-component.md) | 2026-10-30 | accepted |
| 093 | [Phase 4 载文中心右栏操作区组件化——抽成 HubActionBar，页面只剩实例、输入供给与信号接线（Phase 4-part22）](./093-phase4-hub-action-bar-component.md) | 2026-10-30 | accepted |
| 094 | [Phase 4 载文中心右栏标题行组件化——抽成 HubHeaderBar，页面只剩实例、输入供给与信号接线（Phase 4-part23）](./094-phase4-hub-header-bar-component.md) | 2026-10-30 | accepted |
| 095 | [Phase 4 载文中心订阅管理对话框组组件化——抽成 HubRepoDialogs，页面对话框区全部组件化（Phase 4-part24）](./095-phase4-hub-repo-dialogs-component.md) | 2026-10-30 | accepted |
| 096 | [Phase 4 载文中心左栏来源栈组件化——抽成 HubSourceStack，页面不再持有左栏面板（Phase 4-part25）](./096-phase4-hub-source-stack-component.md) | 2026-10-30 | accepted |
| 097 | [Phase 4 载文中心右侧面板组件化——抽成 HubRightPanel，页面不再持有右栏内联块（Phase 4-part26）](./097-phase4-hub-right-panel-component.md) | 2026-10-30 | accepted |
| 098 | [Phase 4 载文中心选择与展示子系统组件化——抽成 HubSelectionHandler，页面只留薄转发（Phase 4-part27）](./098-phase4-hub-selection-handler-component.md) | 2026-10-30 | accepted |
| 099 | [Phase 4 载文中心加载分派与就绪判定子系统组件化——抽成 HubLoadDispatcher，页面只留薄转发（Phase 4-part28）](./099-phase4-hub-load-dispatcher-component.md) | 2026-10-30 | accepted |
| 100 | [Phase 4 载文中心激活编排与导航子系统组件化——抽成 HubActivationHandler，页面只留实例与信号接线（Phase 4-part29）](./100-phase4-hub-activation-handler-component.md) | 2026-10-30 | accepted |
| 101 | [Phase 4 载文中心顶部来源切换子系统组件化——抽成 HubSourceSwitcher，页面只留实例与信号接线（Phase 4-part30）](./101-phase4-hub-source-switcher-component.md) | 2026-10-30 | accepted |
| 102 | [Phase 4 设置页关于与更新子系统组件化——抽成 UpdateSection，页面只留实例（Phase 4-part31）](./102-phase4-settings-update-section-component.md) | 2026-10-30 | accepted |
| 103 | [Phase 4 设置页外观子系统组件化——抽成 AppearanceSection，页面只留实例（Phase 4-part32）](./103-phase4-settings-appearance-section-component.md) | 2026-10-30 | accepted |
| 104 | [Phase 4 设置页网络子系统组件化——抽成 NetworkSection，页面只留实例（Phase 4-part33）](./104-phase4-settings-network-section-component.md) | 2026-10-30 | accepted |
| 105 | [Phase 4 设置页字提示子系统组件化——抽成 ZitiSection，页面只留实例（Phase 4-part34）](./105-phase4-settings-ziti-section-component.md) | 2026-10-31 | accepted |
| 106 | [Phase 4 个人中心打字趋势子系统组件化——抽成 ProfileTrendChart，页面只留实例（Phase 4-part35）](./106-phase4-profile-trend-chart-component.md) | 2026-10-31 | accepted |
| 107 | [Phase 4 个人中心页整页组件化——剩余三区块抽成组件，页面只留编排（Phase 4-part36）](./107-phase4-profile-page-complete-component.md) | 2026-10-31 | accepted |
| 108 | [Phase 4 薄弱字页整页组件化——排序/权重/卡片三组抽成组件，页面只留状态与接线（Phase 4-part37）](./108-phase4-weakchars-page-component.md) | 2026-10-31 | accepted |
| 109 | [Phase 4 上传页整页组件化——标题/内容/显示区/按钮行四组抽成组件，页面只留状态与接线（Phase 4-part38）](./109-phase4-upload-page-component.md) | 2026-10-31 | accepted |
| 110 | [Phase 4 主壳组件化——导航定义与全局通知抽成 shell/ 组件，Main.qml 只留窗口属性与接线（Phase 4-part39）](./110-phase4-main-shell-component.md) | 2026-10-31 | accepted |
| 111 | [Phase 4 跟打页信号接线收尾——最后两处内联 Connections 抽成 typing/ 组件，页面不再持有接线本体（Phase 4-part40）](./111-phase4-typing-signal-connections-component.md) | 2026-10-31 | accepted |
| 112 | [Phase 4 跟打页主布局组件化——最后的内联 ColumnLayout 抽成 typing/ 组件，页面不再持有布局本体（Phase 4-part41）](./112-phase4-typing-main-layout-component.md) | 2026-10-31 | accepted |
| 113 | [Phase 4 载文中心主布局组件化——最后的内联布局壳抽成 hub/ 组件，页面不再持有布局本体（Phase 4-part42）](./113-phase4-hub-main-layout-component.md) | 2026-10-31 | accepted |
| 114 | [Phase 4 上传页提交校验与桥接回流组件化——part38 剩余逻辑本体清零，页面只留状态、表单清空、通知与信号接线（Phase 4-part43）](./114-phase4-upload-submit-sync-component.md) | 2026-10-31 | accepted |
| 115 | [Phase 4 上传页通知与上传进度组件化——页面具名函数只剩 clearForm，上传页组件化收口（Phase 4-part44）](./115-phase4-upload-notifier-progress-component.md) | 2026-10-31 | accepted |
| 116 | [Phase 4 载文中心薄转发函数区收敛——页面具名函数清零（Phase 4-part45）](./116-phase4-hub-facade-convergence.md) | 2026-10-31 | accepted |
| 117 | [Phase 4 全部页面根级具名函数清零（Phase 4-part46）](./117-phase4-pages-named-functions-zero.md) | 2026-10-31 | accepted |
| 118 | [Phase 4 分发瘦身——子集字体发版 + 清单门禁（Phase 4-part47）](./118-phase4-distribution-slimming-subset-fonts.md) | 2026-10-31 | accepted |
| 119 | [Phase 4 完成宣告——页面层组件化与分发瘦身收口（Phase 4-part48）](./119-phase4-completion-closure.md) | 2026-10-31 | accepted |
| 120 | [Phase 5 首个里程碑——薄弱字练习材料生成（后端链路）](./120-phase5-weak-practice-generation.md) | 2026-10-31 | accepted |
| 121 | [Phase 5 第二个里程碑——薄弱字练习材料生成 QML 入口](./121-phase5-weak-practice-qml-entry.md) | 2026-10-31 | accepted |
| 122 | [Phase 5 第三个里程碑——薄弱字练习生成参数可调面板](./122-phase5-weak-practice-parameters.md) | 2026-10-31 | accepted |
| 123 | [Phase 5 第四个里程碑——薄弱字练习生成失败路径](./123-phase5-weak-practice-failure-path.md) | 2026-10-31 | accepted |
| 124 | [Phase 5 第五个里程碑——薄弱字练习生成参数持久化](./124-phase5-weak-practice-params-persistence.md) | 2026-10-31 | accepted |
| 125 | [Phase 5 第六个里程碑——薄弱字练习生成顺序种子控制](./125-phase5-weak-practice-seed-control.md) | 2026-10-31 | accepted |
| 126 | [Phase 5 第七个里程碑——薄弱字练习材料过期提示](./126-phase5-weak-practice-stale-marking.md) | 2026-10-31 | accepted |
| 127 | [Phase 5 第八个里程碑——薄弱字练习材料复制](./127-phase5-weak-practice-material-copy.md) | 2026-10-31 | accepted |
| 128 | [Phase 5 第九个里程碑——薄弱字练习按错误率加权遍数](./128-phase5-weak-practice-weighted-repetitions.md) | 2026-10-31 | accepted |
| 129 | [Phase 5 第十个里程碑——薄弱字练习材料逐字明细](./129-phase5-weak-practice-breakdown.md) | 2026-11-01 | accepted |
| 130 | [Phase 5 完成宣告——薄弱字练习材料生成收口（Phase 5-part11）](./130-phase5-completion-closure.md) | 2026-11-01 | accepted |
| 131 | [Phase 6-part1——字符统计离线快照同步（无服务器载体）](./131-phase6-char-stats-offline-snapshot-sync.md) | 2026-11-01 | accepted |
| 132 | [Phase 6-part2——字符统计增量快照同步（脏行 + 水位）](./132-phase6-char-stats-delta-snapshot-sync.md) | 2026-11-01 | accepted |
| 133 | [Phase 6-part3——字符统计同步导入安全网（干跑 + 备份 + 恢复）](./133-phase6-char-stats-import-safety-net.md) | 2026-11-01 | accepted |
| 134 | [Phase 6 完成宣告——字符统计离线快照同步收口（Phase 6-part4）](./134-phase6-completion-closure.md) | 2026-11-01 | accepted |
| 135 | [Phase 7-part1——字符统计快照同步 QML 入口](./135-phase7-char-stats-sync-qml-entry.md) | 2026-11-01 | accepted |
| 136 | [Phase 7-part2——增量导出写盘确认两段提交](./136-phase7-delta-export-confirm.md) | 2026-11-01 | accepted |
| 137 | [Phase 7-part3——字符统计恢复 QML 入口（安全网版）](./137-phase7-restore-qml-entry.md) | 2026-11-01 | accepted |
| 138 | [Phase 7 完成宣告——字符统计快照同步 QML 入口收口（Phase 7-part4）](./138-phase7-completion-closure.md) | 2026-11-01 | accepted |
| 139 | [Phase 8-part1——字符统计本地学习分析报告](./139-phase8-char-stats-learning-report.md) | 2026-11-01 | accepted |
| 140 | [Phase 8-part2——字符统计学习分析报告 QML 入口](./140-phase8-char-stats-report-qml-entry.md) | 2026-11-01 | accepted |
| 141 | [事件日志加 limit](./141-event-log-limit.md) | 2026-11-01 | accepted |
| 142 | [分片源历史分段恢复（重实现）](./142-segmented-source-history-restore.md) | 2026-11-01 | accepted |
| 143 | [峰值回放守卫（重实现）](./143-peak-guard.md) | 2026-11-01 | accepted |
| 144 | [单调时钟实测用时（重实现）](./144-monotonic-clock.md) | 2026-11-01 | accepted |
| 145 | [和弦模式逻辑击键（重实现）](./145-chord-mode.md) | 2026-11-01 | accepted |
| 146 | [跟打区布局优化 + 个人中心快照（立项，进行中）](./146-layout-and-profile-snapshot.md) | 2026-11-01 | accepted（立项） |
| 147 | [错一罚五（默认关 + 设置开关）](./147-penalized-speed.md) | 2026-11-01 | accepted |
| 148 | [自定义成绩文本](./148-custom-score-text.md) | 2026-11-01 | accepted |
| 149 | [字提示方案导入](./149-ziti-scheme-import.md) | 2026-11-01 | accepted |
| 150 | [Phase 8-part3——字符统计学习分析报告参数面板](./150-phase8-char-stats-report-params-panel.md) | 2026-11-01 | accepted |
| 151 | [Phase 8-part4——字符统计学习分析报告 QML 导出](./151-phase8-char-stats-report-export.md) | 2026-11-01 | accepted |
| 152 | [Phase 8 完成宣告——字符统计学习分析报告收口（Phase 8-part5）](./152-phase8-completion-closure.md) | 2026-11-01 | accepted |
| 153 | [Phase 9 首个里程碑——日粒度字符统计记录（Phase 9-part1）](./153-phase9-daily-char-stats.md) | 2026-11-01 | accepted |
| 154 | [Phase 9 第二个里程碑——按日趋势 QML 展示（Phase 9-part2）](./154-phase9-daily-trend-qml.md) | 2026-11-01 | accepted |
| 155 | [Phase 9 第三个里程碑——按日单字榜单（Phase 9-part3）](./155-phase9-daily-char-ranking.md) | 2026-11-01 | accepted |
| 156 | [Phase 9 第四个里程碑——按日趋势与按日单字榜单的设置页导出（Phase 9-part4）](./156-phase9-daily-export.md) | 2026-11-01 | accepted |
| 157 | [Phase 9 完成宣告——按日字符统计收口（Phase 9-part5）](./157-phase9-completion-closure.md) | 2026-11-01 | accepted |
| 158 | [Phase 10-part1——按日趋势折线图](./158-phase10-daily-trend-chart.md) | 2026-11-01 | accepted |
| 159 | [Phase 10-part2——按日质量趋势分图](./159-phase10-daily-trend-metric-chart.md) | 2026-11-01 | accepted |
| 160 | [Phase 10-part3——按日单字榜单柱状图](./160-phase10-daily-ranking-bar-chart.md) | 2026-11-01 | accepted |
| 161 | [Phase 10 完成宣告——按日字符统计图表收口（Phase 10-part4）](./161-phase10-completion-closure.md) | 2026-11-02 | accepted |
| 162 | [Phase 11-part1——按日明细离线传输（导出 + 求和式导入 + 重复文件回执）](./162-phase11-daily-detail-transfer.md) | 2026-11-02 | accepted |
| 163 | [Phase 11-part2——按日明细设置页 QML 入口（导出 + 预览 + 确认后导入）](./163-phase11-daily-detail-qml-entry.md) | 2026-11-02 | accepted |
| 164 | [Phase 11 完成宣告——按日明细离线传输收口（Phase 11-part3）](./164-phase11-completion-closure.md) | 2026-11-02 | accepted |
| 165 | [Phase 12-part1——按日明细导出区间账本（本机守卫，非水位同步）](./165-phase12-daily-export-ledger.md) | 2026-11-02 | accepted |
| 166 | [Phase 12-part2——按日明细守卫导出设置页入口（两段提交，不碰只读导出）](./166-phase12-daily-detail-guarded-qml-entry.md) | 2026-11-02 | accepted |
| 167 | [Phase 12 完成宣告——按日明细导出区间账本收口（Phase 12-part3）](./167-phase12-completion-closure.md) | 2026-11-02 | accepted |
| 168 | [Phase 13-part1——导出区间账本列表设置页入口](./168-phase13-daily-export-ledger-qml-entry.md) | 2026-11-02 | accepted |
| 169 | [Phase 13 完成宣告——导出区间账本列表设置页入口收口（Phase 13-part2）](./169-phase13-completion-closure.md) | 2026-11-02 | accepted |
| 170 | [Phase 14-part1——指定日期按日单字榜单设置页入口](./170-phase14-daily-ranking-day-qml-entry.md) | 2026-11-02 | accepted |
| 171 | [Phase 14-part2——按日趋势截止日设置页入口](./171-phase14-daily-trend-end-day-qml-entry.md) | 2026-11-02 | accepted |
| 172 | [Phase 14 完成宣告——指定日按日入口收口（Phase 14-part3）](./172-phase14-completion-closure.md) | 2026-11-02 | accepted |
| 173 | [Phase 15-part1——导出区间账本完整指纹查看与账本导出](./173-phase15-daily-export-ledger-full.md) | 2026-11-02 | accepted |
| 174 | [Phase 15-part2——Phase 15 完成宣告与收口门禁](./174-phase15-completion-closure.md) | 2026-11-02 | accepted |
| 175 | [Phase 16-part1——按日明细导入回执设置页入口](./175-phase16-daily-import-receipts-qml-entry.md) | 2026-11-02 | accepted |
| 176 | [Phase 16-part2——Phase 16 完成宣告与收口门禁](./176-phase16-completion-closure.md) | 2026-11-02 | accepted |
| 177 | [Phase 17-part1——按日明细导入回执导出与完整指纹查看](./177-phase17-daily-import-receipts-export-full.md) | 2026-11-02 | accepted |
| 178 | [Phase 17-part2——Phase 17 完成宣告与收口门禁](./178-phase17-completion-closure.md) | 2026-11-02 | accepted |
| 179 | [Phase 18——按日链路总收口与完成宣告](./179-phase18-daily-chain-completion-closure.md) | 2026-11-02 | accepted |
| 180 | [Phase 19-part1——CLI 按日审计视图补齐](./180-phase19-daily-audit-cli.md) | 2026-11-02 | accepted |
| 181 | [Phase 19-part2——Phase 19 完成宣告与收口门禁](./181-phase19-completion-closure.md) | 2026-11-02 | accepted |
| 182 | [Phase 20-part1——CLI 导入/恢复前备份与按日区间恢复闭环](./182-phase20-cli-backup-restore.md) | 2026-11-02 | accepted |
| 183 | [Phase 20-part2——Phase 20 完成宣告与收口门禁](./183-phase20-completion-closure.md) | 2026-11-02 | accepted |
| 184 | [Phase 21-part1——按日明细恢复设置页入口](./184-phase21-daily-restore-qml-entry.md) | 2026-11-02 | accepted |
| 185 | [Phase 21-part2——Phase 21 完成宣告与收口门禁](./185-phase21-completion-closure.md) | 2026-11-03 | accepted |
| 186 | [Phase 22-part1——跨仓 schema 对齐恢复（协议仓 spec/ 拆分后的路径漂移修复 + hub 构建产物实测）](./186-phase22-cross-repo-schema-alignment.md) | 2026-11-03 | accepted |
| 187 | [Phase 22-part2——Phase 22 完成宣告与收口门禁](./187-phase22-completion-closure.md) | 2026-11-03 | accepted |
| 188 | [Phase 23-part1——按日明细导入区间重叠预警（回执记区间 + 预览非阻塞提示）](./188-phase23-daily-import-overlap-warning.md) | 2026-11-03 | accepted |
| 189 | [Phase 23-part2——Phase 23 完成宣告与收口门禁](./189-phase23-completion-closure.md) | 2026-11-03 | accepted |
| 190 | [Phase 24-part1——按日明细区间删除（Service + CLI）](./190-phase24-daily-delete.md) | 2026-11-03 | accepted |
| 191 | [Phase 24-part2——按日明细删除设置页入口](./191-phase24-daily-delete-qml-entry.md) | 2026-11-03 | accepted |
| 192 | [Phase 24-part3——Phase 24 完成宣告与收口门禁](./192-phase24-completion-closure.md) | 2026-11-03 | accepted |
| 193 | [Phase 25-part1——按日明细区间汇总](./193-phase25-daily-range-summary.md) | 2026-11-03 | accepted |
| 194 | [Phase 25-part2——按日明细区间汇总设置页入口](./194-phase25-daily-summary-qml-entry.md) | 2026-11-03 | accepted |
| 195 | [Phase 25-part3——Phase 25 完成宣告与收口门禁](./195-phase25-completion-closure.md) | 2026-11-03 | accepted |
| 196 | [Phase 26-part1——按日明细区间汇总设置页导出](./196-phase26-daily-summary-qml-export.md) | 2026-11-03 | accepted |
| 197 | [Phase 26-part2——Phase 26 完成宣告与收口门禁](./197-phase26-completion-closure.md) | 2026-11-03 | accepted |
| 198 | [Phase 27-part1——按日明细区间单字榜单（领域 + Service + CLI）](./198-phase27-daily-range-ranking.md) | 2026-11-03 | accepted |
| 199 | [Phase 27-part2——按日明细区间单字榜单设置页入口（查看 + 导出）](./199-phase27-daily-range-ranking-qml-entry.md) | 2026-11-03 | accepted |
| 200 | [Phase 27-part3——Phase 27 完成宣告与收口门禁](./200-phase27-completion-closure.md) | 2026-11-03 | accepted |
| 201 | [Phase 28-part1——按日明细双区间对比（领域 + Service + CLI）](./201-phase28-daily-range-comparison.md) | 2026-11-03 | accepted |
| 202 | [Phase 28-part2——按日明细双区间对比设置页入口（查看 + 导出）](./202-phase28-daily-range-comparison-qml-entry.md) | 2026-11-03 | accepted |
| 203 | [Phase 28-part3——Phase 28 完成宣告与收口门禁](./203-phase28-completion-closure.md) | 2026-11-03 | accepted |
| 204 | [Phase 29-part1——按日明细单字历史轨迹](./204-phase29-daily-char-history.md) | 2026-11-03 | accepted |
| 205 | [Phase 29-part2——按日明细单字历史轨迹设置页入口（查看 + 导出）](./205-phase29-daily-char-history-qml-entry.md) | 2026-11-03 | accepted |
| 206 | [Phase 29-part3——Phase 29 完成宣告与收口门禁](./206-phase29-completion-closure.md) | 2026-11-03 | accepted |
| 207 | [Phase 30-part1——按日明细单字历史轨迹错误率折线图（断点语义）](./207-phase30-daily-char-history-chart.md) | 2026-11-03 | accepted |
| 208 | [Phase 30-part2——Phase 30 完成宣告与收口门禁](./208-phase30-completion-closure.md) | 2026-11-03 | accepted |
| 209 | [Phase 31-part1——按日明细单字历史轨迹平均耗时 / 击键数分图（断点语义）](./209-phase31-daily-char-history-metric-charts.md) | 2026-11-04 | accepted |
| 210 | [Phase 31-part2——Phase 31 完成宣告与收口门禁](./210-phase31-completion-closure.md) | 2026-11-04 | accepted |
| 211 | [Phase 32-part1——按日明细双区间对比变化发散图](./211-phase32-daily-range-comparison-delta-chart.md) | 2026-11-04 | accepted |
| 212 | [Phase 32-part2——Phase 32 完成宣告与收口门禁](./212-phase32-completion-closure.md) | 2026-11-04 | accepted |
| 213 | [Phase 33-part1——按日明细单字历史轨迹耗时区间图](./213-phase33-daily-char-history-range-chart.md) | 2026-11-04 | accepted |
| 214 | [Phase 33-part2——Phase 33 完成宣告与收口门禁](./214-phase33-completion-closure.md) | 2026-11-04 | accepted |
| 215 | [Phase 34-part1——按日明细单字历史轨迹错误字数折线图](./215-phase34-daily-char-history-error-count-chart.md) | 2026-11-04 | accepted |
| 216 | [Phase 34-part2——Phase 34 完成宣告与收口门禁](./216-phase34-completion-closure.md) | 2026-11-04 | accepted |
| 217 | [Phase 35-part1——按日明细单字历史轨迹正确字数折线图](./217-phase35-daily-char-history-correct-count-chart.md) | 2026-11-04 | accepted |
| 218 | [Phase 35-part2——Phase 35 完成宣告与收口门禁](./218-phase35-completion-closure.md) | 2026-11-04 | accepted |
| 219 | [Phase 36-part1——按日明细单字历史轨迹当日总耗时折线图](./219-phase36-daily-char-history-total-time-chart.md) | 2026-11-04 | accepted |
| 220 | [Phase 36-part2——Phase 36 完成宣告与收口门禁](./220-phase36-completion-closure.md) | 2026-11-04 | accepted |
| 221 | [Phase 37-part1——按日趋势不同字数分图](./221-phase37-daily-trend-distinct-chart.md) | 2026-11-04 | accepted |
| 222 | [Phase 37-part2——Phase 37 完成宣告与收口门禁](./222-phase37-completion-closure.md) | 2026-11-04 | accepted |
| 223 | [Phase 38-part1——按日趋势当日总耗时分图](./223-phase38-daily-trend-total-time-chart.md) | 2026-11-04 | accepted |
| 224 | [Phase 38-part2——Phase 38 完成宣告与收口门禁](./224-phase38-completion-closure.md) | 2026-11-04 | accepted |
| 225 | [Phase 39-part1——按日明细区间汇总总耗时字段](./225-phase39-daily-range-total-time.md) | 2026-11-04 | accepted |
| 226 | [Phase 39-part2——Phase 39 完成宣告与收口门禁](./226-phase39-completion-closure.md) | 2026-11-04 | accepted |
| 227 | [Phase 40-part1——按日明细区间榜单与双区间对比总耗时字段](./227-phase40-ranking-comparison-total-time.md) | 2026-11-04 | accepted |
| 228 | [Phase 40-part2——Phase 40 完成宣告与收口门禁](./228-phase40-completion-closure.md) | 2026-11-04 | accepted |
| 229 | [Phase 41-part1——按日单字榜单总耗时字段](./229-phase41-daily-ranking-total-time.md) | 2026-11-04 | accepted |
| 230 | [Phase 41-part2——Phase 41 完成宣告与收口门禁](./230-phase41-completion-closure.md) | 2026-11-04 | accepted |
| 231 | [Phase 42-part1——累计学习分析报告总耗时字段](./231-phase42-report-total-time.md) | 2026-11-04 | accepted |
| 232 | [Phase 42-part2——Phase 42 完成宣告与收口门禁](./232-phase42-completion-closure.md) | 2026-11-04 | accepted |
| 233 | [Phase 43-part1——区间单字榜单条目总耗时字段](./233-phase43-range-ranking-entry-total-time.md) | 2026-11-05 | accepted |
| 234 | [Phase 43-part2——Phase 43 完成宣告与收口门禁](./234-phase43-completion-closure.md) | 2026-11-05 | accepted |
| 235 | [Phase 44-part1——双区间对比条目两端总耗时字段](./235-phase44-range-comparison-entry-total-time.md) | 2026-11-05 | accepted |
| 236 | [Phase 44-part2——Phase 44 完成宣告与收口门禁](./236-phase44-completion-closure.md) | 2026-11-05 | accepted |
| 237 | [Phase 45-part1——实体级 to_dict() 总耗时字段（累计报告与单日榜单条目）](./237-phase45-entity-total-time.md) | 2026-11-05 | accepted |
| 238 | [Phase 45-part2——Phase 45 完成宣告与收口门禁](./238-phase45-completion-closure.md) | 2026-11-05 | accepted |
| 239 | [Phase 46-part1——薄弱字卡片总耗时展示](./239-phase46-weak-total-time.md) | 2026-11-05 | accepted |
| 240 | [Phase 46-part2——Phase 46 完成宣告与收口门禁](./240-phase46-completion-closure.md) | 2026-11-05 | accepted |
| 241 | [Phase 47-part1——单字逐日轨迹文本明细总耗时展示](./241-phase47-history-text-total-time.md) | 2026-11-05 | accepted |
| 242 | [Phase 47-part2——Phase 47 完成宣告与收口门禁](./242-phase47-completion-closure.md) | 2026-11-05 | accepted |
| 243 | [Phase 48-part1——单字逐日轨迹汇总行总耗时展示](./243-phase48-history-totals-total-time.md) | 2026-11-05 | accepted |
| 244 | [Phase 48-part2——Phase 48 完成宣告与收口门禁](./244-phase48-completion-closure.md) | 2026-11-05 | accepted |
| 245 | [Phase 49-part1——每日趋势文本明细逐日行总耗时展示](./245-phase49-daily-trend-text-total-time.md) | 2026-11-05 | accepted |
| 246 | [Phase 49-part2——Phase 49 完成宣告与收口门禁](./246-phase49-completion-closure.md) | 2026-11-05 | accepted |
| 247 | [Phase 50-part1——个人中心统计卡片总耗时展示](./247-phase50-profile-total-time.md) | 2026-11-05 | accepted |
| 248 | [Phase 50-part2——Phase 50 完成宣告与收口门禁](./248-phase50-completion-closure.md) | 2026-11-05 | accepted |
| 249 | [Phase 51-part1——个人中心最近成绩表单场耗时列](./249-phase51-recent-results-time.md) | 2026-11-05 | accepted |
| 250 | [Phase 51-part2——Phase 51 完成宣告与收口门禁](./250-phase51-completion-closure.md) | 2026-11-05 | accepted |
| 251 | [Phase 52-part1——个人中心趋势图总耗时系列](./251-phase52-profile-trend-time.md) | 2026-11-05 | accepted |
| 252 | [Phase 52-part2——Phase 52 完成宣告与收口门禁](./252-phase52-completion-closure.md) | 2026-11-05 | accepted |
| 253 | [Phase 53-part1——个人中心趋势图错误字数系列](./253-phase53-profile-trend-error-chars.md) | 2026-11-05 | accepted |
| 254 | [Phase 53-part2——Phase 53 完成宣告与收口门禁](./254-phase53-completion-closure.md) | 2026-11-05 | accepted |
| 255 | [Phase 54-part1——个人中心趋势图正确字数系列](./255-phase54-profile-trend-correct-chars.md) | 2026-11-05 | accepted |
| 256 | [Phase 54-part2——Phase 54 完成宣告与收口门禁](./256-phase54-completion-closure.md) | 2026-11-05 | accepted |
| 257 | [Phase 55-part1——个人中心趋势图正确率系列](./257-phase55-profile-trend-accuracy.md) | 2026-11-05 | accepted |
| 258 | [Phase 55-part2——Phase 55 完成宣告与收口门禁](./258-phase55-completion-closure.md) | 2026-11-06 | accepted |
| 259 | [Phase 56-part1——个人中心趋势图速度系列](./259-phase56-profile-trend-speed.md) | 2026-11-06 | accepted |
| 260 | [Phase 56-part2——Phase 56 完成宣告与收口门禁](./260-phase56-completion-closure.md) | 2026-11-06 | accepted |
| 261 | [Phase 57-part1——个人中心统计卡片总错误字数展示](./261-phase57-profile-total-error-chars.md) | 2026-11-06 | accepted |
| 262 | [Phase 57-part2——Phase 57 完成宣告与收口门禁](./262-phase57-completion-closure.md) | 2026-11-06 | accepted |
| 263 | [Phase 58-part1——个人中心最近成绩表单场错误字数列](./263-phase58-recent-results-error-chars.md) | 2026-11-06 | accepted |
| 264 | [Phase 58-part2——Phase 58 完成宣告与收口门禁](./264-phase58-completion-closure.md) | 2026-11-06 | accepted |
| 265 | [Phase 59-part1——个人中心统计卡片总正确字数展示](./265-phase59-profile-total-correct-chars.md) | 2026-11-06 | accepted |
| 266 | [Phase 59-part2——Phase 59 完成宣告与收口门禁](./266-phase59-completion-closure.md) | 2026-11-06 | accepted |
| 267 | [Phase 60-part1——个人中心最近成绩表单场正确字数列](./267-phase60-recent-results-correct-chars.md) | 2026-11-06 | accepted |
| 268 | [Phase 60-part2——Phase 60 完成宣告与收口门禁](./268-phase60-completion-closure.md) | 2026-11-06 | accepted |
| 269 | [Phase 61-part1——个人中心趋势图场次系列](./269-phase61-profile-trend-sessions.md) | 2026-11-06 | accepted |
| 270 | [Phase 61-part2——Phase 61 完成宣告与收口门禁](./270-phase61-completion-closure.md) | 2026-11-06 | accepted |
| 271 | [Phase 62-part1——个人中心趋势图最高速度系列](./271-phase62-profile-trend-max-speed.md) | 2026-11-06 | accepted |
| 272 | [Phase 62-part2——Phase 62 完成宣告与收口门禁](./272-phase62-completion-closure.md) | 2026-11-06 | accepted |
| 273 | [Phase 63-part1——个人中心趋势图平均键准系列](./273-phase63-profile-trend-key-accuracy.md) | 2026-11-06 | accepted |
| 274 | [Phase 63-part2——Phase 63 完成宣告与收口门禁](./274-phase63-completion-closure.md) | 2026-11-06 | accepted |
| 275 | [Phase 64-part1——个人中心趋势图场内峰值速度系列](./275-phase64-profile-trend-peak-speed.md) | 2026-11-06 | accepted |
| 276 | [Phase 64 完成宣告与收口门禁](./276-phase64-completion-closure.md) | 2026-11-06 | accepted |
| 277 | [Phase 65-part1——个人中心最近成绩表单场峰值速度列](./277-phase65-recent-results-peak-speed.md) | 2026-11-06 | accepted |
| 278 | [Phase 65 完成宣告与收口门禁](./278-phase65-completion-closure.md) | 2026-11-06 | accepted |
| 279 | [Phase 66-part1——个人中心统计卡片最高峰值速度展示](./279-phase66-profile-max-peak-speed.md) | 2026-11-06 | accepted |
| 280 | [Phase 66 完成宣告与收口门禁](./280-phase66-completion-closure.md) | 2026-11-06 | accepted |
| 281 | [Phase 67-part1——个人中心统计卡片平均正确率展示](./281-phase67-profile-average-accuracy.md) | 2026-11-06 | accepted |
| 282 | [Phase 67 完成宣告与收口门禁](./282-phase67-completion-closure.md) | 2026-11-06 | accepted |
| 283 | [Phase 68-part1——个人中心最近成绩表单场正确率列](./283-phase68-recent-results-accuracy.md) | 2026-11-07 | accepted |
| 284 | [Phase 68 完成宣告与收口门禁](./284-phase68-completion-closure.md) | 2026-11-07 | accepted |
| 285 | [Phase 69-part1——个人中心趋势图平均峰值速度系列](./285-phase69-profile-trend-avg-peak-speed.md) | 2026-11-07 | accepted |
| 286 | [Phase 69 完成宣告与收口门禁](./286-phase69-completion-closure.md) | 2026-11-07 | accepted |
| 287 | [Phase 70-part1——个人中心统计卡片平均峰值速度展示](./287-phase70-profile-average-peak-speed.md) | 2026-11-07 | accepted |
| 288 | [Phase 70 完成宣告与收口门禁](./288-phase70-completion-closure.md) | 2026-11-07 | accepted |
| 289 | [Phase 71-part1——个人中心趋势图平均正确率系列](./289-phase71-profile-trend-avg-accuracy.md) | 2026-11-07 | accepted |
| 290 | [Phase 71 完成宣告与收口门禁](./290-phase71-completion-closure.md) | 2026-11-07 | accepted |
| 291 | [Phase 72-part1——个人中心趋势图总击键数系列](./291-phase72-profile-trend-key-strokes.md) | 2026-11-07 | accepted |
| 292 | [Phase 72 完成宣告与收口门禁](./292-phase72-completion-closure.md) | 2026-11-07 | accepted |
| 293 | [Phase 73-part1——个人中心趋势图总修正次数系列](./293-phase73-profile-trend-corrections.md) | 2026-11-07 | accepted |
| 294 | [Phase 73 完成宣告与收口门禁](./294-phase73-completion-closure.md) | 2026-11-07 | accepted |
| 295 | [Phase 74-part1——个人中心趋势图总退格次数系列](./295-phase74-profile-trend-backspaces.md) | 2026-11-07 | accepted |
| 296 | [Phase 74 完成宣告与收口门禁](./296-phase74-completion-closure.md) | 2026-11-07 | accepted |
| 297 | [Phase 75-part1——个人中心趋势图总标顶次数系列](./297-phase75-profile-trend-biao-dings.md) | 2026-11-07 | accepted |
| 298 | [Phase 75 完成宣告与收口门禁](./298-phase75-completion-closure.md) | 2026-11-07 | accepted |
| 299 | [Phase 76-part1——个人中心趋势图平均码长系列](./299-phase76-profile-trend-avg-code-length.md) | 2026-11-07 | accepted |
| 300 | [Phase 76 完成宣告与收口门禁](./300-phase76-completion-closure.md) | 2026-11-07 | accepted |
| 301 | [Phase 77-part1——个人中心趋势图平均打词率系列](./301-phase77-profile-trend-avg-word-typing-rate.md) | 2026-11-07 | accepted |
| 302 | [Phase 77 完成宣告与收口门禁](./302-phase77-completion-closure.md) | 2026-11-07 | accepted |
| 303 | [Phase 78-part1——个人中心趋势图峰值码长系列](./303-phase78-profile-trend-peak-code-length.md) | 2026-11-07 | accepted |
| 304 | [Phase 78 完成宣告与收口门禁](./304-phase78-completion-closure.md) | 2026-11-07 | accepted |
| 305 | [Phase 79-part1——个人中心趋势图平均峰值码长系列](./305-phase79-profile-trend-avg-peak-code-length.md) | 2026-11-07 | accepted |
| 306 | [Phase 79 完成宣告与收口门禁](./306-phase79-completion-closure.md) | 2026-11-07 | accepted |
| 307 | [Phase 80-part1——个人中心趋势图峰值击键系列](./307-phase80-profile-trend-peak-key-stroke.md) | 2026-11-07 | accepted |
| 308 | [Phase 80 完成宣告与收口门禁](./308-phase80-completion-closure.md) | 2026-11-07 | accepted |
| 309 | [Phase 81-part1——个人中心趋势图平均峰值击键系列](./309-phase81-profile-trend-avg-peak-key-stroke.md) | 2026-11-08 | accepted |
| 310 | [Phase 81 完成宣告与收口门禁](./310-phase81-completion-closure.md) | 2026-11-08 | accepted |
| 311 | [Phase 82-part1——个人中心趋势图平均击键系列](./311-phase82-profile-trend-avg-key-stroke.md) | 2026-11-08 | accepted |
| 312 | [Phase 82 完成宣告与收口门禁](./312-phase82-completion-closure.md) | 2026-11-08 | accepted |
| 313 | [Phase 83-part1——峰值码长注册表 label 正名](./313-phase83-part1-peak-code-length-label.md) | 2026-11-08 | accepted |
| 314 | [Phase 83 完成宣告与收口门禁](./314-phase83-completion-closure.md) | 2026-11-08 | accepted |
| 315 | [Phase 84-part1——个人中心趋势图平均有效速度系列](./315-phase84-profile-trend-avg-effective-speed.md) | 2026-11-08 | accepted |
| 316 | [Phase 84 完成宣告与收口门禁](./316-phase84-completion-closure.md) | 2026-11-08 | accepted |
| 317 | [Phase 85-part1——个人中心趋势图峰值有效速度系列](./317-phase85-profile-trend-peak-effective-speed.md) | 2026-11-08 | accepted |
| 318 | [Phase 85 完成宣告与收口门禁](./318-phase85-completion-closure.md) | 2026-11-08 | accepted |
| 319 | [Phase 86-part1——个人中心趋势图峰值正确率系列](./319-phase86-profile-trend-peak-accuracy.md) | 2026-11-08 | accepted |
| 320 | [Phase 86 完成宣告与收口门禁](./320-phase86-completion-closure.md) | 2026-11-08 | accepted |
| 321 | [Phase 87-part1——个人中心趋势图峰值打词率系列](./321-phase87-profile-trend-peak-word-typing-rate.md) | 2026-11-08 | accepted |
| 322 | [Phase 87 完成宣告与收口门禁](./322-phase87-completion-closure.md) | 2026-11-08 | accepted |
| 323 | [Phase 88-part1——个人中心趋势图峰值键准系列](./323-phase88-profile-trend-peak-key-accuracy.md) | 2026-11-08 | accepted |
| 324 | [Phase 88 完成宣告与收口门禁](./324-phase88-completion-closure.md) | 2026-11-08 | accepted |
| 325 | [Phase 89-part1——个人中心趋势图平均错误字数系列](./325-phase89-profile-trend-avg-error-chars.md) | 2026-11-08 | accepted |
| 326 | [Phase 89 完成宣告与收口门禁](./326-phase89-completion-closure.md) | 2026-11-08 | accepted |
| 327 | [Phase 90-part1——个人中心趋势图峰值错误字数系列](./327-phase90-profile-trend-peak-error-chars.md) | 2026-11-08 | accepted |
| 328 | [Phase 90 完成宣告与收口门禁](./328-phase90-completion-closure.md) | 2026-11-08 | accepted |
| 329 | [Phase 91-part1——个人中心趋势图平均修正次数系列](./329-phase91-profile-trend-avg-corrections.md) | 2026-11-08 | accepted |
| 330 | [Phase 91 完成宣告与收口门禁](./330-phase91-completion-closure.md) | 2026-11-08 | accepted |
| 331 | [Phase 92-part1——个人中心趋势图峰值修正次数系列](./331-phase92-profile-trend-peak-corrections.md) | 2026-11-08 | accepted |
| 332 | [Phase 92 完成宣告与收口门禁](./332-phase92-completion-closure.md) | 2026-11-08 | accepted |
| 333 | [Phase 93-part1——个人中心趋势图平均退格次数系列](./333-phase93-profile-trend-avg-backspaces.md) | 2026-11-09 | accepted |
| 334 | [Phase 93 完成宣告与收口门禁](./334-phase93-completion-closure.md) | 2026-11-09 | accepted |
| 335 | [Phase 94-part1——个人中心趋势图峰值退格次数系列](./335-phase94-profile-trend-peak-backspaces.md) | 2026-11-09 | accepted |
| 336 | [Phase 94 完成宣告与收口门禁](./336-phase94-completion-closure.md) | 2026-11-09 | accepted |
| 337 | [Phase 95-part1——个人中心趋势图平均标顶次数系列](./337-phase95-profile-trend-avg-biao-dings.md) | 2026-11-09 | accepted |
| 338 | [Phase 95 完成宣告与收口门禁](./338-phase95-completion-closure.md) | 2026-11-09 | accepted |
| 339 | [Phase 96-part1——个人中心趋势图峰值标顶次数系列](./339-phase96-profile-trend-peak-biao-dings.md) | 2026-11-09 | accepted |
| 340 | [Phase 96 完成宣告与收口门禁](./340-phase96-completion-closure.md) | 2026-11-09 | accepted |
| 341 | [Phase 97-part1——个人中心趋势图平均耗时系列](./341-phase97-profile-trend-avg-time.md) | 2026-11-09 | accepted |
| 342 | [Phase 97 完成宣告与收口门禁](./342-phase97-completion-closure.md) | 2026-11-09 | accepted |
| 343 | [Phase 98-part1——个人中心趋势图峰值耗时系列](./343-phase98-profile-trend-peak-time.md) | 2026-11-09 | accepted |
| 344 | [Phase 98 完成宣告与收口门禁](./344-phase98-completion-closure.md) | 2026-11-09 | accepted |
| 345 | [Phase 99-part1——个人中心趋势图平均字数系列](./345-phase99-profile-trend-avg-chars.md) | 2026-11-09 | accepted |
| 346 | [Phase 99 完成宣告与收口门禁](./346-phase99-completion-closure.md) | 2026-11-09 | accepted |
| 347 | [Phase 100-part1——个人中心趋势图峰值字数系列](./347-phase100-profile-trend-peak-chars.md) | 2026-11-09 | accepted |
| 348 | [Phase 100 完成宣告与收口门禁](./348-phase100-completion-closure.md) | 2026-11-09 | accepted |
| 349 | [Phase 101-part1——个人中心趋势图平均正确字数系列](./349-phase101-profile-trend-avg-correct-chars.md) | 2026-11-09 | accepted |
| 350 | [Phase 101 完成宣告与收口门禁](./350-phase101-completion-closure.md) | 2026-11-09 | accepted |
| 351 | [Phase 102-part1——个人中心趋势图峰值正确字数系列](./351-phase102-profile-trend-peak-correct-chars.md) | 2026-11-09 | accepted |
| 352 | [Phase 102 完成宣告与收口门禁](./352-phase102-completion-closure.md) | 2026-11-09 | accepted |
| 353 | [Phase 103-part1——个人中心趋势图平均单场击键总数系列](./353-phase103-part1-profile-trend-avg-key-stroke-count.md) | 2026-11-10 | accepted |
| 354 | [Phase 103 完成宣告与收口门禁](./354-phase103-completion-closure.md) | 2026-11-10 | accepted |
| 355 | [Phase 104-part1——个人中心趋势图峰值单场击键总数系列](./355-phase104-part1-profile-trend-peak-key-stroke-count.md) | 2026-11-10 | accepted |
| 356 | [Phase 104 完成宣告与收口门禁](./356-phase104-completion-closure.md) | 2026-11-10 | accepted |
| 357 | [Phase 105-part1——个人中心趋势图总击键总数系列](./357-phase105-part1-profile-trend-total-key-stroke-count.md) | 2026-11-10 | accepted |
| 358 | [Phase 105 完成宣告与收口门禁](./358-phase105-completion-closure.md) | 2026-11-10 | accepted |
| 359 | [Phase 106-part1——个人中心最近成绩表击键总数列](./359-phase106-part1-recent-results-key-stroke-count.md) | 2026-11-10 | accepted |
| 360 | [Phase 106 完成宣告与收口门禁](./360-phase106-completion-closure.md) | 2026-11-10 | accepted |
| 361 | [Phase 107-part1——个人中心最近成绩表回改列](./361-phase107-part1-recent-results-correction-count.md) | 2026-11-10 | accepted |
| 362 | [Phase 107 完成宣告与收口门禁](./362-phase107-completion-closure.md) | 2026-11-10 | accepted |
| 363 | [Phase 108-part1——个人中心最近成绩表退格列](./363-phase108-part1-recent-results-backspace-count.md) | 2026-11-10 | accepted |
| 364 | [Phase 108 完成宣告与收口门禁](./364-phase108-completion-closure.md) | 2026-11-10 | accepted |
| 365 | [Phase 109-part1——个人中心最近成绩表打词率列](./365-phase109-part1-recent-results-word-typing-rate.md) | 2026-11-10 | accepted |
| 366 | [Phase 109 完成宣告与收口门禁](./366-phase109-completion-closure.md) | 2026-11-10 | accepted |
| 367 | [Phase 110-part1——个人中心最近成绩表标顶列](./367-phase110-part1-recent-results-biao-ding-count.md) | 2026-11-10 | accepted |
| 368 | [Phase 110 完成宣告与收口门禁](./368-phase110-completion-closure.md) | 2026-11-10 | accepted |
| 369 | [Phase 111-part1——个人中心最近成绩表峰值击键列](./369-phase111-part1-recent-results-peak-key-stroke.md) | 2026-11-10 | accepted |
| 370 | [Phase 111 完成宣告与收口门禁](./370-phase111-completion-closure.md) | 2026-11-10 | accepted |
| 371 | [Phase 112-part1——个人中心最近成绩表最短码长列](./371-phase112-part1-recent-results-peak-code-length.md) | 2026-11-10 | accepted |
| 372 | [Phase 112 完成宣告与收口门禁](./372-phase112-completion-closure.md) | 2026-11-10 | accepted |
| 373 | [Phase 113-part1——个人中心最近成绩表平均码长列](./373-phase113-part1-recent-results-code-length.md) | 2026-11-10 | accepted |
| 374 | [Phase 113 完成宣告与收口门禁](./374-phase113-completion-closure.md) | 2026-11-10 | accepted |
| 375 | [Phase 114-part1——个人中心最近成绩表击键列](./375-phase114-part1-recent-results-key-stroke.md) | 2026-11-11 | accepted |
| 376 | [Phase 114 完成宣告与收口门禁](./376-phase114-completion-closure.md) | 2026-11-11 | accepted |
| 377 | [Phase 115-part1——个人中心最近成绩表有效速度列](./377-phase115-part1-recent-results-effective-speed.md) | 2026-11-11 | accepted |
| 378 | [Phase 115 完成宣告与收口门禁](./378-phase115-completion-closure.md) | 2026-11-11 | accepted |
| 379 | [Phase 116-part1——个人中心最近成绩表字准列](./379-phase116-part1-recent-results-char-accuracy.md) | 2026-11-11 | accepted |
| 380 | [Phase 116 完成宣告与收口门禁](./380-phase116-completion-closure.md) | 2026-11-11 | accepted |
| 381 | [Phase 117-part1——个人中心最近成绩表有效字数列](./381-phase117-part1-recent-results-penalized-char-count.md) | 2026-11-11 | accepted |
| 382 | [Phase 117 完成宣告与收口门禁](./382-phase117-completion-closure.md) | 2026-11-11 | accepted |
| 383 | [Phase 118-part1——个人中心最近成绩表回改率列](./383-phase118-part1-recent-results-correction-rate.md) | 2026-11-11 | accepted |
| 384 | [Phase 118 完成宣告与收口门禁](./384-phase118-completion-closure.md) | 2026-11-11 | accepted |
| 385 | [Phase 119-part1——个人中心最近成绩表退格率列](./385-phase119-part1-recent-results-backspace-rate.md) | 2026-11-11 | accepted |
| 386 | [Phase 119 完成宣告与收口门禁](./386-phase119-completion-closure.md) | 2026-11-11 | accepted |
| 387 | [Phase 120-part1——个人中心最近成绩表标顶率列](./387-phase120-part1-recent-results-biao-ding-rate.md) | 2026-11-11 | accepted |
| 388 | [Phase 120 完成宣告与收口门禁](./388-phase120-completion-closure.md) | 2026-11-11 | accepted |
| 389 | [Phase 121-part1——个人中心最近成绩表最慢字耗时列](./389-phase121-part1-recent-results-slowest-char-time.md) | 2026-11-11 | accepted |
| 390 | [Phase 121 完成宣告与收口门禁](./390-phase121-completion-closure.md) | 2026-11-11 | accepted |
| 391 | [Phase 122-part1——个人中心最近成绩表慢字个数列](./391-phase122-part1-recent-results-slow-char-count.md) | 2026-11-11 | accepted |
| 392 | [Phase 122 完成宣告与收口门禁](./392-phase122-completion-closure.md) | 2026-11-11 | accepted |
| 393 | [Phase 123-part1——个人中心最近成绩表慢字总耗时列](./393-phase123-part1-recent-results-slow-char-total-time.md) | 2026-11-11 | accepted |
| 394 | [Phase 123 完成宣告与收口门禁](./394-phase123-completion-closure.md) | 2026-11-11 | accepted |
| 395 | [Phase 124-part1——个人中心最近成绩表首字耗时列](./395-phase124-part1-recent-results-first-char-time.md) | 2026-11-11 | accepted |
| 396 | [Phase 124 完成宣告与收口门禁](./396-phase124-completion-closure.md) | 2026-11-11 | accepted |
| 397 | [Phase 125-part1——个人中心最近成绩表最快字耗时列](./397-phase125-part1-recent-results-fastest-char-time.md) | 2026-11-11 | accepted |
| 398 | [Phase 125 完成宣告与收口门禁](./398-phase125-completion-closure.md) | 2026-11-11 | accepted |
| 399 | [Phase 126-part1——个人中心最近成绩表最长连对列](./399-phase126-part1-recent-results-longest-correct-streak.md) | 2026-11-11 | accepted |
| 400 | [Phase 126 完成宣告与收口门禁](./400-phase126-completion-closure.md) | 2026-11-12 | accepted |
| 401 | [Phase 127-part1——个人中心趋势图平均最慢字耗时系列](./401-phase127-part1-profile-trend-avg-slowest-char-time.md) | 2026-11-12 | accepted |
| 402 | [Phase 127 完成宣告与收口门禁](./402-phase127-completion-closure.md) | 2026-11-12 | accepted |
| 403 | [Phase 128-part1——个人中心最近成绩表最长连错列](./403-phase128-part1-recent-results-longest-wrong-streak.md) | 2026-11-12 | accepted |
| 404 | [Phase 128 完成宣告与收口门禁](./404-phase128-completion-closure.md) | 2026-11-12 | accepted |
| 405 | [Phase 129-part1——个人中心最近成绩表平均连对列](./405-phase129-part1-recent-results-avg-correct-streak.md) | 2026-11-12 | accepted |
| 406 | [Phase 129 完成宣告与收口门禁](./406-phase129-completion-closure.md) | 2026-11-12 | accepted |
| 407 | [Phase 130-part1——个人中心最近成绩表平均连错列](./407-phase130-part1-recent-results-avg-wrong-streak.md) | 2026-11-12 | accepted |
| 408 | [Phase 130 完成宣告与收口门禁](./408-phase130-completion-closure.md) | 2026-11-12 | accepted |
| 409 | [Phase 131-part1——个人中心趋势图平均最长连对系列](./409-phase131-part1-profile-trend-avg-longest-correct-streak.md) | 2026-11-12 | accepted |
| 410 | [Phase 131 完成宣告与收口门禁](./410-phase131-completion-closure.md) | 2026-11-12 | accepted |
| 411 | [Phase 132-part1——个人中心趋势图平均最长连错系列](./411-phase132-part1-profile-trend-avg-longest-wrong-streak.md) | 2026-11-12 | accepted |
| 412 | [Phase 132 完成宣告与收口门禁](./412-phase132-completion-closure.md) | 2026-11-12 | accepted |
| 413 | [Phase 133-part1——个人中心趋势图峰值最长连对系列](./413-phase133-part1-profile-trend-peak-longest-correct-streak.md) | 2026-11-12 | accepted |
| 414 | [Phase 133 完成宣告与收口门禁](./414-phase133-completion-closure.md) | 2026-11-12 | accepted |
| 415 | [D1-part2 注册表发布签名流程与客户端发现页只读展示（D1 收口）](./415-d1-part2-registry-discovery-closure.md) | 2026-11-12 | accepted |
| 416 | [D2-part1 订阅 tag 钉扎后端（D2 进行中）](./416-d2-part1-subscription-tag-pinning-backend.md) | 2026-11-12 | accepted |
| 417 | [D2-part2 订阅管理 UI 钉扎控件（D2 收口）](./417-d2-part2-subscription-pinning-ui.md) | 2026-11-12 | accepted |
| 418 | [D3-part1 背书验签客户端（已验背书数进发现页数据）](./418-d3-part1-endorsement-verification-client.md) | 2026-11-12 | accepted |
| 419 | [D3-part2 发现页背书展示收口（背书人明细 + 无效背书提示）](./419-d3-part2-discovery-endorsement-display-closure.md) | 2026-11-12 | accepted |
| 420 | [D4-part1 L1 文本投稿客户端接入（零生产代码改动）](./420-d4-part1-l1-text-submission.md) | 2026-11-13 | accepted |
| 421 | [D4-part2 L1 文本投稿收口（摘要权利透传 + 列表行许可展示）](./421-d4-part2-l1-text-submission-closure.md) | 2026-11-13 | accepted |
| 422 | [D6-part1 客户端侧：vendored hub manifest 同步（源级 rights 暂丢弃）](./422-d6-part1-hub-manifest-fixture-sync.md) | 2026-11-13 | accepted |
| 423 | [D6-part2 客户端侧：源级 rights 落地（taken-down 停用 / disputed 警告）与收口](./423-d6-part2-client-rights-enforcement.md) | 2026-11-13 | accepted |
| 424 | [D6 后续——「我的订阅」展示已下架源（taken-down 可见性）](./424-d6-followup-subscriptions-taken-down-visibility.md) | 2026-11-13 | accepted |
| 425 | [HCI H1——订阅反馈闭环（发现页 / 目录直加）](./425-hci-h1-subscription-feedback-loop.md) | 2026-11-16 | accepted |
| 426 | [HCI H2——信任确认引导（订阅成功后 pending 时 toast 带动作 + 「我的订阅」行内引导）](./426-hci-h2-trust-confirmation-guidance.md) | 2026-11-16 | accepted |
| 427 | [HCI H3——添加订阅输入校验（空/非法 URL 前端拦截，对话框不再静默关闭）](./427-hci-h3-add-repo-input-validation.md) | 2026-11-16 | accepted |
| 428 | [HCI H4——「载入跟打」禁用原因（状态文案常驻未就绪原因 + 按钮悬停说明）](./428-hci-h4-load-button-disabled-reason.md) | 2026-11-16 | accepted |
| 429 | [HCI H5——发现页可找（搜索 + tag 筛选 + 背书排序 + 「已订阅」态，`Repeater` 换 `ListView`）](./429-hci-h5-discovery-findable.md) | 2026-11-16 | accepted |
| 430 | [HCI H6——首屏与入口（首次打开展开第一组 + 空态加「浏览注册表」直达）](./430-hci-h6-first-group-and-discovery-entry.md) | 2026-11-16 | accepted |
| 431 | [HCI H7——钉扎可用性（即时格式校验 + Releases 指引，退化方案）](./431-hci-h7-pinning-format-validation.md) | 2026-11-16 | accepted |
| 432 | [HCI H8——文案大白话（术语对照表全仓统一替换 + 错误文案重写）](./432-hci-h8-plain-language-copy.md) | 2026-11-16 | accepted |
| 433 | [HCI H9——键盘可达性（列表方向键浏览 + Enter 选中/载入 + 对话框 Esc 与焦点可见）](./433-hci-h9-keyboard-accessibility.md) | 2026-11-16 | accepted |
| 434 | [HCI H10——P2 polish 上（搜索清除、双击提示、订阅行可点、拒绝说明、刷新改名）](./434-hci-h10-polish-upper.md) | 2026-11-16 | accepted |
| 435 | [HCI H11——P2 polish 下（目标放大、加载骨架、状态展开、Toast 加去向）](./435-hci-h11-polish-lower.md) | 2026-11-16 | accepted |
| 436 | [目录预览 / 发现页 / 源状态信号改 Signal(dict)（QML 读不到 Signal(object) 的 dict）](./436-preview-index-status-signals-dict.md) | 2026-11-16 | accepted |
| 437 | [“布局自己会说话”新主线——开源文库四页盘点 + R4 第一遍（功能确认）](./437-no-labels-inventory-pass1.md) | 2026-11-23 | accepted |
| 438 | [“布局自己会说话”新主线——R4 第二遍（删 13 条文字 + 3 条改布局表达）](./438-no-labels-pass2-ui.md) | 2026-11-23 | accepted |
| 439 | [“布局自己会说话”新主线——R4 第三遍（交互收口：键盘可达 + 反馈时序 + 焦点回归）](./439-no-labels-pass3-interaction.md) | 2026-11-23 | accepted |
| 440 | [“布局自己会说话”新主线——两下钻弹窗盘点 + R4 第一遍（功能确认）](./440-no-labels-inventory-dialogs-pass1.md) | 2026-11-23 | accepted |
| 441 | [“布局自己会说话”新主线——R4 第二遍（两下钻弹窗：删 8 条文字 + 2 条改布局表达）](./441-no-labels-pass2-ui-dialogs.md) | 2026-11-23 | accepted |
| 442 | [“布局自己会说话”新主线——R4 第三遍（两下钻弹窗交互收口 + J6/J8 附带修复）](./442-no-labels-pass3-interaction-dialogs.md) | 2026-11-23 | accepted |
| 443 | [“布局自己会说话”新主线——源详情弹窗溢出布局修复（滚动区 + 操作行钉底）](./443-no-labels-source-info-overflow.md) | 2026-11-23 | accepted |
| 444 | [“布局自己会说话”新主线——R4 第三遍收尾：组头刷新 / 详情按钮的键盘等价（行内快捷键 R / I）](./444-no-labels-pass3-group-shortcuts.md) | 2026-11-23 | accepted |
| 445 | [“布局自己会说话”新主线——设置页 / 打字页盘点 + R4 第一遍（功能确认）](./445-no-labels-inventory-settings-typing-pass1.md) | 2026-11-23 | accepted |
| 446 | [“布局自己会说话”新主线——R4 第二遍（打字页：删 9 条文字 + 1 条改布局表达）](./446-no-labels-pass2-ui-typing.md) | 2026-11-23 | accepted |
| 447 | [“布局自己会说话”新主线——R4 第二遍（设置页：删 29 条文字 + 14 条改布局表达）](./447-no-labels-pass2-ui-settings.md) | 2026-11-23 | accepted |
| 448 | [“布局自己会说话”新主线——R4 第三遍（设置页/打字页交互收口）+ S16 图表空态句收口](./448-no-labels-pass3-settings-typing.md) | 2026-11-23 | accepted |
| 449 | [“布局自己会说话”新主线——R4 第三遍（打字页键盘导航收口）](./449-no-labels-pass3-typing-nav.md) | 2026-11-23 | accepted |
| 450 | [“布局自己会说话”新主线——R4 第三遍（设置页键盘入口收口）](./450-no-labels-pass3-settings-entry.md) | 2026-11-23 | accepted |
| 451 | [“布局自己会说话”新主线——R4 第三遍（剩余交互缺口收口）](./451-no-labels-pass3-remaining.md) | 2026-11-23 | accepted |
| 452 | [“布局自己会说话”新主线——R4 第三遍（字符统计同步进行中守卫 + 上 pane 拖动柄键盘等价）](./452-no-labels-pass3-char-stats-handle.md) | 2026-11-23 | accepted |
| 453 | [“布局自己会说话”新主线——导入文本页 / 薄弱字页盘点 + R4 第一遍（功能确认）](./453-no-labels-inventory-upload-weakchars-pass1.md) | 2026-11-23 | accepted |
| 454 | [“布局自己会说话”新主线——导入文本页 / 薄弱字页 R4 第二遍（UI：删文字 + 改布局表达）](./454-no-labels-pass2-ui-upload-weakchars.md) | 2026-11-23 | accepted |
| 455 | [“布局自己会说话”新主线——载文中心六 tab 盘点 + R4 第一遍（功能确认）](./455-no-labels-inventory-hub-pass1.md) | 2026-11-24 | accepted |
| 456 | [“布局自己会说话”新主线——载文中心六 tab R4 第二遍（删文字 + 改布局表达）](./456-no-labels-pass2-ui-hub.md) | 2026-11-24 | accepted |
| 457 | [“布局自己会说话”新主线——载文中心 R4 第三遍（交互收口）](./457-no-labels-pass3-interaction-hub.md) | 2026-11-24 | accepted |
| 458 | [“布局自己会说话”新主线——R4 第三遍剩余遗留收口（I15b 参数输入禁用 + I18(b) Shift 加速 + 内容卡死属性清理）](./458-no-labels-pass3-leftover-closeout.md) | 2026-11-24 | accepted |
| 459 | [“布局自己会说话”新主线——I15a 字符统计同步入口走 worker（服务锁 + 桥接 bool + QML 忙标志改由信号清）](./459-no-labels-i15a-char-stats-worker.md) | 2026-11-24 | accepted |
| 460 | [UpdateChecker 自建 httpx.Client 忽略环境代理（trust_env=False）](./460-update-checker-proxy-env.md) | 2026-11-24 | accepted |
| 461 | [快照三卡失败信号按卡拆分（收口 ADR-459 已知局限）](./461-no-labels-snapshot-failed-isolation.md) | 2026-11-24 | accepted |
| 462 | [客户端接受并展示源级 rights.status=unmaintained（ADR-009 part2）](./462-adr009-part2-unmaintained-client-display.md) | 2026-11-24 | accepted |
| 463 | [IPFS 作为第四镜像通道（客户端读取侧）](./463-ipfs-fourth-mirror-channel.md) | 2026-11-24 | accepted |
| 464 | [订阅携带注册表 hub 的 ipfs_cid，首次 manifest 拉取即可用 IPFS](./464-ipfs-subscribe-carries-cid.md) | 2026-11-24 | accepted |
| 465 | [认领中间态客户端展示（注册表 claims → 组头「已认领」+ 详情认领文案）](./465-claims-in-registry-client-display.md) | 2026-11-24 | accepted |
| 466 | [场景噪声门禁收口——QML 信号处理函数声明形参 + 两处 stale 场景修复](./466-scenario-noise-gate-undeclared-signal-params.md) | 2026-11-24 | accepted |
| 467 | [个人中心趋势图指标条键盘跟随滚动](./467-trend-metric-keyboard-follow-scroll.md) | 2026-11-24 | accepted |
| 468 | [个人中心趋势图指标条按统计口径分组](./468-trend-metric-grouping.md) | 2026-11-24 | accepted |
| 469 | [个人中心趋势图分组切换移出标题行，单独成行](./469-trend-group-selector-own-row.md) | 2026-11-24 | accepted |
| 470 | [键盘设备扫描走 worker（收口 ADR-451 I14a 已知局限：刷新同步 evdev 扫描冻结界面）](./470-keyboard-device-scan-worker.md) | 2026-11-24 | accepted |
| 471 | [键盘设备刷新失败展示文案 + `_resolve_cache` 加锁（收口 ADR-470 已知局限两项）](./471-keyboard-refresh-failure-display.md) | 2026-11-24 | accepted |
| 472 | [已知局限收口——ruff 全仓清零 + 测试 httpx.Client 代理 + 趋势图分组行纵向成本决议（收口 ADR-458/460/469 遗留）](./472-known-limitations-closeout.md) | 2026-11-24 | accepted |
| 473 | [“布局自己会说话”新主线——个人中心页盘点 + R4 第一遍（功能确认）](./473-no-labels-inventory-profile-pass1.md) | 2026-11-25 | accepted |
| 474 | [“布局自己会说话”新主线——个人中心页 R4 第二遍（删 P2 + P20 后半句）+ 第三遍合并收口](./474-no-labels-pass2-profile.md) | 2026-11-25 | accepted |
| 475 | [“布局自己会说话”新主线——主壳（窗口 + 导航 + 全局通知）盘点 + R4 第一遍（功能确认）](./475-no-labels-inventory-shell-pass1.md) | 2026-11-25 | accepted |
| 476 | [“布局自己会说话”新主线——主壳 R4 第二遍（S7 更新通知正文缩短 + 「去更新」动作按钮）](./476-no-labels-pass2-shell.md) | 2026-11-25 | accepted |
| 477 | [“布局自己会说话”新主线——主壳 R4 第三遍（通知内「去更新」按钮 Tab 可达实测 + 6000ms 复核）](./477-no-labels-pass3-shell.md) | 2026-11-25 | accepted |
| 478 | [ui_probe `scroll_into_view` 横向收口 + 嵌套纵向收口](./478-scroll-into-view-horizontal-nested.md) | 2026-12-02 | accepted |
| 479 | [ADR 索引生成器口径收口——索引行逐字取文件 H1](./479-adr-index-generator-canonical-form.md) | 2026-12-02 | accepted |
| 480 | [ADR 索引生成器入仓——`scripts/regen_adr_index.py` + CI `docs-index` 门禁](./480-adr-index-generator-in-repo.md) | 2026-12-02 | accepted |
| 481 | [CI 触发分支扩展到 dev/overhaul](./481-ci-trigger-branches-dev-overhaul.md) | 2026-12-02 | accepted |
| 482 | [分片指标偏好存储下沉到 Port + UseCase](./482-slice-metrics-prefs-sink.md) | 2026-12-02 | accepted |
| 483 | [OttSegmentProvider 工厂下沉到 Port](./483-ott-segment-provider-factory.md) | 2026-12-02 | accepted |
| 484 | [分片 Provider 类兜底下沉到 Port 工厂](./484-segment-provider-factory.md) | 2026-12-02 | accepted |
| 485 | [快照目录服务存储与刷新策略下沉到 Port + ott_sdk](./485-snapshot-catalog-ports.md) | 2026-12-02 | accepted |
| 486 | [快照目录服务的联邦依赖下沉到 Port](./486-federation-provider-port.md) | 2026-12-02 | accepted |
| 487 | [RegistryAdapter 的联邦依赖下沉到 Port](./487-registry-federation-port.md) | 2026-12-02 | accepted |
| 488 | [RegistryAdapter 的 manifest 缓存与注册表抓取依赖下沉到 Port](./488-registry-adapter-manifest-cache-ports.md) | 2026-12-02 | accepted |
| 489 | [AiTextAdapter / GenerateAiTextUseCase 的 LLM 依赖下沉到 Port](./489-ai-text-llm-dependencies-to-port.md) | 2026-12-02 | accepted |
| 490 | [ScriptSandbox 凭据存储缺省装配收口 — 移除 integration 内部的 SecureTokenStore 懒构造](./490-script-sandbox-token-store-default-assembly.md) | 2026-12-02 | accepted |
| 491 | [架构分层规则自动化门禁 — 锁死 ADR-478–490 的分层不变量](./491-layering-conformance-gate.md) | 2026-12-02 | accepted |
| 492 | [分层门禁进 CI + 动态导入封口 — 让门禁在提交链路上不可绕过](./492-layering-gate-ci-dynamic-imports.md) | 2026-12-02 | accepted |
| 493 | [运行时分层门禁（meta_path 守卫 finder）— 封死非字面量动态导入的盲区](./493-layering-runtime-guard.md) | 2026-12-02 | accepted |
| 494 | [非字面量动态导入站点白名单 + 裸包导入分歧契约 — 分层门禁最后一公里](./494-layering-dynamic-import-site-allowlist.md) | 2026-12-02 | accepted |
| 495 | [别名动态导入口径扩展 + 动态导入三分法 — 分层门禁别名盲区收口](./495-layering-alias-dynamic-imports.md) | 2026-12-02 | accepted |
| 496 | [赋值别名与 getattr 形态动态导入口径扩展 — 分层门禁赋值盲区收口](./496-layering-assignment-getattr-imports.md) | 2026-12-02 | accepted |
| 497 | [剩余绑定形态动态导入口径扩展 — 分层门禁绑定盲区收口](./497-layering-remaining-binding-forms.md) | 2026-12-02 | accepted |
| 498 | [属性/下标目标动态导入口径扩展 — 分层门禁属性/下标盲区收口](./498-layering-attribute-subscript-imports.md) | 2026-12-02 | accepted |
| 499 | [生产代码动态执行面（eval/exec/compile）静态门禁 — 分层门禁链的执行面收口](./499-dynamic-exec-gate.md) | 2026-12-03 | accepted |
| 500 | [生产代码动态执行面门禁口径扩展 — 属性/下标目标与 getattr 经属性取得盲区收口 + 参数遮蔽误报修正](./500-dynamic-exec-attr-subscript.md) | 2026-12-03 | accepted |
| 501 | [生产代码动态执行面门禁剩余盲区收口 — 推导式目标遮蔽 + 双重嵌套 getattr + 字符串常量传播](./501-dynamic-exec-remaining.md) | 2026-12-03 | accepted |
| 502 | [生产代码动态执行面门禁跨基名别名还原](./502-cross-base-alias.md) | 2026-12-03 | accepted |
| 503 | [分层门禁跨基名别名还原](./503-layering-cross-base-alias.md) | 2026-12-03 | accepted |
| 504 | [分层门禁字符串常量传播](./504-layering-const-strings.md) | 2026-12-03 | accepted |
| 505 | [分层门禁双重嵌套 getattr 即时调用形收口](./505-layering-nested-getattr.md) | 2026-12-03 | accepted |
| 506 | [分层门禁动态导入首参经常量传播收口](./506-layering-import-first-arg-const.md) | 2026-12-03 | accepted |
| 507 | [分层门禁字符串常量名字链传播收口](./507-layering-const-name-chain.md) | 2026-12-03 | accepted |
| 508 | [执行面门禁字符串常量名字链传播收口](./508-dynamic-exec-const-name-chain.md) | 2026-12-03 | accepted |
| 509 | [分层门禁字符串常量拼接 / 格式化传播收口](./509-layering-const-fold.md) | 2026-12-03 | accepted |
| 510 | [执行面门禁字符串常量拼接 / 格式化传播收口](./510-dynamic-exec-const-fold.md) | 2026-12-03 | accepted |
| 511 | [分层门禁字符串常量折叠扩展形态收口](./511-layering-const-fold-extended.md) | 2026-12-03 | accepted |
| 512 | [执行面门禁字符串常量折叠扩展形态收口](./512-dynamic-exec-const-fold-extended.md) | 2026-12-03 | accepted |
| 513 | [执行面门禁嵌套属性基收口](./513-dynamic-exec-nested-attr-base.md) | 2026-12-03 | accepted |
| 514 | [分层门禁嵌套属性基收口](./514-layering-nested-attr-base.md) | 2026-12-03 | accepted |
| 515 | [执行面门禁经属性/下标持有的模块别名收口](./515-dynamic-exec-module-alias-attr.md) | 2026-12-03 | accepted |
| 516 | [分层门禁模块别名经属性/下标持有收口](./516-layering-module-alias-attr.md) | 2026-12-03 | accepted |
| 517 | [分层门禁模块别名经 getattr/下标间接取得收口](./517-layering-module-alias-indirect.md) | 2026-12-03 | accepted |
| 518 | [执行面门禁模块别名经 getattr/下标间接取得收口](./518-dynamic-exec-module-alias-indirect.md) | 2026-12-03 | accepted |
| 519 | [更新签名链生成侧目标测试收口 + UPDATE_OUT 环境回退修复](./519-update-manifest-generator-tests.md) | 2026-12-03 | accepted |
| 520 | [验签侧镜像降级链目标测试收口 + 空清单禁用修复](./520-manifest-fallback-chain-tests.md) | 2026-12-03 | accepted |
| 521 | [下载侧目标测试收口 + 候选构造容错锁定](./521-download-side-target-tests.md) | 2026-12-03 | accepted |
| 522 | [检查侧目标测试收口](./522-check-side-target-tests.md) | 2026-12-03 | accepted |
| 523 | [下载编排侧目标测试收口](./523-download-orchestration-target-tests.md) | 2026-12-04 | accepted |
| 524 | [L1 规则调试脚本目标测试收口](./524-debug-rule-target-tests.md) | 2026-12-04 | accepted |
| 525 | [字符统计同步 CLI 剩余盲区目标测试收口](./525-char-stats-sync-cli-gaps-target-tests.md) | 2026-12-04 | accepted |
| 526 | [动态执行面门禁剩余分支盲区目标测试收口](./526-dynamic-exec-coverage-gaps-target-tests.md) | 2026-12-04 | accepted |
| 527 | [分层门禁剩余分支盲区目标测试收口](./527-layering-coverage-gaps-target-tests.md) | 2026-12-04 | accepted |
| 528 | [无路由器时 API 镜像候选固定顺序启用](./528-no-router-api-mirror-fixed-order.md) | 2026-12-04 | accepted |
| 529 | [运行时分层门禁剩余分支盲区目标测试收口](./529-runtime-guard-coverage-gaps.md) | 2026-12-04 | accepted |
| 530 | [分发包数据清单清查剩余分支盲区目标测试收口](./530-packaging-inventory-coverage-gaps.md) | 2026-12-04 | accepted |
| 531 | [ADR 索引生成器剩余分支盲区目标测试收口](./531-regen-index-coverage-gaps.md) | 2026-12-04 | accepted |
| 532 | [五脚本 `__main__` 接线目标测试收口](./532-main-entry-coverage.md) | 2026-12-04 | accepted |
| 533 | [OTT 联邦纯核心剩余分支盲区目标测试收口](./533-federation-coverage-gaps.md) | 2026-12-04 | accepted |
| 534 | [`src/` 三处 99% 模块剩余分支盲区目标测试收口](./534-src-coverage-gaps.md) | 2026-12-04 | accepted |
| 535 | [`src/` 七处 90%+ 模块剩余单点盲区目标测试收口](./535-src-coverage-gaps2.md) | 2026-12-04 | accepted |
| 536 | [`src/` 四处 90%+ 模块剩余单点盲区目标测试收口](./536-src-coverage-gaps3.md) | 2026-12-04 | accepted |
| 537 | [`update_checker.py` 剩余单点盲区目标测试收口（97% → 100%）](./537-update-checker-coverage-gaps.md) | 2026-12-04 | accepted |
| 538 | [`script_safety.py` 剩余盲区目标测试收口（96% → 100%）](./538-script-safety-coverage-gaps.md) | 2026-12-04 | accepted |
| 539 | [`typing_events.py` 剩余盲区目标测试收口（94% → 100%）](./539-typing-events-coverage-gaps.md) | 2026-12-04 | accepted |
| 540 | [`src/` 六处 90%+ 叶模块剩余单点盲区目标测试收口](./540-src-coverage-gaps4.md) | 2026-12-04 | accepted |
| 541 | [`src/` 五处 90%+ 叶模块剩余单点盲区目标测试收口](./541-src-coverage-gaps5.md) | 2026-12-04 | accepted |
| 542 | [ott_sdk 四处 90%+ 叶模块剩余单点盲区目标测试收口](./542-ott-sdk-coverage-gaps.md) | 2026-12-04 | accepted |
| 543 | [src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口](./543-src-coverage-gaps5.md) | 2026-12-04 | accepted |
| 544 | [src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口](./544-src-coverage-gaps6.md) | 2026-12-04 | accepted |
| 545 | [src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口](./545-src-coverage-gaps7.md) | 2026-12-04 | accepted |
| 546 | [src/ 三处 90%+ 叶模块剩余单点盲区目标测试收口（+ 两处不可达分支定性）](./546-src-coverage-gaps8.md) | 2026-12-04 | accepted |
| 547 | [src/ 五处 88%+ 近失叶模块剩余单点盲区目标测试收口（+ 两处不可达分支定性）](./547-src-coverage-gaps9.md) | 2026-12-05 | accepted |
| 548 | [integration/ott_rule_interpreter.py 剩余单点盲区目标测试收口（+ 三处不可达分支定性）](./548-rule-interpreter-coverage-gaps.md) | 2026-12-05 | accepted |
| 549 | [三处近失叶模块剩余单点盲区目标测试收口](./549-src-gaps-network-gateway-dsl.md) | 2026-12-05 | accepted |
| 550 | [两处近失模块剩余单点盲区目标测试收口](./550-src-gaps-char-stats-registry.md) | 2026-12-05 | accepted |
| 551 | [两处近失模块剩余单点盲区目标测试收口](./551-src-gaps-session-open-library.md) | 2026-12-05 | accepted |
| 552 | [两处近失适配器剩余单点盲区目标测试收口](./552-two-adapters-coverage-gaps.md) | 2026-12-05 | accepted |
| 553 | [两处近失适配器剩余单点盲区目标测试收口](./553-two-adapters-coverage-gaps.md) | 2026-12-05 | accepted |
| 554 | [三处近失网关剩余单点盲区目标测试收口](./554-three-gateways-coverage-gaps.md) | 2026-12-05 | accepted |
| 555 | [两处近失模块剩余单点盲区目标测试收口](./555-two-modules-coverage-gaps.md) | 2026-12-05 | accepted |
| 556 | [两处近失模块剩余单点盲区目标测试收口](./556-container-font-setup-coverage-gaps.md) | 2026-12-05 | accepted |
| 557 | [三处近失模块剩余单点盲区目标测试收口](./557-three-modules-coverage-gaps.md) | 2026-12-05 | accepted |
| 558 | [runtime_config 第一段剩余单点盲区目标测试收口](./558-runtime-config-segment1-coverage-gaps.md) | 2026-12-05 | accepted |
| 559 | [runtime_config 第二段剩余单点盲区目标测试收口](./559-runtime-config-segment2-coverage-gaps.md) | 2026-12-05 | accepted |
| 560 | [runtime_config 第三段 Part 1 剩余单点盲区目标测试收口](./560-runtime-config-segment3-part1-coverage-gaps.md) | 2026-12-05 | accepted |
| 561 | [runtime_config 第三段 Part 2 剩余单点盲区目标测试收口](./561-runtime-config-segment3-part2-coverage-gaps.md) | 2026-12-05 | accepted |
| 562 | [runtime_config 第三段 Part 3 剩余单点盲区目标测试收口](./562-runtime-config-segment3-part3-coverage-gaps.md) | 2026-12-05 | accepted |
| 563 | [score_gateway 剩余单点盲区目标测试收口](./563-score-gateway-coverage-gaps.md) | 2026-12-05 | accepted |
| 564 | [typing_adapter 代理/属性段剩余单点盲区目标测试收口（Part 1）](./564-typing-adapter-proxy-coverage-gaps-part1.md) | 2026-12-05 | accepted |
| 565 | [typing_adapter Qt 着色与输入处理段剩余单点盲区目标测试收口（Part 2a）](./565-typing-adapter-coloring-input-coverage-gaps-part2a.md) | 2026-12-05 | accepted |
| 566 | [typing_adapter 完成态与载文段剩余单点盲区目标测试收口（Part 2b）](./566-typing-adapter-completion-loading-coverage-gaps-part2b.md) | 2026-12-05 | accepted |
| 567 | [ott_script_runner 资源限制与 Landlock 段剩余单点盲区目标测试收口（Part 1）](./567-ott-script-runner-resource-landlock-coverage-gaps-part1.md) | 2026-12-05 | accepted |
| 568 | [ott_script_runner seccomp 段剩余单点盲区目标测试收口（Part 2）](./568-ott-script-runner-seccomp-coverage-gaps-part2.md) | 2026-12-05 | accepted |
| 569 | [ott_script_runner 受限 builtins 与白名单导入段剩余单点盲区目标测试收口（Part 3）](./569-ott-script-runner-builtins-import-coverage-gaps-part3.md) | 2026-12-06 | accepted |
| 570 | [ott_script_runner 凭据/配置解析与网络门控段剩余单点盲区目标测试收口（Part 4）](./570-ott-script-runner-credentials-network-gate-coverage-gaps-part4.md) | 2026-12-06 | accepted |
| 571 | [ott_script_runner run_script/main 段剩余单点盲区目标测试收口（Part 5）](./571-ott-script-runner-run-script-main-coverage-gaps-part5.md) | 2026-12-06 | accepted |
| 572 | [registry_adapter 剩余单点盲区目标测试收口（82%→100%）](./572-registry-adapter-coverage-gaps.md) | 2026-12-06 | accepted |
| 573 | [bridge.py 分段一目标测试收口（构造辅助 + 联邦分段适配器 + 打字信号与成绩文本）](./573-bridge-segment1-coverage-gaps.md) | 2026-12-06 | accepted |
| 574 | [bridge.py 分段二目标测试收口（信号连接段与各 _on_* 回调）](./574-bridge-segment2-coverage-gaps.md) | 2026-12-06 | accepted |
| 575 | [bridge.py 分段三属性代理段目标测试收口](./575-bridge-segment3-property-proxies-coverage-gaps.md) | 2026-12-06 | accepted |
| 576 | [bridge.py 分段四 Slot 段目标测试收口](./576-bridge-segment4-slot-coverage-gaps.md) | 2026-12-06 | accepted |
| 577 | [bridge.py 分段五薄弱字 + 快照 Slot 段目标测试收口](./577-bridge-segment5-weakchars-snapshot-coverage-gaps.md) | 2026-12-06 | accepted |
| 578 | [bridge.py 分段六字符统计报告 / 按日 Slot 段目标测试收口](./578-bridge-segment6-report-daily-coverage-gaps.md) | 2026-12-06 | accepted |
| 579 | [bridge.py 分段七回执 / 账本 / 导入 / 恢复 / 按日区间 Slot 段目标测试收口](./579-bridge-segment7-receipts-ledger-import-restore-range-coverage-gaps.md) | 2026-12-06 | accepted |
| 580 | [bridge.py 分段八本地 / 联邦载文 Slot 段目标测试收口](./580-bridge-segment8-local-federated-text-loading-coverage-gaps.md) | 2026-12-06 | accepted |
| 581 | [bridge.py 分段九本地长文 / 练单器 Slot 段目标测试收口](./581-bridge-segment9-local-article-trainer-coverage-gaps.md) | 2026-12-06 | accepted |
| 582 | [bridge.py 分段十字提示 / 随机 / 剪贴板 Slot 段目标测试收口](./582-bridge-segment10-ziti-shuffle-clipboard-coverage-gaps.md) | 2026-12-06 | accepted |
| 583 | [bridge.py 分段十一分片执行 / 进度 Slot 段目标测试收口](./583-bridge-segment11-slice-execution-progress-coverage-gaps.md) | 2026-12-06 | accepted |
| 584 | [bridge.py 分段十二上分片条件 / 开关 / 联邦订阅 Slot 段目标测试收口](./584-bridge-segment12a-slice-criteria-switches-federation-coverage-gaps.md) | 2026-12-06 | accepted |
| 585 | [bridge.py 分段十二下（文件末尾）剩余单点盲区目标测试收口](./585-bridge-segment12b-tail-coverage-gaps.md) | 2026-12-06 | accepted |
| 586 | [ott_cached_fetcher.py 剩余单点盲区目标测试收口](./586-ott-cached-fetcher-coverage-gaps.md) | 2026-12-06 | accepted |
| 587 | [global_key_listener.py 剩余单点盲区目标测试收口](./587-global-key-listener-coverage-gaps.md) | 2026-12-06 | accepted |
| 588 | [ott_federation_provider.py 剩余单点盲区目标测试收口](./588-ott-federation-provider-coverage-gaps.md) | 2026-12-06 | accepted |
| 589 | [ott_repo_manifest.py 剩余单点盲区目标测试收口](./589-ott-repo-manifest-coverage-gaps.md) | 2026-12-06 | accepted |
| 590 | [local_article_adapter.py 剩余单点盲区目标测试收口](./590-local-article-adapter-coverage-gaps.md) | 2026-12-06 | accepted |
| 591 | [ott_script_client.py 剩余单点盲区目标测试收口](./591-ott-script-client-coverage-gaps.md) | 2026-12-06 | accepted |
| 592 | [hub_client.py 剩余单点盲区目标测试收口](./592-hub-client-coverage-gaps.md) | 2026-12-06 | accepted |
| 593 | [trainer_adapter.py 剩余单点盲区目标测试收口](./593-trainer-adapter-coverage-gaps.md) | 2026-12-07 | accepted |
| 594 | [mac_key_listener.py 剩余单点盲区目标测试收口](./594-mac-key-listener-coverage-gaps.md) | 2026-12-07 | accepted |
| 595 | [file_local_article_repository.py 剩余单点盲区目标测试收口](./595-file-local-article-repository-coverage-gaps.md) | 2026-12-07 | accepted |
| 596 | [regex_worker.py 剩余单点盲区目标测试收口](./596-regex-worker-coverage-gaps.md) | 2026-12-07 | accepted |
| 597 | [wenlai_provider.py 剩余单点盲区目标测试收口](./597-wenlai-provider-coverage-gaps.md) | 2026-12-07 | accepted |
| 598 | [file_font_repository.py 剩余单点盲区目标测试收口](./598-file-font-repository-coverage-gaps.md) | 2026-12-07 | accepted |
| 599 | [source_status_store.py 剩余单点盲区目标测试收口](./599-source-status-store-coverage-gaps.md) | 2026-12-07 | accepted |
| 600 | [secure_storage.py 剩余单点盲区目标测试收口](./600-secure-storage-coverage-gaps.md) | 2026-12-07 | accepted |
| 601 | [api_client.py 剩余单点盲区目标测试收口](./601-api-client-coverage-gaps.md) | 2026-12-07 | accepted |
| 602 | [smart_router.py 剩余单点盲区目标测试收口](./602-smart-router-coverage-gaps.md) | 2026-12-07 | accepted |
| 603 | [file_segment_provider.py 剩余单点盲区目标测试收口](./603-file-segment-provider-coverage-gaps.md) | 2026-12-07 | accepted |
| 604 | [修复 file_segment_provider.py 混合宽度索引估计漂移](./604-file-segment-provider-mixed-width-drift.md) | 2026-12-07 | accepted |
| 605 | [修复 file_segment_provider.py UTF-16/32 大文件取片崩溃与首块 BOM 索引偏移](./605-file-segment-provider-utf16-midstream-decode.md) | 2026-12-07 | accepted |
| 606 | [wenlai_gateway.py 剩余单点盲区目标测试收口](./606-wenlai-gateway-coverage-gaps.md) | 2026-12-07 | accepted |
| 607 | [ott_client.py 剩余单点盲区目标测试收口](./607-ott-client-coverage-gaps.md) | 2026-12-07 | accepted |
| 608 | [ziti_adapter.py 剩余单点盲区目标测试收口](./608-ziti-adapter-coverage-gaps.md) | 2026-12-07 | accepted |
| 609 | [logger.py 剩余单点盲区目标测试收口](./609-logger-coverage-gaps.md) | 2026-12-07 | accepted |
| 610 | [char_stat.py 与 char_daily_stat.py 剩余单点盲区目标测试收口](./610-char-stats-entities-coverage-gaps.md) | 2026-12-07 | accepted |
| 611 | [qt_async_executor.py / noop_char_stats_repository.py / load_trainer_segment_usecase.py 剩余单点盲区目标测试收口](./611-three-files-coverage-gaps.md) | 2026-12-07 | accepted |
| 612 | [exception_handler.py 死分支修复 + text_load_worker.py 剩余单点盲区目标测试收口](./612-exception-handler-text-load-worker-coverage-gaps.md) | 2026-12-07 | accepted |
| 613 | [src/ 剩余 9 处已证不可达/平台分支 pragma 收口 + 行为锁定测试](./613-src-pragma-unreachable-coverage-gaps.md) | 2026-12-07 | accepted |
| 614 | [mock bridge 生成链目标测试收口](./614-mock-bridge-chain-coverage-gaps.md) | 2026-12-07 | accepted |
| 615 | [ui_probe 四小文件目标测试收口](./615-ui-probe-small-files-coverage-gaps.md) | 2026-12-07 | accepted |
| 616 | [fixtures.py + message_capture.py 目标测试收口](./616-fixtures-message-capture-coverage-gaps.md) | 2026-12-07 | accepted |
| 617 | [selector.py 目标测试收口](./617-selector-coverage-gaps.md) | 2026-12-08 | accepted |
| 618 | [interact.py 目标测试收口](./618-interact-coverage-gaps.md) | 2026-12-08 | accepted |
| 619 | [loader.py 目标测试收口](./619-loader-coverage-gaps.md) | 2026-12-08 | accepted |
| 620 | [snapshot.py 目标测试收口](./620-snapshot-coverage-gaps.md) | 2026-12-08 | accepted |
| 621 | [smoke.py 目标测试收口](./621-smoke-coverage-gaps.md) | 2026-12-08 | accepted |
| 622 | [suite.py 目标测试收口](./622-suite-coverage-gaps.md) | 2026-12-08 | accepted |
| 623 | [app_run.py 目标测试收口](./623-app-run-coverage-gaps.md) | 2026-12-08 | accepted |
| 624 | [scenario.py 目标测试收口](./624-scenario-coverage-gaps.md) | 2026-12-08 | accepted |
| 625 | [ui_probe 收口线已知局限收口——method_name 解码修复 + 三项测试收口](./625-ui-probe-known-limitations-closeout.md) | 2026-12-08 | accepted |
| 626 | [“布局自己会说话”重扫盘点 + R4 第一遍（处理器 toast / 输入区占位 / 趋势图空态）](./626-no-labels-rescan-inventory-pass1.md) | 2026-12-08 | accepted |
| 627 | [“布局自己会说话”重扫盘点 R4 第二遍（删 Z2/Z3、删 Z1/Z4 后半句）+ 第三遍合并收口](./627-no-labels-rescan-pass2.md) | 2026-12-08 | accepted |
| 628 | [趋势图 hasData 语义修正——“区间内有场次”，空态在真实数据路径下可达](./628-profile-trend-has-data-sessions.md) | 2026-12-08 | accepted |
| 629 | [薄弱字页加载三态——失败有信号、空态只认成功回包](./629-weak-chars-load-states.md) | 2026-12-08 | accepted |
| 630 | [设置页字体/字提示失败反馈收口——六路失败不再静默](./630-settings-font-ziti-failure-feedback.md) | 2026-12-08 | accepted |
| 631 | [键盘设备对话框空态门控——加载/失败不再冒充「未发现输入设备」](./631-keyboard-devices-empty-state.md) | 2026-12-08 | accepted |
| 632 | [更新检查手动/自动竞速——手动请求不再被自动回包冒充、无适配器不再永久转圈](./632-update-check-manual-upgrade.md) | 2026-12-08 | accepted |
| 633 | [晴发文失败路由分流——登录/选项失败不再冒充载文失败、无适配器不再永久转圈](./633-wenlai-failure-routing.md) | 2026-12-08 | accepted |
| 634 | [本地长文/练单器/AI 失败信号收口——删除重命名认结果、预览失败不再冒充空内容、无适配器回失败](./634-local-trainer-ai-failure-routing.md) | 2026-12-08 | accepted |
| 635 | [设置页字提示/字体无适配器失败信号收口——刷新不再永久转圈、开关翻转回滚、增删不再静默](./635-settings-ziti-font-no-adapter.md) | 2026-12-08 | accepted |
| 636 | [注册表簇无适配器/无配置失败信号收口——进行中标志必有回包、假成功不再刷新冒充](./636-registry-no-adapter.md) | 2026-12-08 | accepted |
| 637 | [剩余无适配器静默写路径收口——写不进必回失败、控件先回滚再报错](./637-remaining-no-adapter-writes.md) | 2026-12-08 | accepted |
| 638 | [错误文案统一治理——异常原文不再直显，中文人话保留、其余回退](./638-error-message-governance.md) | 2026-12-08 | accepted |
| 639 | [假成功收口——剪贴板复制回 bool 并读回验证、薄弱字无服务回失败](./639-fake-success-closure.md) | 2026-12-08 | accepted |
| 640 | [死信号与死路径收口——无承接信号删除、本地预览整链移除](./640-dead-signal-closure.md) | 2026-12-08 | accepted |
| 641 | [死槽收口——无调用方桥接槽删除、槽盘点断言锁死](./641-dead-slot-closure.md) | 2026-12-09 | accepted |
| 642 | [死属性收口——无读取方桥接属性删除、属性盘点断言锁死](./642-dead-property-closure.md) | 2026-12-09 | accepted |
| 643 | [适配器内部信号盘点锁死、开源文库模型死面收口](./643-dead-adapter-model-closure.md) | 2026-12-09 | accepted |
| 644 | [worker 与键盘监听信号盘点锁死、全仓 Signal 声明面收口](./644-dead-worker-listener-closure.md) | 2026-12-09 | accepted |
| 645 | [QML 死面收口——死属性/死信号链删除、全仓 QML 面盘点锁死](./645-dead-qml-surface-closure.md) | 2026-12-09 | accepted |
| 646 | [Python 死面收口——私有死函数/假参数/写-only 属性删除、盘点锁死](./646-dead-python-surface-closure.md) | 2026-12-09 | accepted |
| 647 | [入口面盘点修正——Wayland 剪贴板已装配核实、空结果回退](./647-entrypoint-inventory-wayland-clipboard.md) | 2026-12-09 | accepted |
| 648 | [PR CI 三平台红根因收口——offscreen、pywin32、沙箱测试钉平台](./648-ci-cross-platform-closure.md) | 2026-12-09 | accepted |
| 649 | [非 UTF-8 locale 编码面收口——CLI stdio、seccomp 探测、显式 encoding](./649-locale-encoding-closure.md) | 2026-12-09 | accepted |
| 650 | [Windows 文件系统面收口——行尾口径、msvcrt 文件锁、symlink 守卫、文件名长度](./650-windows-fs-closure.md) | 2026-12-09 | accepted |
| 651 | [Linux 路径面收口——尊重 XDG_CONFIG_HOME / XDG_DATA_HOME](./651-xdg-paths-closure.md) | 2026-12-09 | accepted |
| 652 | [打包面收口——worker 子进程标志分发（Nuitka 下不再拉起 GUI）](./652-packaged-worker-dispatch-closure.md) | 2026-12-09 | accepted |
| 653 | [日志面收口——路径归一 app_paths、格式化不污染、导入不崩](./653-logging-closure.md) | 2026-12-09 | accepted |
| 654 | [OTA 归档面收口——打包判定单点、zip 恢复权限位、成员先全量校验](./654-ota-archive-closure.md) | 2026-12-09 | accepted |
| 655 | [打包资源根收口——resource_path 单点解析](./655-resource-root-closure.md) | 2026-12-09 | accepted |
| 656 | [持久化原子写收口——utils.atomic_write 单点](./656-atomic-write-closure.md) | 2026-12-09 | accepted |
| 657 | [Unicode 规范化收口——utils.text_normalize 单点（NFC）](./657-unicode-normalize-closure.md) | 2026-12-09 | accepted |
| 658 | [scripts 原子写收口——三脚本直写改走 atomic_write 单点](./658-scripts-atomic-write-closure.md) | 2026-12-09 | accepted |
| 659 | [字素簇段界收口——切段吸附与簇级乱序](./659-grapheme-boundary-closure.md) | 2026-12-09 | accepted |
| 660 | [非有限数收口——外部数值转换单点](./660-non-finite-number-closure.md) | 2026-12-09 | accepted |
| 661 | [JSON 深度收口——外部 JSON 解析单点](./661-json-depth-closure.md) | 2026-12-09 | accepted |
| 662 | [JSON 值域收口——超大整数与孤立代理](./662-json-value-domain-closure.md) | 2026-12-09 | accepted |
| 663 | [响应体流式上限收口——边读边停，远程响应不再无上限](./663-response-body-limit-closure.md) | 2026-12-09 | accepted |
| 664 | [本地文件有界读取收口——file:// 不再是无上限后门](./664-local-file-limit-closure.md) | 2026-12-09 | accepted |
| 665 | [受控重定向收口——不跟随是假成功、无条件跟随是 SSRF](./665-redirect-closure.md) | 2026-12-10 | accepted |
| 666 | [总时长 deadline 收口——空闲超时挡不住滴流](./666-fetch-deadline-closure.md) | 2026-12-10 | accepted |
| 667 | [缓存磁盘配额收口——TTL 只刷新不删除，总量无界](./667-cache-quota-closure.md) | 2026-12-10 | accepted |
| 668 | [OTA 归档资源上限收口——解压总量无界、碰撞校验 O(n²)](./668-archive-limits-closure.md) | 2026-12-10 | accepted |
| 669 | [子进程输出有界读取收口——上限查在全量读入之后等于没有上限](./669-subprocess-output-closure.md) | 2026-12-10 | accepted |
| 670 | [外部元数据集合上限收口——字节上限挡不住条目洪泛](./670-collection-limits-closure.md) | 2026-12-10 | accepted |
| 671 | [L1 规则执行放大收口——规则字节数不等于执行成本](./671-rule-amplification-closure.md) | 2026-12-10 | accepted |
| 672 | [L1.5 DSL 执行成本收口——值大小上限不等于执行成本](./672-dsl-cost-closure.md) | 2026-12-10 | accepted |
| 673 | [损坏文件隔离收口——解析失败回空不等于可以销毁原件](./673-corrupt-quarantine-closure.md) | 2026-12-10 | accepted |
| 674 | [凭据持久化真相收口——会话缓存不等于已保存](./674-credential-persistence-closure.md) | 2026-12-10 | accepted |
| 675 | [后台任务在途/失败真相收口——清脏不等于落库、去重锁可被击穿](./675-inflight-truth-closure.md) | 2026-12-10 | accepted |
| 676 | [外部输入校验/解析成本收口——校验口径与落盘/下游不一致、标记正则二次方](./676-external-input-closure.md) | 2026-12-10 | accepted |
| 677 | [物化放大收口——字节上限挡不住逐字/逐日物化](./677-materialization-closure.md) | 2026-12-10 | accepted |
| 678 | [跨进程持久化真相收口——锁与合并口径不等于不丢数据](./678-cross-process-closure.md) | 2026-12-10 | accepted |
| 679 | [JSON store 跨进程合并收口——整文件覆盖不等于保存成功](./679-json-store-merge-closure.md) | 2026-12-10 | accepted |
| 680 | [字符统计值域收口——校验口径不等于落库真相](./680-char-stats-value-domain-closure.md) | 2026-12-10 | accepted |
| 681 | [历史记录/totals 值域收口——读回不归一化不等于可信](./681-history-totals-value-domain-closure.md) | 2026-12-10 | accepted |
| 682 | [会话落盘失败降级——保存失败不等于成绩丢失](./682-session-persistence-failure-closure.md) | 2026-12-10 | accepted |
| 683 | [其余 JSON store 落盘失败降级——保存失败不等于状态丢失](./683-json-store-persistence-failure-closure.md) | 2026-12-11 | accepted |
| 684 | [练单器/本地文章当前段与 runtime_config 落盘失败降级](./684-segment-config-persistence-failure-closure.md) | 2026-12-11 | accepted |
| 685 | [条目快照 / 源状态落盘失败真相](./685-snapshot-status-persistence-failure-closure.md) | 2026-12-11 | accepted |
| 686 | [本地文件身份 / 扩展名大小写收口](./686-local-file-identity-closure.md) | 2026-12-11 | accepted |
| 687 | [已提交文本真相收口](./687-committed-text-truth-closure.md) | 2026-12-11 | accepted |
| 688 | [本地文本编码口径收口](./688-local-text-encoding-closure.md) | 2026-12-11 | accepted |
| 689 | [乱序面字素簇收口——三处漏口归单点](./689-shuffle-cluster-closure.md) | 2026-12-11 | accepted |
| 690 | [QML 码元切字收口——用户文本取字/截断/计数归码点单点](./690-qml-codepoint-closure.md) | 2026-12-11 | accepted |
| 691 | [搜索折叠收口——全角/NFD/多词查询归折叠单点](./691-search-fold-closure.md) | 2026-12-11 | accepted |
| 692 | [自然序收口——名称列表排序归折叠自然序单点](./692-natural-sort-closure.md) | 2026-12-11 | accepted |
| 693 | [载文不可打字符收口——清洗归 prepare_typing_text 单点](./693-untypeable-text-closure.md) | 2026-12-11 | accepted |
| 694 | [空格等价收口——计分比对归 typing_chars_match 单点](./694-space-equivalence-closure.md) | 2026-12-11 | accepted |
| 695 | [主干身份收口——大小写/NFC-NFD 变体归 stem_identity_key 单点](./695-stem-identity-closure.md) | 2026-12-11 | accepted |
| 696 | [零阈值收口——合法 0 不再被或或默认值吞掉，达标开关显式落盘](./696-zero-threshold-closure.md) | 2026-12-11 | accepted |
| 697 | [综合成绩聚合收口——加权聚合与整篇单场公式等价，键准钳制](./697-aggregate-score-closure.md) | 2026-12-11 | accepted |
| 698 | [分片进度恢复值域收口——快照/达标次数/指标恢复清洗单点](./698-slice-progress-value-domain-closure.md) | 2026-12-11 | accepted |
| 699 | [分片进度条目信封值域收口——标题/片号/推进模式/乱序 seed 清洗单点](./699-progress-entry-envelope-closure.md) | 2026-12-11 | accepted |
| 700 | [条目快照读回信封值域收口——时间戳/策略/身份清洗单点](./700-snapshot-envelope-closure.md) | 2026-12-11 | accepted |
| 701 | [分片指标偏好 / 源状态读回值域收口——清洗单点与防串源](./701-prefs-status-closure.md) | 2026-12-11 | accepted |
| 702 | [LLM 流式 / 更新版本与资产远端形状收口——提取单点与有界清洗](./702-remote-shape-closure.md) | 2026-12-11 | accepted |
| 703 | [ApiClient 返回形状 / 晴发文远端形状收口——信封归一与有界清洗](./703-wenlai-shape-closure.md) | 2026-12-11 | accepted |
| 704 | [repo manifest 远端形状收口——priority 单点与有界清洗](./704-manifest-shape-closure.md) | 2026-12-11 | accepted |
| 705 | [注册表索引与条目归一远端形状收口——unhashable 崩点与有界清洗](./705-registry-normalize-shape-closure.md) | 2026-12-12 | accepted |
| 706 | [条目详情与分段远端形状收口——error 信封不再冒充详情](./706-detail-segment-shape-closure.md) | 2026-12-12 | accepted |
| 707 | [脚本/桥接/规则条目生产者形状收口——容器不再 str() 垃圾化成正文与身份](./707-producer-entry-shape-closure.md) | 2026-12-12 | accepted |
| 708 | [runtime_config 读回值域收口——配置毒化不再反转开关与解除封顶](./708-runtime-config-shape-closure.md) | 2026-12-12 | accepted |
| 709 | [练单器/本地文章当前段进度读回形状收口——毒化条目不再随 flush 写回驻留](./709-segment-progress-shape-closure.md) | 2026-12-12 | accepted |
| 710 | [本地文件索引缓存/展开状态读回形状收口——毒化缓存不再崩取片与驻留](./710-index-cache-view-state-shape-closure.md) | 2026-12-12 | accepted |
| 711 | [SQLite 字统计读回形状收口——一行毒化不再整表崩](./711-sqlite-char-stats-shape-closure.md) | 2026-12-12 | accepted |
| 712 | [遗留本地状态形状收口——font_config / 设备路径 / 正则 worker 不再裸崩](./712-legacy-state-shape-closure.md) | 2026-12-12 | accepted |
| 713 | [RinUI ui 段 / runner 配置形状收口——毒化配置不再崩启动与抹整份配置](./713-ui-runner-shape-closure.md) | 2026-12-12 | accepted |
| 714 | [ThemeManager / RinUI 主题直达面形状收口——非法色不落盘、未知效果不发信号、系统主题异常不裸崩](./714-theme-manager-shape-closure.md) | 2026-12-12 | accepted |
| 715 | [Bridge Slot / 打字身份直达面形状收口——非法身份不驻留、光标不溢出、版本不冒充](./715-bridge-slot-shape-closure.md) | 2026-12-12 | accepted |
| 716 | [开源文库直达面形状收口——毒化订阅不落盘、幽灵组不驻留、回包不冒充](./716-registry-library-shape-closure.md) | 2026-12-12 | accepted |
| 717 | [text/upload/char_stats 直达面形状收口——假 bool 不推进水位、不绕守卫、不写文件](./717-text-upload-char-stats-shape-closure.md) | 2026-12-12 | accepted |
| 718 | [ai/wenlai/ziti/font/trainer/local_article 直达面形状收口——假 bool 不驻留、毒化不落盘、不先派发后崩](./718-adapter-family-shape-closure.md) | 2026-12-12 | accepted |
| 719 | [gateway/usecase 公开直达面形状收口——毒化不派发、假 bool 不冒充、回包不驻留](./719-gateway-usecase-shape-closure.md) | 2026-12-12 | accepted |
| 720 | [domain service 公开直达面形状收口——毒化不驻留、假 bool 不冒充、校验先于落盘](./720-domain-service-shape-closure.md) | 2026-12-12 | accepted |
| 721 | [纯函数 rows 直达面形状收口——报告过滤自愈、载体整包拒绝、指纹不漂移](./721-pure-rows-shape-closure.md) | 2026-12-12 | accepted |
| 722 | [presentation 层直达面形状收口——校验在清状态之前、pending 单点清洗、别名全断](./722-presentation-shape-closure.md) | 2026-12-12 | accepted |
| 723 | [workers/models/utils/security 直达面形状收口——校验在登记/删除/spawn/派发之前、毒化不驻留](./723-workers-models-utils-security-shape-closure.md) | 2026-12-12 | accepted |
| 724 | [ott_sdk 直达面形状收口——内联副本与 utils 同口径、信任/脚本安全门 fail-closed](./724-ott-sdk-shape-closure.md) | 2026-12-12 | accepted |
| 725 | [QML 直达面形状收口——bool 真值、V4Sequence 双认、校验先于写状态](./725-qml-shape-closure.md) | 2026-12-12 | accepted |
| 726 | [CI 场景假同步点收口——关窗等内容消失、按键声明收件人](./726-ci-scenario-sync-points.md) | 2026-12-13 | accepted |
| 727 | [场景 click/type 假成功收口——落点核实与 expect 轮询](./727-ui-probe-click-type-false-success.md) | 2026-12-13 | accepted |
| 728 | [场景 DSL 形状收口——写错的场景不再绿灯](./728-ui-probe-dsl-shape-closure.md) | 2026-12-13 | accepted |
| 729 | [ui_probe 验收判定层假成功收口——没验收到不许绿灯](./729-ui-probe-verdict-shape-closure.md) | 2026-12-13 | accepted |
| 730 | [scripts 门禁层假成功收口——没验收到不许绿灯](./730-scripts-gate-false-success-closure.md) | 2026-12-13 | accepted |
| 731 | [GitHub workflow 层假成功收口——没验收到不许绿灯](./731-workflow-false-success-closure.md) | 2026-12-13 | accepted |
| 732 | [workflow actions SHA 钉版——浮动 tag 不再决定 CI 跑什么](./732-actions-sha-pinning.md) | 2026-12-13 | accepted |
| 733 | [checkout 不持久化凭据——GITHUB_TOKEN 不落盘](./733-checkout-persist-credentials.md) | 2026-12-13 | accepted |
| 734 | [runner 镜像钉版——CI 环境不再随 latest 漂移](./734-runner-image-pinning.md) | 2026-12-13 | accepted |
| 735 | [发布原子性——先建 Release 再发布 OTA 清单](./735-release-atomicity.md) | 2026-12-13 | accepted |
| 736 | [发布通道正确性——预发布不进 OTA、单份变更说明](./736-release-channel-prerelease.md) | 2026-12-13 | accepted |
| 737 | [OTA 清单单调发布——旧版不得覆盖新版清单](./737-manifest-monotonic-publish.md) | 2026-12-13 | accepted |
| 738 | [远端 head 合并整合——推送恢复快进](./738-remote-head-merge-integration.md) | 2026-12-13 | accepted |
| 739 | [CI 等价预检——单进程全量 + Windows 静态危害收口](./739-ci-equivalence-preflight.md) | 2026-12-13 | accepted |
| 740 | [文件系统语义 + 默认编码预检——macOS/Windows 专属失败面收口](./740-fs-encoding-preflight.md) | 2026-12-13 | accepted |
| 741 | [文本写盘行尾预检——Windows CRLF 漂移面收口](./741-text-write-newline-preflight.md) | 2026-12-13 | accepted |
| 742 | [时区等价预检——UTC 环境测不出的日期边界面收口](./742-timezone-equivalence-preflight.md) | 2026-12-13 | accepted |
| 743 | [路径特殊字符预检——空格/CJK 路径下 file:// 编解码收口](./743-special-path-preflight.md) | 2026-12-13 | accepted |
| 744 | [哈希随机化预检——跨进程顺序/摘要确定性门禁](./744-hash-seed-preflight.md) | 2026-12-13 | accepted |
| 745 | [环境路径根预检——XDG/APPDATA 不依赖可解析 home、相对根不落 cwd](./745-env-path-roots-preflight.md) | 2026-12-13 | accepted |
| 746 | [locale 等价预检——非 UTF-8 文件系统编码入口自重启](./746-locale-preflight.md) | 2026-12-13 | accepted |
| 747 | [特殊文件预检——FIFO/设备读面拒绝不挂死](./747-special-file-preflight.md) | 2026-12-14 | accepted |
| 748 | [权限预检——应用私有数据不全员可读](./748-permission-preflight.md) | 2026-12-14 | accepted |
| 749 | [写失败预检——配置/数据根不可写时启动降级不裸崩](./749-write-failure-preflight.md) | 2026-12-14 | accepted |
| 750 | [未来版本数据预检——旧版不降级改写新版配置/历史](./750-future-schema-preflight.md) | 2026-12-14 | accepted |
| 751 | [字统计库未来版预检——旧版不降级改写新版库](./751-future-stats-db-preflight.md) | 2026-12-14 | accepted |
| 752 | [信号预检——SIGTERM 先 flush 再退、Ctrl+C 不再被吞](./752-signal-graceful-shutdown.md) | 2026-12-14 | accepted |
| 753 | [命令行参数预检——--help/--version 不再拉起 GUI](./753-cli-args-preflight.md) | 2026-12-14 | accepted |
| 754 | [显示环境预检——无显示不再播种后 abort](./754-display-preflight.md) | 2026-12-14 | accepted |
| 755 | [单实例守卫——同一配置目录不再双开同库并发](./755-single-instance-guard.md) | 2026-12-14 | accepted |
| 756 | [继承进程状态预检——标准流缺失/破裂管道与 umask 属主位](./756-inherited-process-state-preflight.md) | 2026-12-14 | accepted |
| 757 | [启动资源预检——fd 软上限抬升与不可写目录明说](./757-startup-resource-preflight.md) | 2026-12-14 | accepted |
| 758 | [Qt 环境变量预检——缩放越界与未知渲染后端不再空转/abort](./758-qt-env-preflight.md) | 2026-12-14 | accepted |
| 759 | [坏 HTTP 响应与非法 URL 异常归一化——协议异常不再裸崩、截断不再假成功](./759-malformed-http-closure.md) | 2026-12-14 | accepted |
| 760 | [标准流编码预检——中文判定输出不再静默消失/变转义串](./760-stdio-encoding-preflight.md) | 2026-12-14 | accepted |
| 761 | [信号掩码预检——继承的阻塞掩码不再让 SIGTERM 全无反应](./761-signal-mask-preflight.md) | 2026-12-14 | accepted |
| 762 | [Qt 样式与字体 DPI 预检——未知样式不再 QML 加载崩、巨值 DPI 不再画不出界面](./762-qt-style-fontdpi-preflight.md) | 2026-12-14 | accepted |
| 763 | [Qt 逐屏缩放预检——逐屏倍数过大不再画不出界面/抗 SIGTERM](./763-qt-screen-scale-preflight.md) | 2026-12-14 | accepted |
| 764 | [Qt 窗口几何预检——巨值 -qwindowgeometry 不再画不出界面/抗 SIGTERM](./764-qt-window-geometry-preflight.md) | 2026-12-14 | accepted |
| 765 | [Qt 致命警告预检——继承的 QT_FATAL_WARNINGS 不再让良性警告 abort 整个进程](./765-qt-fatal-warnings-preflight.md) | 2026-12-14 | accepted |
| 766 | [内存上限预检——继承的 RLIMIT_AS/DATA 过低不再播种后 abort](./766-memory-limit-preflight.md) | 2026-12-15 | accepted |
| 767 | [PYTHONPATH 遮蔽预检——同名影子模块不再裸 traceback](./767-pythonpath-shadow-preflight.md) | 2026-12-15 | accepted |
| 768 | [Python 交互模式预检——PYTHONINSPECT 不再让退出挂 REPL](./768-python-inspect-preflight.md) | 2026-12-15 | accepted |
| 769 | [单文件大小上限预检——继承的 RLIMIT_FSIZE 过低不再静默缺文件](./769-file-size-limit-preflight.md) | 2026-12-15 | accepted |
| 770 | [栈上限预检——继承的 RLIMIT_STACK 过低不再界面加载失败](./770-stack-limit-preflight.md) | 2026-12-15 | accepted |
| 771 | [安全路径预检——PYTHONSAFEPATH/-P/-I 不再零播种裸 traceback](./771-safe-path-preflight.md) | 2026-12-15 | accepted |
| 772 | [进程数上限预检——继承的 RLIMIT_NPROC 过低不再裸 traceback / 播种停滞](./772-process-limit-preflight.md) | 2026-12-15 | accepted |
| 773 | [SSL 密钥日志预检——坏掉的 SSLKEYLOGFILE 不再裸 traceback](./773-ssl-keylog-preflight.md) | 2026-12-15 | accepted |
| 774 | [SSL 证书环境预检——失效的 SSL_CERT_FILE/DIR 不再把信任库压到零](./774-ssl-cert-preflight.md) | 2026-12-15 | accepted |
| 775 | [继承信号忽略处置预检——SIGCHLD 被忽略不再子进程假成功、停止信号不再启动窗口被吞](./775-ignored-signal-disposition-preflight.md) | 2026-12-15 | accepted |
| 776 | [继承定时器与非阻塞标准流预检——父进程 alarm 不再中途杀进程、EAGAIN 不再静默吞输出](./776-inherited-timer-nonblock-stdio-preflight.md) | 2026-12-15 | accepted |
| 777 | [错模式与异步信号标准流预检——只读 stdout 不再静默假成功、stdin 数据到达不再 SIGIO 杀进程](./777-wrong-mode-async-stdio-preflight.md) | 2026-12-15 | accepted |
| 778 | [环境配置文件预检——指向 FIFO/特殊设备不再启动无限挂死](./778-special-env-file-preflight.md) | 2026-12-15 | accepted |
| 779 | [CPU 时间上限预检——有限的 RLIMIT_CPU 不再中途杀进程](./779-cpu-time-limit-preflight.md) | 2026-12-15 | accepted |
| 780 | [继承 PATH 预检——空/相对条目不再让当前目录假工具冒充系统工具](./780-inherited-path-preflight.md) | 2026-12-15 | accepted |
| 781 | [动态链接器路径预检——空/相对条目不再让当前目录假库顶替系统库](./781-dynamic-linker-path-preflight.md) | 2026-12-16 | accepted |
| 782 | [Qt 代码加载路径预检——相对条目不再让当前目录假模块顶替内置模块](./782-qt-code-path-preflight.md) | 2026-12-16 | accepted |
| 783 | [相对临时目录预检——更新暂存与脚本临时文件不再落进启动目录](./783-relative-temp-dir-preflight.md) | 2026-12-16 | accepted |
| 784 | [PYTHONEXECUTABLE 预检——继承的宿主解释器路径不再弄丢 venv 前缀](./784-python-executable-preflight.md) | 2026-12-16 | accepted |
| 785 | [CI 三平台收口二轮——播种计数口径、同文件判定与平台前提](./785-ci-platform-closure-round2.md) | 2026-12-16 | accepted |
| 786 | [CI 二轮残差——字体别名警告真修与信号时序断言](./786-ci-round2-residuals.md) | 2026-12-16 | accepted |
| 787 | [Windows launch 测试环境隔离补齐](./787-windows-launch-env-isolation.md) | 2026-12-16 | accepted |
| 788 | [macOS CI 残差收口——平台默认值不再假警告、venv 自重启走对解释器](./788-macos-ci-residuals.md) | 2026-12-16 | accepted |
| 789 | [键盘焦点行在模型晚到/重建后不得缺席](./789-focus-row-rebuild.md) | 2026-12-16 | accepted |
| 790 | [个人中心历史表键盘可达（最后一个 ListView 收口）](./790-profile-history-keyboard.md) | 2026-12-16 | accepted |
| 791 | [滚动容器键盘收口（预览可滚 + 焦点跟随）](./791-focus-scroll-closure.md) | 2026-12-16 | accepted |
| 792 | [Segmented 键盘收口（单 Tab 停点 + 焦点环 + Home/End）](./792-segmented-keyboard-closure.md) | 2026-12-16 | accepted |
| 793 | [图标按钮无障碍名收口（Accessible.name + 获焦提示）](./793-icon-button-accessible-name.md) | 2026-12-16 | accepted |
| 794 | [输入控件无障碍名收口（Accessible.name 取可见标签）](./794-input-accessible-name.md) | 2026-12-16 | accepted |
| 795 | [BusyIndicator 无障碍名收口（加载态读屏可达）](./795-busy-indicator-accessible-name.md) | 2026-12-16 | accepted |
| 796 | [全局通知无障碍收口（创建即播报）](./796-notification-accessible-announce.md) | 2026-12-16 | accepted |
| 797 | [键盘可达列表行无障碍收口（行名 + 移行播报）](./797-list-row-accessible-announce.md) | 2026-12-16 | accepted |
| 798 | [静态文字无障碍收口（RinUI Text 默认 StaticText）](./798-static-text-accessible.md) | 2026-12-16 | accepted |
| 799 | [图表 / 分段组 / 打字进度无障碍收口](./799-chart-segmented-progress-accessible.md) | 2026-12-17 | accepted |
| 800 | [设置页图表无障碍收口](./800-settings-charts-accessible.md) | 2026-12-17 | accepted |
| 801 | [ComboBox 下拉选项无障碍收口](./801-combobox-popup-accessible.md) | 2026-12-17 | accepted |
| 802 | [页面结构无障碍收口（标题层级 + 当前页 + 装饰图）](./802-page-structure-accessible.md) | 2026-12-17 | accepted |
| 803 | [减少动态效果落地（死代码 reducedMotion 接通全链）](./803-reduced-motion.md) | 2026-12-17 | accepted |
| 804 | [自定义可聚焦项无障碍收口（静默 Tab 站）](./804-custom-focusable-accessible.md) | 2026-12-17 | accepted |
| 805 | [纯展示控件无障碍收口（不许诺假动作、裸数字补语义）](./805-display-only-accessible.md) | 2026-12-17 | accepted |
| 806 | [上栏字符状态不只靠颜色（错字下划线 + 主题配色）](./806-char-state-accessible.md) | 2026-12-17 | accepted |
| 807 | [悬停专属解释补键盘/读屏等价（行 description）](./807-hover-tooltip-accessible.md) | 2026-12-17 | accepted |
| 808 | [内联状态/错误文案出现时读屏播报](./808-status-announce.md) | 2026-12-17 | accepted |
| 809 | [文字对比度收口（浅色徽章/强调/系统色过 AA）](./809-text-contrast.md) | 2026-12-17 | accepted |
| 810 | [点按目标尺寸收口（WCAG 2.5.8 下限 24×24）](./810-target-size.md) | 2026-12-17 | accepted |
| 811 | [非文字对比度收口（WCAG 1.4.11 下限 3:1）](./811-non-text-contrast.md) | 2026-12-17 | accepted |
| 812 | [错误预防/识别收口（字体删除确认 + 登录错误播报）](./812-error-prevention.md) | 2026-12-17 | accepted |
| 813 | [WCAG 2.2 新增准则盘点收口（页面焦点跟随 + 输入焦点环 + 分隔条点击步进）](./813-wcag22-new-criteria.md) | 2026-12-17 | accepted |
| 814 | [WCAG 2.1 AA 剩余准则盘点收口（通知时限 + 悬停内容 + 输入用途）](./814-wcag21-remaining-criteria.md) | 2026-12-17 | accepted |
| 815 | [界面文字大小落地（WCAG 1.4.4 文字缩放残差收口）](./815-interface-text-scale.md) | 2026-12-17 | accepted |
| 816 | [窄窗重排（WCAG 1.4.10 残差收窄）](./816-narrow-window-reflow.md) | 2026-12-17 | accepted |
| 817 | [窄窗重排二档（最小窗宽 640→560）](./817-narrow-window-560.md) | 2026-12-17 | accepted |
| 818 | [文字放大 × 窄窗叠加盘点（设置页多控件行换列）](./818-text-scale-narrow-settings.md) | 2026-12-17 | accepted |
| 819 | [文字放大 × 窄窗叠加收口（跟打胶囊行 + 薄弱字页换列）](./819-text-scale-narrow-typing-weak.md) | 2026-12-17 | accepted |
| 820 | [文字放大 × 窄窗叠加收口（载文/开源文库/个人中心）](./820-text-scale-narrow-hub-profile.md) | 2026-12-17 | accepted |
| 821 | [文字放大 × 窄窗叠加收口（弹窗族）](./821-text-scale-narrow-dialogs.md) | 2026-12-17 | accepted |
| 822 | [弹窗纵向 × 最小窗高收口](./822-dialog-vertical-min-height.md) | 2026-12-17 | accepted |
| 823 | [弹窗 chrome 紧凑化 × 最小窗高](./823-dialog-chrome-compact.md) | 2026-12-18 | accepted |
| 824 | [FluentPage 头部容器宽出视口 51px 根因修复](./824-fluentpage-header-container-width.md) | 2026-12-18 | accepted |
| 825 | [短窗重排——最小窗高 520→440](./825-short-window-440.md) | 2026-12-18 | accepted |
| 826 | [跟打历史表键盘横滚收口](./826-history-table-hscroll-keyboard.md) | 2026-12-18 | accepted |
| 827 | [空历史表表头右段列名可达](./827-empty-history-table-header.md) | 2026-12-18 | accepted |
| 828 | [跟打历史表翻页键收口](./828-history-table-page-keys.md) | 2026-12-18 | accepted |
| 829 | [六个键盘 ListView 翻页/首末键收口](./829-list-page-keys.md) | 2026-12-18 | accepted |
| 830 | [表单滚动面翻页/首末键收口](./830-form-scroll-page-keys.md) | 2026-12-18 | accepted |
| 831 | [侧边导航键盘收口（单 Tab 停点 + 方向键移焦 + Enter 激活）](./831-nav-keyboard-closure.md) | 2026-12-18 | accepted |
| 832 | [按钮族 Enter 激活收口（基类单点）](./832-enter-activation.md) | 2026-12-18 | accepted |
| 833 | [下拉与数字框键盘收口（Enter 开弹窗/选定 + 翻页键）](./833-combo-spin-page-keys.md) | 2026-12-18 | accepted |
| 834 | [搜索框 Esc 清空收口（opt-in 基类单点）](./834-search-escape-clear.md) | 2026-12-18 | accepted |
| 835 | [修饰键组合不误触改值/激活控件（基类单点）](./835-modifier-key-guard.md) | 2026-12-18 | accepted |
| 836 | [死/冗余 Tab 停点收口（滚动箭头、表头、指标钮）](./836-dead-tab-stops.md) | 2026-12-18 | accepted |
| 837 | [ComboBox 弹窗键盘收口二（Tab 移焦、Alt+Up、首字母跳转）](./837-combo-popup-keyboard.md) | 2026-12-18 | accepted |
| 838 | [应用层键盘处理器修饰键收口（激活只认无修饰）](./838-app-level-modifier-guard.md) | 2026-12-18 | accepted |
| 839 | [自定义元素读屏动作收口（宣告的动作必须真能执行）](./839-accessible-actions.md) | 2026-12-18 | accepted |
| 840 | [文本编辑菜单收口（鼠标/键盘都打得开、菜单内键盘完整）](./840-text-edit-menu.md) | 2026-12-18 | accepted |
| 841 | [导入文本页拖放 .txt 导入](./841-upload-drop-import.md) | 2026-12-18 | accepted |
| 842 | [全窗口拖放 .txt 导入](./842-window-drop-import.md) | 2026-12-18 | accepted |
| 843 | [全窗口拖放字体导入](./843-font-drop-import.md) | 2026-12-18 | accepted |
| 844 | [多字体导入（拖放批量 + 对话框多选）](./844-font-batch-import.md) | 2026-12-18 | accepted |
| 845 | [快照 .json 拖放预览（只预览不写盘，预览记住文件供合并）](./845-snapshot-drop-preview.md) | 2026-12-18 | accepted |
| 846 | [拖入纯文本载文（与 Ctrl+V 剪贴板载文同路）](./846-plain-text-drop.md) | 2026-12-18 | accepted |
| 847 | [.md/.markdown 文本导入（对话框与拖放同口径）](./847-markdown-text-import.md) | 2026-12-19 | accepted |
| 848 | [.ttc 集合字体导入（对话框/拖放/仓储同口径）](./848-ttc-font-import.md) | 2026-12-19 | accepted |
| 849 | [Ctrl+V 粘贴本地文本文件载文（与拖放同口径）](./849-clipboard-file-paste.md) | 2026-12-19 | accepted |
| 850 | [GitHub 仓库主页/clone/blob 地址自动转 raw manifest 订阅](./850-github-repo-url-normalize.md) | 2026-12-19 | accepted |
| 851 | [Gitee/GitLab blob/tree 地址自动转 raw manifest 订阅](./851-gitee-gitlab-url-normalize.md) | 2026-12-19 | accepted |
| 852 | [全窗口 Ctrl+V 粘贴文件导入（字体/快照/文本与拖放同路）](./852-clipboard-paste-import.md) | 2026-12-19 | accepted |
| 853 | [拖入/粘贴仓库链接进添加订阅（预填 + 自动预览）](./853-repo-link-drop-paste.md) | 2026-12-19 | accepted |
| 854 | [命令行打开文本文件（位置参数进导入预览）](./854-cli-open-text-file.md) | 2026-12-19 | accepted |
| 855 | [单实例转发（第二次启动把文件交给运行中窗口）](./855-single-instance-forward.md) | 2026-12-19 | accepted |
| 856 | [多文本文件导入队列（逐个预览确认）](./856-text-import-queue.md) | 2026-12-19 | accepted |
| 857 | [混合类型拖放/粘贴分组导入（全收逐组分发）](./857-mixed-kind-import.md) | 2026-12-19 | accepted |
| 858 | [拖入/粘贴文件夹展开导入（分类下沉后端单点）](./858-folder-import.md) | 2026-12-19 | accepted |
| 859 | [命令行/单实例转发扩字体/快照/文件夹（与拖放同口径）](./859-cli-import-kinds.md) | 2026-12-19 | accepted |
| 860 | [多快照批量干跑预览 + 一次合并全部](./860-snapshot-batch-import.md) | 2026-12-19 | accepted |
| 861 | [快照导出/导入/恢复状态行归位到各自卡内](./861-snapshot-status-in-card.md) | 2026-12-19 | accepted |
| 862 | [文本/快照导入文件对话框多选（与拖放/粘贴/命令行同口径）](./862-dialog-multi-select.md) | 2026-12-19 | accepted |
| 863 | [命令行/单实例转发认仓库订阅链接（与拖放/粘贴同口径）](./863-cli-repo-url.md) | 2026-12-19 | accepted |
| 864 | [多仓库链接逐个确认队列（拖放/粘贴/命令行同口径）](./864-repo-url-queue.md) | 2026-12-19 | accepted |
| 865 | [.zip 压缩包展开导入（拖放/粘贴/命令行同口径）](./865-zip-import.md) | 2026-12-19 | accepted |
| 866 | [tar 家族压缩包展开导入（拖放/粘贴/命令行同口径）](./866-tar-import.md) | 2026-12-19 | accepted |
| 867 | [导入文件对话框认压缩包（与拖放同口径）](./867-dialog-archive-import.md) | 2026-12-19 | accepted |
| 868 | [单文件压缩导入（内层后缀定类）](./868-single-compressed-import.md) | 2026-12-19 | accepted |
| 869 | [文件夹内压缩包展开导入](./869-folder-archive-import.md) | 2026-12-19 | accepted |
| 870 | [.epub 电子书章节展开导入](./870-epub-import.md) | 2026-12-19 | accepted |
| 871 | [.docx/.odt 办公文档抽正文导入](./871-office-import.md) | 2026-12-20 | accepted |
| 872 | [.html/.htm/.xhtml 网页与 .rtf 抽正文导入](./872-rich-text-import.md) | 2026-12-20 | accepted |
| 873 | [.pdf 抽文字层导入](./873-pdf-import.md) | 2026-12-20 | accepted |
| 874 | [.srt/.vtt/.ass/.ssa 字幕抽台词导入](./874-subtitle-import.md) | 2026-12-20 | accepted |
| 875 | [.pptx/.xlsx/.odp/.ods 演示文稿与表格抽文本导入](./875-office-slides-sheets-import.md) | 2026-12-20 | accepted |
| 876 | [.lrc 歌词与 .csv/.tsv 表格抽正文导入](./876-lyrics-table-import.md) | 2026-12-20 | accepted |
| 877 | [.eml/.mbox 邮件抽主题与正文导入](./877-mail-import.md) | 2026-12-20 | accepted |
| 878 | [.fb2 FictionBook 电子书抽书名与正文导入](./878-fb2-import.md) | 2026-12-20 | accepted |
| 879 | [.mhtml/.mht 网页存档抽标题与正文导入](./879-web-archive-import.md) | 2026-12-20 | accepted |
| 880 | [.ipynb 笔记本抽单元正文导入](./880-notebook-import.md) | 2026-12-20 | accepted |
| 881 | [.ttml/.dfxp/.sbv/.smi/.sami 字幕抽台词导入](./881-subtitle-formats-import.md) | 2026-12-20 | accepted |
| 882 | [.xmind/.mm/.opml 大纲/思维导图抽节点文字导入](./882-outline-import.md) | 2026-12-20 | accepted |
| 883 | [.po/.pot gettext 翻译文件抽原文与译文导入](./883-gettext-import.md) | 2026-12-20 | accepted |
| 884 | [.bib/.ris/.nbib 文献库抽题名与摘要导入](./884-bibliography-import.md) | 2026-12-20 | accepted |
| 885 | [.ics/.ical/.vcf/.vcard 日历与名片抽标题与说明导入](./885-calendar-card-import.md) | 2026-12-20 | accepted |
| 886 | [.tex/.org/.rst/.adoc/.asciidoc 标记文本抽正文导入](./886-markup-import.md) | 2026-12-20 | accepted |
| 887 | [.fountain/.fdx 剧本抽场景与对白导入](./887-screenplay-import.md) | 2026-12-20 | accepted |
| 888 | [ruff format CI 修复——两处长断言行格式化](./888-ruff-format-ci-fix.md) | 2026-12-20 | accepted |
| 889 | [macOS CI 收口——探针字体注入 + 两处平台口径断言](./889-macos-ci-closure.md) | 2026-12-20 | accepted |
| 890 | [等宽族名须经字体库校验——FixedFont 解析结果本身可能是通用名](./890-fixed-font-family-validation.md) | 2026-12-20 | accepted |
| 891 | [导航量宽字体改读 Utils.fontFamily + CPU 上限逃生开关测试竞态收口](./891-navigation-font-family-and-cpu-test-race.md) | 2026-12-20 | accepted |
| 892 | [Windows CI 收口（一）——摘要超时掩盖 + 超长参数 id + 路径口径](./892-windows-ci-closure-part1.md) | 2026-12-20 | accepted |
| 893 | [Windows CI 收口（二）——剩余失败逐类 + 子集字体真 TTF](./893-windows-ci-closure-part2.md) | 2026-12-20 | accepted |
| 894 | [CI 收口（三）——三平台残余失败逐类](./894-ci-closure-part3.md) | 2026-12-21 | accepted |
| 895 | [.mid/.midi/.kar MIDI 卡拉OK抽歌词导入](./895-midi-lyrics-import.md) | 2026-12-21 | accepted |
| 896 | [.ofd OFD 版式文档抽正文导入](./896-ofd-import.md) | 2026-12-21 | accepted |
| 897 | [.mobi/.azw/.azw3/.prc 电子书抽正文导入](./897-mobi-import.md) | 2026-12-21 | accepted |
| 898 | [CI 收口（四）——FetchDeadline 剩余量钳总预算](./898-deadline-remaining-clamp.md) | 2026-12-21 | accepted |
| 899 | [CI 收口（五）——键盘收起组后焦点行落回组头](./899-keyboard-collapse-focus-restore.md) | 2026-12-21 | accepted |
| 900 | [.xliff/.xlf/.sdlxliff/.tmx 翻译文件抽句对导入](./900-xliff-tmx-import.md) | 2026-12-21 | accepted |
| 901 | [办公文档变体抽正文导入（宏/模板/放映/绘图/扁平 ODF）](./901-office-variants-import.md) | 2026-12-21 | accepted |
| 902 | [.rss/.atom/.rdf 订阅源抽标题与正文导入](./902-feed-import.md) | 2026-12-21 | accepted |
| 903 | [.enex 笔记导出抽标题与正文导入](./903-enex-import.md) | 2026-12-21 | accepted |
| 904 | [.xps/.oxps XPS 版式文档抽正文导入](./904-xps-import.md) | 2026-12-21 | accepted |
| 905 | [.apkg/.colpkg Anki 卡组抽卡片文字导入](./905-anki-import.md) | 2026-12-21 | accepted |
| 906 | [.doc/.xls/.ppt 旧版 Office 抽正文导入](./906-legacy-office-import.md) | 2026-12-21 | accepted |
| 907 | [.msg Outlook 邮件抽主题与正文导入](./907-msg-import.md) | 2026-12-21 | accepted |
| 908 | [CI 收口（六）——信息卡预览未到时展开意图不被吞](./908-info-card-pending-expand.md) | 2026-12-21 | accepted |
| 909 | [CI 收口（七）——脚本缓存 ttl=0 时 mtime 略在未来也不回退旧脚本](./909-script-cache-ttl-zero-future-mtime.md) | 2026-12-21 | accepted |
| 910 | [.webarchive Safari 网页存档抽标题与正文导入](./910-webarchive-import.md) | 2026-12-21 | accepted |
| 911 | [.vsdx/.vsdm/.vstx/.vstm/.vssx/.vssm Visio 绘图抽形状文字导入](./911-visio-import.md) | 2026-12-21 | accepted |
| 912 | [.drawio/.dio/.excalidraw/.svg/.svgz 图表抽标签文字导入](./912-diagram-import.md) | 2026-12-21 | accepted |
| 913 | [.dxf CAD 图纸抽标注文字导入](./913-dxf-import.md) | 2026-12-21 | accepted |
| 914 | [.kml/.kmz/.gpx 地理标注抽名称与说明导入](./914-geo-import.md) | 2026-12-21 | accepted |
| 915 | [.m3u/.m3u8/.pls/.cue/.xspf/.asx 播放列表抽曲目文字导入](./915-playlist-import.md) | 2026-12-21 | accepted |
| 916 | [.musicxml/.mxl/.mscz/.mscx 乐谱抽歌词与谱面文字导入](./916-score-import.md) | 2026-12-21 | accepted |
| 917 | [.resx/.strings/.arb/.ftl/.mo 本地化翻译抽文案导入](./917-localization-import.md) | 2026-12-21 | accepted |
| 918 | [.ps/.eps/.epsf PostScript 抽正文导入](./918-postscript-import.md) | 2026-12-22 | accepted |
| 919 | [音频内嵌歌词抽文本导入](./919-audio-lyrics-import.md) | 2026-12-22 | accepted |
| 920 | [视频内嵌字幕抽文本导入](./920-video-subtitle-import.md) | 2026-12-22 | accepted |
| 921 | [图片内嵌文字抽文本导入](./921-image-text-import.md) | 2026-12-22 | accepted |
| 922 | [3D 模型内嵌文字抽文本导入](./922-model-text-import.md) | 2026-12-22 | accepted |
| 923 | [设计稿界面文字抽文本导入](./923-design-text-import.md) | 2026-12-22 | accepted |
| 924 | [白板文字抽文本导入](./924-board-text-import.md) | 2026-12-22 | accepted |
| 925 | [数据库文字抽文本导入](./925-database-text-import.md) | 2026-12-22 | accepted |
| 926 | [结构化数据文字抽文本导入](./926-structured-data-text-import.md) | 2026-12-22 | accepted |
| 927 | [平台条目文字抽文本导入](./927-platform-text-import.md) | 2026-12-22 | accepted |
| 928 | [容器包变体成员导入](./928-container-package-import.md) | 2026-12-22 | accepted |
| 929 | [系统安装包成员导入](./929-system-package-import.md) | 2026-12-22 | accepted |
| 930 | [ISO 镜像成员导入](./930-iso-image-import.md) | 2026-12-22 | accepted |
| 931 | [Cabinet 包成员导入](./931-cabinet-import.md) | 2026-12-22 | accepted |
| 932 | [XAR 包成员导入](./932-xar-import.md) | 2026-12-22 | accepted |
| 933 | [7z 包成员导入](./933-7z-import.md) | 2026-12-22 | accepted |
| 934 | [ar/cpio 归档成员导入](./934-ar-cpio-import.md) | 2026-12-22 | accepted |
| 935 | [compress .Z 与 LZMA-Alone 压缩导入](./935-compress-lzma-import.md) | 2026-12-22 | accepted |
| 936 | [MDict 词典 .mdx 导入](./936-mdict-import.md) | 2026-12-22 | accepted |
| 937 | [StarDict 词典 .ifo 导入](./937-stardict-import.md) | 2026-12-22 | accepted |
| 938 | [DSL 词典 .dsl 导入](./938-dsl-import.md) | 2026-12-22 | accepted |
| 939 | [dictd 词典 .index 导入](./939-dictd-import.md) | 2026-12-22 | accepted |
| 940 | [XDXF 词典 .xdxf/.xdxf.dz 导入](./940-xdxf-import.md) | 2026-12-22 | accepted |
| 941 | [TBX 术语库 .tbx 导入](./941-tbx-import.md) | 2026-12-22 | accepted |
| 942 | [TEI 学术文本 .tei 导入](./942-tei-import.md) | 2026-12-23 | accepted |
| 943 | [DITA 技术文档 .dita/.ditamap 导入](./943-dita-import.md) | 2026-12-23 | accepted |
| 944 | [JATS 期刊论文 .nxml 导入](./944-jats-import.md) | 2026-12-23 | accepted |
| 945 | [DocBook 文档 .dbk 导入](./945-docbook-import.md) | 2026-12-23 | accepted |
| 946 | [AbiWord 文档 .abw/.zabw 导入](./946-abiword-import.md) | 2026-12-23 | accepted |
| 947 | [GraphML 图 .graphml 导入](./947-graphml-import.md) | 2026-12-23 | accepted |
| 948 | [GEDCOM 家谱 .ged 导入](./948-gedcom-import.md) | 2026-12-23 | accepted |
| 949 | [GeoJSON/TopoJSON 地理数据 .geojson/.topojson 导入](./949-geojson-import.md) | 2026-12-23 | accepted |
| 950 | [OSM 地图数据 .osm 导入](./950-osm-import.md) | 2026-12-23 | accepted |
| 951 | [GML 地理标记 .gml 导入](./951-gml-import.md) | 2026-12-23 | accepted |
| 952 | [DBF 属性表 .dbf 导入](./952-dbf-import.md) | 2026-12-23 | accepted |
| 953 | [TCX 运动记录 .tcx 导入](./953-tcx-import.md) | 2026-12-23 | accepted |
| 954 | [HWPX 文档 .hwpx 导入](./954-hwpx-import.md) | 2026-12-23 | accepted |
| 955 | [OpenOffice.org 1.x XML 家族导入](./955-legacy-ooo-import.md) | 2026-12-23 | accepted |
| 956 | [Scribus 文档 .sla/.scd 导入](./956-scribus-import.md) | 2026-12-23 | accepted |
| 957 | [Krita 文档 .kra/.krz 导入](./957-krita-import.md) | 2026-12-23 | accepted |
| 958 | [KiCad 设计文件 .kicad_sch/.kicad_pcb/.kicad_sym/.kicad_mod 导入](./958-kicad-import.md) | 2026-12-23 | accepted |
| 959 | [FreeCAD 文档 .FCStd 导入](./959-freecad-import.md) | 2026-12-23 | accepted |
| 960 | [GIMP 文档 .xcf 导入](./960-gimp-import.md) | 2026-12-23 | accepted |
| 961 | [InDesign IDML 文档 .idml 导入](./961-idml-import.md) | 2026-12-23 | accepted |
| 962 | [Illustrator 文档 .ai/.ait 导入](./962-illustrator-import.md) | 2026-12-23 | accepted |
| 963 | [MindManager 导图 .mmap/.mmat/.xmmap/.xmmat 导入](./963-mmap-import.md) | 2026-12-23 | accepted |
| 964 | [SimpleMind 导图 .smmx 导入](./964-smmx-import.md) | 2026-12-23 | accepted |
| 965 | [CmapTools 概念图 .cxl 导入](./965-cxl-import.md) | 2026-12-23 | accepted |
| 966 | [GEXF 图 .gexf 导入](./966-gexf-import.md) | 2026-12-24 | accepted |
| 967 | [XGMML 图 .xgmml 导入](./967-xgmml-import.md) | 2026-12-24 | accepted |
| 968 | [TGF 图 .tgf 导入](./968-tgf-import.md) | 2026-12-24 | accepted |
| 969 | [Graphviz 图 .gv 导入](./969-gv-import.md) | 2026-12-24 | accepted |
| 970 | [Pajek 图 .net 导入](./970-pajek-import.md) | 2026-12-24 | accepted |
| 971 | [SIF 图 .sif 导入](./971-sif-import.md) | 2026-12-24 | accepted |
| 972 | [LEDA 图 .gw/.lgr 导入](./972-leda-import.md) | 2026-12-24 | accepted |
| 973 | [Tulip 图 .tlp 导入](./973-tulip-import.md) | 2026-12-24 | accepted |
| 974 | [GUESS 图 .gdf 导入](./974-gdf-import.md) | 2026-12-24 | accepted |
| 975 | [UCINET DL 图 .dl 导入](./975-dl-import.md) | 2026-12-24 | accepted |
| 976 | [PlantUML 图 .puml/.plantuml 导入](./976-puml-import.md) | 2026-12-24 | accepted |
| 977 | [Mermaid 图 .mmd/.mermaid 导入](./977-mmd-import.md) | 2026-12-24 | accepted |
| 978 | [D2 图 .d2 导入](./978-d2-import.md) | 2026-12-24 | accepted |
| 979 | [BPMN 图 .bpmn 导入](./979-bpmn-import.md) | 2026-12-24 | accepted |
| 980 | [DMN 决策模型 .dmn 导入](./980-dmn-import.md) | 2026-12-24 | accepted |
| 981 | [CMMN 案例模型 .cmmn 导入](./981-cmmn-import.md) | 2026-12-24 | accepted |
| 982 | [ArchiMate 架构模型 .archimate 导入](./982-archimate-import.md) | 2026-12-24 | accepted |
| 983 | [UML XMI 模型 .xmi/.uml 导入](./983-xmi-import.md) | 2026-12-24 | accepted |
| 984 | [EMF Ecore 元模型 .ecore 导入](./984-ecore-import.md) | 2026-12-24 | accepted |
| 985 | [OWL 本体 .owl 导入](./985-owl-import.md) | 2026-12-24 | accepted |
| 986 | [Turtle RDF .ttl 导入](./986-ttl-import.md) | 2026-12-24 | accepted |
| 987 | [JSON-LD .jsonld 导入](./987-jsonld-import.md) | 2026-12-24 | accepted |
| 988 | [N-Triples/N-Quads .nt/.nq 导入](./988-nt-import.md) | 2026-12-24 | accepted |
| 989 | [TriG .trig 导入](./989-trig-import.md) | 2026-12-24 | accepted |
| 990 | [SPARQL .rq/.sparql 导入](./990-sparql-import.md) | 2026-12-25 | accepted |
| 991 | [GraphQL .graphql/.gql 导入](./991-graphql-import.md) | 2026-12-25 | accepted |
| 992 | [Protobuf .proto 导入](./992-proto-import.md) | 2026-12-25 | accepted |
| 993 | [Thrift .thrift 导入](./993-thrift-import.md) | 2026-12-25 | accepted |
| 994 | [Cap'n Proto .capnp 导入](./994-capnp-import.md) | 2026-12-25 | accepted |
| 995 | [FlatBuffers .fbs 导入](./995-fbs-import.md) | 2026-12-25 | accepted |
| 996 | [Avro .avsc/.avpr 导入](./996-avro-import.md) | 2026-12-25 | accepted |
| 997 | [隔离修剪永不删最新一份](./997-quarantine-prune-keeps-newest.md) | 2026-12-25 | accepted |
| 998 | [XML Schema .xsd 导入](./998-xsd-import.md) | 2026-12-25 | accepted |
| 999 | [RELAX NG .rng 导入](./999-rng-import.md) | 2026-12-25 | accepted |
| 1000 | [Schematron .sch 导入](./1000-sch-import.md) | 2026-12-25 | accepted |
| 1001 | [DTD .dtd 导入](./1001-dtd-import.md) | 2026-12-25 | accepted |
| 1002 | [RELAX NG 紧凑语法 .rnc 导入](./1002-rnc-import.md) | 2026-12-25 | accepted |
| 1003 | [YANG 数据建模 .yang 导入](./1003-yang-import.md) | 2026-12-25 | accepted |
| 1004 | [ASN.1 .asn/.asn1 导入](./1004-asn1-import.md) | 2026-12-25 | accepted |
| 1005 | [WSDL .wsdl 导入](./1005-wsdl-import.md) | 2026-12-25 | accepted |
| 1006 | [XSLT .xsl/.xslt 导入](./1006-xslt-import.md) | 2026-12-25 | accepted |
| 1007 | [XProc .xpl 导入](./1007-xproc-import.md) | 2026-12-25 | accepted |
| 1008 | [XQuery .xq/.xquery 导入](./1008-xquery-import.md) | 2026-12-25 | accepted |
| 1009 | [SCXML .scxml 导入](./1009-scxml-import.md) | 2026-12-25 | accepted |
| 1010 | [VoiceXML .vxml 导入](./1010-vxml-import.md) | 2026-12-25 | accepted |
| 1011 | [SRGS 语法 .grxml 导入](./1011-grxml-import.md) | 2026-12-26 | accepted |
| 1012 | [SSML 语音合成 .ssml 导入](./1012-ssml-import.md) | 2026-12-26 | accepted |
| 1013 | [EMMA 多模态标注 .emma 导入](./1013-emma-import.md) | 2026-12-26 | accepted |
| 1014 | [SMIL 多媒体演示 .smil 导入](./1014-smil-import.md) | 2026-12-26 | accepted |
| 1015 | [MathML 数学公式 .mml 导入](./1015-mathml-import.md) | 2026-12-26 | accepted |
| 1016 | [InkML 数字墨迹 .inkml 导入](./1016-inkml-import.md) | 2026-12-26 | accepted |
| 1017 | [Notation3 规则 .n3 导入](./1017-n3-import.md) | 2026-12-26 | accepted |
| 1018 | [RIF 规则 .rif 导入](./1018-rif-import.md) | 2026-12-26 | accepted |
| 1019 | [OWL 本体 .ofn 导入](./1019-ofn-import.md) | 2026-12-26 | accepted |
| 1020 | [OBO 本体 .obo 导入](./1020-obo-import.md) | 2026-12-26 | accepted |
| 1021 | [ShEx 形状 .shex 导入](./1021-shex-import.md) | 2026-12-26 | accepted |
| 1022 | [Manchester 本体 .omn 导入](./1022-omn-import.md) | 2026-12-26 | accepted |
| 1023 | [OWL/XML 本体 .owx 导入](./1023-owx-import.md) | 2026-12-26 | accepted |
| 1024 | [CLIPS 规则 .clp 导入](./1024-clp-import.md) | 2026-12-26 | accepted |
| 1025 | [Drools 规则 .drl 导入](./1025-drl-import.md) | 2026-12-26 | accepted |
| 1026 | [Prolog 规则 .prolog 导入](./1026-prolog-import.md) | 2026-12-26 | accepted |
| 1027 | [MiniZinc 约束模型 .mzn 导入](./1027-mzn-import.md) | 2026-12-26 | accepted |
| 1028 | [ASP 回答集程序 .lp 导入](./1028-lp-import.md) | 2026-12-26 | accepted |
| 1029 | [SMT-LIB 约束问题 .smt2 导入](./1029-smt2-import.md) | 2026-12-26 | accepted |
| 1030 | [TPTP 定理证明问题 .tptp 导入](./1030-tptp-import.md) | 2026-12-26 | accepted |
| 1031 | [TLA+ 规约 .tla 导入](./1031-tla-import.md) | 2026-12-26 | accepted |
| 1032 | [Alloy 规约 .als 导入](./1032-als-import.md) | 2026-12-26 | accepted |
| 1033 | [Promela 规约 .pml 导入](./1033-pml-import.md) | 2026-12-27 | accepted |
| 1034 | [NuSMV 模型 .smv 导入](./1034-smv-import.md) | 2026-12-27 | accepted |
| 1035 | [PRISM 模型 .prism 导入](./1035-prism-import.md) | 2026-12-27 | accepted |
| 1036 | [mCRL2 规约 .mcrl2 导入](./1036-mcrl2-import.md) | 2026-12-27 | accepted |
| 1037 | [CSP 规约 .csp 导入](./1037-csp-import.md) | 2026-12-27 | accepted |
| 1038 | [Lean 证明 .lean 导入](./1038-lean-import.md) | 2026-12-27 | accepted |
| 1039 | [Coq 证明 .v 导入](./1039-coq-import.md) | 2026-12-27 | accepted |
| 1040 | [Isabelle 证明 .thy 导入](./1040-isabelle-import.md) | 2026-12-27 | accepted |
| 1041 | [Agda 证明 .agda 导入](./1041-agda-import.md) | 2026-12-27 | accepted |
| 1042 | [Idris 程序 .idr 导入](./1042-idris-import.md) | 2026-12-27 | accepted |
| 1043 | [Dafny 程序 .dfy 导入](./1043-dafny-import.md) | 2026-12-27 | accepted |
| 1044 | [F* 程序 .fst 导入](./1044-fstar-import.md) | 2026-12-27 | accepted |
| 1045 | [ATS 程序 .dats 导入](./1045-ats-import.md) | 2026-12-27 | accepted |
| 1046 | [PVS 理论 .pvs 导入](./1046-pvs-import.md) | 2026-12-27 | accepted |
| 1047 | [Boogie 程序 .bpl 导入](./1047-bpl-import.md) | 2026-12-27 | accepted |
| 1048 | [Viper 程序 .vpr 导入](./1048-vpr-import.md) | 2026-12-27 | accepted |
| 1049 | [Why3 程序 .mlw 导入](./1049-mlw-import.md) | 2026-12-27 | accepted |
| 1050 | [Maude 规约 .maude 导入](./1050-maude-import.md) | 2026-12-27 | accepted |
| 1051 | [K 规约 .k 导入](./1051-k-import.md) | 2026-12-27 | accepted |
| 1052 | [B 机器 .mch 导入](./1052-b-machine-import.md) | 2026-12-27 | accepted |
| 1053 | [VDM-SL 规约 .vdmsl 导入](./1053-vdmsl-import.md) | 2026-12-27 | accepted |
| 1054 | [Lustre 程序 .lus 导入](./1054-lustre-import.md) | 2026-12-27 | accepted |
| 1055 | [UPPAAL 模型 .xta 导入](./1055-xta-import.md) | 2026-12-27 | accepted |
| 1056 | [Petri 网 .pnml 导入](./1056-pnml-import.md) | 2026-12-27 | accepted |
| 1057 | [Event-B .bum/.buc 导入](./1057-eventb-import.md) | 2026-12-28 | accepted |
| 1058 | [Tamarin .spthy 导入](./1058-spthy-import.md) | 2026-12-28 | accepted |
| 1059 | [ProVerif .pv 导入](./1059-proverif-import.md) | 2026-12-28 | accepted |
| 1060 | [EasyCrypt .ec 导入](./1060-easycrypt-import.md) | 2026-12-28 | accepted |
| 1061 | [Scyther .spdl 导入](./1061-scyther-import.md) | 2026-12-28 | accepted |
| 1062 | [AVISPA .hlpsl 导入](./1062-hlpsl-import.md) | 2026-12-28 | accepted |
| 1063 | [Verifpal .vp 导入](./1063-verifpal-import.md) | 2026-12-28 | accepted |
| 1064 | [Alice & Bob .anb 导入](./1064-anb-import.md) | 2026-12-28 | accepted |
| 1065 | [CryptoVerif .cv 导入](./1065-cv-import.md) | 2026-12-28 | accepted |
| 1066 | [P语言 .p 导入](./1066-p-import.md) | 2026-12-28 | accepted |
| 1067 | [DiVinE .dve 导入](./1067-dve-import.md) | 2026-12-28 | accepted |
| 1068 | [TTCN-3 .ttcn3 导入](./1068-ttcn3-import.md) | 2026-12-28 | accepted |
| 1069 | [Esterel .strl 导入](./1069-strl-import.md) | 2026-12-28 | accepted |
| 1070 | [SDL .sdl 导入](./1070-sdl-import.md) | 2026-12-28 | accepted |
| 1071 | [MSC .msc 导入](./1071-msc-import.md) | 2026-12-28 | accepted |
| 1072 | [VDM++ .vdmpp 导入](./1072-vdmpp-import.md) | 2026-12-28 | accepted |
| 1073 | [LOTOS .lotos 导入](./1073-lotos-import.md) | 2026-12-28 | accepted |
| 1074 | [CafeOBJ .cafe 导入](./1074-cafeobj-import.md) | 2026-12-28 | accepted |
| 1075 | [CASL .casl 导入](./1075-casl-import.md) | 2026-12-28 | accepted |
| 1076 | [RAISE .rsl 导入](./1076-rsl-import.md) | 2026-12-28 | accepted |
| 1077 | [AADL .aadl 导入](./1077-aadl-import.md) | 2026-12-28 | accepted |
| 1078 | [SysML .sysml 导入](./1078-sysml-import.md) | 2026-12-28 | accepted |
| 1079 | [ANTLR .g4 导入](./1079-g4-import.md) | 2026-12-28 | accepted |
| 1080 | [ABNF .abnf 导入](./1080-abnf-import.md) | 2026-12-28 | accepted |
| 1081 | [EBNF .ebnf 导入](./1081-ebnf-import.md) | 2026-12-29 | accepted |
| 1082 | [BNF .bnf 导入](./1082-bnf-import.md) | 2026-12-29 | accepted |
| 1083 | [PEG .peg 导入](./1083-peg-import.md) | 2026-12-29 | accepted |
| 1084 | [ruff format/check 全仓守卫进测试套件](./1084-ruff-format-guard.md) | 2026-12-29 | accepted |
| 1085 | [Lark .lark 导入](./1085-lark-import.md) | 2026-12-29 | accepted |
| 1086 | [Pest .pest 导入](./1086-pest-import.md) | 2026-12-29 | accepted |
| 1087 | [Nearley .ne 导入](./1087-nearley-import.md) | 2026-12-29 | accepted |
| 1088 | [Peggy .pegjs/.peggy 导入](./1088-peggy-import.md) | 2026-12-29 | accepted |
| 1089 | [Ohm .ohm 导入](./1089-ohm-import.md) | 2026-12-29 | accepted |
| 1090 | [Langium .langium 导入](./1090-langium-import.md) | 2026-12-29 | accepted |
| 1091 | [Xtext .xtext 导入](./1091-xtext-import.md) | 2026-12-29 | accepted |
| 1092 | [textX .tx 导入](./1092-textx-import.md) | 2026-12-29 | accepted |
| 1093 | [JavaCC .jj 导入](./1093-javacc-import.md) | 2026-12-29 | accepted |
| 1094 | [CUP .cup 导入](./1094-cup-import.md) | 2026-12-29 | accepted |
| 1095 | [JFlex .flex/.jflex 导入](./1095-jflex-import.md) | 2026-12-29 | accepted |
| 1096 | [Bison .y/.ypp 导入](./1096-bison-import.md) | 2026-12-29 | accepted |
| 1097 | [Flex .l/.lex 导入](./1097-flex-import.md) | 2026-12-29 | accepted |
| 1098 | [re2c .re 导入](./1098-re2c-import.md) | 2026-12-29 | accepted |
| 1099 | [Ragel .rl/.rh 导入](./1099-ragel-import.md) | 2026-12-29 | accepted |
| 1100 | [gperf .gperf 导入](./1100-gperf-import.md) | 2026-12-29 | accepted |
| 1101 | [Menhir .mly 导入](./1101-menhir-import.md) | 2026-12-30 | accepted |
| 1102 | [ocamllex .mll 导入](./1102-ocamllex-import.md) | 2026-12-30 | accepted |
| 1103 | [Jison .jison 导入](./1103-jison-import.md) | 2026-12-30 | accepted |
| 1104 | [Coco/R .atg 导入](./1104-atg-import.md) | 2026-12-30 | accepted |
| 1105 | [SableCC .sablecc 导入](./1105-sablecc-import.md) | 2026-12-30 | accepted |
| 1106 | [LALRPOP .lalrpop 导入](./1106-lalrpop-import.md) | 2026-12-30 | accepted |
| 1107 | [BNFC .cf 导入](./1107-bnfc-import.md) | 2026-12-30 | accepted |
| 1108 | [SDF3 .sdf3 导入](./1108-sdf3-import.md) | 2026-12-30 | accepted |
| 1109 | [Rascal .rsc 导入](./1109-rascal-import.md) | 2026-12-30 | accepted |
| 1110 | [Alex .x 导入](./1110-alex-import.md) | 2026-12-30 | accepted |
| 1111 | [JJTree .jjt 导入](./1111-jjtree-import.md) | 2026-12-30 | accepted |
| 1112 | [Lezer .grammar 导入](./1112-lezer-import.md) | 2026-12-30 | accepted |
| 1113 | [Lemon .lemon 导入](./1113-lemon-import.md) | 2026-12-30 | accepted |
| 1114 | [Pegen .gram 导入](./1114-pegen-import.md) | 2026-12-30 | accepted |
| 1115 | [Marpa .slif 导入](./1115-marpa-import.md) | 2026-12-30 | accepted |
| 1116 | [Pegex .pgx 导入](./1116-pegex-import.md) | 2026-12-30 | accepted |
| 1117 | [Treetop .treetop 导入](./1117-treetop-import.md) | 2026-12-30 | accepted |
| 1118 | [Citrus .citrus 导入](./1118-citrus-import.md) | 2026-12-30 | accepted |
| 1119 | [JSGF .jsgf 导入](./1119-jsgf-import.md) | 2026-12-30 | accepted |
| 1120 | [FSG .fsg 导入](./1120-fsg-import.md) | 2026-12-30 | accepted |
| 1121 | [ARPA .arpa 导入](./1121-arpa-import.md) | 2026-12-30 | accepted |
| 1122 | [MLF .mlf 导入](./1122-mlf-import.md) | 2026-12-30 | accepted |
| 1123 | [CTM .ctm 导入](./1123-ctm-import.md) | 2026-12-30 | accepted |
| 1124 | [STM .stm 导入](./1124-stm-import.md) | 2026-12-30 | accepted |
| 1125 | [场景 click 等可见 + 弹窗摘要条件等待](./1125-click-waits-visible.md) | 2026-12-31 | accepted |
| 1126 | [RTTM .rttm 导入](./1126-rttm-import.md) | 2026-12-31 | accepted |
| 1127 | [UEM .uem 导入](./1127-uem-import.md) | 2026-12-31 | accepted |
| 1128 | [TRN .trn 导入](./1128-trn-import.md) | 2026-12-31 | accepted |
| 1129 | [钉扎同步回写与刷新补刷](./1129-pin-sync-refresh-pending.md) | 2026-12-31 | accepted |
| 1130 | [TextGrid .textgrid 导入](./1130-textgrid-import.md) | 2026-12-31 | accepted |
| 1131 | [EAF .eaf 导入](./1131-eaf-import.md) | 2026-12-31 | accepted |
| 1132 | [EXB .exb 导入](./1132-exb-import.md) | 2026-12-31 | accepted |
| 1133 | [CHA .cha 导入](./1133-cha-import.md) | 2026-12-31 | accepted |
| 1134 | [TRS .trs 导入](./1134-trs-import.md) | 2026-12-31 | accepted |
| 1135 | [ANVIL .anvil 导入](./1135-anvil-import.md) | 2026-12-31 | accepted |
| 1136 | [HTK 标签 .lab 导入](./1136-lab-import.md) | 2026-12-31 | accepted |
| 1137 | [TIMIT 对齐 .phn/.wrd 导入](./1137-timit-import.md) | 2026-12-31 | accepted |
| 1138 | [FLExText .flextext 导入](./1138-flextext-import.md) | 2026-12-31 | accepted |
| 1139 | [LIFT .lift 导入](./1139-lift-import.md) | 2026-12-31 | accepted |
| 1140 | [SFM .sfm 导入](./1140-sfm-import.md) | 2026-12-31 | accepted |
| 1141 | [CoNLL-U .conllu 导入](./1141-conllu-import.md) | 2026-12-31 | accepted |
| 1142 | [brat .ann 导入](./1142-brat-import.md) | 2026-12-31 | accepted |
| 1143 | [NAF .naf 导入](./1143-naf-import.md) | 2026-12-31 | accepted |
| 1144 | [FoLiA .folia 导入](./1144-folia-import.md) | 2026-12-31 | accepted |
| 1145 | [GATE .gate 导入](./1145-gate-import.md) | 2026-12-31 | accepted |
| 1146 | [TCF .tcf 导入](./1146-tcf-import.md) | 2026-12-31 | accepted |
| 1147 | [CoNLL .conll 导入](./1147-conll-import.md) | 2027-01-01 | accepted |
| 1148 | [MRG .mrg 导入](./1148-mrg-import.md) | 2027-01-01 | accepted |
| 1149 | [CoNLL-X .conllx 导入](./1149-conllx-import.md) | 2027-01-01 | accepted |
| 1150 | [CoNLL-2009 .conll09 导入](./1150-conll09-import.md) | 2027-01-01 | accepted |
| 1151 | [IOB .iob/.iob2 导入](./1151-iob-import.md) | 2027-01-01 | accepted |
| 1152 | [BIOES/BILOU .bioes/.bilou 导入](./1152-bioes-import.md) | 2027-01-01 | accepted |
| 1153 | [CoNLL-U Plus .conllup 导入](./1153-conllup-import.md) | 2027-01-01 | accepted |
| 1154 | [CoNLL-2003 .conll03 导入](./1154-conll03-import.md) | 2027-01-01 | accepted |
| 1155 | [CoNLL-2012 .conll12 导入](./1155-conll12-import.md) | 2027-01-01 | accepted |
| 1156 | [PENMAN .penman 导入](./1156-penman-import.md) | 2027-01-01 | accepted |
| 1157 | [SDP .sdp 导入](./1157-sdp-import.md) | 2027-01-01 | accepted |
| 1158 | [BIO .bio 导入](./1158-bio-import.md) | 2027-01-01 | accepted |
| 1159 | [BMES .bmes 导入](./1159-bmes-import.md) | 2027-01-01 | accepted |
| 1160 | [CoNLL-2002 .conll02 导入](./1160-conll02-import.md) | 2027-01-01 | accepted |
| 1161 | [M2 .m2 导入](./1161-m2-import.md) | 2027-01-01 | accepted |
| 1162 | [A1/A2 .a1/.a2 导入](./1162-a1a2-import.md) | 2027-01-01 | accepted |
| 1163 | [PubTator .pubtator 导入](./1163-pubtator-import.md) | 2027-01-01 | accepted |
| 1164 | [FASTA .fasta 导入](./1164-fasta-import.md) | 2027-01-01 | accepted |
| 1165 | [FASTQ .fastq 导入](./1165-fastq-import.md) | 2027-01-01 | accepted |
| 1166 | [SAM .sam 导入](./1166-sam-import.md) | 2027-01-02 | accepted |
| 1167 | [GFF3 .gff3 导入](./1167-gff3-import.md) | 2027-01-02 | accepted |
| 1168 | [BED .bed 导入](./1168-bed-import.md) | 2027-01-02 | accepted |
| 1169 | [GTF .gtf 导入](./1169-gtf-import.md) | 2027-01-02 | accepted |
| 1170 | [GenBank .gb/.gbk 导入](./1170-genbank-import.md) | 2027-01-02 | accepted |
| 1171 | [EMBL .embl 导入](./1171-embl-import.md) | 2027-01-02 | accepted |
| 1172 | [GFA .gfa 导入](./1172-gfa-import.md) | 2027-01-02 | accepted |
| 1173 | [PDB .pdb 导入](./1173-pdb-import.md) | 2027-01-02 | accepted |
| 1174 | [XYZ .xyz 导入](./1174-xyz-import.md) | 2027-01-02 | accepted |
| 1175 | [MOL/SDF .mol/.sdf 导入](./1175-mol-import.md) | 2027-01-02 | accepted |
| 1176 | [MOL2 .mol2 导入](./1176-mol2-import.md) | 2027-01-02 | accepted |
| 1177 | [CIF .cif 导入](./1177-cif-import.md) | 2027-01-02 | accepted |
| 1178 | [GRO .gro 导入](./1178-gro-import.md) | 2027-01-02 | accepted |
| 1179 | [PSF .psf 导入](./1179-psf-import.md) | 2027-01-02 | accepted |
| 1180 | [PRMTOP .prmtop/.parm7 导入](./1180-prmtop-import.md) | 2027-01-02 | accepted |
| 1181 | [TOP .top/.itp 导入](./1181-top-import.md) | 2027-01-02 | accepted |
| 1182 | [INPCRD .inpcrd/.rst7 导入](./1182-inpcrd-import.md) | 2027-01-02 | accepted |
| 1183 | [LAMMPS .lammpstrj/.dump 导入](./1183-lammps-import.md) | 2027-01-02 | accepted |
| 1184 | [POSCAR .poscar/.contcar 导入](./1184-poscar-import.md) | 2027-01-02 | accepted |
| 1185 | [XSF .xsf 导入](./1185-xsf-import.md) | 2027-01-02 | accepted |
| 1186 | [CELL .cell 导入](./1186-cell-import.md) | 2027-01-03 | accepted |
| 1187 | [PARAM .param 导入](./1187-param-import.md) | 2027-01-03 | accepted |
| 1188 | [FDF .fdf 导入](./1188-fdf-import.md) | 2027-01-03 | accepted |

---

## 编写规范

每个 ADR 文件命名为 `NNN-简短标题.md`，包含：

- **标题**：做了什么决策
- **背景**：为什么需要这个决策
- **选项**：考虑了哪些方案
- **决策**：选择了哪个，为什么
- **影响**：对代码库的影响

---

## 历史归档

已完成的功能详细设计文档和实施方案已移至 `docs/history/`。历史设计文档不修改、不删除。

> 历史设计文档和实施方案已归档，详见 `docs/history/`。
