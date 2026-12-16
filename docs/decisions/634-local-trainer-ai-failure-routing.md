# ADR-634: 本地长文/练单器/AI 失败信号收口——删除重命名认结果、预览失败不再冒充空内容、无适配器回失败

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：本地长文删除/重命名结果（`LocalArticleAdapter.deleteArticle` / `renameArticle`）、预览失败信号（新增 `localArticlePreviewFailed` / `trainerPreviewFailed`，适配器+桥接+`HubBridgeSync`+`TextLoadHubPage`）、桥接无适配器失败信号（本地/练单器列表、预览、段、删除、重命名、练单器段导航、AI 请求）、AI 失败空文案兜底
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-629–633（失败有信号、空文案兜底、无适配器回失败同款）

## 背景

ADR-629–633 把“失败必须有信号、且信号要到对的地方”推广到薄弱字、字体/字提示、键盘设备、更新检查、晴发文后，本轮复扫载文中心本地/练单器/AI 三源，三处同款塌陷：

1. **删除/重命名失败冒充成功**：仓储 `delete_article` / `rename_article` 在文章不存在、目标名已存在时返回 `False`（不抛错），适配器却忽略返回值恒发 `(True, "文章已删除"/"重命名成功")`——界面报成功并刷新列表，文章还在、标题没变，用户无从知道没删掉/没改名。
2. **预览失败冒充空内容且毒化缓存**：本地/练单器预览任务内 `except: return ""`，读盘/词库损坏与真空文章/空词库同形，预览区一片空白无错误；空串还写进预览缓存，之后每次点开都命中缓存的假空、永不重试。
3. **无适配器静默返回**：容器在本地/练单器/AI lane 未就绪时适配器为 None，桥接列表/预览/段/删除/重命名/AI 请求全部静默——列表停留在旧数据或空态冒充空库，AI 点击后跳到打字页什么都不发生（ADR-632/633 同款）。

## 决定

**结果如实上报；失败与空内容分开；无适配器必回失败信号。** 布局承接，不新增提示文字（兜底文案为 R2 错误行动项例外）。

1. **删除/重命名认 bool**（`LocalArticleAdapter`）：返回值决定 success，`False` 发失败信号（文案说明文章不存在/目标名已存在），QML 既有失败分支写 `errorMessage`、不刷新列表冒充成功。
2. **预览失败单独信号**（新增 `localArticlePreviewFailed` / `trainerPreviewFailed`）：任务不再吞异常，失败经 worker `failed` 路由到新信号（空文案兜底），不写缓存（重试真读）；桥接转发，`HubBridgeSync` 按来源守卫合并为 `previewFailedRequested`，页面清预览内容并写既有 `errorMessage`。真空文章仍走成功空内容，口径不变。
3. **无适配器回失败信号**（`Bridge`）：本地列表/预览/段/删除/重命名、练单器列表/预览/段/段导航（当前/下一/上一/乱序）、AI 请求各回既有或新增失败信号；练单器段在飞时重复请求仍静默忽略（已有回包在路上）。
4. **AI 失败空文案兜底**（`_on_ai_text_failed`）：空 message 兜底，防失败与无事同形。

R4 三遍合并收口：第一遍功能确认即上表三处塌陷复扫；第二遍 UI 即失败信号进既有列表错误态/错误行（无删字、无新组件）；第三遍交互——错误态无可聚焦控件，列表重试按钮与各入口焦点链一字未动，失败后重试即现成入口。

## 测试

新文件 `tests/test_local_trainer_ai_failure_routing.py`（11 则）：删除/重命名 False 报失败、True 仍成功、本地/练单器预览失败发失败信号且不写缓存、真空预览仍成功、桥接无适配器本地五路/练单器七路/AI 回失败信号、AI 空文案兜底、QML 预览失败接线锚点。断言状态不断言文案（R5），兜底只断言非空。既有 pin 同步翻新语义：`test_adr590_src_gaps.py`（删除 False、预览失败三处）、`test_adr593_src_gaps.py`（预览失败两处）、`test_backend.py` 替身补新信号、`test_adr614_mock_bridge_chain.py` 信号计数 pin 158→160。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr634/capture_adr634.py`，新鲜沙箱 HOME，不走网络（置空桥接本地长文适配器后真实打开载文页并刷新本地列表）。before 用改前 HEAD `e30c30a`（独立 worktree）、after 用当前检出，同名 1 组：

- `local-articles-no-adapter-1280.png`：before 列表停留在旧的 5 篇文章、无任何错误（刷新静默无事）；after 列表区红色错误「本地长文不可用」+ 重试按钮，右下错误行同步出现。

删除/重命名/预览失败无法在真机场景注入时序，由单元测试覆盖；截图覆盖无适配器真实信号路径与列表错误态渲染。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **删除/重命名认 bool**，False 发失败不再冒充成功。
2. **预览失败走新增失败信号**，不冒充空内容、不写缓存；真空内容口径不变。
3. **无适配器回失败信号**（本地/练单器/AI），空态只认成功回包；在飞重复请求口径不变。
4. **AI 失败空文案兜底**。
5. **R4 三遍合并收口**，不再另开 ADR。
6. **文档同步**：`docs/reference/bridge-slots.md` 新增两行预览失败信号；ARCHITECTURE.md 未逐信号列本地/练单器失败路由（既有口径），不同步。
7. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_local_trainer_ai_failure_routing.py` + `tests/test_adr590_src_gaps.py` + `tests/test_adr593_src_gaps.py` + `tests/test_adr614_mock_bridge_chain.py` + `tests/test_backend.py`：**150 passed**。
- `ruff check` 全仓通过；`ruff format --check` 通过。
- 全量（`--source=src`，`hidden_files/coverage_adr634_full_run.log`）：**11217 passed / 0 failed / 1 warning**（上轮 11206，+11 为本轮新增）；与空基线比对新增失败 0；src/ 19840 句 100%。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub / texts 本轮未动，工作树干净。
- 本阶段有界面变化（无适配器列表错误态出现），截图对照见上。

## 已知局限

- 字提示（ziti）无适配器时列表/加载/导入仍静默：ADR-630 已收口其失败反馈，无适配器形态留待下一轮复扫。
- 错误文案直接展示异常消息（与 ADR-629–633 同款），不做文案加工；全仓统一治理另立项。
