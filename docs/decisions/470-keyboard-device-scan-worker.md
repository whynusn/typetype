# ADR-470: 键盘设备扫描走 worker（收口 ADR-451 I14a 已知局限：刷新同步 evdev 扫描冻结界面）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`src/backend/presentation/bridge.py`（`refreshInputDevices` 走 worker + 返回 bool + 新增 `keyboardDevicesRefreshFailed` 信号；`listAvailableInputDevices` 只读缓存）；`src/qml/settings/KeyboardDevicesSection.qml`（刷新按钮按 bool 派发、标志改由回包信号清；首次填表派发异步首扫）；`tests/test_adr470_keyboard_refresh_worker.py`（新后端测试）；`tests/test_qml_no_labels_pass3_remaining.py`（I14 静态契约改写）

## 背景

ADR-451（R4 第三遍，I14a）给键盘设备「刷新」加了进行中反馈（按钮禁用 + 行内 20px 转圈），但调用本身仍是 GUI 线程同步 evdev 扫描：`bridge.refreshInputDevices()` 在调用内逐个打开 `/dev/input/event*` 读名字与能力，再发 `keyboardDevicesChanged`；QML 侧用 `Qt.callLater` 递延一帧让禁用态先画出来、调用返回即清标志。慢扫描（设备多、慢盘、udev 迟到）期间界面冻结，转圈只闪一帧，用户看不到“进行中”，也点不动别的。ADR-451 原文：“同步扫描期间界面仍会冻结（与今天一致，无回归）——把扫描挪进 worker 是后端改动，记入遗留。”本轮收口该遗留，与 ADR-459（I15a 字符统计走 worker）同款形状。

两个前置事实：

- 扫描本身是纯读：`GlobalKeyListener.get_all_devices()` 只遍历 `list_devices()`、逐个 `InputDevice(path)` 读名字/能力/分类、随即 `close()`，不碰监听器自身的运行态（`devices` / `notifiers` 在监听线程维护）；唯一共享可变状态是 `_resolve_stable_path` 的类级 `_resolve_cache` dict（get 后 set，GIL 下单步原子、最坏重复算出同一值，无撕裂）。`log_debug` 走标准 logging，线程安全。
- Bridge 已有现成 worker 助手 `_submit_to_thread_pool(fn, on_result, on_error)`（`BaseWorker` + `start_worker` 全局保活，见 AGENTS.md 已知陷阱“QThreadPool 提交后必须持有 worker 引用”），`loadOttCurrentSessionSegment` 等调用点同款用法；`succeeded` / `failed` 跨线程排队到主线程，回调里写缓存、发信号都在主线程。

## 决定

### 1. `refreshInputDevices` 走 worker，返回 bool（ADR-459 对话框槽同款）

- `@Slot(result=bool)`：无 key listener 返回 `False`（不派发、无信号可等）；已派发或已有在飞扫描返回 `True`（完成信号随后到达，QML 据此保持进行中标志）。
- 在飞守卫 `self._refreshing_devices`（Bridge `__init__` 置 `False`）：第二发同名调用直接返回 `True`、不重扫、不排队（QML 侧按钮禁用是第一道守卫，本标志是第二道；扫描是只读枚举，并发重扫不会踩状态，但没必要）。
- 扫描函数直接传 `listener.get_all_devices`（不包 lambda，避免闭包误绑）；成功回调 `_on_input_devices_refreshed`（主线程）：清守卫、写 `self._cached_devices`、发 `keyboardDevicesChanged`；失败回调 `_on_input_devices_refresh_failed`（主线程）：清守卫、发新信号 `keyboardDevicesRefreshFailed(str)`（`BaseWorker` 的 `failed` 通道自带 `error_prefix="操作失败"` 前缀，文案原样透传）。
- QML 侧的 `_refreshingDevices` 标志改由回包信号清（见 §3），不再由“调用返回”清——调用返回时扫描还没跑完。

### 2. `listAvailableInputDevices` 只读缓存，不再同步首扫

- 缓存未建时返回 `[]`，不再执行首次同步扫描——此前 docstring 已写“不触发设备扫描”，实现却在缓存为空时悄悄首扫，名实不符；本轮让 docstring 成真，GUI 线程至此不再有同步 evdev 扫描。
- 首扫改由 QML 首次填表时派发（见 §3）：`refreshInputDevices()` 完成后发 `keyboardDevicesChanged`，回包处理填表。

### 3. QML：刷新按钮按 bool 派发，标志由两路回包信号清；首次填表派发异步首扫

- 刷新按钮 `onClicked`：不再包 `Qt.callLater`（调用即返回，禁用态自然先画出来）；`var dispatched = appBridge ? appBridge.refreshInputDevices() : false`，未派发才立即清标志。
- 文末 `Connections`：`onKeyboardDevicesChanged` 里 `_deviceListLoaded = true` + 清 `_refreshingDevices` + 重调 `_refreshDeviceList()`；新增 `onKeyboardDevicesRefreshFailed(message)` 清标志（失败文案暂不展示，列表保持上一次缓存）。`message` 形参按 ADR-466 门禁声明（Ziti `onZitiSchemesLoadFailed(message)` 同款）。
- `_refreshDeviceList()`：新增 `_deviceListLoaded` 标志；未加载时派发异步刷新并返回，等回包再填表；已加载时读缓存填表（与今天一致）。无 listener 时派发返回 `False`，列表保持空态，与今天一致。
- 角落：刷新在飞时用户改勾选也会发 `keyboardDevicesChanged`（`setKeyboardDevices` / `resetKeyboardAutoDetect` 既有行为），标志会提前清、按钮恢复可点；再点时在飞守卫返回 `True`、标志重新置位，自愈，不另接线。

## 验证

- 目标测试：新 `tests/test_adr470_keyboard_refresh_worker.py` 5 则全过（真实 `QThreadPool.globalInstance()` + 事件阻塞 + 信号泵：调用返回时 worker 仍被挡住、信号未发、缓存未更新，worker 线程号 ≠ 主线程；在飞第二发返回 True 且扫描次数仍 1、完成后只发一次信号；无 listener 返回 False 且无信号；扫描抛错发 `keyboardDevicesRefreshFailed`（带“操作失败”前缀）、不发 changed、守卫清零后可再扫成功；缓存未建时 `listAvailableInputDevices()` 返回 [] 且扫描次数为 0、刷新完成后读缓存带标记且不再扫描）；改写 `tests/test_qml_no_labels_pass3_remaining.py` 的 I14 静态契约 2 则全过（新契约：无 `Qt.callLater(function() {`、bool 派发 + 未派发清标志、两路回包信号清标志且清标志总数为 3、首次填表 `_deviceListLoaded` 接线）。
- 场景：未改场景文件；设置页场景不覆盖键盘设备对话框（ui_probe 全套已跑，见下）。
- 截图：`hidden_files/screenshots/adr470/` before/after 各 3 张（capture_adr470.py；before 用改前 HEAD `3c16690` worktree 跑同一脚本，截图后已删 worktree；扫描由脚本在进程内拖慢 1.5s，假 listener 返回两台假设备）。目视复核通过：点「刷新」后 400ms，改前 `_refreshingDevices = False`（同步调用在 GUI 线程跑完才清标志，抓拍时已回静止态、转圈无）、改后 `_refreshingDevices = True`（转圈在转、按钮失能）；完成后两版均为 False、假设备仍在表；静止态布局前后一致（对话框背景透明为已知离屏渲染 artifact，两版同款）。
- ruff：改动的 3 个 Python 文件 `ruff check` 与 `ruff format --check` 均通过（新测试曾 1 处未用导入，已删）。
- ui_probe 全套：23 passed（`tests/ui_probe/`）。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与基线数一致）。
- 全量测试：6543 passed / 0 failed（clean env，359.52s；上轮 6536 passed / 1 failed，+7：本轮新增 6 则测试 + 上轮唯一失败的既有间歇抖动节点 `test_every_scenario_passes` 本轮通过，总数 6543）。`compare_full_run.py` 比对基线（为空）：新增失败 0。

## 已知局限与遗留

- 扫描失败时 QML 只清标志、不展示失败文案（对话框无错误行；失败是近乎不可达路径——`get_all_devices` 内逐设备异常已各自捕获，只有 `list_devices()` 本身抛错才走失败通道）。若后续要展示，失败信号已带文案，接一个错误行即可。
- `_resolve_cache` 的类级 dict 在 worker 扫描与 GUI 线程 `get_selected_device_paths` 之间无锁共享：get-then-set 在 GIL 下单步原子、最坏重复计算同一值，无撕裂；若后续有人在该路径上加写操作，需先加锁。
- I14a 至此收口：R4 第三遍审计 I1–I20 全部收口，且 ADR-452/453/455/456/457/458/459/461 的子遗留已清零；新主线“布局自己会说话”在客户端的落地范围已覆盖开源文库四页 + 两下钻弹窗 + 设置页 / 打字页 + 导入文本页 / 薄弱字页 + 载文中心。**下一轮方向待用户定。**
- 遗留：新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；方向提问 09:00 已发，用户截至本轮未回复，未重问。
