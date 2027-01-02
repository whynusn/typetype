# ADR-471: 键盘设备刷新失败展示文案 + `_resolve_cache` 加锁（收口 ADR-470 已知局限两项）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`src/backend/integration/global_key_listener.py`（`_resolve_cache` 加 `_resolve_cache_lock`，`_resolve_stable_path` 整段解析持锁）；`src/qml/settings/KeyboardDevicesSection.qml`（失败文案进错误行 `_refreshErrorMessage` + `refreshErrorText`，成功 / 新一轮刷新时清掉）；`tests/test_adr471_keyboard_refresh_failure.py`（新后端锁测试）；`tests/test_qml_no_labels_pass3_remaining.py`（I14 静态契约新增失败行断言）

## 背景

ADR-470 把键盘设备扫描挪进 worker 后，留下两项已知局限（原文）：

1. 扫描失败时 QML 只清标志、不展示失败文案（对话框无错误行；失败是近乎不可达路径——`get_all_devices` 内逐设备异常已各自捕获，只有 `list_devices()` 本身抛错才走失败通道）。“若后续要展示，失败信号已带文案，接一个错误行即可。”
2. `_resolve_cache` 的类级 dict 在 worker 扫描与 GUI 线程 `get_selected_device_paths` 之间无锁共享：get-then-set 在 GIL 下单步原子、最坏重复计算同一值，无撕裂；“若后续有人在该路径上加写操作，需先加锁。”

本轮把两项一并收口：失败文案是用户可见的反馈缺口（R2 例外：错误行动项，文案本身就是反馈，不可删）；缓存锁是 ADR-470 线程安全论证里明确留待后续的收尾。两者同属“键盘设备刷新”同一区域、同一轮收口，合一个 ADR。

两个前置事实：

- 失败信号已带文案：`bridge._on_input_devices_refresh_failed` 发 `keyboardDevicesRefreshFailed(str)`，文案由 `BaseWorker` 的 `failed` 通道生成（`error_prefix="操作失败"` + `GlobalExceptionHandler.handle(e)` 的人话映射），QML 侧只需接一个错误行，不用改后端信号。
- `_resolve_stable_path` 是 `@staticmethod`：worker 线程（扫描时逐设备解析活动设备路径）与 GUI 线程（`get_selected_device_paths` 读 QSettings 后解析、`set_selected_device_paths` 写回前解析）都会调它；唯一共享可变状态就是类级 `_resolve_cache` dict。

## 决定

### 1. 失败文案进错误行（QML，无后端改动）

- 对话框新增 `property string _refreshErrorMessage: ""`；按钮行与设备列表之间新增错误行 `Text`（`objectName: "keyboardRefreshErrorText"`，供探针定位）：
  - `visible: keyboardManagerDialog._refreshErrorMessage.length > 0`——无错误时整行收起，不占位；
  - `typography: Typography.Caption` + `color: Theme.currentTheme.colors.systemCriticalColor` + `wrapMode: Text.Wrap`——InstantSourcePanel / UpdateSection 的错误行同款，不新造样式。
- 接线三处（`Connections` 两路 + 刷新按钮）：
  - `onKeyboardDevicesRefreshFailed(message)`：清 `_refreshingDevices` + `_refreshErrorMessage = message`——列表保持上一次缓存（ADR-470 既定行为），错误行说明“为什么没更新”。
  - `onKeyboardDevicesChanged()`：成功时 `_refreshErrorMessage = ""`——成功清掉失败文案。
  - 刷新按钮 `onClicked`：新一轮刷新先 `_refreshErrorMessage = ""`——进行中态不留过期文案（截图 `retry-busy` 证明：点后 400ms 转圈在转、文案已清；回包失败后文案再次出现）。
- 对话框重开不主动清：文案反映上一次刷新结果，列表同时保持上一次缓存，两者一致；重开后看到旧文案 + 旧列表，比“文案清了、列表却是旧的”更诚实。首次填表失败时也一样——对话框打开即见错误行（截图 `failed` 即此态）。

### 2. `_resolve_cache` 加锁（后端，解析逻辑一字不动）

- 类级新增 `_resolve_cache_lock = threading.Lock()`，`_resolve_stable_path` 整段解析（读缓存 → by-id 命中 → `os.listdir` 匹配 → 写缓存）包进同一个 `with`：get-then-set 原子化，不再有“两线程同时算出同一值重复写”的竞态；锁只护缓存与解析本身，不护调用方的 QSettings（`get_selected_device_paths` 的读写仍在各自线程的 QSettings 上，与今天一致）。
- 不把锁拆成“读锁 + 写锁”（双重检查）：解析本身含一次 `os.listdir`（`/dev/input/by-id` 是小目录，单次解析亚毫秒级），整段持锁的串行代价可忽略；单锁整段是最容易推理、最难写错的形状。`QSettings` 只在 GUI 线程路径调用，不进 worker，与 ADR-470 的线程安全论证一致。

## 验证

- 目标测试：新 `tests/test_adr471_keyboard_refresh_failure.py` 4 则全过（锁为 `threading.Lock` 类型；主线程持锁时另一线程的解析不返回、放锁后返回；8 线程 × 64 次同路径解析结果唯一、缓存一条；8 线程 × 4 路径各回各的 by-id 目标、不串缓存——by-id 目录由 `unittest.mock.patch` 伪造）；`tests/test_qml_no_labels_pass3_remaining.py` I14 新增 `test_keyboard_refresh_failure_shows_error_row` 1 则全过（属性 + 错误行对象名 + 可见条件 + 临界色 + 换行 + 失败置文案 / 成功与新一轮各一处清文案 + 错误行在按钮行之后、设备列表之前）；`tests/test_adr470_keyboard_refresh_worker.py` 5 则不动全过。目标测试共 23 passed。
- 场景：未改场景文件；设置页场景不覆盖键盘设备对话框（ui_probe 全套已跑，见下）。
- 截图：`hidden_files/screenshots/adr471/` before/after 各 3 张（capture_adr471.py；before 用改前 HEAD `467d306` worktree 跑同一脚本，截图后已删 worktree；失败扫描由脚本在进程内给桥接换假 listener——睡 1.5s 后抛 `OSError("cannot open /dev/input/event0")`，不改仓库代码；立即抛错时 400ms 内回包已落定，抓不到重试进行中态，睡 1.5s 是为了让该瞬间可抓拍，ADR-470 同款）。目视复核通过：失败态改前无任何反馈（只剩「未发现输入设备」空态）、改后按钮行下方出现红色错误行「操作失败：文件读取失败，请检查文件是否存在」；重试 400ms 时改前改后转圈都在转，改后错误行已清、回包失败后文案再次出现；静止态布局前后一致（对话框背景透明为已知离屏渲染 artifact，两版同款）。属性读数：打开后 `_refreshErrorMessage` 改前 None（无此属性）、改后为失败文案；重刷 400ms 后 `_refreshingDevices = True`、`_refreshErrorMessage = ""`；重刷回包后 `_refreshingDevices = False`、文案再次出现。
- ruff：改动的 3 个 Python 文件 `ruff check` 与 `ruff format --check` 均通过（新测试曾 1 处 `isinstance(threading.Lock)` 类型错误——`threading.Lock` 是工厂函数不是类型，已改“与新建锁同类型”断言）。
- ui_probe 全套：23 passed（`tests/ui_probe/`）。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与基线数一致）。
- 全量测试：6548 passed / 0 failed（clean env，362.38s；上轮 6543/0，+5 恰为本轮新增测试）。`compare_full_run.py` 比对基线（为空）：新增失败 0。

## 已知局限与遗留

- 扫描失败时错误行只展示文案，不给“重试”按钮——重试就是再点一次「刷新」，按钮就在错误行上方一行，不另设入口；失败是近乎不可达路径（`list_devices()` 本身抛错才走失败通道），不值得为它加按钮。
- `_resolve_cache` 是进程级常驻缓存：路径解析结果一旦写入不再失效——by-id 符号链接本身稳定（udev 在设备插拔时改的是 eventN 编号，by-id 名不变），且解析失败时（by-id 目录缺失）不写缓存，下次仍会重算；与今天一致，不引入 TTL。
- ADR-470 的两项已知局限至此全部收口；R4 第三遍审计 I1–I20 全部收口的状态不变；新主线“布局自己会说话”在客户端的落地范围不变。**下一轮方向仍待用户定**（方向提问 09:00 已发，用户截至本轮未回复，未重问）。
- 遗留：新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥。
