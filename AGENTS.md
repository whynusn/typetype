# typetype 项目开发指南
<!-- 状态: active | 最后验证: 2026-08-13 -->

## 📍 文档导航卡（你在这里）

本文档面向 **AI 开发者**，记录编码规范和已知陷阱。

| 当前文档 | 其他核心文档 | 快速链接 |
| :--- | :--- | :--- |
| **本文** — 开发约束、编码规范、已知陷阱 | [README.md](./README.md) — 快速入门<br>[ARCHITECTURE.md](./docs/ARCHITECTURE.md) — 架构权威 | [代码风格](#3-代码风格)<br>[已知陷阱](#8-已知陷阱) |

---

## 🧭 AI 阅读顺序

1. **本文档 §3 代码风格 + §8 已知陷阱** — 编码约束和常见坑位
2. **[ARCHITECTURE.md](./docs/ARCHITECTURE.md)** — 架构分层、数据流、依赖规则
3. **[docs/reference/README.md](./docs/reference/README.md)** — 配置/QML/API 速查
4. **本文档 §4-7** — 测试策略、平台权限、CI
5. **[docs/history/](./docs/history/)** — 历史功能设计文档（已完成，仅作背景参考）

> 已熟悉项目后，日常开发只需查阅 **§3 代码风格 + §8 已知陷阱** 即可。

---

## 📚 文档维护指南

### 文档职责速查

| 文档 | 角色 | 什么时候更新 |
| :--- | :--- | :--- |
| `ARCHITECTURE.md` | 架构事实来源 | 新增/删除文件、架构变更、新架构陷阱 |
| **本文档** | AI 开发约束与陷阱集 | 新坑位、编码规范变化、验证要求更新 |
| `docs/reference/*` | 速查表 | 配置字段、Bridge Slot、API 端点变化 |
| `docs/decisions/*` | 架构决策记录（ADR） | 做出重大架构决策 |
| `docs/history/*` | 历史设计文档归档（冻结） | 完成重大功能、修复复杂 bug |
| `CHANGELOG.md` | 发布历史 | 版本发布或用户可见变更 |

### 权威矩阵

> 摘要；完整定义（含跨维度冲突处理）见 [docs/meta/README.md](./docs/meta/README.md#权威矩阵冲突解决)。<!-- @summary from:docs/meta/README.md -->

**事实可靠性链**：源码 > ARCHITECTURE.md > reference/* > decisions/* > AGENTS.md > guides/* > history/*

**操作优先级链**：AGENTS.md > guides/* > ARCHITECTURE.md > decisions/* > reference/* > history/*

### 修改代码后的文档更新流程

```
改完代码
  ↓
判断变更类型（见上表；逐项映射见 docs/meta/README.md § 同步规则）
  ↓
更新对应文档
  ↓
验证：运行 docs/meta/README.md § 验证清单
```

### 提交前验证清单

- [ ] `ARCHITECTURE.md` 目录结构与 `src/backend/` 实际文件一致
- [ ] `docs/reference/` 中的表格与代码一致
- [ ] `ARCHITECTURE.md` 陷阱覆盖最新发现
- [ ] 所有内部链接无断链
- [ ] 本文档陷阱描述准确
- [ ] `CHANGELOG.md` 已更新（若涉及用户可见变更）

---

## 1. 开发环境与命令

> 详细见 [ARCHITECTURE.md § 快速开始](./docs/ARCHITECTURE.md#快速开始)。

### 字体裁剪

| 字体 | 原始大小 | 裁剪后大小 | 减少 |
|:--- |:--- |:--- |:--- |
| HarmonyOS Sans SC Regular | 8.2 MB | 504 KB | ~94% |
| LXGW WenKai Regular | 25.4 MB | 880 KB | ~97% |

打包时使用 `*-subset.ttf` 而非原始字体。

---

## 💬 用户快捷操作指令

| 用户说 | AI 执行 |
|:--- |:--- |
| **"项目概览"** | 阅读 README 摘要 + ARCHITECTURE 一句话理解，汇总输出 |
| **"同步文档"** | 按"代码变更→文档更新映射"逐项检查更新 |
| **"检查文档"** | 运行 `scripts/verify-framework.sh`，汇总结果 |
| **"前端冒烟"** | 运行 `uv run python -m ui_probe.smoke --report ui_report.json`（PYTHONPATH=tools），汇总加载失败/绑定环/警告 |
| **"前端快照"** | 运行 `python -m ui_probe.snapshot --target <qml> [--pretty]`，读结构化对象树（type/几何/文本/属性）判断界面实况 |
| **"真机验收"** | 运行 `python -m ui_probe.app_run --out app_report.json`，真实客户端离屏启动 + 窗口快照 + QML 消息捕获（默认只写一次性隔离 HOME，加 `--no-isolate` 才碰真实数据） |
| **"跑场景"** | 运行 `python -m ui_probe.scenario --all --out scenarios.json`（或 `--scenario <file>`），用 YAML 场景驱动真实客户端/隔离组件走核心流程（12 条 / 152 步） |
| **"一键验收"** | 运行 `python -m ui_probe.suite --out ui_report.json`，分层跑冒烟/快照/真机/场景/静态规则并汇总判定 |
| **"记录决策"** | 在 `docs/decisions/` 创建 ADR |
| **"更新 CHANGELOG"** | 检查 git 提交，追加版本条目 |

---

## 2. 当前架构速查

> 完整架构见 [ARCHITECTURE.md](./docs/ARCHITECTURE.md)。

### 配置系统架构

`config.json` 是唯一的运行时配置文件，位于 `~/.config/typetype/config.json`（Linux 尊重绝对路径的 `XDG_CONFIG_HOME`，数据目录同理尊重 `XDG_DATA_HOME`，ADR-651；环境根相对值忽略、相对 HOME 钉绝对，ADR-745；`schema_version=2`，ADR-013）。

| 文件 | 位置 | 内容 | 写入者 |
|:--- |:--- |:--- |:--- |
| `config.json` | `~/.config/typetype/` | 运行时配置（`ott`/`update`/`source_repos`/`wenlai`/`ai`/`ui` 段、本地 `text_sources` 等） | `RuntimeConfig`（主）、`RinUI AppUIConfigManager`（ui 字段） |
| `font_config.json`（已废弃） | `~/.config/typetype/` | 读屏字体路径 | 旧文件在 v1 → v2 迁移时合并进 `config.json.ui.reader_font_path`（文件保留不删） |

`RuntimeConfig` 设计要点：
- `dataclass` 结构：顶级字段 + 子 Config dataclass（`WenlaiConfig`、`AiConfig`、`OttConfig`、`UpdateConfig`、`TextSessionConfig`、`SourceReposConfig`）
- `schema_version=2`：缺版本（=v1）→ 一次性幂等迁移并写回 stamp v2；已是 v2 直接加载
- `_from_dict` / `_to_dict`：JSON ↔ dataclass 序列化，`_save_to_file` 以 `_to_dict()` 为基全量写入
- `__post_init__`：**范围校验**（如 `length < 0 → 0`）
- `_safe_int` / `_safe_str`（在 `_from_dict` 中）：**JSON 类型转换**（如字符串 `"bad"` → 默认值 0）
- 写入加文件锁（`_lock_file_exclusive`：POSIX `fcntl.lockf` / Windows `msvcrt.locking`，ADR-650）

### 薄弱字排序

`CharStatsRepository.get_chars_by_sort(sort_mode, weights, n)`：

| sort_mode | 说明 |
|:--- |:--- |
| `error_rate` | 按错误率排序（默认） |
| `error_count` | 按错误次数排序 |
| `weighted` | 加权排序，`weights = {"error_rate": float, "total_count": float, "error_count": float}` |

### 架构约束

**绑定规则**：Presentation 禁止依赖 Integration/Infrastructure 与 Domain 实体/存储；允许直连纯业务服务（`TypingService`/`CharStatsService`，见 [ARCHITECTURE.md 依赖规则](./docs/ARCHITECTURE.md#依赖规则)）。Bridge 不得直接访问 `SessionContext` 或持有 Integration 对象，状态访问一律经对应 Adapter 代理。

**决策规则**：
- 有编排逻辑 → 必须走 UseCase
- 纯转发无分支 → Adapter 可直连 Gateway
- 异常转换 → `GlobalExceptionHandler` 统一处理

**Bridge 职责（薄适配层）**：
- 属性代理：透传各 Adapter 只读属性到 QML
- 信号转发：Adapter 信号转发到 QML
- Slot 入口：QML 请求转发到对应 Adapter
- **禁止直接访问 `SessionContext`**，所有状态访问必须通过 `TypingAdapter` 代理

---

## 3. 代码风格

### Python

- 导入顺序：标准库 → 第三方 → 本地
- 命名：类 `PascalCase`，函数/变量 `snake_case`
- 函数参数与返回值必须有类型提示
- 外部 I/O（网络/系统）必须有异常处理

### Qt/QML

- 使用 `Property + notify signal` 做响应式更新
- UI 不执行耗时任务，走 `workers`
- RinUI `ContextMenu` 的 `height` 动画用 `Behavior on height`，不用 `enter` transition
- `FluentPage` 不使用 `layer.effect: OpacityMask`
- **FluentPage 内容区子项必须用 `Layout.*` 而非 `anchors`**
- **QQC 必须限定导入 `as QQC`**（避免与 RinUI 同名组件冲突）
- **共享组件注册表**（新代码优先复用，不手写重复实现）：
  - `components/EmptyState.qml` — 空态占位（居中 + textSecondaryColor）；布局参数与可见性条件留在调用方
  - `components/SettingSectionHeader.qml` — 设置页区块标题（Subtitle + 16/8 上下边距）
  - `components/InstantSourcePanel.qml` — 即时源面板骨架（晴发文/AI 共用：图标/标题/描述/内容插槽/errorText/主操作行）
  - `helpers/SourceBadges.js` — trust 徽章与 tier 标签的文案/配色单一事实源（`.pragma library`，配色经参数传 Theme 颜色，JS 库不直接依赖 RinUI 单例）
  - `settings/` 目录 — SettingsPage 拆分出的区块组件（`WenlaiSection`/`AiSection`/`KeyboardDevicesSection`/`FontManagerDialog`），每个区块自包含模型、对话框与 Connections，主页只做 section 编排
- 所有载文场景统一在 `TextLoadHubPage.qml` 中通过顶部 RinUI `Segmented` 切换 6 个来源 tab（本地文库/开源文库/练单器/晴发文/AI 推荐/自定义）；各来源共享同一组分片/达标组件，不再分散为多个独立入口页。开源文库 tab 按订阅源分组展示联邦聚合条目（`RepoEntriesPanel`，选中即载入；源组头可展开/收起/刷新/管理），订阅管理 = 列表头「我的订阅」`SubscriptionsDialog`（订阅级列表，含无条目组的禁用/待信任/失败/空源订阅）+ 单订阅弹窗 `RepoConfigDialog`；组头只留一个「源详情」入口，订阅级操作经 `SourceInfoDialog`「管理所属订阅」进入（2026-10-18）

---

## 4. 测试策略

- 优先覆盖用例层与核心逻辑，不依赖真实 UI
- 对网络错误、超时、解析异常必须有测试
- 新增文本来源时补充：`LoadTextUseCase` 测试 + `GlobalExceptionHandler` 测试 + service/integration 测试
- **前端验收分层**（ADR-015）：`tests/ui_probe/` 四个视角——`smoke` 离屏冒烟（mock bridge：加载错误/绑定环/警告）、`snapshot` 结构化对象树快照（几何/文本/属性断言）、`app_run` **真机验收**（真实客户端离屏启动，抓 mock 保真度覆盖不到的真实问题）、`scenario` **声明式交互**（YAML 场景驱动核心流程，.assert 走 a11y 语义）。全部子进程隔离、随全量 pytest 必跑
- 前端改动后先跑 `uv run pytest tests/ui_probe/ -q`；新增依赖父级状态的组件须在 `tools/ui_probe/fixtures.json` 补注入声明；改 `main.py` 启动序列时保持 `bootstrap()/shutdown()` 拆分（自动化复用于真机验收）
- **真机必须走沙箱**：真机类探针一律经 `ui_probe.env.enter_sandbox()`——隔离 HOME 时**必须连四个 `XDG_*` 一起重定向**（桌面会话普遍预置它们，只改 HOME 等于没隔离，会写脏用户真实的打字历史）；Windows 同理连 `USERPROFILE`/`APPDATA`/`LOCALAPPDATA` 一起改（`Path.home()` 读 USERPROFILE，只改 HOME 在 Windows 上等于没隔离，ADR-739）；谁创建 HOME 谁负责清理，父进程传下来的不要越权删
- 新增 QML 静态检查规则放 `tools/ui_probe/lint.py`（补 qmllint 抓不到、但运行时刷屏的写法，如 `Connections` 里引用 `Window.window`）

---

## 5. 服务端接入（已移除）

typetype-server 已随 [ADR-013](./docs/decisions/013-converge-to-three-repo-model.md) 全部移除：排行榜、成绩上传、登录注册、远程文本列表、`text_id` 回查、`base_url`/`api_timeout` 均删除。客户端收敛为三仓模型（typetype / open-typing-texts / ott-source-hub）空壳客户端，OTT 统一走 `source_repos` 订阅，晴发文/AI 为独立第三方即时源。

> 原服务端 API 文档已归档到 `docs/history/api-endpoints.md`。新增协议能力 → 先扩展 OTT Core / OTT Repo 协议（open-typing-texts 仓）再改 typetype；新增带认证实时源 → 参考晴发文完整独立 Pipeline。

---

## 6. 平台与权限

- Linux Wayland 全局键盘监听通常需要 `input` 组权限
- 不满足权限时优雅降级，不影响基础打字流程

---

## 7. CI 对齐

| 流程 | 内容 |
|:--- |:--- |
| `ci.yml` | ruff check / format check / ADR 索引 `--check`（`docs-index` job，见 ADR-480）/ 分层规则检查（`layering` job，无依赖，先后跑 `scripts/check_layering.py` 与 `scripts/check_dynamic_exec.py`，见 ADR-492/499）；运行时分层门禁（见 ADR-493）由多平台测试 job 的全量测试覆盖（`tests/conftest.py` 在收集前安装 `scripts/layering_runtime_guard.py` 的守卫 finder）；push / PR 到 main、develop、dev/overhaul 时跑（见 ADR-481） |
| `multi-platform-tests.yml` | Linux/Windows pytest；push / PR 到 main、develop、dev/overhaul 时跑（见 ADR-481） |
| `build-release.yml` | Linux/Windows Nuitka 打包与 release；`assert-version` job 断言发布 tag / `pyproject.toml` / `src/backend/version.py` `APP_VERSION` 三者一致，并运行 `scripts/gen_version_manifest.py` 生成签名 `version.json` |

本地验证：
```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

---

## 8. 已知陷阱（编码实践类）

> **分类说明**：架构设计类陷阱见 [ARCHITECTURE.md § 已知陷阱](./docs/ARCHITECTURE.md#已知陷阱)。新增陷阱时：编码实践类写在这里，架构设计类写在 ARCHITECTURE.md。

### ⚠️ `importlib.import_module()` 不触发 `import` 审计事件，别用 audit hook 拦截动态导入

**问题**：想用 `sys.addaudithook("import", …)` 在运行时拦截跨层动态导入，
结果 `importlib.import_module("backend.integration.x")` 照常导入、hook
一次也不触发——审计事件只由 `import` 语句与内置 `__import__` 的 C
入口 raise，`import_module` 直接走 Python 层 `_gcd_import`，绕过了它。

**正确做法**：用 `sys.meta_path` 首位的守卫 finder 拦截——`find_spec`
是 `import` 语句 / `__import__` / `import_module` 三形态在目标首次导入时
共同的必经点；finder 只判定、恒返回 None（不接管加载），违规边抛异常
中止本次导入。见 ADR-493（`scripts/layering_runtime_guard.py`）。

**历史**：2026-12-02 ADR-493 探针实测（CPython 3.12.3：语句与
`__import__` 各触发 3 条事件，`import_module` 0 条；改走 finder 后
变量名 `import_module` 被拦截）。

### ⚠️ 非字面量动态导入必须登记白名单，改名/移位会使登记失效

**问题**：在某个模块里顺手写 `importlib.import_module(name)`（变量名
参数），静态门禁不报（目标不可见）、运行时门禁也只在目标首次导入时
才拦——已缓存目标的懒执行动态导入两边都看不见，CI 全绿但分层已破。

**正确做法**：所有首参不是字符串字面量的动态导入调用点，必须逐个
登记在 `scripts/check_layering.py` 的 `DYNAMIC_IMPORT_ALLOWLIST`
（键：仓库根相对路径 + 包围函数限定名），未登记即违规。今天全仓
只有沙箱 runner 的两处受限 `__import__`（`_make_safe_import._safe_import`
与 `_import_allowed_module`，都只放行 `ALLOWED_MODULES` 白名单模块）。
新写动态导入前先想清楚：能不能改成静态导入或字面量动态导入；确需
变量名形态时，在白名单登记并说明理由、补测试。改名 / 移位会使键
失效而报违规，是有意的。

**历史**：2026-12-02 ADR-494 收口 ADR-493 的已知局限（探针：真实树
非字面量站点恰好 2 处，字面量动态导入调用点 0 处）。

### ⚠️ 别名动态导入须按别名还原判定，未解析属性形字面量也不豁免

**问题**：写 `from importlib import import_module as im` 再调
`im("backend.integration.x")`，静态门禁不报——边规则只认原名
`import_module`，站点检查只认裸名与属性形，别名同时躲过两边；
`import importlib as il` / `import builtins as b` /
`from builtins import __import__ as bi` 同理。`loader.import_module("...")`
（`loader` 不是 importlib）也一样：字面量被站点检查当作“目标可见”
豁免，边规则又判不了目标。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-495）——
可判定字面量（原名或别名还原后是 `import_module` / `__import__`，且首参
是字符串字面量）走边规则；其余一切动态导入形态（非字面量、别名非字面量、
未解析的属性形——字面量也不豁免）走站点白名单，必须登记；与两者无关的
调用（`importlib.metadata.version(...)`）不管。运行时门禁不受别名影响
（任何形态的动态导入在目标首次导入时都走 `find_spec`）。

**历史**：2026-12-02 ADR-495 收口 ADR-492/494 的已知局限（探针：5 种
别名/未解析形态改前全部 0 违规，改后逐一报且仅报 1 条；真实树无别名
动态导入调用点）。

### ⚠️ 赋值别名 / getattr 形态动态导入须按绑定还原判定

**问题**：写 `im = importlib.import_module` 再调 `im("backend.integration.x")`，
静态门禁不报——别名收集只扫 `import` 节点，赋值绑定不在口径内；
`getattr(importlib, "import_module")("...")` 也一样：调用 func 是
`getattr(...)` 返回的函数对象，既不是裸名也不是属性形。链式赋值
`im2 = im`、`im = il.import_module`、`im = getattr(importlib,
"import_module")`、`getattr(importlib, name)(...)` 同理。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-496）——
可判定字面量（原名、导入别名、赋值别名或 getattr 形态还原后是
`import_module` / `__import__`，且首参是字符串字面量）走边规则；其余
一切动态导入形态（非字面量、赋值别名非字面量、未解析的属性形、未解析
的 getattr 形——字面量也不豁免）走站点白名单，必须登记；与两者无关的
调用（`getattr(importlib, "metadata")` 等）不管。绑定收集按源码顺序
进行，后绑覆盖先绑，重绑为非导入值时清除绑定（`im = lambda s: None`
之后 `im("...")` 不再是动态导入）。运行时门禁不受赋值 / getattr 影响
（任何形态的动态导入在目标首次导入时都走 `find_spec`）。

**历史**：2026-12-02 ADR-496 收口 ADR-495 的已知局限（探针：10 种
赋值 / getattr 形态改前全部 0 违规，改后逐一报且仅报 1 条；真实树无
赋值别名 / getattr 动态导入调用点）。

### ⚠️ 解包 / for / with / 海象绑定与 getattr 别名形态动态导入须按绑定还原判定

**问题**：写 `im, _ = importlib.import_module, None` 再调
`im("backend.integration.x")`，静态门禁不报——绑定收集只认单名赋值
目标，解包目标不在口径内；`for im in [importlib.import_module]:`、
`with importlib.import_module as im:`、`(im := importlib.import_module)`
三种绑定形态也不经过赋值收集。`getattr` 本身被别名时也一样：
`from builtins import getattr as g` 再调
`g(importlib, "import_module")("...")`——`_resolve_getattr_dynamic`
只认裸 `getattr` 名；`g = getattr` / `g = builtins.getattr` /
`builtins.getattr(...)` / `b.getattr(...)` 同理。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-497）——
可判定字面量（原名、导入别名、赋值别名、解包 / `for` / `with` / 海象
绑定后的别名或 getattr 别名形态还原后是 `import_module` /
`__import__`，且首参是字符串字面量）走边规则；其余一切动态导入形态
（非字面量、绑定别名非字面量、未解析的属性形、未解析的 getattr 形——
字面量也不豁免）走站点白名单，必须登记；与两者无关的调用
（`getattr(importlib, "metadata")`、`g(obj, "attr")` 等）不管。绑定
收集按源码顺序进行，后绑覆盖先绑，重绑为非导入值时清除绑定
（解包右值不是等长元组 / 列表字面量、`for` 可迭代对象不可见、
`with` 上下文不可还原时同样清空目标内名字；星号解包前段从左对齐、
后段从右对齐、星号本身清空）。`getattr` 以
`("builtins", "getattr")` 登记进同一张别名表，但绝不充当边种类。
属性 / 下标目标（`self.im = …`）仍不在口径内：调用形 `self.im(…)`
不是名字可还原的调用。运行时门禁不受剩余绑定形态影响（任何形态的
动态导入在目标首次导入时都走 `find_spec`；`with … as` 形态在运行时
无法以导入函数作上下文管理器执行，只由静态门禁覆盖）。

**历史**：2026-12-02 ADR-497 收口 ADR-496 的已知局限（探针：13 种
剩余绑定形态改前全部 0 违规，改后逐一报且仅报 1 条；真实树无解包 /
`for` / `with` / 海象动态导入绑定与 getattr 别名调用点）。

### ⚠️ 属性/下标目标动态导入须按绑定还原判定

**问题**：写 `self.im = importlib.import_module` 再调
`self.im("backend.integration.x")`，静态门禁不报——绑定收集只认名字
目标，属性目标不在口径内；`d["im"] = importlib.import_module` 再调
`d["im"] ("backend.integration.x")` 也一样：调用 func 是下标形，既不是名字也不是属性形。
`getattr(self, "im")("backend.integration.x")`（成员名是属性绑定名、不是导入函数名）与
`self.g = getattr` 后 `self.g(importlib, "import_module")("backend.integration.x")`
（属性名 `g` 不是 `getattr`）同理。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-498）——
属性绑定按（基名，属性名）建表、下标绑定按（基名，常量键）建表，
调用形 `self.im(...)` / `d["im"] (...)`、链式 `im2 = self.im` 后
`im2(...)`、`getattr(self, "im")(...)` 与
`self.g(importlib, "import_module")(...)` 均与名字别名同一规则判定
（可判定字面量走边规则、其余走站点白名单）。重绑语义与名字绑定一致：
基名本身被重绑时清掉该基的全部属性 / 下标绑定，属性 / 下标重绑为
非导入值时只清该键，下标键非常量时清掉该基的全部下标绑定。未解析的
下标形 `d["import_module"] (...)`（未绑定）与未解析的属性形同款按站点
收口。嵌套属性基（`self.obj.im`）自 ADR-514 起按（规范基路径，属性名 /
常量键）建表还原，不再列入不在口径内；模块别名经属性 / 下标持有同款
（ADR-516）：`self.b = importlib` 后 `self.b.import_module(...)` /
`d["b"] = importlib` 后 `d["b"].import_module(...)` /
`self.obj.b = importlib` 后 `self.obj.b.import_module(...)` 按模块属性形
判定（可判定字面量走边规则、其余走站点白名单），链式
`im = self.b.import_module`、下标成员形 `self.b["import_module"] (...)`、
`getattr(self.b, "import_module") (...)` 与 `self.b.getattr(importlib,
"import_module") (...)` 同款；模块别名经 getattr / 下标间接取得同款
（ADR-517）：`getattr(self, "b").import_module(...)` /
`getattr(getattr(self, "b"), "import_module") (...)` /
`d["b"]["import_module"] (...)` / `im = d["b"]["import_module"]` /
`self.b["getattr"] (importlib, "import_module") (...)` /
`d["b"]["getattr"] (...)` / `g = getattr(self, "b")` 后 `g.import_module(...)`
同款按模块属性形判定；`getattr(d, "b")` 不在口径内（getattr 读属性、
不是 dict 项）；下标形的基本身是下标形自 ADR-517 起已收口，不再列入
不在口径内。非常量下标键（`d[k] (...)`）仍不
在口径内，运行时门禁兜底（任何形态的动态导入在目标首次导入时都走
`find_spec`）。

**历史**：2026-12-02 ADR-498 收口 ADR-497 的已知局限（探针：8 种
属性 / 下标形态改前全部 0 违规，改后逐一报且仅报 1 条；真实树无属性 /
下标动态导入绑定调用点）。

### ⚠️ 跨基名别名动态导入须按规范基判定

**问题**：写 `self.im = importlib.import_module` 再调 `h.im("backend.integration.x")`
（`h = self`），静态门禁不报——属性 / 下标绑定只认绑定的那个基名，
别名基不在口径内；`d2 = d` 后 `d2["im"] (...)`、`getattr(h, "im")(...)`、
`h.g(importlib, "import_module")(...)`（`self.g = getattr`）同理。
`b = builtins` 后 `b["__import__"] (...)` 也一样：只走未解析下标形站点
收口，不按模块属性形走边规则。`d["g"] = getattr` 后
`d["g"] (importlib, "import_module")(...)` 更彻底：旧门禁连站点都不报。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-503，
ADR-502 同款基别名还原搬到分层门禁）——简单赋值 `h = self` 把 `h`
记为 `self` 的基别名，属性 / 下标绑定与调用一律按规范基名判定
（`h.im(...)` / `h.im = …` / `d2["im"] (...)` / `d2["im"] = …` /
`getattr(h, "im")(...)` / `h.g(importlib, "import_module")(...)` 与本体
同一规则判定；别名链传递还原，正向引用保留）。重绑语义：基名本身被
重绑时清掉该基的全部绑定，重绑前已有含义时清掉指向该名的别名
（`h = other` / `self = other` 之后 `h.im(...)` 不报；别名重绑后规范基
下的绑定仍在）。模块别名下标形（`b = builtins` 后 `b["__import__"] (...)`）
按模块属性形判定（边规则）。getattr 经下标绑定取得（`d["g"] = getattr`
后 `d["g"] (importlib, "import_module")(...)`）同样还原。别名只认单名右值
（`h = self.obj` 不在口径内）；非常量下标键仍不在口径内，运行时门禁
兜底；嵌套属性基已由 ADR-514 收口（绑定键是（规范基路径，属性名 /
常量键），`self.obj.im` / `mod.holder.im` / `self.obj["im"]` 与单层同规则
判定，路径上的对象被重绑时其路径之下的深层绑定全部失效）。

**历史**：2026-12-03 ADR-503 收口 ADR-502 留下的后续收口点（探针：10 种
跨基名形态改前全部 0 违规、改后逐一报且仅报 1 条边违规，模块别名下标形
旧 1 条站点违规、新 1 条边违规，getattr 经下标绑定取得 3 处旧 0 新 1；
真实树新形态 0 处，登记表不用动）。

### ⚠️ 字符串常量传播后的下标键 / getattr 成员名须按常量值判定

**问题**：写 `k = "import_module"` 再调 `getattr(importlib, k)("backend.integration.x")`，
静态门禁只报站点（目标 importlib + 成员名不可见）——禁层边被降级为须登记的站点，
目标其实可见；`k = "metadata"` 时同样报站点，明明不是动态导入。`d["im"] =
importlib.import_module` 后调 `d[k] (...)`（`k = "im"`）更彻底：边与站点双双静默。
`d[k] = importlib.import_module`（`k = "im"`）也一样：键非常量丢弃整基的下标绑定，
之后 `d["im"] (...)` 也不报。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-504，
ADR-501 同款常量传播搬到分层门禁）——简单赋值字符串字面量（`k = "import_module"`）
把 `k` 记入常量表，下标键 / getattr 成员名是该名字时按记录值判定
（`getattr(importlib, k)(...)` / `getattr(self, k)(...)`（`k` 是属性绑定名）/
`d[k] (...)` / `d[k] = …` / `b[k] (...)`（模块别名下标形）与字面量同款；
成员名是常量但不是导入函数名时不管，如 `getattr(importlib, k)`，`k = "metadata"`；
未绑定的 `d[k] (...)`，`k = "import_module"`，按未解析下标形收口为站点）。
重绑语义与名字绑定一致：重绑为别的字符串 / 非字符串 / `del` 时清除该名字的
常量记录。常量只认直接字面量赋值，名字链（`j = k`）不传播；动态导入首参
（目标模块名）仍不走常量传播（`import_module(mod)`，`mod = "backend.integration.x"`，
仍按非字面量站点收口）。运行时门禁不受影响（新形态在目标首次导入时都走
`find_spec`）。

**历史**：2026-12-03 ADR-504 收口 ADR-503 的已知局限（探针：getattr 成员名经常量
11 处旧站点新边、成员名非导入 2 处旧站点新 0 条、目标不可见 1 处旧 0 新站点、
属性绑定成员名 / getattr 经下标绑定取得 2 处旧 0 新边、合法层 1 处旧站点新 0 条、
下标键经常量 4 处旧 0 新边、未绑定下标常量键 1 处旧 0 新站点；真实树新形态 0 处，
登记表不用动）。

### ⚠️ 双重嵌套 getattr 即时调用形动态导入须按递归还原判定

**问题**：写 `self.g = getattr` 再调
`getattr(self, "g")(importlib, "import_module")("backend.integration.x")`，
静态门禁不报——外层调用的 func 本身是一次 getattr 调用，既不是裸名也不是
属性形，边规则与站点检查双双够不着；
`getattr(builtins, "getattr")(importlib, "import_module")("...")` 也一样：
内层 `getattr(builtins, "getattr")` 的返回值就是 getattr 本身，但门禁只在
成员名是导入函数名时才认种类。赋值链形态（`g2 = getattr(self, "g")` 后
`g2(...)(...)`）早已在口径内，即时调用形只是少了中间赋值这一步。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-505，
ADR-501 同款 Call 形递归搬到分层门禁）——`_is_getattr_func` 认 func 本身
是一次返回 getattr 的 getattr 调用的形态（每层剥掉一层 Call，AST 严格变小，
递归必终止），`_resolve_getattr_dynamic` 在成员名是 `"getattr"` 本身且基是
builtins 原名或其一元组模块别名时返回 `"getattr"`；双重嵌套即时调用形与
单层同规则判定（可判定字面量走边规则、成员名 / 目标不可解析与首参非常量
走站点白名单；只取到 getattr 本身的调用不管；三重嵌套由递归自带）。getattr
别名 `g` / 属性形 `self.g` / 下标形 `d["g"]` / 常量形（内层成员名 / 外层
模块别名 / 外层成员名经常量）同款。`getattr(f(), "g")(...)(...)` 的三重
嵌套目标形（外层调用的目标不是名字）与 `self.g` 未绑定为 getattr 时的嵌套形
不在口径内，运行时门禁兜底（任何形态的动态导入在目标首次导入时都走
`find_spec`）。

**历史**：2026-12-03 ADR-505 收口 ADR-504 的已知局限（探针：双重嵌套
9 处旧 0 新边、赋值链 2 处旧 0 新边、未解析嵌套形 3 处旧 0 新站点、
合法层 / 成员名非导入 / 只取 getattr 本身各 1 处旧新均为 0 条、
三重嵌套目标形等 3 处不在口径内新旧一致、builtins 别名 1 处旧 0 新边；
真实树新形态 0 处，登记表不用动）。

### ⚠️ 动态导入首参经常量传播须按解析值判定

**问题**：写 `mod = "backend.integration.x"` 再调 `import_module(mod)`，
静态门禁只报站点（目标不可见）——禁层边被降级为须登记的站点，合法层调用
（`mod = "backend.ports.x"`）也白白占一个登记位；`__import__(mod)` /
别名 `im(mod)` / `getattr(importlib, "import_module")(mod)` /
`d["im"] (mod)` / 双重嵌套 `getattr(self, "g")(importlib, "import_module")(mod)`
同理，首参一律走站点、边规则一律 0 条。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-506，
ADR-504 同款常量表搬到首参）——简单赋值字符串字面量（`mod =
"backend.integration.x"`）把 `mod` 记入常量表，首参是该名字时按记录值判定
（禁层目标走边规则、合法层与第三方目标 0 条、不再占登记位；相对形按调用方
所在包解析；模块级常量与先用后定同样解析——全文件单趟近似）。重绑语义与
名字绑定一致：重绑为别的字符串 / 非字符串 / `del` 时清除该名字的常量记录。
首参名字不在常量表内（参数、调用结果、重绑为非常量）与关键字形
（`import_module(name=mod)`）仍按非字面量站点收口；常量名字链（`j = k`）
自 ADR-507 起按快照语义抄录传播。运行时门禁不受影响（新形态在目标首次导入时都走
`find_spec`）。

**历史**：2026-12-03 ADR-506 收口 ADR-505 的已知局限（探针：首参经常量禁层
11 处旧站点新边、合法层 / 第三方 / 重绑为合法层 3 处旧站点新 0 条、
不在口径内 3 处旧新均为站点 1 条；真实树新形态 0 处，登记表不用动）。

### ⚠️ 字符串常量名字链传播须按快照语义抄录

**问题**：写 `k = "backend.integration.x"` 再 `j = k`，然后调
`import_module(j)`，静态门禁只报站点（目标不可见）——常量表只认直接字面量
赋值，链式名字不在口径内，禁层边被降级为须登记的站点；`d[j] (...)`
（`j = k`，`k = "im"`，`d["im"]` 已绑）更彻底：边与站点双双静默。
`getattr(importlib, m)(...)`（`m = k`，`k = "import_module"`）与下标绑定
`d[j] = importlib.import_module`（`j = k`，`k = "im"`）同理。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-507，
ADR-504 同款常量表补名字链）——右值是已记录的字符串常量名时按快照语义
抄录当前值（`j = k`；多级链逐级抄录；解包 / `for` / `with` / 海象 /
带注解赋值目标走同一条 `_bind_assignment` funnel，同样记 / 清链式常量）。
抄录后的名字与字面量同款：首参 / 下标键 / getattr 成员名按记录值判定
（禁层目标走边规则、合法层与第三方目标 0 条、不再占登记位；相对形按调用方
所在包解析）。快照语义：源名后续重绑为别的字符串 / `del` 不影响已抄录的值
（`j = k` 后 `k = "backend.ports.x"`，`import_module(j)` 仍报禁层边）；
先用后定不传播（`j = k` 在 `k` 赋值之前，仍按非字面量站点收口）；
链自非常量（参数、调用结果）同样不传播。执行面同款名字链已由 ADR-508 收口（`check_dynamic_exec.py` 的 `_bind_name` 常量登记分支补名字链抄录，快照语义同款），运行时门禁不受影响（新形态在目标首次导入时都走
`find_spec`）。拼接 / 格式化产生的键自 ADR-509 起按折叠值传播（见下条）。

**历史**：2026-12-03 ADR-507 收口 ADR-504/506 的已知局限（探针：首参 /
成员名 / 下标键 / 双重嵌套经常量链 15 处旧站点（P6/P7 旧 0 条）新边 1 条、
合法层 / 第三方 / 成员名非导入 3 处旧站点新 0 条、不在口径内 2 处旧新均为
站点 1 条、链名重绑为第三方 1 处旧新均为 0 条；真实树新形态 0 处，登记表不用动）。

### ⚠️ 字符串常量拼接 / 格式化传播须按折叠值判定

**问题**：写 `k = "backend." + "integration.x"` 再调 `import_module(k)`，
静态门禁只报站点（目标不可见）——常量表只认直接字面量赋值与名字链，拼接
右值走“其余右值清除”分支，禁层边被降级为须登记的站点；`d["i" + "m"] (...)`
（`d["im"]` 已绑）更彻底：边与站点双双静默。`"%s" % "backend.integration.x"` /
`"{}.{}".format("backend.integration", "x")` / `f"{base}.x"` 同理。

**正确做法**：动态导入三分法（`scripts/check_layering.py`，ADR-509，共享
折叠器 `_fold_const_str`；扩展形态 ADR-511）——右值是静态可折叠字符串表达式时记折叠值
（`+` 拼接两边都可折叠、`%` 格式化模板与全部实参都可折叠（元组 / 单实参 / 字典映射同款）、
`.format()` 位置 / 关键字实参同款且转换 `!s` / `!r` / `!a` 与格式规约同款按 Python 语义求值、
f-string 全部段可折叠且转换与格式规约同款（嵌套规约递归折叠）、字符串重复 `"ab" * 2` /
`2 * "ab"` 一边是字符串、一边是整数字面量时），内联在首参 / 下标键 / 成员名处的同款表达式同样按折叠值
判定；折叠只取折叠时刻源名的当前值（快照语义同款：源名后续重绑 / `del` 不影响
已折叠的值，先用后定不传播）。单次折叠结果超过 4096 字符即不可折叠（防超大分配）。
折叠失败即不可见（超限重复 / `%` 字典缺键 / 非字符串键 / `**` 解包 / 关键字实参非常量 /
非法规约 / 重复次数非整数字面量 / 非常量实参 / 拼接非字符串 / `%` 实参数量不匹配），
按非字面量站点收口，不抛异常、不静默漏过。执行面同款扩展形态已由 ADR-512 收口；
运行时门禁不受影响（新形态在目标首次导入时都走 `find_spec`）。

**历史**：2026-12-03 ADR-509 收口 ADR-507/508 的已知局限（探针：拼接 /
格式化经常量 21 处旧站点（P16 旧 0 条）新边 1 条、合法层 / 第三方 / 成员名非导入
3 处旧站点新 0 条、不在口径内 8 处旧新均为站点 1 条；真实树新形态 0 处，
登记表不用动）；同日 ADR-511 收口 ADR-509/510 的已知局限——分层门禁字符串常量
折叠扩展形态（探针：扩展形态经常量 21 处旧站点（P5/P22 旧 0 条）新边 1 条、
新形态后非危险名 10 处旧站点新 0 条、不在口径内 7 处旧新均为站点 1 条；真实树
新形态 0 处，登记表不用动）。

### ⚠️ 生产代码动态执行调用（eval/exec/compile）须登记白名单

**问题**：在生产代码里顺手写 `eval(...)` / `exec(...)` /
`compile(...)`，分层门禁与运行时门禁都看不见——执行调用既不经过
import 路径（边规则与站点白名单都判不了），也不走 `find_spec`（运行时
守卫 finder 拦不到）；`getattr(builtins, "eval")(...)` 与
`__builtins__["exec"] (...)` 同理。CI 全绿但执行面已破。

**正确做法**：动态执行面门禁（`scripts/check_dynamic_exec.py`，ADR-499，口径扩展 ADR-500、ADR-501、ADR-502、ADR-508、ADR-510、ADR-512、ADR-513、ADR-515、ADR-518）——
裸名、``builtins`` 属性形、别名还原（`ev = eval` /
`from builtins import eval as ev`）、`getattr(builtins, "eval")`
即时调用形、`__builtins__` 下标 / 属性形一律报违规，调用点必须逐个
登记在 `DYNAMIC_EXEC_ALLOWLIST`（键：仓库根相对路径 + 包围函数限定名
+ 调用种类），未登记即违规。属性 / 下标绑定同样按绑定还原判定
（`self.ev = eval` 后 `self.ev(...)`、`d["ev"] = eval` 后 `d["ev"] (...)`、
链式 `ev2 = self.ev`、`getattr(self, "ev") (...)` 与
`self.g(builtins, "eval") (...)`；嵌套属性基同款（ADR-513：
`self.obj.ev = eval` 后 `self.obj.ev(...)`、`mod.holder.ev = eval` 后
`mod.holder.ev(...)`、`self.obj["ev"] = eval` 后 `self.obj["ev"] (...)`，
绑定键是（规范基路径，属性名 / 常量键）；路径上的对象被重绑时其路径之下的
深层绑定全部失效）；模块别名经属性 / 下标持有同款（ADR-515：
`self.b = builtins` 后 `self.b.eval(...)`、`d["b"] = builtins` 后
`d["b"].eval(...)` 按 `builtins.eval` 判定，链式 `ev = self.b.eval` 与
`getattr(self.b, "eval") (...)` 同款；下标调用形 `self.b["eval"] (...)`
仍按站点收口，种类 `subscript:eval` 不变）；模块别名经 getattr / 下标
间接取得同款（ADR-518：`getattr(self, "b").eval(...)` /
`getattr(getattr(self, "b"), "eval") (...)` /
`d["b"]["eval"] (...)` / `im = d["b"]["eval"]` /
`self.b["getattr"] (builtins, "eval") (...)` /
`d["b"]["getattr"] (...)` / `g = getattr(self, "b")` 后 `g.eval(...)`
同款按危险调用判定；`getattr(d, "b")` 不在口径内——getattr 读属性、
不是 dict 项；下标形的基本身是下标形自 ADR-518 起已收口，不再列入
不在口径内）；未绑定的下标字面量形 `d["eval"] (...)`
按站点收口，未绑定的属性形 `obj.eval(...)` 不管）；跨基名别名同样还原
（`h = self` 后 `h.ev(...)` / `h.ev = eval` / `d2 = d` 后 `d2["ev"] (...)` /
`getattr(h, "ev") (...)` 与本体同一规则判定，别名链传递还原；基名被重绑
时清掉该基的全部绑定与指向它的别名，正向引用保留）；Lambda / 函数定义
的参数名在各自作用域内遮蔽同名 builtin（裸名调用才遮蔽）。推导式目标名
同样遮蔽（`[eval(x) for eval in funcs]` 里的 `eval` 是循环变量，不报；
可迭代对象部分在外层作用域求值，照报）；双重嵌套 getattr 即时调用形
两层还原后同规则判定（`getattr(self, "g")(builtins, "eval") (...)`）；
字符串常量传播（`k = "eval"` 后 `d[k] (...)` / `getattr(builtins, k) (...)`
按 `"eval"` 判定，重绑清除）；字符串常量名字链（`j = k` 后 `j` 同样记为
常量，快照语义：源名后续重绑 / `del` 不影响已抄录的值，先用后定与链自非常量
不传播，自赋值 `k = k` 保留记录，ADR-508，ADR-507 同款抄录搬到执行面）；字符串常量拼接 / 格式化折叠传播（`k = "ev" + "al"` 后 `d[k] (...)` / `getattr(builtins, k) (...)` 按 `"eval"` 判定，`%` / `.format()` / f-string 同款，内联表达式同样折叠；折叠失败即不可见、不抛异常，ADR-510，ADR-509 同款折叠搬到执行面）。今天全仓只有沙箱 runner 的 `run_script`
内 `compile` + `exec` 两处（用户脚本执行入口，先经 script_safety AST
检查、再进独立子进程受限 globals 执行）。只判定“执行调用”，不判定
“取得引用”（`x = eval` 不调用不管）；`dialog.exec()`（Qt 方法）与
`re.compile(...)` 不管。改名 / 移位会使登记键失效而报违规，是有意的。
`__import__` / `import_module` 仍归分层门禁，两表登记键各自独立。

**历史**：2026-12-03 ADR-499 收口分层门禁链的执行面缺口（探针：7 种
执行形态改前全部 0 违规，改后逐一报且仅报 1 条；真实树恰好 2 处，
均为已登记的 runner 调用）；同日 ADR-500 收口 ADR-499 的已知局限
（探针：11 种属性 / 下标形态改前全部 0 违规、改后报 9 条，链式
`ev2 = h.ev` 与 `getattr(h, "ev") (...)` 两处跨基名不在口径内；
参数遮蔽 2 处误报改后放行；真实树新形态 0 处，登记表不用动）；同日
ADR-501 收口 ADR-500 的已知局限（探针：推导式目标遮蔽 8 处误报改后
放行、双重嵌套 getattr 3 处盲区改后逐一报 1 条、字符串常量传播 3 处
盲区改后逐一报 1 条；`for` / `with` / 海象目标遮蔽已由绑定收集覆盖；
真实树新形态 0 处，登记表不用动）；同日 ADR-502 收口 ADR-501 的已知
局限——跨基名别名还原（探针：12 处跨基名盲区改前全部 0 违规、改后逐一
报且仅报 1 条，`b = __builtins__` 后直接下标调用形的种类由
`subscript:eval` 精化为 `__builtins__['eval']`；重绑语义与正向引用
6 处新旧一致；真实树新形态 0 处，登记表不用动）；同日 ADR-508 收口
ADR-507 的已知局限——执行面字符串常量名字链传播（探针：下标键 /
成员名 / 绑定键 / 双重嵌套经常量链 16 处旧 0 新 1、不在口径内 3 处与
经链到非危险名 2 处旧新均为 0 条；真实树新形态 0 处，登记表不用动）；
同日 ADR-510 收口 ADR-509 的已知局限——执行面字符串常量拼接 /
格式化折叠传播（探针：拼接 / 格式化经常量 21 处旧 0 新 1、不在口径内
8 处与拼接后非危险名 3 处旧新均为 0 条；真实树新形态 0 处，登记表不用动）；
同日 ADR-511 收口 ADR-509/510 的已知局限——分层门禁字符串常量折叠扩展形态
（探针：扩展形态经常量 21 处旧站点（P5/P22 旧 0 条）新边 1 条、新形态后非危险名
10 处旧站点新 0 条、不在口径内 7 处旧新均为站点 1 条；真实树新形态 0 处，
登记表不用动）；同日 ADR-512 收口 ADR-510/511 的已知局限——执行面字符串常量
折叠扩展形态（探针：扩展形态经常量 21 处旧 0 条新 1 条、新形态后非危险名 10 处
与不在口径内 11 处旧新均为 0 条；真实树新形态 0 处，登记表不用动；分层与执行面
两条常量传播链至此全部闭合）；同日 ADR-513 收口 ADR-498/500/501/502/503/505/
506/507/508/510/511/512 的已知局限——执行面嵌套属性基（探针：嵌套属性基经常量
16 处旧 0 条新 1 条、重绑清除 7 处与非危险名 / 未绑定 2 处旧新均为 0 条、不在口径内
4 处旧新均为 0 条；真实树新形态 0 处，登记表不用动）；同日 ADR-514 收口
ADR-498/500/501/502/503/505/506/507/508/509/510/511/512/513 的已知局限——分层
门禁嵌套属性基（探针：嵌套属性基经常量 16 处旧 0 条新 1 条边违规、重绑清除 7 处
与非导入名 / 未绑定 2 处旧新均为 0 条、不在口径内 4 处旧新均为 0 条、非字面量首参
1 处旧 0 新站点、未解析嵌套下标形 1 处旧新均为站点 1 条；真实树新形态 0 处，登记表
不用动；分层与执行面两条门禁链至此全部闭合）；同日 ADR-515 收口
ADR-513 的已知局限——执行面模块别名经属性 / 下标持有（探针：模块别名经常量
18 处旧 0 条新 1 条、属性→名字链 1 处旧新均为 1 条、重绑清除 / 放行 9 处与
不在口径内 4 处旧新均为 0 条、下标调用形 1 处旧新均为 1 条且种类不变；
真实树新形态 0 处，登记表不用动）；同日 ADR-516 收口 ADR-515 的已知局限——
分层门禁模块别名经属性 / 下标持有（探针：模块别名经常量 18 处旧 0 条边 + 1 条
站点（链式名字 / getattr 经模块别名形旧 0 条）、新 1 条边违规、属性→名字链 1 处
旧新均为 1 条边违规、合法层 / 第三方 2 处旧 1 条站点、新 0 条、重绑清除 6 处与
未绑定 / 非模块绑定 2 处旧新均为边 0 条、站点 1 条、不在口径内 6 处新旧一致；
真实树新形态 0 处，登记表不用动；遗留链收口：478→…→515→516）；同日 ADR-517 收口
ADR-516 的已知局限——分层门禁模块别名经 getattr / 下标间接取得（探针：模块别名
经 getattr 取得 9 处旧 0 条边（双重嵌套经模块别名形旧 0 条）、下标基下标形 5 处
旧 0 条边（名字形旧 0 条）、下标形 getattr 5 处旧 0 条，新逐一报 1 条边违规、
站点 0 条；合法层 / 第三方 2 处旧 1 条站点、新 0 条；重绑清除 / 未绑定 5 处与
非字面量首参 2 处旧新均为边 0 条、站点 1 条；不在口径内 6 处新旧一致；先用后定
1 处旧 0 条边 + 1 条站点、新 1 条边违规——与既有属性 / 名字绑定同款文件内可见；
真实树新形态 0 处，登记表不用动；执行面同款间接取得形态是下一轮候选；
遗留链收口：478→…→516→517）；同日 ADR-518 收口 ADR-517 的已知局限——
执行面模块别名经 getattr / 下标间接取得（探针：模块别名经 getattr 取得
9 处旧 0 条新 1 条、下标基下标形 5 处旧 0 条（名字形旧 1 条）新 1 条、
下标形 getattr 5 处旧 0 条新 1 条；非危险成员 3 处与重绑清除 7 处旧新均为
0 条；不在口径内 6 处新旧一致；先用后定 1 处旧 0 条新 1 条；回归锁定 2 处
（危险函数本身旧新均为 1 条、import 别名旧 0 条新 1 条）；真实树新形态
0 处，登记表不用动；两条门禁链至此全部闭合；遗留链收口：478→…→517→518）。

### ⚠️ QML 的 Connections 里不能引用 Window.window 等 Item 附加属性

**问题**：`Connections { onXxx: { if (Window.window && Window.window.appNotificationManager) ... } }`
类型检查完全合法（qmllint 抓不到），但 `Connections` 不是 `Item`，词法作用域里没有
`Window` 附加属性——运行时**每次信号分发**都报一条 `TypeError: Cannot read property
'xxx' of null`。实测一轮打字刷出 986 条同位置警告。

**正确做法**：页面内收敛一个辅助函数，函数体在 Item 作用域内解析：

```qml
// 页面根 Item 内定义（此时 Window.window 可解析）
function _notify(level, text, duration) {
    if (Window.window && Window.window.appNotificationManager)
        Window.window.appNotificationManager.show(level, "", text, duration)
}
// Connections 里只调 _notify(...)
```

**历史**：2026-10-15 由 ui_probe 场景验收发现，规则已固化为静态门禁
（`tools/ui_probe/lint.py` + `tests/ui_probe/test_scenario.py`）。

### ⚠️ ToolTip 挂在 MouseArea 下面会吞掉点击

**问题**：条目行悬停提示 `ToolTip` 挂在 `MouseArea` 下面、`visible` 绑
`rowMouse.containsMouse`，结果条目点不中——`onClicked` 拿不到松开事件
（实测 `app-open-library` 场景「该行高亮」失败；去掉 ToolTip 即恢复）。

**原因**：`MouseArea.containsMouse` 在按下时也会置真，提示弹窗在按下与松开
之间弹出来，吞掉松开事件。

**正确做法**：提示挂在行根 Rectangle 上，可见条件改走 `HoverHandler`
（只跟鼠标移动，合成点击不触发它；标题/新鲜度徽章的悬停提示同款）。
静态测试锁死：`ToolTip` 不在 `rowMouse` 块内，可见条件含 `rowHover.hovered`。

**历史**：2026-11-16 HCI H10（ADR-434）由 ui_probe 场景验收发现。

### ⚠️ RinUI Dialog 的内容在对象树里出现 3 份，`count` 断言会数出 3 倍

**问题**：`HubRegistryDiscoveryDialog` 的内容在 ui_probe 对象树里有 3 个
副本（popup 内一份 + 两个布局容器），骨架 `Repeater model: 3` 的灰条
`count` 数出 9 而不是 3。

**正确做法**：对话框内的条目个数不断言 `count`，改取第 n 个（`index: 2`
证明 3 根在位）；个数本身由静态契约测试锁死（`Repeater model: 3`）。
数据类断言仍可走对话框根的数据属性（H5 的 `_visibleHubs` 同款）。

**历史**：2026-11-16 HCI H11（ADR-435）由 ui_probe 快照核实。

### ⚠️ QQC.ScrollView 没有 `contentY` 属性，`setProperty` 会静默造一个假属性

**问题**：想用代码把 `QQC.ScrollView` 滚到底，对它 `setProperty("contentY", 49)`——
不报错，读回也是 49，但内容坐标一动不动（实测 License 行场景 y 恒为 559）。
Qt 对不存在的属性 `setProperty` 会静默创建一个不起作用的动态属性。

**正确做法**：滚动走 ScrollView 内部的 Flickable——按 `contentY` / `contentHeight`
找 Flickable 祖先再设它的 `contentY`，`Driver.scroll_into_view()` 同款做法
（滚到底后 License 行 y 559 → 510，截图随之变化）。

**历史**：2026-11-23 ADR-443 由真机离屏探针核实。

### ⚠️ 零尺寸 Item 做 Frame（Control）的直接子项会塌掉 implicitHeight

**问题**：在 `Frame` 内、ColumnLayout 之前放一个 0 尺寸非可视 `Item`
（只持有一个 `currentIndex` 的选型模型），结果 Frame 的 `implicitHeight`
从 252 塌到 32（只剩上下 padding 各 16），RinUI Frame 的 `clip: true`
把标题行文字下半与整张 180px 高的趋势图全部裁掉——标题行只剩上半截
字、图表区空白、卡片变矮。对象树几何全对（条目间距、宽度、高度、
contentX 全部正常），静态测试与场景断言全过，只有截图能抓到。

**原因**：Control 的 implicit 内容尺寸由其内容子项推导，0 尺寸子项排在
布局之前会把推导值带偏；塌掉的高度再经 `clip: true` 静默裁剪，不报
任何警告与绑定环。

**正确做法**：非可视持有者放进 ColumnLayout 做第一个子项、加
`visible: false`（布局按文档行为忽略不可见项，不占高度、不吃 spacing）；
静态测试锁死该放法（持有者在 ColumnLayout 内、RowLayout 之前，且
`visible: false`）。不要把它做成 Control 的直接子项，也不要依赖
“0 尺寸就不占布局”的直觉。

**历史**：2026-11-24 ADR-468 由 ui_probe 截图复核发现并修复（探针实测：
塌后 ColumnLayout 高 0、Frame 高 32；去掉该 Item 后恢复 220/252）。

### ⚠️ 组件模式下 Dialog 打不开，内容布局不解算

**问题**：离屏组件模式加载 `SourceInfoDialog.qml` 时，对话框从未打开——
滚动区内层列 effective `visible` 恒 False、`contentHeight` 恒为默认值
132，注入 `_repo` / `_status` / 权利字段后也不增长。组件场景里断言
`contentHeight` 增长恒失败，看着像“滚动区没接线”，其实是布局根本没跑。

**正确做法**：几何增长只由真机离屏探针（开真实对话框）的 before/after 对照
证明；组件场景只断言滚动区结构接线（在位、`clip` 真、内容已接线）与按钮使能，
`visible` 不断言（ADR-442 同款处理）。

**历史**：2026-11-23 ADR-443 由组件模式探针核实。

### ⚠️ 对话框对象挂在 QQuickWindow 下，不在 contentItem 树里

**问题**：真机离屏下 `Driver.find` 从 `window.contentItem()` 出发，定位
不到闭合对话框的对象本身（`discoveryDialog` 的 `QObject` 父级是窗口，
不是页面）；只能定位到其内容（标题文本等可达）。

**正确做法**：开对话框走真实点击链（H10 对话框截图同款）；需要直接操作
对话框对象时（如定格 `_loading` 抓骨架），用
`topLevelWindow.findChildren(QObject, "discoveryDialog")` 取对象再
`setProperty`，不要指望 `Driver.find` / `set_prop` 能定位到它。

**历史**：2026-11-16 HCI H11（ADR-435）由截图流程核实。

### ⚠️ 场景关窗同步点不能用框外元素 `visible`，按键要声明收件人

**问题**：`app-settings-login-entry` Esc 关登录对话框后等「登录按钮
`visible: true`」——按钮在对话框打开期间也为真，等待立即成立，紧跟的
点击/Enter 与未落定的遮罩、关窗焦点恢复竞态。本地全过，CI 三平台红
（Enter 没进 AI 地址字段，Bridge 没收到新值）。

**正确做法**：关窗等对话框内容消失（带 `timeout_ms` 的
`assert exists: false`，框内字段/确认文本）；关键按键用 `key.find`
声明收件人（引擎先聚焦并核实 `activeFocus` 再发键），Tab/Esc 等测
焦点链本身的按键不带 `find`。静态守卫：
`tests/test_ui_probe_scenario_sync_adr726.py`。

**历史**：2026-12-13 ADR-726 由 PR #55 CI 红定位。

### ⚠️ 场景 click/type 不核实落点就是假成功，childAt 几何命中不能判覆盖

**问题**：`click` 目标被未落定遮罩盖住、不可见或已禁用时事件照发、
步骤照 pass（ADR-726 的 CI 红即此类）；`type` 聚焦后不读回
`activeFocus`，文本可静默打进别的字段；`type`/`call` 的 `expect`
一次性求值与 `assert` 轮询口径不一。

**正确做法**：引擎发送前核实（ADR-727）——click 查可见 + 使能 +
命中（最顶层吃左键项须是目标/其子孙/其祖先，同级 MouseArea 合法
覆盖须步骤声明 `allow_unreachable` 且数量守卫钉死）；type app 模式
核实 `activeFocus`；type/call expect 轮询。判覆盖不能用 `childAt`：
RinUI ShaderEffectSource 背景层盖满窗口却不吃鼠标，几何命中全是
误报，要按 `acceptedMouseButtons` 找真正吃点击的项。静态守卫：
`tests/test_ui_probe_click_hit_adr727.py`。

**历史**：2026-12-13 ADR-727 延续 ADR-726 假成功审计实测。

### ⚠️ 「隔离标记存在」不等于「环境已改写」

**问题**：`tools/ui_probe/env.py` 用 `UI_PROBE_HOME` 标记"本进程已在沙箱内"。
但标记只是标记——如果只把它设进子进程 env，而没有同时改写 `HOME` 与四个
`XDG_*`，子进程依然读得到桌面会话预置的 `XDG_DATA_HOME`，照样往用户真实目录写。

真实事故：`enter_sandbox()` 的复用分支见到标记就直接返回、不套覆盖，
而 `run_scenario_isolated()` 恰好只设了标记——app 场景全在污染真实数据，
而所有隔离门禁都是绿的（报告里的 home 字段确实指向沙箱，只是没被用上）。

**正确做法**：复用分支与新建分支必须走同一套 `apply_env_overrides()`；
派生进程环境一律用 `isolated_env(home)`，不要手工挑几个变量设。

```python
# 错：只给标记
env["UI_PROBE_HOME"] = str(home)
# 对：整套覆盖（HOME + 四个 XDG + 关 QML 磁盘缓存 + 标记）
env = isolated_env(home)
```

**历史**：2026-10-15 第二次修复，回归门禁
`tests/ui_probe/test_isolation.py`（含"子进程 env 内容"断言）。

### ⚠️ QML 绑定的依赖不能经由 `.pragma library` 的函数指针读取

**问题**：把一个回调存进 `.pragma library` JS 文件的模块级 `var`，再让某个属性的绑定
通过它间接读 QML 属性——绑定求值时读不到那个 QML 属性，依赖表是空的，之后它怎么变
都不会重新求值。载文中心曾是这个形状：

```qml
property bool readyForLoad: canLoad() && ...          // 绑定
function canLoad() { return SrcBehav.customTextLen() > 0 }   // 间接一层
// TextSourceBehaviors.js（.pragma library）：customTextLen() → _customTextLenFn()
```

结果：自定义文本敲完 40 字，「载入跟打」按钮**依然是灰的**，只有切走再切回来（扰动
`currentSource`）才刷新。看着像"按钮逻辑写错了"，其实是绑定没订阅上。

**正确做法**：让绑定链上的每一环都直接读 QML 属性，不要绕 JS 库的函数指针：

```qml
readonly property int customTextLength: textLoadPanel ? textLoadPanel.contentLength : 0
function canLoad() { if (currentSource === "custom") return customTextLength > 0 ... }
```

**历史**：2026-10-15 由 `app-slice-progression` 场景发现并修复，该场景在"敲完文本立刻
断言按钮可点"处锁死回归。

### ⚠️ 隔离 HOME 时不要忘了 XDG_*

**问题**：测试/自动化里 `HOME=临时目录` 并不隔离用户数据。桌面会话普遍导出
`XDG_CONFIG_HOME` / `XDG_DATA_HOME` / `XDG_CACHE_HOME`，Qt 与 platformdirs 优先读它们，
于是配置文件、打字历史、字频库照旧写进用户真实目录（本机实测污染过
`~/.local/share/typetype/typing_history.json`）。

**正确做法**：一起重定向四个目录，并顺手关掉 QML 磁盘缓存（否则一次运行吐几十个
`.qmlc`，还可能用陈旧缓存掩盖真实的编译错误）：

```python
env["HOME"] = str(home)
env["XDG_CONFIG_HOME"] = str(home / ".config")
env["XDG_DATA_HOME"] = str(home / ".local" / "share")
env["XDG_CACHE_HOME"] = str(home / ".cache")
env["XDG_STATE_HOME"] = str(home / ".local" / "state")
env["QML_DISABLE_DISK_CACHE"] = "1"
```

**历史**：2026-10-15 修复，回归门禁见 `tests/ui_probe/test_isolation.py`。

### ⚠️ TypingService.clear() 不要清零 char_count 和 wrong_char_count

**问题**：在 `clear()` 中清零 `char_count` 和 `wrong_char_count` 会导致删除时出现负数位置错误。

**原因**：QML `onTextChanged` 是异步的。`clear()` 中提前清零时，未完成的 `onTextChanged` 事件会以 `char_count=0` 计算出负数 `beginPos`。

**正确做法**：在 `set_total_chars()` 中清零，而非 `clear()`：

```python
def clear(self) -> None:
    self._state.session_stat.time = 0.0
    self._state.session_stat.key_stroke_count = 0
    # ❌ 不要清零 char_count / wrong_char_count
    self._state.session_stat.date = ""
    self._state.last_commit_time_ms = 0.0

def set_total_chars(self, total: int) -> None:
    self._state.total_chars = total
    self._state.session_stat.char_count = 0      # ✅ 这里清零
    self._state.session_stat.wrong_char_count = 0  # ✅ 这里清零
```

**历史**：2026-03-21 架构重构中首次出现。

### ⚠️ handle_committed_text 删除字符时的逻辑顺序

**正确顺序**：先处理 `s` → 更新 `char_count` → 最后清除被删除位置。

先更新 `char_count` 再处理 `s` 会导致使用更新后的值计算错误位置。

### ⚠️ 单实例页面切换时必须重置 appBridge 瞬态状态

**问题**：NavigationView 单实例模式下，页面切换后 `appBridge` 的瞬态状态（如 `textId`）仍保留上一次的值。

**修复**：在 `onActiveChanged` 中重置：

```qml
onActiveChanged: {
    if (active && appBridge) {
        appBridge.setTextTitle(appBridge.defaultTextTitle);
        appBridge.setTextId(0);  // 重置，强制重新载文
    }
}
```

### ⚠️ 领域模型不应承载 UI 路由概念

`SessionStat` 不应包含 `text_source_key`。来源标识是 UI 路由概念，不应污染领域层。

**历史**：2026-04-13 重构中删除。

### ⚠️ 所有文本加载和文件会话构建必须走 Worker

**问题**：本地文本加载曾在主线程同步执行导致 UI 阻塞（旧实现隐含同步 HTTP 回查）。2026-08-18 审计又发现本地长文虽使用 `FileSegmentProvider`，但路径解析、字数统计、索引和首段构建仍由 `Bridge.startFileTextSession()` 同步执行。

**正确做法**：所有加载统一走 Worker。普通本地文本和预览由 `TextAdapter` Worker 读取；本地长文先在 Worker 中构建未挂接的 `TextSessionUseCase`，主线程仅在请求仍有效时 `attachTextSession()` 并更新 UI。`Bridge.startFileTextSession()` 是兼容入口，不得从 QML 或 GUI 线程载文路径调用。现本地载文已无 text_id 回查，OTT 订阅走 `RegistryAdapter` Worker。

**历史**：2026-04-16 发现，2026-04-19 拆分为两阶段；2026-08-18 修复本地长文 FileSession 漏网同步 I/O。

### ⚠️ 载文异步结果必须验证完整请求身份

**问题**：仅靠 Adapter 的局部 generation 无法防止跨来源切换或同一文章/词库重新选择同一片时的迟到结果覆盖当前会话。仅比较来源、标识、片号也不足以区分同一意图的重复发起。

**正确做法**：由 `TextLoadCoordinator` 创建不可变 `TextSessionRequest`（`generation`、来源、标识、片号、片大小）。每个会话结果在 Bridge 落地前都必须验证完整 request；来源切换、退出分片、普通载文和新请求必须先使旧 request 失效。Worker 可以继续执行，但不得 `attachTextSession()`、发 `textLoaded` 或清理新请求状态。

**历史**：2026-08-18 前端与载文架构审计。

### ⚠️ QThreadPool 提交后必须持有 worker 的 Python 引用直到 finished

**问题**：`QRunnable` 交给 `QThreadPool.start()` 后，若 Python wrapper（连同它的 `WorkerSignals` QObject）被 GC，跨线程排队的 `succeeded`/`failed` 信号会随机丢失——实测表现：第一个槽（更新列表）已执行，第二个槽（清除刷新动画标记）不再执行，**组头刷新转圈永不停止**；只有单发超时定时器到点才清状态。

**正确做法**：适配器持有一个进行中 worker 集合（`setAutoDelete(False)` + `_active_workers.add(worker)`），`worker.signals.finished` 连接释放（`discard`）。`RegistryAdapter` 已按此统一 `_start_worker()`；不要再把「报告结果」和「清理状态」拆成同一信号的两个连接来赌 PySide6 的分发顺序——要么合并在一个槽里 `try/finally` 清理，要么只依赖 `finished` 兜底。跨线程信号回归测试见 `tests/test_worker_signal_delivery.py`（必须用真实 `QThreadPool`，`DummyThreadPool` 同步跑测不出）。

**历史**：2026-08-15 修复开源文库源级刷新「文本已更新但动画永转」。

### ⚠️ 测试里建 QCoreApplication 会毒化全量进程的剪贴板

**问题**：测试文件里 `_ensure_app()` 建了纯 `QCoreApplication`，全量按字母序它最先跑，单例一旦建成 core 应用，后继所有测试共用它——`QGuiApplication.clipboard()` 此时返回非空 `QClipboard`，但 `setText()` 直接段错误（offscreen 平台没有 core 应用的剪贴板集成，Qt 不设防）。实测：全量两次都在 `test_backend.py::TestBridgeSpecialPlatform::test_wenlai_load_preserves_active_state_for_adjacent_segments` 的 `bridge._copy_text_to_clipboard` 里崩（exit 139），该测试单跑通过；最小复现：`QCoreApplication` + `clipboard().setText()` 即崩，`QGuiApplication` 下正常。

**正确做法**：测试里需要应用实例时建 `QGuiApplication`（QCoreApplication 的超集，offscreen 下剪贴板可用），已有实例时沿用不重建。不要建裸 `QCoreApplication`——它静默地让 `QGuiApplication.instance()` 非空（返回 core 实例本身），守卫 `if QGuiApplication.instance() is None` 拦不住，`if clipboard:` 也拦不住（非空但不可用）。

**历史**：2026-11-24 ADR-459 新测试触发，修为 QGuiApplication 后全量恢复。

### ⚠️ rule/script 源的「网络失败」必须返回 None，不能返回 []

**问题**：`_RuleClient`/`_ScriptClient` 曾把解释器/沙箱的任何失败折叠成 `[]`，federation 据此把断网源记为「成功但 0 条」——刷新全部时明明所有动态源都抓取失败，`last_refresh_failed` 却只统计到异常路径，UI 不会给出「刷新失败，当前是缓存快照」的明确反馈。

**正确做法**：
- `OttRuleInterpreter.list_entries()` 在「一条都没抓到且请求失败/域名解析失败」时返回 `None`；规则配置非法/主动跳过/成功但 0 条仍返回 `[]`。
- `ScriptSandbox.execute_strict()` 区分执行层失败（`None`：非零退出/超时/非法输出）与成功但空（`[]`）；`execute()` 保持旧的折叠兼容契约。
- `_RuleClient`/`_ScriptClient` 把 `None` 透传为源不可用，federation 计入 `last_list_failed`，上层据此明确报错。

**历史**：2026-08-15 修复断网刷新反馈。

### ⚠️ 沙箱脚本失败日志只取最后一行摘要

**问题**：脚本子进程非零退出时把 stderr 最后 5 行原样打进 WARNING，DNS 失败场景会把整段 Python traceback 落盘，看起来像客户端自身崩溃。

**正确做法**：只取 stderr 最后一行（异常摘要）并截断到 400 字符，单行日志 `[ScriptSandbox] 脚本退出码 N: httpx.ConnectError: ...`。需要完整 traceback 时再开 debug 或离线跑 `scripts/debug_rule.py`。

**历史**：2026-08-15。

### ⚠️ RinUI ContextMenu height 不能用 enter transition 动画

首次打开时 `ListView` 未完成布局，`implicitHeight` 为 0，导致动画到 ~6px 后缩回。

**正确做法**：`Behavior on height` + `enter` 只动画 opacity。

### ⚠️ RinUI ComboBox onActivated 不触发

使用 `textRole`/`valueRole` 时 `onActivated` 不触发。改用 `onCurrentIndexChanged` + 去重守卫。

### ⚠️ 清空 UpperPane 文本前必须先重置光标位置

分片载文模式下，清空前调用 `upperPane.setCursorAndScroll(0, false)`，防止 `QTextCursor::setPosition` 越界警告。

### ⚠️ 分片达标次数在片段切换时必须归零

进入片段时从 0 开始，片段内重打累加，离开时归零。同一片段重打时保留达标次数。

### ⚠️ RuntimeConfig 是 config.json 的唯一序列化者

**问题**：`config.json` 曾被四方无协调写入（RuntimeConfig、RinUI AppUIConfigManager、font_config.json 桥、用户手工编辑），存在 lost-update 风险。

**现状**（2026-07-04 重构 + 2026-08-13 v2 收口后）：
- `RuntimeConfig._save_to_file()` 以 `_to_dict()` 为基全量写入，合并未知字段（前向兼容）
- 写入时加文件锁防止并发冲突（`_lock_file_exclusive` 双路，ADR-650）
- `ui` 字段已成为 `RuntimeConfig` 的一等公民，通过 `update_ui_config()` 写入
- `font_config.json` 已并入 v1 → v2 一次性迁移：`reader_font_path` 折叠进 `config.json` 的 `ui.reader_font_path`（旧文件保留不删），不再是独立的运行期迁移点

**已知限制**：
- RinUI `AppUIConfigManager` 仍直接读写 config.json 的 `ui` 字段（RinUI 框架内部机制），与 RuntimeConfig 的 `_save_to_file` 存在理论上的并发窗口，但 Python 单线程模型中风险极低

**正确做法**：
- 增加配置字段 → 加在 Config dataclass 上 + `_from_dict` + `_to_dict`，不要绕开 RuntimeConfig
- 修改 UI 配置 → 通过 `runtime_config.update_ui_config(key=value)`，不要直接写文件
- 新子配置 → 遵循 `WenlaiConfig / AiConfig / OttConfig / UpdateConfig` 模式：`@dataclass` + `__post_init__` 范围校验 + `_from_dict` 负责 JSON 类型转换

**历史**：2026-07-04 多相位重构；2026-08-13 v2 schema 收口（ADR-013）。

### ⚠️ OTT Repo 控制面订阅统一走 `source_repos`（`registry.primary_url` 已删除）

**问题**：ADR-010 落地后，客户端多 authority 订阅统一走 `RuntimeConfig.source_repos`（`SourceReposConfig`）。旧 `registry.primary_url` / `mirror_url` 曾作为兼容标识保留，现随 ADR-013 v2 schema **整体删除**——配置段中不再存在这两个字段，单实例 OTT 数据面（`OttTextProvider` / `RegistryTextProvider` / `registry_index.json` fallback）一并移除，OTT 只走 `source_repos` 联邦。

**现状**：
- `SourceReposConfig` 是一组 `SourceRepoEntry`（url / enabled / trust_state / pinned_pubkey / refresh_ttl_seconds / etag / added_at / last_snapshot_hash）
- 旧 `registry.primary_url` 仅在 v1 → v2 迁移中按等价订阅保留（已存在 `source_repos` 时不重复）；`base_url`/`api_timeout` 直接丢弃
- 订阅增删改通过 `RuntimeConfig.add_source_repo / remove_source_repo / set_source_repo_enabled / set_source_repo_trust`，不要直接操作 `source_repos.repos` 列表
- manifest 拉取与缓存在 `RepoManifestCache`（TTL/stale-while-revalidate/原子写/后台刷新，复用 OTT Core v1 缓存决策树）
- 联邦聚合在 `OttFederationProvider`：按 authority 命名空间隔离，同 authority 多镜像按 priority + 健康度指数退避 failover

**正确做法**：
- 新增订阅 → `runtime_config.add_source_repo(url)`
- 扩展 manifest 能力 → 改 `validate_repo_manifest()` + `SourceRepoEntry`，遵循 OTT Repo v1 草案
- 消费订阅列表 → 通过 `RegistryAdapter`（Worker 异步），不要在主线程拉取 manifest
- 新子配置字段 → 加在 `SourceRepoEntry` + `_parse_source_repos` + `_to_dict`，保持 RuntimeConfig 为唯一序列化者

**历史**：2026-07-26 Phase 1 落地（ADR-010）；2026-08-13 `primary_url`/`mirror_url` 随 ADR-013 v2 schema 删除。

### ⚠️ TextSource 已收敛为 v2 纯本地模型（Loader/LeaderboardMode 已删除）

**问题**：旧的 `SourceType` 枚举与 `Loader`/`LeaderboardMode` 二维模型曾把"加载方式"和"排行榜行为"耦合在一起，且随 typetype-server 移除全部失效。

**现状**（2026-08-13 ADR-013 收口后）：
- `Loader` 收敛为仅 `LOCAL_FILE`，`LeaderboardMode` 枚举整体删除；`TextSourceEntry` 简化为 `{key, label, local_path}`，全部为本地文件
- OTT 订阅不再进 `text_sources`：源仓库条目统一在 `source_repos`，由 `RegistryAdapter` 聚合到载文中心「开源文库」标签
- 旧 `source_type` / `has_ranking` / `loader` / `leaderboard_mode` 迁移分支随 v1 → v2 迁移一并删除

**正确做法**：
- 添加本地文本 → 在 `config.json` `text_sources` 加条目（`{label, local_path}`），或走设置页本地文本导入
- 添加远程文本 → 订阅 OTT Repo 源仓库，或新增独立 Provider 栈（参考晴发文）；不要改 `text_sources` 结构
- `TextSourceEntry.is_local` 属性恒为 `True`，不要依赖 loader 判断

**历史**：2026-07-04 重构引入二维模型；2026-08-13 随 ADR-013 删除。

### ⚠️ 开源文库缓存层必须读缓存，禁止直打网络

**问题**：开源文库 provider 的 `_cache_dir` 曾长期只创建不读写，所有请求直打网络，弱网/离线即崩（`cache_ttl_seconds` 是死字段，`cache_dir` 创建但无读写）。

**现状**（Phase 1a/1b 实现，2026-08-13 移至 `OttCachedFetcher`）：
- `OttCachedFetcher.fetch_json_with_cache()` 实现缓存决策树：cache hit → stale-while-revalidate → cache miss → 网络成功写缓存 → 离线兜底（`read_cache`/`write_cache`/`is_cache_expired`/`cache_path`）
- 基于文件 mtime + `ott.cache_ttl_seconds`（默认 3600s）判断过期
- 原子写：tmp + `Path.replace`，全方法 `try/except OSError` 兜底
- 后台刷新：`AsyncExecutor` + `threading.Lock` 去重防重复刷新
- 旧 `OttTextProvider` 已删除，缓存实现在 `integration/ott_cached_fetcher.py`，由联邦/规则/脚本客户端复用
- **智能路由选路（2026-08-15，取代固定降级）**：`integration/smart_router.py` 的 `SmartRouteSelector` 按**实时延迟与连通性**在候选路径间选路——候选 = 原始地址 → jsDelivr（`to_jsdelivr_url`）→ `ott.route_mirrors` 前缀镜像（如 ghproxy 形态）→ 调用方显式镜像（manifest mirrors / instance mirror_url），纯动态派生不硬编码。短超时（2s）并发探测 + TTL 缓存（`ott.route_probe_ttl_seconds` 默认 300s）+ 失败指数退避冷却（30s→300s 封顶）+ 真实请求回写（延迟 EWMA，被动观测与主动探测同表）。container 装配时注入 `RepoManifestCache` / `OttFederationProvider`（再传给 `OttCachedFetcher` / `ScriptCache`）；`router=None` 时各模块保持固定 failover（兼容测试/旧调用）。file:// 不路由
- **force 参数（2026-08-14）**：`fetch_json_with_cache(..., force=True)` / `fetch_text_with_cache(..., force=True)` 绕过缓存读、直接拉取并写回——手动刷新不得被 TTL 缓存拦截（失败时返回 None，不读旧缓存）

**正确做法**：
- 修改 Registry 相关逻辑 → 通过 `fetch_json_with_cache()` / `fetch_text_with_cache()` 走缓存层，不要绕过 `read_cache`/`write_cache`
- 新增缓存路径 → 复用 `cache_path(cache_key)` 统一文件布局
- 缓存写入失败/读取失败 → 静默返回 None，不要阻塞主流程
- 网络请求选路 → 通过 `SmartRouteSelector.ordered_candidates()` + `record()`，不要在调用方手工造固定降级链；**共享 httpx client 不可跨线程并发**（探测用独立短生命周期 client，`ThreadPoolExecutor` 并发）
- 新增镜像形态 → 加进 `ott.route_mirrors`（前缀 + 完整 URL，仅 http(s)），不硬编码域名列表
- 探测结果缓存 → TTL 内直接复用排序，别每请求都全量探测；探测失败静默退化派生顺序，绝不外抛

**历史**：2026-07-05 Phase 1a/1b 实现，ADR-008 §决策；2026-08-13 随 `OttTextProvider` 删除迁移到 `OttCachedFetcher`（ADR-013）；2026-08-14 jsDelivr 降级统一 + force 参数；2026-08-15 智能路由取代固定降级（修复「刷新一直转圈直到 45s 硬超时」）。

### ⚠️ typetype 只能依赖 OTT 只读协议，不能把 `/api/entries` 当标准路径

**问题**：OTT adapter 的 `/api` 同时承载管理、脚本、删除、调度等私有能力。把 `/api/entries` 作为 typetype 标准客户端 fallback 会重新耦合管理面和只读分发面，并让大文本退化成全量正文分发。

**现状**（ADR-009 首轮落地 + 2026-08-13 ADR-013 收口后）：
- OTT 标准客户端边界是 `/ott/v1` Service Profile 或 Static Profile
- 目录/条目读取由 `OttFederationProvider` 统一承担（按 `source_repos` 订阅联邦聚合），优先读 `/ott/v1/sources`、`/ott/v1/entries`，再 fallback 到 Static Profile
- 旧 `OttTextProvider` / `RegistryTextProvider` / `registry_index.json` 单实例数据面与 legacy fallback 已整体删除（ADR-013）
- inline OTT 条目通过联邦路径 `loadFederatedInlineEntry(authority, entry_id, revision_id, title, sliceOptions)` 显式加载，不靠 `entry_id` 前缀猜测；默认全文，开启载文中心分片时必须传 `sliceOptions.slice_size`、`start_slice` 和可选 `restored_progress`，由 Bridge 复用 `setupSliceMode` 在已取得正文上本地切分
- segmented OTT 条目通过 `OttSegmentProvider` 接入通用分片管线，进度 key 为 `ott:{authority}:{entry_id}@{revision_id}`
- `OttClient` 负责 Service Profile / Static Profile 读取顺序（manifest `endpoints[].profile` 显式声明时尊重声明、只探测对应 profile）；缓存复用 `OttCachedFetcher`

**正确做法**：
- 新增 OTT 客户端能力 → 先扩展 `/ott/v1` 或 Static Profile，再改 typetype
- 管理/脚本能力 → 留在 adapter Admin Profile `/ott-admin/v1`（旧 `/api` 仅兼容），typetype 只读客户端不要依赖
- 大文本 → 使用服务端定义 segment；不要在 typetype 侧拉完整正文再自行切片

**历史**：2026-07-10 ADR-009 首轮实现；2026-07-12 完成 `OttTextProvider` 命名迁移与 OTT adapter `/ott-admin/v1` 管理面拆分；2026-07-13 完成 source catalog、schema/validator、兼容测试包收口；2026-08-13 `OttTextProvider`/`registry_text_provider` 删除（ADR-013）。

### ⚠️ 晴发文（Wenlai）不得 CI 化，必须保持即时拉取

**问题**：在评估「Registry/CI 化」提案时，曾误判晴发文（`wenlai_provider.py`）也适用。实际上晴发文是即时交互 API（`/api/texts/random` 每次返回不同内容），CI 化会破坏 random 语义且违反账号模型（CI 持账号 = 账号共享）。

**现状**（保持现状不动）：
- 独立 Port：`ports/wenlai_provider.py`
- 独立 Gateway/Adapter/UseCase：`wenlai_provider.py` → `wenlai_gateway.py` → `load_wenlai_text_usecase.py`
- 走 Worker：`presentation/adapters/wenlai_adapter.py` 已用 `_run_worker()`
- token 存储：`integration/secure_token_store.py`

**正确做法**：
- 晴发文是第 3 层（即时拉取）的参照实现，保持不动
- 未来若有第 2 个带认证的实时源，再抽象 `AuthenticatedRemoteProvider` Port（YAGNI）
- 不得将晴发文纳入 OTT Repo 订阅体系或 `TextSourceConfig.sources`

**历史**：2026-07-05 ADR-008 §4.1 决策。

### ⚠️ L1 规则解释器必须保持无图灵完备性

**问题**：OTT Repo `ott-rule` 允许 repo 维护者在 manifest 中内联声明式抓取规则。如果解释器设计不当，可能引入任意代码执行面，破坏"客户端从网络订阅的一切内容均无任意代码执行"的不变式。

**现状**（2026-07-27 实现）：
- 解释器：`src/backend/integration/ott_rule_interpreter.py`（`OttRuleInterpreter`）
- `extract` 仅限 JSON path（`$.a.b`）、命名正则（`(?P<name>...)`）、CSS 选择器三选一
- `transform` 仅限 `trim` / `replace` / `truncate` 固定管道
- `request.url` 仅允许公网 http(s)；禁 `file:`、环回、私有地址（`validate_url()`）
- 单次 fetch ≤ 1 MB；总条目 ≤ 1000；max_pages 硬限制 20
- 调试工具：`scripts/debug_rule.py`（离线 CLI，不启动 UI）

**schema v2**（2026-08-07 Phase 1.3 落地，设计见 `docs/designs/ott-dsl.md`）：
- `steps`：DSL 顺序管道（`ott_dsl.py` 45 原语白名单求值器），`{"ref": "body"}` 引用 `request.body` 字面量，末步输出作为 POST 请求体
- `permissions.network`：域名白名单（子域匹配），声明时生效——URL 不在白名单内整条规则拒绝；未声明回退 `validate_url`
- `rights.min_api_level`：客户端 API level（`CLIENT_API_LEVEL` 常量，federation 创建 interpreter 时传入）低于声明值 → 规则不兼容跳过
- body 类型规范化：str/bytes 直传、dict/list → JSON 序列化、int/bool 字符串化、其余类型规则拒绝；`Content-Type` 必须由规则 `request.headers` 显式声明
- 校验拒绝：`transform` 与 `steps` 并存、未知原语、steps 超限 → 整条规则跳过

**正确做法**：
- 扩展提取能力 → 仍走声明式（新增 JSON path 语法或 CSS 伪类），不得引入 JS/Python/动态 URL 计算
- 新增 transform 操作 → 在 `apply_transforms_to_entry()` 白名单中添加，不得允许任意字符串运算
- 规则源产出 entry 的 authority = `rule:{repo_id}:{rule_id}`（上游规范，防跨 repo 冲突），进度键 `ott:rule:{repo_id}:{rule_id}:{entry_id}@{revision_id}`
- 不得在解释器中执行网络请求以外的 I/O（禁文件写入、禁子进程）
- 扩展 DSL 原语 → 在 `ott_dsl.py` 的 `PRIMITIVES` 注册表添加，保持纯函数无状态；引擎约束常量（`MAX_VALUE_BYTES`/`MAX_DEPTH`/`MAX_CALLS`/`MAX_STEPS`）不得放松

**历史**：2026-07-27 ADR-010 Phase 3 落地；2026-08-07 Phase 1.1/1.2 受限原语引擎 + Phase 1.3 schema v2。

### ⚠️ ott-script 必须经过 AST 安全检查 + 沙箱执行

**问题**：OTT Repo `ott-script` 允许 repo 维护者分发 Python 脚本到客户端执行。如果沙箱设计不当，恶意脚本可以执行任意系统命令、窃取数据。

**现状**（2026-07-27 实现，含子进程沙箱修复）：
- 安全检查（第一道关卡）：`src/backend/integration/ott_script_safety.py`（`validate_script_source()`）— AST 白名单 import + 别名解析 + `__builtins__` 检测
- 沙箱调度：`src/backend/integration/ott_script_client.py`（`ScriptSandbox`）— 写临时文件 + 启动子进程 + 解析 stdout JSON
- 子进程沙箱（最后防线）：`src/backend/integration/ott_script_runner.py` — 独立 Python 进程 + 资源限制（256MB 内存 / 30s CPU / RLIMIT_NPROC=0 / 10MB 文件写入）+ 受限 builtins + 白名单模块注入 + Landlock 文件系统白名单（ctypes 直调 syscall，本机无 `os.landlock_*`）+ stdout JSON 序列化
- 禁止：`eval`/`exec`/`compile`、`open`、`os`/`subprocess`/`socket`/`ctypes`/`import`（均不在白名单）、`__builtins__` 引用
- 允许：`httpx`/`json`/`re`/`hashlib`/`base64`/`Crypto`/`bs4` 等白名单模块
- 脚本必须定义 `fetch_entries() -> list[dict]`，返回标准化 entry
- 缓存：`ScriptCache`（TTL + AST 校验 + 原子写 + 离线回退）

**正确做法**：
- 新增脚本能力 → 在 `ALLOWED_MODULES` 白名单中扩展，不得绕过 AST 检查
- 脚本产出 entry 的 authority = `script:{sha256(url)[:12]}`（URL 指纹命名空间，多脚本隔离；v1.2 提案已与实现对齐，旧规范单一 `script` 存在 authority 冲突），进度键 `ott:script:{sha25612}:{entry_id}@{revision_id}`
- 安全边界为子进程隔离：脚本逃逸最多获得 256MB 内存 + 30s CPU，无法写主进程内存；`RLIMIT_NPROC=0` 禁止 fork；网络可访问（抓取需要）但受 CPU 时间约束；Landlock（内核 5.13+，不可用时静默降级）将文件系统访问限制在脚本目录 + `sys.prefix` + `/etc` + `/dev` 白名单，逃逸读取任意文件被内核拒绝

**历史**：2026-07-27 ADR-010 Phase 3 落地。

### ⚠️ manifest 验签与 snapshot 链必须以网络原始字节为口径

**问题**：`_accept_manifest` 曾对 `validate_repo_manifest()` 归一化重构后的 dict 验签并计算 `last_snapshot_hash`。归一化会补默认字段、重建嵌套（mirrors/sources/trust）、strip 字符串——canonical JSON 字节与生产方签发内容不同，生产路径验签必失败（verified 永远不可达）、防回滚必误判。

**正确做法**：
- `_verify_trust` 接收网络原始 dict（剔除 `trust` 字段后 canonical 验签）；`last_snapshot_hash` 用 `manifest_hash(data)`（raw 整体含 trust）
- 缓存写**网络原始内容**，读取时经 `_read_validated_cache()` 归一化后再消费（校验失败视为无缓存）
- **先验签后落盘**：签名 failed / 首次有效签名 / 公钥变更 / key 级撤销 / pending 粘性 → 拒绝替换缓存（TOFU 未确认内容不服务，服务旧缓存或空）
- revocations 仅在验签通过（verified）时应用；无签名 manifest 接受（unverified）但不应用 revocations（防伪造屏蔽投毒）
- 改验签/链逻辑时禁止对归一化 dict 操作；新测试须用真实 ed25519 密钥对 raw manifest 签名

**历史**：2026-08-12 边界审计修复（修复前生产路径验签恒失败）。

### ⚠️ 沙箱启动序列：能力探测必须早于 RLIMIT_NPROC，seccomp 必须显式调用

**问题**：`ott_script_runner.py` 的 `_apply_seccomp()` 曾**零调用**（构造了 BPF 从未安装）；且 `seccomp_available()` 探测需 fork 子进程，但 `_set_resource_limits()` 已设 `RLIMIT_NPROC=(0,0)` → 探测恒 False → seccomp 恒跳过（双重失效）。另：白名单模块预导入原发生在 Landlock 之后，Crypto 等 C 扩展 dlopen 会被文件系统白名单拒绝。

**正确做法**（main() 顺序固定，不可调换）：
1. `landlock_available()` + `seccomp_available()` 探测（必须在 RLIMIT_NPROC=0 之前，结果缓存）
2. `_preload_allowed_modules()`（Landlock 前触发 .so 加载）
3. `_set_resource_limits()` → `_apply_landlock()` → `_apply_seccomp()` → `run_script()`
- Landlock 探测可用但安装失败（add_rule/restrict_self 抛错）→ raise RuntimeError 拒绝执行，不静默裸奔
- `ALLOWED_MODULES` 禁止含 `builtins`（脚本 `import builtins` 即拿到真实 eval/open/exec）
- 新增 runner 能力时先确认 main() 序列；seccomp 任何改动须同时更新 `seccomp_available` 探测与调用点

**历史**：2026-08-12 边界审计修复。

### ⚠️ 进度持久化编排残留：Bridge 直持 TextSliceProgressStore（已下沉，见 ADR-020）

**问题**：进度序列化/恢复/存储编排仍散落在 Bridge（`collectSliceResult`/`_update_progress_current_slice`/`applySliceMode`），Bridge 构造直持 `TextSliceProgressStore`（integration 对象），违反 ARCHITECTURE.md "Bridge 直接持有 Integration 对象 ❌"。2026-08-12 已消除 Bridge 直取 `_session_context` 的 4 处穿透（统一经 `TypingAdapter` 代理：`restore_slice_progress()`/`get_slice_progress_snapshot()`/`get_slice_criteria_text()`/`slice_text`，`SessionContext.slice_progress_state()` 为状态拥有者自序列化），但 store 编排仍在 Bridge。

**正确做法**：下沉到 Application 层（方案 B）：`TextSliceProgressStore` 经 Port 协议注入 UseCase，Bridge 收敛为纯 Slot 转发。`SessionContext` 的自序列化接口（`slice_progress_state()`/`apply_metrics_dict()`/`slice_text`）已就位，是下沉的前置。

**历史**：2026-08-12 边界审计发现，同日消除 bridge 穿透（方案 A）；**2026-10-24 由 Phase 3a 落地（ADR-020，提交 43ffd01）**：端口 `ports/slice_progress_store.py`（`SliceProgressStore` Protocol）+ 用例 `application/usecases/slice_progress_usecase.py`（`SliceProgressUseCase`），Bridge 构造参数改为 `slice_progress_usecase`，全仓 grep 确认 Bridge 再无存储直引。本条保留为“已解决的坑位”备查：新增存储编排仍走 Port + UseCase，不要把 Integration 对象直接挂回 Bridge。例外已收口：**`slice_metrics_prefs_store` 于 2026-12-02 由 ADR-482 下沉**（端口 `ports/slice_metrics_prefs_store.py` + 用例 `application/usecases/slice_metrics_prefs_usecase.py`，Bridge 构造参数改为 `slice_metrics_prefs_usecase`，9 参数组装收进 UseCase；实现类一字未改，QML Slot 签名不变）。另：**`OttSegmentProvider` 类兜底于 2026-12-02 由 ADR-483 下沉**（端口 `ports/ott_segment_provider_factory.py` + 实现 `integration/ott_segment_provider_factory.py`，Bridge 构造参数改为 `ott_segment_provider_factory`，懒加载兜底删除、未注入返回 None；实现类一字未改，QML Slot 签名不变；此后 Bridge 再无 Integration 直引）。另：**分片 Provider 类兜底于 2026-12-02 由 ADR-484 下沉**（端口 `ports/segment_provider_factory.py` + 实现 `integration/segment_provider_factory.py`，`TextAdapter` / `TextSessionUseCase` 构造参数改为 `segment_provider_factory`，两处懒加载兜底删除——无工厂时 `buildFileTextSession` 返回 None、`_shuffle_full` 返回未乱序的自身；索引缓存预热随工厂移入实现内，Adapter 不再碰 provider 私有状态；实现类一字未改，QML Slot 签名不变；此后 Presentation 与 Application 再无运行期 Integration 直引，`snapshot_catalog_service.py` 服务层直引除外）。另：**快照目录服务存储与刷新策略于 2026-12-02 由 ADR-485 下沉**（`refresh_policy` 规范位置迁至 `ott_sdk/refresh_policy.py`，旧模块留兼容 re-export 薄垫片；新端口 `ports/entry_snapshot_store.py` / `ports/source_status_store.py`，`SnapshotCatalogService` 构造参数改为两 Port 协议，运行期 integration 导入清零；实现类一字未改，`container.py` 装配不动，QML 一字未动；此后 Presentation 与 Application 再无运行期 Integration 直引——仅剩 `OttFederationProvider` 等 TYPE_CHECKING 类型期导入）。另：**快照目录服务的联邦依赖于 2026-12-02 由 ADR-486 下沉**（新端口 `ports/federation_provider.py`，协议 `OttFederationProvider` 只含服务实际使用的 6 个方法：`list_authorities` / `taken_down_authorities` / `authority_repo_urls` / `materialize` / `get_entry` / `authorities_of_repo`；`SnapshotCatalogService` 构造参数改为该协议，`_taken_down_authorities` 的 `getattr` 防御保留；实现类一字未改，`container.py` 装配不动，QML 一字未动；此后 Application 层再无 Integration 直引）。另：**`RegistryAdapter` 的联邦依赖于 2026-12-02 由 ADR-487 下沉**（新端口 `ports/registry_federation_provider.py`，协议 `RegistryFederationProvider`：适配器实际使用的 5 个方法 `preview_manifest` / `list_repos` / `list_all_entries` / `refresh_source` / `repo_id_of_url` + 最近一次物化统计 2 只读属性；`RegistryAdapter` 构造参数改为该协议，无 catalog 兜底分支改读公开属性；实现类为此补了 `last_list_ok` / `last_list_failed` 两个只读属性——Port 无法命名私有成员，纯加法、行为中性；`container.py` 装配不动，QML 一字未动；此后 Presentation 与 Application 层再无联邦实现类直引，仅剩 `RepoManifestCache` / `OttCachedFetcher` 与 `AiTextAdapter` / `generate_ai_text_usecase` 的 TYPE_CHECKING 类型期导入，留待后续轮次单独处理）。另：**`RegistryAdapter` 的 manifest 缓存与注册表抓取依赖于 2026-12-02 由 ADR-488 下沉**（新端口 `ports/repo_manifest_cache.py` 协议 `RepoManifestCache`：适配器实际使用的 2 个方法 `clear_cache` / `refresh_manifest`，与实现类同名、不同模块；新端口 `ports/registry_fetcher.py` 协议 `RegistryFetcher`：适配器实际使用的 1 个方法 `fetch_json_with_cache`，签名与实现类逐字对齐；`RegistryAdapter` 构造参数改为两协议，实现类一字未改，`container.py` 装配不动，QML 一字未动；此后 Presentation 与 Application 层再无 manifest/缓存/抓取/联邦实现类直引，仅剩 `AiTextAdapter` / `generate_ai_text_usecase` 的 LLM 类型期导入，留待后续轮次单独处理）。另：**`AiTextAdapter` / `GenerateAiTextUseCase` 的 LLM 依赖于 2026-12-02 由 ADR-489 下沉**（新端口 `ports/llm_text_provider.py` 协议 `LlmTextProvider`：两处消费方实际使用的 3 个成员 `max_chars` / `update_config` / `generate_text_stream`，与实现类同名、不同模块；适配器 token 存储改持既有 `ports/token_store.py` 的 `TokenStore` 协议（实现类显式实现它），不新建端口；用例与适配器构造参数改为 Port 协议，实现类一字未改，`container.py` 装配不动，QML 一字未动；至此 Presentation 与 Application 层再无 Integration 实现类 `TYPE_CHECKING` 直引，`snapshot_catalog_service.py` 服务层直引除外）。另：**`ScriptSandbox` 的凭据存储缺省装配于 2026-12-02 由 ADR-490 下沉**（`_resolve_secrets` 删除 integration 内部懒构造 `SecureTokenStore()` 的回退，未注入 token store 时声明凭据记 warning 返回 None、整体失败；缺省装配只在 `container.py` 组合根做；`ScriptSandbox` 构造参数仍为 `ports/token_store.py` 的 `TokenStore` 协议；实现类一字未改，QML 一字未动；此后 integration 层再无函数体内懒导入具体 integration 模块）。另：**分层规则自动化门禁于 2026-12-02 由 ADR-491 落地**（新脚本 `scripts/check_layering.py`：AST 扫描 `src/backend` + 仓根 `main.py`，`TYPE_CHECKING` 导入同样计入，exit 0 = 无违规；`tests/test_adr491_layering_conformance.py` 12 则锁死规则；同时收口最后两条跨层边——`UpdateInfo` 纯数据类自 `update_checker.py` 移入 `models/dto/update_info.py`（旧模块重导出）、`RefreshScheduler` 改依赖新 Port `ports/scheduled_refresh_sink.py` 的 `ScheduledRefreshSink` 协议（只用 `scheduled_tick` 一个方法）；`container.py` 装配与调用点一字不动，QML 一字未动；此后 `workers` 层再无 integration 导入、`integration` 层再无 application 导入，分层不变量由门禁脚本锁死，不再只靠 ADR 文字）。另：**分层门禁进 CI 与动态导入封口于 2026-12-02 由 ADR-492 落地**（`.github/workflows/ci.yml` 新增无依赖 `layering` job，只跑 `python3 scripts/check_layering.py`，先于重型测试跑；门禁新增动态导入规则——`importlib.import_module("backend.…")` / `__import__("backend.…")` 字面量与相对动态导入按同一规则判定，变量名参数不拦截，沙箱 runner 的受限 `__import__(name, ...)` 是用户脚本执行入口、不在规则内；此后静态导入与字面量动态导入两路均不可绕过）。

### ⚠️ OTA 版本一致性：`APP_VERSION` / `pyproject.toml` / 发布 tag 三处必须同步

**问题**：`src/backend/version.py` 的 `APP_VERSION` 是**运行期**版本单一事实源（Nuitka 独立产物内不可读 pyproject.toml）；`pyproject.toml` version 是**构建期**来源；发布 tag（`v*`）是 release 标识。三者脱节会导致 OTA 更新检查拿不到匹配资产或跳过更新。

**正确做法**（ADR-014）：
- 改动版本号时三处必须同步修改；`build-release.yml` 的 `assert-version` job 会断言 tag == `pyproject.toml` == `APP_VERSION`
- 发布流程：`scripts/gen_version_manifest.py` 生成并签名 `version.json`（含各平台资产 sha256），作为 release 资产附上
- 版本降级/跳过由更新检查逻辑处理；客户端不发布测试版号（`channel` 预留 stable/beta）

**历史**：2026-08-13 ADR-014 落地。

### ⚠️ 动态源条目必须物化落盘，选中载入不得重新执行规则/脚本

**问题**：rule/script 源每次执行返回随机内容，`get_entry(authority, entry_id)` 重抽会与列表 entry_id 失配（实测 `get_entry('2b96d8...') → None`）。

**正确做法**：联邦列表物化结果写 `EntrySnapshotStore`（磁盘快照），`load_entry` 快照命中直接返回；刷新只是换新（保留最近 N 条）。on_demand 源（每次随机）不得进入自动调度（防无限刷新循环），仅手动「抽新」。新增刷新策略 → 扩展 `RefreshPolicy` 模式；用户 per-source 覆盖走 `RuntimeConfig.set_source_refresh_override`。

**刷新语义（2026-08-14 修正）**：rule/script/bridge 条目内存缓存（`_EntryCache`，TTL=`ott.cache_ttl_seconds`）与 instance 文件缓存**曾拦截手动刷新**——TTL 内点刷新按钮返回旧条目，且 `refresh_source` 先全量列所有源再过滤（O(N) 浪费 + 全源随机源重抽）。现在：
- 手动刷新一律 **force 绕过缓存**：总刷新 `refreshFederatedAll`（全部源强制换新）→ `registry_adapter.refreshAllSources` → `catalog.refresh_and_list_all(force=True)` → `federation.list_all_entries(force=True)`；repo 级刷新 `refreshFederatedRepo(repo_id)` → `catalog.refresh_repo` → 该 repo 下各 authority 逐个 `federation.refresh_source(authority)`（**只物化该 repo**，其他 repo 零调用）
- force 穿透链路：`_EntryCache.get(key, force=True)` → 各 client `list_entries(force=True)` → `OttCachedFetcher.fetch_*(..., force=True)`（绕过缓存读，失败返回 None 不读旧缓存）
- **自动调度不受影响**：`RefreshScheduler`/`scheduled_tick` 仍只刷 interval 到期源，`on_demand` 仅手动抽新（防无限刷新循环）
- **刷新按组件层级作用域**：右侧面板「刷新」repos 时 = 全部源换新（该层级列表即联邦聚合）、左栏列表顶部刷新 = 全部源换新、**源组头刷新 = 源（authority）级换新（2026-08-15）**（`refreshFederatedSource(authority)` → `registry_adapter.refreshSourceEntries` → `catalog.refresh_source` → `federation.refresh_source(authority)`（force），其他源零调用；旧 repo 级 `refreshFederatedRepo`/`refreshRepoEntries` 保留后端能力，QML 不再用）。**视图必须走 `catalog.list_cached()` 纯读**（不能走 `refresh_and_list_all`——那会重新物化其他源（缓存冷时打网络）并把所有源快照 `captured_at` 重置，freshness 徽章被污染）。**刷新动画同样按层级作用域（2026-08-15 并发集合修正）**：列表级刷新置 `entries_loading` 盖整列表动画；源级刷新**不置列表级 loading**，`RegistryAdapter.refreshing_authorities` 为并发集合（Bridge `refreshingFederatedSources` 列表），多个源同时刷新各自组头各播一份，成功/失败/超时三路清除标记（序号守卫，旧 worker 晚完成不清新一轮动画）。**源级失败不发全局 `entriesLoadFailed`**，改发 `sourceStatusChanged(authority, status)` → QML 只在该源组头显示「刷新失败 · 显示缓存」chip，列表与其他源保持可交互；总刷新全部失败才盖全局错误页。**`RepoEntriesPanel` 按源（authority）动态分组（2026-08-15 语义修正）**：列表精度到**每一条规则/源**——federation `_decorate_with_repo_meta` 注入 `_source_label`（manifest `source.label`，纯动态不硬编码）+ `_source_type` + `_repo_*`（订阅源级归属：`_repo_id/_repo_name/_repo_url/_repo_max_entries/_repo_trust_state`）+ `_refresh_policy`（manifest 公共 `refresh` / rule `schedule` 映射），随 `_build_clients` 缓存构建。组头 = 展开/收起（2026-10-18 起：单源默认展开、多源默认收起、用户切换持久化）+ **源名（`_source_label`）** + 条目计数（接近/超过 manifest `max_entries` 才显示「N / M」）+ **源级刷新按钮/动画（一份，按钮与 BusyIndicator 叠放 opacity 切换不闪跳）+ 源详情按钮**；组头降噪（2026-10-18）：订阅名只在多个订阅并存时显示，trust 徽章只在 pending/failed 时显示，tier 只在源详情弹窗；**订阅源（repo）本身不出现在列表中**。组头点击 = 展开/收起（`_expanded` 状态，**缺省收起**；每组 = 「组头卡片 + 高度动画内容区 + 内层 ListView」结构，陷阱见「开源文库手风琴列表的 QML 陷阱」）。**组内条目为连续无间隔列表**（内层 `spacing 0`，样式同本地文库 `ListViewDelegate`：subtle 背景 + 悬停高亮 + 选中指示条，无独立卡片边框），与组头矩形卡片形成层级区分。**随机源（rule/script/bridge）默认只显示最新一条；历史入口 = 组内列表底部「显示更早 N 条」行**（点击展开最近 N 条快照，历史可重载重打；组头不再放历史按钮）。**管理弹窗 `RepoConfigDialog` 取代独立管理页**（`ReposManagementPage`/`ReposManagementPanel` 已删除）：组头「管理该源」打开弹窗（启用/信任确认/删除订阅 + description/license/维护者/不兼容原因）；**源详情弹窗 `SourceInfoDialog`**：tier/健康状态/最近检查/刷新频率覆盖（`setSourceRefreshOverride`）。「添加订阅」在列表头部弹窗输入 URL，并支持 **directory manifest 预览**（`previewRepoManifest` 列出 repository-ref 显式添加，不自动订阅）。**删除订阅连带清理快照**：`removeRepo` → `federation.repo_id_of_url` + `catalog.remove_repo` → `store.clear_authority`（逐 authority 删快照目录），随后重发条目列表；列表级刷新开始时清除源级标记。**断网刷新必须明确反馈（2026-08-15）**：federation 物化统计 `_last_list_ok/_last_list_failed`（client 返回 None 视为失败），catalog 透传 `last_refresh_ok/failed` 并写 `SourceStatusStore`；手动刷新（全部/源级）完成后检查——全部失败发 `entriesLoadFailed`「刷新失败（网络不可达或源不可用），当前显示的是缓存快照」（否则用户会把缓存快照误认为刷新成功），源级失败只发源状态，部分失败仅日志；后台 revalidate 失败保持静默。**delegate 双组件（Loader）**：header/entry 各自只引用自己的 role——不可见分支的绑定也会求值，混用 `model.group`/`model.entry` 会对 undefined role 抛 TypeError（2026-08-14 实测修复）。**两个组件必须声明为 delegate `Loader` 的直接子项**：Loader 实例化「外部声明的 Component」时，加载项的 QML 上下文是组件声明处（ListView 作用域），看不到 delegate 的 `loader` id 与 `model`/`index` 上下文属性——曾把组件声明在 ListView 下，全部 header/entry 绑定抛 `ReferenceError: loader is not defined` / `model is not defined`（2026-08-14 全应用实测）。声明为 Loader 子项后加载项继承 delegate 上下文，`loader.groupData`/`loader.entryData`/`model.*` 均可解析
- **条目刷新硬超时兜底（2026-08-14 恢复，2026-08-15 双定时器 + worker 持引用修正）**：旧 `loadAllEntries` 曾有 15s QTimer 兜底，`loadFederatedEntries` 重构时丢失——网络请求各有 timeout，但一个 worker 任务串行多请求/多页/脚本+条目总时长可能很长，某环节 hang（DNS 挂起等）时 worker 永不完成、loading/动画永转。现 `RegistryAdapter` 使用 `_ENTRIES_REFRESH_TIMEOUT_S=45` 的**两个独立单发 QTimer**：`_refresh_timer`（`refreshSourceEntries`/`refreshRepoEntries`/`refreshAllSources`）到点清理 `entries_loading`/`refreshing_repo`/`refreshing_authority` 并发「刷新超时，请检查网络」；`_revalidate_timer`（后台 `_revalidate_entries`）到点静默清 `_entries_revalidating`（保持快照视图）——两者互不干扰，避免「源级刷新已成功，残留 revalidate 定时器到点误报超时」。操作提前完成 → 停止对应定时器，陈旧超时经状态检查忽略；**不等待 worker 线程**（worker 之后完成仍正常重发列表，无害）。所有 worker 经 `_start_worker()` 持引用启动（见「QThreadPool 提交后必须持有 worker 的 Python 引用」陷阱）；成功/失败各只连一个槽，槽内 `try/finally` 清标记 + 序号守卫（旧 worker 晚完成不清新一轮标记）

**进入开源文库视图 = 当前快照存储（永久语义，2026-08-14）**：`loadFederatedEntries` → `RegistryAdapter.loadFederatedEntries` 先**同步**读 `catalog.list_cached()`（`EntrySnapshotStore.list_all` 只读已落盘快照，零网络、不白屏），随后**后台非强制** `refresh_and_list_all()`（仅 TTL 过期源重抓）完成后**原地更新**列表（不置 loading、不触发错误态）。每次查看都成立（非仅首屏）——快照存储本就是列表唯一事实源，过期/prune/手动刷新（force）只换新存储，视图永远等于存储。后台 revalidate 失败静默（保持已显示的快照视图）；进行中重复进入不叠加（`_entries_revalidating` 去重）。

**revalidate 不虚刷 freshness（2026-08-14；2026-08-15 手动刷新同步修正）**：`refresh_and_list_all` **与 `refresh_source` 共用** `_next_captured_at` 判定——内容指纹 + 归属元数据（`_repo_*`/`_source_*`/`_refresh_policy`）都未变时保留原 `captured_at`，手动 force 只推进 `last_checked_at`；内容真正变化才更新 `captured_at`。后台非 force 对内容未变快照跳过 save（缓存命中不得伪装成网络检查），force 则写 `last_checked_at=now`（用户确实点了「检查更新」）。UI 对 `checked_without_change=true` 显示「刚检查，内容无变化」，不再把静态源手动刷新显示成「刚刚」。指纹由 catalog 层 `_content_fingerprint` 按内容相关字段（title/preview/content/char_count/content_mode/revision/segment/tags 等）规范化哈希自算——instance 摘要（`normalize_summary`）与 rule/script/bridge 条目没有统一 `content_hash`；旧快照无指纹 → 首次刷新视为已变并补写（一次性），之后稳定。`EntrySnapshotStore.save(last_checked_at=...)` 与 `SourceStatusStore` 负责持久化两套时间语义。

**⚠️ 刷新视图不得收缩（2026-08-14 回归修复）**：`refresh_and_list_all` 的返回值**必须等于当前全部已存快照**（物化只更新存储，返回 `list_cached()`），不能只返回本次物化成功的源——曾因网络失败/超时的源整个从视图消失（「点击刷新后条目变少很多」），其快照明明仍在存储里。物化失败源保留旧快照（on_demand 恒「随机」徽章 / interval 标 stale），仍可载入；视图只随存储变化（过期/prune/force 换新），不随单次物化成败波动。

**已知边界**：快照条目级有界（`prune_stale` 每 authority 保留 N=5）；**删除订阅会连带清理该 repo 下全部 authority 的快照**（`catalog.remove_repo` → `store.clear_authority`），孤儿残留仅在非正常退出/手动删配置等路径下存在（GC/清理页为 spec 后续项，思路见 `docs/designs/dynamic-source-snapshot-freshness.md` §8）。**instance 源的列表物化是摘要（`normalize_summary`，无 `content` 字段）**，快照只有 preview——`load_entry` 必须对「快照命中但无正文」兜底 `federation.get_entry` 拉全文（静态端点按条目文件缓存，重复点击不重复打网络），否则内置 static 源载入跟打恒失败（回归：2026-08-13 实测修复）。rule/script/bridge 快照含 content，快照命中零重抽。

**联邦载文同步镜像本地链路（2026-08-14 修复闪退/无限加载）**：`loadFederatedEntrySegment` / `loadFederatedInlineEntry` **不再跨 worker 线程**构建/回传会话——旧实现 `_submit_to_thread_pool` 在子线程构造 `OttSegmentProvider`/`TextSessionUseCase` 并经 `textContentLoaded` 间接回传，实测 instance 源触发 **double free or corruption**（共享 httpx client 跨线程并发使用）、规则源 `textContentLoaded` 信号丢失导致「一直加载动画」（快照明明在却不载文）。现在与 `loadLocalArticleSegment` / `loadFullText` 一致：主线程同步建会话 + 直发 `textLoaded`（QML `applyLoadedText → handleLoadedText` 落地）。删除了 `_on_ott_segment_session_started`/`_build_federated_segment_session` 与 `textContentLoaded` 信号（零发射者）；QML 侧 `_pendingFederatedContent` 标志移除，busy 由常驻联邦 Connections 的 `onTextLoaded`/`onTextLoadFailed` 清除。

**历史**：2026-08-13 设计（docs/designs/dynamic-source-snapshot-freshness.md）与实现；2026-08-14 手动刷新 force 语义 + 单源刷新不再全量列源 + 进入 tab 读快照（首屏→永久：同步显示 + 后台 revalidate）+ 联邦载文同步化。

### ⚠️ 开源文库手风琴列表的 QML 陷阱（2026-08-16 UI 重构）

**问题**：`RepoEntriesPanel` 重构为「组头卡片 + 高度动画内容区 + 内层 ListView」手风琴结构（组默认收起、展开/收起带 `Behavior on height` 动画；组内条目为连续无间隔列表，样式同本地文库 `ListViewDelegate`）时踩了四个 QML 坑：

1. **内层 ListView 不能 `height: implicitHeight`（死锁）**：ListView 只为可见区域实例化 delegate——初始高度 0 → delegate 不创建 → `contentHeight` 恒 0 → `implicitHeight` 恒 0，展开后永远空白。**正确做法**：内层 ListView 固定大高度（如 `height: 20000`）保证 delegate 全量实例化、`contentHeight` 可计算；视觉高度由外层容器控制（`height: expanded ? innerList.contentHeight : 0` + `clip` + 动画），外层 delegate 布局不受影响。
2. **JS 数组作 ListView model 时 role 全 undefined（本环境实测 Qt 6.10.2/PySide6）**：`model: [{kind: "entry", ...}]` 后 delegate 里 `model.kind`/`model.entry` 全部解析为 undefined（数组整体暴露而非元素对象），无论 delegate 是 Text 还是 Loader——最小重现 100% 复现。**正确做法**：统一用 `ListModel`（role 访问正常），模型由根级函数填充（`fillInnerModel`），`Component.onCompleted` + `Connections` 监听版本号变化重建。
3. **`model` 名称遮蔽**：内层 `ListView` 自身有 `model` 属性，在其**属性绑定**（如 `model: root.fn(model.group)`）里裸引用 `model` 解析到自身（undefined）而非 delegate 上下文模型。**正确做法**：delegate 根 Item 用 `readonly property var groupData: model.group` 承接，子对象经 id 访问（`groupDelegate.groupData`）。
4. **下划线属性变化信号 handler 名**：`_innerVersion` 的变化信号名保留下划线为 `_innerVersionChanged`，`Connections` 的 handler 按 QML 规范化写作 `on_InnerVersionChanged`（写 `onInnerVersionChanged` 不触发，写 `on_innerVersionChanged` 报警告且不可靠）。
5. **复用依赖 attached property 的组件（如 `ListViewDelegate`）不能经 Loader 加载**：`ListView.view` 只在 ListView **直接创建**的 delegate 上有效——`delegate: Loader { sourceComponent: ListViewDelegate {...} }` 会令其内部 `onClicked` 的 `ListView.view.currentIndex = index` 抛 TypeError（实测 `ListViewDelegate.qml:93`，2026-08-16）。且 **QML 信号 handler 与组件内部定义会同时执行（不覆盖）**：实例里再写 `onClicked` 不会抑制组件内 handler。**正确做法**：`ListViewDelegate` 直接作 ListView 的 delegate，两种行内容（entry/history）用 `contents`/`middleArea` 内嵌 `Loader` 切换（组件声明为 Loader 直接子项，继承 delegate 上下文）。
6. **`Item` 内多个子项必须显式定位，否则默认全部堆叠在 (0,0)**：手风琴组 delegate 曾漏写 `contentClip.y: headerRect.height`，展开后条目区整体盖在组头卡片上（组头标题被遮、内容显示在组头位置，实测 2026-08-16 用户截图 + 像素 band 分析确认）。**正确做法**：非布局容器的子项（`Item`/`Rectangle` 平铺结构）逐个检查 y/anchors；`Column`/`Row`/布局类才自动排列。
7. **`Rectangle` 不设 `color` 默认纯白 #FFFFFF**：透明容器（如高度动画的内容区 `contentClip`）漏写 `color: "transparent"` 后，展开时在暗色主题下出现整块刺眼白色矩形（实测 2026-08-16 用户截图 100% 纯白块，89.5% 行面积）。**正确做法**：任何意图透明的 `Rectangle`（动画容器/占位/裁剪层）显式写 `color: "transparent"`；暗色主题下新增纯白大块优先怀疑未设 color 的 Rectangle。
8. **`Loader` 不报告 item 的 implicit 尺寸（恒 0），放入布局容器会使行高塌缩**：`ListViewDelegate` 的 `contents`/`middleArea` 内嵌 `Loader` 切换行内容时，RowLayout 的 implicitHeight 会因 Loader implicitHeight=0 塌缩成 ~0，行高只剩固定 padding，标题/预览文字溢出与相邻行重叠（实测 2026-08-16 用户截图：两行条目 124px 连续色块只有 12px 高亮背景）。`implicitHeight` 是只读属性不能直接赋值。**正确做法**：给 Loader 设 `Layout.preferredHeight: item ? item.implicitHeight : 0`（布局的 implicit 尺寸计算纳入子项 preferred 尺寸），或建独立 `ImplicitLoader.qml` 组件在类型定义内初始化 implicit 尺寸。

**正确做法**：手风琴/嵌套列表一律按上述五点实现；条目模型走 `ListModel` 填充函数，不用 JS 数组；展开/历史状态存 var 字典（`_expanded`/`_showHistory`），切换时递增版本号（`_innerVersion`）驱动 delegate 绑定与模型重建（var 字典键赋值不触发属性通知）。

**最终方案（2026-08-16 根治，第 1/5/8 点不再适用）**：嵌套列表（条目数有限）**一律放弃「嵌套 ListView + Loader 中继 + ListViewDelegate」组合**，改用 **`Column` + `Repeater` 全量实例化 + 自绘行组件**（行高 = 内部 `RowLayout`/`ColumnLayout` implicit 尺寸 + padding，全部由布局器计算）——从机制上消除 delegate 实例化时机（`height: 20000` hack）、Loader 尺寸透传（`Layout.preferredHeight` hack）、`ListView.view` attached property 三类问题，行高永不塌缩、文字永不重叠。**组列表（订阅源卡片）同样用 `Column` + `Repeater`**（`ScrollView` 内 `Column { width: parent.width; height: implicitHeight; spacing }`，组 delegate 高度 = 组头 + 内容区），滚动由 ScrollView 的 Flickable 依子项几何自动扩展。第 2/3/4/6/7 点坑仍然适用（ListModel 模型、`groupData` 承接、`on_InnerVersionChanged`、显式 y 定位、`Rectangle` 透明背景）。

**历史**：2026-08-16 开源文库 UI/UX 重构（默认收起 + 手风琴动画 + 条目本地文库化 + 历史入口下沉到列表底部）。

**再次重构（2026-10-18，取代上面的 Column + Repeater 方案）**：分组 / 筛选 / 搜索 / 展开状态下沉到 Python `OpenLibraryListModel`（`src/backend/presentation/models/open_library_model.py`，经 `appBridge.openLibraryModel` 暴露），输出 **header / entry / history 扁平行**；`RepoEntriesPanel` 用**单个 ListView** 渲染（只实例化可视区行），delegate 为 `Loader` + 三个声明为其直接子项的 Component（第 2 点陷阱不再适用：QAbstractListModel 的 role 访问可靠）。展开/历史切换由模型对该组 `beginRemoveRows/beginInsertRows` 增量更新，条目集合/筛选/搜索变化才 reset。展开状态：用户显式切换持久化到 `open_library_view_state.json`，未切换的组单源展开、多源收起，搜索时命中组展开。**两个新坑**：① 插入行不要加 `add: Transition { opacity from 0 }`——动画未跑完前 opacity=0，被 ui-probe/辅助功能当成不可见；② 搜索去抖期间点组头会把切换记进搜索态、随后去抖触发清空搜索态导致点击丢失，`toggleGroup` 先 `_flushSearch()`。

### ⚠️ RinUI utils.qml 产品 token 扩展（vendored 库禁改规则的唯一例外）

**问题**：`RinUI/` 是 vendored 第三方库，规范禁止修改；但产品级设计 token（fallback 色值、圆角档位、动画时长）无处安放，曾散落为各文件的 `"#666"` 硬编码三元。

**现状**（2026-08-18 建立）：
- `RinUI/themes/utils.qml` 追加**白名单式**产品 token：`fallbackTextColor/fallbackSecondaryTextColor/fallbackTertiaryTextColor/fallbackSurfaceColor/fallbackPrimaryColor`、`radiusSmall/radiusControl/radiusCard`、`animationDuration()`（配合 `reducedMotion`）
- 各文件的主题回退一律用 `Utils.fallback*`，**禁止新写裸色值三元**
- token 只允许追加，不允许改动/删除既有字段（vendored 兼容面）

**正确做法**：新增产品级常量 → 加进 utils.qml 白名单；样式代码主题回退 → 引用 `Utils.fallback*`。

**历史**：2026-08-18 前端重构批次引入（此前硬编码色值散布于 TypingPage/LowerPane/UploadTextPage 等 10+ 文件）。

### ⚠️ RinUI Dialog standardButtons 的 AcceptRole 会自动关弹窗

**问题**：`RepoConfigDialog`/添加订阅弹窗曾用 `standardButtons: Dialog.Ok`，点击确定**必关弹窗**（RinUI Dialog footer 是 QQC DialogButtonBox，AcceptRole 接到 `dialog.accept()`），但业务上「添加失败 → 弹窗内提示不关闭」；配合 `Connections enabled: dialog.visible`，关闭后异步失败信号被静默丢弃——添加订阅成败用户完全无感知。

**正确做法**：
- 需要「失败留在弹窗内」的流程 → 不用 standardButtons，自定义按钮 + 手动 `close()`；异步结果经常驻 Connections（不绑 visible）处理，`_awaitingAdd` 守卫区分确认与失败
- 成功/失败都要给明确反馈（成功提示或弹窗内错误文案），不要静默

**历史**：2026-08-17 添加订阅反馈丢失修复（`TextLoadHubPage` addRepoDialog `_awaitingAdd` + `onReposChanged` 确认 + 失败重开弹窗）。

### ⚠️ 载文失败必须复位 readOnly，错误文案不得进练习区

**问题**：`prepare_for_text_load` 置 `read_only=true` 后，失败路径曾只转发信号不复位——TypingPage 输入区锁死，且恢复分支见文本非空就 `handleRetypeRequest`，把「加载失败」提示当成练习文本建会话。

**正确做法**：
- 失败统一走 `typing_adapter.handleLoadFailed()`（复位 readOnly + 清光标缓存），bridge 各失败信号槽都调它
- QML 侧失败只写 `loadErrorMessage`（通知 + 恢复分支守卫），**不把错误文案塞进 UpperPane**；`onActiveChanged` 恢复条件必须排除 `loadErrorMessage` 非空
- 新增失败信号 → 同步补复位调用，别漏

**历史**：2026-08-17 修复（`handleLoadFailed` + `loadErrorMessage` 守卫）。

### ⚠️ WindowShortcut 优先于 item 按键分发，同名 Keys 分支会成死代码

**问题**：Ctrl+R/O/U/P/D/E 曾同时存在三层实现：`Shortcut{context: WindowShortcut}`（TypingPage）、`handleKeyPressEvent`、`LowerPane.Keys.onPressed`。QShortcutMap 的 shortcut-override **优先于** item 按键分发，后两层同名分支实际不可达，且已漂移（LowerPane 版 Ctrl+R 缺 `wenlaiLoading` 守卫）。

**正确做法**：窗口级快捷键只留 `Shortcut` 层（`enabled: typingPage.active`）；Keys/handleKeyPressEvent 只保留未被 Shortcut 声明的键（F2/F3/F4、Ctrl+L/V）；新增快捷键 → 先确认是否已被 Shortcut 声明，不要写同键第二份。

**历史**：2026-08-17 清理（三层合一，死分支删除，测试改为断言「不得出现」）。

### ⚠️ 设置区块组件模式：模型/对话框/Connections 自包含，主页只编排

**问题**：SettingsPage 曾 1335 行，5 个区块的状态、模型、对话框、信号处理全挤在主页；拆组件时若只搬 UI 不搬 Connections，回调里引用的 `wenlaiLoginButton` 等 id 会全部失效。

**正确做法**（`src/qml/settings/` 已按此落地）：
- 每个区块组件自包含：ListModel、对话框、`Connections`、`Component.onCompleted` 初始化——主页不残留该区块的任何状态
- 主页只做 section 编排（`WenlaiSection {}` 一行），共享的 `SettingSectionHeader`/`EmptyState` 组件化
- 同步信号（onConfigChanged 回写）也必须在子组件内消费，主页 Connections 只留自己区块的信号

**历史**：2026-08-18 SettingsPage 拆分（1335 → ~500 行）。

### ⚠️ QML 消费的信号不得用 Signal(object)——dict payload 必须声明 Signal(dict)

**问题**：`Signal(object)` 发出的 dict 到 QML 侧是不透明的 `PyObject` QVariant：JS 里 `typeof` 是 `'object'`，但读任何键都是 undefined，`Object.keys()` 为空。`RegistryAdapter.repoManifestPreviewed = Signal(object)` 因此让目录预览在真机上永不渲染（`_preview.type` / `.repositories` 均为 undefined，`_directoryRepos` 恒为 `[]`）；同机制影响发现页（`registryIndexLoaded`）与源状态（`sourceStatusChanged` → bridge `federatedSourceStatusChanged`，`status.state` 不可读）。mock bridge 场景测不出：mock 发的是原生 JS 对象，H1 的目录直加场景通过、真机失败，正是这个缺口。

**正确做法**：
- QML 消费的信号：dict payload 一律 `Signal(dict)`（QVariantMap → QML 原生 JS 对象）、list payload 一律 `Signal(list)`；adapter 与 bridge 两端的转发声明都要改，只改一端仍不可读。
- 锁死：声明类型用 `staticMetaObject.indexOfSignal("…(QVariantMap)")` 断言（不用实例、不用 QApplication），见 `tests/test_bridge_registry_signals.py`；真机口径用 `capture_preview_signal.py` 同款 QQmlExpression 在 JS 侧求值验证——Python 侧读 QML `var` 属性会把原 dict 原样还回，测不出这个缺陷。
- `BaseWorker.succeeded` 等 Python→Python 的 `Signal(object)` 不走 QML，不动；`getRegistryIndex` 的 `Slot(result=object)` 无 QML 调用方，不动。
- 探针写法：外部 `QQmlExpression` 里 `root` 这个 id 不会解析到对话框（会绑到别的 root），求值须用裸属性名；PySide6 6.10 的 `evaluate()` 返回 `(value, isUndefined)` 二元组，须解包。

**历史**：2026-11-16 修复（ADR-436；H1 验收缺口，H2/H3 摘要已记录）。

### ⚠️ httpx.Client 默认读环境代理，畸形 no_proxy 会在构造期炸掉启动

**问题**：`httpx.Client()` 默认 `trust_env=True`，构造期即解析环境代理；`no_proxy` / `NO_PROXY` 里有方括号 IPv6 条目（如 `[::1]`，桌面会话常见）时直接抛 `httpx.InvalidURL: Invalid port: ':1]'`——不是请求期失败，是构造期就炸。`UpdateChecker.__init__` 曾是生产代码里唯一自建 Client 未传 `trust_env=False` 的位置，而容器 `build_adapters` 只捕获 `ImportError`，于是畸形代理环境直接杀死应用启动（更新检查本是非关键能力，构造失败却能杀启动，severity 倒挂）。

**正确做法**：全仓生产 Client 一律 `trust_env=False`（容器 ×2、api_client、smart_router 探测、federation 共享 client、script runner 门控 Client 均已如此；UpdateChecker ADR-460 补齐）。新加 `httpx.Client` 自建处必须传 `trust_env=False`，否则沙箱/桌面环境的代理变量随时让启动回归失败。测试代码里的裸 `httpx.Client()` 不随产品启动，全量走 clean-env 口径，不必跟改。

**历史**：2026-11-24 ADR-460 修复（ADR-457 遗留：app 场景曾须清掉 no_proxy/NO_PROXY 才能 bootstrap）。

### ⚠️ 变异探针的等长单字符改动 + 同秒恢复会留下 stale .pyc

**问题**：变异探针把 `return self.total_ms / self.char_count` 改成 `*`（等长单字符）跑测试、再恢复原文件；恢复后文件哈希与原版一致，但后续全量跑里 `avg_ms` 仍返回 `total * count`，17 个依赖它的测试全败。

**原因**：CPython 的 `.pyc` 头只存秒级 mtime 与源文件大小。探针恢复写发生在同一秒内、文件大小又不变（`/`→`*`），缓存的变异版字节码就被当作有效；文件哈希校验查不出来，只有导入行为能暴露。

**正确做法**：变异探针每轮恢复后立即删目标模块的 `.pyc`（`__pycache__/<模块>.cpython-*.pyc`），循环结束后再扫一遍；探针结束后再做一次导入行为验证（如断言关键函数返回值）。文件哈希一致 ≠ 字节码一致。

**历史**：2026-12-07 ADR-610 实测（P13 导致全量初轮 17 failed；加固后重跑 28/28、探针后导入验证通过）。

### ⚠️ QML 形状守卫不得用 `[object Object]` 判桥接 dict，repoId 可为空

**问题**：ADR-725 给 QML 入口加形状守卫时，`canLoad()` 用 `Object.prototype.toString.call(selectedItem) === "[object Object]"` 判选中项——桥接 dict 进 QML 是 QVariantMap，toString 不是 `[object Object]`，全部合法选中项被误杀、载入按钮永禁用；`openRepoConfig` 要求 repoId 非空——manifest 无 repo_id / 拉取失败的订阅 repoId 合法为空，管理弹窗打不开。静态断言与收口测试全绿，只有 ui_probe app 场景抓到（21 处失败）。

**正确做法**：判普通对象只用 `typeof v === "object" && v !== null && !isArrayValue(v)`（数组双认 Array 与 `[object V4Sequence]`，桥接 list 进 QML 是 V4Sequence、`Array.isArray` 恒假）；身份字段先核对后端合法空值语义再决定是否拒空（url 是订阅身份须非空，repoId 可为空）。QML 守卫改动后必须跑 ui_probe scenario 全集，不能只靠静态断言。

**历史**：2026-12-12 ADR-725 收口轮实测修复（canLoad / openRepoConfig / seedDraft 三处合法语义回归，场景复跑全过）。

---

## 文档编写规范

- **事实文档**（ARCHITECTURE.md）：先结论后解释。代码块标注语言。
- **Agent 规则**（本文档）：简洁直接。陷阱包含：问题、原因、正确做法、历史记录。
- **速查表**（docs/reference/*）：纯表格，H1 + `>` 摘要行 + 表格主体。不写段落。≤ 200 行。
- **操作手册**（docs/guides/*）：只写步骤、命令、验证方式。架构背景指向 ARCHITECTURE.md。
- **历史归档**（docs/history/*）：完整记录背景、决策、实现、验证。不修改、不删除。

### ⚠️ 读文件不能裸 open——FIFO 打开即挂死，有界读救不了

**问题**：config/store/缓存/file:// 路径被换成 FIFO 时，
`open(path, "rb")` 无写入端永不返回，进程假死无报错；
ADR-664 的读上限在读循环里，挂死发生在进循环之前。
`charset_normalizer.from_path` / `QFile` / `sqlite3.connect` /
`RotatingFileHandler` 在库内打开，同理挂死（日志面在
import 期，挂在启动最前面）。

**正确做法**：读打开一律走 `utils.file_read.open_regular_file`
（O_NONBLOCK + fstat 验普通文件，非普通抛 OSError 由既有
损坏/缺失处理吸收）；第三方库内部打开的面先
`ensure_regular_file` stat 预检。ott_sdk 与 script-runner
零依赖/独立脚本内联同口径。门禁：
`tests/test_ci_platform_closure.py` 裸读打开 AST 扫描 +
FIFO 行为锁（ADR-747）。

**历史**：2026-12-14 ADR-747 探针实证（FIFO 上
read_text_limited 与 store load 双双 timeout 124）。

### ⚠️ 私有数据落盘必须显式 mode=0o600——默认 0o644 是导出面口径

**问题**：`atomic_write` 不传 mode 时新文件强制 `0o644`、
存量沿用旧权限。umask 022 下 config/历史/缓存全员可读；
umask 077 下又被强制 `0o644` 覆盖用户的私有 umask。
`mkdir` 无 mode、日志/SQLite/锁文件吃 umask，口径各异。

**正确做法**：应用私有数据写面一律显式 `mode=0o600`
（存量下次保存自动收紧）；只有用户选定路径的导出/备份
（char_stats）用默认口径。产品 `mkdir` 一律 `mode=0o700`
（只作用叶子），禁用 `os.makedirs`。日志/SQLite/旁路锁/
隔离副本的低层创建面同样钉 `0o600`。门禁：
`tests/test_ci_platform_closure.py` 私有写/mkdir AST 扫描
+ umask 022 行为锁（ADR-748）。

**历史**：2026-12-14 ADR-748 探针实证（umask 022 下
totals/锁/字统计库全 0o644，umask 077 下 totals 仍 0o644）。

### ⚠️ 启动期写盘必须降级——配置/数据根不可写不得裸崩

**问题**：只读文件系统/磁盘满/权限收回时，首次启动在
`ensure_user_config_exists` 的 mkdir 处裸崩、窗口都打不开；
播种、缓存构造 eager mkdir、字统计库 `init_db` 同类。
已存在配置的保存路径本就降级（ADR-684），缺口在首次生成
与构造期。

**正确做法**：启动面写失败一律降级不裸崩——内存默认配置、
逐类跳过播种、无缓存运行、字统计降级内存库（立即建表，
只读 `get` 的第二实例不调 `init_db`）；原文件不动、记
log_error、环境恢复后重启自愈。用户主动写入（导入字体/
字提示/上传）仍上抛给 UI 报错，不静默吞。写失败探针用
「普通文件当父目录」，跨平台稳定（root 权限位不算不可写）。
门禁：`tests/test_ci_platform_closure.py` ADR-749 四则。

**历史**：2026-12-14 ADR-749 探针实证（XDG 指向 /proc 时
启动初始化 FileNotFoundError 裸崩，修复后完整 bootstrap +
shutdown 离屏通过）。
