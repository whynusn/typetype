# ADR-460: UpdateChecker 自建 httpx.Client 忽略环境代理（trust_env=False）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端 OTA 更新检查（`integration/update_checker.py` 自建 `httpx.Client` 一处 + 回归测试 `tests/test_adr460_update_checker_proxy_env.py`）
> 前置：ADR-014（OTA 更新检查）；ADR-457 遗留（`NO_PROXY` 含方括号 IPv6 条目致 app bootstrap 失败，是否在 UpdateChecker 侧容错留待后续轮次评估）；ADR-459 全量 clean-env 重跑口径。本轮收口该遗留。

## 背景

ADR-457 实测发现：沙箱 / 桌面环境的 `no_proxy` / `NO_PROXY` 含方括号 IPv6 条目（如 `[::1]`、`[fd8b::1]`）时，app 场景 bootstrap 失败，报错 `httpx.InvalidURL: Invalid port: ':1]'`；当时只能把 `no_proxy` / `NO_PROXY` 一并清掉才能跑。ADR-459 全量重跑同样须走 clean-env 口径。

根因定位：

- httpx 0.28.1 的 `Client.__init__` 在 `trust_env=True`（默认值）时构造期即解析环境代理，`no_proxy` 里 `[::1]` 这类条目在 `normalize_port` 处直接抛 `InvalidURL`——不是请求期失败，是**构造期**就炸。
- 生产代码里自建 `httpx.Client` 的位置共 6 处，5 处已传 `trust_env=False`（`config/container.py` ×2、`infrastructure/api_client.py`、`integration/smart_router.py` 探测、`integration/ott_federation_provider.py` 共享 client；`ott_script_runner.py` 的门控 Client 强制 `trust_env=False`），**只有 `UpdateChecker.__init__` 自建 Client 时没传**。
- 容器 `build_adapters` 里 `UpdateChecker(...)` 的 `try` 只捕获 `ImportError`（lane 未就绪的降级），`InvalidURL`（`ValueError` 子类）直接穿出，应用启动即死。更新检查本是非关键能力（`check_for_update` 全部失败静默返回 None），构造失败却能杀死整个启动，这是 severity 倒挂。

影响面不只沙箱：桌面会话也常预置含 `[::1]` 的 `NO_PROXY`（systemd / GNOME 系发行版常见），用户机器上同样会启动即崩。

## 改动清单

### `integration/update_checker.py`（1 处，+5 行）

- 自建 Client 加 `trust_env=False`，并附注释写明原因（httpx 构造期解析 `no_proxy`、方括号 IPv6 即抛 `InvalidURL`、容器只捕 `ImportError`）。其余参数（timeout / follow_redirects / User-Agent）不动；注入 client 的路径不动（`client is not None` 时不自建）。

### 回归测试 `tests/test_adr460_update_checker_proxy_env.py`（3 则）

- `test_self_built_client_ignores_environment_proxy`：monkeypatch `httpx.Client` 为记录构造参数的替身，断言自建时 `trust_env is False`（与 `tests/test_api_client.py::test_api_client_ignores_environment_proxy` 同款写法）。
- `test_construction_survives_poisoned_proxy_env`：`no_proxy` / `NO_PROXY` 置 `[::1]` / `[fd8b:1234::1]`、`HTTP_PROXY` / `HTTPS_PROXY` 置不可达地址后，真实构造 `UpdateChecker()` 并走注入 `fetch_json` 调 `check_for_update()` 返回 None，全程不抛错。改前该测试以 `InvalidURL: Invalid port: ':1]'` 失败（已实测红）。
- `test_injected_client_is_not_rebuilt`：传入 client 时不自建（替身零调用、原对象透传），`trust_env` 断言不误伤注入路径。

### 文档

- AGENTS.md §8 新增陷阱条目（httpx 默认读环境代理 + 畸形 `no_proxy` 炸启动 + 全仓 `trust_env=False` 约定）。
- 本 ADR + ADR 索引 README。ARCHITECTURE.md 不动：第 784 行 UpdateChecker 表格行描述的是能力（GitHub API → version.json 降级链），构造参数不属于架构事实。

## 决定

1. **在 UpdateChecker 侧修，不在容器侧放宽 except**：容器 `except ImportError` 的语义是“lane 未就绪则降级隐藏更新能力”；把它放宽成 `except Exception` 会把构造 bug 也静默吞掉、隐藏错误。真正的错在 UpdateChecker 是唯一未遵守 `trust_env=False` 约定的生产 Client，修一处即与全仓一致。
2. **不做“清洗环境变量再 honoring 代理”的方案**：全仓其余 5 处生产 Client 均已决定不读系统代理（沙箱代理不可靠、更新/订阅走自有镜像与智能路由）；只让 UpdateChecker 一个 honoring 代理会制造不一致，且给更新检查单加一个别的路径没有的失败模式。`trust_env=False` 是既定约定，不是本轮新发明。
3. **测试只覆盖构造期，不发真实请求**：真实请求路径已有 `test_update_checker.py` 的 fetch 注入覆盖；本轮新测试锁死的是构造期不抛错 + 参数约定，`check_for_update` 只走注入的 `fetch_json` 桩。

## 验证

- 目标测试：新文件 3 则 + `test_update_checker.py` + `test_update_adapter.py` 共 44 passed；改前 2 则红（`trust_env` 缺失 KeyError、`InvalidURL: Invalid port: ':1]'`），改后全绿。
- 真机前后对照（`ui_probe.app_run`，隔离 HOME，`no_proxy` / `NO_PROXY` 均含 `[::1]`）：
  - 改前（stash 掉修复复测）：bootstrap 抛 `httpx.InvalidURL: Invalid port: ':1]'`，报告文件都没写出来；
  - 改后：正常启动，报告 `errors 0 / warnings 6 / binding_loops 0`（6 警告为既有 TypingPage 信号参数 deprecation 旧噪声，与改动无关）。
- ruff：改动的 2 个 Python 文件 `ruff check` 与 `ruff format --check` 均通过。
- 全量测试（clean-env 口径：清代理变量 + `QT_QPA_PLATFORM=offscreen`）：**6447 passed / 3 failed（328.80s；上轮 ADR-459 clean-env 重跑 6444/3，+3 恰为本轮新增测试）**；`compare_full_run.py` 比对 `fail_after.txt` 基线：**新增失败 0**（exit 0），3 个失败节点与上轮完全相同且全在基线内；基线 34 节点中 31 个本轮未复现，均为既有环境敏感节点（与往轮同款抖动）。
  - 中途一次全量曾因漏设 `QT_QPA_PLATFORM=offscreen` 在 `test_adr459_char_stats_worker.py::_ensure_app` 处 abort（exit 134）：与本轮改动无关，系调用方环境变量缺失；补上后正常跑完。教训已记入本文件，不另开 ADR。
- 文档校验：`verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与往轮相同）。
- 截图：本轮无 UI 变化（纯后端构造参数），无截图。

## 已知局限与遗留

- 测试文件里的 5 处 `httpx.Client()` 无 `trust_env=False`（`test_builtin_default_source.py` ×3、`test_ott_rule_interpreter.py` ×2）是测试代码，不随产品启动；全量仍走 clean-env 口径跑，不动。
- ADR-459 遗留的另一项（快照三卡共用失败信号 `charStatsSyncFailed` 的提前清标志角落：导出与导入可同时在飞，其一失败会清掉另一卡标志）仍未修，留待后续轮次。
- 下一轮方向仍待用户定：09:00 方向提问已发，主聊天截至本轮尚无回复；本轮按“不回答也没关系，每小时任务会自行空转或找活干”处理，未重问。
