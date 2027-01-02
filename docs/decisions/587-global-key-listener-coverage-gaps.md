# ADR-587: global_key_listener.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`global_key_listener.py` 剩余单点盲区目标测试收口（`tests/test_adr587_src_gaps.py` 新增 60 则）；生产代码零改动；QML 一字未动
> 前置：ADR-586（其“下轮候选”点名 global_key_listener.py 151 行缺失最多、需先区分可测与平台残留）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-586 轮）显示 `src/backend/integration/global_key_listener.py` 42%（260 句 / 151 缺失 / 8 未走完弧），为全仓缺失最多的模块。既有 `tests/test_global_key_listener.py` 只覆盖键盘识别谓词、`_classify_device` 部分分支、`_handle_events` 的主路与 `_resolve_stable_path` 的三条解析路，且全部用 `__new__` 绕过 `__init__`——`__init__` 本身（37–52 行，含缺 evdev 报错）从未执行过。
- 分类结论（本轮实测）：**151 行全部可测，无平台残留**。evdev 导入在 `__init__` 内，可用 `sys.modules` 注入假模块；QSocketNotifier 的 fd 监听是 Qt 层行为，假 notifier 只锁注册 / 注销逻辑；`/dev/input/by-id` 解析是 `os.*` 包装，monkeypatch 可驱；QSettings 可用内存版假实现替代。
- 本轮缺口逐项（ADR-586 轮全量报告），按函数分组：
- `__init__`：37–52（整个构造：假 evdev 接线、缺 evdev 时 `log_error` + `raise`、三空状态初始化）。
- `_classify_device`：114（有 REL + 键码 + ABS → `ambiguous`）、118（ABS 且无键码 → `touchpad/gamepad`）、121（ABS + 键码 → `keyboard`）、124（仅 EV_KEY 高键码 → `unknown`）。
- `get_all_devices`：132–149（整个函数：逐设备打开/分类/by-id 解析/字典组装/关闭/打不开记 debug）。
- `_find_all_keyboards`：162–174（整个函数：严格命中直返、严格空回退宽松、两空返 `[]`）。
- `_scan_with`：178–189（整个函数：谓词真收集、谓词假关闭、打开抛错记 debug 跳过）。
- `get_selected_device_paths`：199–215（整个函数：读数组、空 path 跳过、eventN→by-id 迁移写回）。
- `_resolve_stable_path`：247–250（`listdir` 抛 OSError 时兜底原路径并缓存）。
- `set_selected_device_paths`：256–262（整个函数：写数组时逐条解析 by-id）；`clear_selected_device_paths`：266–269；`has_selected_devices`：273；`get_active_device_paths`：277（跳过无 path/空 path 设备）。
- `_open_selected_devices`：291–308（整个函数：成功收集、ENOENT/EACCES 降级警告 + 可操作提示、其余记错）。
- `start`：317–346（整个函数：手动选择打开、失败回退自动发现、无设备时打诊断列表后 `RuntimeError`、逐设备注册 notifier）；`make_handler`：349。
- `stop`：353–366（整个函数：notifier 禁用/删除、设备关闭、三列表清空）；`restart_with_selection`：370–372；`restart_auto_detect`：376–378。
- `_handle_events`：388（非 EV_KEY 跳过）、394（value != 1 跳过）、400–406（BlockingIOError 吞掉、OSError 记错 + 摘设备）。
- `_remove_device`：410–419（整个函数：对齐摘 notifier、关设备、清修饰键）；`_update_shortcut_modifier_state`：441–444（value == 0 丢弃、空集摘条目）。
- 首轮后补（5 处未走完弧 / 1 行）：206->203（QSettings 存空 path 跳过）、242->249（by-id 目录为空、循环零次走兜底）、332（无键盘时诊断循环逐条打印）、412->416（设备在列但对应下标无 notifier）、441->exit（value 既非按/连发亦非释放）。

## 决定

1. **新测试 `tests/test_adr587_src_gaps.py` +60 则**，分 19 组：
- A `__init__` ×2：假 evdev 接线（三属性 + 三空状态）、`sys.modules["evdev"] = None` 时 `ImportError`。
- B `_classify_device` ×4：`ambiguous` / 带触摸条键盘 / `touchpad/gamepad` / `unknown`。
- C `get_all_devices` ×3：好设备 + 打不开的设备（只返好的、好设备已关闭、记 debug）、鼠标 `is_keyboard` False、非 ASCII 名往返。
- D `_find_all_keyboards` ×3：严格命中、严格空回退宽松命中、两空返 `[]`。
- E `_scan_with` ×2：谓词假时关闭设备、打开抛错时记 debug 跳过。
- F `get_selected_device_paths` ×3：空库返 `[]`、无迁移时库原样、迁移时写回 by-id。
- G `_resolve_stable_path` ×2：缓存命中后文件系统“消失”仍返缓存值、OSError 兜底原路径并缓存。
- H 选择持久化 ×5：set/get 往返、保存时解析 by-id、clear 后为空、has 真/假、get_active 跳过无 path 与空 path 设备。
- I `_open_selected_devices` ×5：成功、ENOENT 警告“设备路径不存在”、EACCES 警告“权限不足”、其他 errno 记错、无 errno 异常记错。
- J `start` ×4：手动选择成功（notifier 注册 + handler 触发按键发出）、无设备 `RuntimeError`、手动打开失败回退自动发现、无选择自动发现。
- K `make_handler` ×1：返回闭包调 `_handle_events`。
- L `stop` ×2：禁用/删除/关闭/清空全套、容忍 None 条目。
- M 重启 ×2：`restart_with_selection` 与 `restart_auto_detect` 的调用顺序（stop → 写选择/清除 → start）。
- N `_handle_events` ×5：非 EV_KEY 跳过、连发 value=2 更新修饰键但不发出、释放后字母恢复发出、BlockingIOError 吞掉、OSError 记错并摘设备。
- O `_remove_device` ×2：对齐摘 notifier + 关设备 + 清修饰键、不在列表时只清修饰键。
- P `_device_id` ×2：有 fd 用 fd、无 fd 用 `id()`。
- Q `_update_shortcut_modifier_state` ×4：非修饰键无操作、连发计入按下、释放丢弃其一保留其余、释放最后一个摘条目。
- R `_should_ignore_shortcut_key` ×4：修饰键本身放行、退格放行、按住修饰键时字母拦截、无修饰键时字母放行。
- 补漏 ×5：空 path 跳过、空 by-id 目录兜底、无键盘时诊断循环打印、设备无对齐 notifier 时只关设备、无效 value 时状态不动。
2. **测试夹具**：假 evdev 模块（`ModuleType("evdev")` + 假 `InputDevice`/`ecodes`/`list_devices`，`sys.modules` 注入；`__new__` 按表返回设备或抛错）；内存版 `_FakeSettings`（同 key 多次构造共享 store，`beginWriteArray` 清空语义与真 QSettings 一致——已用真 QSettings 实测验证）；假 `_FakeNotifier`（记录 fd/使能/删除/activated 挂接）；`_FakeDevice`（caps/events/fd/read_error/closed 可控）；过期/迁移用 `monkeypatch.setattr` 控制 `_resolve_stable_path` 与 `os.*`。
3. **覆盖率**：`global_key_listener.py` 42%→100%（260 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 60 passed（0.45s；首版 55 则 2 失败后修正测试侧期望——修饰键本身照常发出、快捷修饰键只有 Ctrl/Meta（Shift/Alt 不算），见下“已知局限”）。
- ruff check 与 format --check 全过。
- 变异探针 `hidden_files/probe_adr587_src_gaps.py`：25 个，抓获 24，预期无操作 1，问题 0（日志 `hidden_files/probe_adr587_src_gaps.log`）。
- 全量（覆盖跑，634.86s）：10074 passed / 0 failed / 1 warning（上轮 10014，+60 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：global_key_listener.py 42%→100%（151→0 缺失、8→0 未走完弧）；src/ 整体 95%→96%（916→765 缺失、200→192 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-586 轮相同）。

## 已知局限

- 各测试只锁 `GlobalKeyListener` 本身的设备识别、扫描、选择持久化、启停与事件处理逻辑，不覆盖真实 evdev 设备、真实 fd 上的 `QSocketNotifier` 触发、真实 QSettings 落盘格式；`_resolve_stable_path` 的真实 by-id 解析由既有 `TestResolveStablePath` 覆盖，本文件只补缓存命中与 OSError 兜底两弧。
- P13 变异（`clear_selected_device_paths` 的 `settings.remove("")` 丢掉）为预期无操作：实测真 QSettings 的 `beginWriteArray` 本身就会清空数组（空 begin/end 后读回 `[]`，重写 1/2 后旧第 2 条消失），`remove("")` 只是 belt-and-braces，不改变可观测行为；假 Settings 的 `beginWriteArray` 清空语义与真 QSettings 一致。
- `_update_shortcut_modifier_state` 的 `setdefault` 在 value 无效时也会建一个空集合条目（`{fd: set()}` 残留，无害——`_should_ignore_shortcut_key` 只读 `.get()`，空集判假）；测试只断言该设备名下无按下的修饰键，不锁死条目是否存在。
- 快捷修饰键只有 Ctrl/Meta（`KeyCodes.SHORTCUT_MODIFIER_KEYS`），Shift/Alt 不算：按住 Shift 时字母照常发出（既有测试已锁），按住 Alt 时字母同样不被拦截——本轮测试用 Meta 作第二修饰键。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（本轮：ott_federation_provider.py 84、ott_repo_manifest.py 62、local_article_adapter.py 61、hub_client.py 60、ott_script_client.py 60）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`global_key_listener.py` 的 151 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 探针 P13 的“预期无操作”不是测试漏网：变异前后可观测行为一致（同一清空结果），删除该调用不会改变任何调用方的行为，故记为预期无操作而非缺口；结论有真 QSettings 实测支撑，不是仅凭假实现推断。
- 首版 2 个失败均系测试侧期望写错（修饰键本身会发出；Shift 不在快捷修饰键集合内），生产代码行为与既有测试一致，未改生产代码。
