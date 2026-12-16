# ADR-638: 错误文案统一治理——异常原文不再直显，中文人话保留、其余回退

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`GlobalExceptionHandler` 口径重写（isinstance 映射 + 脱敏 + 英文回退）、四处绕过路径改走 handler（字体三路、本地上传两路、桥接联邦载文、字符统计 59 处）、字符串型 error_message 两处净化（AI 成功回包失败、剪贴板载文）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-631–637 已知局限反复点名「错误文案直接展示异常消息，全仓统一治理另立项」，本轮即该立项

## 背景

ADR-629–637 把失败信号逐路接进错误行，但错误行里显示的文案仍是异常原文。复扫三处根源：

1. **handler 精确类型匹配**：`_EXCEPTION_MESSAGE_MAP.get(type(exc))` 只认六个精确类型，子类全部落到 `return str(exc)`——`FileNotFoundError` 直显 `[Errno 2] No such file or directory: '/home/...'`，`NetworkError` 基类与自定义子类直显原文（可含带 token 的 URL）。
2. **绕过 handler 的直发路径**：字体适配器三路 `emit(str(e))`、本地上传两路与桥接联邦载文 `f"…: {e}"`、字符统计适配器 59 处 `f"…：{exc}"`——后者把领域层英文校验文案（`snapshot entries must be a list`、`entry 3 has invalid ch: ...`）与 `OSError`/`JSONDecodeError` 原文整段推到界面。
3. **字符串型 error_message**：AI 成功回包失败与剪贴板载文直接发 `result.error_message`，无净化。

英文原文对用户没有行动价值（行话先拆开讲明白，评估标准），还可能带出绝对路径、URL 查询串里的 token、服务端响应体。中文文案则多为已写好的用户向提示（如「请先在设置页登录晴发文」，且晴发文认证失效判定靠文案标记，ADR-633），必须保留。

## 决定

**失败文案只有一个出口：已知类型映射人话，中文保留脱敏，英文/空回退通用文案。**

1. **handler 口径**（`application/exception_handler.py`）：映射改有序 isinstance 表（子类先于父类）——网络五类 + `NetworkError` 基类、文件四类（不存在/无权限/是文件夹/路径不正确）、内容损坏（JSON/Unicode 解码）、超时、连接失败、数据不完整（KeyError 不再直显键名）、OSError 兜底（文案不变）。未知异常走 `sanitize_message`：含中文才保留，并脱敏——URL 只留 scheme://host、密钥赋值与 Bearer 打码、32+ 长 token 打码、`[Errno n]` 剔除、家目录折叠为 `~/`、空白折叠、160 字截断；纯英文或空回退「操作未完成，请稍后重试」（调用方前缀已说明失败的是什么，如「快照校验失败：」）。
2. **绕过路径全部改走 handler**：字体三路、本地上传两路、桥接联邦载文、字符统计 59 处（机械替换，逐处断言匹配数）；AI/剪贴板字符串型 error_message 过 `sanitize_message`。presentation 层非日志行不得再出现 `{e}`/`{exc}`/`emit(str(e))`，由目标测试锚点锁死；日志保留原文供诊断，不在口径内。
3. **不改信号与布局**：错误行、空态门控、焦点链一字未动（R4 三遍合并：第一遍即上表复扫，第二遍文案本身变人话，第三遍重试入口都是现成控件）。晴发文认证标记文案为中文、原样保留，认证失效判定不受影响（目标测试锁定）。

## 测试

新文件 `tests/test_error_message_governance.py`（6 则）：子类映射不带路径/密钥/errno、英文与空回退而中文保留、脱敏五类（URL/密钥/Bearer/家目录/截断）与空白折叠、晴发文认证标记存活、字体适配器三路改走 handler、presentation 层无直发原文锚点。既有 pin 同步 10 处：`test_adr612` 两则（英文回退、NetworkError 基类映射）、`test_adr553` 一则（上传失败不再带缺失路径）、全量抓出的 `…失败：boom` 七则（adr546/590×2/593/608、local_article、trainer）。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr638/capture_adr638.py`，新鲜沙箱 HOME，不走网络（打开设置页后把字体网关换成抛英文原始异常的替身并触发加载）。before 用改前 HEAD `b89c45e`（独立 worktree）、after 用当前检出，同名 1 组：

- `settings-font-load-english-error-1280.png`：before 外观卡错误行直显 `scan failed: [Errno 13] Permission denied: '/home/alice/.local/share/fonts' token=abc123`；after 只剩红色错误行「操作未完成，请稍后重试」。

目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **错误文案统一治理落地**，ADR-631–637 的已知局限至此收口。
2. **中文保留、英文回退**为长期口径：新写用户向失败文案请写中文，内部校验文案可继续英文（界面自动回退，日志保留原文）。
3. **文档同步**：ARCHITECTURE.md 未逐信号列失败文案口径（既有口径），不同步。
4. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_error_message_governance.py` + `tests/test_adr612_src_gaps.py` + `tests/test_adr553_src_gaps.py` + `tests/test_settings_font_ziti_load_failures.py` + `tests/test_remaining_no_adapter_writes.py` + `tests/test_registry_no_adapter.py`：**62 passed**；`ruff check`/`ruff format`（改动文件）通过。
- 全量（`--source=src`，`hidden_files/coverage_adr638_full_run.log`）：**11238 passed / 7 failed**——7 则均为旧 pin 断言英文原文直显（`…失败：boom`），已同步新口径并单跑全过；有效全量 **11245 passed / 0 failed**（上轮 11239，+6 为本轮新增）；与空基线比对新增失败 0。handler 定向覆盖 46 句 100%（非法 URL 两弧由目标测试补齐）；全量覆盖其余文件与上轮一致。
- hub / texts 本轮未动。
- 本阶段有界面变化（失败错误行文案），截图对照见上。

## 已知局限

- 含中文但夹带英文细节的文案只做脱敏不做翻译（如「脚本语法错误: ...」的 SyntaxError 尾巴经家目录折叠与截断后仍可能露出英文片段）；逐条改写领域文案不在本轮口径内。
- 服务端返回的中文 msg（晴发文/AI）原样保留（脱敏后）——服务端文案质量不在客户端治理范围。
- `SecureStorage.unavailable_reason` 含异常原文，但只供诊断/日志、不进界面，不在口径内。
