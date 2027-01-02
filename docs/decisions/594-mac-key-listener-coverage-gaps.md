# ADR-594: mac_key_listener.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`mac_key_listener.py` 剩余单点盲区目标测试收口（`tests/test_adr594_src_gaps.py` 新增 29 则）；生产代码零改动；QML 一字未动
> 前置：ADR-593（其“下轮候选”点名 mac_key_listener.py 47 行缺失最多、平台相关、需先分类可测与平台残留）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-593 轮）显示 `src/backend/integration/mac_key_listener.py` 45%（93 句 / 47 缺失 / 2 未走完弧），为全仓 src/ 缺失最多。既有测试（`tests/test_mac_key_listener.py`，7 则）只覆盖了退格键码判定、`_has_shortcut_modifier` 的 Command/Shift 两路与 `_handle_event` 的按键发射/不发射；`start/stop/_load_quartz/_run_event_loop/_handle_event` 的剩余分支与 7 个 protocol stub 从未被驱动。
- 分类结论（本轮实测）：**47 句全部可测，无平台残留**。`start()` 的 Quartz 加载经 `_load_quartz` 注入 FakeQuartz，`import Quartz` 经 `sys.modules` 注入/阻断；`start()` 起的真实线程在 fake 的 `CFRunLoopRun`（no-op）下立即退出，不会挂起；`stop()` 的三路守卫与 `join(timeout=1)` 经替身线程与记录型 fake 锁定；7 个 protocol stub 是纯返回/空操作，直接调用即可。
- 本轮缺口逐项（ADR-593 轮全量报告），按函数分组：
- `start`：44-70（整方法从未被调用：存活线程守卫 44-45、Quartz 加载与 tap 创建 47-56、tap 为空报错 57-60、字段赋值与线程创建启动 62-70）。
- `stop`：74-83（整方法从未被调用：禁用 tap 74-75、停 run loop 76-77、join 线程 78-79、清字段 80-82）。
- protocol stubs：88（`get_all_devices`）、91（`get_selected_device_paths`）、94（`set_selected_device_paths`）、97（`has_selected_devices`）、100（`get_active_device_paths`）、103（`restart_with_selection`）、106（`restart_auto_detect`）。
- `_load_quartz`：110-116（整方法从未被调用：`import Quartz` 成功返回 110/115、ImportError 转 RuntimeError 111-114）。
- `_run_event_loop`：119-132（整方法从未被调用：无 quartz/tap 早退 120-121、建 run loop source 123、取当前 loop 124、加 source 125-129、启用 tap 130、跑 loop 131）。
- `_handle_event`：139（无 quartz 时原样返回事件）、145-147（tap 被禁用时重启用并返回事件）。
- 未走完弧 2 处：`start` 的存活线程守卫两侧、`stop` 的三路 `and` 守卫两侧（以定向覆盖跑实测为准）。

## 决定

1. **新测试 `tests/test_adr594_src_gaps.py` +29 则**，分 6 组：
- A `start()` ×5：存活线程直接返回且不加载 Quartz（A1，`_load_quartz` 替身抛错锁定“未调用”）；tap 创建返回空 → RuntimeError 权限文案且字段未动、创建参数逐项断言（A2）；正常路径字段赋值、线程名 `typetype-macos-key-listener` 与 daemon、join 后线程退出、`_run_loop` 被置、run loop 接线与启用调用逐项断言（A3）；已死线程不阻塞启动（A4，`is_alive()` False 一侧）；`sys.modules["Quartz"] = None` 时启动报缺依赖 RuntimeError 且 `__cause__` 为 ImportError（A5）。
- B `stop()` ×6：全新监听器停表无操作（B1）；全量状态下禁用 tap（False）、停 run loop、`join(timeout=1)`、清三字段、保留 `_quartz`（B2）；无 tap 时跳过禁用但仍停 loop（B3）；无 run loop 时跳过停 loop 但仍禁用 tap（B4）；线程已死时不 join（B5）；无 quartz 时只 join 存活线程（B6）。B2–B6 共同走完三路 `and` 守卫的真假两侧。
- C protocol stubs ×7：`get_all_devices` 空列表（C1）、`get_selected_device_paths` 空列表（C2）、`set_selected_device_paths` 空操作且不改变选中路径（C3）、`has_selected_devices` False（C4）、`get_active_device_paths` 空列表（C5）、`restart_with_selection` 空操作且不起线程（C6）、`restart_auto_detect` 空操作且不起线程（C7）。
- D `_run_event_loop()` ×3：无 quartz 早退（D1）；有 quartz 无 tap 早退且无任何 run loop 调用（D2）；全路径接线调用与 `_run_loop` 赋值逐项断言（D3）。
- E `_load_quartz()` ×2：导入被阻断时报缺依赖 RuntimeError（含 pyobjc-framework-Quartz 文案）且 `__cause__` 为 ImportError（E1）；`sys.modules` 注入 fake 模块时原样返回（E2，覆盖成功返回行）。
- F `_handle_event()` 剩余分支 ×6：无 quartz 时原样返回事件对象本身（F1）；tap 被超时禁用时重启用（True）并返回事件（F2）；tap 被用户输入禁用且无 tap 时跳过重启用（F3）；Control + 退格键（51）仍发射归一化键码 `10051` 与设备名 `macOS keyboard`（F4，快捷键 + 退格键例外）；Control + 普通键不发射（F5，Control 掩码一侧）；Command + 前向删除键（117）仍发射 `10117`（F6）。
2. **测试夹具**：记录型 `FakeQuartz`（常量为类属性；`CGEventMaskBit/CGEventTapCreate/CGEventTapEnable/CFMachPortCreateRunLoopSource/CFRunLoopGetCurrent/CFRunLoopAddSource/CFRunLoopRun/CFRunLoopStop` 记调用，`CGEventGetIntegerValueField/CGEventGetFlags` 读 `FakeEvent` 的 `key_code/flags`）；`_load_quartz` 经 `monkeypatch.setattr` 在实例上替换，Quartz 导入经 `monkeypatch.setitem(sys.modules, "Quartz", …)` 注入/阻断；A3/A4 的真实线程在 fake run loop 下立即退出，测试内 `join(timeout=5)` 后断言，杜绝时序抖动。
3. **覆盖率**：`mac_key_listener.py` 45%→100%（93 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 29 passed（0.46s；`test_mac_key_listener.py` 既有 7 则同跑 36 passed）。
- ruff check 与 format --check 全过。
- 变异探针 `hidden_files/probe_adr594_src_gaps.py`：25 个，抓获 25，预期无操作 0，问题 0（日志 `hidden_files/probe_adr594_src_gaps.log`）。探针全程恢复校验：文件哈希与变异前一致，生产代码零改动。
- 全量（覆盖跑，829.37s）：10323 passed / 0 failed / 1 warning（上轮 10294，+29 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：mac_key_listener.py 45%→100%（47→0 缺失、2→0 未走完弧）；src/ 整体 98%（385→338 缺失、112→110 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-593 轮相同；14 警告为既有 skills 缺状态标记等）。

## 已知局限

- `start()` 的真实线程时序只锁“fake run loop 下线程立即退出、join 后 `_run_loop` 已置”；真实 macOS 上 `CFRunLoopRun` 常驻、线程在 `stop()` 的 `join(timeout=1)` 后才退出，该时序不在本文件口径内（Linux CI 上无 Quartz，不可驱动）。
- `stop()` 不清 `_quartz` 是既有行为（B2 锁定保留）；连续 start→stop→start 是否复用旧 quartz 由调用方保证，不在本文件口径内。
- `_load_quartz` 成功返回行（115）以 `sys.modules` 注入的 fake 模块锁定；真实 pyobjc Quartz 模块的导入时序（首次导入耗时、二次导入缓存）不在口径内。
- 各测试只锁 `mac_key_listener.py` 的分支逻辑，不覆盖真实 macOS 的 CGEventTap 权限弹窗、Input Monitoring 授权状态与真实按键投递；`GlobalKeyListener` 的平台分发由 `test_global_key_listener.py` 与 `test_key_listener_factory.py` 覆盖，不在本文件口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-594 轮：file_local_article_repository.py 38 行，见全量报告；候选 file_font_repository.py 32 行、wenlai_provider.py 32 行，均需先分类可测与平台/网络残留）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`mac_key_listener.py` 的 47 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- A1 的“存活线程守卫”以 `_load_quartz` 替身抛 AssertionError 锁定“未调用”：只断言字段未变会漏掉守卫被删后仍静默返回的变异（`_load_quartz` 返回 fake 也能走通）；替身抛错使守卫失效立即炸出，与 ADR-593 P14 同款“内层防线须直接观测”的探针纪律。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 既有 mac 测试）实测 0 缺失，与全量报告一致，无报告外追加行。
