# ADR-644: worker 与键盘监听信号盘点锁死、全仓 Signal 声明面收口

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：worker 三文件 + 两键盘监听实现的信号盘点断言、全仓 Signal 声明文件覆盖断言、`ports.KeyListener` 协议补 `keyPressed` 结构面声明
> 前置：ADR-640/641/642/643 锁死桥接信号/槽/属性、适配器信号与模型面；ADR-643 已知局限明记「worker 与键盘监听信号仍无独立盘点」，本轮收口该局限

## 背景

全仓盘点 worker（`base_worker` / `ai_text_worker` / `update_worker`）与键盘监听（`global_key_listener` / `mac_key_listener`）的全部 Signal（13 个声明）：逐个核发射点与承接 connect。结论是两面无真死信号——每个信号在本文件都有发射点，且在 src 内都有承接（`chunk`/`infoReady` 各 1 处 connect，`checkFinished` 的 worker 承接在 update_adapter、另一处同名 connect 是 Bridge 连适配器信号，人工核实不冒充；`succeeded`/`failed`/`finished` 同名多声明，connect 数远超声明数）。

`keyPressed` 是唯一的形态例外：两实现（Wayland evdev / macOS）各声明一份同签名 `Signal(int, str)`，经工厂二选一，Bridge 一处 connect 多态承接——按 ADR-643 的「connect 数不少于声明数」口径会误报，须按多态口径单独锁死（恰一处 connect + 两实现同签名）。

盘点顺带扫到一处反向假面——不是死面，是缺面：Bridge 承接的 `keyPressed` 不在 `ports.KeyListener` 协议里。协议只声明 start/stop/设备管理九个方法，唯独漏了承接方实际依赖的按键信号；照协议写新实现会漏掉整条按键通路，类型检查也看不见 `bridge.py` 里对协议外成员的访问。类 docstring 还只列了 Wayland 一个实现，与模块 docstring 不一致。

R3 三重收益：UX 不变（无可见行为变化）、DX 提升（协议即完整契约，新实现照协议写不漏通路）、AX 提升（五面盘点 + 全仓覆盖断言锁死，agent 不再误判承接关系，新信号面出现必先登记）。

## 决定

**worker/监听信号盘点断言锁死；协议补齐实际依赖的信号面；全仓 Signal 声明文件必须落在已盘点五面内。**

1. **协议**（`ports/key_listener.py`）：新增 `KeyPressedSignal` 结构协议（只声明承接方用到的 `connect(slot: Callable[[int, str], None])`），`KeyListener` 补 `keyPressed: KeyPressedSignal` 成员。ports 层不引 Qt——实现类的 Qt `Signal(int, str)` 结构上满足该协议。类 docstring 补 macOS 实现，与模块 docstring 对齐。
2. **盘点断言锁死**（新测试 4 则）：worker/监听每个信号必须有发射点且 connect 数不少于同名声明数（`keyPressed` 按多态口径：恰一处 Bridge connect + 两实现同签名）；src 内每个 Signal 声明文件必须落在桥接/适配器/模型/worker/监听五面之一，未登记的新面直接报红；协议声明与 ports 无 Qt 导入锁死。
3. **文档同步**：CHANGELOG Unreleased 追加 Changed 一行；ADR 索引由 `scripts/regen_adr_index.py` 重生。ARCHITECTURE.md 与 reference 未逐成员列此协议，不同步。

不删的边界：本轮无死信号可删——13 个声明全部有发射与承接，删除项为零；收口的是盘点覆盖与协议完整性，不是代码量。

附带修复（全量验证时现形）：`app-load-text-chain` 场景在全量负载下失败——本地文库异步列表未落地，click 一次性查找把「还没到」误报成「节点不存在」（单跑同场景 9 秒全过，确认为时序噪声而非功能回归）。根治同口径：`Driver.find_until`/`locate_until` 泵事件重试到超时，场景 click/type/call/set 定位与 assert 求值默认轮询 5s（步骤 `timeout_ms` 可覆盖，0 = 一次性；成立即返回，负断言口径不变）；第二轮全量又抖出 keyboard-nav 的 assert 步骤，同根同治。自检场景加「轮询点击必然超时」一步锁死等待真实发生，原两步非轮询断言显式 `timeout_ms: 0`。

## 测试

新文件 `tests/test_dead_worker_listener_closure.py`（5 则）：worker/监听信号全盘点无孤儿、`keyPressed` 多态单承接同签名、全仓 Signal 声明文件覆盖、协议声明锁死、交互定位轮询（晚到节点等得到、超时真等过、0 超时一次性）。既有死面四盘点与 scenario/interact 目标测试同跑无回归（140 passed）。

## 截图

本阶段无界面变化（只补协议声明与盘点断言，QML 与运行时行为一字未动），不附截图。

## 验证

- 目标测试（新盘点 + scenario/interact + 适配器模型盘点）：**140 passed**。
- 全量与空基线比对结果见提交信息（新增失败 0 才提交）。
- hub / texts 本轮未动。

## 已知局限

- 盘点断言只查名字引用：同名字符串/注释会误判为有承接，动态拼名抓不到——本轮人工核查 `checkFinished` 同名两处与 `keyPressed` 多态无此情形（与 ADR-640–643 同款局限）。
- `succeeded`/`failed`/`finished` 同名多声明只按总数计 connect，单个声明的承接归属靠人工核查（BaseWorker 子类共用同一 signals 对象，归属本就共享）。
- 桥接+适配器+模型+worker+监听五面至此全部有盘点断言，且全仓覆盖断言保证新面不漏登记——死面盘点链收口。
