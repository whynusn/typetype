# ADR-491: 架构分层规则自动化门禁 — 锁死 ADR-478–490 的分层不变量

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：新增 `scripts/check_layering.py`（AST 分层门禁，TYPE_CHECKING 导入同样计入）+ 新测试 `tests/test_adr491_layering_conformance.py` + 收口最后两条跨层边（`UpdateInfo` 移入 `models/dto`、`RefreshScheduler` 依赖新 Port `ScheduledRefreshSink`）；QML 一字未动
> 前置：ADR-490（ScriptSandbox 凭据存储缺省装配收口；遗留链至此收口：478→479→480→481→482→483→484→485→486→487→488→489→490；本轮把这条链建立的分层不变量写成可执行的门禁，并清掉全仓扫描出的最后两条跨层边）。

## 背景

ADR-478–490 用十三轮把分层依赖逐条收口到 Port / 组合根：Bridge 不再直引
Integration（ADR-482/483）、TextAdapter / UseCase 不再直引 Integration
实现类（ADR-484）、快照目录服务的存储与刷新策略下沉（ADR-485）、联邦
依赖下沉（ADR-486/487）、manifest 缓存与注册表抓取下沉（ADR-488）、LLM
依赖下沉（ADR-489）、脚本沙箱缺省装配删除（ADR-490）。但这些不变量只
存在于 ADR 文字与 AGENTS.md / ARCHITECTURE.md 的叙述里——没有任何测试
会在有人重新写出 `from ..integration...` 时变红。下一轮再有人顺手直引，
退化是静默的。

本轮先做全仓 AST 依赖扫描（`src/backend` 全部生产文件，含
`TYPE_CHECKING` 导入），再决定门禁规则与收口范围。扫描结论：除下述两条
边外，全仓已符合分层：

- `workers/update_worker.py:23`——`TYPE_CHECKING` 导入
  `integration.update_checker.UpdateInfo`。`UpdateInfo` 是纯数据类
  （version / assets / source / release_notes，无 I/O），放错了层。
- `integration/refresh_scheduler.py:13`——`TYPE_CHECKING` 导入
  `application.services.snapshot_catalog_service.SnapshotCatalogService`。
  调度器只调用接收端一个方法 `scheduled_tick(now=None)`，却依赖了整
  个应用服务类。
- 其余边均为合规形态：`config/runtime_config.py` 等是叶子数据模块
  （dataclass 配置，无 I/O），各层导入它与导入 `models` 同义；
  `infrastructure/network_errors.py` 是纯异常分类；`ott_sdk` 是零
  依赖纯核心，`application` / `ports` / `presentation` /
  `integration` 以“纯函数 + 调用方注入 I/O”的方式使用它
  （如 `registry_adapter.py` 用 `fetch_registry_index(url,
  fetch_json=...)`，网络 I/O 由适配器注入）；
  `config/container.py` 是唯一组合根；`main.py` 是唯一入口。

## 决定

1. **门禁脚本**：新增 `scripts/check_layering.py`，AST 扫描
   `src/backend` + 仓根 `main.py`，退出码 0 = 无违规、1 = 有违规。
   规则（以实测现状为准，不是凭空立的）：
   - 层 = `src/backend` 下顶层目录；`main.py` 为 `entry`。
   - 叶子模块（纯数据 / 纯异常 / 纯路径，无 I/O，可被任何层导入，
     `ott_sdk` 除外）：`config.runtime_config`、`config.app_paths`、
     `config.text_source_config`、`infrastructure.network_errors`、
     `version`，以及整个 `models`、`utils` 层。
   - `config/container.py` 是唯一组合根，可导入任何层；反过来
     `config.container` 与 `config.font_setup` 只允许被 `main.py`
     导入。`config` 层其余文件只可导入 `config` 自身、`models`、
     `utils`、`ott_sdk`。
   - `ott_sdk` 是零依赖纯核心：不得导入任何 backend 层（含
     `models` / `utils` 叶子）。
   - 各层允许的目标层（不含自身与叶子）：
     `domain`→`ports`；`application`→`domain` / `ports` /
     `ott_sdk`；`ports`→`ott_sdk`；`presentation`→`application` /
     `domain` / `ports` / `workers` / `ott_sdk`；
     `workers`→`application` / `domain`；
     `integration`→`ports` / `security` / `infrastructure` /
     `ott_sdk`；`infrastructure` / `security`→（无）。
   - `TYPE_CHECKING` 导入同样计入：ADR-487/488/489 都是先清
     TYPE_CHECKING 直引再落 Port 的，类型期直引一样是耦合。
2. **收口边（a）**：`UpdateInfo` 从 `update_checker.py` 移入新文件
   `src/backend/models/dto/update_info.py`（定义一字未动）；
   `update_checker.py` 改为 `from ..models.dto.update_info import
   UpdateInfo` 重导出，既有导入方一字不用改；
   `update_worker.py` 的 TYPE_CHECKING 导入改到 `models/dto`。
   至此 `workers` 层再无任何 integration 导入。
3. **收口边（b）**：新 Port `src/backend/ports/scheduled_refresh_sink.py`
  （`ScheduledRefreshSink` 协议，唯一方法 `scheduled_tick(now:
   float | None = None) -> None`）；`RefreshScheduler.__init__` 的
   `service` 参数类型由 `"SnapshotCatalogService"` 改为
   `"ScheduledRefreshSink"`，TYPE_CHECKING 导入改到 `ports`；
   `SnapshotCatalogService.scheduled_tick` 签名与协议一致（结构化
   类型，`container.py:490` 的装配调用点一字不动）。
   至此 `integration` 层再无任何 application 导入。
4. **不改动**：`container.py` 装配、`UpdateChecker` 检查逻辑与降级链、
   `RefreshScheduler` 的 QTimer 容错降级、`UpdateWorker` 的节流与信号、
   `SnapshotCatalogService.scheduled_tick` 实现、全部 QML。
5. **测试口径**：新测试 12 则——DTO 迁移与重导出同一对象、两条边的
   静态契约×2（改前 HEAD 必红，见“验证”）、服务满足协议的签名比对、
   接收端桩类 tick 转发、真实树零违规全量断言、门禁合成小树单测×5
   （复现两条旧边、合法边全过、组合根只允许入口导入、纯核心不得
   反向依赖、脚本 CLI 退出码）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py`（新） | AST 分层门禁（`--root` 参数；`check_tree` / `check_file` 可供测试导入） |
| `tests/test_adr491_layering_conformance.py`（新） | 12 则：静态契约×3、协议签名比对、桩类转发、真实树全量断言、合成小树×5 |
| `src/backend/models/dto/update_info.py`（新） | `UpdateInfo` 数据类自 `update_checker.py` 原样移入 |
| `src/backend/ports/scheduled_refresh_sink.py`（新） | `ScheduledRefreshSink` 协议（`scheduled_tick`） |
| `src/backend/integration/update_checker.py` | 删除 `UpdateInfo` 类定义（改从 `models/dto` 重导出）；`dataclass` 导入随之删除；其余一字未动 |
| `src/backend/workers/update_worker.py` | TYPE_CHECKING 导入 `UpdateInfo` 改到 `models/dto` |
| `src/backend/integration/refresh_scheduler.py` | `service` 参数类型改为 `ScheduledRefreshSink`；TYPE_CHECKING 导入改到 `ports` |
| `docs/decisions/491-layering-conformance-gate.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 491 行） |
| `docs/ARCHITECTURE.md` | “依赖规则”节：补门禁脚本指针与叶子模块 / 纯核心口径；`RefreshScheduler` / `UpdateChecker` 行补 ADR-491 注记 |
| `AGENTS.md` §8 | 陷阱条目：分层直引的回退口（门禁脚本 + 例外清单） |

## 验证

- 目标测试：`tests/test_adr491_layering_conformance.py` +
  `tests/test_refresh_scheduler.py` +
  `tests/test_update_adapter.py` + `tests/test_update_checker.py` +
  `tests/test_adr490_script_sandbox_token_store_port.py` +
  `tests/test_adr485_snapshot_catalog_ports.py` +
  `tests/test_adr486_federation_provider_port.py` **80 passed**
  （其中本轮新增 12 则）。
- 静态契约在改前 HEAD 上必红：`git stash push` 仅还原
  `update_checker.py` / `update_worker.py` /
  `refresh_scheduler.py` 后，4 则失败
  （`test_update_info_moved_to_models_dto`、
  `test_update_worker_no_longer_imports_integration`、
  `test_refresh_scheduler_depends_on_port_not_service`、
  `test_real_tree_has_no_layering_violations`）；
  `git stash pop` 恢复改动后 12 则全过。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0
  （“分层规则通过（ADR-491）”）；合成违规树 exit 1（测试覆盖）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（491 行，0 行差异；编号 001–491 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。注：共享 venv 自带的 ruff 0.17.2 在本轮
  改前 HEAD 上已报 9 处（BLE001 / S110 / UP037，均为旧代码行），
  与本轮改动无涉；判定口径以项目 pin 的 0.15.12 为准——本轮净新增
  0 处（新文件唯一的 FURB188 已随手改为 `removeprefix`）。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr491.txt`）：**6708 passed / 0 failed**（仓内 `.venv` pytest 9.0.3，357.54s；上轮 6696/0，+12 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与
  `tools/` 不在门禁内（测试为验证目的直引任何层是合理的；
  `tools/ui_probe` 是独立验收层）。QML 侧的层间引用（如 QML 直引
  Python 内部模块）不在 AST 门禁覆盖内，仍靠 `ui_probe` 静态规则。
- `application` 层仍直引 `config.runtime_config` 等叶子模块：这是
  有意的——叶子是纯数据，与 `models` 同义；若将来把配置拆成 Port，
  门禁规则需同步更新（规则集中在 `scripts/check_layering.py`
  顶部注释）。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488→
  489→490→491；至此分层不变量由门禁脚本锁死，`workers` 层再无
  integration 导入，`integration` 层再无 application 导入。
