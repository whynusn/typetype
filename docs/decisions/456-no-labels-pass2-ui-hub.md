# ADR-456: “布局自己会说话”新主线——载文中心六 tab R4 第二遍（删文字 + 改布局表达）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端载文中心（TextLoadHubPage + hub/ 全部子系统 + InstantSourcePanel / WenlaiSourcePanel / AiSourcePanel + 本地文章管理两对话框）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-455（载文中心盘点 + R4 第一遍）的工作清单；HCI 设计文档 `hci-open-library-design.md` 仍为背景参考，H1–H11 的结论不推翻。

## 背景

ADR-455 已盘点载文中心六 tab 的全部常驻文字（50 条），其中 10 条判为第二遍工作量：**删 6 条**（H3、K1、K2、K5、M2、N2）+ **改布局表达 4 条**（K3、K4、M4b、P4），例外保留 2 条（H4、P2）不硬删。本轮是 R4 第二遍（只动 UI）：按盘点表逐条删 / 改，每删一条把 ADR-455 的 pin 从“在位”翻成“已删”，并附删前删后截图对照（R5）。

## 决定

1. **删 6 条**（原文见 ADR-455 盘点表）：
   - **H3**「正在加载条目…」：`TextLoadHubPage.qml` 里 `onFederatedEntriesLoadingChangedRequested` 接线整体移除；其唯一消费就是这句状态写入，故 `HubFederatedSync.qml` 里的信号 `federatedEntriesLoadingChangedRequested` 与转发函数 `onRegistryFederatedEntriesLoadingChanged` 一路整体移除（不是留空接线），组件处理器由 8 个减为 7 个。加载态由左栏 RepoEntriesPanel 的 BusyIndicator 表达。
   - **K1**「正在载入文本，请稍候…」：`HubActionBar.qml` 的 `loadHint` 联邦载入分支删除；承接点是同行 BusyIndicator +「已等 N 秒」（HCI H11 H-20，1 秒计时，结束清零）。
   - **K2**「正在加载条目，请稍候」：`loadHint` 来源加载分支删除；承接点是左栏列表头 BusyIndicator（加载守卫 `loading: currentSource === … && bridge.…Loading` 不动，静态测试锁死）。
   - **K5**「双击条目可直接载入」：`actionBarDoubleClickHint` 整行删除（含 H-12 注释）；双击行为本身不动（条目行 `onEntryActivated` 接线仍在），选中高亮表达之。本条取代 ADR-434 H-12 的右栏提示行（RepoEntriesPanel 行内同句已由 ADR-438 删）。
   - **M2**「每次从晴发文随机获取一篇文章，分段连载，即点即打。」：`WenlaiSourcePanel.qml` 的 `description:` 赋值删除；标题 +「随机一篇」按钮 + 分段模式配置行承接。
   - **N2**「由大模型即时生成一篇练习文本。」：`AiSourcePanel.qml` 的 `description:` 赋值删除；标题 +「生成一篇」按钮 + 模型 / 长度上限配置卡承接。
2. **改布局表达 4 条**：
   - **K3/K4** 两句未选中人话（「先在左侧输入框里输入或粘贴文本，再点「载入跟打」。」「先在左侧列表里点一条文本，再点「载入跟打」。」，`loadHint` 最后两支）删除；`loadHint` 从此只剩校验不通过一支（校验文案本身），其余态为空。承接点是左栏未选中态（无高亮行 / 空输入框）+ 右栏信息卡缺席（「未选择文本」）+「载入跟打」按钮置灰。
   - **M4b**「未登录（部分书库受限）」缩为「未登录」，受限由锁形图标表达：登录状态行首加 `IconWidget`（`ic_fluent_lock_closed_20_regular`，未登录才出现）；「去登录」按钮不变。
   - **P4**「新名称：」：`HubRenameArticleDialog.qml` 的标签行删除，输入框独占一行；对话框标题「重命名」+ 预填现名（打开时全选 + 聚焦）自明。
3. **K1 遗留（ADR-455 决定 4）**：`loadHint` 为空时禁用按钮上的悬停层须隐藏，不留空 tooltip——`loadButtonToolTip` 的可见条件改为 `parent.containsMouse && root.loadHint.length > 0`（覆盖层 MouseArea 本身仍只在按钮禁用时可见）。
4. **骨架收口**：`InstantSourcePanel.qml` 的描述行加 `visible: root.description.length > 0`，描述为空时整行收起，不留空行占位；`description` 属性保留（共享骨架的对外契约，M2/N2 两处赋值删除后默认为空）。
5. **例外保留 2 条不动**：H4（45 秒联邦超时错误，原因 +「只刷新这个源」可操作项）、P2（删除确认「此操作不可撤销」）仍在；本轮只改表达方式、不硬删——实际均未改动措辞。
6. **HCI H4 S-04 的处理**：删后“按钮置灰时未就绪原因必须可感知”改由布局承接（见上各条承接点），不再保证状态文案区永远有一句人话；校验不通过仍是唯一的文字原因（透传校验文案本身）。ARCHITECTURE.md 的 H4 摘要句与 H10 的 K5「保留」说法已同步改写（本轮唯一一次 ARCHITECTURE.md 同步——只改这两句事实摘要，目录结构与组件归属未变）。

## R5 验收：删前删后截图对照

脚本：`~/workspace/goals/typetype-ott/hidden_files/screenshots/adr456/capture_adr456.py`（`--out …/before` / `--mode after --out …/after`）；9 组，`hidden_files/screenshots/adr456/{before,after}/`。逐组复核结果：

| 图 | 删前 | 删后 | 复核 |
|---|---|---|---|
| hub-local-unselected.png | K4 在状态区 | K4 消失，状态区现为「已加载 5 篇本地文章」（被 K4 盖住的 statusMessage 回落）；左栏有文章无高亮行 + 右栏「未选择文本」+ 按钮置灰，未选中一眼可辨 | 通过 |
| hub-custom-empty.png | K3 在状态区 | K3 消失，状态区收起；空输入框 +「自定义文本」+ 按钮置灰，未输入一眼可辨 | 通过 |
| hub-wenlai.png | M2 描述句 + M4b「未登录（部分书库受限）」 | 描述行消失且无空行占位（内容整体上移）；登录行变为 🔒「未登录」+「去登录」，配置卡不变 | 通过 |
| hub-ai.png | N2 描述句 | 描述行消失且无空行占位；「尚未配置 API Key」引导不变 | 通过 |
| hub-repos-doubleclick.png | K5「双击条目可直接载入」在状态区下 | K5 行消失；三条开源文本列表与「已加载 3 条开源文本」不变，双击行为由行本身表达 | 通过 |
| hub-loading-entries.png | H3「正在加载条目…」显示定格 | 不再写该句，自然态为「已加载 3 条开源文本」；加载态由左栏列表头 Busy 表达（静态守卫锁死） | 通过 |
| hub-loading-source.png | K2「正在加载条目，请稍候」在状态区 | K2 消失，状态区回落为「已加载 5 篇本地文章」；「刷新」与「载入跟打」仍置灰 | 通过 |
| hub-loading-federated.png | K1「正在载入文本，请稍候…」+ Busy +「已等 3 秒」 | K1 消失，只剩 Busy +「已等 3 秒」+ 置灰的「载入跟打」——K1 的承接点完整在位 | 通过 |
| hub-rename-dialog.png | P4「新名称：」+ 预填「未选择文章」 | 标签消失，输入框独占一行，标题「重命名」+ 预填现名自明 | 通过 |

- 9 组全部通过，**无判回项**，例外保留的 H4/P2 未动。
- 拍摄说明（记进脚本头）：tab 切换须用 `text_equals` + `visible: true` 过滤——六 tab 面板常驻实例化，隐藏面板里的同名标题文本会抢 `index: 0`（首轮 wenlai/ai 两张因此拍成自定义 tab，已重拍）；右栏操作按钮行在 1050 高下仍被折在状态文案行之下，窗口改 1280×1200 + 按 Flickable 祖先滚到底（滚两次，第二次按重算后的 contentHeight 补滚）；H3 的 after 图不写显示定格——写入口已删，脚本 `--mode after` 时只拍自然态；加载态注入（`currentSourceLoading` / `federatedContentLoading` / `readyForLoad`）只改 HubActionBar 展示属性，进程随后退出，不影响持久状态。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass1_inventory_hub.py` + `tests/test_qml_hub_action_bar.py` + `tests/test_qml_hci_h10_polish.py` + `tests/test_qml_hub_federated_sync.py`：**49 passed**（pin 10 条由“在位”翻为“已删”；新增 H3 接线与信号一路移除断言、骨架描述行收起断言、tooltip 空值隐藏断言）。
- 场景：`component-load-button-hint` **29/29**（loadHint 新表：未选中 / 联邦载入中 / 来源加载中三态均为空，校验透传不变，错误优先不变）；`app-open-library-h10-polish` **18/18**（双击提示行改为 `exists: false` 缺席断言；11 条警告为既有「Parameter … is not declared」，与改动前一致）。
- `ruff check` 与 `ruff format --check`（4 个改动测试文件）全过。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（本轮，`full_run_adr456.txt`）：**6420 passed / 3 failed**（317.06s；上轮 6392 passed / 26 failed / 3 errors——passed +28：本轮新增测试 2 则全过，另 26 个基线抖动节点本轮通过，二者相抵），3 个失败节点逐项归一化比对全部在 fail_after.txt 基线 34 节点内，**新增失败 0**（compare_full_run.py，exit 0；31 个基线节点本轮未复现，环境抖动）。
- docs 校验 `scripts/verify-framework.sh` 通过（13 通过 / 14 警告 / 0 错误，警告为 skills 缺状态标记旧项）。

## 基线比对

- 全量（本轮，`full_run_adr456.txt`：尾部 40 行，含完整 short summary 与最后一段失败明细）：**6420 passed / 3 failed**（317.06s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 失败节点 3 个，**全部在基线 34 节点之内，新增失败 0**（按节点 id 归一化比对，与 outcome 种类的 ERROR/FAILED 翻转无关）：
    - `tests/ui_probe/test_app_run.py::test_real_client_boots_without_qml_errors`（基线 ERROR → 本轮 FAILED，同一节点）；
    - `tests/ui_probe/test_scenario.py::test_every_scenario_passes`（基线 ERROR → 本轮 FAILED；ADR-455 已记录该翻转，同一根因——场景噪声断言命中的既有 TypingPage「Parameter … is not declared」警告）；
    - `tests/ui_probe/test_scenario.py::test_scenarios_are_free_of_qml_noise`（基线 ERROR → 本轮 FAILED，同一根因）。
  - 3 个失败的根因均为既有 QML 噪声（TypingPage / TextLoadHubPage 旧式信号处理器「Parameter … is not declared」警告），与本轮改动的两场景无关：`component-load-button-hint` 单跑 29/29、警告 0；`app-open-library-h10-polish` 单跑 18/18、警告 11（与改动前一致的既有同类警告，场景文件内有记录）。
  - 场景全量（`--all`，41 个）：30 通过 / 11 失败；11 个失败全是 `no_new_messages` 步骤被既有警告绊倒，功能步骤全部通过；本轮两场景 29/29 与 18/18 全过。另有一条 `TextLoadHubPage.qml:346:9: Unable to assign [undefined] to bool`（`panelInfoVisible` 绑定在切 tab 瞬间取到 undefined）——已用 `git stash` 对照验证为改动前即有：改动前跑 `app-text-hub-sources` 同样 14/16、警告 14，警告集合与改动后完全一致，仅 `entries` 警告行号随 H3 接线删除由 649 移到 644。
- `full_run_adr456.txt` 只存了尾部 40 行（本次管道误写，往轮应存全量输出）；节点比对以 short summary 为准，完整。

## 过程问题（拍摄与探针发现，记档）

- **AI「去配置」按钮离屏不渲染（既有伪影，非本轮回归）**：before/after 两轮截图里 AI 未配置引导都只见「尚未配置 API Key」，不见「去配置」按钮；对象树探针证实按钮在位（`visible: true`、`enabled: true`、68×33、居中），只是高亮按钮的 accent 背景离屏不渲染（白字白底，同对话框 OK 按钮的已知离屏伪影家族：dialog-shadow-fix 与 H3 白字白底同类）。真机应正常渲染；不属于本轮范围，未动。
- **K2 承接点的截图局限**：K2 定格只注入了 HubActionBar 的 `currentSourceLoading`（桥接 `federatedEntriesLoading` / `localArticleLoading` 是只读 Python Property，探针无法注入），故 after 图里左栏列表头 Busy 未转起来；左栏 Busy 由静态加载守卫测试锁死（`test_hub_source_stack_list_states`），不在截图里重复证明。
- **K5 定格的按钮行**：repos tab 内容比 local tab 多一行（K5 行），滚到底后按钮行仍差约 40px 在视口之下；K5 行本身在位即已证明删除前后对照成立，按钮行证据由联邦载入图（Busy + 已等秒数 + 置灰按钮完整在位）覆盖，不再追高窗口。

## 遗留

- 第三遍（ADR-457 候选）：载文中心交互——焦点顺序逐项核对、键盘可达（ADR-455 第一遍只确认无 `focusPolicy: NoFocus`）、反馈时序；I15a 字符统计 I/O 仍是 GUI 线程同步（worker 化是后端改动）；I15b 参数输入进行中仍可编辑；I18(b) 上下键无 Shift 加速；`UploadContentCard.maxContentLength` 属性仍保留为卡片接口（页面仍传入）。
- 推送导出待刷新到本轮提交（见运行小结）。
