# TypeType 架构设计手册
<!-- 状态: active | 最后验证: 2026-08-18 -->

## 📍 文档导航卡（你在这里）

本文档是 **架构事实来源**（代码权威）。出现信息冲突时以本文为准。

| 当前文档 | 其他核心文档 | 快速链接 |
| :--- | :--- | :--- |
| **本文** — 架构分层、数据流、依赖规则、陷阱 | [README.md](../README.md) — 快速入门<br>[AGENTS.md](../AGENTS.md) — 开发规范 | [快速开始](#快速开始)<br>[分层架构](#分层架构)<br>[文本源三层模型](#文本源三层模型)<br>[数据流](#核心数据流)<br>[已知陷阱](#已知陷阱) |

---

> 最后更新：2026-08-18

---

## 快速开始

```bash
# 环境：Python 3.12+, uv 0.9.26+
uv sync
uv run python main.py
```

| 命令 | 说明 |
|:--- |:--- |
| `uv run python main.py` | 启动应用 |
| `uv run pytest` | 运行测试 |
| `uv run ruff check .` | 代码检查 |
| `uv run ruff format --check .` | 格式检查 |
| `TYPETYPE_DEBUG=1 uv run python main.py` | 调试模式 |

### 日志开关

- `TYPETYPE_DEBUG=1` — 开启 debug 日志
- `TYPETYPE_LOG_LEVEL=debug\|info\|warning\|error\|none` — 精确控制

---

## 一句话理解项目

TypeType 是一个 **PySide6 + QML 桌面打字练习应用**：

> **QML 不直接碰业务，Domain 不直接碰 Qt。**

- QML 负责页面与交互
- `Bridge + Adapters` 负责 Qt/QML 适配
- `UseCases + Gateways` 负责编排与边界整合
- `Domain Services` 负责纯业务逻辑
- `Ports + Integration` 负责替换型外部依赖

---

## 分层架构

```text
QML UI
  -> Presentation (Bridge + Adapters)
  -> Application (UseCases + Gateways)
  -> Domain / Ports
  -> Integration / Infrastructure
```

### 各层职责

| 层 | 当前组件 | 职责 |
|:--- |:--- |:---|
| QML | `src/qml/` | 页面、交互、布局、局部 UI 状态 |
| Presentation | `Bridge` | QML 门面：属性代理、信号转发、Slot 入口 |
| Presentation | `*Adapter` | Qt 适配、线程协调、错误回传 |
| Application | `*UseCase` | 流程编排、业务验证 |
| Application | `TypingSessionContext` | 会话状态机：阶段/来源模式/分片载文 |
| Application | `*Gateway` | 来源路由、DTO/剪贴板、异常映射 |
| Domain | `*Service` | 纯业务逻辑、状态管理、统计计算 |
| Ports | 各 Port 协议 | 抽象协议 |
| Integration | 各 Port 实现 | Port 实现 |
| Infrastructure | `ApiClient` / `network_errors` | 通用 HTTP 客户端（晴发文/AI 等第三方服务使用）、网络异常分类；ADR-703：`request` 非 JSON 对象响应按解码失败吸收（契约 dict \| None），晴发文信封 code 归一、字段/列表有界清洗 |

---

## 目录结构

### Python 后端

```
src/backend/
├── application/
│   ├── exception_handler.py
│   ├── session_context.py
│   ├── gateways/          # gateway 实现
│   └── usecases/          # usecase
├── config/                # 配置 + 容器工厂
├── domain/services/       # domain service
├── infrastructure/        # HTTP 客户端 + 异常分类
├── integration/           # Port 实现
├── models/
│   ├── _shape.py          # DTO/entity 形状清洗单点（ADR-723：identity/display/content/true_bool/count/metric/deep_copy_json/slow_chars，只 import safe_numbers）
│   ├── dto/               # 数据传输对象（构造即清洗、读侧再验，ADR-723）
│   └── entity/            # 领域实体（字统计值域单点 char_stat.MAX_STAT_COUNT/MS + sanitize，ADR-680：计数/毫秒封顶、非有限回 0、错误数≤总数、孤立代理拒绝，日实体共用；导入超限整包拒绝，SQLite 日行加法 MIN(cap,和)、IN 列表 500 分片；身份形状 ADR-711：is_valid_stat_char/is_valid_stat_day/sanitize_last_seen 单点，非 str/多字键与假日期统一 ValueError、last_seen ≤64 字毒化回空，SQLite 读回跳毒行不整表崩、账本/回执指纹与 row_count 清洗、排序参数钳制、写入侧整批重构校验零写盘）
├── ott_sdk/               # OTT 客户端纯核心（manifest 校验/哈希/验签 + 源级 rights 归一化（D6） + TOFU 信任状态机纯决策 + L1 规则纯核心 + 执行管线纯核心 + 统一执行门控 + 快照目录读取模型 + URL 纯语法校验 + DNS 结果校验与 HTTP pin 纯核心 + extract_spec 分派判定纯核心 + DNS 失败归因纯核心 + 通用归一化/脱敏纯核心 + entry 拼装纯核心 + ott-script AST 安全检查纯核心 + 流式响应截断纯核心 + 联邦层纯决策核心 + OTT Core v1 客户端路由纯核心 + ott-script 下载校验纯核心 + ott-script 执行结果整形纯核心 + ott-script 执行前 API level 门控纯核心 + ott-script 子进程输出整形纯核心 + ott-script 下载流式字节累计纯核心 + 桥接响应归一化纯核心 + 联邦 endpoint 排序与 profile 声明纯核心 + 快照存储写路径纯核心 + 快照物化判定纯核心 + 快照调度纯核心 + 联邦条目装饰与终态过滤纯核心 + 联邦订阅归属注入纯核心 + manifest 源 authority 收集纯核心 + authority 元信息查询纯核心 + 屏蔽 content_hash 集纯核心 + 预览 repository-ref 提取纯核心 + 预览摘要组装纯核心 + 订阅摘要组装纯核心 + 本地分段切片纯核心 + 动态源条目装饰纯核心 + 实例端点合并纯核心 + 物化结果聚合纯核心 + 详情屏蔽判定纯核心 + 按 entry_id 查找条目纯核心 + 实例缓存目录后缀纯核心 + DSL 值类型归一化与基础算术纯核心 + DSL 编解码原语纯核心 + DSL 哈希与异或原语纯核心 + DSL 容器与 URL 拼装原语纯核心 + DSL AES-CBC 原语纯核心 + DSL 求值引擎纯核心 + 缓存过期判定纯核心 + DSL 效应原语纯判定核心 + 组装订阅客户端（subscribe / HubSubscription / InstanceClient） + 订阅 tag 钉扎纯核心 + 背书验签纯核心 + 响应体有界读、受控重定向与总时长 deadline 纯核心（http_body，ADR-663/665/666：urllib 受控 opener 不降级/不跳私网/file://、read_limited 分块读逐块查 deadline、socket 超时只收紧；坏响应归一 ADR-759：http.client 协议异常归一 URLError/None 不裸崩、Content-Length 未读满截断拒绝不假成功） + 本地 manifest 有界读与 JSON 体量上限内联（ADR-664） + 外部元数据集合上限单点（limits，ADR-670：manifest sources/mirrors/revocations 与注册表 hubs/claims 超限整份拒绝、instance entries 20000/sources 10000 与桥接 entries 1000 截断停抓、背书只验前 1000 超限计无效、endpoint 按 priority 留 16、展示字段截断身份字段不截断） + L1 规则执行放大上限（limits 续，ADR-671：extract 字段 64/transform 32/replace 256/headers 64 超限整条拒绝、replace 膨胀预估守卫 2M 字、CSS 同条目只解析一次且选择器 ≤1024 字、单次执行正则子进程 ≤4000/CSS ≤20000 预算、JSON path 64 段 8 通配） + L1.5 DSL 执行成本上限（ADR-672：list_join 乘积预估 1MiB 字符、乘除操作数 ≤8192 位、正则子进程 ≤32 次/求值、value_bytes 早停计数、xor C 实现、url_query 字段 ≤1024），无 Qt、无网络，可独立引用）
├── ports/                 # 抽象协议
├── presentation/
│   ├── bridge.py          # QML 门面（直达面形状收口 ADR-715/716/718/722：身份整串拒绝、展示截断、bool 只认真 bool、校验在清状态/派发/落盘之前、回包深拷贝断别名）
│   ├── text_load_coordinator.py  # 载文协调（请求身份/pending 参数/段回包同口径收口 ADR-722，pending 清洗单点 slice_snapshot.clean_pending_slice_params）
│   ├── models/            # 列表模型（data 深拷贝、store 抛错降级 ADR-722）
│   └── adapters/          # adapter（家族直达面收口 ADR-717/718/722；typing_adapter 字符状态配色单点 char_state_formats 按主题取色、错字下划线非颜色线索、setDarkMode 按已着色登记重着色，ADR-806）
├── security/              # 安全存储（系统密钥环单点 secure_storage：读写删返回持久化真相、成功清瞬时不可用标记，ADR-674；身份/token 派发前整串校验、后端坏输入不误标不可用 ADR-723；固定盐加密落盘死面已删）
├── utils/                 # 直达面形状收口 ADR-723（删除面 fail-safe、inf 不变无界、校验在写/删/spawn/派发前、毒化 default 不透传）+ 日志 + 打包判定/资源根单点（packaging.is_compiled / resource_path，ADR-654/655）+ 持久化原子写单点（atomic_write，ADR-656/658，src + scripts 共用；replace 对 Windows sharing violation 有界退避重试 ADR-894；目标为符号链接时写穿真实文件 ADR-678；权限口径 ADR-748：私有数据写面显式 mode=0o600、mkdir 叶子 mode=0o700、日志/SQLite/锁/隔离副本 0o600、修剪永不删刚隔离的最新一份（mtime 同刻+无后缀名复用会先删最新，ADR-997），导出面默认保留存量权限/新文件 0o644）+ 文件系统编码守卫单点（utf8_runtime.ensure_utf8_filesystem，ADR-746：非 UTF-8 locale 下 main/ui_probe 五入口/conftest 带 PYTHONUTF8=1 自重启，防环标记 + 失败降级，中文文件名不再首启崩）+ 信号优雅退出单点（signal_shutdown.install_graceful_signal_shutdown，ADR-752：set_wakeup_fd+socketpair+QSocketNotifier 把 SIGINT/SIGTERM/SIGHUP/SIGBREAK 转 app.quit 走 shutdown flush、退出码 128+信号号、第二信号强杀、他人 wakeup fd 不抢回落心跳、装不上降级旧行为；继承阻塞掩码预检 ADR-761：父进程 exec 前阻塞 SIGTERM/SIGINT/SIGHUP 时掩码跨 exec 继承、handler 永不投递只能 SIGKILL，install 收尾在 handler 与 wakeup/心跳就绪后解除所管信号阻塞、挂起信号随即优雅退出，close 恢复继承掩码、未管信号不动、第二信号强杀路径不恢复掩码）+ 命令行参数预检单点（cli_args.evaluate_cli_args / sanitize_qt_args，ADR-753：--help/--version 在 Qt 导入与播种前退出 0、未知开关退出 2 明说拒绝、位置参数收文本/字体/快照文件与文件夹（路径或 file://，只 stat 预检、直给按类封顶文本 20/字体 100/快照 20 明说（ADR-860）、空文件夹退出 2，启动后经桥接 openImportGroupsRequested 按拖放分组分发，ADR-854/856/859）与至多 20 个仓库订阅链接（判定经入口 main 注入 ott_sdk classify_repo_subscription_url、utils 不直引 ott_sdk，repo 组殿后进添加订阅逐个预填预览确认不自动订阅，ADR-863/864）、Qt 自有开关单/双横线与 = 形透传、错误回显剥终端转义截断；续 ADR-764：-qwindowgeometry 单边 >32768 或面积 >16384x8192 的巨值窗口整对剔除明说、按默认尺寸继续启动——100000x100000 QPainter 失效洪泛、20000x20000/1000000x10 抗 SIGTERM，合法大窗口与 Qt 忽略形态（= 形/大写 X/负尺寸/只有偏移）逐字不动，TYPETYPE_KEEP_QT_ARGS=1 整段跳过，bootstrap 不改宿主 argv）+ 显示环境预检单点（display_preflight.evaluate_display，ADR-754：Linux 无显示/失效 DISPLAY/Wayland socket 在 Qt 导入与播种前判定，main 退出 1 说明出路、bootstrap 抛 RuntimeError，不再播种后 QApplication abort 134；-platform 优先于 QT_QPA_PLATFORM、回退列表任一可用放行、无头/未知平台与探活不明放行不误拦）+ 单实例守卫单点（single_instance.acquire_instance_lock，ADR-755：同一配置目录 instance.lock 排他锁在 main 入口、显示预检后 Qt 导入与播种前判定，第二次启动说明后退出 1 零播种，bootstrap 程序化调用不加锁；锁不可用/特殊文件占位降级放行，TYPETYPE_ALLOW_MULTIPLE_INSTANCES=1 显式多开，独立配置目录独立锁；续 ADR-855：instance_inbox 单实例信箱单点——锁被他人持有时第二进程把至多 180 个导入参数（ADR-864）（文本/字体/快照/文件夹/仓库链接原样转发，或无文件=请窗口来到前台，信箱协议 v2 open_files、drain 兼容 v1，ADR-856/859）原子投进配置目录 instance-inbox/ 后说明退出 0、投递失败回落退出 1，相对路径按投递方 cwd 绝对化；只有真持锁的主实例在 bootstrap 以 QTimer 500ms 轮询 drain（启动后先立即 drain 一次，降级放行/显式多开不轮询防抢消费），窗口带到前台、文件经桥接按拖放同路进导入预览；请求只认普通文件/64 KiB 封顶/版本与形状严格校验/120 秒新鲜窗口作废，消费即删、坏请求删不执行）+ 继承进程状态预检单点（inherited_state.ensure_inherited_process_state / safe_write / ensure_utf8_output_streams，ADR-756/760：main 最前修复缺失标准流——fd 关闭/无控制台时 devnull 占位 0/1/2 防数据文件复用、None 流换 devnull 流，判定输出 safe_write 吞破裂管道退出码由判定决定不由读者决定；stdout/stderr 切 UTF-8+replace 在一切判定之前，继承 ascii/cp1252 流时 --help 不再静默零输出、错误说明不变 backslashreplace 转义串，font_setup.ensure_utf8_stdio 委托同单点；umask 只清属主掩码位组/其他保留，0o777→0o077 自有目录文件不再建 mode 000，bootstrap 不改宿主；续 ADR-775：inherited_state.restore_ignored_signal_dispositions——exec 保留的 SIG_IGN 处置中 SIGTERM/SIGINT/SIGHUP/SIGCHLD 四信号在 main 最前恢复正常处置并明说，SIGCHLD 被忽略时子进程被内核自动回收、subprocess 退出码恒 0 致脚本/worker/wl-paste 失败假成功，TERM/INT/HUP 被忽略时 bootstrap 装 handler 前启动窗口信号被丢弃只能强杀，SIGINT 回 Python 默认 handler、其余 SIG_DFL，正常/自定义处置与未管信号不动，TYPETYPE_KEEP_IGNORED_SIGNALS=1 整段跳过，Windows 不动；续 ADR-776：inherited_state.disarm_inherited_interval_timers / clear_nonblocking_standard_fds——跨 exec 保留的 ITIMER_REAL/VIRTUAL/PROF 已武装定时器在 main 最前解除并明说，父进程 alarm 不再运行中途 SIGALRM 杀进程无 flush（3 秒定时器播种 30/114 退出 -14），未武装不动、regex worker 分发后自有 alarm 不受影响，TYPETYPE_KEEP_INHERITED_TIMERS=1 整段跳过；标准 fd 0/1/2 继承的 O_NONBLOCK 只清该位保留其余标志并明说，满管道 --help 不再 EAGAIN 静默零输出、非阻塞 stdin 不再让 regex worker 空结果假成功，TYPETYPE_KEEP_NONBLOCK_STDIO=1 整段跳过，Windows 不动、bootstrap 不改宿主；续 ADR-777：inherited_state.repair_wrong_mode_standard_fds——标准 fd 访问模式跨 exec 保留，只读 stdout 让 --help 静默零输出退出 0、只读 stderr 让错误说明整段丢失、只写 stdin 让 worker 读不到输入，main 最前把错模式 fd 以 devnull 占位并明说、警告路由到未被修复的输出流保可见，模式正确逐字不动，TYPETYPE_KEEP_WRONG_MODE_STDIO=1 整段跳过；O_ASYNC 同为打开文件描述状态与 O_NONBLOCK 同单点一并清掉，stdin 管道数据到达不再以 SIGIO 中途杀进程（播种 30 时退出 -29），O_PATH/目录形态标准 fd 解释器预初始化即 fatal 记局限；续 ADR-778：inherited_state.sanitize_special_env_files——OPENSSL_CONF/FONTCONFIG_FILE/QT_QUICK_CONTROLS_CONF 指向 FIFO 或 /dev/zero 之类特殊文件时读取方打开即阻塞或无尽读取、启动无限挂死零输出（实测播种 0/30/30 后 20 秒不返回），main 最前一切 ssl 导入之前只 stat 不打开地剔除整变量并明说、按各库默认继续启动，普通文件/目录/不存在/空串//dev/null 逐字不动（/dev/null 字面量在 Windows 口径下亦豁免 ADR-894），TYPETYPE_KEEP_SPECIAL_ENV_FILES=1 整段跳过；文件形 TZ 指向 FIFO 在解释器初始化 tzset 即挂、应用代码够不着记局限；续 ADR-780：inherited_state.sanitize_inherited_path——继承 PATH 的空/相对条目（空条目与 . 都指当前目录、相对条目按执行时 cwd 解析）让 cwd 同名假 fc-list/loginctl/wl-paste 被当系统工具执行（实测 PATH=. 与 PATH=:/usr/bin 双双中招，PATH 空串时查找面只剩 cwd、真工具全找不到），main 最前 worker 分发前剔除空/相对条目并明说、绝对条目逐字保留、剔完为空回落 os.defpath、PATH 未设不动，TYPETYPE_KEEP_INHERITED_PATH=1 整段跳过，Windows 不动记局限；续 ADR-781：inherited_state.sanitize_dynamic_linker_env——继承的动态链接器搜索路径空/相对条目（LD_LIBRARY_PATH 首尾冒号拼出的空条目与相对条目指当前目录、LD_PRELOAD/LD_AUDIT/DYLD_* 相对路径条目同理）让 cwd 假 libfontconfig 等系统库在 Qt 导入时被加载（实测 LD_LIBRARY_PATH=: 播种 1/114 后 PySide6 导入裸 traceback、fc-list 子进程被假库构造器执行），加载器启动时已缓存搜索路径、删环境变量救不了本进程，main 最前一切库加载与子进程之前净化并带防环标记自重启一次明说，绝对条目/$ORIGIN 等令牌条目/@loader_path 等条目/预载裸库名逐字保留、整串为空不动、剔完为空整变量删除，TYPETYPE_KEEP_DYNAMIC_LINKER_PATH=1 整段跳过，Windows 不动记局限；续 ADR-783：inherited_state.sanitize_relative_temp_env——TMPDIR/TMP/TEMP 为相对值且目录在 cwd 下存在时 tempfile 与 Qt tempPath 都按当前目录解析（实测 TMPDIR=./tmp 时 gettempdir/tempPath 均指向 cwd/tmp），更新下载/暂存/updater 副本与 OTT 沙箱脚本临时目录随之落进启动目录，main 最前 worker 分发前剔除非空相对值并明说、回落系统临时目录，空串/绝对值（含不存在）逐字保留，相对 XDG_RUNTIME_DIR 被 Qt 当未设置忽略不判定，TYPETYPE_KEEP_RELATIVE_TEMP_DIR=1 整段跳过；续 ADR-784：inherited_state.sanitize_python_executable_env——继承的 PYTHONEXECUTABLE 非空时 CPython 原样把它当 sys.executable、安装前缀按它的路径推导，从带内嵌 Python 的宿主（Blender/FreeCAD/QGIS 类为子进程预置该变量）拉起时 venv site-packages 整段丢失（实测指向 /bin/false/系统 python/不存在路径/裸名四形态播种 1/114 后 PySide6 导入裸 traceback），worker 与更新重启也以 sys.executable 拉起错的二进制，main 最前一切自重启与 worker 分发之前判定：与真实解释器 sys._base_executable 不一致时删变量带防环标记自重启一次明说，未设/空串/恰等于真实值逐字不动，已重启过仍不一致/形态无法重构/exec 失败明说降级删变量并修回 sys.executable，TYPETYPE_KEEP_PYTHONEXECUTABLE=1 整段跳过；续 ADR-788：venv 形态 VIRTUAL_ENV 在场时以 venv 解释器为准——值恰等于它不动、不一致以它自重启（走宿主 base 会丢 site-packages 播种后崩）、降级修回它） + 启动资源预检单点（startup_resources.raise_open_file_soft_limit / probe_writable_dirs，ADR-757：RLIMIT_NOFILE 软上限在硬上限内抬到 4096，软 16 不再播种后 GLib abort、软 32 不再静默缺文件，抬后仍 <64 明说警告；配置/数据目录启动写探针——建目录+O_EXCL 写 64KiB fsync+删除，只读/满盘明说目录原因后果后继续降级不退出，--help 不建目录不警告，bootstrap 不改宿主上限；续 ADR-766：startup_resources.raise_memory_soft_limits / memory_limit_problem——RLIMIT_AS 软上限低于 1 GiB、RLIMIT_DATA 低于 512 MiB 时在硬上限内抬升（硬无穷只抬到下限），硬上限低于危险线 AS 576 MiB/DATA 192 MiB 时 CLI 判定后播种与 Qt 导入前明说退出 1 零播种，危险线与下限之间警告继续，TYPETYPE_KEEP_MEMORY_LIMITS=1 整段跳过，--help 不受影响；续 ADR-769：startup_resources.raise_file_size_soft_limit——RLIMIT_FSIZE 软上限低于 64 MiB（1 KiB 播种只落 10/114、硬上限 0 落 6 且零输出，缺字体/文本/配置全线静默降级）时在硬上限内抬升，硬无穷只抬到下限，硬上限本身过低时随启动警告明说后继续降级不退出，TYPETYPE_KEEP_FILE_SIZE_LIMIT=1 整段跳过，--help 不受影响；续 ADR-770：startup_resources.raise_stack_soft_limit / stack_limit_problem——RLIMIT_STACK 软上限低于 8 MiB（128 KiB 播种只落 71/114、QML RangeError 洪泛约 484 KB 界面不可用，192 KiB 仍有 RangeError，256 KiB 起干净，64 KiB 进入 main 前段错误零输出记局限）时在硬上限内抬升，硬无穷只抬到下限，硬上限低于危险线 256 KiB 时 CLI 判定后播种与 Qt 导入前明说退出 1 零播种，危险线与下限之间警告继续，TYPETYPE_KEEP_STACK_LIMIT=1 整段跳过，--help 不受影响；续 ADR-772：startup_resources.raise_process_soft_limit / process_limit_problem / process_limit_warning——RLIMIT_NPROC 按真实 UID 全系统计数，软上限低于 max(4096, 当前 UID 任务数+512)（基线 28 任务时硬 16 播种停滞 33/114 QThread 刷屏、硬 32 字体设置处 can't start new thread 裸 traceback、48 起干净）时在硬上限内抬升，硬封顶后以 16 线程实探判定：探不过 CLI 判定后播种与 Qt 导入前明说退出 1 零播种，探得过但余量薄（生效值低于当前任务数+128）警告继续，特权绕过实探自动反映，TYPETYPE_KEEP_PROCESS_LIMIT=1 整段跳过，--help 不受影响；续 ADR-779：startup_resources.raise_cpu_soft_limit / cpu_limit_problem / cpu_limit_warning——RLIMIT_CPU 软上限有限（ulimit -t / LimitCPU=，按全部线程 CPU 秒数之和计数，启动播满约耗 2 CPU 秒，硬 1 秒播种 30/114 退出 -9、软/硬 2 秒播种 78/114 退出 -9，软 60 秒只是把猝死推迟到累计 60 CPU 秒）时抬满硬上限并明说——GUI 长驻无有限值够用，硬无穷抬到无穷（与内存/栈只抬到下限不同），硬有限抬到硬上限并警告将在累计约该秒数后被系统杀掉；硬上限低于危险线 3 秒时 CLI 判定后播种与 Qt 导入前明说退出 1 零播种，TYPETYPE_KEEP_CPU_LIMIT=1 整段跳过，--help 与 worker 分发不受影响，L3 脚本 runner 自设上限不变；续 ADR-788：startup_resources 平台默认值口径——macOS RLIM_INFINITY 为 INT64_MAX，CPU 生效值归一 -1 不印天文秒数；进程数当前任务数数不到的平台警告线改生效值 <512（macOS 默认 1333–2000 不假警告）、栈警告单点 stack_limit_warning 生效值 <4 MiB 才警告（macOS 默认 8176 KiB 不假警告，危险线下只退出）；probe_writable_dirs 同根去重标签合并「配置目录/数据目录」明说两处同堵）+ Qt 环境变量预检单点（qt_env_preflight.sanitize_qt_env，ADR-758：QT_SCALE_FACTOR 非有限/<0.1/>10（0/nan/0.01 空转抗 SIGTERM、150 百分比手误画不出界面）与 QT_QUICK_BACKEND 未知值（Qt5 的 opengl 播种后 abort 134）在 main 的 Qt 导入与播种前剔除并明说、按默认值继续启动，合法/解析不了的值逐字不动，TYPETYPE_KEEP_QT_ENV=1 整段跳过，--help 不警告，bootstrap 不改宿主环境；续 ADR-762：QT_QUICK_CONTROLS_STYLE 未知/大小写不对（播种后 QML 加载崩退出 1，内置 Basic/Fusion/Imagine/Material/Universal/Default+本平台原生名外一律剔除，自备样式走逃生开关）与 QT_FONT_DPI>1000（4000 OOM 强杀、6000/10000 QPainter 失效洪泛）同单点剔除明说、按默认值继续启动；续 ADR-763：QT_SCREEN_SCALE_FACTORS 逐屏缩放任一条目有限且 >10（100 QPainter 失效洪泛、20/50 抗 SIGTERM、1e9 播种拖不完，第二屏/具名条目坏值一并收）整串剔除明说，0/负数/nan/inf 等 Qt 自行忽略形态逐字不动；续 ADR-765：QT_FATAL_WARNINGS/QT_FATAL_CRITICALS 致命形态（1/负数/false/bogus/空白串等解析不了的值，第一条良性 Qt 警告/critical 即 abort、播种半途而废，自有消息处理器救不了）同单点剔除明说，空串/0/≥2 不致命形态逐字不动；续 ADR-782：QT_PLUGIN_PATH/QT_QPA_PLATFORM_PLUGIN_PATH/QML2_IMPORT_PATH/QML_IMPORT_PATH 相对条目按当前目录解析且排在内置路径之前（cwd 假 QtQuick/Controls 空模块顶替内置、播种 55/114 后 QML 加载崩退出 1），同单点剔除非空相对条目并逐变量明说，空条目 Qt 忽略不指 cwd 逐字保留、绝对/qrc: 条目保留、剔空整变量删除，QT_QML_IMPORT_PATH 不被 Qt 读取不判定）+ Python 交互模式预检单点（python_inspect_preflight.sanitize_python_inspect，ADR-768：sys.flags.inspect 开启时——继承的 PYTHONINSPECT 任意非空非 0 值或 -i——sys.exit 抛 SystemExit traceback 后停 REPL、--help 退出码 0 变 1 终端下无限挂、worker 正常完成被判失败，main 在 worker 分发与 CLI 判定之前剔除该设置带防环标记自动重启一次明说后继续，TYPETYPE_KEEP_PYTHON_INSPECT=1 整段跳过，未开启逐字不动，bootstrap 不改宿主）+ SSL 密钥日志预检单点（ssl_keylog_preflight.sanitize_ssl_keylog_env，ADR-773：SSLKEYLOGFILE 指向不可写路径时 ssl.create_default_context 抛错、全仓 httpx 客户端 trust_env=False 也管不到该变量、bootstrap 期裸 traceback 退出 1，main 在 worker 分发前以 O_WRONLY|O_CREAT|O_APPEND|O_NONBLOCK 探可写性，坏值剔除明说后照常启动、新建文件 mode 0o600，空串/未设/合法逐字不动，TYPETYPE_KEEP_SSL_KEYLOG=1 整段跳过，bootstrap 不改宿主环境；续 ADR-774：ssl_keylog_preflight.sanitize_ssl_cert_env——SSL_CERT_FILE/DIR 失效把默认信任库压到零张 CA（urllib 路径 OTT 注册表/hub HTTPS 验证全败、httpx 走 certifi 却正常）时以 get_default_verify_paths 解析结果判定：cafile 供不出证书且 capath 无哈希条目、两变量至少一个在场才剔除恢复系统默认并明说，capath 惰性查找可用/合法自备 CA/两变量未设逐字不动，TYPETYPE_KEEP_SSL_CERT=1 整段跳过）+ 打字文本 NFC 规范化 + 字素簇段界单点（text_normalize，ADR-657/659/662/689/691/692/693/694：载文落地单点 prepare_typing_text（剥 Cc/Zl/Zp/Cf 不可打字符、ZWJ/ZWNJ 保留 + NFC，全部 textLoaded 发射/分片/剪贴板同口径，ADR-693）+ 空格等价单点 typing_chars_match（Zs 17 码点互判对、载文不折叠，计分追加/替换两路同口径；统计键 fold_space_char 折 U+0020，ADR-694）+ 搜索折叠单点 fold_for_search（NFKC + casefold + 多词 AND，三处搜索面同口径） + 自然序单点 natural_sort_key（折叠后数字数值序，本地文章/字体/字提示/练单器/发现页名称同口径，ADR-692）+ 切段吸附簇界、簇级乱序单点 shuffle_text_clusters 五处乱序面全接线——当前文本/分片全文/自定义文本不再按码点或 UTF-16 码元拆簇、无簇文本同 seed 排列不变保分片进度复现、孤立代理换 U+FFFD）+ 外部数值有限性与持久化值域单点（safe_numbers.finite_int / finite_float / clamp_finite_int / is_finite_number，ADR-660：NaN/Infinity/1e999/超大 int 一律回默认，ott_sdk 零依赖内联同口径；clamp_count/clamp_metric + MAX_SAFE_COUNT=10**15/MAX_SAFE_METRIC=10**12，ADR-681；身份/位置/展示文本清洗 clean_text_id/clean_cursor_position/clean_bounded_text/clean_identity_text/is_valid_identity_text/clamp_integral + MAX_QT_INT，ADR-715/716/717/719/720/721（domain service/typing 事件/metrics、gateway/usecase/snapshot_catalog 与纯函数 rows 程序化直达面同口径：身份整串拒绝、整数量只认真 int/整数 float、假 bool 不派发不落盘；纯函数 rows 清洗单点 clean_daily_rows/clean_char_rows——报告面过滤自愈、载体/指纹/合并 strict 整包拒绝、generator 只物化一遍、指纹数值规范化不漂移）：Bridge/开源文库/text·upload·char_stats 直达面同口径，身份拒绝不截断、订阅 URL 语义校验挡 QML 容器转字符串、幽灵组键不落盘、假 bool 不推进水位/不绕守卫/不写文件、path 与日期派发前校验：Bridge Slot/打字事件折叠/更新版本同口径，身份拒绝不截断、光标饱和、标题截断：历史记录/totals 读写同路净化、非 dict 记录丢弃、daily 键规范 ISO 日期，毒化落盘下一次保存自愈；会话落盘失败降级 ADR-682：history/totals 网关捕获 OSError 暂存内存、读路径含暂存、下次写入与退出前 flush 重试，bridge 两边独立尝试信号照常发出；其余 JSON store 同款降级 ADR-683：展开状态/分片进度/指标偏好 store 捕获 OSError 暂存待落盘全量状态返回 bool、读含暂存但 baseline 不推进保三方合并、下次保存与退出前 flush 重试；练单器/本地文章当前段与 runtime_config 同款降级 ADR-684：段号暂存增量重试锁内读盘合并保他方、delete/rename 进度写失败不抛且暂存随之丢弃/迁移、config 失败记待落盘标志退出 flush、reload 清标志）+ 外部 JSON 深度有界解析单点（safe_json.bounded_json_load/loads，ADR-661/662：嵌套超 256 层、超 4300 位整数、非法字节一律抛 JSONDecodeError 防裸异常崩启动/崩发现页，孤立代理换 U+FFFD 防下游 encode 崩，ott_sdk 零依赖内联于 json_guard，rule 重导出；已物化值驻留形状单点 safe_json.clean_bounded_json_value，ADR-713：深度/节点/容器/字符串/数值全有全无有界，config ui 未知键与 RinUI ui 段双写同口径、毒化键丢弃不写回） + 远程响应体流式上限、受控重定向与总时长 deadline 单点（http_body.fetch_limited/FetchDeadline/iter_response_bytes，ADR-663/665/666，非法 URL 归一 ADR-759：_clean_url 拒孤立代理、InvalidURL/IDNA UnicodeError 归一 ValueError，cached_fetcher 文本路径/smart_router 探测/update_checker 下载同口径接住：stream 边读边停、声明超限不读 body、未给上限回落 16 MiB、GET/HEAD 最多 5 跳受控跟随不降级/不跳私网/跨 origin 剥敏感头、单次抓取总时长默认 30s 含全部跳、空闲超时收紧到剩余内、remaining 钳总预算防粗粒度单调钟浮点超额（ADR-898，utils/ott_sdk 两份同口径、_end/total_s 毒化 fail-closed）、iter_raw 逐块解码防滴流绕过逐块检查，ott_sdk 零依赖内联同口径） + 本地文件有界读取单点（file_read.read_bytes_limited/read_text_limited/read_text_prefix，ADR-664；特殊文件预检 file_read.open_regular_file/ensure_regular_file，ADR-747：FIFO/设备/目录读面 O_NONBLOCK+fstat 拒绝不挂死，config/store/缓存/file:// 订阅全走此面，from_path/QFile/sqlite/日志先 stat 预检，ott_sdk 与 script-runner 内联同口径；本地用户文本编码口径单点 file_read.decode_local_text/sniff_bom_encoding，ADR-688：BOM 嗅探（UTF-32/16/8）→ utf-8 → gb18030，练单器/字提示/本地文章/本地文本加载/上传校验五面同口径，UTF-16 文件不再列表隐形、UTF-8 BOM 不进正文与字数：fstat 快拒+边读边停、FileTooLargeError 双继承 OSError/ValueError 供既有损坏处理吸收、JSON 面 64 MiB/文本物化面 32 MiB/file:// 与远程同口径，ott_sdk 零依赖内联 + 缓存磁盘配额单点（cache_quota.prune_cache/maybe_prune_cache，ADR-667：抓取/manifest 256 MiB、脚本 64 MiB、快照 128 MiB、源状态 16 MiB 双上限最旧淘汰，protect+120s 宽限+60s 节流，联邦实例共享 instances/ 递归配额，用户数据面不走配额）+ 子进程输出有界读取单点（subprocess_output.run_bounded，ADR-669：边读边计、stdout 超限即 kill、stderr 只留尾部排空不改成功语义、总时长 deadline kill 收尸；L3 脚本/regex worker/wl-paste/fc-list/loginctl 全走此面，capture_output/communicate 全仓清零）+ 损坏用户数据隔离单点（quarantine.quarantine_corrupt_file，ADR-673：JSON store/配置解析失败、超限、形状非法先改名 .corrupt-<时间戳> 保留原件再回空/默认，留最新 3 份，普通 OSError 不隔离不覆盖；SQLite 字统计库确证损坏隔离重建，locked/readonly 原样抛）+ 跨进程文件锁与 JSON store 三方合并单点（file_lock.sidecar_lock/merge_changed，ADR-679：旁路 .lock 持锁至 replace、符号链接走真实目标；历史记录级多重集/总字数增量/展开状态·偏好·分片进度逐键 baseline 合并，进度与源状态读-改-写持锁全程，config 同走此单点）+ 后台任务在途去重单点（inflight.InflightKeys，ADR-675：一把锁护在途集合、查+登记与摘除各自原子，刷新/调度去重共用；字统计 flush 在途批次认领/回脏见 char_stats_service）+ 导入分类与文件夹/压缩包展开单点（import_expand.classify_import_urls/file_url_to_path，ADR-858/859：拖放/粘贴/命令行/转发分类口径单一事实源，目录判定先于后缀、文件夹递归展开与直拖合并统一封顶文本 20/字体 100/快照 20（ADR-860），扫描预算 4096 目录项/4 层深度、三组全满早停，夹内深度+自然序、跳隐藏项与符号链接，展开去重而直拖不去重；续 ADR-865/866：.zip 与 tar 家族（.tar/.tar.gz/.tgz/.tar.bz2/.tbz2/.tar.xz/.txz）压缩包同口径展开——包内可认成员解压到临时缓存 typetype-import-zip/<路径+mtime+大小键> 进同一分组（entered/dropped 与重复拖入复用、7 天未用顺手清），成员路径逐段校验防穿越、隐藏段/符号链接/加密成员跳过、嵌套包不递归、单成员与单包解压总量各封顶 64MiB 流式计数防 zip 炸弹、无 UTF-8 标记成员名 GBK 试还原，命令行直给压缩包至多 20 个、空包/坏包明说退出 2；续 ADR-867：文本/字体/快照导入对话框过滤器认压缩包、选中经同单点展开只取本类，坏包/空包/包内无本类走各对话框既有失败信号，恢复/字提示替换语义对话框不认；续 ADR-868：单文件压缩 .txt.gz/.ttf.xz/.json.bz2 同口径认——内层后缀定类（single_compressed_kind，foo.gz 不猜、双层不递归），stdlib gzip/bz2/lzma 解压进 typetype-import-single 缓存同封顶，顶层四路+对话框过滤器+文件夹成员都认，压缩包内成员嵌套不递归，命令行坏流明说退出 2；续 ADR-869：文件夹内 .zip/tar 家族同顶层口径展开——成员占压缩包在夹内排序中的位置、包内深度+自然序保持，成员扫描与文件夹共用 4096 预算，隐藏/符号链接包随夹内规则跳过，坏包/空包静默不拖垮同夹，嵌套压缩仍不递归；续 ADR-870：.epub 电子书同口径展开——container.xml → OPF spine 阅读序抽 XHTML 章节为纯文本 .txt 进 typetype-import-epub 缓存同封顶，nav/linear=no/空章节跳过、注音 rt 剥离、OPF 损坏回落包内 XHTML 自然序，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 本、坏书明说退出 2，包内 epub 嵌套不递归；续 ADR-871：.docx/.odt 办公文档同口径展开——word/document.xml/content.xml 按段落/标题/表格抽纯文本为单个 .txt 进 typetype-import-office 缓存同封顶，修订删除/域代码/隐藏文字/注音注释/批注/脚注跳过、带 DOCTYPE 拒绝，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文档明说退出 2，包内办公文档嵌套不递归、旧 .doc/.wps 不认；续 ADR-872：.html/.htm/.xhtml 网页与 .rtf 富文本同口径展开——网页复用 XHTML 抽取器（script/style/noscript/template/svg 与隐藏元素跳过，编码按 BOM/meta charset、GBK 按 gb18030），RTF 有界手写解析（目的地组整组跳过、\'xx 按 ansicpg 解码、\uN 代理对合并、隐藏/修订删除跳过），抽纯文本为单个 .txt 进 typetype-import-richtext 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内富文本嵌套不递归、.mhtml 自 ADR-879 起认；续 ADR-873：.pdf 同口径展开——已声明依赖 pyside6-addons 的 QtPdf 逐页抽文字层为单个 .txt 进 typetype-import-pdf 缓存同封顶（懒导入、普通文件预检、2000 页/1600 万字符封顶，中文 CID 经 ToUnicode 还原），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，加密/扫描图片型回空不做 OCR，包内 PDF 嵌套不递归；续 ADR-874：.srt/.vtt/.ass/.ssa 字幕同口径展开——只抽台词为单个 .txt 进 typetype-import-subtitle 缓存同封顶（SRT/VTT 取时间轴行后正文、VTT 头与 NOTE/STYLE/REGION 块跳过，ASS/SSA 只取 [Events] Dialogue 且 Text 列按 Format 判定、台词含逗号多出段并回 Text 列，标签/特效覆写块/实体剥离、相邻重复台词只留一份，编码走 decode_local_text 本地文本单点），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内字幕嵌套不递归；续 ADR-875：办公家族补齐 .pptx/.xlsx/.odp/.ods 同口径展开——幻灯片按 presentation.xml 播放序经关系表抽段落/表格文字（隐藏页与演讲者备注不进）、工作表按 workbook.xml 表序抽单元格（共享字符串/内联/公式缓存值、稀疏列补空保对齐、隐藏表跳过、多表表名作一行）、.odp 备注子树跳过、.ods 行列重复属性不展开封顶，多成员正文 XML 合计封顶 64MiB，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文档明说退出 2，包内办公文档嵌套不递归，旧 .ppt/.xls 不认；续 ADR-876：.lrc 歌词与 .csv/.tsv 表格同口径展开——歌词只抽歌词行（元数据/段落标记整行跳过、逐字时间戳剥掉、多时间戳副歌按演唱序展开排序、相邻重复照留、无时间戳散行回落为歌词）抽单个 .txt 进 typetype-import-lyrics 缓存同封顶，表格按分隔符抽单元格（.csv 引号规则同 Excel 导出、.tsv 不认引号，行内制表符连、空位保列对齐、列封顶 256、单字段上限抬 16MiB）抽单个 .txt 进 typetype-import-table 缓存同封顶，编码走 decode_local_text 本地文本单点，顶层四路+文本对话框过滤器+文件夹成员都认，命令行各至多 20 个、坏文件明说退出 2，包内歌词/表格嵌套不递归，.krc/.qrc 加密歌词不认；续 ADR-877：.eml/.mbox 邮件同口径展开——只抽主题+正文为单个 .txt 进 typetype-import-mail 缓存同封顶（主题 RFC 2047 解码、发件人/路由头不进，正文优先 text/plain、alternative 的 HTML 版不重复、全无 plain 才抽 HTML，附件不冒充正文、转发内嵌 message/rfc822 主题与正文照进，传输编码 stdlib 还原、字符集按声明解 gbk 按 gb18030、不认识回落 decode_local_text；.mbox 按 From_ 分隔行切分多封按序拼接封间空一行、>From 转义剥一层、封数封顶 1000/部件封顶 10000，无邮件头不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内邮件嵌套不递归，.msg 自 ADR-907 起认；续 ADR-878：.fb2 FictionBook 电子书同口径展开——只抽书名+body 正文为单个 .txt 进 typetype-import-fb2 缓存同封顶（description 只取 book-title 作首行、作者/简介/binary 图片不进，section/title/epigraph/cite/poem 容器文档序递归、p/v/subtitle/text-author 各成一行、table 单元格制表符连，脚注 body 与脚注链接标记跳过，编码声明 expat 不认识如 gbk 时回落网页解码单点按声明解、ENTITY 声明拒绝防实体膨胀、裸 DOCTYPE 放行，抽出文字封顶 1600 万字符），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 本、坏文件明说退出 2，包内 fb2 嵌套不递归，.mobi/.azw 自 ADR-897 起认；续 ADR-879：.mhtml/.mht 网页存档同口径展开——只抽标题+HTML 部件正文为单个 .txt 进 typetype-import-webarchive 缓存同封顶（标题取 Subject 头 RFC 2047 解码、缺失取首个 HTML 部件标题且与首行去重，正文取全部非附件 text/html 与 application/xhtml+xml 部件按文件序、逐字重复部件只留一份，图片/CSS/脚本资源部件与附件不进，全无 HTML 才抽 text/plain，传输编码 stdlib 还原、字符集按声明解 gbk 按 gb18030、未声明回落 meta charset，部件解码与邮件共用 _part_decoded_text 单点，抽出文字封顶 1600 万字符），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内网页存档嵌套不递归，.webarchive 自 ADR-910 起认；续 ADR-880：.ipynb 笔记本同口径展开——只抽 markdown/code/raw 单元源码与文本输出为单个 .txt 进 typetype-import-notebook 缓存同封顶（源码 str/list 两形、代码缩进保留只去行尾空白，stream/text/plain 输出照进、error 只取 ename: evalue，图片/HTML 输出与 markdown 附件 base64 不进，nbformat 3 worksheets/heading/input/pyout 同认，metadata.title 作首行且与首行去重，JSON 解析走 bounded_json_loads 有界单点、编码走 decode_local_text，单元封顶 10000、抽出文字封顶 1600 万字符，无 cells/worksheets 的普通 JSON 不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内笔记本嵌套不递归；续 ADR-881：字幕家族补齐 .ttml/.dfxp/.sbv/.smi/.sami 同口径展开——TTML 只取 body 的 p（span 拼、br 断行、排版空白折叠、display=none 隐藏轨与 head 样式/元数据跳过、非 tt 根不冒充、ENTITY 声明拒绝），SBV 只取逗号时间轴行后正文（无空行分隔同样切分），SAMI 只取 SYNC 段正文（head/style/title 与清屏段跳过、多语言轨逐行进、无 SYNC 不冒充），同进 typetype-import-subtitle 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内字幕嵌套不递归；续 ADR-882：.xmind/.mm/.opml 大纲/思维导图同口径展开——节点标题按层级缩进（每层两空格封顶 20 层、备注缩进一层、标签并标题行尾）抽单个 .txt 进 typetype-import-outline 缓存同封顶（XMind 新版 content.json 优先、旧版 content.xml 次之，attached/callout/detached 序、summary 不进、多画布画布名作一行；.mm 取 TEXT 与 richcontent 节点/备注、折叠照进、非 map 根不冒充；.opml 取 text/title 与 _note、head 标题作首行、订阅清单 URL 不进；ENTITY 声明拒绝、GBK 编码声明回落网页解码单点），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内大纲嵌套不递归；续 ADR-883：.po/.pot gettext 翻译文件同口径展开——只抽原文与译文句子为单个 .txt 进 typetype-import-gettext 缓存同封顶（文件头条目/注释/msgctxt/已废弃 #~ 与旧译文 #| 不进，复数 msgid_plural 与 msgstr[n] 照进、未译只进原文、fuzzy 照进，全文逐行去重保首现，C 转义还原、相邻字符串拼接，文件头 charset 声明优先解码、回落 decode_local_text，条目封顶 100000、抽出文字封顶 1600 万字符，无 msgid 条目不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内翻译文件嵌套不递归；续 ADR-884：.bib/.ris/.nbib 文献库同口径展开——只抽题名/作者/出处/摘要/关键词为单个 .txt 进 typetype-import-bibliography 缓存同封顶（年/页码/DOI/链接不进，@string 宏展开、LaTeX 重音与标记还原、作者姓前翻自然序、RIS 续行并回上一字段，全文逐行去重保首现，编码走 decode_local_text，条目封顶 100000、抽出文字封顶 1600 万字符，无条目文字不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内文献库嵌套不递归；续 ADR-885：.ics/.ical/.vcf/.vcard 日历与名片同口径展开——只抽标题/参与人/地点/说明/分类与姓名/机构/职务/备注为单个 .txt 进 typetype-import-calendar-card 缓存同封顶（时间/UID/邮箱/电话/链接/地址不进，折行还原、分组前缀剥掉、带引号 CN 参数、vCard 2.1 QP+CHARSET 解码、TEXT 转义还原，VTIMEZONE/VALARM 整组跳过，全文逐行去重保首现，编码走 decode_local_text，条目封顶 100000、抽出文字封顶 1600 万字符，无条目文字不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内日历/名片嵌套不递归；续 ADR-886：.tex/.org/.rst/.adoc/.asciidoc 标记文本同口径展开——只抽标题/段落/列表/表格单元格为单个 .txt 进 typetype-import-markup 缓存同封顶（LaTeX 取 title/author 与 document 内正文、命令取文字参数、href 只留链接文字、注释/verbatim/公式环境跳过、tabular 单元格制表符连；Org 取 TITLE/AUTHOR 与标题正文、计划行/抽屉/SRC 块跳过；RST 提示指令内容照进、其余指令与字面块跳过；AsciiDoc 属性/注释/listing 块/图片宏跳过；段落空行折叠、重复段落保留不去重，编码走 decode_local_text，行数封顶 100000、抽出文字封顶 1600 万字符，无正文不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内标记文本嵌套不递归；续 ADR-887：.fountain/.fdx 剧本同口径展开——只抽标题/作者/场景/动作/人物/对白为单个 .txt 进 typetype-import-screenplay 缓存同封顶（Fountain 标题页只取 Title/Author、boneyard 与 [[注释]]/# 章节/= 梗概/分页不进、场景号剥掉、转场/居中/歌词/强制标记还原、强调标记剥掉；Final Draft 取 TitlePage 与 Content 的 Paragraph、双人对白嵌套照进、页眉页脚/批注不进、非 FinalDraft 根不冒充、ENTITY 声明拒绝；段界空行折叠、重复对白保留不去重，编码走 decode_local_text，行数封顶 100000、抽出文字封顶 1600 万字符，只有标题页/注释无正文不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内剧本嵌套不递归；续 ADR-895：.mid/.midi/.kar MIDI 卡拉OK同口径展开——只抽歌词为单个 .txt 进 typetype-import-midi 缓存同封顶（歌词事件 0x05 优先、无歌词事件回落 KAR 文本事件 0x01 并认 @T 标题/@ 头跳过，版权/轨名/乐器名/段落标记不进；SMF 有界手写解析 running status/SysEx/通道消息跳过，音节拼接、斜杠换行与反斜杠换段、音节尾连字符剥掉，多轨按 tick 合并、format 2 按轨序，编码逐事件 decode_local_text 回落 latin-1，轨数/事件/行数/抽出文字封顶，纯乐器 MIDI 无歌词不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内 MIDI 嵌套不递归；续 ADR-896：.ofd OFD 版式文档同口径展开——只抽标题/作者+逐页正文为单个 .txt 进 typetype-import-ofd 缓存同封顶（入口只认包根 OFD.xml→DocRoot→Pages 页序，TextObject 按 Boundary 位置排序拼行、大间隔制表符连，隐藏层/模板/批注/附件/签名不进，内部引用越界拒绝、ENTITY 声明拒绝、GBK 编码声明回落网页解码单点，文档/页数/片段/行数/抽出文字封顶，只有标题无正文不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内 OFD 嵌套不递归；续 ADR-897：.mobi/.azw/.azw3/.prc MOBI 电子书同口径展开——只抽书名/作者+正文为单个 .txt 进 typetype-import-mobi 缓存同封顶（入口只认 PalmDB 类型/创建者 BOOK/MOBI 与 TEXt/REAd 纯文本 PalmDOC，正文记录逐条 PalmDOC 有界解压拼回 HTML 复用网页抽取器，书名优先 EXTH 503 次 full name、作者 EXTH 100，extraDataFlags 尾部附加条目先剥，编码 65001/1252/回落本地文本单点，加密与 HUFF/CDIC 回空不破解，记录/行数/抽出文字封顶，只有书名无正文不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 本、坏文件明说退出 2，包内 MOBI 嵌套不递归；续 ADR-900：.xliff/.xlf/.sdlxliff/.tmx XLIFF/TMX 翻译文件同口径展开——只抽原文与译文句对为单个 .txt 进 typetype-import-xliff 缓存同封顶（1.2 trans-unit/2.0 segment 直接子项 source/target、无 source 时 seg-source 顶上，TMX 取 tu 下每个 tuv 的 seg 多语言轨逐条进；文件头/note/context-group/prop/alt-trans/ignorable 不进，行内代码标签 x/bx/ex/ph/it/sc/ec/cp/bpt/ept 整段跳过、g/mrk/pc/hi/sub 文字照进，未译只进原文、全文逐行去重保首现，根元素与后缀对账不冒充，ENTITY 声明拒绝、GBK 编码声明回落网页解码单点，条目/抽出文字封顶），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内翻译文件嵌套不递归；续 ADR-901：办公家族补齐同容器变体——OOXML 宏/模板/放映（.docm/.dotx/.dotm/.pptm/.potx/.potm/.ppsx/.ppsm/.xlsm/.xltx/.xltm）、ODF 模板与绘图（.ott/.otp/.ots/.odg/.otg）与扁平 ODF 单文件 XML（.fodt/.fodp/.fods/.fodg，根 office:document 与 body 类型和后缀对账、meta/settings/scripts/styles 跳过、ENTITY 声明拒绝、GBK 编码声明回落网页解码单点），同进 typetype-import-office 缓存同封顶，宏部件从不读、不执行只抽正文 XML，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文档明说退出 2，包内办公文档嵌套不递归，二进制 .xlsb 与旧 .doc/.ppt/.xls 不认；续 ADR-902：.rss/.atom/.rdf RSS/Atom/RDF 订阅源同口径展开——只抽频道/源标题与简介、条目标题与正文为单个 .txt 进 typetype-import-feed 缓存同封顶（全文 content:encoded/Atom content 优先于 description/summary 摘录不重复、全文为空回落摘要，Atom type=xhtml 真子元素按块断行 script/style/隐藏跳过、CDATA HTML 复用网页抽取器、纯文本按原行，链接/日期/GUID/作者/分类/附件不进，条目间空一行重复段落保留，根元素与后缀对账 .atom 只认 feed/.rdf 只认 RDF/.rss 认 rss 与 RDF，ENTITY 声明拒绝、GBK 编码声明回落网页解码单点，条目/抽出文字封顶，只有频道信息或条目只有链接不冒充，只读本地文件不联网抓取），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内订阅源嵌套不递归，JSON Feed/.opml 订阅清单不认；续 ADR-903：.enex Evernote/印象笔记导出同口径展开——只抽每篇笔记 title 与 content 的 ENML 正文为单个 .txt 进 typetype-import-enex 缓存同封顶（CDATA ENML 复用网页抽取器按块断行 script/style/隐藏跳过、真子元素序列化同路、纯文本按原行，en-crypt 加密块密文与 en-media 附件占位整段剔除，时间/标签/作者/来源链接/提醒/附件 base64 与文件名不进，笔记间空一行重复段落保留，根只认 en-export，ENTITY 声明拒绝、GBK 编码声明回落网页解码单点，笔记/抽出文字封顶，只有附件/元数据不冒充，只读本地文件），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2，包内笔记导出嵌套不递归；续 ADR-904：.xps/.oxps XPS 版式文档同口径展开——只抽标题/作者+逐页正文为单个 .txt 进 typetype-import-xps 缓存同封顶（入口只认 .fdseq→.fdoc→.fpage 页序、无 fdseq 回落 fdoc 自然序，Glyphs 按 Origin 位置排序拼行、大间隔制表符连，Canvas 平移累进、Opacity=0 子树不进，只有字形索引无 UnicodeString 跳过不猜，内部引用越界拒绝、ENTITY 声明拒绝、GBK 编码声明回落网页解码单点，文档/页数/片段/行数/抽出文字封顶，只有标题无正文不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内 XPS 嵌套不递归；续 ADR-905：.apkg/.colpkg Anki 卡组同口径展开——只抽牌组名与卡片字段文字为单个 .txt 进 typetype-import-anki 缓存同封顶（只读 collection.anki21/collection.anki2 数据库成员、媒体成员不打开，数据库内存 deserialize 只读查询 + VM 步数封顶，字段 HTML 复用网页抽取器、[sound:] 音频引用与填空提示剔除、LaTeX 包裹剥掉，标签/复习记录不进，笔记/抽出文字封顶，只有图片/音频不冒充，只有 zstd 压缩的 collection.anki21b 回空不猜），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内卡组嵌套不递归；续 ADR-906：.doc/.dot/.xls/.xlt/.ppt/.pps 旧版 Office（97–2003 OLE 复合文件）同口径展开——手写有界 CFB 读取（扇区/迷你扇区链防环）后按后缀对账抽流：.doc 只抽主故事（piece table 压缩片按文档语言代码页、域指令不进域结果进，页眉页脚脚注不进）、.xls 按 BOUNDSHEET 表序抽单元格（SST 共享字符串跨 CONTINUE、公式只取缓存值、隐藏表跳过、多表表名作段首，同 .xlsx 口径）、.ppt 只抽 SlideContainer 文本原子（大纲副本/母版/备注不进，同 .pptx 口径），单个 .txt 进 typetype-import-legacy-office 缓存同封顶，宏流从不打开、加密文档回空不破解，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内旧版文档嵌套不递归；续 ADR-907：.msg Outlook 邮件同口径展开——CFB 读取路径化（目录红黑树决定存储路径、子存储同名流不混淆、树缺失平铺回落，_cfb_streams 只回根下流）后只抽主题与正文为单个 .txt 进 typetype-import-msg 缓存同封顶（纯文本正文优先、HTML/压缩 RTF 正文只在无纯文本时顶上同 .eml alternative 口径，Unicode/8 位字符串两形、8 位按消息代码页解中文多 GBK，HTML 复用网页抽取器、LZFu/MELA 还原后复用 RTF 抽取器，元数据与附件数据不进、附件内嵌邮件递归抽主题与正文深度/封数封顶，只有主题或改扩展名的 .doc 不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内邮件嵌套不递归；续 ADR-910：.webarchive Safari plist 网页存档同口径展开——同走网页存档展开单点按后缀分派，plist 二进制/XML 两形只抽 WebMainResource 主资源与 WebSubframeArchives 子框架正文为单个 .txt 进 typetype-import-webarchive 缓存同封顶（主资源只认 text/html、application/xhtml+xml、text/plain，MIME 缺失作 HTML，编码优先 WebResourceTextEncodingName 声明 gbk 按 gb18030、未知回落网页解码单点，WebSubresources 资源部件与 URL/帧名不进，逐字重复框架只留一份，plist 引用别名按对象身份去重，框架数 100/深度 8/抽出文字 1600 万字符封顶，只有标题或改扩展名的普通 plist 不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内网页存档嵌套不递归；续 ADR-911：.vsdx/.vsdm/.vstx/.vstm/.vssx/.vssm Visio 绘图同口径展开——OPC zip 只抽标题/作者+逐页形状文字为单个 .txt 进 typetype-import-visio 缓存同封顶（入口只认 visio/document.xml 根 VisioDocument+页/母版部件、改扩展名的 zip/docx 不冒充，页序/页名走 pages.xml+rels 回落自然序、页名作段首单页默认名不带，无页文字回落母版模具名作段首，组合形状嵌套按文档序、Del/NoShow 隐藏形状整棵不进、形状名与数据字段不进，批注部件文字殿后，宏部件 vbaProject.bin/图片/外部引用从不读不执行，页 2000/形状 10 万/抽出文字 1600 万字符封顶，只有标题页名不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内绘图嵌套不递归；续 ADR-912：.drawio/.dio/.excalidraw/.svg/.svgz 图表同口径展开——标签文字抽单个 .txt 进 typetype-import-diagram 缓存同封顶（draw.io 只认 mxfile/mxGraphModel 根、压缩页 base64+raw deflate 有界解、mxCell value 与 object label 是标签、隐藏层/形状整棵不进、页名作段首单页默认名不带；Excalidraw 只认 type=excalidraw 元素表、文字元素按序进、frame 名照进、已删元素与图片数据不进；SVG 只认 svg 根、根级 title/desc 作首行、text 逐行进、defs/script/style/隐藏子树不进、.svgz 有界 gzip 解；ENTITY 声明拒绝，页 2000/元素 10 万/抽出文字 1600 万字符封顶，只有页名/frame 名/标题不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内图表嵌套不递归；续 ADR-913：.dxf CAD 图纸同口径展开——标注文字抽单个 .txt 进 typetype-import-dxf 缓存同封顶（组码/值成对流式扫，TEXT/MTEXT/ATTRIB/DIMENSION 覆盖/MLEADER 标注按文件序进，MTEXT 格式码剥壳、%% 码与 \U+XXXX 转义展开、字段表达式不冒充；关闭/冻结图层与隐形实体不进，具名块定义标注进、匿名/外部参照块不进，二进制 DXF 与 .dwg 不认，编码 UTF-8 优先、旧图纸按 $DWGCODEPAGE 代码页解，组码对 400 万/实体 10 万/抽出文字 1600 万字符封顶，只有图形不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内图纸嵌套不递归；续 ADR-914：.kml/.kmz/.gpx 地理标注同口径展开——地标与航点名称说明抽单个 .txt 进 typetype-import-geo 缓存同封顶（只认 kml/gpx 根，.kmz 取 doc.kml 主文档；Document/Folder 与 metadata 作段首、无可见要素不留孤标题，Placemark/Overlay 与 wpt/rte/trk 名称说明按文件序进，HTML 说明走网页抽取器、ExtendedData 属性写名值行，visibility=0 整棵不进，样式模板/视角/坐标/厂商扩展不进，NetworkLink 只进本地名称、href 从不抓取，要素 10 万/抽出文字 1600 万字符封顶，只有标题/坐标不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内标注嵌套不递归；续 ADR-915：.m3u/.m3u8/.pls/.cue/.xspf/.asx（及 .wax/.wvx/.wmx）播放列表同口径展开——曲目文字抽单个 .txt 进 typetype-import-playlist 缓存同封顶（#PLAYLIST/分组/专辑作段首无曲目不留孤标题，EXTINF 标题与 tvg-name、EXTART/EXTALB 补充、PLS 编号序、CUE 分轨、XSPF/ASX 曲目按序进，无标题以媒体文件主干顶替，HLS 分片与 no desc 不冒充，路径/链接/时长不进、远程地址从不抓取，编码走 decode_local_text 本地文本单点，曲目 10 万/抽出文字 1600 万字符封顶，只有段首/只有链接不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内播放列表嵌套不递归；续 ADR-916：.musicxml/.mxl/.mscz/.mscx 乐谱同口径展开——歌词与谱面文字抽单个 .txt 进 typetype-import-score 缓存同封顶（MusicXML partwise/timewise 与 MuseScore 主 Score 只认根、Excerpt 分谱副本不进，段首取曲名/作者、谱面文字取 direction words/框架与谱表文本，歌词按声部与段号分段一小节一行、syllabic 拼词中文连写 Latin 词界补空格，和弦符号/力度/指法/排版不进，条目 10 万/抽出文字 1600 万字符封顶，只有标题不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内乐谱嵌套不递归；续 ADR-917：.resx/.strings/.arb/.ftl/.mo 本地化翻译同口径展开——文案句子抽单个 .txt 进 typetype-import-localization 缓存同封顶（.resx 只认 root 下无 type/mimetype 的 data value、二进制资源与 resheader 不进；.strings 旧式文本与 plist 两形、键是原文句才与译文成对进、标识符键不进；.arb 只认带 @ 元数据的 JSON、@ 描述与 @@locale 不进；.ftl 消息与属性照进、注释与 placeable 不进、select 变体逐条展开；.mo 只认魔数对账的编译目录、文件头条目与 msgctxt 不进、复数形照进同 .po 口径；条目 10 万/抽出文字 1600 万字符封顶、全文逐行去重保首现，只有键名元数据不冒充，Qt .ts 撞后缀不认），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内本地化翻译嵌套不递归；续 ADR-918：.ps/.eps/.epsf PostScript 同口径展开——show 家族/TJ/'/"/glyphshow 操作数正文抽单个 .txt 进 typetype-import-postscript 缓存同封顶（只认 %!PS 头、DOS EPS 按头偏移取 PS 段预览图不读；DSC %%Title 与 pdfmark DOCINFO 的 Title/Author 作首行、无正文不冒充；别名过程与字符串变量实参照抽，TJ 大间距补空格，行界由 T*/Td 纵移/Tm/moveto 纵移/showpage 给出；字面/十六进制/ASCII85 三形串，UTF-16BE/UTF-8/GB18030/cp1252 解码；绝不执行，字体程序/BeginData/eexec/内联图片/RD 二进制段整段跳过，未显示字符串不进），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内 PostScript 嵌套不递归；续 ADR-919：音频后缀（.mp3/.flac/.ogg/.oga/.opus/.spx/.m4a/.m4b/.aac/.wav/.wave/.aif/.aiff/.aifc/.wma/.ape/.mpc/.wv/.tta/.ofr/.ofs/.tak/.dsf/.dff）内嵌歌词同口径展开——只 seek 读标签区（ID3v2 USLT/SYLT/CHAP、Vorbis comment、MP4 ilst ©lyr 与 Nero chpl、WAV/AIFF 块、ASF WM/Lyrics、APEv2、Lyrics3/ID3v1 补位）抽单个 .txt 进 typetype-import-audio 缓存同封顶（音频数据/封面图从不读入、整文件大小不设限，歌词优先、章节/简介兜底、歌名歌手作首行，只有歌名歌手不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内音频嵌套不递归；续 ADR-920：视频后缀（.mp4/.m4v/.mov/.qt/.mkv/.webm/.avi/.divx/.wmv/.asf/.flv/.f4v/.3gp/.3g2）内嵌字幕同口径展开——只 seek 走容器结构（MP4 字幕轨样本表 tx3g/stpp/wvtt 与碎片 trun、MKV EBML S_TEXT 块、AVI txts 块、FLV 脚本 AMF0、ASF CAPTION 命令）抽单个 .txt 进 typetype-import-video 缓存同封顶（音视频数据从不读入、整文件大小不设限，字幕优先、章节/简介兜底、片名作首行，多轨只选一条不拼凑，只有片名不冒充，位图字幕不抽），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内视频嵌套不递归；续 ADR-921：图片后缀（.jpg/.jpeg/.jpe/.jfif/.png/.gif/.webp/.tif/.tiff/.heic/.heif/.hif/.avif/.jxl/.jp2/.j2k/.psd/.psb/.dng/.cr2/.nef/.nrw/.arw/.srf/.sr2/.pef/.srw/.orf/.rw2/.raf）内嵌文字同口径展开——只 seek 走容器结构（JPEG 段 EXIF/XMP/扩展 XMP/IPTC/COM、PNG 文本块与 eXIf、GIF 注释与 XMP 应用扩展、WebP EXIF/XMP 块、TIFF/RAW IFD、PSD 资源段、HEIF/AVIF meta 项表、JXL/JP2 盒、RAF 内嵌预览）抽单个 .txt 进 typetype-import-image 缓存同封顶（像素数据从不读入、整文件大小不设限，标题作首行、说明/注释/关键词为正文、署名版权作尾行，只有标题不冒充，相机型号/日期/GPS 不进正文，不做 OCR），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内图片嵌套不递归；续 ADR-922：3D 模型后缀（.obj/.stl/.ply/.gltf/.glb/.dae/.3mf/.amf/.x3d/.wrl/.vrml/.step/.stp/.iges/.igs/.ifc/.3ds/.lwo/.usda/.usdz）内嵌文字同口径展开——文本形整读封顶、二进制形只 seek 走块结构（GLB JSON 块、3DS/LWO 块树、二进制 STL 头、PLY 头、3MF/USDZ zip 成员）抽单个 .txt 进 typetype-import-model 缓存同封顶（顶点/面片/坐标数据从不读入，标题作首行、名称/说明/注释为正文、署名版权作尾行，只有标题不冒充，软件名/日期/文件名不进正文），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内模型嵌套不递归；续 ADR-923：设计稿后缀（.sketch/.xd/.bmml）界面文字同口径展开——Sketch/XD zip 内页面/画板 JSON 成员合计封顶、Balsamiq XML 整读封顶，抽单个 .txt 进 typetype-import-design 缓存同封顶（页面/画板名作小节行、界面文字为正文，图层名/样式/图片数据从不读入，隐藏图层不进，只有小节行不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内设计稿嵌套不递归；续 ADR-924：.canvas/.tldr 白板同口径展开——JSON 整读封顶抽单个 .txt 进 typetype-import-board 缓存同封顶（Canvas 文本节点 markdown 原文与连线标签、tldraw 形状 text/richText 为正文，分组/页面/画框名作小节行，路径/URL/资产数据从不读入，只有小节行不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内白板嵌套不递归；续 ADR-925：.sqlite/.sqlite3/.db 数据库同口径展开——文件头魔数守卫、只读不可变连接逐表扫文本单元格抽单个 .txt 进 typetype-import-database 缓存同封顶（表名作小节行，数值/二进制单元格、内部表与全文索引影子表、口令/令牌类敏感列、纯 URL/UUID 从不进正文，只有表名不冒充），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内数据库嵌套不递归；续 ADR-926：.xml/.jsonl/.ndjson/.yaml/.yml/.toml/.ini/.cfg 结构化数据同口径展开——字符串值抽单个 .txt 进 typetype-import-structured 缓存同封顶（INI 节名作小节行，键名/数值/布尔、敏感与元数据键、纯 URL/UUID 值从不进正文，只有键名不冒充，XML 带 ENTITY 声明整份拒绝）；续 ADR-927：.plist/.properties/.desktop/.directory/.reg/.inf/.service 平台条目同口径展开——名称/说明/文案字符串抽单个 .txt 进 typetype-import-platform 缓存同封顶（键名/路径/数值/二进制、敏感与元数据键、纯 URL/UUID 值从不进正文，.desktop 只认 Name/GenericName/Comment/Keywords、.service 只认 Description、.inf 只认 [Strings]、.reg 须有导出文件头），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步，包内结构化数据嵌套不递归；续 ADR-928：同容器包变体全路认——zip 形 .zipx/.jar/.war/.ear/.aar/.apk/.ipa/.whl/.egg/.nupkg/.vsix/.xpi/.crx/.oxt/.appx/.msix/.alfredworkflow 与 tar 形 .box/.crate 进 ZIP/TAR_SUFFIXES，成员口径不变（只收文本/字体/快照、嵌套包不递归、从不执行包内代码，.crx 前缀头 zipfile 按拼接形读），顶层四路+三对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；成员确无可收类的 .gem/.cbz/.snupkg/.ova/.unitypackage/.appxbundle 不认；续 ADR-929：系统安装包全路认——.deb（ar + data.tar.*，须有 debian-binary，control 段与维护脚本不读）/.rpm（lead/header 跳过 + cpio 载荷 gzip/xz/bzip2/lzma/未压缩，安装脚本不读）收文本/字体/快照成员，成员口径同压缩包、深度放宽 8 层（字体包路径）、rpm 硬链接零大小占位跳过、载荷扫描封顶 1GiB，顶层四路+三对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；zstd 载荷与 .msi/.dmg/.pkg/.snap 不认；续 ADR-930：ISO 镜像全路认——.iso ISO9660 目录记录手写有界解析（Joliet UCS-2 长名优先、主卷 Rock Ridge NM 长名次之、8.3 名剥版本后缀兜底，both-endian 一致性校验，隐藏/关联/多 extent/交错/Rock Ridge 链接与特殊文件跳过，extent 越界与目录环有界）收文本/字体/快照成员，成员口径同压缩包、深度放宽 8 层，引导镜像不读不执行，顶层四路+三对话框过滤器+文件夹成员都认，命令行至多 20 个、坏镜像明说退出 2、usage 同步；纯 UDF 与 .dmg/.img 不认；续 ADR-931：Cabinet 包全路认——.cab 微软 Cabinet 手写有界解析（MSCF 魔数守卫、cbCabinet 定界、RESERVE 三级保留区与 PREV/NEXT 柜名串跳过、CFFOLDER/CFFILE/CFDATA 三表有界，folder 分块 stored/MSZIP deflate 前块字典链、只解需求区间只留需求切片，隐藏/系统/目录属性与跨柜续接文件跳过、成员名 UTF-8 标记/GBK 还原）收文本/字体/快照成员，成员口径同压缩包、深度放宽 8 层，顶层四路+三对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；Quantum/LZX folder 与 .msi/.dmg/.snap 不认；续 ADR-932：XAR 包全路认——.pkg/.xar 手写有界解析（xar! 魔数守卫、zlib TOC XML 解压长度对账与 ENTITY 拒绝、heap 成员段定界，成员编码 stored/gzip/bzip2/xz/lzma，Payload 按 cpio 载荷展开——cpio 迭代单点泛化 newc/odc 两形、RPM 同走此单点，Scripts/安装元数据不读不执行，组件包只展开一层且成员带组件名前缀）收文本/字体/快照成员，成员口径同压缩包、深度放宽 8 层，顶层四路+三对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；未知编码/zstd 载荷与 .msi/.dmg/.snap 不认；续 ADR-933：7z 包全路认——.7z 手写有界解析（签名头双 CRC 对账、明文/编码头、folder coder 图按 bind pair 走、solid 包顺序解压只留需求切片，Copy/LZMA/LZMA2/BZip2/Deflate stdlib 解码、LZMA 字典钳 256MiB）收文本/字体/快照成员，成员口径同压缩包、深度同压缩包 4 层，顶层四路+三对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；BCJ/Delta/PPMD/AES/ZSTD folder 与 .msi/.dmg/.snap 不认；续 ADR-934：ar/cpio 归档全路认——.ar/.a 手写有界解析（!<arch> 魔数守卫、GNU 长名表与 BSD #1/ 名字前缀、符号表跳过、链接模式成员跳过）与 .cpio/.cpio.gz/.bz2/.xz 走 cpio 迭代单点（newc/odc、多段拼接跳段间零填充）收文本/字体/快照成员，成员口径同压缩包（ar 深度 4 层、cpio 深度 8 层），顶层四路+三对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；thin ar、zstd 压缩 cpio 与 .rar/.msi/.dmg/.snap 不认；续 ADR-935：单文件压缩补 .Z（Unix compress LZW 手写有界流式解码，词典前缀链存表、块模式 clear 码与 8 码组对齐）与 .lzma（LZMA-Alone stdlib），.tar.Z/.taz/.tar.lzma 与 .cpio.Z/.cpio.lzma 同解码单点全路认，顶层四路+三对话框过滤器+文件夹成员同口径，命令行坏流明说退出 2、usage 同步；zstd/brotli/lzip 无 stdlib 解码不认；续 ADR-936：MDict 词典 .mdx 同口径展开——UTF-16 XML 头（版本/编码/加密标记守卫）+ 词条索引块 + 释义记录块手写有界 seek 解析（v1.2/v2.0、zlib/无压缩块、head/tail 跳过口径以块数/词条数/压缩总量对账自校验，词条序保真不去重，释义 HTML 复用网页抽取器、@@@LINK 跳转条与样式标记不进正文，词条/行/字数/解压扫描全封顶）抽单个 .txt 进 typetype-import-mdict 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；加密词典、LZO 块、v3.0 分块布局与 .mdd 资源包不认；续 ADR-937：StarDict 词典 .ifo 同口径展开——.ifo 头（标记行/版本守卫）+ 同主干 .idx/.idx.gz 索引 + .dict/.dict.dz 释义三件套手写有界解析（idxfilesize/wordcount 对账自校验、idxoffsetbits 32/64、sametypesequence 定序或字段自带类型字节、HTML/XDXF/KingSoft/Pango 复用网页抽取器、资源/二进制字段跳过、.syn 同义词共用目标释义，词条序保真不去重，词条/行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-stardict 缓存（键含三件套）同封顶，顶层四路+文本对话框过滤器+文件夹成员都认（.idx/.dict/.syn 本身不单独收），命令行至多 20 个、坏文件明说退出 2、usage 同步；缺件/对账不过不认；续 ADR-938：DSL 词典 .dsl/.dsl.dz 同口径展开——Lingvo/GoldenDict 词典源文本手写有界解析（UTF-16 带 BOM/UTF-8/GB18030 解码、dictzip gzip 有界解压、#NAME 卷首、顶格词头多同义词共用释义体、tab/空格缩进释义、词头花括号去括号留字、[m1]/[b]/[ref] 等标记剥掉留文字、[s] 资源与 {{}} 与 [*] 隐藏注释整段跳过、~ 还原首词头，词条序保真不去重，词条/行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-dsl 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；#INCLUDE 不跟随、.ann 与资源文件不认；续 ADR-939：dictd 词典 .index 同口径展开——dictd/GoldenDict 两件套（.index 索引头 + 同目录同主干 .dict/.dict.dz 释义）手写有界解析（索引行词头 + dictd base64 偏移/长度、dictzip gzip 有界解压、00database-short/info 作卷首、其余 00database- 元数据不进正文、释义首行与词头相同只留一份，词条序保真不去重，词条/行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-dictd 缓存（键含两件套）同封顶，顶层四路+文本对话框过滤器+文件夹成员都认（.dict/.dict.dz 本身不单独收），命令行至多 20 个、坏文件明说退出 2、usage 同步；缺件/索引行形不对不认）；续 ADR-940：XDXF 词典 .xdxf/.xdxf.dz 同口径展开——GoldenDict XML 词典（lexicon/ar/k/def，visual/logical 两形）ElementTree 有界解析（full_name 作卷首、description 与缩略语全称表不进正文，dtrn/ex/ex_orig/ex_transl/sr 结构分行、br 分行，tr/gr/kref/iref/co/abb/opt 行内标记剥掉留文字，词条序保真不去重，词条/行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-xdxf 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有词头没有释义不认）；续 ADR-941：TBX 术语库 .tbx 同口径展开——ISO 30042 术语交换格式（martif 旧代 termEntry/langSet/tig·ntig与 tbx 新代 conceptEntry/langSec/termSec 两形、带命名空间亦认）ElementTree 有界解析（文件头 title 作卷首、其余元数据不进正文，术语行在前、termNote 词性附行后、descrip 定义/语境/例句与 note在后、subjectField/source 元数据类型跳过，概念序保真不去重，概念/行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-tbx 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有单个术语没有释义与对应语不认）；续 ADR-942：TEI 学术文本 .tei 同口径展开——TEI P5 学术编辑/语料交换格式（teiHeader 元数据 + text 正文两段、teiCorpus 多篇）ElementTree 有界解析（题名作卷首、其余元数据不进正文，front/body/back 块元素各成一行、表格 row 的 cell 制表符连，note/del/fw/figDesc 编辑层跳过，choice 取规范形、app 只取 lem 底本读法，中文相邻空格清洗，行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-tei 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有题名没有正文不认）；续 ADR-943：DITA 技术文档 .dita/.ditamap 同口径展开——OASIS DITA 主题（topic/concept/task/reference/glossentry 等）与地图（map/bookmap）ElementTree 有界解析（根 title/booktitle 作卷首，shortdesc 与 body 块元素各成一行、表格 row 的 entry 制表符连、codeblock 保行，prolog 元数据/titlealts/related-links 导航/indexterm/编辑标记不进正文，menucascade 菜单链以「 > 」连；地图只出 topicref 的 navtitle 与 shortdesc、外链主题不跟随，keydef/reltable 不进正文，行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-dita 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有题名没有正文不认）；续 ADR-944：JATS 期刊论文 .nxml 同口径展开——NISO JATS article（PubMed Central 全文库）与 BITS book 同构 ElementTree 有界解析（front 只取 article-title/book-title 作卷首与 abstract 摘要块，journal-meta/contrib-group 等期刊作者元数据不进正文；body/back 块元素各成一行、表格 tr 的 td/th 制表符连、preformat/code 保行，fn 脚注/公式源/附件说明不进正文，sub-article 附属篇同口径续走，行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-jats 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有题名没有正文不认）；续 ADR-945：DocBook 文档 .dbk 同口径展开——OASIS DocBook 5 命名空间形与 DocBook 4 无命名空间形同认（book/article/chapter/section 等根，.xml 已走结构化口径只认专用扩展名 .dbk），ElementTree 有界解析（info 只取 title/subtitle 作卷首与 abstract 摘要块，authorgroup/author 等作者出版元数据不进正文；块元素各成一行、表格 row 的 entry 制表符连、programlisting/screen/literallayout 保行，footnote 脚注/索引词/公式源/目录不进正文，link/ulink 只留链文，行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-docbook 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有题名没有正文不认）；续 ADR-946：AbiWord 文档 .abw/.zabw 同口径展开——AbiWord 原生 XML（abiword 根、.zabw 为 gzip 压缩形有界解压，.xml 已走结构化口径只认专用扩展名），ElementTree 有界解析（metadata 只取 dc.title 作卷首，dc.creator 等作者元数据与 styles/lists/data 图片数据不进正文；section 里的 p 段落各成一行、c 字符运行与 a 链接只留文字、br 断行，表格 cell 按 top-attach 分行制表符连，footnote/field/bookmark/image 与页眉页脚不进正文，行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-abiword 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有题名没有正文不认）；续 ADR-947：GraphML 图 .graphml 同口径展开——图交换标准格式（graphml 根、key 声明属性、yEd y:NodeLabel/y:EdgeLabel 同认，.xml 已走结构化口径只认专用扩展名），ElementTree 有界解析（图级 title/name 作卷首，节点 label/name/title 各成一行、description/comment/note 随节点，边拼两端节点标签关系行，hyperedge 端点顿号连，嵌套图按文档序，数值/布尔属性与颜色坐标、未声明 key 的 data、locator 外链不进正文，key default 缺 data 时回落，行/字数/扫描全封顶、超封顶整份拒绝）抽单个 .txt 进 typetype-import-graphml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有图题没有标签不认）；续 ADR-948：GEDCOM 家谱 .ged 同口径展开——家谱交换标准格式（HEAD 头、INDI 人物/FAM 家庭/NOTE 备注记录，行格式「层级 [@引用@] 标签 值」），行解析有界抽取（姓名去斜杠姓氏、事件拼「姓名 · 事件：日期，地点」、配偶/子女关系行、备注 CONT/CONC 续接与指针就地展开、SOUR 题名/作者/原文；软件信息/提交者/性别等非文本不进正文，ANSEL/无 BOM UNICODE 编码特判，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-gedcom 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有题名没有人物不认）；续 ADR-949：GeoJSON/TopoJSON 地理数据 .geojson/.topojson 同口径展开——地理数据交换标准格式（FeatureCollection/Feature 的 properties 载地名与说明、geometry 载坐标，TopoJSON 为 Topology 图层形），有界 JSON 解析抽取（名称/说明/其余字符串属性行，HTML 说明走网页抽取器，坐标/样式键/机器 id/数值属性不进正文，后缀与内容形不符整份拒绝，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-geojson 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有集合题名/只有坐标不认）；续 ADR-950：OSM 地图数据 .osm 同口径展开——OpenStreetMap 地图数据交换格式（node/way/relation 以 tag 键值对载地名与说明、lat/lon 与 nd/member 载几何引用），XML 解析抽取（名称/说明/人读标签行，HTML 说明走网页抽取器，坐标/引用/分类代码/编辑元数据不进正文，根不是 osm/osmChange 整份拒绝，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-osm 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有坐标分类不认）；续 ADR-951：GML 地理标记 .gml 同口径展开——OGC 地理标记交换格式（gml/wfs/ogr FeatureCollection 以 featureMember/featureMembers/member 包要素，要素以 gml:name/gml:description 与应用 schema 属性元素载地名说明、几何元素载坐标），XML 解析抽取（集合/要素名称先行、说明随后且 HTML 说明走网页抽取器、其余人读属性写「名：值」，几何子树/机器 id/样式元数据/纯 URL/纯数值不进正文，根不是 FeatureCollection/成员容器/单个要素形整份拒绝，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-gml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有几何/只有集合题名不认）；续 ADR-952：DBF 属性表 .dbf 同口径展开——dBASE 表格/Shapefile 属性表（定宽字段记录载地名说明），定宽记录解析抽取（NAME 先行、其余名称/说明随后且 HTML 说明走网页抽取器、其余人读字段写「名：值」，数值/日期/逻辑/备注指针/机器 id/编码字段/纯 URL/纯数值不进正文，表头/字段描述不合 dBASE 形整份拒绝，已删记录不进，编码认同名 .cpg 与语言驱动号、无标记 UTF-8 优先 GB18030 回落，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-dbf 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有数值分类不认，备注伴随文件不跟随）；续 ADR-953：TCX 运动记录 .tcx 同口径展开——Garmin Training Center 运动记录（Activity Notes/Lap Notes、Course Name/Notes/CoursePoint、Workout Name/Step Name 载活动名与备注），XML 解析抽取（名称先行、备注随后且 HTML 备注走网页抽取器，同活动内重复备注不重复，轨迹点数值/运动分类代码/设备与作者元数据/厂商扩展不进正文，根不是 TrainingCenterDatabase 整份拒绝，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-tcx 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有轨迹数值/只有设备作者元数据不认，包内不递归）；续 ADR-954：HWPX 文档 .hwpx 同口径展开——Hancom Hangul 的 OWPML 文档（zip 容器，Contents/section*.xml 的 hp:p/hp:t 载正文、content.hpf 载题名与节序），zip+XML 解析抽取（题名先行、正文段落按节序、表格行制表符连格且题注与图形文字照收，韩文词间空格保留只压连续空白，样式/预览截断文本/页眉页脚/脚注尾注/公式脚本/控件参数不进正文，包内无 section 或节根不是 sec 不认，行/字数/节数/扫描全封顶）抽单个 .txt 进 typetype-import-hwpx 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；只有题名没有正文不认，包内不递归；续 ADR-955：OpenOffice.org 1.x/StarOffice XML 家族 .sxw/.stw/.sxg/.sxc/.stc/.sxi/.sti/.sxd/.std 并入办公文档展开单点——ODF 前身（zip 容器，content.xml 根 office:class 与后缀对账，改扩展名的 ODF/互改四类不冒充），正文/表格/幻灯/绘图文字同 ODF 口径抽取（text:tab-stop 同 text:tab、font-decls 跳过，样式/元数据/脚本/脚注批注/修订/备注不进正文），办公成员 XML 拒绝口径改带 ENTITY 才拒（1.x 真文档带外部 DTD DOCTYPE，expat 不跟随），顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；公式 .sxm 不认，包内不递归；续 ADR-956：Scribus 文档 .sla/.scd 同口径展开——桌面排版单文件 XML（根 SCRIBUSUTF8NEW/SCRIBUSUTF8/SCRIBUS + DOCUMENT，正文在 PAGEOBJECT 文本框 StoryText/ITEXT CH，1.4 及以前直属 ITEXT 与 CH 段落控制符（&#x5; 引用解析前归一换行）同口径，嵌套框照收），XML 解析抽取（题名先行、文本框文档序框间空一行、para/breakline 分段分行，母版页对象/样式/颜色/字体定义不进正文，根形不符/只有题名/只有母版件不认，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-scribus 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-957：Krita 文档 .kra/.krz 同口径展开——绘画原生 zip 容器（maindoc.xml 根 DOC/IMAGE 对账、documentinfo.xml 题名与摘要先行、形状/矢量图层 content.svg 的 text 元素按成员自然序块间空一行，图层名/像素/合并预览不进正文，无文字形状/根形不符不认，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-krita 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-958：KiCad 设计文件 .kicad_sch/.kicad_pcb/.kicad_sym/.kicad_mod 同口径展开——S 表达式纯文本（后缀与根节点对账、标题栏题名与注释先行、文字/标签/元件值与说明/符号名/封装说明与用户文字文档序同文去重，库定义/位号/封装路径/坐标几何不进正文，只有标题栏/根形不符/括号不配平不认，行/字数/扫描全封顶）抽单个 .txt 进 typetype-import-kicad 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-959：FreeCAD 文档 .FCStd 同口径展开——zip 容器 Document.xml（根 Document 对账、文档标签与注释先行、对象改名标签/注释/说明/标注文字/电子表格文字格文档序同文去重，自动标签/公式/纯数字格/形状与视图不进正文，只有几何/根形不符不认，行/字数/元素全封顶）抽单个 .txt 进 typetype-import-freecad 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-960：GIMP 文档 .xcf 同口径展开——gimp xcf 头对账（v4 精度/v11 64 位指针/CinePaint v100 不认）、图像注释寄生虫先行、文字图层寄生虫 text/markup 按图层表序块间空行同文去重，像素瓦片/图层名/通道/路径不进正文，没有文字图层/头形不符不认，图层/属性/寄生虫/行/字数全封顶且只 seek 读结构）抽单个 .txt 进 typetype-import-gimp 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-961：InDesign IDML 文档 .idml 同口径展开——mimetype/designmap/故事三件对账、XMP 题名先行、故事按跨页 TextFrame 的 ParentStory 阅读序块间空行（未上版随后、只挂母版页的故事与样式/字体/几何/BackingStory 不进正文，运行词中切分不补空格、Br 段内换行、表格/脚注随段），没有故事正文/包形不符不认，故事/行/字数/元素全封顶）抽单个 .txt 进 typetype-import-idml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；包内不递归；续 ADR-962：Illustrator 文档 .ai/.ait 同口径展开——按文件头分发，现代 PDF 兼容形走 PDF 单点逐画板抽文字层（PieceInfo 私有编辑数据从不读，未勾 PDF 兼容/文字已转曲不认）、旧版 PostScript 形走 PostScript 单点抽 Tx/TX 文本算子（%%BeginPrivate 与 %%EOF 后私有副本不扫防同文重复，路径文字逐字 Tm 单字缓冲不断行），头形不符不认）抽单个 .txt 进 PDF/PostScript 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-963：MindManager 导图 .mmap/.mmat（zip 包 Document.xml）与 .xmmap/.xmmat（同一 XML 裸存）同口径展开——中心/子/标注/浮动主题按缩进层级、Notes XHTML 备注缩进一层跟随、关系/边界标签作顶层节点，样式/图标/任务/附件不进正文，根形不符/没有主题文字不认）抽单个 .txt 进 typetype-import-mmap 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；包内不递归；续 ADR-964：SimpleMind 导图 .smmx（zip 包 document/mindmap.xml / 同一 XML 裸存）同口径展开——topics 扁平列表靠 @parent 指回 @id 建树（中心主题 parent=-1 可多个、孤儿回顶层、环靠已访集断开）、主题 @text 与 rtf1 行内标记/\N 换行解码、备注缩进一层跟随、标签并标题行尾、跨连线标签作顶层节点，样式/图标/位置/附件不进正文，根形不符/没有主题文字不认）抽单个 .txt 进 typetype-import-smmx 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；包内不递归；续 ADR-965：CmapTools 概念图 .cxl（XML，concept/linking-phrase/connection 三表靠 id 互指）同口径展开——命题链概念—连接词—概念成行（proposition-list 优先、无则由连接表配对、概念直连成箭头行）、孤立概念殿后、res-meta 题名居首，样式/位置/资源链接不进正文，根形不符/没有概念文字不认）抽单个 .txt 进 typetype-import-cxl 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏包明说退出 2、usage 同步；包内不递归；续 ADR-966：GEXF 图 .gexf（Gephi 图交换 XML，nodes/edges 靠 id 互指）同口径展开——meta 说明居首、节点标签逐行、边按方向拼关系行（有向箭头/无向横线/双向双箭头，边标签缀后）、attributes 声明的文本型 attvalues 作「题：值」行随节点/边，数值/布尔/颜色/坐标/viz/权重/creator 不进正文，根形不符/没有节点与边文字不认）抽单个 .txt 进 typetype-import-gexf 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-967：XGMML 图 .xgmml（Cytoscape 图交换 XML，根 graph 带 @label/@directed、node/edge 靠 id 互指）同口径展开——图题与图级文本 att 居首、节点标签逐行（子图同走）、边按 @directed 拼关系行（有向箭头/无向横线，边标签缀后）、文本型 att 作「名：值」行随节点/边，数值/布尔/graphics/RDF 元数据不进正文，根形不符/没有节点与边文字不认）抽单个 .txt 进 typetype-import-xgmml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-968：TGF 图 .tgf（Trivial Graph Format 纯文本图，# 单独一行分隔节点表与边表、靠 id 互指）同口径展开——节点标签逐行、边按无向拼关系行（横线，边标签缀后；端点无标签或未定义只出边标签），# 开头其余行作注释、缺分隔行整份按节点表，id 本身不进正文，编码走本地文本单点，没有节点行/没有节点与边文字不认）抽单个 .txt 进 typetype-import-tgf 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-969：Graphviz 图 .gv（DOT 语言 digraph/graph 语句块，节点/边文字在 label、无 label 时节点名本身即显示文字；.dot 已是旧版 Word 模板只认 .gv）同口径展开——图题与子图题居首、节点标签按首现序逐行（重定义取末个 label）、边按 ->/-- 拼关系行（箭头/横线，边标签缀后，链式边逐段、子图端点展开为其节点集），node/edge 默认属性只影响其后新建对象、端口与注释不进正文、HTML 标签剥标签取文，没有节点/没有图题与节点边文字/形不符不认）抽单个 .txt 进 typetype-import-gv 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-970：Pajek 图 .net（*Network 题、*Vertices 节点表、*Arcs/*Edges 边表及 arcslist/edgeslist/matrix 形，文字在节点引号标签与边 l 标签、多关系段名作边标签；后缀泛用，须有 *Vertices 段、形不符整份拒绝）同口径展开——网络题居首、节点标签按首现序逐行（重定义取末个标签、无标签节点 id 不进正文）、边按有向/无向拼关系行（箭头/横线，边标签缀后，端点无标签或未定义只出边标签），坐标/权重/颜色等绘图参数与 % 注释不进正文，没有节点段/没有节点与边文字不认）抽单个 .txt 进 typetype-import-pajek 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-971：SIF 图 .sif（Cytoscape 简单交互格式，每行「源 关系 目标…」或孤立节点一行，制表符分隔时节点名可含空格、否则按空白分，两字段行形不符整份拒绝）同口径展开——节点按首现序逐行去重、关系按无向拼行（横线，关系类型缀后，同文关系不去重），没有节点文字不认）抽单个 .txt 进 typetype-import-sif 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-972：LEDA 图 .gw/.lgr（LEDA/GraphWin 纯文本图，*.GRAPH 头+节点/边类型行+-1 有向/-2 无向，节点/边数据在 |{ }| 里，.gw 尾部 GraphWin 布局段用户标签在数据为空时补位）同口径展开——节点标签逐行不去重、边按方向拼行（箭头/横线，边标签缀后，端点无标签只出边标签），头/计数/端点越界形不符整份拒绝、布局段形不符只丢布局标签，没有节点文字不认）抽单个 .txt 进 typetype-import-leda 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-973：Tulip 图 .tlp（Tulip 的 S 表达式纯文本图，(tlp "2.0" …) 包裹或裸形、(nodes …)/(edge …) 靠 id 互指，文字在 string 型 property 的 viewLabel 与自定义字符串属性、comments 说明与 cluster 子图名里）同口径展开——说明与子图名居首、节点标签逐行不去重（自定义字符串属性作「题：值」随节点/边，view* 绘图属性除 viewLabel 外不进正文，缺省值按 property default 补位）、边按有向拼箭头行（边标签缀后，端点无标签只出边标签），括号不配平/nb 计数不符/端点或属性 id 越界/重复 id 形不符整份拒绝，没有节点文字不认）抽单个 .txt 进 typetype-import-tulip 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-974：GUESS 图 .gdf（GUESS 的类 CSV 纯文本图，nodedef>/edgedef> 两段头声明列、逐行节点/边、端点靠 name 互指，文字在 label 与自定义字符串属性列里）同口径展开——节点文字取 label（无 label 列取 name）、自定义字符串属性作「题：值」随节点/边（颜色/坐标/尺寸等绘图列与数值布尔列不进正文，缺值按列 DEFAULT 补位）、边按 directed 拼箭头/无向线（边标签缀后，端点无文字只出边标签），没有 nodedef/列数越界/节点重名/端点不在节点表形不符整份拒绝，没有节点文字不认）抽单个 .txt 进 typetype-import-gdf 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-975：UCINET DL 图 .dl（UCINET 的 Data Language 纯文本，dl 头声明维度 n/nr/nc/nm、布局 format 与标签 labels/row/column/matrix labels 或 labels embedded，data: 后是矩阵值或边/节点表，文字全在标签里）同口径展开——节点标签逐行出（矩形二模先行后列）、非零关系拼箭头行（upperhalf/lowerhalf 对称矩阵拼无向线、多矩阵 matrix labels 作标题行），没有 dl/data:、维度或标签数对不上、编号越界、埋入标签不在标签表、数值个数对不上形不符整份拒绝，没有标签也没埋标签的纯数字图没有节点文字不认）抽单个 .txt 进 typetype-import-dl 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-976：PlantUML 图 .puml/.plantuml（PlantUML 纯文本图示源码，@start…/@end… 配对块，时序/类/组件/活动/思维导图等文字全在源码里）同口径展开——标题/页眉页脚/图例、参与者与元素声明标签（别名回指声明标签）、消息与关系拼箭头行（标签缀后、反向箭头交换端点）、注释/分组/分隔/活动标签/思维导图节点逐行出，Creole 与 HTML 标记剥净、注释与 skinparam/预处理指令不进正文、外部 !include 不读；没有配对块、块名对不上、注释块未闭合形不符整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-puml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-977：Mermaid 图 .mmd/.mermaid（Mermaid 纯文本图示源码，首行图类型后声明节点/参与者、写边与消息、标题与注释，文字全在源码里）同口径展开——前置元数据标题/标题/无障碍说明、节点与参与者声明标签（别名回指声明标签）、边与消息拼箭头行（标签缀后、无向线拼「—」）、分组/备选/分段、类成员/实体属性/甘特任务/思维导图节点/git 提交/时间线事件逐行出，引号/HTML/Markdown 标记剥净、注释与 init 指令/样式行不进正文；没有可认图类型头、块未闭合形不符整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-mmd 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-978：D2 图 .d2（D2 纯文本图示源码，形状声明、容器块、连线与块字符串，文字全在源码里）同口径展开——形状与容器声明标签（块内 label 顶替容器名）、连线拼箭头行（端点回指声明标签、声明可写在引用之后、标签缀后、无向拼「—」、双向拼「↔」）、sql_table/class 字段拼「名：类型」、tooltip 与块字符串逐行出，引号/HTML/Markdown 标记剥净、注释与样式/布局/引用键及 classes/vars/style 块、通配与外部 import 不进正文且不读外部文件；块未闭合/语句形不符整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-d2 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-979：BPMN 图 .bpmn（BPMN 2.0 流程图 XML 交换形，根 definitions，参与者/泳道/事件/任务/网关/子流程靠 id 互指）同口径展开——参与者/泳道/节点名按文档序逐行、顺序流/消息流拼箭头行（端点回指 @name、流名缀后）、association 拼横线行、数据关联同箭头行、注释与 documentation 逐行出，图元坐标/扩展元素/条件与脚本表达式/入出引用不进正文；根形不符/没有 process 等容器整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-bpmn 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-980：DMN 决策模型 .dmn（DMN 决策模型 XML 交换形，根 definitions，决策/输入数据/业务知识模型/知识来源/决策服务靠需求元素以 href 互指）同口径展开——模型名与各元素名按文档序逐行、需求拼箭头行（被需求方 → 需求方）、association 拼横线行、决策表出表头行与规则行（输入条目 → 输出条目、注释缀后）、字面表达式/上下文条目/调用绑定/关系表逐行出，图元（DMNDI）/扩展元素/类型引用/变量名不进正文；根形不符/没有 DRG 元素整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-dmn 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-981：CMMN 案例模型 .cmmn（CMMN 案例管理模型 XML 交换形，根 definitions，case 下 planItem 引用阶段/任务/里程碑/事件监听定义，sentry 以 onPart/ifPart 挂入口/出口准则）同口径展开——模型/案例/阶段/任务/里程碑/事件监听/角色/案例文件项名按文档序逐行、入口准则拼箭头行（来源 → 计划项，条件缀后）、出口准则缀（退出）、计划项控制规则与定时表达式逐行出、association 拼横线行，图元（CMMNDI）/扩展元素不进正文、计划项无名不重复出定义名；根形不符/没有 case 整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-cmmn 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-982：ArchiMate 架构模型 .archimate（Open Group 交换形与 Archi 原生形同认，根 model，element 元素、relationship 关系以 source/target 互指、view/图元素是视图）同口径展开——模型/元素/视图名按文档序逐行、关系拼箭头行（来源 → 目标，关系名缀后）、说明/用途逐行出、属性出「键：值」行（交换形按 propertyDefinitionRef 解键名），图元节点/连线、组织结构、属性定义本身不进正文、引用悬空不出假行；根形不符/没有元素关系视图整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-archimate 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-983：UML XMI 模型 .xmi/.uml（XMI 交换形根 xmi:XMI 内 uml:Model 与 Eclipse UML2 根 uml:Model 同认，packagedElement 以 xmi:type 分型、xmi:id 互指）同口径展开——命名元素按文档序逐行、属性出「名：类型 = 默认值」、操作出「名（参数）→ 返回」、泛化/依赖/实现/包含/状态迁移/活动边拼箭头行、关联以两端类型拼「—」行、注释/约束正文逐行出，xmi:Extension 图与构造型应用不进正文、引用悬空不出假行；根形不符/没有 UML 元素整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-xmi 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-984：EMF Ecore 元模型 .ecore（根 ecore:EPackage，eClassifiers 以 xsi:type 分 EClass/EEnum/EDataType、eType 以 #//名互指、eSuperTypes 指父类）同口径展开——包/类/枚举/数据类型按文档序逐行、属性/引用出「名：类型 [下限..上限] = 默认值」、操作出「名（参数）→ 返回」、父类拼箭头行、枚举值与 documentation 注解正文逐行出，非文档注解与泛型界不进正文；根不是 EPackage/没有分类器整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-ecore 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-985：OWL 本体 .owl（RDF/XML 根 rdf:RDF 或 OWL/XML 根 Ontology，实体以 IRI 互指、label/comment 注解、Restriction 限制）同口径展开——实体按文档序逐行、父类/父属性/个体类型拼箭头行、限制出「属性（存在/任意/取值/基数 目标）」、等价/不交/逆属性/定义域/值域/个体断言逐行出，导入只出被导入名不联网拉取，前缀声明与版本字段不进正文；根不是 RDF/Ontology/没有实体整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-owl 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-986：Turtle RDF .ttl（@prefix 声明 + 主谓宾三元组，;/, 省略、[] 空白节点、() 集合、字面量语言标签/数据类型）同口径展开——主体按文档序逐行（同主体多句合并）、标签/注释随行、类型/父类/父属性拼箭头行、空白节点限制出「属性（存在/任意/取值/基数 目标）」、集合以、连、等价/不交/逆属性/定义域/值域/导入与一般断言逐行出，前缀/基址声明与版本字段不进正文，编码走 decode_local_text；没有三元组/句法损坏整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-ttl 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-987：JSON-LD .jsonld（@context 词条定义 + @id/@type 节点、@graph 图、嵌套节点、@list/@set、@value 值对象、@reverse 反向关系）同口径展开——主体按文档序逐行（同 @id 多处合并）、标签/注释随行、类型/父类/父属性拼箭头行、嵌套空白节点限制出「属性（存在/任意/取值/基数 目标）」、@list 以、连、等价/不交/逆属性/定义域/值域/导入与一般断言逐行出，远程 @context 永不联网拉取、版本字段不进正文，编码走 decode_local_text、解析走 bounded_json_loads；不是 JSON/没有 JSON-LD 标记整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-jsonld 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-988：N-Triples/N-Quads .nt/.nq（逐行主谓宾三元组、.nq 多一列图名，词元只有 IRI/空白节点/字面量）同口径展开——主体按首次出现序逐行（同主体多行合并、.nq 按图分段出图名行）、标签/注释随行、类型/父类/父属性拼箭头行、被引用的空白节点内联（限制出「属性（存在/任意/取值/基数 目标）」、集合 first/rest 链以、连）、等价/不交/逆属性/定义域/值域/导入与一般断言逐行出，版本字段不进正文，编码走 decode_local_text；任一行句法损坏整份拒绝，没有可抽文字不认）抽单个 .txt 进 typetype-import-nt 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-989：TriG .trig（Turtle 超集 + 命名图块 GRAPH 图名 { … }/图名 { … }/裸 { … } 默认图，块内 Turtle 三元组末句可省句点、空图块合法，指令只在顶层，GRAPH 大小写宽容）同口径展开——复用 Turtle 解析机器（_ttl_lines 的 trig 形参、主体带图键、渲染共用一份，.ttl 出现 { 仍整份拒绝），按图分段出图名行（空白节点图名不产段头、默认图不带段头，同图同主体合并、主体按首次出现序）、标签/注释随行、类型/父类/父属性拼箭头行、空白节点限制出「属性（存在/任意/取值/基数 目标）」、集合以、连、等价/不交/逆属性/定义域/值域/导入与一般断言逐行出，版本字段不进正文，编码走 decode_local_text；句法损坏（图块未闭合/GRAPH 缺图名或缺 {/块内坏三元组/顶层多余 }）整份拒绝，没有三元组/没有可抽文字不认）抽单个 .txt 进 typetype-import-trig 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-990：SPARQL .rq/.sparql（PREFIX/BASE 声明 + SELECT/ASK/CONSTRUCT/DESCRIBE 查询与 INSERT/DELETE 更新，WHERE 块三元组模式 ;/, 省略、OPTIONAL/UNION/GRAPH/MINUS/SERVICE 分组、FILTER/BIND/VALUES 附条件、属性路径与子查询）同口径展开——查询变量作首行、三元组模式逐行出「主体 谓词 宾语」（变量去 ?/$、前缀名/IRI 取本地名、a 出「是」、字面量取正文），可选/或/图/服务/排除/条件作段头，筛选/绑定/取值/分组/排序/上限逐行出，前缀与基址声明不进正文；句法损坏、没有三元组模式（DESCRIBE 除外）、没有可抽文字整份拒绝）抽单个 .txt 进 typetype-import-sparql 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-991：GraphQL .graphql/.gql（schema/scalar/type/interface/union/enum/input/directive 与 extend 扩展 + query/mutation/subscription/fragment 可执行定义，描述字符串在定义与字段之前）同口径展开——描述正文逐行出，标量/类型/接口/枚举/输入作段头（实现关系同行），字段逐行出「字段名(参数: 类型 = 默认) 返回类型」，联合成员顿号连，操作出「查询/变更/订阅 名称」+ 变量行，选取字段逐行出（别名与原名同出、参数值去 $ 与引号），片段与内联片段作段头，@deprecated 出已弃用原因；句法损坏、没有定义、没有可抽文字整份拒绝）抽单个 .txt 进 typetype-import-graphql 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-992：Protobuf .proto（syntax/package/import/option 与 message/enum/service/extend 定义、oneof/map/reserved/group）同口径展开——注释正文逐行出，消息/枚举/服务作段头，字段逐行出「字段名 类型 编号」（可选/必填/重复、map 类型、已弃用/默认值附注），保留范围与扩展范围逐行出，rpc 出「方法 名称 请求 返回 响应」（流式标注）；句法损坏、没有定义、没有可抽文字整份拒绝）抽单个 .txt 进 typetype-import-proto 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-993：Thrift .thrift（include/namespace 与 typedef/const/enum/struct/union/exception/service 定义、字段编号与必填/可选、容器类型）同口径展开——注释正文逐行出，结构体/联合体/异常/枚举/服务作段头，字段逐行出「字段名 类型 编号」（默认值/注解字符串附注），类型别名与常量逐行出，方法出「方法 名称 参数 返回 类型」（单向/抛出标注）；句法损坏、没有定义、没有可抽文字整份拒绝）抽单个 .txt 进 typetype-import-thrift 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-994：Cap'n Proto .capnp（文件 ID 与 $注解、using 导入、struct/interface/enum/annotation/const 定义、字段 @编号与类型、union/group 嵌套、泛型参数）同口径展开——注释正文逐行出，结构体/接口/枚举作段头，字段逐行出「字段名 类型 编号」（默认值/注解字符串附注），导入/别名/常量逐行出，方法出「方法 名称 编号 参数 返回 结果」；句法损坏、没有定义、没有可抽文字整份拒绝）抽单个 .txt 进 typetype-import-capnp 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-995：FlatBuffers .fbs（include/namespace、table/struct/enum/union/rpc_service 定义、字段类型/默认值/括号属性、root_type 与文件扩展名/标识）同口径展开——注释正文逐行出，表/结构体/枚举/联合体/服务作段头，字段逐行出「字段名 类型」（默认值/属性附注），导入/命名空间/根类型逐行出，方法出「方法 名称 参数 返回 结果」；句法损坏、没有定义、没有可抽文字整份拒绝）抽单个 .txt 进 typetype-import-fbs 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-996：Avro .avsc/.avpr（record/enum/fixed 命名类型、array/map/union 复合类型、字段 doc/default/order/aliases、logicalType、协议 types/messages）同口径展开——doc 正文逐行出，记录/枚举/定长/协议作段头（命名空间/别名/默认值附注），字段逐行出「字段名 类型」（默认值/顺序/别名附注，嵌套命名类型随字段之后展开），枚举符号逐行出，消息出「消息 名称 参数 返回 结果」；JSON 损坏、形状不对、没有命名定义、没有可抽文字整份拒绝，JSON 走 bounded_json_loads 有界单点）抽单个 .txt 进 typetype-import-avro 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-998：XML Schema .xsd（element/complexType/simpleType/attribute 命名定义、sequence/choice/all 组合器、restriction 约束面、annotation/documentation 说明）同口径展开——documentation 正文逐行出，目标命名空间作段头，元素/属性逐行出「元素 名 类型」（引用/默认/固定/出现/可空/抽象/必填附注，匿名嵌套类型随其后展开），复杂/简单类型作段头，组合器与约束面逐行出，导入/包含只出命名空间与文件名不联网拉取，键/唯一/键引用出选择器与字段路径；XML 损坏、根不是 schema、定义缺名、没有命名定义、没有可抽文字整份拒绝，XML 走 _parse_outline_xml 有界单点）抽单个 .txt 进 typetype-import-xsd 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-999：RELAX NG .rng（grammar/start/define 命名定义、element/attribute 名类、group/interleave/choice 组合器、a:documentation 说明）同口径展开——documentation 正文逐行出，默认命名空间作段头，定义/开始逐行出，元素/属性逐行出「元素 名」（任意名/命名空间名类与除外随行、属性默认值附注），组合器与文本/空/不允许逐行出，数据类型与参数、固定值、引用/父引用/外部引用逐行出，包含只出文件名不联网拉取、覆盖定义随其后展开；XML 损坏、根不是 grammar、定义缺名、没有命名定义、没有可抽文字整份拒绝，XML 走 _parse_outline_xml 有界单点）抽单个 .txt 进 typetype-import-rng 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1000：Schematron .sch（schema/pattern/rule 校验规则、assert/report 条件与提示消息、let/param 变量、phase/active 规则集、diagnostics 诊断说明）同口径展开——title/p 正文逐行出，命名空间逐行出，模式/规则逐行出，断言/报告逐行出「断言 条件 消息」（value-of/name 占位随行），变量/参数、阶段与启用模式、诊断逐行出，包含只出文件名不联网拉取；XML 损坏、根不是 schema、规则缺 context、断言缺 test、没有规则、没有可抽文字整份拒绝，XML 走 _parse_outline_xml 有界单点）抽单个 .txt 进 typetype-import-sch 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1001：DTD .dtd（ELEMENT 内容模型、ATTLIST 属性类型与默认值、ENTITY 实体、NOTATION 记法）同口径展开——注释正文逐行出，元素逐行出「元素 名 内容模型」，属性逐行出「属性 元素.属性 类型 默认值」，实体/参数实体逐行出值，外部实体与记法只出公共标识与文件名不联网拉取，参数实体引用逐行出，INCLUDE 段内声明照抽、IGNORE 段整段跳过；声明损坏、未知声明、裸文本、没有声明、没有可抽文字整份拒绝，解码走 decode_local_text）抽单个 .txt 进 typetype-import-dtd 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1002：RELAX NG 紧凑语法 .rnc（namespace/datatypes 声明、include 包含、start 与命名定义、element/attribute 名类与组合器）同口径展开——注释与文档注解逐行出，命名空间/数据类型/包含逐行出（包含与外部只出文件名不联网拉取），开始/定义逐行出，元素/属性逐行出（名类含选择与除外，a:defaultValue 注解作属性默认值），组/交叠/选择与可选/零或多/一或多逐行出，引用/父引用/文本/空/不允许/混合/列表逐行出，数据类型与参数逐行出、除外模式随后，值逐行出；语法损坏、未知声明、没有开始或命名定义、没有可抽文字整份拒绝，解码走 decode_local_text）抽单个 .txt 进 typetype-import-rnc 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1003：YANG 数据建模 .yang（RFC 7950 module/submodule、namespace/prefix、import/include 与 container/list/leaf/typedef/rpc 等定义语句）同口径展开——每语句一行「中文标签 + argument」，嵌套按文档序扁平逐行，description 与 //、/* */ 注释逐行出，import/include 只出模块名不跟随，带前缀扩展语句逐行出；顶层不是且仅一个 module/submodule、缺 namespace/prefix 或 belongs-to、只有头部元数据、未知无前缀关键字、语法损坏、没有可抽文字整份拒绝，解码走 decode_local_text）抽单个 .txt 进 typetype-import-yang 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1004：ASN.1 .asn/.asn1（X.680 模块头与 OID、IMPORTS/EXPORTS、类型/值/对象类赋值、SEQUENCE/SET/CHOICE 成员、ENUMERATED 枚举、-- 注释）同口径展开——模块/导入导出/每条赋值一行，成员/备选/枚举按文档序扁平逐行，IMPORTS 只出名字不跟随；没有模块头、没有赋值、语法损坏、没有可抽文字整份拒绝，解码走 decode_local_text）抽单个 .txt 进 typetype-import-asn1 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1005：WSDL .wsdl（1.1 definitions 与 2.0 description、types/message/portType/interface/binding/service、documentation 说明）同口径展开——服务描述/导入包含/内嵌 schema 命名类型/消息与部分/端口类型与接口操作（输入输出故障）/绑定扩展（SOAP 动作正文头部、HTTP 方法路径）/服务端口端点地址逐行，导入只出命名空间与文件名不跟随；根不对、命名定义缺名、引用缺失、没有命名定义、没有可抽文字整份拒绝，XML 走 _parse_outline_xml 有界单点）抽单个 .txt 进 typetype-import-wsdl 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1006：XSLT .xsl/.xslt（stylesheet/transform/package 与简式字面根、template/param/variable/key/attribute-set/function、字面结果文字与 xsl:text）同口径展开——版本/导入包含只出文件名不跟随/输出/参数变量/键/属性集/函数逐行，模板头与体内字面文字、取值/应用模板/调用模板/逐个/分组/条件/选择/排序/消息/注释指令逐行，顶层外来元素出文字；根不对、缺 version、模板无 match 无 name、指令必填属性缺失、未知 XSLT 元素、没有模板或函数、没有可抽文字整份拒绝，XML 走 _parse_outline_xml 有界单点）抽单个 .txt 进 typetype-import-xslt 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1007：XProc .xpl（declare-step/pipeline/library、input/output 端口、option/variable、步骤流水线与 documentation）同口径展开——声明作首行、导入只出文件名不跟随、端口/选项/变量逐行，步骤（内置步中文名、自定义步本地名）与输入/选项/参数绑定、管道连接、内联文字、选择/逐个/视口/分组/条件/尝试捕获复合步逐行，顶层外来元素出文字；根不对、缺 version、端口/选项缺名、when/if 缺 test、viewport 缺 match、未知 p: 元素、没有步骤、没有可抽文字整份拒绝，XML 走 _parse_outline_xml 有界单点）抽单个 .txt 进 typetype-import-xproc 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1008：XQuery .xq/.xquery（版本/模块声明、命名空间与导入、变量/选项/函数声明、FLWOR 子句与return）同口径展开——声明作首行、注释作说明逐行、导入只出 URI 尾段与文件名不跟随、变量/选项/上下文项/函数（名+参数+返回类型）逐行，遍历/绑定/过滤/分组/排序/计数/窗口与返回、类型选择/选择/条件/尝试捕获逐行，注释嵌套与字符串不误判关键字、元素构造器文本整段；纯乱文本、未闭合注释/字符串、函数缺名或缺括号、导入缺 URI、没有可抽文字整份拒绝，有界文本扫描不执行查询）抽单个 .txt 进 typetype-import-xquery 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1009：SCXML .scxml（scxml 根、state/parallel/final/history 状态、transition 转换、datamodel 数据与 onentry/onexit/invoke 可执行内容）同口径展开——根声明作首行，状态与转换（事件/条件/目标）逐行，进入/退出/调用/定稿逐行展开，数据与脚本文字逐行，赋值/发送/取消/日志/抛出/条件/逐个逐行，外部 src 只出文件名不跟随、外来元素出文字；根不对、缺 version、没有状态、转换无事件无条件无目标、数据缺 id、参数缺 name、未知 SCXML 元素、没有可抽文字整份拒绝，有界 XML 扫描不运行状态机）抽单个 .txt 进 typetype-import-scxml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1010：VoiceXML .vxml（vxml 根、form/menu 对话、field/block/record/transfer/subdialog/object 表单项、prompt 提示、grammar 识别语法、filled/catch 填好与事件处理）同口径展开——根声明作首行，对话与表单项逐行，提示文字逐行（音频只出文件名、取值出表达式），语法规则/择一/项/引用逐行，选项/填好/事件处理逐行展开，赋值/跳转/提交/退出/返回/挂断/日志/抛出/条件/逐个逐行，外部 src/next 只出文件名不跟随、外来元素出文字；根不对、缺 version、没有对话、表单没有表单项、菜单没有选项、字段缺 name、选项无去向、跳转无目标、提交无去向、未知 VoiceXML 元素、没有可抽文字整份拒绝，有界 XML 扫描不运行语音平台）抽单个 .txt 进 typetype-import-vxml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1011：SRGS 语法 .grxml（grammar 根、rule 规则、one-of/item 择一与项、ruleref 规则引用、token 词、tag 语义标签、example 例句、lexicon 发音词典）同口径展开——根声明作首行，规则/择一/项/引用/词/标签/例/词典/元信息逐行，外部 uri 只出文件名不跟随、片段引用原样保留、外来元素出文字；根不对、缺 version、mode 不是 voice/dtmf、没有规则、规则缺 id 或 id 重复、根规则指向不存在的规则、one-of 没有 item、item 空、ruleref 无 uri 无 special、未知 SRGS 元素、没有可抽文字整份拒绝，有界 XML 扫描不运行语音识别引擎）抽单个 .txt 进 typetype-import-grxml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1012：SSML 语音合成 .ssml（speak 根、p/s 段落句子、voice 声音、prosody 韵律、emphasis 强调、say-as 读法、phoneme 发音、sub 替代、break 停顿、audio 音频、mark 标记、lexicon 发音词典）同口径展开——根声明作首行，段落/句子/声音/韵律/强调/读法/发音/替代/停顿/音频/标记/词典/元信息逐行，朗读文字逐行，外部 src/uri 只出文件名不跟随、外来元素出文字；根不对、缺 version、emphasis/break/voice 枚举不对、say-as 缺 interpret-as、phoneme 缺 ph、sub 缺 alias、audio 缺 src、容器为空、未知 SSML 元素、没有朗读文字整份拒绝，有界 XML 扫描不运行语音合成引擎）抽单个 .txt 进 typetype-import-ssml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1013：EMMA 多模态标注 .emma（emma 根、interpretation 解释、one-of 择一、group/sequence 分组/序列、literal 字面、info 信息、model 模型，应用语义在外来命名空间）同口径展开——根声明作首行，解释/择一/分组/序列/信息/模型逐行并带置信度/模式/媒介/语言/起止等标注，字面与应用语义文字逐行，外部 signal/grammar-ref/ref-uri 只出文件名不跟随；根不对、缺 version、confidence 不是 0..1 数字、medium 不对、布尔标注不对、容器为空、字面为空、未知 EMMA 元素、没有解释内容整份拒绝，有界 XML 扫描不运行多模态解释引擎）抽单个 .txt 进 typetype-import-emma 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1014：SMIL 多媒体演示 .smil（smil 根、head 的 meta/layout/transition、body 的 par/seq/excl/switch/priorityClass 时序容器与 audio/video/img/text/textstream/animation/ref/brush 媒体）同口径展开——题名作首行，时序容器/链接/区域/转场逐行，媒体逐行带文件名/替代文字/起止时长，外部 src/href 只出文件名不跟随；根不对、命名空间不对、缺 body、媒体缺 src（text 可内联、brush 须 color）、链接缺 href、时钟值不对、fill/restart 不对、容器为空、未知 SMIL 元素、没有媒体内容整份拒绝，有界 XML 扫描不运行 SMIL 播放引擎）抽单个 .txt 进 typetype-import-smil 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1015：MathML 数学公式 .mml（math 根、mi/mn/mo/mtext/ms 记号、mrow/mfenced 分组、mfrac/msqrt/mroot 分式根式、msub/msup/msubsup/munder/mover/munderover/mmultiscripts 上下标、mtable/mtr/mtd 表格、semantics/annotation 标注）同口径展开——alttext 作首行题名，顶层子式逐行线性化（分式 (分子)/(分母)、根式 √(...)、上下标 ^/_），表格逐行、标注逐行，外部 href 只出文件名不跟随；根不对、命名空间不对、display 不对、分式/根式/上下标子式数不对、记号为空、未知 MathML 元素、没有公式内容整份拒绝，有界 XML 扫描不运行 MathML 渲染引擎）抽单个 .txt 进 typetype-import-mathml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1016：InkML 数字墨迹 .inkml（ink 根、definitions/context 通道与墨源、brush 画笔、trace 笔迹点串、traceGroup 笔迹组、annotation/annotationXML 标注）同口径展开——标注逐行带 type，通道/墨源/画笔逐行，笔迹逐行出 id/type/点数与起止点不倾倒全部坐标；根不对、命名空间不对、trace type 不对、通道形不对、笔迹点不是数/点内通道数不齐、未知 InkML 元素、没有笔迹整份拒绝，有界 XML 扫描不运行墨迹渲染/识别引擎）抽单个 .txt 进 typetype-import-inkml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1017：Notation3 规则 .n3（Turtle 超集，@prefix/@forAll/@forSome 量词、{ } 公式、=>/<= 蕴含、= 等值、?变量、! / ^ 路径、is … of 逆谓词）同口径展开——量词逐行，主体逐行、标签/注释随行，公式内层三元组以；连成「…」内嵌，蕴含出「若 … 则 …」；没有三元组、未知指令、空公式、字面量作主体、语法损坏整份拒绝，有界词元扫描不运行推理引擎）抽单个 .txt 进 typetype-import-n3 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1018：RIF 规则 .rif（W3C 规则交换格式 XML 形，Document/Prefix/Import/payload/Group/sentence，Forall/Exists 量词、Implies 蕴含、Atom/Frame/Equal/Member/Subclass、And/Or/Neg/External）同口径展开——导入逐行，每条 sentence 渲染成一行可读规则（对所有/存在、若…则…、谓词(参数)、框架槽值、标注随行）；没有 sentence、公式形不对、未知元素整份拒绝，有界 XML 扫描不运行规则引擎、不跟随 Import）抽单个 .txt 进 typetype-import-rif 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1019：OWL 本体 .ofn（OWL 2 函数语法，Prefix/Ontology/Import/Declaration、SubClassOf/EquivalentClasses/DisjointClasses、属性公理与特性、ClassAssertion/属性断言、AnnotationAssertion，类表达式交/并/补、存在/全称/基数限制、ObjectInverseOf/ObjectPropertyChain）同口径展开——导入逐行，每条声明/公理/断言渲染成一行可读关系（类/对象属性/个体、是…的子类、存在…指向…、标注随行）；没有 Ontology、没有公理、未知构造整份拒绝，有界词元扫描不运行推理引擎、不跟随 Import）抽单个 .txt 进 typetype-import-ofn 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1020：OBO 本体 .obo（OBO 格式本体，format-version 头、[Term]/[Typedef]/[Instance] 段、id/name/def/synonym/is_a/relationship/intersection_of 等 tag 行）同口径展开——本体/导入/备注先行，每段渲染术语名与编号、定义、同义词、注释、上位与关系行；没有 format-version、没有段、段缺 id 或名称与定义、未知 tag 整份拒绝，有界行扫描不跟随 import、不联网拉取）抽单个 .txt 进 typetype-import-obo 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1021：ShEx 形状表达式 .shex（ShEx 紧凑语法，PREFIX/BASE/IMPORT 指令、start 起始形状、形状声明 CLOSED/EXTRA 与三元组约束、节点约束/取值集合/面/基数、标注与语义动作）同口径展开——导入与起始形状先行，每条形状声明渲染形状名与逐条三元组约束（谓词 → 值约束带基数），标注随行；没有形状声明、形状名重复、前缀未声明、未知构造整份拒绝，有界分词递归下降不跟随 IMPORT、不执行语义动作、不联网拉取）抽单个 .txt 进 typetype-import-shex 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1022：OWL Manchester 语法本体 .omn（Prefix/Ontology/Import 指令、类/个体/对象与数据与标注属性/数据类型帧、类表达式与数据范围）同口径展开——导入与本体标注先行，每帧渲染实体名与逐节关系（上位/等价/互不相交/定义域/值域/特性/类型/事实），标注随行；没有 Ontology、没有帧、前缀未声明、未知帧/节/构造整份拒绝，有界分词递归下降不跟随 Import、不联网拉取）抽单个 .txt 进 typetype-import-omn 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1023：OWL/XML 本体 .owx（根 Ontology 在 owl 命名空间、Prefix/Import/Annotation 先行、Declaration 与公理元素、类/数据表达式与属性链/键/面/断言）同口径展开——本体与导入与标注先行，声明与逐条公理渲染实体与关系，公理标注随行；命名空间/元素序/前缀未声明/未知元素或属性/没有声明与公理整份拒绝，ElementTree 有界解析不跟随 Import、不联网拉取）抽单个 .txt 进 typetype-import-owx 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1024：CLIPS 规则 .clp（defmodule/deftemplate/deffacts/defrule/defclass/definstances/defglobal/deffunction/defgeneric/defmethod/defmessage-handler s 表达式构造）同口径展开——模块/模板槽面/事实/规则条件与动作/类与实例/全局变量/函数逐条渲染，顶层命令只渲染不执行、不跟随 load；未知构造或槽面/defrule 缺 => 或两侧为空/同类构造重名/没有 def 构造整份拒绝）抽单个 .txt 进 typetype-import-clp 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1025：Drools 规则 .drl（package/import/global/declare/function/query/rule 顶层构造）同口径展开——包/导入/全局变量/声明类型字段/函数/查询模式/规则属性与 when 条件、then 动作逐条渲染，动作只渲染不执行、不跟随 import；未知顶层构造或规则属性/when/then 两侧为空/同类构造重名/没有规则类构造整份拒绝）抽单个 .txt 进 typetype-import-drl 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1026：Prolog 规则 .prolog（指令/查询/事实/规则/DCG 文法子句，句点收尾）同口径展开——指令与查询目标、事实头、规则头与体、文法头与展开逐条渲染，目标只渲染不执行、不跟随 use_module；缺句点/头不是原子或复合项/规则体为空/没有事实规则文法整份拒绝，只认 .prolog 不认泛用的 .pl/.pro）抽单个 .txt 进 typetype-import-prolog 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1027：MiniZinc 约束模型 .mzn（include/声明/赋值/constraint/solve/output/predicate/function/test/annotation/enum 条目，分号收尾）同口径展开——各条目逐条渲染，include 只渲染不跟随、约束与求解目标只渲染不求解；缺分号/include 非字符串/solve 缺 satisfy-minimize-maximize/output 非数组/没有约束求解定义整份拒绝，只认 .mzn 不认数据文件 .dzn）抽单个 .txt 进 typetype-import-mzn 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1028：ASP 回答集程序 .lp（事实/规则/约束/弱约束/选择与 #show/#const/#program/#include/#external/#minimize/#maximize/#edge/#heuristic/#project/#theory/#defined 指令，句点收尾）同口径展开——各语句逐条渲染，include 只渲染不跟随、规则与优化目标只渲染不求解、#script 内嵌代码整份拒绝；缺句点/include 非字符串/const 缺名=值/minimize-maximize 非花括号块/未知指令/没有规则约束选择整份拒绝，只认 .lp 不认 .asp）抽单个 .txt 进 typetype-import-lp 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1029：SMT-LIB 约束问题 .smt2（set-logic/declare-sort/define-sort/declare-const/declare-fun/define-fun/define-fun-rec/define-funs-rec/declare-datatype(s)/assert/maximize/minimize/check-sat(-assuming)/get-*/push/pop/reset(-assertions)/echo/exit 命令，括号对账）同口径展开——各命令逐条渲染，断言与优化目标只渲染不求解、不调求解器；顶层裸原子/未知命令/参数形不符/括号引号引符号不闭合/没有断言或优化目标整份拒绝，只认 .smt2 不认 .smt）抽单个 .txt 进 typetype-import-smt2 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1030：TPTP 定理证明问题 .tptp（fof/cnf/thf/tff/tcf/tpi 标注公式 + include，名字/角色/公式参数对账、% 与 /* */ 注释）同口径展开——各公式逐条渲染带角色标签，只渲染不证明、不调证明器、不跟 include 读外部文件；未知语言/角色/参数形不符/括号引号注释不闭合/没有标注公式整份拒绝，只认 .tptp 不认 .p）抽单个 .txt 进 typetype-import-tptp 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1031：TLA+ 规约 .tla（MODULE 头尾 + EXTENDS/常量/变量/定义/假定/定理/INSTANCE 单元，\* 与嵌套 (* *) 注释）同口径展开——各单元逐条渲染带类别标签，只渲染不做模型检查、不调 TLC、不跟 EXTENDS/INSTANCE 读外部模块；没有模块头尾/头尾外有正文/未知顶层行/声明形不符/括号字符串注释不闭合/没有定义定理假定整份拒绝，只认 .tla）抽单个 .txt 进 typetype-import-tla 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1032：Alloy 规约 .als（module/open/sig/enum/fact/pred/fun/assert/run/check 顶层单元，// 与 -- 行注释、/* */ 块注释）同口径展开——各单元逐条渲染带类别标签，只渲染不做模型查找、不调 Analyzer、不跟 open 读外部模块；未知顶层单元/声明形不符/字段参数缺冒号/括号注释不闭合/没有声明整份拒绝，只认 .als）抽单个 .txt 进 typetype-import-als 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1033：Promela 规约 .pml（mtype/typedef/chan/变量声明、proctype/init/never/ltl/inline 顶层单元与 #define 行，/* */ 与 // 注释、字符串原文保留）同口径展开——各单元逐条渲染带类别标签，只渲染不调 SPIN、不展开宏、不跟 #include 读外部文件；未知顶层单元/声明形不符/参数字段成员对账不过/括号注释字符串不闭合/没有进程整份拒绝，只认 .pml）抽单个 .txt 进 typetype-import-pml 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1034：NuSMV 模型 .smv（MODULE 头 + VAR/IVAR/FROZENVAR/DEFINE/CONSTANTS/ASSIGN/TRANS/INIT/INVAR/FAIRNESS/JUSTICE/COMPASSION/SPEC/CTLSPEC/LTLSPEC/INVARSPEC/COMPUTE/ISA 段，-- 行注释）同口径展开——各段条目逐条渲染带类别标签，只渲染不调 NuSMV、不求值；未知段/声明类型赋值形不符/括号或 case-esac 不闭合/没有 MODULE 或模块无段整份拒绝，只认 .smv）抽单个 .txt 进 typetype-import-smv 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1035：PRISM 模型 .prism（模型类型 dtmc/ctmc/mdp/pta/pomdp/smg + const/formula/label/global + module…endmodule 变量与 [动作] 守卫 -> 概率 : 更新 命令 + rewards…endrewards/player…endplayer/system…endsystem/init…endinit，// 与 /* */ 注释）同口径展开——各条目逐条渲染带类别标签，只渲染不调 PRISM、不求值；未知构造/声明命令更新形不符/括号不闭合/没有模型类型或模块整份拒绝，只认 .prism）抽单个 .txt 进 typetype-import-prism 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1036：mCRL2 规约 .mcrl2（sort/cons/map/var/eqn 数据段 + act/glob/proc/init 进程段，% 行注释）同口径展开——各条目逐条渲染带类别标签，只渲染不调 mCRL2、不求值；未知段/声明方程进程形不符/括号不闭合/没有进程整份拒绝，只认 .mcrl2）抽单个 .txt 进 typetype-import-mcrl2 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1037：CSP 规约 .csp（channel/datatype/nametype/subtype + 进程/函数定义 + assert，-- 与 {- -} 注释，顶层声明顶格、续行缩进）同口径展开——各声明逐条渲染带类别标签，只渲染不调 FDR、不求值；未知声明/定义断言形不符/括号不闭合/没有定义/include 整份拒绝，只认 .csp）抽单个 .txt 进 typetype-import-csp 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1038：Lean 证明 .lean（import/def/theorem/lemma/example/inductive/structure/class/instance/namespace/section/end/variable/open/set_option，-- 与 /- -/ 注释，顶层声明顶格、续行缩进）同口径展开——各声明逐条渲染带类别标签，只渲染不调 Lean、不跟随 import；未知声明/声明形不符/括号不闭合/没有定义/命名空间不配平/重名整份拒绝，只认 .lean）抽单个 .txt 进 typetype-import-lean 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1039：Coq 证明 .v（Require Import/Definition/Fixpoint/Inductive/Record/Theorem/Lemma + Proof … Qed/Module/Section … End，(* *) 注释，句点结尾的 vernacular 句子）同口径展开——各句子逐条渲染带类别标签、证明内策略句子标「策略步骤」，只渲染不调 Coq、不跟随 Require；未知句子/声明形不符/括号不闭合/定理无证明/证明未收尾/模块不配平/重名整份拒绝，只认 .v）抽单个 .txt 进 typetype-import-coq 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1040：Isabelle 证明 .thy（theory 名 imports … begin 头、definition/fun/datatype/record、lemma/theorem + proof … qed 或 by/apply … done、locale/context/instantiation … end，(* *) 注释，字符串与 cartouche 原样保留，顶层命令顶格分段）同口径展开——各命令逐条渲染带类别标签，只渲染不调 Isabelle、不跟随 imports；theory 头形不符/未知命令/声明形不符/括号不闭合/定理无证明/证明未收尾/context 不配平/重名整份拒绝，只认 .thy）抽单个 .txt 进 typetype-import-isabelle 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1041：Agda 证明 .agda（可选 module 名 where 头、open import、data/record … where、postulate/variable 块、签名 name : Type 与定义子句、infix/syntax/pattern、{-# … #-} 编译指示，-- 与 {- -} 注释，字符串原样保留，顶层声明顶格分段）同口径展开——各声明逐条渲染带类别标签，只渲染不调 Agda、不跟随 import；模块头形不符/未知声明/声明形不符/括号不闭合/子句无先行签名/没有定义/重名整份拒绝，只认 .agda）抽单个 .txt 进 typetype-import-agda 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1042：Idris 程序 .idr（可选 module 名头、import、data/record/interface/implementation、namespace/mutual/parameters 块、% 指令、infixl 等结合性、签名 name : Type 与定义子句，-- 与 ||| 与 {- -} 注释，字符串原样保留，顶层声明顶格分段）同口径展开——各声明逐条渲染带类别标签，只渲染不调 Idris、不跟随 import；模块头形不符/未知声明/声明形不符/括号不闭合/没有定义/重名整份拒绝，只认 .idr）抽单个 .txt 进 typetype-import-idris 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1043：Dafny 程序 .dfy（module/import/include、class/trait、datatype/codatatype、newtype/type、const、function/predicate、lemma/method/iterator，ghost/static/abstract/opaque 等修饰与 {:...} 属性前置，规格子句与函数体续行，// 与 /* */ 注释，字符串与字符字面量原样保留，顶层声明顶格分段）同口径展开——各声明逐条渲染带类别标签，只渲染不调 Dafny、不跟随 import/include；未知声明/声明形不符/括号不闭合/没有定义/重名整份拒绝，只认 .dfy）抽单个 .txt 进 typetype-import-dafny 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1044：F* 程序 .fst（module/open/friend、type、let/let rec、val、assume、exception、new_effect/effect、class/instance，private/abstract/unfold/noeq 等修饰与 [@@ ...] 属性前置，#set-options 等指令行，(* *) 注释可嵌套、// 行注释，字符串与字符字面量原样保留，顶层声明顶格分段）同口径展开——各声明逐条渲染带类别标签，只渲染不调 F*、不跟随 open；未知声明/声明形不符/括号不闭合/没有定义/重名整份拒绝，只认 .fst）抽单个 .txt 进 typetype-import-fstar 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归；续 ADR-1045：ATS 程序 .dats（staload/dynload、#include 等预处理指令、typedef/abstype/datatype 等类型声明、fun/fn、val/var、implement、macdef、sortdef/datasort、stacst/stadef、praxi、assume、exception、symintr/overload 与 infix 等结合性声明，extern/static/inline 前置，(* *) 注释可嵌套、/* */ 块注释、// 行注释，字符串与字符字面量原样保留，顶层声明顶格分段、local 块整体折一条）同口径展开——各声明逐条渲染带类别标签，只渲染不调 ATS、不跟随 staload；未知声明/声明形不符/括号不闭合/没有定义/重名整份拒绝，只认 .dats）抽单个 .txt 进 typetype-import-ats 缓存同封顶，顶层四路+文本对话框过滤器+文件夹成员都认，命令行至多 20 个、坏文件明说退出 2、usage 同步；包内不递归）+ 本地文件目录扫描单点（file_scan.paths_with_suffixes/dedupe_by_stem/stem_identity_key/same_file，ADR-686/695/785：扩展名大小写不敏感三平台同口径，.TXT/.TTF 不再隐形；主干身份键 NFC + casefold，Font/font、NFC/NFD Café 同身份——字体/字提示/练单器双份去重、字体添加同身份拒绝删除全清且按身份查/判内置、字提示导入落盘 NFC 并清同身份变体、练单器按身份载入、播种身份感知、本地文章重命名拒同身份碰撞，全角字母不折；续 ADR-785：same_file 同一文件判定——大小写不敏感文件系统上变体与目标是同一目录项的两个拼写，字提示变体清理只订正大小写不自删、文章只改自己大小写重命名不误拒；font_setup.setup_app_font 把 QML 通用字体名 monospace 登记为系统等宽字体替身；续 ADR-786：替身压不掉 Qt 别名警告，system_fixed_font_family 单点解析真实等宽族名经上下文属性 systemFixedFontFamily 注入 QML，打字区回退改读真实族名，macOS/Windows 不再刷字体别名警告；续 ADR-890：macOS 上 FixedFont 解析结果本身即通用名 Monospace 且字体库无此族，system_fixed_font_family 解析后先与 families() 核对、不在库按偏好序挑真实等宽族（Menlo 等）再逐级回落，Linux monospace 逐字不变；续 ADR-891：NavigationBar 量宽 TextMetrics 硬编码 Microsoft YaHei 改读 Utils.fontFamily 与标签同族，QML font.family 字面量全仓清零守卫锁死）+ 达标开关推断单点（slice_criteria.infer_condition_on，ADR-696：偏好显式落盘 condition_on、旧数据缺键才推断，全 0 + 连达标 >1 判开，进度 on_fail 计入而偏好面板原值不计入）+ 分片进度恢复值域单点（slice_snapshot.sanitize_slice_stats/sanitize_slice_metrics/sanitize_pass_count/clean_pending_slice_params，ADR-698/722：pending 分片参数清洗单点复用 sanitize_slice_metrics + advance_mode/full_shuffle 真值口径，coordinator/bridge/typing_adapter 共用；快照/达标次数/per-slice 与标量指标恢复统一清洗、合法数据逐字不变，综合成绩聚合入口同口径，恢复逻辑收口 SessionContext.restore_progress；条目信封 sanitize_progress_entry/sanitize_shuffle_seed/sanitize_advance_mode，ADR-699：标题/片号/推进模式/乱序 seed 与 metrics 部分字典语义统一清洗，UseCase find/get/save/collect 与 Store 读写出口、bridge 恢复入口同口径，毒化不写回驻留）；条目快照读回信封 sanitize_snapshot_entry，ADR-700：时间戳有限 epoch/策略枚举+interval 钳制/身份正文只认 str，EntrySnapshotStore 读出口与 ott_sdk 纯函数同口径，毒化快照不再让文库列表崩；分片指标偏好 sanitize_slice_metrics_prefs，ADR-701：指标值域复用 ADR-698、condition_on 只认 bool 否则推断、未知键丢弃，偏好 store 读/写出口同口径；练单器/本地文章当前段进度 segment_progress.clean_segment_index/clean_segment_progress/read_segment_progress，ADR-709：段号只认非 bool int 钳 [1, 10^8]、未知字段/超长键/海量幽灵条目丢弃，两仓储读回与写入侧同口径、毒化 flush 自愈）；大文件稀疏索引缓存全有全无校验 _valid_index_cache 与展开状态清洗 clean_expanded_state，ADR-710：编码只认真文本 codec、总字数不越字节数、索引偏移恰为生产者序列且字节偏移严格递增，毒化整份拒载重建且重建索引落盘自愈，展开状态键长/条数封顶读/写同口径））
└── workers/               # 后台 worker（直达面形状收口 ADR-723：retain/start 校验在登记前、release 幂等、force/success 只认真 bool、节流戳只在成功后推进）
```

> 完整文件树见 git 仓库。本文档不再维护逐文件列表（代码提交即变更）。

### 前端验收工具（UI Acceptance Harness，ADR-015）

```
tools/ui_probe/
├── bridge_introspect.py  # ast 解析 bridge.py 的 Property/Slot/Signal API 面
├── mock_bridge.py        # 由 API 面生成 mock bridge QML（保真默认值）
├── fixtures.py           # 独立加载属性注入（$listmodel / $qml / 原语）
├── fixtures.json         # 各目标孤立加载所需的注入声明
├── message_capture.py    # qInstallMessageHandler 消息捕获（覆盖 bootstrap 前后两个窗口）
├── env.py                # 真机沙箱：HOME + XDG_* + QML 磁盘缓存隔离
├── loader.py             # 离屏环境装配 + 组件加载（组件与实例同生命周期；上下文属性与 main.py 同口径含 systemFixedFontFamily，ADR-889）
├── report.py             # 结构化报告聚合（ui-probe/report@1）
├── snapshot.py           # 结构化对象树快照 + CLI（ui-probe/snapshot@1）
├── app_run.py            # 真机验收：真实客户端离屏启动 + 快照（ui-probe/app-run@1）
├── selector.py           # 语义定位（objectName / 类型 / 文本 / 索引路径）
├── interact.py           # 离屏交互原语（pump / click / type / key / focus / call / set）
├── scenario.py           # 场景 DSL 执行引擎 + CLI（ui-probe/scenario@1）
├── scenarios/*.yaml      # typetype 核心流程场景库（12 条 / 152 步：启动、导航、
│                         #   载文来源切换、载文主链路、分片推进、快捷键、设置
│                         #   交互、薄弱字排序…）
├── lint.py               # QML 静态规则（补 qmllint 抓不到的运行时噪声）
├── suite.py              # 一键验收：分层子进程运行，产出 ui_report.json
└── smoke.py              # 冒烟运行器 CLI（含 --selfcheck-loop）
```

离屏加载 `src/qml/` 全部页面/组件，抓加载错误（如 RinUI 模块外未解析类型）、
QML 绑定环与警告，产出结构化 JSON（AI agent 消费接口）。四个视角互补：
`smoke`（mock bridge，快）、`snapshot`（对象树/几何/属性快照）、`app_run`
（**真实客户端**：真 Bridge/真配置/真数据，抓 mock 保真度覆盖不到的真实问题）、
`scenario`（**声明式交互**：YAML 场景驱动真实客户端或隔离组件，验证流程语义）。
点击类原语自带"滚进视口"处理（Flickable 内的目标若不滚动，鼠标事件会落空，
表现得像功能坏了）。场景同步点口径（ADR-726）：关窗必须等对话框内容消失
（`exists: false`），框外元素 `visible: true` 在对话框打开期间也为真、
证明不了已关；关键按键用 `key.find` 声明收件人，引擎先聚焦并核实
`activeFocus` 再发键，避免与关窗遮罩/焦点恢复竞态（CI 慢机器实测）。
交互原语落点核实（ADR-727）：`click` 发送前查目标可见、使能与命中
（最顶层吃左键项须是目标/其子孙/其祖先，同级 MouseArea 合法覆盖须
步骤声明 `allow_unreachable`），被遮罩吃掉的点击在 click 本身报错而非
后续断言显形；`type` app 模式核实 `activeFocus`；`type`/`call` 的
`expect` 与 `assert` 同口径轮询。DSL 形状校验（ADR-728）：
`validate_spec` 在装配前整场景预检，`validate_step` /
`validate_expect` 与 `Selector.from_dict` 拦未知/错位字段、
假 bool、空断言与空动作——写错的场景执行前报错，不再靠
truthiness 强转静默绿灯。验收判定口径（ADR-729）：
`build_ui_report` 中 `None` = 显式跳过，提供了报告的层
必须形状完整且真的验收了东西——空报告、零目标/零场景、
summary 与明细不一致、未知状态、真机窗口未可见一律判
FAIL，畸形记失败行不裸崩；suite 全 `--skip`、lint 零
扫描判未验收，层子进程非零退出/超时/坏报告进 failures；
各层 CLI 退出码与判定层同口径。

场景 DSL 只引用 a11y 语义（objectName / 文本 / 角色 / 索引路径），不 import
任何 typetype 或 RinUI 类型——AI agent 可直接编写与评审；为让关键节点可稳定
指认，`UpperPane`/`LowerPane` 的 TextArea 带 `objectName`（`textScreen` /
`typingInput`）。

pytest 入口在 `tests/ui_probe/`，均以**子进程**方式运行（Qt 初始化不污染
主测试进程退出期）。`main.py` 的启动序列抽为 `bootstrap()/shutdown()`，
供自动化复用同一条真实启动路径。main 入口最前先把脚本真实目录补到 `sys.path` 首位（ADR-771：继承的 `PYTHONSAFEPATH=1` 或 `-P`/`-I` 让解释器不放脚本目录时，同目录的 `pythonpath_preflight`/`src`/`RinUI` 全部找不到、--help 也零播种裸 traceback；已在首位逐字不动，bootstrap 不改宿主路径），再跑仓根 `pythonpath_preflight.sanitize_pythonpath`（ADR-767：继承的 PYTHONPATH 含与标准库/依赖/本仓同名的影子模块——json.py/PySide6.py/src 包等——时整条剔除明说后继续，影子已被导入则带防环标记自动重启一次，仓根与 site-packages 条目豁免，TYPETYPE_KEEP_PYTHONPATH=1 整段跳过，打包形态 no-op；模块住仓根且只依赖 sys 与预载 os/zipimport，因 src 本身可被遮蔽，放进 src/backend/utils/ 会在判定前导入失败），其余启动预检（ADR-746/753–758/760–768）都在其后，含 Python 交互模式预检（ADR-768：`python_inspect_preflight.sanitize_python_inspect` 在 worker 分发与 CLI 判定之前判定 `sys.flags.inspect`，继承的 `PYTHONINSPECT`/`-i` 让 `sys.exit` 抛 SystemExit traceback 后停 REPL——--help 退出码 0 变 1、终端下无限挂、worker 正常完成被判失败——开启时剔除该设置带防环标记自动重启一次明说后继续，`TYPETYPE_KEEP_PYTHON_INSPECT=1` 整段跳过，bootstrap 不改宿主）。真机一律跑在一次性沙箱里：**桌面会话预置的
XDG_CONFIG_HOME/XDG_DATA_HOME 会让"只改 HOME"的隔离形同虚设**，必须有
`env.py` 把四个 XDG 目录全部重定向，否则验收会写脏用户真实的打字历史
（`tests/ui_probe/test_isolation.py` 守这条线）。
详细设计与分期见 [ADR-015](./decisions/015-ui-acceptance-harness.md)。

### 载文入口

| 入口 | 文件 | 触发方式 | 分类 | 分段模式 | 乱序 |
|:--- |:--- |:--- |:--- |:---|:---|
| 剪贴板 | `ToolLine.qml` 按钮 | Ctrl+V（纯文本或复制的 .txt/.md/.markdown 文件，ADR-849） | 本地 | ✅ | ✅ |
| 载文中心 | `TextLoadHubPage.qml` | 侧边栏 / F2（自定义） | 本地 + OTT 订阅 | ✅ | ✅ |
| 晴发文 | `TypingPage.qml` Ctrl+R | 快捷键 / 工具栏按钮 | **第三方网络** | **服务端分段** ¹ | ❌ |
| AI 智能推荐 | 设置页 / 工具栏按钮 | 手动触发 | **第三方网络**（LLM 出题） | ❌ | ❌ |

¹ 晴发文不走 App 的分片/乱序机制，文本分段由晴发文服务端提供 (`loadPrevWenlaiSegment` / `loadNextWenlaiSegment`)。

#### 载文分类说明（对应三层模型）

- **第 1 层（本地文件）**：剪贴板、自定义、本地文库、练单器、前/中/后五百、打词必备单字 — 文本来自本地文件或用户输入
- **第 2 层（开源文库 / OTT）**：OTT Core v1 只读分发协议提供的文本（通过 OTT Repo 订阅或内置离线源）— 由 `TextLoadHubPage.qml` 的「开源文库」标签接入
- **第 3 层（即时拉取）**：晴发文 — 文本来自晴跟打作者维护的服务端 (qingfawen.fcxxz.com)；AI 智能推荐 — 文本由 LLM API 按薄弱字生成

#### 分段模式与乱序

除晴发文外，所有载文入口共享同一组分片/乱序组件：
- `SliceSettingsPanel` — 分片大小、起始片、全文乱序
- `SliceCriteriaPanel` — 达标条件（击键/速度/键准/通过次数）、失败后行为

OTT segmented 大文本使用服务端定义的 segment 边界，并通过 `OttSegmentProvider` 接入通用分片管线。为避免客户端拉取完整远程长文，OTT segmented 不启用全文乱序；普通按段推进、随机段、重打仍走统一分片控制。inline 条目默认全文载入，但开启载文中心分片设置时，Bridge 接收 `sliceOptions` 后在已取得的 inline 正文上复用 `setupSliceMode` 本地切分，进度 key 仍按 `ott:{authority}:{entry_id}@{revision_id}` 隔离。

晴发文单独在服务端做分段，App 侧只做逐段推进。

#### 排行榜与成绩提交

typetype-server 已随 [ADR-013](./decisions/013-converge-to-three-repo-model.md) 移除：客户端不再有服务端排行榜、成绩上传、账号体系与 `text_id` 回查。成绩统计均为本地（字符级 SQLite 统计 + 打字历史），载文来源不再区分排行榜资格。去中心化排行榜按 ADR-012 独立推进，本次未留占位。

---

## 核心数据流

### 文本加载链路

```
ToolLine.qml / TextLoadHubPage.qml
  -> appBridge.requestLoadText(sourceKey) / queueTextSession(request) / 联邦载文 Slot
  -> Bridge + TextLoadCoordinator（登记请求身份、来源切换、分片状态）
  -> TextAdapter / LocalArticleAdapter / TrainerAdapter / RegistryAdapter
  -> LoadTextUseCase.plan_load(sourceKey)
  -> TextSourceGateway -> TextLoadPlan
  -> Worker（后台线程：文件读取、索引、网络或目录读取）
  -> LoadTextUseCase.load(plan)
  -> QtLocalTextLoader（本地文件）/ OttFederationProvider（OTT 联邦，Worker）
  -> Bridge 按 request identity 接受当前结果 -> textLoaded()
  -> TypingPaneTextHandler.applyLoadedText()
```

### 载文请求生命周期

`TextLoadCoordinator` 保存当前 `TextSessionRequest`：`generation`、来源、标识、片号和片大小。来源切换、退出分片、普通载文和下一次载文都会使前一个请求失效；异步成功或失败只能在身份仍匹配时改写打字会话。

本地文章的目录解析、文件统计、稀疏索引和首段构建在 Worker 中完成。Worker 只构建未挂接的 `TextSessionUseCase`；Bridge 在主线程确认请求仍有效后才 `attachTextSession()` 并发射 `textLoaded`。这同时避免 GUI 线程文件 I/O 和迟到任务替换新会话。

### 打字统计链路

```
QML 输入事件
  -> Bridge -> TypingAdapter
  -> TypingService（计数、速度、错误数）
  -> CharStatsService.accumulate()
  -> flush_async()
  -> SqliteCharStatsRepository.save_batch()
```

字符统计同步入口（设置页 15 张卡，见 ADR-459）自 I15a 起全部走 worker，不再在 GUI 线程做文件 I/O：`CharStatsAdapter` 的 30 个同步入口经 `_dispatch` 交给 `QThreadPool`（`_start_worker`，RegistryAdapter 同款持引用），成功 / 失败信号在主线程发出，QML 的 busy 标志由结果信号清；对话框槽返回 bool（派发 True、取消 / 未选 False），QML 按 dispatched 分流；同名方法在飞时新调用直接发失败信号“已有相同操作进行中，请稍候”，不排队。`CharStatsService` 缓存读写受 `threading.RLock`（`_with_state_lock`）保护，锁顺序固定为服务 → 仓库——GUI 线程 `accumulate` 与 worker 线程 `flush()` 并发不再撕裂缓存。

### 薄弱字查询链路

```
WeakCharsPage.qml
  -> appBridge.loadWeakChars(n, sortMode, weights)
  -> CharStatsAdapter -> WeakCharsQueryWorker
  -> CharStatsService -> SqliteCharStatsRepository
  -> Adapter emit weakestCharsLoaded -> QML 渲染

薄弱字练习材料生成（Phase 5-part1 后端链路见 ADR-120；Phase 5-part2
QML 入口见 ADR-121；种子控制见 ADR-125；材料过期提示见 ADR-126；材料复制见 ADR-127；按错误率加权遍数见 ADR-128）：

```
WeakCharsPage.qml -> WeakPracticeGenerator.generate()
  -> appBridge.generateWeakPractice(n, sortMode, weights, repetitions, lineLength, seed)
  -> CharStatsAdapter -> WeakPracticeWorker
  -> GenerateWeakPracticeUseCase -> CharStatsService.get_weakest_chars()
  -> WeakPracticeService.generate()（纯领域服务：每字恰好 repetitions 次、
     按 lineLength 切行、堆式重排消除相邻重复、seed 确定性）
  -> Adapter emit weakPracticeGenerated(dict)（失败则 weakPracticeFailed(str)）
  -> WeakCharsPage Connections -> WeakPracticeGenerator.receiveMaterial() / receiveFailure()
  -> 用户点“开始练习” -> 先跳跟打页，再 appBridge.loadFullText(text,
     "weak_practice", "薄弱字练习")（复用既有全文载入路径，不新增后端槽）
参数持久化：生成器创建时 appBridge.getWeakPracticeParams() 读回
  config.json weak_practice 段，参数变更时 appBridge.setWeakPracticeParams()
  写回（见 ADR-124）
材料过期提示：参数 / 排序 / 种子变更后旧预览标 materialStale 并出黄字
  横幅提示重新生成（生成途中的改动由落地 pending 快照比对判定，改回
  原值不误标）；权重字段原地变异无信号，由页面 onWeightChanged 直调
  markMaterialStale() 补标记；开始练习不拦截旧材料，失败不碰过期标志
  （见 ADR-126）
```


### 字符统计离线快照同步链路（Phase 6-part1，见 ADR-131）

```
本机：CharStatsService.export_snapshot()（先 flush 再读库全集）
  -> 快照 JSON（schema_version=1，原始累计字段 totalMs，按码点排序）
  -> 用户自选通道搬运（文件拷贝 / 网盘 / U 盘，无服务端点）
另一台：scripts/char_stats_sync.py import --file 快照.json
  -> snapshot_from_dict() 整包校验（非法零写盘）
  -> merge_stats() 复用 CharStat.merge() max 语义（幂等，不重复计数）
  -> SqliteCharStatsRepository.save_batch()（只写受影响行）
应用内同路：CharStatsService.import_snapshot()（先校验、flush、
  按快照字集取现有行、合并、写回并刷新会话缓存；会话慢字缓存不动）
```

注意：合并取极值故跨设备合计是下限而非求和；不得把本轮载体说成
“已求和”或“已远端同步”。

### 字符统计增量快照同步链路（Phase 6-part2，见 ADR-132）

```
本机：CharStatsService.prepare_delta_snapshot()（先 flush 再读脏行）
  -> 增量快照 JSON（schema_version=1，kind="delta"，仅含 is_dirty=1 的行）
  -> 写盘成功后 confirm_delta_export() 才推进水位：
     SqliteCharStatsRepository.mark_synced()（清脏并写
     last_synced_at=本次 exported_at）；写盘失败不确认，脏行仍在，
     下次增量仍会导出它们（两段提交，见 ADR-136；旧的先标水位、
     后写盘顺序已废除）。CLI export --delta 与 QML 入口均走此两段
     顺序；--no-mark-synced 只预览不推进。内存内直接转交 dict 的
     调用方可沿用 export_delta_snapshot()（返回即视为已交付）。
  -> 用户自选通道搬运（与全量快照同一通道，无服务端点）
另一台：scripts/char_stats_sync.py import --file 增量.json
  -> snapshot_from_dict() 校验 kind（缺失视为 full，非法值整包拒绝）
  -> merge_stats() max 合并（与全量同一语义）-> save_batch()（只写
     受影响行，且一律标脏，故可继续向第三台设备传播）
```

水位是“每行最后一次导出时间”，不是全局版本号；多设备往复传播的
收敛性由 max 合并保证，不由水位保证。求和式合并（设备维度增量
协议）与远端传输仍未立项。

### 字符统计同步导入安全网（Phase 6-part3，见 ADR-133）

```
导入前：scripts/char_stats_sync.py import --dry-run --file 快照.json
  -> 与真实导入同一校验与同一 merge_stats，只打印报告 +
     changed_chars（新增字与字段确实变化的字），不 flush、不写盘
导入时：import --backup-to 备份.json（顺序：校验快照 -> 写备份 ->
  合并写盘；备份写失败则取消导入；--dry-run 与 --backup-to 同用拒绝）
误导入后：scripts/char_stats_sync.py restore --file 备份.json
  -> 只接受全量快照（kind="delta" 拒绝，防误删非增量行）
  -> SqliteCharStatsRepository.replace_all()（DELETE + INSERT 同一事务）
     整表替换：备份里没有的字删除、计数原样写回、恢复行一律标脏
```

注意：`changed` 只计已存在且字段确实变化的行（新增字计入 `new`），
而 `changed_chars` 含新增字与变化字两类，两者口径不同是故意的。

### OTA 更新链路

```
启动时 main.py -> trigger_auto_update_check()
  -> UpdateAdapter.start_auto_check()（后台 Worker，静默失败）
  -> UpdateChecker.check_for_update()  // 共用 SmartRouteSelector：GitHub API → 已验签 version.json
  -> checkFinished(available, version, error) -> QML「关于与更新」区

用户触发 downloadAndInstallUpdate(version)
  -> UpdateAdapter 下载（直链 + update.mirrors 镜像逐个尝试，sha256 校验）
  -> 解压到临时目录 -> resources/updater/* 平台小更新器替换安装目录并重启
```

> **设计要点**：Bridge 不直接依赖 Integration 对象，更新检查/下载均走 `UpdateAdapter` 代理 + Worker。

---

## 依赖规则

### 允许的依赖方向

```text
Bridge -> Adapters
Adapters -> Application
Adapters -> Domain（仅纯业务服务直连）
Application -> Domain / Ports / Config
Integration / Infrastructure -> Ports / Domain
```

### 明确禁止

```text
Presentation -> Integration / Infrastructure
Domain -> Qt / PySide / QML
UseCase -> Qt 类型
Adapter 做业务来源路由
```

### 分层门禁（ADR-491）

上述规则由 `scripts/check_layering.py` 以 AST 静态扫描锁死（`TYPE_CHECKING`
导入同样计入；`python3 scripts/check_layering.py`，exit 0 = 无违规），
`tests/test_adr491_layering_conformance.py` 对真实树做全量断言。门禁同时是
CI 的 `layering` job（`.github/workflows/ci.yml`，无依赖、只跑本脚本），
push / PR 到 main、develop、dev/overhaul 时先于重型测试跑。动态导入同样
计入（ADR-492）：`importlib.import_module("backend.…")` /
`__import__("backend.…")` 字面量与相对动态导入按同一规则判定；变量名参数
不拦截（沙箱 runner 的受限 `__import__(name, …)` 只放行白名单模块，是用户
脚本执行入口，不是层间直引）。运行时门禁（ADR-493）补静态门禁看不见的
非字面量动态导入：`scripts/layering_runtime_guard.py` 以 `sys.meta_path`
首位的守卫 finder 在测试会话里拦截（`tests/conftest.py` 在收集前安装；
`python3 scripts/layering_runtime_guard.py` 在全新进程里导入整棵树检查）；
判定与静态门禁共用 `check_layering.py` 的 `_edge_violation_names`，同一份
规则。覆盖口径：只在目标模块首次导入时触发（已缓存目标的边不重复判定），
找不到调用方帧时不拦截；生产启动（`main.py`）不装本门禁。非字面量动态
导入站点白名单（ADR-494）：首参既不是字符串字面量、也不在常量表内
（ADR-506）的动态导入调用点必须逐个
登记在 `check_layering.py` 的 `DYNAMIC_IMPORT_ALLOWLIST`（键：仓库根相对
路径 + 包围函数限定名），未登记即违规；今天全仓只有沙箱 runner 的两处受限
`__import__`（都只放行 `ALLOWED_MODULES` 白名单模块）。别名动态导入
（ADR-495）按别名还原后与原名同一规则判定：`from importlib import
import_module as im` / `import importlib as il` / `import builtins as b` /
`from builtins import __import__ as bi` 的字面量走边规则、非字面量走站点
白名单；未解析的属性形（`foo.import_module(...)`，`foo` 不是 importlib /
builtins 及其别名）字面量也不豁免，一律按站点收口。赋值别名与 getattr
形态（ADR-496）同样按绑定还原后判定：`im = importlib.import_module` /
`im = builtins.__import__` / 链式 `im2 = im` / `im = il.import_module` /
`im = getattr(importlib, "import_module")` 的字面量走边规则、非字面量走
站点白名单；`getattr(importlib, "import_module")("...")` 直接调用形同款；
未解析的 getattr 形（`getattr(foo, "import_module")` / `getattr(importlib,
name)`）字面量也不豁免，一律按站点收口；`getattr(importlib, "metadata")`
等成员名是字面量但不是导入函数的不管。绑定收集按源码顺序进行，后绑
覆盖先绑，重绑为非导入值时清除绑定。剩余绑定形态（ADR-497）同样按绑定
还原后判定：解包赋值（`im, _ = importlib.import_module, x` / `[im] = […]`
/ 嵌套解包 / 星号解包，前段从左对齐、后段从右对齐、星号本身清空）、
`for` 目标（`for im in [importlib.import_module]:`，可迭代对象是元组 /
列表字面量时按位置绑定）、`with … as` 目标
（`with importlib.import_module as im:`）、海象绑定
（`(im := importlib.import_module)`），以及 `getattr` 本身被别名时
（`from builtins import getattr as g` / `g = getattr` /
`g = builtins.getattr` / `b.getattr(…)`）——`getattr` 以
`("builtins", "getattr")` 登记进同一张别名表，但绝不充当边种类
（`g(obj, "attr")` / `g(importlib, "metadata")` 等普通调用不管）。
属性 / 下标目标（ADR-498）同样按绑定还原后判定：`self.im =
importlib.import_module` / `holder.im = importlib.import_module` 按
（基名，属性名）建表，`d["im"] = importlib.import_module` 按（基名，
常量键）建表；调用形 `self.im("backend.integration.x")` /
`d["im"] ("backend.integration.x")`、链式 `im2 = self.im` 后
`im2("backend.integration.x")`、`getattr(self,
"im")("backend.integration.x")`（成员名是属性绑定名）与
`self.g(importlib, "import_module")("backend.integration.x")`（`self.g`
绑定为 getattr 本身）均与名字别名同一规则判定；基名本身被重绑时清掉
该基的全部属性 / 下标绑定，属性 / 下标重绑为非导入值时只清该键，下标
键非常量时清掉该基的全部下标绑定。未解析的下标形
（`d["import_module"] ("backend.integration.x")`，未绑定）与未解析的
属性形同款按站点收口。嵌套属性基（ADR-514，ADR-513 同款设计搬到分层
门禁）：绑定键是（规范基路径，属性名 / 常量键），`self.obj.im =
importlib.import_module` 后 `self.obj.im("backend.integration.x")`、
`mod.holder.im = importlib.import_module` 后 `mod.holder.im(...)`（经其他
模块属性取得）、`self.obj["im"] = importlib.import_module` 后
`self.obj["im"] (...)` 与单层同规则判定（根名经基别名还原，`h = self` 后
`h.obj.im` 落在 `self.obj` 名下）；路径上的对象被重绑时其路径之下的深层
绑定全部失效（`self.obj` 重绑清掉 `self.obj.im`，`self.obj.im` 重绑清掉
`self.obj.im.sub`），根名本身被重绑清掉以该名为根的全部路径。非常量下标键
（`d[k] ("backend.integration.x")`）仍不在口径内，运行时门禁兜底。
跨基名别名还原（ADR-503，ADR-502 同款设计搬到分层门禁）：简单赋值
`h = self` 把 `h` 记为 `self` 的基别名，属性 / 下标绑定与调用一律按
规范基名判定（`h.im(...)` / `h.im = …` / `d2 = d` 后 `d2["im"] (...)` /
`getattr(h, "im") (...)` / `h.g(importlib, "import_module") (...)` 与本体
同一规则判定；别名链传递还原，正向引用保留）；基名被重绑时清掉该基的
全部绑定，重绑前已有含义时清掉指向该名的别名；模块别名下标形
（`b = builtins` 后 `b["__import__"] (...)`）按模块属性形判定（边规则）；
getattr 经下标绑定取得（`d["g"] = getattr` 后 `d["g"] (importlib,
"import_module") (...)`）同样还原。函数 / 类名与函数 / Lambda 参数
进 `bound_names`（方法内 `self` 被重绑即按“已有含义”处理）。
字符串常量传播（ADR-504，ADR-501 同款设计搬到分层门禁）：简单赋值
`k = "import_module"` 把 `k` 记为字符串常量，下标键 / getattr 成员名是
该名字时按记录值判定（`getattr(importlib, k)(...)` / `getattr(self, k)(...)`
（`k` 是属性绑定名）/ `d[k] (...)` / `d[k] = …` / `b[k] (...)`（模块别名
下标形）与字面量同款；成员名是常量但不是导入函数名时不管，如
`getattr(importlib, k)`，`k = "metadata"`）；重绑为别的字符串 / 非字符串 /
`del` 时清除该名字的常量记录；常量认直接字面量赋值与名字链（ADR-507：
`j = k` 时按快照语义抄录源名的当前值，多级链逐级抄录；源名后续重绑 /
`del` 不影响已抄录的值，先用后定不传播）；动态导入首参（目标模块名）自 ADR-506 起同样走常量传播
（`mod = "backend.integration.x"` 后 `import_module(mod)` 按解析值走边规则；
首参名字不在常量表内时仍按非字面量站点收口）。
双重嵌套 getattr 即时调用形（ADR-505，ADR-501 同款 Call 形递归搬到分层
门禁）：`getattr(self, "g")(importlib, "import_module")(...)`（`self.g =
getattr`）/ `getattr(builtins, "getattr")(importlib, "import_module")(...)`
与单层即时调用形同一规则判定（可判定字面量走边规则、其余走站点白名单）；
getattr 别名 `g` / 属性形 `self.g` / 下标形 `d["g"]` / 常量形（内层成员名 /
外层模块别名 / 外层成员名经常量）/ 三重嵌套（递归自带）同款；只取到 getattr
本身的调用（`getattr(self, "g")(builtins, "getattr")`）不是动态导入，不管；
赋值链（`im = getattr(self, "g")(importlib, "import_module")` 后 `im(...)`）
同样还原。`getattr(f(), "g")(...)(...)` 的三重嵌套目标形（外层调用的目标
不是名字）与 `self.g` 未绑定为 getattr 时的嵌套形不在口径内，运行时门禁兜底。
动态导入首参经常量传播（ADR-506，ADR-504 同款常量表搬到首参）：简单赋值
`mod = "backend.integration.x"` 把 `mod` 记为字符串常量，首参是该名字时按
记录值走边规则（`import_module(mod)` / `__import__(mod)` / 别名 `im(mod)` /
`getattr(importlib, "import_module")(mod)` / 下标 `d["im"] (mod)` / 双重嵌套
`getattr(self, "g")(importlib, "import_module")(mod)` 与字面量同款；合法层与
第三方目标 0 条，不再占登记位；相对形按调用方所在包解析）；重绑为别的字符串 /
非字符串 / `del` 时清除记录，先用后定同样解析（全文件单趟近似）；首参名字不在
常量表内（参数、调用结果、重绑为非常量）与关键字形（`import_module(name=mod)`）
仍按非字面量站点收口。
字符串常量名字链传播（ADR-507，ADR-504 同款常量表补名字链）：右值是已记录的
字符串常量名时按快照语义抄录当前值（`j = k`，`k = "backend.integration.x"`；
多级链逐级抄录；解包 / `for` / `with` / 海象 / 带注解赋值目标走同一条
`_bind_assignment` funnel，同样记 / 清链式常量），抄录后的名字与字面量同款
（首参 / 下标键 / getattr 成员名按记录值判定：禁层目标走边规则、合法层与
第三方目标 0 条、不再占登记位、相对形按调用方所在包解析）；源名后续重绑 /
`del` 不影响已抄录的值，先用后定与链自非常量不传播。执行面同款名字链已由 ADR-508 收口（`check_dynamic_exec.py` 的 `_bind_name` 常量登记分支补名字链抄录，快照语义同款）。
字符串常量拼接 / 格式化折叠传播（ADR-509，`_fold_const_str` 共享折叠器；
扩展形态 ADR-511）：右值是静态可折叠字符串表达式时记折叠值——`+` 拼接
（两边都可折叠）、`%` 格式化（模板与全部实参都可折叠，元组 / 单实参 /
字典映射同款）、`.format()`（位置 / 关键字实参同款，转换 `!s` / `!r` /
`!a` 与格式规约同款按 Python 语义求值）、f-string（全部段可折叠，转换与
格式规约同款，嵌套规约递归折叠）、字符串重复（`"ab" * 2` / `2 * "ab"`，
一边是字符串、一边是整数字面量时）；内联在首参 / 下标键 / 成员名处的同款
表达式同样按折叠值判定；折叠只取折叠时刻源名的当前值（快照语义同款）。
单次折叠结果超过 4096 字符即不可折叠（防超大分配）；超限重复 / `%` 字典
缺键 / 非字符串键 / `**` 解包 / 关键字实参非常量 / 非法规约 / 重复次数非
整数字面量不在口径内（折叠失败即不可见，按非字面量站点收口）；执行面同款
拼接 / 格式化折叠传播已由 ADR-510 收口（`check_dynamic_exec.py` 的
`_bind_name` 常量登记分支与 `_resolve_const_key` 同款改调折叠器），执行面
同款扩展形态已由 ADR-512 收口（`_fold_const_int` / `_MAX_FOLDED_STR_LEN` /
扩展形态折叠器同款搬到执行面）。
模块别名经属性 / 下标持有（ADR-516，ADR-515 同款设计搬到分层门禁）：
`self.b = importlib` 后 `self.b.import_module(...)`、`d["b"] = importlib`
后 `d["b"].import_module(...)`、`self.obj.b = importlib` 后
`self.obj.b.import_module(...)`（嵌套属性基）、`self.b = builtins` 后
`self.b.__import__(...)` 与单段模块属性形同规则判定（可判定字面量走边规则、
其余走站点白名单）；链式 `im = self.b.import_module` 后 `im(...)`、下标成员形
`self.b["import_module"] (...)` / `im = self.b["import_module"]`、
`getattr(self.b, "import_module") (...)` / `getattr(d["b"], "import_module") (...)` /
`self.b.getattr(importlib, "import_module") (...)`（`self.b` 是 builtins 别名）/
双重嵌套 `getattr(self.b, "getattr")(importlib, "import_module") (...)` 同款；
模块由成员名定（`import_module` → importlib、`__import__` → builtins），与单段
分支同口径。绑定侧自 ADR-498 起即把模块别名记为属性 / 下标绑定表里的一元组值，
本轮只补读取侧（新增 `_resolve_module_alias`）。重绑语义复用既有清表函数：
属性 / 下标目标重绑只清该键、路径上的对象被重绑时其路径之下的深层绑定全部失效、
根名被重绑时清掉以该名为根的全部路径、下标键非常量只清该基路径的下标绑定。
下标形的基本身是下标形（`d["b"]["import_module"] (...)` 与名字形
`im = d["b"]["import_module"]`）、下标形 getattr（`self.b["getattr"] (...)`）、
模块别名经 `getattr` 取得（`getattr(self, "b").import_module(...)`）与下标在
属性路径中间（`d["k"].b.import_module(...)`）不在口径内，运行时门禁兜底。
模块别名经 getattr / 下标间接取得（ADR-517）：`getattr(self, "b")`（`self.b`
是模块别名；嵌套属性基 `getattr(self.obj, "b")`、根别名 `getattr(h, "b")`、
成员名经常量 `getattr(self, k)` 同款）返回模块本身，`_resolve_getattr_module`
按属性绑定表一元组命中还原，`getattr(self, "b").import_module(...)` /
`getattr(getattr(self, "b"), "import_module") (...)` /
`getattr(self, "b")["import_module"] (...)` / `g = getattr(self, "b")` 后
`g.import_module(...)` / 双重嵌套 `getattr(getattr(self, "b"), "getattr")
(importlib, "import_module") (...)` 均按模块属性形判定；下标调用形的基本身
放宽为下标形（`d["b"]["import_module"] (...)` / `im = d["b"]["import_module"]`）
与调用形（`getattr(self, "b")["import_module"]`）；下标形 getattr
（`self.b["getattr"]` / `d["b"]["getattr"]` / `builtins["getattr"]` /
`b["getattr"]`）里基解析为 builtins 模块时认；`getattr(d, "b")` 不在口径内
（getattr 读属性、不是 dict 项）；下标在属性路径中间（`d["k"].b.import_module(...)`）
仍不在口径内，运行时门禁兜底。
动态执行面门禁（ADR-499，口径扩展 ADR-500、ADR-501、ADR-502、ADR-508、ADR-510、ADR-512、ADR-513、ADR-515、ADR-518）与分层门禁并列、规则各自独立：
`scripts/check_dynamic_exec.py` 以 AST 静态扫描锁死生产代码里的
`eval` / `exec` / `compile` 三形态执行调用（裸名、``builtins`` 属性形、
别名还原、`getattr(builtins, "eval" | "exec" | "compile")` 即时调用形、
`__builtins__` 下标 / 属性形；只判定“执行调用”，不判定“取得引用”；
`dialog.exec()` / `re.compile(...)` 等与执行面无关的调用不管），
调用点必须逐个登记在 `DYNAMIC_EXEC_ALLOWLIST`（键：仓库根相对路径 +
包围函数限定名 + 调用种类），未登记即违规；今天全仓只有沙箱 runner
的 `run_script` 内 `compile` + `exec` 两处（用户脚本执行入口，先经
`script_safety` AST 检查、再进独立子进程受限 globals 执行）。
属性 / 下标绑定（ADR-500，ADR-498 同款）同样按绑定还原后判定：
`self.ev = eval` 后 `self.ev(...)`、`d["ev"] = eval` 后
`d["ev"] (...)`、链式 `ev2 = self.ev` / `ev2 = d["ev"]`、
`getattr(self, "ev") (...)`（成员名是属性绑定名）与
`self.g(builtins, "eval") (...)`（`self.g` 绑定为 getattr 本身）均与
名字别名同一规则判定；未绑定的下标字面量形
（`d["eval"] (...)`，未绑定）按站点收口，未绑定的属性形
（`obj.eval(...)`，属性名是方法名）不管；Lambda / 函数定义的参数名
在各自作用域内遮蔽同名 builtin（裸名调用才遮蔽，属性 / 下标绑定
不受 `self` 参数影响）。推导式目标名（ADR-501）在推导式作用域内
同样遮蔽同名 builtin（可迭代对象部分在外层作用域求值，照报；目标
名不进绑定收集，推导式之后同文件的 `eval(...)` 仍是 builtin 调用）。
双重嵌套 getattr 即时调用形（ADR-501）两层还原后与单层同一规则判定
（`getattr(self, "g")(builtins, "eval") (...)` /
`getattr(builtins, "getattr")(builtins, "exec") (...)`）；字符串常量
传播（ADR-501）：简单赋值 `k = "eval"` 后下标键 / getattr 成员名是
该名字时按其常量值判定，重绑为非常量或别的字符串时清除；字符串常量
名字链传播（ADR-508，ADR-507 同款抄录搬到执行面）：右值是已记录的
字符串常量名时按快照语义抄录当前值（`j = k`，`k = "eval"`；多级链逐级
抄录；解包 / `for` / `with` / 海象 / 带注解赋值目标走同一条
`_bind_target` funnel，同样记 / 清链式常量），抄录后的名字与字面量同款
（下标键 / getattr 成员名按记录值判定）；源名后续重绑 / `del` 不影响
已抄录的值，先用后定与链自非常量不传播。字符串常量拼接 / 格式化折叠
传播（ADR-510，ADR-509 同款折叠搬到执行面；扩展形态 ADR-512，ADR-511 同款
折叠搬到执行面）：右值是静态可折叠字符串
表达式时记折叠值（`+` 拼接两边都可折叠、`%` 格式化模板与全部实参都可
折叠（元组 / 单实参 / 字典映射同款）、`.format()` 位置 / 关键字实参同款
且转换 `!s` / `!r` / `!a` 与格式规约同款按 Python 语义求值、f-string 全部段
可折叠且转换与格式规约同款（嵌套规约递归折叠）、字符串重复 `"ab" * 2` /
`2 * "ab"` 一边是字符串、一边是整数字面量时）；内联在下标键 / getattr
成员名处的同款表达式同样按折叠值判定；折叠只取折叠时刻源名的当前值
（快照语义同款）；单次折叠结果超过 4096 字符即不可折叠；折叠失败即不可见（超限重复 /
`%` 字典缺键 / 非字符串键 / `**` 解包 / 关键字实参非常量 / 非法规约 / 重复次数非
整数字面量 / 非常量实参 / 拼接非字符串 /
`%` 实参数量不匹配），执行面无站点概念，不可见即不报。基名本身被重绑时清掉该基的全部属性 / 下标
绑定，属性 / 下标重绑为非执行值时只清该键，下标键非常量且不可解析时清掉该基的
全部下标绑定。嵌套属性基（ADR-513）：绑定键是（规范基路径，属性名 / 常量键），
`self.obj.ev = eval` 后 `self.obj.ev(...)`、`mod.holder.ev = eval` 后
`mod.holder.ev(...)`（经其他模块属性取得）、`self.obj["ev"] = eval` 后
`self.obj["ev"] (...)` 与单层同规则判定（根名经基别名还原，`h = self` 后
`h.obj.ev` 落在 `self.obj` 名下）；路径上的对象被重绑时其路径之下的深层绑定
全部失效（`self.obj` 重绑清掉 `self.obj.ev`，`self.obj.ev` 重绑清掉
`self.obj.ev.sub`），根名本身被重绑清掉以该名为根的全部路径。
模块别名经属性 / 下标持有（ADR-515）：`self.b = builtins` 后 `self.b.eval(...)`、`d["b"] = builtins` 后 `d["b"].eval(...)` 与单名 `b = builtins` 后 `b.eval(...)` 同规则判定（种类 `builtins.eval`）；嵌套属性基（`self.obj.b` / `mod.holder.b`）、根别名处绑定并调用（`h = self.obj` 后 `h.b = builtins` 再 `h.b.eval(...)`）、链式 `ev = self.b.eval` 后 `ev(...)`、`getattr(self.b, "eval") (...)` 与 `self.b.getattr(builtins, "eval") (...)` 同款；下标调用形 `self.b["eval"] (...)` 仍按站点收口（种类 `subscript:eval` 不变）。重绑语义与嵌套属性基一致：根名重绑清掉以该名为根的全部模块别名绑定，下标键非常量只清该基路径的下标模块别名绑定。
模块别名经 getattr / 下标间接取得（ADR-518，ADR-517 同款设计搬到执行面）：`getattr(self, "b").eval(...)` / `getattr(getattr(self, "b"), "eval") (...)` / `getattr(self, "b")["eval"] (...)` / `ev = getattr(self, "b").eval` 后 `ev(...)` / 双重嵌套 `getattr(getattr(self, "b"), "getattr")(builtins, "eval") (...)` / `d["b"]["eval"] (...)` / `ev = d["b"]["eval"]` / `self.b["getattr"] (...)` / `d["b"]["getattr"] (...)` / `builtins["getattr"] (...)` / `b["getattr"] (...)` / `g = getattr(self, "b")` 后 `g.eval(...)` 均按危险调用判定，种类沿用既有编码（`builtins.eval` / `getattr-builtins:eval` / `subscript:eval` / `eval`）；`getattr(d, "b")` 不在口径内（getattr 读属性、不是 dict 项）。两条门禁链至此全部闭合（478→518）。
跨基名别名还原（ADR-502）：`h = self` 后 `h.ev(...)` /
`h.ev = eval`、`d2 = d` 后 `d2["ev"] (...)`、`getattr(h, "ev") (...)`
与本体同一规则判定，别名链传递还原；基名本身被重绑时清掉该基的
全部绑定，重绑前已有含义时清掉指向该名的别名（正向引用保留）；
`b = __builtins__` 后 `b["eval"]` 按 `__builtins__` 下标形判定。
`getattr` 成员名不可见（既非字面量也非已记录的字符串常量名）、别名经属性
取得后跨基调用（`self.obj.ev = eval` 后 `h = self.obj` 再 `h.ev(...)`）、`getattr(d, "b")`（getattr 读属性、不是 dict 项）、下标在属性路径中间（`d["k"].ev`）与三重嵌套目标形
（`getattr(f(), "g")(...)(...)`）仍不在口径内；分层门禁的嵌套属性基同款形态
已由 ADR-514 收口，分层门禁的模块别名持有同款形态已由 ADR-516 收口，
分层门禁的模块别名间接取得同款形态已由 ADR-517 收口
（`getattr(self, "b").import_module(...)` / `d["b"]["import_module"]` /
`self.b["getattr"] (...)`），执行面同款间接取得形态
（`getattr(self, "b").eval(...)` / `d["b"]["eval"]` /
`self.b["getattr"] (...)`）已由 ADR-518 收口，两条门禁链至此全部闭合（478→518）。
`__import__` / `import_module` 仍归分层门禁，本门禁不重复判定。执行调用
不走 `find_spec`，没有运行时兜底——静态门禁是执行面的唯一防线。CI 的
`layering` job 同步跑本脚本。裸包导入
（`from ..config import X`）是静态与运行时唯一分歧：静态判违规、运行时因
父包导入不判定而跳过，以分歧契约测试锁死（`tests/test_adr494_layering_dynamic_sites.py`）。
注意：不要改用
`sys.addaudithook("import", …)` 拦截动态导入——CPython 3.12.3 实测
`importlib.import_module(...)` 不触发 `"import"` 审计事件（见 AGENTS.md
§8 同名陷阱）。例外清单（规则集中在脚本顶部注释，改规则先改脚本 + 测试）：

- 叶子模块（纯数据 / 纯异常 / 纯路径，无 I/O）可被任何层导入：
  `config.runtime_config`、`config.app_paths`、`config.text_source_config`、
  `infrastructure.network_errors`、`version`，以及整个 `models`、`utils` 层。
  `config` 包导出为 PEP 562 惰性（ADR-653），导入叶子不拖入兄弟模块；
  应用日志路径同归 `app_paths.log_file_path()`（数据目录 `logs/app.log`，
  `TYPETYPE_LOG_FILE` 可覆盖），`utils.logger` 不得自拼路径。
  环境路径根口径（ADR-745）：XDG/APPDATA 仅绝对路径采信、相对忽略，
  在位时不求值 home（home 不可解析的沙箱靠 XDG 启动）；相对 HOME
  钉绝对，根目录恒为绝对路径、不随启动 cwd 分裂。
- `ott_sdk` 是零依赖纯核心：不得导入任何 backend 层（含 `models` / `utils`
  叶子）；反过来 `application` / `ports` / `presentation` /
  `integration` 可以“纯函数 + 调用方注入 I/O”的方式使用它。
- `config/container.py` 是唯一组合根，可导入任何层；反过来它与
  `config.font_setup` 只允许被仓根 `main.py` 导入。

### RuntimeConfig 的边界

| 用法 | 是否允许 |
|:--- |:--- |
| `TextSourceGateway` 持有并做来源路由 | ✅ |
| `TextAdapter` 持有并做 UI 展示 | ✅ |
| `TextAdapter` 依据配置做业务决策 | ❌ |
| Bridge 直接依赖 RuntimeConfig | ❌ |
| Bridge 直接持有 Integration 对象 | ❌ |

---

## 修改一个功能时怎么判断改哪里

| 场景 | 通常改 |
|:--- |:--- |
| 新增本地文本来源 | `config.json` `text_sources` 加条目（`{label, local_path}`），零代码 |
| 新增远程文本源 | 订阅 OTT Repo 源仓库（`source_repos`），或新增独立 Provider 栈（参考晴发文） |
| 新增统计规则 | `TypingService` / `CharStatsService` → entity/DTO → 测试 |
| 新增 QML 能力 | QML 页面 → `Bridge` → 对应 `Adapter` → 必要时加 worker |
| 新增跨组件业务流程 | `application/usecases/` → gateway/port → adapter 调用 |

---

## 已知陷阱（架构设计类）

> **分类说明**：编码实践类陷阱见 [AGENTS.md § 已知陷阱](../AGENTS.md#8-已知陷阱)。

### 误区 1：所有业务都必须经过 UseCase

不是。**有编排价值 → UseCase**，**单服务调用 → Adapter 直连 Domain Service**。强行包一层纯转发 UseCase 只会增加间接层。

### 误区 2：`TextAdapter` 持有 `RuntimeConfig` 等于做业务路由

不是。它目前只做来源列表展示和默认来源展示。业务路由在 `TextSourceGateway`。

### 误区 3：Domain 不能依赖 Repository 协议

Domain 可以依赖 **抽象协议（Port）**，不能依赖 **具体实现（SQLite / HTTP / Qt）**。

### 误区 4：QML 不允许指定任何字体

普通 UI 字体由 `main.py` 统一设置；但 `TypingPage.qml` 对正文使用了专用阅读字体，这是当前实现。

### StackView 生命周期时序陷阱

`Connections.enabled: StackView.status === StackView.Active` 守卫时，`StackView.onActivating` 发出的信号会被丢弃。必须用：

```
onActivating → 只做状态重置
onActivated → Qt.callLater() 延迟触发信号
```

相关决策见 [ADR-003：单实例页面导航](./decisions/003-single-instance-page-navigation.md)。

### 载文异步结果必须具备跨来源请求身份

Adapter 内部的 generation 只能阻止其自身旧 Worker 回调，不能表达“用户已切换到另一来源”或“同一文章重新选择了同一片”。因此载文请求身份必须由 Bridge/Coordinator 维护，至少比较来源、标识、片号、片大小和 generation。

来源切换、退出分片、普通全文载文都必须失效当前请求。后台任务可以继续运行，但不得挂接或修改活动会话；同源重选必须先让 Adapter 失效旧请求，再提交新请求。此规则是 ADR-001 所要求显式 pending-request 协议的最小实现，不意味着 `TextLoadHubPage` 或三层文本源模型需要重写。

---

## 文本源三层模型

> 决策依据：ADR-008（`docs/decisions/008-text-source-three-layer-model.md`）。
> 按「数据如何到达客户端」划分三层，不强行统一。
>
> **命名约定**：第 2 层的用户-facing 名称是**开源文库**；标准边界是 OTT Core v1。`/ott/v1` 是协议路径版本，OTT adapter 当前包版本是独立的 `0.5.0`；不要把旧 adapter 文案中的 “v2” 当成协议版本。实现类型为 `OttFederationProvider`（多 repo 联邦聚合）+ `OttClient`。旧的 `OttTextProvider` / `RegistryTextProvider` / `registry.primary_url` / `Loader` / `LeaderboardMode` 已随 ADR-013 移除，OTT 统一走 `source_repos` 订阅。

### 三层职责对照

| 维度 | 第 1 层：本地文件 | 第 2 层：开源文库 | 第 3 层：即时拉取 |
|:---|:---|:---|:---|
| **数据来源** | 用户/打包 txt | OTT Repo 订阅源仓库 | 第三方实时 API / LLM |
| **时效性** | 静态 | 日级/周级延迟可接受 | 秒级，用户实时交互 |
| **网络韧性要求** | 无 | 低（离线读缓存兜底）| 高（实时）|
| **客户端缓存** | 不需要 | **必须**（TTL + stale-while-revalidate） | 不需要 |
| **账号要求** | 无 | 无 | 晴发文有（token_store）；AI 有（keyring）|
| **现配实现** | ✅ `QtLocalTextLoader` | ✅ `OttFederationProvider` + `OttSegmentProvider` | ✅ 晴发文 / AI 智能推荐独立 Pipeline |
| **配置入口** | `config.json` `text_sources` | `config.json` `source_repos` | 独立配置段 / 设置页 |

### 文本源扩展路径

| 想加什么 | 走哪层 | 改动量 |
|:---|:---|:---|
| 新本地练习文件 | 第 1 层 | `config.json` `text_sources` 加 1 行（`{label, local_path}`），零代码 |
| 静态文集（每日一文、古诗文等）| 第 2 层 | OTT 仓库加脚本或导入内容；typetype 通过 `/ott/v1` 读取 |
| 第三方带认证实时源 | 第 3 层 | 完整 Port + Gateway + UseCase + Adapter（参考晴发文）|

### v2 来源模型（ADR-013 收敛后）

- `Loader` 收敛为仅 `LOCAL_FILE`，`LeaderboardMode` 枚举整体删除，`TextSourceEntry` 简化为 `{key, label, local_path}`（均为本地文件）。
- OTT 订阅不再进 `text_sources`：源仓库条目统一在 `source_repos` 订阅，由 `RegistryAdapter`（Worker 异步）聚合到载文中心「开源文库」标签。
- 晴发文 / AI 智能推荐保持独立 Pipeline，不经过 `TextSourceGateway` 路由。

### 晴发文特殊地位

晴发文独立于 `TextSourceConfig.sources`（拥有自己的 Port / Gateway / UseCase / Adapter），
不走 `TextSourceGateway` 路由。它是第 3 层（即时拉取）的参照实现，保持不动。

```
         TextSourceConfig.sources（v2：仅本地文件）
                   │
                   ▼
                 第1层
               本地文件
         (QtLocalTextLoader)

         OttFederationProvider（第 2 层，走 source_repos 订阅）
                   │
                   ▼
                 开源文库
         (ott-instance / ott-rule / ott-script)

                    ┌────── 晴发文独立 Pipeline ──────┐
                    │  WenlaiProvider → WenlaiGateway │
                    │  → LoadWenlaiTextUseCase        │
                    │  → WenlaiAdapter               │
                    └────────────────────────────────┘

                    ┌────── AI 智能推荐独立 Pipeline ──┐
                    │  LlmTextProvider → AiGateway    │
                    │  → AiTextAdapter                │
                    └────────────────────────────────┘
```

### 开源文库缓存层

内部实现为 `OttFederationProvider`（多 repo 联邦）+ `OttClient`。标准路径按 `/ott/v1` Service Profile → Static Profile (`/ott.json`、`/sources.json`、`/entries.json` 等) 的顺序读取；manifest `endpoints[].profile` 显式声明 `service`/`static` 时，客户端尊重声明、只探测对应 profile（如内置 `file://` 静态源不再无谓打 service 路径）；adapter-private `/api/entries` 不作为 typetype 客户端依赖面。

缓存层决策树（`RepoManifestCache` / 条目缓存）：

```
fetch_text_by_key(key)
  ├─ cache_hit + 未过期 → 返回缓存
  ├─ cache_hit + 过期 → 返回 stale + 后台刷新（stale-while-revalidate）
  ├─ cache miss + 在线 → 请求订阅源仓库 URL，成功写缓存
  └─ cache miss + 离线 → 返回 stale（无视 TTL 兜底）
```

### 动态源快照目录（Content Snapshot + Freshness）

- `EntrySnapshotStore`（integration，服务层只依赖 `ports/entry_snapshot_store.py` 协议）：`registry_cache_dir()/snapshots/{authority_hash}/{entry_id}.json`，列表物化内容落盘，原子写，保留最近 N 条
- `RefreshPolicy`（`ott_sdk/refresh_policy.py`；`integration/refresh_policy.py` 只留兼容 re-export 薄垫片，ADR-485）：static / interval / on_demand 三模式；用户覆盖（`config.source_refresh_overrides`）> manifest 声明（未来）> 推断（instance→static、rule/script/bridge→on_demand）
- `SnapshotCatalogService`（application）：物化→写快照→prune；`load_entry` 快照优先（不重抽）；`scheduled_tick` 仅刷新 interval 到期源；联邦依赖只走 `ports/federation_provider.py` 协议（ADR-486），存储只走两 Port 协议（ADR-485）
- D6 权利门禁：`rights.status == "taken-down"` 的源不在联邦建客户端、不服务条目（ADR-423）；其已落盘快照在目录视图隐藏、本地保留备审计，不当作掉线源清理；`disputed` 的源继续服务，组头亮「权利争议」徽章、源详情弹窗展示许可/来源/状态；`unmaintained` 的源继续服务、降级展示——组头亮「无人维护」弱化徽章（次要色）、源详情弹窗权利状态行出「无人维护，内容继续提供，但可能过时」（ADR-462，ADR-009 part2；两处白名单 `ott_sdk/manifest.py` 的 `RIGHTS_STATUSES` 与联邦防御白名单均须放行该值）；注册表 claims 命中时组头徽章翻为「已认领」、详情弹窗权利状态行出「已由 @<handle> 认领，源信息待更新」（认领只改展示，不翻状态、不影响服务，见 ADR-465）；「我的订阅」行内亮「已下架」红徽章 + 状态行报已下架数（摘要 `taken_down_sources` 透传，ADR-424）；HCI H1 订阅反馈闭环已落地（发现页 / 目录直加行内「正在订阅…」→「已订阅 ✓」/ 失败红字 + 「重试」，物化失败信号 `repoMaterializeFailed`，成功 toast 4 秒，见 ADR-425）；HCI H2 信任确认引导已落地（新订阅 pending 时改发带「去确认信任」/「稍后在「我的订阅」里确认」两个动作的 Warning toast，点动作直达配置弹窗信任行；「我的订阅」pending 行状态短句「还没确认信任」+ 「去确认」快捷按钮（H2 的引导小字已删、行高统一 56，见 ADR-438）；分流函数在 `HubActivationHandler.notifySubscriptionAdded`，见 ADR-426）；HCI H3 添加订阅输入校验已落地（空/非法 URL 前端拦截：空输入红字「请先粘贴订阅地址」，非法地址红字格式提示，对话框不再静默关闭；「确定」为自定义 footer 的 ActionRole 按钮，校验通过才显式 accept()，因标准按钮的 onAccepted 拦不住关闭；`file://` 本地订阅不误拦；见 ADR-427）；HCI H4「载入跟打」禁用原因已落地（未就绪原因 `loadHint` 在 `HubActionBar` 内由已有输入派生；ADR-456 精简后只剩校验透传一支，加载态与未选中态改由布局表达——联邦载入中是同行 Busy +「已等 N 秒」、来源加载中是左栏列表头 Busy、未选中是左栏无高亮行 + 右栏信息卡缺席 + 按钮置灰，`loadHint` 为空时禁用按钮上的悬停提示隐藏；状态文案优先级错误 > 原因 > 状态；禁用态按钮的悬停说明由覆盖层 MouseArea 提供，因禁用控件收不到 hover；校验文案经 `HubRightPanel` 别名透传，页面零改动；见 ADR-428、ADR-456）；HCI H5 发现页可找已落地（搜索框 200ms 去抖 + tag 筛选 + 推荐最多/名称两档排序 + 「已订阅 ✓」态取自 `bridge.getRepos()` URL 集合，过滤与排序只在展示层 `_visibleHubs` 做，后端 `list_hubs` 口径不动；`Repeater` 换 `ListView`，无匹配态带「清除筛选」；见 ADR-429）；HCI H6 首屏与入口已落地（没切换过的组默认只展开第一组、其余收起，`OpenLibraryListModel.default_expanded(key)` 按组判定，显式切换仍优先；开源文库空态加「浏览注册表」直达发现页（信号链面板 → 来源栈 → 主布局 → 页面打开对话框），「添加订阅」对话框里的「浏览注册表」改主按钮样式；见 ADR-430）；HCI H7 钉扎可用性已落地（退化方案：后端无“列出可用 tag”接口，故不做 tag 下拉；钉扎输入框即时格式校验，与后端 `is_valid_repo_ref` 同口径，非法立刻出人话红字、点「钉扎」不调后端，改对即清；可钉扎地址下方给 Releases 指引，由订阅地址派生 `github.com/<owner>/<repo>/releases`，点链接走系统浏览器；见 ADR-431（ADR-441：问句与说明已删，指引改独立行内按钮「查看 Releases 里的可用版本」））；HCI H8 文案大白话已落地（术语对照表全仓统一替换：tier 长标签换成静态文本/规则抓取/在线接口/脚本（需签名），发现页「背书」统一换成「推荐」、「未维护」换成「很久没更新」+ 悬停解释，注册表加载失败与源级刷新失败只在展示层转述成人话，后端信号原文不动，页面行数仍守 651 预算；见 ADR-432）；HCI H9 键盘可达性已落地（列表方向键浏览 + Enter 选中、已选中行再按 Enter 或 Ctrl+Enter 直接载入、左右方向键收起/展开当前组、搜索框 Down 进列表、Tab 链搜索框 → 来源筛选 → 列表 → 组头按钮、鼠标点行同步键盘焦点行、焦点行 2px 主色描边环与选中态底色 + 左指示条区分、发现页/添加订阅/我的订阅三个对话框 Esc 可关；对话框是 Popup 不是 Item，不能直接挂 Keys，Esc 靠 closePolicy: CloseOnEscape + 打开即获焦点 + 内容根 Keys 兜底；模型行结构与后端均不动，见 ADR-433；续 ADR-789：焦点行补行不只挂获焦事件——本地列表重建保焦点行、其余列表 onCountChanged/历史表 onRowsChanged 同口径补行，模型晚到不再让焦点环缺席）；HCI H10 P2 polish 上已落地（刷新三处改名「刷新全部源」「只刷新这个源」「立即刷新这个源」（含超时报错指向与 ott-instance 的「内容未变不刷新时间」说明保留）；搜索框加 ✕ 一键清除（RinUI 内置 clearBtn 只获焦才显示，故自备覆盖按钮，`clearEnabled: false`）+ 无匹配态加「清除搜索」；条目行悬停「双击直接载入跟打」已删（ADR-438；双击手势不动）、右栏「双击条目可直接载入」提示行已删（ADR-456；双击手势不动）；订阅行可点（底层 MouseArea + 悬停底色）与徽章直达已下架清单；管理弹窗加「已下架的源（N）」一节（下架原因取不到，manifest 的 `rights` 只含 license/provenance/status，故不编造）与点「拒绝」后拒绝态信任行只留「信任」按钮（ADR-441 替代 H10 的说明小字，回头路由按钮本身表达）；信任模型、许可白名单与后端均不动，见 ADR-434）；HCI H11 P2 polish 下已落地（目标放大到 32 px：列表头与组头按钮 28 → 32 px，组头高 38 → 40 px；发现页加载骨架 3 行灰条（加载小字已删，见 ADR-438），联邦载文 Busy 旁「已等 N 秒」（1 秒计时，结束清零）；右栏状态文案最多 2 行，超长截断悬停看全文，错误文案旁「复制」按钮经信号链调 appBridge.copyToClipboard；添加订阅成功 toast 与发现页统一 4 秒 + 去向文案，失败无 toast（H1 行内红字 + 重试）；本地文库「导入文本」按钮不在 H-16 范围内，仍为 28 px；信任模型、许可白名单与后端均不动，见 ADR-435）；信号口径修复已落地（`repoManifestPreviewed` / `registryIndexLoaded` / `sourceStatusChanged` 与 bridge 转发三路的 dict payload 由 `Signal(object)` 改 `Signal(dict)` / `Signal(str, dict)`，否则 QML 读不到 dict 的键、目录预览与发现页不渲染；另修非目录预览不清旧目录行的残留；见 ADR-436）；“布局自己会说话”R4 第三遍交互收口已落地（发现页与订阅管理列表补方向键浏览 + Enter/Space 操作 + 焦点环：发现页 Enter 订阅、订阅管理 Enter 打开管理（pending 行直达信任确认）、Space 切换启用；添加订阅预览进行中按钮禁用 + 转圈、提交中「确定」禁用与 URL 输入只读；会消失/禁用的按钮点下后焦点有确定去向——清除筛选/清除搜索回搜索框、刷新/错误重试加载结束回落到发起处；组头刷新/详情按钮的键盘等价（I5）已收口为行内快捷键 R / I（列表持有键盘焦点时生效，三种行通用，Tab 链不动，见 ADR-444）；两下钻弹窗盘点已落地（RepoConfigDialog / SourceInfoDialog 共 47 条：删 8、改布局表达 2、例外保留 10，见 ADR-440）；R4 第二遍已落地（10 条全清 + 2 条改布局表达，删文字顺带修了弹窗内容超 540px 上限致危险区溢出框外，见 ADR-441）；R4 第三遍（两下钻弹窗）已落地（信任确认/拒绝后焦点有确定去向——拒绝后落到「信任」按钮、确认后摘要回包时回落到启用开关；钉扎提交进行中按钮禁用 + 输入框只读、回包两路清标志；源详情刷新进行中按钮禁用 + 行内转圈（状态由后端 refreshingFederatedSources 派生）；两弹窗 + 嵌套删除确认弹窗补 H9 同款 Esc 关窗；附带修 J6（manageRequested 四路发射点补齐第 4 参，四路进管理自 H10 起全断）与 J8（订阅行 delegate 显式声明 index，行点按自 ADR-439 起就断）；附带发现：源详情弹窗 460px 上限致内容溢出 59px、刷新行被页脚遮住（几何探针核实），见 ADR-442；溢出已修复（中间信息区进 QQC.ScrollView、操作行钉底，460px 上限不动；按钮底边 − 页脚顶边由 +31px 变 −28px，可滚 49px，见 ADR-443））
- `RefreshScheduler`：QTimer 60s tick，Qt 环境可用，非 Qt 降级手动；依赖接收端只走 `ports/scheduled_refresh_sink.py` 的 `ScheduledRefreshSink` 协议（`scheduled_tick`，ADR-491）

## OTT Repo 控制面（Phase 1-3，多 authority 联邦聚合 + 规则/脚本源）

> 决策依据：ADR-010（`docs/decisions/010-decentralized-source-ecosystem.md`），设计文档 `docs/designs/decentralized-source-ecosystem.md`。
> OTT Core v1 **数据面不变**；本节是独立的 **OTT Repo 控制面**（订阅、信任、发现），按 Phase 1「零协议变更」落地。

### 架构定位

```
Directory（可选，发现层）                ← 未来 Phase 2+
  └─ Repo（源仓库 / 订阅）               ← 控制面核心（本节）
       └─ Instance / Rule / Bridge（源）
            └─ Entry / Segment          ← OTT Core v1 数据面（不变）
```

| 组件 | 位置 | 职责 |
|:---|:---|:---|
| `SourceRepoEntry` / `SourceReposConfig` | `runtime_config.py` | 订阅列表数据模型（v2：纯订阅，`registry.primary_url` 已删除）；`ipfs_cid` 为订阅时从注册表 hub 携带的目录 CID（ADR-464：只用于首次 manifest 拉取，非法落空串）；配置读回值域封顶（枚举先认 str、开关不反转、TTL/上限/列表/字符串有界，ADR-708）；本地路径身份单点 clean_local_path（非空 ≤4096 字、超界拒绝不截断，ADR-712：font_config 非 dict 折叠 no-op、ui.reader_font_path 读回丢弃毒化键/写入清空、bridge 两端同界；QSettings 手动设备路径 clean_device_paths 去重封顶 64 条读回自愈、解析缓存封顶；regex_worker 非 dict 载荷回 bad_input）；未来版配置只读降级（ADR-750：schema_version 真 int 高于本版时不迁移/不写回/保存拒绝、运行期文件被换成未来版同样拒绝，降级或双机同步不销毁新版设置；打字历史 version 同口径；字统计库同轴 ADR-751：user_version 盖章当前 schema 版、打开前 mode=ro 探针判超版/未知列、未来版只读播种内存库原库逐字不动，改表结构须同步 bump _SCHEMA_VERSION） |
| `RepoManifestCache` | `integration/ott_repo_manifest.py`（Presentation 层只依赖 `ports/repo_manifest_cache.py` 协议，ADR-488） | 单订阅 manifest 拉取与缓存（TTL/stale/原子写/后台刷新）；首次拉取主 + jsDelivr 失败后走订阅携带的注册表 CID 的 IPFS 网关（ADR-464），已缓存 manifest 的 CID 优先于订阅 CID |
| `validate_repo_manifest()` | `ott_sdk/manifest.py`（`integration/ott_repo_manifest.py` 薄转发） | manifest 校验与归一化（遵循 OTT Repo v1 草案）；源级 `rights`（license / provenance / status）归一化保留（D6，ADR-423）：非法值回退缺省、provenance 超 200 字截断、缺 rights 即 `unknown` + `active`；ott-script 的 `rights` 合并 `min_api_level` 与治理三字段 |
| `decide_manifest_trust()` / `decide_user_confirm()` / `decide_user_reject()` | `ott_sdk/trust.py`（`integration/ott_repo_manifest.py` 的 `_verify_trust` 与 `runtime_config.py` 的确认/拒绝方法为薄壳） | TOFU 信任状态机纯决策（ADR-023）：无签名 → unverified、无效签名 → failed、首次/变更/撤销 → pending（粘性不写盘）、用户确认仅 pending + 已固定公钥 → verified |
| L1 规则纯核心 | `ott_sdk/rule.py`（`integration/ott_rule_interpreter.py` 为薄壳，只剩 DNS/网络/子进程/bs4 集成与执行管线） | 字面量 IP 拦截、permissions 白名单、分页整数、Content-Type 声明、JSON path 提取、变换管道、JSON 深度守卫（ADR-024） |
| 执行管线纯核心 | `ott_sdk/pipeline.py`（`integration/ott_rule_interpreter.py` 为薄壳，只剩 DNS/httpx 抓取/DSL 求值/正则子进程/bs4 集成与分页抓取循环） | 规则形态校验、请求方法/请求头/请求体归一化、分页规划、响应解析、entry 纯构件（标题回退、确定性身份、authority 解析、来源元数据）（ADR-025）与 entry 拼装（时间戳由调用方注入，ADR-033）与流式响应截断（ADR-035） |
| 统一执行门控 | `ott_sdk/execution.py`（`integration/ott_rule_interpreter.py` 按原顺序逐段消费其纯决策，URL/DNS 与 DSL 求值段仍在解释器） | 形态 → 权限 → Content-Type → 分页四段纯决策串成的 RuleExecutionPlan（ADR-026） |
| 快照目录读取模型 | `ott_sdk/snapshot.py`（`application/services/snapshot_catalog_service.py` 的可见性/装饰/孤儿判定与 `integration/entry_snapshot_store.py` 的排序为薄壳，磁盘遍历/联邦物化/策略到期判定仍在调用方） | 快照排序、视图可见性、freshness 装饰、相对时间文案与孤儿快照判定（ADR-027）；D6：taken-down 源的快照视图隐藏但本地保留（ADR-423） |
| 快照物化判定纯核心 | `ott_sdk/snapshot_materialize.py`（`application/services/snapshot_catalog_service.py` 的内容指纹、内容未变判定与 captured_at 推进为薄壳，联邦物化、快照读写、prune、源状态记录、策略解析与静态复查间隔的配置读取仍在调用方） | 内容指纹、内容未变判定（指纹 + 归属元数据比对）、captured_at 推进（未变保留、变化取 now）（ADR-046） |
| 快照调度纯核心 | `ott_sdk/snapshot_schedule.py`（`application/services/snapshot_catalog_service.py` 的后台 revalidate 到期判定与掉线源清理判定为薄壳，联邦物化、快照读写、prune、源状态记录、策略解析与静态复查间隔的配置读取仍在调用方） | 无快照/上次失败到期、on_demand 不到期、interval/static 到期判定（状态检查时间回退与恰到期口径）、掉线源清理集（仅订阅仍存活时清理；D6：taken-down 的源不算掉线，快照保留备审计）（ADR-047） |
| 快照存储写路径纯核心 | `ott_sdk/snapshot_store.py`（`integration/entry_snapshot_store.py` 的目录名/文件名、保留条数钳制、payload 组装与检查时间解析、prune 删除集、interval 到期判定为薄壳，磁盘遍历/原子写/目录清理仍在调用方） | authority 目录名、快照文件名、保留条数钳制、写盘 payload 组装与 last_checked_at 解析、prune 删除集、interval 到期判定（ADR-045） |
| URL 纯语法校验 | `ott_sdk/url.py`（`integration/ott_rule_interpreter.py` 的 `validate_url` 为薄壳，只剩域名分支 DNS 解析本身） | scheme / 端口 / host 形态 / localhost / 字面量 IP 拦截，域名分支 DNS 段仍在解释器（ADR-028） |
| DNS 结果校验与 HTTP pin 纯核心 | `ott_sdk/url.py`（`integration/ott_rule_interpreter.py` 的 `validate_url` 域名分支与 `_pin_url` 为薄壳，只剩 DNS 解析本身） | 解析结果逐一拦截（validate_url 与 _pin_url 共用循环）、pin 前置判定与 pin URL/Host 头构造（ADR-029） |
| extract_spec 分派判定纯核心 | `ott_sdk/extract.py`（`integration/ott_rule_interpreter.py` 的 `extract_field` 为薄壳，只剩正则子进程/bs4 执行与抓取循环） | spec 形态分派（JSON path / 正则 / CSS / stringify）、正则 pattern 去斜杠、正则首值选取（ADR-030） |
| DNS 失败归因纯核心 | `ott_sdk/url.py`（`integration/ott_rule_interpreter.py` 的 `_url_dns_failed` 为薄壳，只剩对候选 host 的 DNS 解析本身） | 判定 URL 是否属于“域名暂时解析失败”候选并返回待解析 host，非候选（配置非法/字面量 IP）返回 None（ADR-031） |
| 通用归一化 / 脱敏纯核心 | `ott_sdk/normalize.py`（`integration/ott_normalization.py` 为薄转发） | script/bridge authority 指纹、file URI 转本地路径、GitHub raw → jsDelivr 映射、IPFS CID 真解析校验 + 公开网关 URL 派生 + GitHub 形 URL 仓内路径提取（ADR-463）、日志脱敏、safe_int（钳 ±10^15）与 summary/source 固定形状归一化（文本只认 str、身份 ≤4096 超界回空、计数钳 [0,10^15]、content_mode 只认 inline/segmented，ADR-705）、详情/分段归一化 normalize_detail/normalize_segment（只留协议已知字段、error 信封/content 非 str/正文超 16M 字按候选失败回 None 继续试下一候选，两客户端共用，ADR-706）、身份/展示清洗单点 clean_identity/clean_text 供脚本/桥接/规则三路条目生产者拼装期共用（ADR-707）；网络与缓存读写仍在调用方（ADR-032） |
| ott-script AST 安全检查纯核心 | `ott_sdk/script_safety.py`（`integration/ott_script_safety.py` 为薄转发，`ott_script_client.py` 直接导入 ott_sdk） | 黑名单 import/call、对象模型逃逸属性、动态导入检测与赋值/导入别名解析；子进程沙箱执行与下载缓存仍在调用方（ADR-034） |
| 联邦层纯决策核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的版本协商、声明提取与刷新策略段为薄转发，旧私有名为兼容别名） | OTT Core 版本约束满足判定、repo requires 不兼容原因、脚本 permissions/rights 声明提取、source 刷新策略映射（公共 refresh 优先、rule.schedule 兼容）；endpoint 排序计算已抽至 ott_sdk（ADR-044），失败计数状态、网络与缓存读写仍在调用方（ADR-036） |
| OTT Core v1 客户端路由纯核心 | `ott_sdk/client.py`（`integration/ott_client.py` 的路由三段为薄转发，常量由 ott_sdk 重导出） | profile 试探顺序、primary + mirror + IPFS 网关 base 候选 URL 列表（ADR-463：网关追加在最后，仓内路径只从 GitHub raw / jsDelivr 形 URL 派生）、静态分段拼装（偏移/字符数/sha256 哈希）；分页循环、归一化与抓取回调仍在调用方（ADR-037） |
| ott-script 下载校验纯核心 | `ott_sdk/script_download.py`（`integration/ott_script_client.py` 的缓存键 / URL 最小校验 / checksum 比对为薄转发，旧私有名为导入别名） | 脚本缓存键、下载 URL 最小校验（仅 http/https、非内网 IP 字面量、域名放行）、期望 checksum 归一化与比对（空期望放行）；流式下载、缓存读写、AST 检查与沙箱执行仍在调用方（ADR-038） |
| ott-script 执行结果整形纯核心 | `ott_sdk/script_entries.py`（`integration/ott_script_client.py` 的 `ScriptSandbox._normalize_entries` 为薄转发，超限日志经 on_oversize 回调保留） | 字符串条目包 dict、非法条目丢弃（content 只认非空白 str、容器不 str() 垃圾化，ADR-707）、单条内容 UTF-8 字节上限、entry_id 回退、字段缺省值与条目数上限，最终形状由 normalize_summary 定型后贴回 content；子进程执行、凭据注入与 stdout JSON 解析仍在调用方（ADR-039） |
| ott-script 执行前 API level 门控纯核心 | `ott_sdk/script_gate.py`（`integration/ott_script_client.py` 的 `ScriptSandbox.execute_strict` 开头门控为薄转发，按返回原因记原口径日志） | None 放行、int() 高于客户端跳过、int() 抛 TypeError / ValueError 跳过；子进程执行、凭据注入与 stdout JSON 解析仍在调用方（ADR-040） |
| ott-script 子进程输出整形纯核心 | `ott_sdk/script_output.py`（`integration/ott_script_client.py` 的 `ScriptSandbox._execute_in_subprocess` 输出处理段为薄转发，日志口径仍由调用方保留） | stderr 最后一行摘要与 400 字符截断、stdout UTF-8 字节上限判定、stdout JSON 解析三态（ok / bad_json / not_list）；子进程启动、凭据注入与超时/退出码判定仍在调用方（ADR-041） |
| ott-script 下载流式字节累计纯核心 | `ott_sdk/script_download.py`（`integration/ott_script_client.py` 的 `ScriptCache._download_once` 累计循环为薄转发，超限异常为 ott_sdk 导入别名） | 逐块按 UTF-8 字节数累计、超限即抛 ScriptTooLargeError 拒绝整次下载（与 part14 截断语义相反）、恰等于上限放行；httpx 流式请求、缓存读写与日志口径仍在调用方（ADR-042） |
| 桥接响应归一化纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_BridgeClient._normalize_bridge_response` 为薄转发） | generic-http 单条 / entries 列表契约、非 dict 与空内容条目丢弃、content 先 strip 再按 UTF-8 字节截断、entry_id 缺省时 content hash 派生、字段缺省值与固定形状；网络请求与 authority 注入仍在调用方（ADR-043） |
| 联邦 endpoint 排序与 profile 声明纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_InstanceClient` 构造与 `_ordered_urls` 为薄转发，合并分支 profile 归一化同源） | priority 升序（缺省 1）、profile 声明首现胜出且非法归 None、健康度排序（失败次数优先、同次数按 priority、空 url 跳过、重复 url 保留）；失败计数累积/清零、网络请求与缓存读写仍在调用方（ADR-044） |
| 联邦条目装饰与终态过滤纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_decorate_entries` 与 `_finalize` 为薄转发） | 原地补 `_authority`（恒覆盖）/ `_source_type` / `authority`（仅未声明时补写）、屏蔽 content_hash 过滤 + `_authority:entry_id` 首次胜出去重（顺序不变）；client 类型查表、屏蔽集读取仍在调用方，`_repo_*` 归属注入见下行（ADR-048 / ADR-049） |
| 联邦订阅归属注入纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_decorate_with_repo_meta` 为薄转发） | 原地补 `_repo_*`（恒按缺省值覆盖）/ `_source_label`（meta → 条目 source_label → source_key → ""）/ `_source_type`（meta → 已有 → ""）/ `_refresh_policy`（仅非 None 时写入）/ `_rights_license` / `_rights_provenance` / `_rights_status`（仅 meta 含 rights 时写入，D6，ADR-423）；`_authority_meta` 读取仍在调用方（ADR-049） |
| manifest 源 authority 收集纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `list_repos` 收集循环与三处 rule authority 拼装为薄转发） | 按 sources 顺序收四类源 authority：instance 非空才收、rule 经 `rule_authority`（repo_id 为空回退 `rule:{rule_id}`）、script / bridge 指纹（空值回退 `"script"` / `"bridge"`）、未知类型跳过；单源推导收敛为 `_manifest_source_authority`（与 `taken_down_sources` 共用，ADR-424）；manifest 读取与客户端构造仍在调用方（ADR-050） |
| authority 元信息查询纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `authorities_of_repo` / `authority_repo_urls` / `repo_id_of_url` 为薄转发） | 按 repo_id 过滤 authority（顺序不变）、authority → 所属订阅 url 映射（缺省空串）、订阅 url → 首个匹配 repo_id 反查（无匹配空串）；客户端构建与 `_authority_meta` 缓存失效仍在调用方（ADR-051） |
| 屏蔽 content_hash 集纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_blocked_content_hashes` 为薄转发） | 配置值非 list 时为空集，只收非空字符串（重复去重）；`_finalize` / `get_entry` / `get_segment` 的屏蔽口径共用此函数，配置读取仍在调用方（ADR-052） |
| 预览 repository-ref 提取纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `preview_manifest` refs 推导为薄转发） | 只收 `repository-ref` dict 源；url 经 `str()` 转换、label 为空回退 url、tags 按原 `list(... or [])` 口径；manifest 读取仍在调用方（ADR-053） |
| 预览摘要组装纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `preview_manifest` 返回组装为薄转发） | error 恒为空串（失败路径仍在调用方）、type 缺省 `repository`、source_count 只计 dict 源、repositories 按传入原样贴回；URL 清洗与 manifest 拉取仍在调用方（ADR-054） |
| 订阅摘要组装纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `list_repos` 逐订阅组装为薄转发） | 禁用 / 不兼容 / 正常三分支（不兼容分支键集不含 maintainer / license / updated_at / unsupported_sources）、loaded 标志 manifest 是否非空、拉取失败 error 为“加载失败”、unsupported_sources 只收非 generic-http 的 ott-bridge 源；四分支恒含 `taken_down_sources`（正常分支按 `taken_down_sources(manifest)` 计已下架源 label + authority，供「我的订阅」展示，见 ADR-424）；订阅遍历、空 url 跳过与 manifest 拉取仍在调用方（ADR-055） |
| 本地分段切片纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_SourceClientBase.get_segment` 切片段为薄转发） | 按字符数切片（segment_size 小于 1 按 1 计）、空内容 / 空分段返回 None、分段哈希为分段内容 sha256、total_chars 为全文字符数；按 entry_id 取条目仍在调用方（ADR-056） |
| 动态源条目装饰纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_ScriptClient.list_entries` 与 `_BridgeClient.list_entries` 装饰循环为薄转发） | `authority` / `_authority` 恒覆盖、`source_label` 按 label → 条目已有值 → 缺省回退（脚本源“脚本源”/ 桥接源“桥接源”）；与仅未声明时补写的 `decorate_entries` 不得互替；下载 / 执行 / 网络仍在调用方（ADR-057） |
| 实例端点合并纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_build_instance_client` 同 authority 合并分支为薄转发） | 已有 url 跳过（其 priority 与 profile 声明不被覆盖）、新 url 追加并补 profile 声明（非法归 None）、合并后按 priority 升序（缺省 1）重排；incoming 内重复的新 url 两次追加、profile 以后一次为准；客户端构造与缓存读写仍在调用方（ADR-058） |
| 物化结果聚合纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `list_all_entries` 循环与 `refresh_source` 单源分支为薄转发） | None 计失败、空列表计成功、条目按结果顺序拼接；去重与屏蔽过滤仍由聚合后的 `_finalize` 统一做，聚合内不重复；逐源 materialize 调用与记账仍在调用方（ADR-059） |
| 详情屏蔽判定纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `get_entry` 与 `get_segment` 屏蔽分支为薄转发） | 详情非空且其 content_hash 在屏蔽集中 → 视为不存在；None 详情不计屏蔽（调用方先判 None）、缺失 content_hash 不命中；屏蔽集读取仍在调用方，列表终态过滤仍由 `finalize_entries` 做（ADR-060） |
| 按 entry_id 查找条目纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_SourceClientBase.get_entry` 为薄转发） | None 产出 → None、首个 `entry_id` 命中胜出、未命中 → None；只读查找不改动入参；`list_entries` 调用仍在调用方，切片仍由 `slice_local_segment` 做（ADR-061） |
| 实例缓存目录后缀纯核心 | `ott_sdk/federation.py`（`integration/ott_federation_provider.py` 的 `_instance_cache_dir` 为薄转发） | authority UTF-8 编码的 sha256 hexdigest 前 12 位；数值上与快照 `authority_dir_name` 相同但命名空间不同、不复用；目录拼接与 `registry_cache_dir()` 读取、目录创建仍在调用方（ADR-062） |
| DSL 值类型归一化与基础算术纯核心 | `ott_sdk/dsl_value.py`（`integration/ott_dsl.py` 的 `_t_*` / `_p_*` 类型段与 `_value_bytes` 为薄转发别名，`_p_bit_shift` 只剩位移上限薄壳） | 严格守卫（bool 不是 int）、宽松归一化（bytes replace 解码、str 走 `int(v)`）、条件/比较/取反、地板除法与取模、位移上限（调用方传 `max_shift_bits`）与值字节估算；时间/随机/正则子进程/AES 原语仍在调用方，对外错误仍是 `DslError`（求值器转换）（ADR-063） |
| DSL 编解码原语纯核心 | `ott_sdk/dsl_encode.py`（`integration/ott_dsl.py` 的 `_p_base64_*` / `_p_url_*` / `_p_hex_*` / `_p_utf8_*` / `_p_json_*` / `_p_concat` 为薄转发别名） | 严格守卫（base64/hex 编码只接受 bytes）、base64 默认口径（非法字符丢弃、填充错误报错）、URL 保留字符亦编码、JSON 中文不转义、UTF-8 严格解码；时间/随机/正则子进程/哈希/AES/XOR 原语仍在调用方，对外错误仍是 `DslError`（求值器转换）（ADR-064） |
| DSL 哈希与异或原语纯核心 | `ott_sdk/dsl_hash.py`（`integration/ott_dsl.py` 的 `_p_md5` / `_p_sha1` / `_p_sha256` / `_p_hmac_sha256` / `_p_xor` 为薄转发别名） | 严格 bytes 守卫、哈希输出小写 hexdigest、hmac 首参 key 次参 msg、xor 按 zip 截断；时间/随机/正则子进程/AES 原语仍在调用方，对外错误仍是 `DslError`（求值器转换）（ADR-065） |
| DSL 容器与 URL 拼装原语纯核心 | `ott_sdk/dsl_collection.py`（`integration/ott_dsl.py` 的 `_p_dict_get` / `_p_list_get` / `_p_list_len` / `_p_list_join` / `_p_url_join` / `_p_url_query` 为薄转发别名） | 严格守卫、缺省值直通、越界与负下标返回缺省值、拼接项严格 str、urljoin 原口径、查询多值取首个与空值返回空串；时间/随机/正则子进程原语仍在调用方，对外错误仍是 `DslError`（求值器转换）（ADR-066） |
| DSL AES-CBC 原语纯核心 | `ott_sdk/dsl_crypto.py`（`integration/ott_dsl.py` 的 `_p_aes_cbc_encrypt` / `_p_aes_cbc_decrypt` 为薄转发别名，`cryptography` 导入随抽取删除） | AES-128-CBC 零填充（恰为倍数追加一整块零字节）、key/iv 均须 16 字节、解密剥离全部尾部零字节；本模块明确允许 cryptography（标准库无 AES，Phase 3c 收敛口径），时间/随机/正则子进程原语仍在调用方，对外错误仍是 `DslError`（求值器转换）（ADR-067） |
| DSL 求值引擎纯核心 | `ott_sdk/dsl_engine.py`（`integration/ott_dsl.py` 的 `_Budget` / `_evaluate` / `_resolve_refs` / `run_steps` 为薄包装，`evaluate` 亦经引擎） | 深度/调用次数/步数/值大小/传输量上限、字面量不计调用、预算先于原语名校验、参数先于原语体求值、原语任何异常转统一错误、管道前置首参与 `{"ref": "body"}` 语义；原语表由调用方注入，上限取调用方常量（不得放松），时间/随机/正则子进程原语本身仍在调用方，对外错误仍是 `DslError`（引擎错误经包装层转换）（ADR-068） |
| DSL 效应原语纯判定核心 | `ott_sdk/dsl_effects.py`（`integration/ott_dsl.py` 的时间/随机/正则原语只剩效应注入：时钟取值、随机源、子进程通道，`PRIMITIVES` 装配与求值器包装仍在调用方） | 时钟转换（epoch 取整 / datetime ISO 文本）、随机严格守卫（bool 排除）与上下界判定（随机源注入）、正则守卫（长度上限与嵌套量词由调用方传入，拒绝时不调执行器）与失败折叠（extract 失败为空串、replace 失败为原文本）；本模块自身不读时钟、不调随机源、不启动子进程，对外错误仍是 `DslError`（求值器转换）（ADR-070） |
| 组装订阅客户端 | `ott_sdk/hub_client.py`（组装此前各批纯核心，不改 integration 调用方；mini-client 见 `docs/examples/ott-sdk-mini-client/`） | 订阅 Repo Manifest（file:// 直读、其余走可注入 fetch_json，失败返回 None）、原始 manifest 验签 + TOFU 信任判定、源枚举、ott-instance 的 Service / Static 双 profile 条目 / 详情 / 分段（分页中断不取半截列表、抓取异常按候选失败计）；动态源只枚举不执行，L3 脚本门仍在应用层（ADR-071） |
| 联邦注册表索引只读客户端 | `ott_sdk/registry.py`（`presentation/adapters/registry_adapter.py` 的发现页拉取与 Bridge 转发为薄壳） | 注册表索引只读解析/校验/验签/列出（D1-part2，ADR-415）：形状口径与 hub 仓 registry_check.py 一致、签名状态 signed-valid / signed-invalid / unsigned、active 在前 / unmaintained 在后 / suspended 默认不列出、trust.required=true 且签名无效时整份拒绝（required 只认明确形态、status 容器不崩 fetch、身份/URL ≤4096、展示文本只认 str，ADR-705）；不订阅、不写盘、不改信任状态；背书验签（D3-part1，ADR-418）：`RegistryHub.endorsements` 为验签通过的背书数（`ott_sdk/endorsements.py`：背书人须为已列 hub、不许自背书、去重、目标指纹须与登记一致、签名须验过背书消息），伪造/未知背书人/自背书/重复/指纹过期只记 `endorsements_invalid`，不拒绝整份索引；背书展示（D3-part2，ADR-419）：`RegistryHub.endorsed_by` 透传已验背书人 repo_id（已排序），发现页每行展示“由 X、Y 推荐”，无效推荐只显示“N 条推荐未通过验证，已忽略”计数、不列名单；D3 至此收口；D4-part1 L1 文本投稿已落地（hub 仓 ADR-004：texts/ 投稿 + texts_check 门禁 + 静态 profile 生成 + texts-library instance 接入；客户端见 ADR-420，零生产代码改动，消费证明见 tests/test_ott_sdk_texts_library.py）；D4-part2 收口已落地（见 ADR-421：normalize_summary 透传 author / license / source，快照指纹感知权利变化，列表行展示“作者 · 许可”，第三篇试点《春晓》双侧复核通过；D4 已收口）；认领（ADR-465）：注册表顶层可选 `claims`（`{repo_id, source_id, claimed_by, since}`，严格解析、非法拒整份索引），manifest 源可选 `source_id`（四类源，rule 源可回退 `rule_id`），适配器按 `(repo_id, source_id)` 标注、索引加载后重发已缓存条目，`unmaintained` 的源命中认领时组头翻为「已认领」、详情出认领文案，只改展示不翻状态 |
| 订阅 tag 钉扎纯核心 | `ott_sdk/pinning.py`（`config/runtime_config.py` 的 `SourceRepoEntry.pinned_ref` 校验与 `integration/ott_repo_manifest.py` 的钉扎拉取/缓存键为薄壳） | 钉扎 ref 单段校验（tag / 分支 / commit SHA，禁 `/` 与 git 非法字符）、raw.githubusercontent.com URL 的 ref 段替换、不可钉扎地址原样返回；钉扎只换拉取地址，验签与 TOFU 仍在拉到的 manifest 上走原口径（D2-part1，ADR-416） |
| 缓存过期判定纯核心 | `ott_sdk/cache_expiry.py`（`integration/ott_cached_fetcher.py` 的 `is_cache_expired`、`integration/ott_repo_manifest.py` 的 `_is_expired` / `_manifest_expired`、`integration/ott_script_client.py` 的 `_is_expired` 为薄壳） | TTL 纯比较（mtime / now / ttl），脚本缓存保留 `>=` 口径（ttl<=0 无条件过期/总是刷新，mtime 略在未来 age 为负也不例外，ADR-909）与其余 `>` 口径以 `inclusive` 显式区分、ttl>0 时时钟回拨不过期；manifest `expires_at` 缺失/解析失败视为无过期、无时区按 UTC 解释、恰到期不算过期；文件缺失 / stat 失败的磁盘兜底仍在调用方（ADR-069） |
| `OttFederationProvider` | `integration/ott_federation_provider.py`（服务层只依赖 `ports/federation_provider.py` 协议，ADR-486；适配器层只依赖 `ports/registry_federation_provider.py` 协议，ADR-487） | 多 repo 联邦聚合（ott-instance + ott-rule）、authority 命名空间隔离、priority + 健康度 failover |
| `_RuleClient` | `integration/ott_federation_provider.py` | ott-rule 客户端封装，调用 L1 解释器执行声明式规则 |
| `OttRuleInterpreter` | `integration/ott_rule_interpreter.py`（纯核心见 `ott_sdk/rule.py`、`ott_sdk/pipeline.py`、`ott_sdk/execution.py`、`ott_sdk/url.py`、`ott_sdk/extract.py` 与 `ott_sdk/normalize.py`） | L1 声明式规则解释器（JSON path / 正则 / CSS 选择器 + transform 管道） |
| `scripts/debug_rule.py` | `scripts/` | L1 规则手动调试入口（`--rule-file` / `--rule-json` 加载 rule，实例化 `OttRuleInterpreter` 执行 `list_entries`，打印每条 entry 的 entry_id / title / char_count / authority / content 前 80 字；无条目打印四条可能原因并退出 1（ADR-730：未抓到不许绿灯；两来源互斥、上限须正整数、坏 JSON 干净拒绝））；目标测试 `tests/test_debug_rule.py`（ADR-524，26 则：加载文件侧×8、加载 CLI 侧×7、main()×9、子进程冒烟×2）；非 dict 规则由 `load_rule` 顶层守卫以退出 1 干净拒绝（ADR-524 修掉 `AttributeError` / `TypeError`） |
| `_ScriptClient` | `integration/ott_federation_provider.py` | ott-script 客户端封装（下载 + AST 检查 + 沙箱执行） |
| `ScriptSandbox` | `integration/ott_script_client.py` | ott-script 沙箱调度（写临时文件 + 启动子进程 + 解析结果）；凭据存储只由构造注入 `ports/token_store.py` 的 `TokenStore` 协议，缺省装配只在 `container.py` 组合根，未注入时声明凭据即整体失败（ADR-490） |
| `ScriptCache` | `integration/ott_script_client.py` | 脚本下载缓存（TTL + AST 校验 + 原子写 + 离线回退） |
| `ott_script_runner.py` | `integration/ott_script_runner.py` | 子进程沙箱入口（资源限制 + 受限 builtins + 白名单模块 + stdout JSON） |
| `validate_script_source()` | `ott_sdk/script_safety.py`（`integration/ott_script_safety.py` 为薄转发） | 脚本 AST 安全检查（黑名单 import/call + 动态导入检测） |
| `SmartRouteSelector` | `integration/smart_router.py` | 网络选路：按实时延迟/连通性在原始地址、jsDelivr、`ott.route_mirrors` 前缀镜像、调用方显式 mirrors、IPFS 网关（ADR-463：调用方传 `ipfs_cid` 时由主 URL 派生，追加在派生末尾）间选路（短超时并发探测 + TTL 缓存 + 失败冷却 + 真实请求回写；供 OTT 与 OTA 复用） |
| `EntrySnapshotStore` | `integration/entry_snapshot_store.py`（写路径纯核心见 `ott_sdk/snapshot_store.py`；服务层只依赖 `ports/entry_snapshot_store.py` 协议，ADR-485） | 条目内容快照落盘（`captured_at`=内容变化时间 + `last_checked_at`=检查时间，原子写；落盘失败回 False，物化整源记 failed 不 prune，ADR-685） |
| `SourceStatusStore` | `integration/source_status_store.py`（服务层只依赖 `ports/source_status_store.py` 协议，ADR-485） | per-authority 源健康状态持久化（last check/success/error + 连续失败计数；写失败暂存待重试、删除失败墓碑防复活，ADR-685；读回清洗单点 sanitize_source_status + list_all 内容 authority 与文件名哈希一致才入映射防串源，ADR-701） |
| `SnapshotCatalogService` | `application/services/snapshot_catalog_service.py`（读取模型纯核心见 `ott_sdk/snapshot.py`，物化判定纯核心见 `ott_sdk/snapshot_materialize.py`，调度纯核心见 `ott_sdk/snapshot_schedule.py`，刷新策略纯核心见 `ott_sdk/refresh_policy.py`；存储与联邦只依赖 Port 协议，ADR-485/486） | 物化 → 快照/prune → 刷新策略/源状态 → 列表装饰 |
| `RegistryAdapter` | `presentation/adapters/registry_adapter.py` | 订阅管理 + 条目聚合 + 源级刷新/健康状态的 Qt 适配层（Worker 异步）；联邦依赖只走 `ports/registry_federation_provider.py` 协议（ADR-487），manifest 缓存与注册表抓取依赖只走 `ports/repo_manifest_cache.py` / `ports/registry_fetcher.py` 协议（ADR-488）；订阅时从注册表索引缓存查 hub 的 `ipfs_cid` 随订阅带进配置，索引刷新后同步已订阅 hub 的更新 CID（ADR-464），并重发已缓存条目带上认领标注（ADR-465） |
| `LlmTextProvider` | `integration/llm_text_provider.py`（用例与适配器只依赖 `ports/llm_text_provider.py` 协议，ADR-489） | LLM 流式文本生成（OpenAI Chat Completions / Responses / Anthropic 三格式；无 API Key 时 raise `AiServiceError`；ADR-702：三格式帧提取单点逐层形状判定、正文只认 str、总量预算 max_chars×4+1024 截断停读） |
| `AiTextAdapter` | `presentation/adapters/ai_text_adapter.py` | AI 智能推荐 Qt 适配层（Worker 流式）；LLM 依赖只走 `ports/llm_text_provider.py` 协议、token 存储只走 `ports/token_store.py` 协议（ADR-489）；用例为 `GenerateAiTextUseCase`（薄弱字 → 流式文本，超长在句末标点处截断到 `max_chars`） |
| `RepoEntriesPanel` | `components/RepoEntriesPanel.qml` | 载文中心「开源文库」标签的联邦条目列表面板（源组卡片 + 选中即载入；悬停解释与行 Accessible.description 同源 helper，ADR-807） |
| `RepoConfigDialog` | `components/RepoConfigDialog.qml` | 订阅源管理弹窗（启用/信任/删除 + 元数据/不兼容原因 + 版本钉扎：钉扎输入/更新到新 tag/清除钉扎，见 ADR-417） |
| `SubscriptionsDialog` | `components/SubscriptionsDialog.qml` | 「我的订阅」订阅级列表（含无条目组的订阅；每行钉扎徽章展示 pinned_ref，见 ADR-417；有源被下架时亮「已下架」红徽章 + 状态行报已下架数，见 ADR-424） |
| `SourceInfoDialog` | `components/SourceInfoDialog.qml` | 源详情弹窗（tier/健康/刷新频率覆盖；信息区可滚 + 操作行钉底，见 ADR-443） |

### 订阅数据流

```
config.json.source_repos[]
  │
  ├─ RepoManifestCache.get_manifest(repo)
  │     ├─ cache hit fresh → 返回
  │     ├─ cache hit stale → 返回缓存 + 后台刷新
  │     └─ miss → HTTP GET url → validate → 原子写
  │
  └─ OttFederationProvider.list_all_entries()
        └─ 遍历 enabled repos → manifest.sources[type=ott-instance]
              └─ 每 authority 建 _InstanceClient（OttClient × endpoints）
                    └─ priority 排序 + 健康度指数退避 failover
                          └─ 合并条目（authority 命名空间去重）
```

### 四级信任模型（客户端强制）

| 级 | 形态 | 执行面 | 分发方式 |
|:---|:---|:---|:---|
| L0 | OTT 数据实例 | 零执行 | 订阅即用 |
| L1 | 声明式规则源（ott-rule） | 受限解释器 | 已落地 |
| L2 | 桥接源（ott-bridge，即时 API） | 协议化 adapter，凭据本地 | 未落地（控制面解析；provider 未实现，订阅面板显示"暂不支持"） |
| L3 | 抓取脚本（ott-script） | 子进程沙箱（AST 白名单 + 资源限制 + 进程隔离） | 已落地，可经 Repo 分发 |

不变式：客户端从网络订阅的 L0/L1/L2 内容无任意代码执行面；L3 脚本在子进程沙箱内执行，逃逸不突破进程边界。

### 目录结构（新增文件）

```
src/backend/config/runtime_config.py        # + SourceRepoEntry, SourceReposConfig, _parse_source_repos, 迁移逻辑
src/backend/integration/
  ├─ ott_repo_manifest.py                   # RepoManifestCache + validate_repo_manifest
  ├─ ott_federation_provider.py             # OttFederationProvider + _InstanceClient + _RuleClient + _ScriptClient + _BridgeClient（桥接响应归一化、_InstanceClient endpoint 排序/profile 声明与条目装饰/终态过滤/订阅归属注入薄转发，实现见 ott_sdk/federation.py）
  ├─ ott_rule_interpreter.py                # OttRuleInterpreter（L1 声明式规则解释器）
  ├─ ott_script_client.py                   # ScriptSandbox + ScriptCache（L3 脚本源调度；下载校验、下载流式字节累计、执行结果整形、执行前 API level 门控与子进程输出整形薄转发，实现见 ott_sdk/script_download.py、ott_sdk/script_entries.py、ott_sdk/script_gate.py 与 ott_sdk/script_output.py）
  ├─ ott_script_safety.py                   # validate_script_source 薄转发（实现见 ott_sdk/script_safety.py）
  ├─ ott_script_runner.py                   # 子进程沙箱入口（资源限制 + 执行 + stdout JSON）
  └─ smart_router.py                        # SmartRouteSelector（按实时延迟/连通性在 CDN/镜像/代理前缀间选路）
src/backend/presentation/adapters/
  └─ registry_adapter.py                    # RegistryAdapter（Qt 适配层）
src/backend/config/container.py             # + manifest_cache, federation, registry_adapter
src/qml/components/RepoEntriesPanel.qml      # 开源文库条目列表面板（组头卡片 + 手风琴 + 源级刷新）
src/qml/components/RepoConfigDialog.qml      # 订阅源管理弹窗（启用/信任/删除，取代独立管理页）
src/qml/components/SubscriptionsDialog.qml   # 「我的订阅」订阅级列表
src/qml/components/SourceInfoDialog.qml      # 源详情弹窗（tier/健康状态/刷新频率覆盖；信息区可滚 + 操作行钉底，见 ADR-443）
src/qml/components/InstantSourcePanel.qml    # 即时源面板骨架（晴发文/AI 共用）
src/qml/components/WenlaiSourcePanel.qml     # 晴发文即时源面板（薄壳，继承 InstantSourcePanel）
src/qml/components/AiSourcePanel.qml         # AI 推荐即时源面板（薄壳，继承 InstantSourcePanel）
src/qml/components/EmptyState.qml            # 空态占位组件
src/qml/components/SettingSectionHeader.qml  # 设置页区块标题组件
src/qml/helpers/TextSourceBehaviors.js      # + repos 来源分派
src/qml/helpers/SourceBadges.js             # trust/tier 徽章文案与配色单一事实源
src/qml/helpers/CodePointText.js            # QML 用户文本码点口径单点（取字/截断/计数/公共前缀，星平面字不拆代理对，见 ADR-690）
src/qml/helpers/SearchText.js               # QML 搜索折叠单点（NFKC + casefold + 多词 AND，与后端 text_normalize.fold_for_search 同口径，全角/NFD 查询可命中，见 ADR-691）
src/qml/helpers/NaturalSort.js              # QML 自然序单点（折叠后按数字数值排、原文码点序收尾，与后端 text_normalize.natural_sort_key 同口径，见 ADR-692）
src/qml/helpers/SliceCriteria.js            # QML 达标参数取值单点（pickDefined 只对缺键回退，合法 0 阈值不被 || 默认值吞掉，见 ADR-696）
src/qml/helpers/FocusScroll.js              # QML 滚动容器键盘几何单点（纵横钳制/焦点最小滚动/按键滚动落点/行式翻页页步与落点/列表与表单滚动面翻页首末键接线/后代判定，毒化值不产 NaN，见 ADR-791/826/828/829/830）
src/qml/settings/                           # SettingsPage 拆分区块（WenlaiSection/AiSection/KeyboardDevicesSection/FontManagerDialog/UpdateSection/AppearanceSection/NetworkSection/ZitiSection/CharStatsSyncSection，各自包含模型/对话框/Connections；八区块全部组件化后页面只做编排）
src/qml/settings/UpdateSection.qml          # 设置页关于与更新区块（Phase 4-part31：当前版本卡片 + 更新状态卡片 + 三路更新信号处理 + 七项更新状态，根为 ColumnLayout，标题行在组件内，桥接经上下文 appBridge 直引；忽略按钮 ToolTip 显式绑按钮自身 hovered——原页面 ambient hovered 解析到 FluentPage，组件根 ColumnLayout 无此属性，见 ADR-102）
src/qml/settings/AppearanceSection.qml      # 设置页外观区块（Phase 4-part32：主题模式卡片 + 阅读字体卡片 + 字体模型/选中索引/三路字体信号处理 + 字体管理对话框接线，根为 ColumnLayout，标题行在组件内，桥接经上下文 appBridge 直引；字体加载由组件 Component.onCompleted 触发，见 ADR-103）
src/qml/settings/NetworkSection.qml            # 设置页网络区块（Phase 4-part33：打字历史卡片 + 开源文库卡片（远程脚本开关与免责说明），无信号处理/对话框/模型，根为 ColumnLayout，标题行在组件内，桥接经上下文 appBridge 直引，见 ADR-104）
src/qml/settings/ZitiSection.qml               # 设置页字提示区块（Phase 4-part34：字提示方案卡片 + 方案模型/同步锁/同步函数 + 两路字提示信号处理，根为 ColumnLayout，标题行在组件内，桥接经上下文 appBridge 直引；启用开关 objectName 保留供 ui_probe 场景按名查找，字提示加载由组件 Component.onCompleted 触发，见 ADR-105；至此设置页七区块全部组件化）
src/qml/settings/CharStatsSyncSection.qml      # 设置页字符统计同步区块（Phase 7-part1：导出卡（全量 / 增量）+ 导入卡（预览 / 合并）+ 状态行，文件选择由 Bridge 系统对话框完成，组件只做按钮、状态文案与三路信号接线；Phase 7-part3：恢复卡（预览恢复）+ 确认对话框（删除清单 + 恢复前备份路径），见 ADR-137，ADR-135 的“恢复仍只走 CLI”自此废止；Phase 8-part2：学习分析报告卡（查看按钮）+ 卡外展示区（总量行 + 三榜 + 分桶 + 状态行，SettingCard 内容槽为横向右区故展示区放卡外），见 ADR-140；Phase 8-part3：报告卡内参数行（榜单字数 / 最低次数 SpinBox，按钮按面板参数调双参槽，空榜文案跟随本次 min_count），见 ADR-150；Phase 8-part4：报告卡内导出按钮（按面板参数调 Bridge 系统保存对话框槽，导出成功与失败只改状态行、不碰展示区，导出失败走专用 exportFailed 信号），见 ADR-151；Phase 9-part4：趋势卡与榜单卡内各加导出按钮（按面板参数调 Bridge 系统保存对话框槽，缺省 char-stats-daily-trend.json / char-stats-daily-ranking.json，导出成功与失败只改状态行、不碰展示区，导出失败走专用 exportFailed 信号），见 ADR-156；至此设置页八区块全部组件化）；Phase 10-part1：趋势展示区新增 DailyTrendChart 折线图组件（见 ADR-158）；Phase 10-part2：趋势展示区再加错误率 / 平均耗时两张质量分图（见 ADR-159）；Phase 10-part3：榜单展示区新增三张榜单柱状图（见 ADR-160）；Phase 10-part4：收口门禁（见 ADR-161）；Phase 11-part2：按日明细传输卡（导出 / 预览导入 + 确认对话框，见 ADR-163）；Phase 11-part3：收口门禁（见 ADR-164）；Phase 12-part2：按日明细传输卡内新增守卫导出按钮与放行按钮（blocked 时状态行展示重叠区间，放行按钮用同一路径直接放行，见 ADR-166）；Phase 12-part3：收口门禁（见 ADR-167）；Phase 13-part1：按日明细传输卡后新增导出区间账本卡（查看按钮 + 账本行文本展示 + 状态行，指纹只展示前 12 位，见 ADR-168）；Phase 13-part2：收口门禁（见 ADR-169）；Phase 14-part1：榜单卡内新增日期框与指定日查看 / 导出按钮（日期框留空即今天，非法日期走既有 Failed 处理器，今日按钮原样保留，见 ADR-170）；Phase 14-part2：趋势卡内新增截止日期框与截止日查看 / 导出按钮（Adapter / Bridge 接受可选截止日 end_day，空串即今天，区间为 [end_day - (days - 1), end_day]，复用同一信号、处理器与三张趋势图，今日窗口按钮原样保留，见 ADR-171）；Phase 14-part3：收口门禁（见 ADR-172）；Phase 15-part1：账本卡内新增完整指纹开关（缺省截断前 12 位）与账本导出按钮（Adapter 新增 exportDailyExportLedger 与 exported / exportFailed 专用信号，文件含完整指纹、与 CLI daily-export-ledger 同口径，导出只读不记账，失败不清空已展示列表，见 ADR-173）；Phase 16-part1：账本卡后新增导入回执卡（查看按钮 + 回执行文本展示 + 状态行，指纹只展示前 12 位，见 ADR-175）；Phase 16-part2：收口门禁（见 ADR-176）；Phase 17-part1：回执卡内新增完整指纹开关（缺省截断前 12 位）与回执导出按钮（Adapter 新增 exportDailyImportReceipts 与 exported / exportFailed 专用信号，文件含完整指纹、与查看同口径，导出只读不记账，失败不清空已展示列表，见 ADR-177）；Phase 17-part2：收口门禁（见 ADR-178）；Phase 18：按日链路总收口门禁（见 ADR-179）；Phase 19-part1：CLI 按日审计视图补齐（新增 daily-import-receipts、daily-export-ledger 加 --out，见 ADR-180）；Phase 19-part2：收口门禁（见 ADR-181）；Phase 20-part1：CLI 导入/恢复前备份与按日区间恢复闭环（restore / daily-import 加 --backup-to、新增 daily-restore 与仓库 replace_daily_range，见 ADR-182）；Phase 20-part2：收口门禁（见 ADR-183）；Phase 21-part1：按日明细恢复设置页入口（见 ADR-184）；Phase 21-part2：收口门禁（见 ADR-185）；ADR-452 I15 起 15 张卡各加进行中标志（按钮禁用 + 行内 20px 固定占位转圈，调用经 Qt.callLater 递延一帧、调用返回即清标志，不走信号清）；ADR-458 I15b 起 25 个参数输入（SpinBox / TextField）绑同一标志禁用 + objectName（与 id 同名）供探针定位
src/qml/profile/                            # ProfilePage 拆分区块（ProfileLocalStatsHeader/ProfileStatsCards/ProfileTrendChart/ProfileRecentResults，四区块全部组件化后页面只做编排，见 ADR-106/107）
src/qml/profile/ProfileTrendChart.qml       # 个人中心打字趋势区块（Phase 4-part35：范围 Segmented 默认按天 + 趋势派生属性 + formatAxisLabel 按 period 分支 + ChartView/BarSeries + 无数据占位，根为 Frame，桥接经上下文 appBridge 直引；间距常量 __sm=8/__md=16 组件内自给，页面只做实例化；页面不再直接导入 QtCharts，见 ADR-106；Phase 52-part1：网关趋势四粒度逐周期 timeSeconds + 指标切换 Segmented（字数 / 耗时，缺省字数），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-251；Phase 53-part1：网关趋势四粒度逐周期 errorChars + 指标切换补第三项错误字（缺省字数，错误字系列用警示色 systemCriticalColor），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-253；Phase 54-part1：网关趋势四粒度逐周期 correctChars（字数减错误字数、下限钳制为 0）+ 指标切换补第四项正确字（缺省字数，正确字系列用成功色 systemSuccessColor），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-255；Phase 55-part1：网关趋势四粒度逐周期 accuracy（正确字数 / 字数 × 100、取整 1 位小数，无字周期 0.0）+ 指标切换补第五项正确率（缺省字数，正确率轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-257；Phase 56-part1：网关趋势四粒度逐周期 speed（周期内各场 speed 原值的均值，取整 1 位小数，无有效速度的周期 0.0，不由字数或总耗时反推，与 get_summary() 的 average_speed 同口径）+ 指标切换补第六项速度（缺省字数，速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-259；Phase 61-part1：网关趋势四粒度逐周期 sessions（落入该周期的记录条数，int，无记录的周期为 0，不由字数或总耗时反推，与 get_summary() 的 total_sessions 同口径）+ 指标切换补第七项场次（缺省字数，场次轴上限 max(5, ceil(max × 1.15))、刻度取整、柱色主色），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-269；Phase 61 已收口完成，见 ADR-270；Phase 62-part1：网关趋势四粒度逐周期 maxSpeed（周期内各场 speed 原值的最大值，取整 1 位小数，无有效速度的周期 0.0，不由字数或总耗时反推，与 get_summary() 的 max_speed 同口径，不是记录 peakSpeed 场内峰值的最大值）+ 指标切换补第八项最高速度（缺省字数，最高速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-271；Phase 62 已收口完成，见 ADR-272；Phase 63-part1：网关趋势四粒度逐周期 keyAccuracy（周期内各场 keyAccuracy 原值的均值，取整 1 位小数，无有效键准的周期 0.0，不由字数或正确率反推，与 get_summary() 的 average_key_accuracy 同口径，不是字符正确率 accuracy）+ 指标切换补第九项键准（缺省字数，键准轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-273；Phase 64-part1：网关趋势四粒度逐周期 peakSpeed（周期内各场 peakSpeed 原值的最大值，取整 1 位小数，无有效峰值的周期 0.0，不由字数或总耗时反推，不是最高速度 maxSpeed）+ 指标切换补第十项峰值速度（缺省字数，峰值速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-275；Phase 64 已收口完成，见 ADR-276；Phase 69-part1：网关趋势四粒度逐周期 avgPeakSpeed（周期内各场 peakSpeed 原值的均值，取整 1 位小数，无有效峰值的周期 0.0，不由字数或总耗时反推，不是场内峰值速度 peakSpeed）+ 指标切换补第十一项平均峰值速度（缺省字数，平均峰值速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，见 ADR-285；Phase 69 已收口完成，见 ADR-286；ADR-467：指标条键盘跟随滚动（49 项指标条包横向 Flickable 后，选中项变化与 Tab 进入时 ensureMetricVisible(index) 把当前项滚回视口内，左出界贴左沿、右出界贴右沿，两端钳制；方向键导航走 TabBar 内部 ListView，焦点须落在 TabButton 上）；ADR-468：指标条按统计口径分组（总量 10 / 速率 3 / 平均 16 / 峰值 17 / 平均峰值 3，分组切换 Segmented + 每组一条，组内顺序与旧扁平条一致；扁平下标仍为图表唯一键，由非可视 Item trendMetricSelector 持有，metricIndex 绑定行保持原样；切组记住各组上次位置；ensureMetricVisible 改按组内位置取当前组条的项；ADR-469：分组切换移出标题行单独成行（指标条视口 276→575px，1024px 下一次约见 7 项），分组按钮挂 KeyNavigation.tab 直跳当前组条的 currentItem（目标写 TabBar 本体时焦点落根上、方向键不走））；ADR-472：分组行纵向成本实测 40px（分组行 32 + 间距 8，卡片总高 292 = 16×2 padding + 标题行 32 + 间距 8 + 分组行 32 + 间距 8 + 图表 180）后决议保留（缩图表是拿内容换 chrome、改下拉违背 R1），图表 180 与间距 __sm 由 tests/test_adr472_closeout.py 锁死
src/qml/profile/ProfileLocalStatsHeader.qml # 个人中心本地统计信息区块（Phase 4-part36：Logo + “本地打字统计”标题行 + “%1 场”计数，根为 Frame radius 12，桥接经上下文 appBridge 直引；间距常量 __xs=4/__md=16 组件内自给，见 ADR-107）
src/qml/profile/ProfileStatsCards.qml       # 个人中心统计卡片区块（Phase 4-part36：今日字数/总字数/平均速度/最高速度/平均键准/总场次六卡片，根为 GridLayout，列数判定由页面根宽改为组件自身宽，断点 760 不变，桥接经上下文 appBridge 直引；间距常量 __xs=4/__sm=8/__md=16 组件内自给，见 ADR-107；Phase 50-part1：新增第七张卡片总耗时（分档秒/分钟/小时，见 ADR-247）；Phase 57-part1：新增第八张卡片总错误字数（摘要 total_error_chars 原值相加，整数字数，见 ADR-261）；Phase 59-part1：新增第九张卡片总正确字数（摘要 total_correct_chars 单场字数减错误字数下限钳制为 0 后相加，整数字数，见 ADR-265；Phase 59 已收口完成，见 ADR-266）；Phase 66-part1：新增第十张卡片最高峰值速度（摘要 max_peak_speed 各场 peakSpeed 原值的最大值，取整 1 位小数，不是最高速度 maxSpeed，见 ADR-279；Phase 66 已收口完成，见 ADR-280））；Phase 67-part1：新增第十一张卡片平均正确率（摘要 average_accuracy 各场正确率原值的均值，取整 2 位小数，不是平均键准，见 ADR-281；Phase 67 已收口完成，见 ADR-282）；Phase 70-part1：新增第十二张卡片平均峰值速度（摘要 average_peak_speed 各场 peakSpeed 原值的均值，取整 1 位小数，不是最高峰值速度 max_peak_speed，见 ADR-287；Phase 70 已收口完成，见 ADR-288）
src/qml/profile/ProfileRecentResults.qml    # 个人中心最近成绩区块（Phase 4-part36：表头行 + historyList 斑马纹/键准着色/右键复制 + 无记录 EmptyState，根为 Frame radius 8，桥接经上下文 appBridge 直引；间距常量 __xs=4/__sm=8/__md=16 组件内自给，见 ADR-107；Phase 58-part1：新增第七列错字（单场 wrongNum 原值，整数字数，见 ADR-263；Phase 58 已收口完成，见 ADR-264）；Phase 60-part1：新增第八列正确字（单场正确字数由行内 charNum − wrongNum 派生、下限钳制为 0，整数字数，见 ADR-267；Phase 60 已收口完成，见 ADR-268）；Phase 65-part1：新增第九列峰值速度（单场 peakSpeed 原值，数值 1 位小数，与速度列同款无单位裸数显示、柱色主色，见 ADR-277；Phase 65 已收口完成，见 ADR-278）；Phase 68-part1：新增第十列正确率（单场正确率由行内 charNum − wrongNum 派生、下限钳制为 0，数值 1 位小数、单位“%”，与键准列同款百分数量纲、阈值着色，见 ADR-283；Phase 68 已收口完成，见 ADR-284）；Phase 106-part1：新增第十一列击键总数（单场 keyStrokeCount 原值，整数计数、单位“次”，见 ADR-359）；Phase 107-part1：新增第十二列回改（单场 correctionCount 原值，整数计数、单位“次”，见 ADR-361）；Phase 108-part1：新增第十三列退格（单场 backspaceCount 原值，整数计数、单位“键”，见 ADR-363）；Phase 109-part1：新增第十四列打词率（单场 wordTypingRate 原值，数值 1 位小数、单位“%”，见 ADR-365）；Phase 110-part1：新增第十五列标顶（单场 biaoDingCount 原值，整数计数、单位“次”，见 ADR-367）；Phase 111-part1：新增第十六列峰值击键（单场 peakKeyStroke 原值，数值 1 位小数、与峰值速度列同款无单位裸数显示，见 ADR-369）；Phase 112-part1：新增第十七列最短码长（单场 peakCodeLength 原值，数值 2 位小数、与峰值速度列同款无单位裸数显示，见 ADR-371）；Phase 113-part1：新增第十八列平均码长（单场 codeLength 原值，数值 2 位小数、与峰值速度列同款无单位裸数显示，见 ADR-373）；Phase 114-part1：新增第十九列击键（单场 keyStroke 原值，数值 1 位小数、与峰值速度列同款无单位裸数显示，见 ADR-375）；Phase 115-part1：新增第二十列有效速度（单场 effectiveSpeed 原值，数值 1 位小数、与速度列同款无单位裸数显示，见 ADR-377）；Phase 116-part1：新增第二十一列字准（单场 accuracy 原值，数值 1 位小数、单位“%”，见 ADR-379）；Phase 117-part1：新增第二十二列有效字数（单场 penalizedCharCount 原值，整数计数、单位“字”，见 ADR-381）；Phase 118-part1：新增第二十三列回改率（单场 correctionRate 原值，数值 1 位小数、单位“%”，见 ADR-383）；Phase 119-part1：新增第二十四列退格率（单场 backspaceRate 原值，数值 1 位小数、单位“%”，见 ADR-385）；Phase 120-part1：新增第二十五列标顶率（单场 biaoDingRate 原值，数值 1 位小数、单位“%”，见 ADR-387）；Phase 121-part1：新增第二十六列最慢字耗时（单场 slowestCharTime 原值，数值 1 位小数、单位“秒”，见 ADR-389）；Phase 122-part1：新增第二十七列慢字个数（单场 slowCharCount 原值，整数计数、单位“个”，见 ADR-391）；Phase 123-part1：新增第二十八列慢字总耗时（单场 slowCharTotalTime 原值，数值 1 位小数、单位“秒”，见 ADR-393）；Phase 124-part1：新增第二十九列首字耗时（单场 firstCharTime 原值，数值 1 位小数、单位“秒”，见 ADR-395）；Phase 125-part1：新增第三十列最快字耗时（单场 fastestCharTime 原值，数值 2 位小数、单位“秒”，见 ADR-397）；Phase 126-part1：新增第三十一列最长连对（单场 longestCorrectStreak 原值，整数计数、单位“字”，见 ADR-399）；Phase 128-part1：新增第三十二列最长连错（单场 longestWrongStreak 原值，整数计数、单位“字”，见 ADR-403）；Phase 129-part1：新增第三十三列平均连对（单场 avgCorrectStreak 原值，数值 1 位小数、单位“字”，见 ADR-405）；Phase 130-part1：新增第三十四列平均连错（单场 avgWrongStreak 原值，数值 1 位小数、单位“字”，见 ADR-407）；至此个人中心页四区块全部组件化，页面 45 行只做编排；ADR-790：historyList 键盘可达收口——进 Tab 链、上下键移焦点行、Enter/Space/Ctrl+C 与右键共用 _copyRowData 复制当前行、焦点环只在获焦时描、点行同步焦点行，全仓 ListView 无一键盘不可达）
src/qml/weakchars/                        # WeakCharsPage 拆分区块（WeakCharsSortBar/WeakCharsWeightPanel/WeakCharsCharCard/WeakCharsReloader/WeakPracticeGenerator/WeakPracticeBreakdown，六组全部组件化后页面只持有排序状态、薄弱字模型与桥接接线，见 ADR-108 / ADR-117 / ADR-121 / ADR-129）
src/qml/weakchars/WeakCharsSortBar.qml      # 薄弱字排序条（Phase 4-part37：排序下拉 + 右侧填充，排序值由页面传入、索引由 sortBy 派生，切换只发 sortChanged 信号，页面负责改值与重载，见 ADR-108）
src/qml/weakchars/WeakCharsWeightPanel.qml  # 薄弱字加权权重面板（Phase 4-part37：错误率/出现频率/错误次数三组权重下拉，模型 0~1 步进 0.1、初始索引 6/2/2，权重对象由页面传入共享，变化只发 weightChanged 信号，见 ADR-108）
src/qml/weakchars/WeakCharsCharCard.qml     # 薄弱字单字卡片（Phase 4-part37：原 Repeater 委托 Frame 整体迁入，六个模型角色改为同名属性由页面委托供给，错误率阈值 >20 严重/>10 注意、高 72 不变，见 ADR-108；ADR-805 起错次徽章读屏名「X 错 N 次」，InfoBadge 本体 StaticText 单节点）
src/qml/weakchars/WeakCharsReloader.qml    # 薄弱字重载子系统（Phase 4-part46：原 reloadWeakChars() 整体迁入 reload()，根为 Item 处理器，桥接空守卫、取前 10 条、weighted 时传权重对象否则传空对象、参数顺序逐字保留，权重对象与权重面板共享同一 var 对象不复制，见 ADR-117；至此薄弱字页四组全部组件化，页面 88 行只留状态、重载实例与接线，根级具名函数清零）
src/qml/weakchars/WeakPracticeGenerator.qml # 薄弱字练习材料生成器（Phase 5-part2：生成按钮 + 材料预览 + 开始练习整体落此组件，generate() 取前 10 字、每字 5 遍、每行 20 字，参数规则与 Reloader 一致；receiveMaterial() 落地后端结果，空材料清旧预览；startPractice() 先跳跟打页再调既有 loadFullText 全文载入，不新增后端槽，见 ADR-121；页面 100 行恰在预算内，根级具名函数仍清零；Phase 5-part3：三组 SpinBox 参数面板，字数 / 遍数 / 行长属性默认值 10 / 5 / 20、范围 1–50 / 1–20 / 5–100，generate() 现取属性传参，参数会话内有效不持久化，页面零改动，见 ADR-122；Phase 5-part4：失败路径补齐，Worker 失败经 Adapter weakPracticeFailed → Bridge 转发 → 页面 Connections → 生成器 receiveFailure，复位 generating 并显示 systemCriticalColor 错误行、不清旧预览，页面两处理器改单行后 99 行仍在预算内，见 ADR-123；Phase 5-part5：参数持久化，生成器创建时经 Bridge getWeakPracticeParams 读回 config.json weak_practice 段，参数变更经 setWeakPracticeParams 写回（越界钳制、无变化不写盘均在 RuntimeConfig 内），读回期间 _restoringParams 抑制写回，页面零改动，见 ADR-124；Phase 5-part6：种子控制，生成器新增 practiceSeed（-1 随机 / >= 0 固定）与 seedDraft 编辑缓冲、种子 SpinBox（0–999999）与随机 / 固定模式按钮、pendingSeed / usedSeed 落地快照与状态行种子说明，generate() 六参传种子，config.json weak_practice 段新增 seed 键，Bridge 在槽边界把 -1 翻译为后端 None、setWeakPracticeParams 新增四参重载，页面零改动，见 ADR-125；Phase 5-part7：材料过期提示，generate() 记 pending* 请求快照、receiveMaterial() 落地记 used* 并比对当前参数 / 排序 / 种子判定 materialStale，参数 / 排序变更经自有信号标过期、权重原地变异由页面 onWeightChanged 直调 markMaterialStale() 补标记（生成途中记 _weightsStalePending、落地并入判定），过期横幅 systemCautionColor 黄字提示重新生成、开始练习不拦截，失败不碰过期标志，页面 100 行恰在预算内，；Phase 5-part8：材料复制，copyMaterial() 经既有 Bridge copyToClipboard 槽写全文入剪贴板、不新增后端槽，复制按钮文案随 materialCopied 切换、只守 hasMaterial，生成与落地清零、失败不碰标志，页面零改动、仍为 100 行，见 ADR-127；Phase 5-part9：按错误率加权遍数开关（Switch 直写 weightedRepetitions 属性，generate() 七参透传、持久化五参写回、pendingWeighted / usedWeighted 过期快照、状态行明示加权模式，页面零改动、仍为 100 行，见 ADR-128）；Phase 5-part10：逐字明细，生成器落地时同步存 practiceCounts / practiceErrorRates（后端材料 counts / errorRates 原样透传，空材料清零），明细本体整体落新 WeakPracticeBreakdown.qml 组件（错误率降序、“字 错误率%×遍数遍”、无字不可见），页面零改动、仍为 100 行，见 ADR-129
src/qml/weakchars/WeakPracticeBreakdown.qml # 薄弱字练习材料逐字明细（Phase 5-part10：错误率降序、并列码点升序，每项“字 错误率%×遍数遍”、项间“ · ”分隔、自动换行，缺失键按 0 兜底，无字时整体不可见；生成器只做实例化与输入供给，页面零改动，见 ADR-129）
src/qml/upload/                            # UploadTextPage 拆分区块（UploadTitleCard/UploadContentCard/UploadContentArea/UploadActionBar/UploadSubmitHandler/UploadBridgeSync/UploadDropArea，六组全部组件化后页面只持有上传状态、通知与信号接线，见 ADR-109/ADR-114/ADR-117）
src/qml/upload/UploadTitleCard.qml         # 导入文本标题卡片（Phase 4-part38：标题 SettingCard + 宽 260 标题输入框，标题文本以别名转发，页面以别名读写与清空，见 ADR-109）
src/qml/upload/UploadContentCard.qml       # 导入文本内容卡片（Phase 4-part38：内容 SettingCard + 文件导入按钮，点击只发 importRequested 信号；字数上限不在本卡——ADR-458 删 maxContentLength 死属性，页面只传给内容显示区与提交校验，见 ADR-109）
src/qml/upload/UploadContentArea.qml       # 导入文本内容显示区（Phase 4-part38：文件提示 / 只读文件预览（高 200）/ 手动输入与字数统计，文件路径与字数上限由页面传入，输入与预览文本以别名转发，截断时只发 limitReached 信号，见 ADR-109）
src/qml/upload/UploadActionBar.qml         # 导入文本按钮行（Phase 4-part38：取消 / 高亮导入按钮行，上传中状态由页面传入、导入禁用与上传中绑定，点击只发信号，见 ADR-109；至此上传页四组视觉区块全部组件化，页面 143 行只留状态与接线）
src/qml/upload/UploadSubmitHandler.qml     # 导入文本提交校验（Phase 4-part43：原 submitUpload() 三段校验与两路桥接分发整体迁入，根为 Item 处理器，校验顺序标题空 → 无内容 → 手动输入超限逐字保留，失败只发 validationFailed、通过按有无文件二选一分发，桥接调用与通知仍在页面接线，见 ADR-114）
src/qml/upload/UploadBridgeSync.qml        # 导入文本桥接回流接线（Phase 4-part43：原 AppBridge Connections 三路处理器整体迁入，根为 Item 处理器，开关仍为 bridge 非空、不加 active 守卫，textId 在组件边界处丢弃，页面接线执行原处理体；至此上传页逻辑本体清零，见 ADR-114；Phase 4-part46 起页面 139 行只留状态、通知与信号接线，根级具名函数清零，见 ADR-117）
src/qml/upload/UploadDropArea.qml        # 文件拖放区（ADR-841，ADR-842 提升窗口级，ADR-843 扩认 .ttf/.otf 字体，ADR-844 同批字体全收+个数角标，ADR-845 扩认 .json 快照、ADR-860 同批至多 20 个批量干跑预览，ADR-846 扩认纯文本（带 uri-list 的链接/图片不回落），ADR-847 文本扩认 .md/.markdown（与导入对话框过滤器同口径），ADR-848 字体扩认 .ttc 集合字体，ADR-853 扩认仓库订阅链接（经桥接 classifyRepoUrl 判定、文库图标），ADR-856 同批文本全收进导入队列，ADR-857 混合类型按组全收、覆盖层并排类型图标+总个数角标+逐组读屏名，ADR-858 文件夹拖入递归展开（经桥接 classifyImportUrls 同步判定、entered 结果缓存供 dropped 复用、桥接缺失回落本地后缀判定），ADR-865/866 .zip/tar 家族压缩包同口径展开（分类单点解压缓存、角标报实际收下）：非可认拖拽 entered 拒绝、无提示文字；groupsDropped(groups)/textDropped(text)/repoDropped(url) 分发）
src/qml/upload/UploadNotifier.qml          # 导入文本通知子系统（Phase 4-part44：原 showInfo() 整体迁入 show(severity, title, text)，Item 作用域内解析 Window.window，验证类错误 5000ms、其余 2500ms，无窗口或无管理器时静默丢弃，见 ADR-115）
src/qml/upload/UploadProgressSection.qml   # 导入文本上传进度区（Phase 4-part44：原不确定进度条与撑满填充整体迁入，根为 Item、内层 ColumnLayout 撑满父项，进度条可见性绑定 uploading、填充把按钮行顶到底部，页面实例须同时给 Layout.fillWidth / fillHeight，见 ADR-115；Phase 4-part46 起页面 139 行只留状态与信号接线，根级具名函数清零，至此全部页面根级具名函数清零、Phase 4 页面层收口，见 ADR-117）
src/qml/shell/                             # Main.qml 拆分主壳（MainNavigation/MainGlobalNotifier/MainDropImport/MainPasteImport，组件化后主壳只持有窗口属性、失活暂停接线与组件实例绑定，见 ADR-110/ADR-842）
src/qml/shell/MainNavigation.qml           # 应用主壳导航定义（Phase 4-part39：五项标题 / 页面 / 图标 / 位置整体迁入，纯数据 QtObject，页面 URL 以 "../pages/..." 解析后绝对 URL 与原 Main.qml 一致，共用 NavigationView 单实例缓存，见 ADR-110）
src/qml/shell/MainGlobalNotifier.qml       # 应用主壳全局通知子系统（Phase 4-part39：AppNotificationManager 实例 + 更新提示 Connections 整体迁入，锚定 / 边距 / 宽度 / z 逐字一致，管理器以别名转发供各页 Window.window.appNotificationManager 调用，见 ADR-110；至此主壳两组全部组件化，Main.qml 41 行只留窗口属性与接线）
src/qml/shell/MainDropImport.qml         # 全窗口拖放导入（ADR-842/843/844/845/846/847/848：UploadDropArea 覆盖全窗，任意页拖入 .txt/.md/.markdown 先 push 导入页再桥接回流填预览、拖入字体（可批量）先 push 设置页再 loadDroppedFontFiles 汇总回报、拖入 .json 快照先 push 设置页再 loadDroppedSnapshotFiles 批量干跑预览（ADR-860，至多 20 份、零写盘、逐份结果回齐，成功份进待合并列表一次合全部）、拖入纯文本先 push 跟打页再 loadDroppedText 与 Ctrl+V 剪贴板载文同路（ADR-846），push 后核对 currentPage；页级拖放区已移除，窗口级唯一；ADR-852 分发抽 routeFiles 供粘贴导入共用，ADR-853 routeRepo 拖入仓库链接先 push 载文页再 requestOpenAddRepo 预填预览，ADR-854/855/856 命令行/转发多文本文件经 openTextFilesRequested 进导入队列逐个预览（成功/取消/读失败推进、离开导入页作废），ADR-857 routeGroups 混合类型分组队列逐组分发（字体→快照→文本，自动阶段先行、快照等干跑结果信号、文本确认殿后，已有组在走时新分组排队合并），ADR-859 命令行/转发字体/快照/文件夹经 openImportGroupsRequested 同走 routeGroups，ADR-863 repo 组殿后 routeRepo 进添加订阅预填预览）
src/qml/shell/MainPasteImport.qml        # 全窗口粘贴导入（ADR-852 文件/ADR-853 仓库链接/ADR-857 混合分组：Ctrl+V/Meta+V 窗口级 Shortcut + 可编辑焦点守卫，任意页粘贴可认文件整组 routeGroups 分发、粘贴仓库订阅地址 routeRepo 进添加订阅预填预览，跟打输入区粘贴经桥接 clipboardImportRequested 信号分流（混合/多文本 kind=mixed 带分组、单文本直接载文），纯文本/不可认非跟打页不动作）
Phase 4 收口（part48，见 ADR-119）：页面层组件化、分发瘦身与跟打页重做全部落地——6 页 + 主壳行数 45 / 56 / 625 / 425 / 139 / 88 / 41，根级具名函数清零；src/qml 下共 96 个 QML 文件（hub 17、typing 35、settings 8、profile 4、weakchars 4、upload 8、shell 2、components 10、managers 1、pages 6、Main 1）；ADR 072–118 连续 47 篇；发版数据三任务各 265 文件、4.6 MiB、缺失 0 项。收口不变量由 tests/test_qml_phase4_closure.py 看守（页面行数预算、组件清单下限、qmldir 存在、ADR 序列连续），超预算改动须配 ADR 说明。

Phase 5 首个里程碑（part1，见 ADR-120）：薄弱字练习材料生成后端链路落地——纯领域服务生成（每字恰好 repetitions 次、按行切分、堆式消相邻重复、seed 确定性）经 UseCase → Worker → Adapter → Bridge 全链路可达，QML 入口尚未接线（下一轮按 Phase 4 组件化约定做新 weakchars 组件，页面行数预算仍为 100 行）。
Phase 5 第二个里程碑（part2，见 ADR-121）：薄弱字练习材料生成 QML 入口落地——新 weakchars/WeakPracticeGenerator.qml 组件承载生成按钮、材料预览与开始练习，页面只做实例化、输入供给与 weakPracticeGenerated 接线；开始练习复用既有 loadFullText 全文载入路径（先跳跟打页再载文），不新增后端槽；WeakCharsPage 100 行恰在 Phase 4 收口预算内，根级具名函数仍清零。
Phase 5 第三个里程碑（part3，见 ADR-122）：薄弱字练习生成参数可调面板落地——生成器组件新增字数 / 遍数 / 行长三属性（默认值 10 / 5 / 20、范围 1–50 / 1–20 / 5–100），三组 SpinBox 直写属性、generate() 现取属性传参；后端槽本就接受三参数，本轮零后端改动；参数会话内有效、不持久化，WeakCharsPage 零改动、仍为 100 行预算内。
Phase 5 第四个里程碑（part4，见 ADR-123）：薄弱字练习生成失败路径补齐——此前 Worker 失败只写日志，QML generating 永不复位（按钮永久禁用、转圈不止、无反馈）；本轮 Adapter 新增 weakPracticeFailed 信号、Bridge 薄转发、生成器 receiveFailure 复位并显示错误行且不清旧预览；页面两处理器改单行后 99 行，仍在 Phase 4 收口预算内。
Phase 5 第五个里程碑（part5，见 ADR-124）：薄弱字练习生成参数持久化落地——config.json 新增独立 weak_practice 段（不复用 ui 字典，避开 RinUI 直写并发语义），Bridge 新增 get/setWeakPracticeParams 两槽（写法与分片偏好槽对齐，无属性通知，薄弱字页单实例）；生成器创建时读回一次、参数变更即写回，读回期间 _restoringParams 抑制写回、越界钳制与无变化不写盘均在 RuntimeConfig 内；WeakCharsPage 零改动、仍在预算内。
Phase 5 第六个里程碑（part6，见 ADR-125）：薄弱字练习生成顺序种子控制落地——后端 part1 起就支持的 seed 首次暴露到界面：生成器新增 practiceSeed（-1 每次随机 / >= 0 固定种子，种子 SpinBox 0–999999 改值即选固定、模式按钮在随机 / 固定间切换、种子行状态明示）与 pendingSeed / usedSeed 落地快照（失败不覆盖旧预览的种子说明）；config.json weak_practice 段新增 seed 键（负值归一为 -1、上限不钳制、旧配置缺失回随机）；Bridge generateWeakPractice 在槽边界把 QML 的 -1 翻译为后端 None，setWeakPracticeParams 新增四参重载（三参旧调用保持现种子）；WeakCharsPage 零改动、仍在预算内，weakchars 目录仍为 4 个组件。
Phase 5 第七个里程碑（part7，见 ADR-126）：薄弱字练习材料过期提示落地——生成器新增 materialStale 标志与 pending* / used* 快照：generate() 记请求时刻参数 / 排序，receiveMaterial() 落地比对当前值判定过期（生成途中改回原值不误标，空材料清过期标志）；参数 / 排序 / 种子变更经自有信号标过期，权重原地变异无信号、由页面 onWeightChanged 直调 markMaterialStale() 补标记（生成途中记待处理标志、落地并入判定）；过期横幅黄字提示重新生成、开始练习不拦截旧材料、失败不碰过期标志；页面 99 行 → 100 行恰在收口预算内，weakchars 目录仍为 4 个组件。
Phase 5 第八个里程碑（part8，见 ADR-127）：薄弱字练习材料复制落地——生成器新增 copyMaterial()，经既有 Bridge copyToClipboard 槽把当前预览全文写入剪贴板，不新增后端槽；复制按钮落动作行、开始练习按钮之前，文案随 materialCopied 在“复制材料 / 已复制”间切换、只守 hasMaterial（生成途中仍可复制旧预览，过期材料亦可复制）；已复制状态随材料绑定，下一轮生成或新材料落地时清零、失败不碰；页面与后端零改动、页面仍为 100 行，weakchars 目录仍为 4 个组件。
Phase 5 第九个里程碑（part9，见 ADR-128）：薄弱字练习按错误率加权遍数落地——默认每字等遍数不变，开启后遍数按错误率在基准的一半到一倍间线性缩放（错得最多练满基准遍数、错误率为零仍练半数取整遍、下限 1 遍不丢字，等错误率或全零时退化为等遍数）；领域服务新增 weighted_repetitions 选项与材料字段，UseCase / Worker / Adapter / Bridge 逐层透传（旧调用零改动），config.json weak_practice 段新增 weighted_repetitions 键，生成器新增 Switch 开关行与 pendingWeighted / usedWeighted 过期快照、状态行明示加权模式；WeakCharsPage 零改动、仍为 100 行，weakchars 目录仍为 4 个组件。
Phase 5 第十个里程碑（part10，见 ADR-129）：薄弱字练习材料逐字明细落地——领域服务新增 WeakPracticeMaterial.error_rates（百分比单位、同字取最高、无统计按 0 计）与 to_dict() 的 errorRates 键，加权遍数计算复用同一 _rates_by_char 助手；Worker → Adapter → Bridge 的 dict 信号原样透传，不新增后端槽与配置键；新 weakchars/WeakPracticeBreakdown.qml 组件按错误率降序展示“字 错误率%×遍数遍”，生成器落地同步存 counts / errorRates、空材料清零；WeakCharsPage 零改动、仍为 100 行，weakchars 目录新增 1 个组件。
Phase 5 第十一个里程碑（part11，见 ADR-130）：Phase 5 完成宣告与收口门禁——本轮不再抽取新子系统，实地审计 part1–part10 闭环（生成、参数、持久化、种子、过期、复制、加权、明细）与练后统计回流（跟打结束与页面重激活均触发薄弱字重载）后宣告 Phase 5 完成；新增 tests/test_qml_phase5_closure.py 门禁（薄弱字页面预算 100 行、weakchars 6 组件与 qmldir 注册齐全、QML 总数 ≥97、ADR 120–129 连续且 130 存在、弱练习链路文件与五组专项测试齐全）；WeakCharsPage 零改动、仍为 100 行。
Phase 6 首个里程碑（part1，见 ADR-131）：字符统计离线快照同步落地——纯领域模块 char_stats_sync（快照序列化用原始累计字段 totalMs、整包严格校验、复用 CharStat.merge() max 语义且只返回受影响行）+ CharStatsService.export_snapshot() / import_snapshot()（导出先 flush 读库全集、导入先校验再合并并刷新会话缓存）+ 离线 CLI scripts/char_stats_sync.py（export / import，不 import Qt，非法快照返回码 2 且零写盘）；附带修正 CharStat.merge() 在自身 min_ms==0 时恒假的 min 合并缺陷；QML 与 Bridge 零改动、页面仍为 100 行。
Phase 6 第二个里程碑（part2，见 ADR-132）：字符统计增量快照同步落地——快照新增 kind 键（full / delta，缺失视为 full、非法值整包拒绝，合并语义与 kind 无关）+ 仓库协议新增 get_dirty() / mark_synced()（is_dirty / last_synced_at 从只写不读变为增量水位）+ CharStatsService.export_delta_snapshot()（先 flush 再读脏行，缺省推进水位、空增量不写水位）+ CLI export --delta [--no-mark-synced]；导入行经 save_batch 自动标脏，可向第三台设备传播；QML 与 Bridge 零改动。
Phase 6 第三个里程碑（part3，见 ADR-133）：字符统计同步导入安全网落地——仓库协议新增 replace_all()（DELETE + INSERT 同一事务整表替换）+ CharStatsService.preview_import()（干跑预览：同一校验与同一 merge_stats，报告 + changed_chars，不 flush、不写盘）/ restore_snapshot()（只接受全量快照，增量快照拒绝，缓存同步逐出）+ CLI import --dry-run / --backup-to（校验 -> 写备份 -> 合并，备份失败取消导入）/ restore；QML 与 Bridge 零改动。
Phase 6 第四个里程碑（part4，见 ADR-134）：Phase 6 完成宣告与收口门禁——本轮不再抽取新子系统，实地审计 part1–part3 闭环（全量导出 / 导入合并、增量快照与水位、导入安全网干跑 / 备份 / 恢复）与双库端到端往返后宣告 Phase 6 完成；新增 tests/test_phase6_closure.py 门禁（ADR 131–133 连续且 134 存在、纯领域与服务与仓库协议与 CLI 的链路表面齐全、双库全量往返与幂等、增量脏行与水位与再传播、干跑与真实导入一致且零写盘、CLI 备份与恢复往返与增量恢复拒绝、快照格式不变量）；远端传输与求和式合并仍未立项，属下一阶段候选，非遗留缺口；QML 与 Bridge 全程零改动。
Phase 7 首个里程碑（part1，见 ADR-135）：字符统计快照同步 QML 入口落地——CharStatsAdapter 新增 exportSnapshot / importSnapshot 与三路信号（导出 / 导入 / 失败，导入先干跑再真实导入故总带 changed_chars），Bridge 转发信号并提供对话框槽与直写路径槽，settings/CharStatsSyncSection.qml 为设置页第八区块（导出卡全量 / 增量、导入卡预览 / 合并、状态行），SettingsPage 只做实例化；同步语义与 CLI 完全一致（max 合并、幂等、增量导出写盘成功后推进水位——自 part2 起两段提交，见 ADR-136、非法快照零写盘）；恢复（整表替换）有意不进界面、仍只走 CLI，远端传输与求和式合并仍未立项；Phase 6 纯领域 / 服务 / 仓库 / CLI 一行未动。
Phase 7 第二个里程碑（part2，见 ADR-136）：增量导出写盘确认两段提交落地——修复 ADR-135 已知取舍（先标水位、后写盘，写盘失败丢增量）：服务层新增 prepare_delta_snapshot() / confirm_delta_export()（确认只标准备时列出的字，空增量空操作，非增量确认拒绝），export_delta_snapshot() 收窄为内存内调用语义；CLI export --delta 与 QML 入口均改为写盘成功后才推进水位，写盘失败返回码 2 / 发 failed 信号且水位不动；快照格式与合并语义不变，Bridge 与 QML 区块零改动，恢复仍只走 CLI。
Phase 7 第三个里程碑（part3，见 ADR-137）：字符统计恢复 QML 入口（安全网版）落地——取代 ADR-135 的“恢复仍只走 CLI”排除决定：服务层新增 preview_restore()（干跑删除清单，只接受全量快照，增量包拒绝），Adapter 新增 previewRestoreSnapshot() / restoreSnapshot() 两步入口（预览 → 确认对话框确认 → 恢复，确认时恒写恢复前备份，备份写失败取消恢复、库未改动），Bridge 转发两路新信号并提供对话框槽与直写路径槽，CharStatsSyncSection 新增恢复卡与确认对话框（删除清单前 20 字 + 备份路径）；快照格式与合并语义不变，SettingsPage 与 qmldir 零改动。
Phase 7 第四个里程碑（part4，见 ADR-138）：Phase 7 完成宣告与收口门禁——本轮不再抽取新子系统，实地审计 part1–part3 闭环（导出 / 导入 / 恢复界面入口与增量两段提交）与经 Adapter 的双库端到端往返后宣告 Phase 7 完成；新增 tests/test_phase7_closure.py 门禁（ADR 135–137 连续且 138 存在、Adapter 与 Bridge 与 QML 的界面表面齐全、经 Adapter 的全量导出 → 干跑预览 → 真实导入 → 幂等重导往返、增量两段提交与水位、预览删除清单 + 备份 + 恢复往返与备份可作恢复输入、增量恢复拒绝与非法快照零写盘、快照格式不变量）；远端传输与求和式合并仍未立项，属下一阶段候选，非遗留缺口。
Phase 8 首个里程碑（part1，见 ADR-139）：字符统计本地学习分析报告落地——纯领域模块 char_stats_report（只读聚合：全库 totals + 错误率 / 平均耗时 / 练习次数三榜 + 错误率四档分桶，榜单与分桶只统计 char_count >= min_count 缺省 5 的达标字、并列按码点断平、报告无时间戳以便存档比对）+ CharStatsService.build_report()（先 flush 再读库全集）+ CLI report 子命令（--db / --out / --top-n / --min-count，参数非法或写失败返回码 2 且不改库）；快照合并语义、远端传输、求和式合并均未动。Phase 8 第二个里程碑（part2，见 ADR-140）：报告 QML 入口落地——CharStatsAdapter 新增 buildReport 与 loaded / failed 两路信号（无服务或参数非法发 failed、不抛异常），Bridge 转发信号并提供三重载槽 buildCharStatsReport，CharStatsSyncSection 同一区块内新增报告卡（查看按钮，缺省 top_n=10 / min_count=5）与卡外展示区（总量 + 三榜 + 分桶 + 状态行）；QML 只展示、不写盘，报告导出 JSON 仍只走 CLI report --out；Phase 6/7 纯领域 / 服务 / 仓库 / CLI 一行未动，SettingsPage 与 qmldir 零改动。Phase 8 第三个里程碑（part3，见 ADR-150）：报告参数面板落地——同一报告卡内榜单字数（1–50，缺省 10）与最低次数（1–100，缺省 5）SpinBox，按钮按面板参数调 part2 已有的双参槽，空榜文案跟随本次 min_count；后端一行未动，导出对话框仍属后续候选，SettingsPage 与 qmldir 零改动。Phase 8 第四个里程碑（part4，见 ADR-151）：报告 QML 导出落地——Adapter 新增 exportReport 与 exported / exportFailed 两路信号（导出失败不用 reportFailed，以免清空已展示报告）、Bridge 转发信号并提供系统保存对话框槽与直写路径槽（AcceptSave / 缺省 char-stats-report.json）、设置页同一报告卡内新增导出按钮（按面板参数导出，成功与失败只改状态行、不碰展示区）；查看本身仍不写盘，导出不改库、不推进快照水位；纯领域 / 服务 / CLI 一行未动，SettingsPage 与 qmldir 零改动。Phase 8 第五个里程碑（part5，见 ADR-152）：Phase 8 完成宣告与收口门禁——本轮不再抽取新子系统，实地审计 part1–part4 闭环（领域聚合 + Service + CLI + 设置页查看 / 参数 / 导出）与经 Adapter 的查看 → 导出往返后宣告 Phase 8 完成；新增 tests/test_phase8_closure.py 门禁（四轮 ADR 存在且收口 ADR 存在、查看 → 导出往返与只读性、重复生成一致性、min_count 口径、导出失败隔离、界面表面齐全、导出失败处理器不碰 reportLoaded）；Phase 8 的 ADR 不连续（139 / 140 / 150 / 151 / 152，141–149 为并行 fork 重实现 ADR）；按日趋势（需先有日粒度记录）与远端传输、求和式合并仍未立项，属下一阶段候选。Phase 9 首个里程碑（part1，见 ADR-153）：日粒度字符统计记录落地——新实体 DailyCharStat（累积语义与 CharStat 逐字一致）+ 独立日协议 CharDailyStatsRepository + SQLite 新表 char_daily_stats（主键 (day, char)，加法合并：计数与总耗时相加、min 忽略 0 取最小、max 取最大）+ CharStatsService 跟随 flush 落库（生产装配零改动、无日仓旧替身静默降级）+ 纯领域按天汇总 build_daily_totals + CLI daily 子命令（--start / --end，非法返回码 2）；快照 / 增量 / 恢复 / 水位一律不动（日表不进快照、恢复不碰日表），QML 与 Bridge 零改动；按日趋势展示、Phase 11 首个里程碑（part1，见 ADR-162）：按日明细离线传输落地——纯领域载体 char_daily_transfer（kind="daily-detail"、原始日行字段、整包严格校验、条目集指纹）+ SQLite 回执表 daily_import_receipts（写库与记回执同一事务、重复文件整包 no-op）+ CharStatsService 导出 / 预览 / 导入三路入口 + CLI daily-export / daily-import（含 --dry-run）；合并用加法语义、与累计快照 max 语义不同；设置页 QML 入口与多设备水位同步仍属后续候选。Phase 9 第二个里程碑（part2，见 ADR-154）：按日趋势 QML 展示落地——Adapter buildDailyTrend（最近 N 天，缺省 30，天数 1–365 校验）+ Bridge 二重载槽 + 设置页同一区块内按日趋势卡片（天数 SpinBox 1–90）与卡外展示区（每日一行总量，无记录的天不补 0、不进列表）；Service 与纯领域汇总口径一行未动，快照 / 恢复 / 水位仍不动，趋势折线图、Phase 11 首个里程碑（part1，见 ADR-162）：按日明细离线传输落地——纯领域载体 char_daily_transfer（kind="daily-detail"、原始日行字段、整包严格校验、条目集指纹）+ SQLite 回执表 daily_import_receipts（写库与记回执同一事务、重复文件整包 no-op）+ CharStatsService 导出 / 预览 / 导入三路入口 + CLI daily-export / daily-import（含 --dry-run）；合并用加法语义、与累计快照 max 语义不同；设置页 QML 入口与多设备水位同步仍属后续候选。Phase 9 第三个里程碑（part3，见 ADR-155）：按日单字榜单落地——纯领域 build_daily_char_ranking（只取该日日行、他日行过滤，Phase 8 同款三榜 + 分桶口径、达标字与码点断平、空日非错误）+ CharStatsService.daily_char_ranking（先 flush 再读当日日表、无日仓返回空榜）+ CLI daily-ranking 子命令（--day 缺省今天，非法返回码 2）+ Adapter buildDailyCharRanking（空串即今天）与 Bridge 二重载槽 + 设置页同一区块内今日单字榜单卡片（榜单字数 / 最低次数 SpinBox）与卡外展示区（总量 + 三榜 + 分桶 + 独立状态行）；QML 不设日期文本框（指定日走 CLI），快照 / 恢复 / 水位仍不动，SettingsPage 与 qmldir 零改动，趋势折线图、Phase 11 首个里程碑（part1，见 ADR-162）：按日明细离线传输落地——纯领域载体 char_daily_transfer（kind="daily-detail"、原始日行字段、整包严格校验、条目集指纹）+ SQLite 回执表 daily_import_receipts（写库与记回执同一事务、重复文件整包 no-op）+ CharStatsService 导出 / 预览 / 导入三路入口 + CLI daily-export / daily-import（含 --dry-run）；合并用加法语义、与累计快照 max 语义不同；设置页 QML 入口与多设备水位同步仍属后续候选。Phase 9 第四个里程碑（part4，见 ADR-156）：按日趋势与按日榜单的设置页导出落地——Adapter 新增 exportDailyTrend / exportDailyCharRanking 与各一对 exported / exportFailed 专用信号（导出失败不复用趋势 / 榜单 Failed 信号，以免清空已展示区）、Bridge 转发信号并提供系统保存对话框槽与直写路径槽（AcceptSave / 缺省 char-stats-daily-trend.json / char-stats-daily-ranking.json）、设置页趋势卡与榜单卡内各新增导出按钮（按面板参数导出，成功与失败只改状态行、不碰展示区）；趋势导出文件为 QML 侧完整 payload（days 列表与 CLI daily 口径逐项一致），榜单导出文件与 CLI daily-ranking --out 逐项一致；纯领域 / 服务 / CLI 一行未动，导出不改库、不推进快照水位，SettingsPage 与 qmldir 零改动，趋势折线图、Phase 11 首个里程碑（part1，见 ADR-162）：按日明细离线传输落地——纯领域载体 char_daily_transfer（kind="daily-detail"、原始日行字段、整包严格校验、条目集指纹）+ SQLite 回执表 daily_import_receipts（写库与记回执同一事务、重复文件整包 no-op）+ CharStatsService 导出 / 预览 / 导入三路入口 + CLI daily-export / daily-import（含 --dry-run）；合并用加法语义、与累计快照 max 语义不同；设置页 QML 入口与多设备水位同步仍属后续候选。Phase 9 第五个里程碑（part5，见 ADR-157）：Phase 9 完成宣告与收口门禁——本轮不再抽取新子系统，实地审计 part1–part4 闭环（日粒度记录 + 按日趋势查看 + 按日单字榜单查看 + 两路设置页导出）与经 Adapter 的查看 → 导出往返后宣告 Phase 9 完成；新增 tests/test_phase9_closure.py 门禁（四轮 ADR 存在且收口 ADR 存在、趋势与榜单的查看 → 导出往返与只读性、趋势窗口、min_count 口径、空日非错误、导出失败隔离、界面表面齐全、导出失败处理器不碰 Loaded 与展示区）；Phase 9 的 ADR 连续（153–157）；趋势折线图、Phase 11 首个里程碑（part1，见 ADR-162）：按日明细离线传输落地——纯领域载体 char_daily_transfer（kind="daily-detail"、原始日行字段、整包严格校验、条目集指纹）+ SQLite 回执表 daily_import_receipts（写库与记回执同一事务、重复文件整包 no-op）+ CharStatsService 导出 / 预览 / 导入三路入口 + CLI daily-export / daily-import（含 --dry-run）；合并用加法语义、与累计快照 max 语义不同；设置页 QML 入口与多设备水位同步仍属后续候选。Phase 10 首个里程碑（part1，见 ADR-158）：按日趋势折线图落地——新增 settings/DailyTrendChart.qml 组件（击键 / 错误双线共享计数轴、Y 轴上限 max(10, ceil(max * 1.15))、单点 pointsVisible、X 轴只含 days 里有日行的天、不补 0、横轴标签 MM-DD 步长同 ProfileTrendChart、图例放图上、空区间占位）+ CharStatsSyncSection 趋势展示区实例化（折线图在前、逐日文本明细在后，共享 dailyTrendLoaded 门控，Loaded 赋值 / Failed 清空 dailyTrendDays）；纯领域 / Service / Adapter / Bridge / CLI 一行未动，SettingsPage 零改动。Phase 10 第二个里程碑（part2，见 ADR-159）：按日质量趋势分图落地——新增 settings/DailyTrendMetricChart.qml 通用单指标组件（一次一线、按 metricField 取 error_rate / avg_ms，不碰计数项），趋势展示区按指标各实例化一份（计数图 → 错误率图 → 平均耗时图 → 文本明细，共享 dailyTrendLoaded 门控与同一 dailyTrendDays 列表）；错误率轴底 5%、平均耗时轴底 10ms，各自 1.15 裕度，分图不共轴、不双轴；纯领域 / Service / Adapter / Bridge / CLI 一行未动，SettingsPage 零改动。Phase 10 第三个里程碑（part3，见 ADR-160）：按日单字榜单柱状图落地——新增 settings/DailyRankingBarChart.qml 通用单榜单柱状组件（一次一榜、按 metricField 取 errorRate / avgMs / charCount，柱用 (i + 0.5) / n 居中），榜单展示区按榜单各实例化一份（最弱图 → 最慢图 → 练得最多图 → 文本明细，共享 dailyRankingLoaded 门控与同一 Loaded payload，Loaded 赋值 / Failed 清空三榜属性）；轴底分量纲（错误率 5%、平均耗时 10ms、练习次数 10 次），各自 1.15 裕度，分图不合图、不双轴；纯领域 / Service / Adapter / Bridge / CLI 一行未动，SettingsPage 零改动。Phase 10 第四个里程碑（part4，见 ADR-161）：Phase 10 完成宣告与收口门禁——本轮不再新增组件与统计口径，实地审计 part1–part3 闭环（趋势折线图 + 质量分图 + 榜单柱状图）与经 Adapter 的查看 → 导出往返后宣告 Phase 10 完成；新增 tests/test_phase10_closure.py 门禁（四轮 ADR 存在、趋势与榜单查看 → 导出往返与同源性、空日非错误、三组件注册与轴规则、展示区顺序与门控、失败清空与导出失败隔离）；Phase 10 的 ADR 连续（158–161）；Phase 11 首个里程碑（part1，见 ADR-162）：按日明细离线传输落地——纯领域载体 char_daily_transfer（kind="daily-detail"、原始日行字段、整包严格校验、条目集指纹）+ SQLite 回执表 daily_import_receipts（写库与记回执同一事务、重复文件整包 no-op）+ CharStatsService 导出 / 预览 / 导入三路入口 + CLI daily-export / daily-import（含 --dry-run）；合并用加法语义、与累计快照 max 语义不同；设置页 QML 入口见 part2；多设备水位同步仍属后续候选。Phase 11 第二个里程碑（part2，见 ADR-163）：按日明细设置页 QML 入口落地——Adapter 新增 exportDailyDetail / previewDailyDetailImport / importDailyDetail 与五路信号、Bridge 转发信号并提供对话框槽与直写路径槽、设置页同一区块内新增按日明细传输卡片（天数 SpinBox 1–365、缺省 30）与确认对话框（预览报告 + 加法不可撤销明示、不设备份，已导入文件不弹对话框）；纯领域 / Service / CLI 一行未动，SettingsPage 与 qmldir 零改动；多设备水位同步仍属后续候选。Phase 11 第三个里程碑（part3，见 ADR-164）：Phase 11 完成宣告与收口门禁——本轮不再新增组件与统计口径，实地审计 part1–part2 闭环（领域载体 + 回执防重 + Service + CLI + 设置页 Adapter / Bridge / 传输卡片 / 确认对话框）与经 Adapter 的导出 → 预览 → 导入加法合并 → 重复导入 no-op 往返及 CLI 同载体往返后宣告 Phase 11 完成；新增 tests/test_phase11_closure.py 门禁（三轮 ADR 存在、Adapter 加法合并与重复导入 no-op、空区间空载体、导出失败隔离、非法文件零写盘、CLI 同载体往返、QML 卡片与对话框与失败隔离静态契约）；Phase 11 的 ADR 连续（162–164）；多设备水位同步仍属后续候选。Phase 12 首个里程碑（part1，见 ADR-165）：按日明细导出区间账本落地——纯领域 char_daily_export_ledger（账本行 + 闭区间重叠判定，相邻不重叠）+ SQLite 新表 daily_export_ledger（主键传输指纹、同一指纹只留首次记录）+ CharStatsService.export_daily_detail_guarded / list_daily_export_ledger（重叠默认拒绝且不记账、显式放行不重复记账、空导出不记账、无账本仓库退化为只读导出）+ CLI daily-export --guarded [--allow-overlap] 与 daily-export-ledger（拒绝返回码 2 且不写输出文件、写盘成功后才记账）；只读导出 export_daily_detail 与不带 --guarded 的 CLI 导出一行未动，载体格式 / 指纹 / 加法合并 / 回执一律不动，账本不是多设备水位同步，设置页 QML 入口属 part2 候选。Phase 12 第二个里程碑（part2，见 ADR-166）：按日明细守卫导出设置页入口落地——Service 新增 record_daily_export（只做写盘成功后的补记账，不做重叠判定）+ Adapter 新增 exportDailyDetailGuarded 与 guardedExported / guardBlocked / guardedExportFailed 三路信号（先查账、只读导出、写盘，写盘成功后才记账；不调写盘前记账版守卫方法，以免写盘失败留账本行）+ Bridge 转发信号并提供对话框槽与直写路径槽（含 allow_overlap 三参）+ 设置页同一区块内新增守卫导出按钮与放行按钮（blocked 时状态行展示重叠区间，放行用同一路径直接放行，成功文案区分已记账 / 无账本能力 / 空区间 / 已在账本中）；只读导出一行未动，SettingsPage 与 qmldir 零改动，账本不是多设备水位同步。Phase 12 第三个里程碑（part3，见 ADR-167）：Phase 12 完成宣告与收口门禁——本轮不再新增组件与统计口径，实地审计 part1–part2 闭环（账本 + Service 守卫 + CLI + 设置页守卫导出按钮与放行按钮）与 Service / Adapter / CLI 三路守卫往返后宣告 Phase 12 完成；新增 tests/test_phase12_closure.py 门禁（三轮 ADR 存在、Service / Adapter / CLI 守卫闭环与写盘失败隔离、QML 守卫按钮与待放行路径清理静态契约）；Phase 12 的 ADR 连续（165–167）；多设备水位同步仍属后续候选。

src/qml/pages/TextLoadHubPage.qml           # 6 来源 tab（本地/开源/练单/晴发文/AI/自定义）+ Segmented 切换
src/qml/hub/HubLaunchHandler.qml            # 载文中心启动编排（Phase 4-part16：请求组装 / 分发 / 分片源 / 联邦条目 / 物化文本三路启动 + 切片参数判定，十路信号，不直引 appBridge 与面板；页面只做实例、输入供给与信号动作执行，见 ADR-087）
src/qml/hub/HubBridgeSync.qml               # 载文中心桥接同步接线（Phase 4-part17：以 active 为开关的本地/练单器同步 Connections，12 个处理器，八路信号，不直引 appBridge 与页面属性；页面只做信号动作执行，订阅对话框 Connections 见 HubAddRepoDialog，见 ADR-088）
src/qml/hub/HubFederatedSync.qml            # 载文中心常驻联邦接线（Phase 4-part18：不依赖 active 的常驻联邦 Connections，8 个处理器，八路信号，绝无 enabled 开关，不直引 appBridge 与页面属性/面板/定时器；页面只做信号动作执行，见 ADR-089）
src/qml/hub/HubAddRepoDialog.qml          # 载文中心添加订阅对话框（Phase 4-part19：Dialog 本体与订阅 Connections 三路整体迁入，三路信号，页面级副作用走信号接线，见 ADR-090；添加/预览前 GitHub 仓库主页/clone/blob 与 Gitee/GitLab blob/tree 地址转 raw manifest，ADR-850/851；openWithUrl 预填 + 自动预览承接拖入/粘贴仓库链接，ADR-853）
src/qml/hub/HubDeleteArticleDialog.qml    # 载文中心本地文章删除确认对话框（Phase 4-part20：Dialog 本体整体迁入，bridge/selectedItem 输入，删除调用走 bridge，成功重载由 HubBridgeSync 接线，见 ADR-091）
src/qml/hub/HubRenameArticleDialog.qml    # 载文中心本地文章重命名对话框（Phase 4-part20：Dialog 本体整体迁入，bridge/selectedItem 输入，打开回填全选聚焦，确认守卫不变，见 ADR-091）
src/qml/hub/HubProgressRestoreDialog.qml  # 载文中心进度恢复对话框（Phase 4-part21：SliceProgressRestoreDialog 本体与两路恢复编排整体迁入，bridge/customText/customSourceLabel/progressKeyType 输入，openRestore 打开入口，三路启动分发信号，页面只做实例、输入供给与信号接线，见 ADR-092）
src/qml/hub/HubActionBar.qml              # 载文中心右栏操作区（Phase 4-part22：状态文案与刷新/继续上次进度/联邦载文 Busy/载入跟打按钮行整体迁入，能力位由页面查 SrcBehav 后以布尔值供给，三路分发信号，页面接线执行原 onClicked 本体，见 ADR-093）
src/qml/hub/HubHeaderBar.qml              # 载文中心右栏标题行（Phase 4-part23：打开图标 + 标题文案 + 来源专属重命名 / 删除按钮行整体迁入，能力位与选中状态由页面查 SrcBehav / selectedItem 后以布尔值供给，两路分发信号，页面接线打开对应文章管理对话框，见 ADR-094）
src/qml/hub/HubRepoDialogs.qml            # 载文中心订阅管理对话框组（Phase 4-part24：订阅源配置 / 源详情 / 我的订阅三对话框本体与两路管理接线整体迁入，三方法打开入口 + 一路添加订阅分发信号，页面只做实例与信号接线，对话框区至此全部组件化，见 ADR-095）
src/qml/hub/HubSourceStack.qml            # 载文中心左栏来源栈（Phase 4-part25：本地 / 开源 / 练单器 / 晴发文 / AI / 自定义六面板整体迁入，根即 StackLayout，十五路分发信号，自定义面板属性以只读属性转发、即时源错误以方法转发，页面只做实例、输入供给与信号接线，不再持有左栏面板实例，见 ADR-096）
src/qml/hub/HubRightPanel.qml             # 载文中心右侧面板（Phase 4-part26：标题行 + 信息卡 + 分片/达标设置 + 操作区整体迁入，根即原内联 Frame，五路分发信号，分片参数与校验文案以属性别名转发，分片开关为自有属性、页面只以 onSliceModeCheckedChanged 镜像，页面不再持有右栏面板实例，见 ADR-097）
src/qml/hub/HubSelectionHandler.qml       # 载文中心选择与展示子系统（Phase 4-part27：列表同步 / 选择含去重守卫 / 信息卡展示 / 进度 key 与检查 / 继续上次进度编排整体迁入，根为 Item 处理器，选择与同步返回值化、继续动作三路信号；Phase 4-part45 起新增 applySelection() 信号入口（选中 / 越界 / 去重三路信号，selectListItem 返回值契约不变），页面薄转发函数清零、只做信号接线，见 ADR-098 / ADR-116）
src/qml/hub/HubLoadDispatcher.qml         # 载文中心加载分派与就绪判定子系统（Phase 4-part28：来源列表加载分派 / 切片偏好加载 / 当前来源加载状态 / 就绪判定 / 联邦超时定时器整体迁入，根为 Item 处理器，分派与偏好返回值化、超时动作一路信号；Phase 4-part45 起页面薄转发函数清零，激活 / 刷新接线直调组件并按返回值赋值、判定由绑定点直调组件方法，见 ADR-099 / ADR-116）
src/qml/hub/HubActivationHandler.qml        # 载文中心激活编排与导航子系统（Phase 4-part29：页面激活编排 / 成功通知 / 跟打页跳转整体迁入，根为 Item 处理器，激活动作四路信号、通知与跳转为组件函数，页面只做实例化、输入供给与信号接线，不再持有激活与导航本体，见 ADR-100）
src/qml/hub/HubSourceSwitcher.qml           # 载文中心顶部来源切换（Phase 4-part30：六来源定义 + Segmented 本体 + 切源处理整体迁入，根即原内联 Segmented，来源键为只读属性、切源为一路信号，页面只做实例化、输入供给与信号接线，不再持有来源定义与切换本体，见 ADR-101）
src/qml/hub/HubMainLayout.qml               # 载文中心主布局（Phase 4-part42：页面最后的内联 ColumnLayout 整体迁入，根为 Item、内层 ColumnLayout 撑满父项；顶部切换 + 主体 GridLayout（左栏来源栈 / 右栏面板）顺序、断点与尺寸逐字保留，共享与左栏十五件套 + 右栏十八件套输入由页面供给，二十二路动作只发信号，sourceKeys/hubSourceStack/hubRightPanel 以别名转发供页面其余接线原名直引；分片开关只以 sliceModeCheckedMirrored 信号镜像、不写绑定；至此页面不再持有布局本体，691 行 → 659 行只留实例、接线、薄转发与别名，见 ADR-113；Phase 4-part45 起薄转发函数清零，页面 659 行 → 625 行只留状态、实例、接线与别名，见 ADR-116）
src/qml/typing/SliceStatusBar.qml           # 跟打页分段状态条组件（Phase 4-part1：展示属性 + 导航信号，不直引 appBridge；可见性与外层 Layout 由 TypingPage 控制，见 ADR-072）
src/qml/typing/AiLoadingBar.qml             # 跟打页 AI 生成提示条（Phase 4-part2：纯静态展示条，见 ADR-073）
src/qml/typing/PausedBar.qml                # 跟打页已暂停提示条（Phase 4-part2：纯静态展示条，见 ADR-073）
src/qml/typing/ZitiHintBar.qml              # 跟打页字帖提示条（Phase 4-part2：展示属性 schemeText/hintText，见 ADR-073）
src/qml/typing/TypingTotalsBar.qml          # 跟打页底部合计条（Phase 4-part2：展示属性 titleText/statsText，见 ADR-073）
src/qml/typing/TypingShortcuts.qml          # 跟打页键盘快捷键子系统（Phase 4-part3：11 个 WindowShortcut + 按键分发函数，信号转发，不直引 appBridge；页面根保留一行 Keys 分发，见 ADR-074）
src/qml/typing/TypingFontConfig.qml         # 跟打页字体配置（Phase 4-part4：内置/用户 FontLoader + FontMetrics，属性 sharedFontSize/readerFontPath，派生 fontFamily/lineHeight，不直引 appBridge；缩放钳制仍在调用方，见 ADR-075）
src/qml/typing/TypingNotifier.qml           # 跟打页通知子系统（Phase 4-part5：notifyError / notifySuccess，Item 作用域内解析 Window.window，不直引 appBridge；页面 Connections 只调组件函数，见 ADR-076；ADR-451 I19 起新增 notifyInfo 瞬时信息通知）
src/qml/typing/TypingShareFormatter.qml     # 跟打页发文格式构建（Phase 4-part5：纯函数 buildSendText，标题回退/后缀去重/段号三路判定/首行段尾，不直引 appBridge；复制与通知仍在调用方，见 ADR-076）
src/qml/typing/TypingEndedHandler.qml       # 跟打页结束处理（Phase 4-part6：handleEnded 纯判定 + 六路信号，分片 fail/pass/推进/重打、晴发文自动推进、正常复制成绩，不直引 appBridge；分片结果收集与动作执行仍在调用方，见 ADR-077）
src/qml/typing/TypingSegmentNavigator.qml   # 跟打页分片导航触发（Phase 4-part7：requestRandom/requestPrev/requestNext 纯判定 + 五路信号，wenlaiLoading 守卫与晴发文段/分片段二选一，不直引 appBridge；页面 trigger 函数已删除，判定输入供给与动作执行在调用方，见 ADR-078；ADR-451 I19 起加载中三路改发 navigationBlockedWhileLoading 信号再返回，丢弃本身不变）
src/qml/typing/TypingLoadResultHandler.qml  # 跟打页载文结果处理（Phase 4-part8：handleLoaded/handleLoadFailed/handleAiPartial 分发 + loaded/failed/aiPartial 三路信号，四类失败标题映射收敛一处，AI 局部文本加载中守卫，不直引 appBridge；页面只做接线组件的信号接线（载文接线见 TypingSignalConnections，part40），动作执行在信号接线，见 ADR-079；ADR-451 I10 起 failed 信号多带 kind 供页面重试分发）
src/qml/typing/TypingActivationHandler.qml  # 跟打页页面激活恢复（Phase 4-part9：handleActivated/handleReadOnlyRecovery 两步判定 + 五路信号，首次标记迁入组件，恢复分支读首次载文后新鲜 textReadOnly，不直引 appBridge；页面 onActiveChanged 只做两步转发，动作执行在信号接线，见 ADR-080）
src/qml/typing/TypingHistoryHandler.qml     # 跟打页历史记录（Phase 4-part10：handleRecord 判定 + 两路信号，segmentNo 缺失补空后插入第 0 行、再按 maxRows 截断，插入在前截断在后，上限常量迁入组件，不直引 appBridge/historyArea；页面只做接线组件的信号接线，后台定时器守卫随接线迁入 TypingSignalConnections（part40），见 ADR-081）
src/qml/typing/TypingPaneTextHandler.qml     # 跟打页 pane 文本生命周期（Phase 4-part11：applyLoadedText / handleRetypeRequest / clearTypingPanes / setUpperTextSafe 四路编排 + 六路信号，载文落地六步顺序与清下 pane suppress 守卫逐字保留，不直引 appBridge/upperPane/lowerPane；页面只做 pane 原语执行，见 ADR-082）
src/qml/typing/TypingHubNavigator.qml        # 跟打页分片配置跳转（Phase 4-part12：openSliceConfig 两步跳转，写回缓存 hub 实例 initialSource 再 push 同一绝对 URL，Item 作用域内解析 Window.window，不直引 appBridge；页面只做调用点转发，见 ADR-083）
src/qml/typing/TypingSliceStatus.qml         # 跟打页分片状态同步与切分（Phase 4-part12：sliceStatusText/sliceCriteriaText 属性 + sync 成对同步 + primaryText/secondaryText 派生切分，按 "  |  " 切分，不直引 appBridge；页面只做同步输入供给与派生属性绑定，见 ADR-083）
src/qml/typing/TypingZitiHint.qml            # 跟打页字帖提示（Phase 4-part13：currentHint 属性 + refresh 字帖刷新，开关守卫/光标越界取字/查帖回调随调用以函数参数传入，不直引 appBridge；页面具名函数区清零，见 ADR-084）
src/qml/typing/TypingToolRequests.qml        # 跟打页工具栏请求转发（Phase 4-part13：内部 Connections 以 toolLine 为 target、active 为开关，六路请求转发信号，不直引 appBridge；页面只做信号动作执行，requestAiText 仍由 ToolLine 实例直调，见 ADR-084）
src/qml/typing/TypingBridgeSync.qml          # 跟打页桥接同步接线（Phase 4-part14：LowerPane 焦点同步与分片状态同步两处 Connections，守卫各不相同不可合并——焦点同步守卫 active，分片状态同步只守卫 bridge 非空；三路 *Requested 信号，不直引 appBridge；页面只做信号动作执行，见 ADR-085）
src/qml/typing/TypingCursorSync.qml          # 跟打页光标/字帖同步（Phase 4-part15：光标位置变化与字帖状态变化两路原体逐字相同，合并为一路 zitiRefreshRequested 信号，守卫 active，刷新输入由页面接线现取，不直引 appBridge；页面刷新调用点 3 → 2，见 ADR-086）
src/qml/typing/TypingSignalConnections.qml   # 跟打页信号接线收尾（Phase 4-part40：页面最后两处内联 Connections 整体迁入，载文六路无开关始终处理、结束/历史两路守卫 active，两块守卫不可合并，八路只发转发信号，不直引 appBridge；至此页面不再持有 Connections 本体，见 ADR-111）
src/qml/typing/TypingMainLayout.qml          # 跟打页主布局（Phase 4-part41：页面最后的内联 ColumnLayout 整体迁入，根为 Item、内层 ColumnLayout 撑满父项；字体/状态/字帖/分片/合计输入由页面供给，四路动作只发信号，toolLine/upperPane/lowerPane/historyArea 以别名转发供页面其余接线原名直引；同名实例绑定须显写布局实例以避自命名绑定环；至此页面不再持有布局本体，516 行 → 425 行只留实例与接线，见 ADR-112；ADR-451 I10 起新增 loadErrorText 输入与 loadErrorRetryRequested 信号，工具栏下接 TypingLoadErrorBar 持久错误行；ADR-452 I18b 起新增 focusAccentColor 输入（页面以主题主色供给）与拖动柄键盘等价（进 Tab 链 + 上下键按行高调高度 + 3px 主色焦点环）；ADR-458 I18b 起 Shift 按住时步长 ×5；ADR-804 起拖动柄 Splitter 读屏名/高度描述 + 键盘调高播报，upperPaneHeightDescription 为描述单一事实源）
src/qml/typing/TypingLoadErrorBar.qml        # 跟打页载文失败持久错误行（ADR-451 I10：红字错误信息 +「重试」按钮的卡片行，errorText 为空时不占位；只负责展示与发 retryRequested 信号，不直引 appBridge；重试按失败 kind 分发在页面接线）
```

### 配置字段

见 [config.md](reference/config.md)（v2 schema：`schema_version=2`，`ott` / `update` / `source_repos` 等顶级段）。订阅列表 `source_repos` 的字段见 `source_repos` 子字段表。

### 客户端约束

- 订阅 manifest 拉取与联邦聚合均走 Worker（不阻塞 UI）
- 离线时返回缓存 manifest（无视 TTL 兜底）
- 签名（裸 Ed25519，minisign 已移除）+ TOFU 已实现（ADR-011 Phase 2.3）：`trust_state` 门控 L3 执行，签名是 L3 的执行门槛而非徽章；L0/L1/L2 签名仍仅作信任信号；验签与 snapshot 链以**网络原始字节**为口径（归一化重构会改变 canonical 字节）；先验签后落盘——pending（首次/公钥变更/撤销）期间拒绝替换缓存，TOFU 未确认内容不服务；revocations 仅签名验证通过的 manifest 应用
- authority 冲突时按 repo 分组并列展示，由用户选择

### L1 规则（ott-rule）URL 约束

- 仅接受公网 `http://` / `https://`；`file:`、环回、私有/保留地址（含编码、进制数值 IP、IPv4 映射 IPv6、link-local）一律拒绝
- 非 80/443 端口、DNS 解析失败（离线/内网解析）拒绝——规则源必须解析到公网 IP 才能请求
- HTTP 请求做 DNS pin（IP 直连 + 原 Host 头）；HTTPS 不 pin（TLS 证书按域名校验，内网 IP 无合法证书，天然防 rebinding）
- 全部 httpx.Client 显式 `follow_redirects=False`，重定向由抓取单点受控跟随（ADR-665：最多 5 跳、不降级、不跳私网字面量、跨 origin 剥敏感头；规则 fetch 每跳重新 DNS 校验 + pin）

### L1 规则 schema v2（Phase 1.3）

规则可选用 v2 字段（设计见 `docs/designs/ott-dsl.md`）：

- `steps`：DSL 顺序管道（`ott_dsl.py` 45 原语白名单求值器），前步输出作为后步首参，`{"ref": "body"}` 引用 `request.body` 字面量；末步输出作为 POST 请求体
- `request.body`：无 `steps` 时为字面量；有 `steps` 时经管道构造。body 类型规范化：str/bytes 直传、dict/list → JSON 序列化、int/bool 字符串化、其余类型规则拒绝
- `permissions.network`：域名白名单（子域匹配），**声明时生效**——URL 不在白名单内 → 整条规则拒绝；未声明回退 `validate_url` 基线
- `rights.min_api_level`：客户端 API level（`OttRuleInterpreter(api_level=...)`，生产经 `CLIENT_API_LEVEL`）低于声明值 → 规则标记不兼容跳过
- `request.headers`：`Content-Type` 等 HTTP 头必须由规则显式声明（`httpx content=` 不自动添加 JSON 头）
- 校验拒绝：`transform` 与 `steps` 并存、未知原语、steps 超限（`MAX_STEPS`/`MAX_CALLS`/1MB 值）→ 整条规则跳过
- 引擎约束：单值 ≤1MB、深度 ≤32、调用 ≤1000、步数 ≤8、步间数据 ≤2MB；正则原语复用 0.B1 子进程方案

---

## OTA 更新（ADR-014）

> 决策依据：ADR-014（`docs/decisions/014-ota-update-check-and-mirror-download.md`）。

### 架构定位

| 组件 | 位置 | 职责 |
|:---|:---|:---|
| `APP_VERSION` | `src/backend/version.py` | 运行时版本单一事实源（Nuitka 产物内不可读 pyproject.toml） |
| `UpdateChecker` | `integration/update_checker.py` | 使用共享 `SmartRouteSelector` 的 GitHub API → 已验签 `version.json` 降级链 + 镜像下载 + sha256 校验；无路由器时兼容固定候选顺序；降级链目标测试 `tests/test_update_checker.py`（ADR-520，19 则：逐级回退×10、路由器容错×3、API→manifest sha256 补齐×4、资产过滤×2；ADR-521，20 则：下载失败分支与边界×14、下载候选构造×6；ADR-522，16 则：真实 httpx 路径×5、API tag 处理与版本判定×6、资产解析×2、验签拒绝分支×3）；ADR-528，6 则：无路由器 API 镜像按声明顺序固定启用×5、非字符串 body→`release_notes` 为空×1；3 则旧测试调用序按新语义更新；`manifest_urls=[]` 显式禁用 manifest 链（`None` 才用默认链，ADR-520 修掉 `or` 掩盖）；`download_mirrors=[]` 则用默认内置链（`or` 是有意的，与 manifest 侧禁用语义不同，ADR-521 锁定）；API 首候选报“版本不新”即返回、不续试下一候选，由 `check_for_update` 降级 manifest 链（ADR-522 锁定）；结果 DTO `UpdateInfo` 在 `models/dto/update_info.py`（本模块重导出，ADR-491）；版本比较单点 `utils/version_compare.py`（parse/compare/gt，客户端与发布侧清单单调守卫 `scripts/guard_manifest_publish.py` 共用，ADR-737）；ADR-702：版本解析只认 ASCII 数字、巨型段钳制、prerelease 数值免 int() 精确比较，资产清洗单点（名称/URL/条数/发布说明有界），直链路径段引用 |
| `UpdateWorker` | `workers/update_worker.py` | 后台异步检查（节流 + 静默失败） |
| `UpdateAdapter` | `presentation/adapters/update_adapter.py` | 平台资产匹配、下载解压、调用 updater 脚本；Bridge 信号代理；下载编排侧目标测试 `tests/test_update_adapter.py`（ADR-523，71 则：版本解析×8、sha256 取值×4、候选构造×3、重试编排×6、安装编排×9、进度回调×9、解压安全×13、updater 调用×10、版本回退与检查流×9） |
| `updater.sh` / `updater.bat` | `resources/updater/` | 平台替换/重启小工具 |
| `scripts/gen_version_manifest.py` | `scripts/` | CI 生成并签名 `version.json`（tag / assets / sha256 / Ed25519）；目标测试 `tests/test_gen_version_manifest.py`（ADR-519，35 则：生成侧 + 子进程生成→真实 UpdateChecker 验签端到端 + CI 接线锁定）；`--out` 默认 `None`，`UPDATE_OUT` 环境回退才生效（ADR-519 修掉 argparse 默认值掩盖）；写盘走 atomic_write 原子写（ADR-658） |
| `build-release.yml` `assert-version` | `.github/workflows/` | 发布 tag / pyproject / `APP_VERSION` 一致性断言；三 build job 与 release job 全部 `needs` 它、抓取为空显式失败（ADR-731：此前无人 needs，版本不一致照样打包发布） |

### 配置字段

`update` 段：`enabled` / `auto_check` / `check_interval_hours` / `channel` / `mirrors`（详见 [config.md](reference/config.md)）。

### 客户端约束

- 更新检查/下载均走 Worker（不阻塞 UI）；自动检查失败静默
- 下载按「直链 + `update.mirrors` 镜像」逐个尝试，**每个下载必须 sha256 校验**，失败立即丢弃换下一个源
- 安装用原子目录切换（新目录就绪 → 改名切换 → 失败回滚保留旧目录）；每次全量归档，不做差分更新

---

## 分发打包（ADR-118）

> 决策依据：ADR-118（`docs/decisions/118-phase4-distribution-slimming-subset-fonts.md`）。

| 项目 | 位置 / 做法 |
|:---|:---|
| 打包 workflow | `.github/workflows/build-release.yml` 三任务（Linux / Windows / macOS），Nuitka 数据包含项三任务一致，统一排除 Qt 翻译与 WebEngine；产物验收查可执行本体 + WebEngine 混入即失败、artifact/Release 缺文件报错、全 job timeout、顶层只读权限仅 release 可写、安装全钉版（ADR-731 workflow 假成功收口，守卫 `tests/test_adr731_workflow_false_success.py`）；三 workflow 共 41 处 `uses:` 全部 SHA 钉版 + semver 注释、Dependabot 每周查 github-actions 更新（ADR-732，守卫 `tests/test_adr732_actions_sha_pinning.py`） |
| 发版字体 | 只发子集字体 `resources/fonts/*-subset.ttf`（GB2312 + ASCII + 标点，合计约 1.3 MiB）；全量字体保留在仓库内作为子集源，不进包 |
| 清单清查 | `scripts/packaging_inventory.py`（纯标准库）：展开 workflow 包含项求和、报告缺失项与跨任务漂移、列出 `resources/` 未进包文件 |
| worker 子进程 | 打包形态 `sys.executable` 是应用二进制，worker（正则/L3 runner/seccomp 探测）经 `integration/worker_command.py` 单点构造命令、main.py 导入 Qt 前按 `--typetype-worker=<kind>` 分发；开发形态仍走脚本路径（ADR-652）。打包判定单点 `utils/packaging.py:is_compiled`（`__compiled__` 或 `sys.frozen`），worker 与 OTA 更新（安装目录定位）共用（ADR-654）；打包资源根单点 `utils/packaging.py:resource_path`（exe 目录 / macOS Contents/Resources / .app / 开发仓根按存在性选），播种、内置 ott-repo、字体、QML 入口、Qt 文本加载、updater 脚本共用（ADR-655） |
| OTA 归档解压 | `UpdateAdapter._extract_archive` 先全量校验全部成员（路径/类型/重复与大小写碰撞/Windows 保留名与 ADS）再解压；zip 恢复 Unix 权限位（剥 setuid 与组/其他写）、tar 显式 `filter="data"`（ADR-654）；资源上限成员数 32768/单成员 2 GiB/总量 4 GiB/深度 64/段长 255 字节，zip 先读 EOCD 预检成员数、tar 流式 `next()` 逐个入账超限即停、碰撞校验线性化，下载临时目录解压后删、失败时下载与 stage 双删（ADR-668） |
| 清单门禁 | `tests/test_packaging_inventory.py`、`tests/test_packaging_fonts.py`：发版字体只能是子集、未进包文件只能是两份全量子集源、代码 / QML / workflow 不得引用全量字体文件名 |

注意：子集文件虽然后缀是 `.ttf`，实际是 WOFF2 容器，Qt 实测可加载，
族名与全量一致；练单词库与字提表中超出 GB2312 的字符在子集发版下
走 Qt 回退字体，与 2026-03 至 05 发版行为一致。

---

## ADR 索引生成器（ADR-479/480）

> 决策依据：ADR-479（索引行逐字取文件 H1 的口径）与 ADR-480（生成器入仓 + 门禁）。

| 项目 | 位置 / 做法 |
|:---|:---|
| 生成器 | `scripts/regen_adr_index.py`（纯标准库依赖，写盘走 atomic_write 原子写，ADR-658）：从各 ADR 文件头机械生成 `docs/decisions/README.md` 索引表 |
| 口径 | 索引行 = 文件 H1 逐字（含反引号代码段），不做摘要、不手改；编号/日期/状态与文件头一致；编号须连续 001..N |
| 仓根推导 | 脚本从自身位置推导（`scripts/` 的父目录），不依赖 cwd；`--repo` 可显式覆盖（测试合成仓用） |
| 新鲜度标记 | `--apply` 重写 README 顶部的 `最后验证` 为当天日期（UTC+8，与项目 CST 记日期惯例一致） |
| CI 门禁 | `.github/workflows/ci.yml` 的 `docs-index` job：`python3 scripts/regen_adr_index.py --check`（push 到 main/develop/dev/overhaul、PR 到 main/develop/dev/overhaul 时跑；见 ADR-481） |
| 本地门禁 | `scripts/verify-framework.sh` 阶段 6：同一条 `--check`，失败记 1 错误 |
| 契约测试 | `tests/test_adr480_adr_index_generator.py`：三种状态口径解析、漂移检出与修复、编号连续性、CI/本地门禁在位 |

注意：`dev/overhaul` 是唯一开发分支，CI（`ci.yml` 与 `multi-platform-tests.yml`）在 push / PR 到 main、develop、dev/overhaul 时都跑（见 ADR-481）；本地门禁仍靠 `verify-framework.sh` 与提交前的 `--check`。改标题只改 ADR 文件本身，改后重跑生成器 `--apply`，不要手改索引行。

---

## 后续方向

| 优先级 | 方向 |
|:--- |:---|
| 高 | 基于薄弱字自动生成练习材料（后端链路见 ADR-120，QML 入口与载入跟打见 ADR-121，已端到端落地；生成参数可调面板见 ADR-122；生成参数持久化见 ADR-124；按错误率加权遍数见 ADR-128；逐字明细见 ADR-129；Phase 5 已收口完成，见 ADR-130） |
| 中 | 远端同步字符统计 / AI Typing Coach（离线快照载体见 ADR-131：导出 / 导入 / 合并已落地；增量快照见 ADR-132：脏行导出与水位推进已落地；导入安全网见 ADR-133：干跑预览 / 导入前备份 / 全量恢复已落地；Phase 6 已收口完成，见 ADR-134；QML 入口见 ADR-135：设置页快照导出 / 导入已落地；增量导出两段提交见 ADR-136：写盘成功后才推进水位，写盘失败增量不丢；恢复 QML 入口见 ADR-137：预览删除清单 + 确认对话框 + 恢复前备份，设置页快照同步至此完整；Phase 7 已收口完成，见 ADR-138；Phase 8-part1 本地学习分析报告已落地（领域 + Service + CLI，见 ADR-139）；Phase 8-part2 报告 QML 入口已落地（设置页展示，见 ADR-140，导出仍走 CLI）；Phase 8-part3 报告参数面板已落地（榜单字数 / 最低次数 SpinBox，见 ADR-150）；Phase 8-part4 报告 QML 导出已落地（设置页导出按钮 + 系统保存对话框，见 ADR-151）；Phase 8 已收口完成，见 ADR-152；Phase 9-part1 日粒度字符统计记录已落地（实体 + 日协议 + 加法合并日表 + Service 跟随 flush + 按天汇总 + CLI daily，见 ADR-153）；Phase 9-part2 按日趋势 QML 展示已落地（Adapter 最近 N 天 + Bridge 槽 + 设置页趋势卡片与展示区，见 ADR-154）；Phase 9-part3 按日单字榜单已落地（纯领域按日榜单 + Service + CLI daily-ranking + 设置页今日榜单卡片，见 ADR-155）；Phase 9-part4 按日趋势与按日榜单设置页导出已落地（Adapter 导出 + Bridge 对话框槽 + 设置页两卡导出按钮，见 ADR-156）；Phase 9 已收口完成，见 ADR-157；趋势折线图已落地（Phase 10-part1，见 ADR-158），按日质量趋势分图已落地（Phase 10-part2，见 ADR-159），按日单字榜单柱状图已落地（Phase 10-part3，见 ADR-160），Phase 10 已收口完成，见 ADR-161；按日明细离线传输已落地（Phase 11-part1，见 ADR-162）；按日明细设置页入口已落地（Phase 11-part2，见 ADR-163），Phase 11 已收口完成，见 ADR-164；按日明细导出区间账本已落地（Phase 12-part1，见 ADR-165：本机守卫，非水位同步）；按日明细守卫导出设置页入口已落地（Phase 12-part2，见 ADR-166），Phase 12 已收口完成，见 ADR-167；导出区间账本列表设置页入口已落地（Phase 13-part1，见 ADR-168：只读查看，完整指纹仍走 CLI）；Phase 13 已收口完成，见 ADR-169；指定日期按日单字榜单设置页入口已落地（Phase 14-part1，见 ADR-170：日期框 + 指定日查看 / 导出，今日按钮原样保留）；按日趋势截止日设置页入口已落地（Phase 14-part2，见 ADR-171）；Phase 14 已收口完成，见 ADR-172；账本完整指纹查看与账本导出已落地（Phase 15-part1，见 ADR-173）；Phase 15 已收口完成，见 ADR-174；按日明细导入回执设置页入口已落地（Phase 16-part1，见 ADR-175：只读查看）；Phase 16 已收口完成，见 ADR-176；按日明细导入回执完整指纹查看与回执导出已落地（Phase 17-part1，见 ADR-177）；Phase 17 已收口完成，见 ADR-178；按日链路已总收口完成，见 ADR-179；CLI 按日审计视图已补齐（新增 daily-import-receipts、daily-export-ledger 加 --out，见 ADR-180）；Phase 19 已收口完成，见 ADR-181；CLI 导入/恢复前备份与按日区间恢复已落地（Phase 20-part1，见 ADR-182：restore / daily-import 加 --backup-to、新增 daily-restore）；Phase 20 已收口完成，见 ADR-183；Phase 21-part1：按日明细恢复设置页入口已落地（见 ADR-184）；Phase 21 已收口完成（见 ADR-185）；Phase 22-part1：跨仓 schema 对齐恢复已落地（协议仓 spec/ 拆分后的 schema 路径修复 + hub 构建产物实测，见 ADR-186）；Phase 22 已收口完成（见 ADR-187）；Phase 23-part1：按日明细导入区间重叠预警已落地（回执同事务记实际行区间 + 旧库幂等迁移补列 + 预览/干跑非阻塞重叠提示 + 设置页确认框预警行，见 ADR-188；仍非多设备水位同步）；Phase 23 已收口完成（见 ADR-189）；Phase 24-part1：按日明细区间删除已落地（Service 预览 / 删除 + CLI daily-delete，见 ADR-190；删除只改日行、回执与账本不动）；Phase 24-part2：按日明细删除设置页入口已落地（见 ADR-191：删除卡起止日期框 + 预览 + 确认对话框，删前备份链经传输卡导出与恢复卡写回）；Phase 24 已收口完成（见 ADR-192）；Phase 25-part1：按日明细区间汇总已落地（纯领域 build_daily_range_summary + Service daily_range_summary + CLI daily-summary，见 ADR-193：区间总量 / 覆盖天数 / 跨日去重字数，只读不记账）；Phase 25-part2：按日明细区间汇总设置页入口已落地（见 ADR-194：删除卡后新增区间汇总卡，起止日期框 + 查看按钮 + 汇总展示行 + 状态行，只读不记账）；Phase 25 已收口完成（见 ADR-195）；Phase 26-part1：按日明细区间汇总设置页导出已落地（见 ADR-196：区间汇总卡新增导出按钮，导出时重新聚合，与 CLI daily-summary --out 同口径，只读不记账，失败不清空已展示汇总）；Phase 26 已收口完成（见 ADR-197：查看 + 导出双入口门禁锁死，导出即重新聚合）；Phase 27-part1：按日明细区间单字榜单已落地（见 ADR-198：跨日加法聚合 + 三榜分桶 + Service + CLI daily-range-ranking，只读不记账，QML 入口属 part2 候选）；Phase 27-part2：按日明细区间单字榜单设置页入口已落地（见 ADR-199：区间汇总卡后新增区间榜单卡，起止日期框 + 榜单字数 / 最低次数 SpinBox + 查看 / 导出按钮 + Phase 10 柱状图三张与文本明细，只读不记账，导出时重新聚合，失败不清空已展示榜单）；Phase 27 已收口完成（见 ADR-200：领域 + Service + CLI + QML 四路同口径门禁锁死，查看 + 导出双入口完整）；Phase 28-part1：按日明细双区间对比已落地（见 ADR-201：两区间汇总同口径 + 总量差 + 逐字错误率变化榜 + Service + CLI daily-range-comparison，只读不记账，QML 入口属 part2 候选）；Phase 28-part2：按日明细双区间对比设置页入口已落地（见 ADR-202：区间榜单卡后新增区间对比卡，基准 + 对比起止日期框 + 榜单字数 / 最低次数 SpinBox + 查看 / 导出按钮 + 两区间汇总与总量差及变化榜文本明细，变化榜不画柱状图——带符号百分点差值与 0 基线纵轴不兼容且单柱丢两端点，只读不记账，导出时重新聚合，失败不清空已展示对比）；Phase 28 已收口完成（见 ADR-203：领域 + Service + CLI + QML 四路同口径门禁锁死，查看 + 导出双入口完整）；Phase 29-part1：按日明细单字历史轨迹已落地（见 ADR-204：逐日连续展开含无记录占位天 + 区间聚合 + Service + CLI daily-char-history，只读不记账，QML 入口属 part2 候选）；Phase 29-part2：按日明细单字历史轨迹设置页入口已落地（见 ADR-205：区间对比卡后新增单字轨迹卡，单字输入框 + 起止日期框 + 查看 / 导出按钮 + 区间汇总行与逐日文本明细，展示区不画折线图——占位天画法未定，文本明细不丢 hasRecord 语义，只读不记账，导出时重新聚合，失败不清空已展示轨迹）；Phase 29 已收口完成（见 ADR-206：领域 + Service + CLI + QML 四路同口径门禁锁死，查看 + 导出双入口完整，占位天折线画法当时未定故当时不画图）；Phase 30-part1：单字历史轨迹错误率折线图已落地（见 ADR-207：断点语义，无记录天不画点、不连线、不补零，孤立单日只画点，错误率单线）；Phase 30 已收口完成（见 ADR-208：领域 + Service + CLI + QML 四路同口径门禁锁死，断点分段、错误率单线、轴顶不超 100%、横轴自然日历下标、Loaded 设 series / Failed 清空 / 导出不碰已展示图）；Phase 31-part1：单字历史轨迹平均耗时 / 击键数分图已落地（见 ADR-209：新增通用量纲分图组件，同断点语义，平均耗时主色轴底 10ms、击键数成功色轴底 10 次，各 1.15 裕度，分图不合图，错误率图之后、文本明细之前，同门控同一 series，后端一行未动）；Phase 31 已收口完成（见 ADR-210：领域 + Service + CLI + QML 四路同口径门禁锁死，三图断点分段、量纲各一轴、Loaded 设 series / Failed 清空 / 导出不碰已展示图）；Phase 32-part1：按日明细双区间对比变化发散图已落地（见 ADR-211：零线居中、进步向左成功色、退步向右警示色，单行文本同时给出两端错误率与差值，高度随行数算出，后端一行未动）；Phase 32 已收口完成（见 ADR-212：领域 + Service + CLI + QML 四路同口径门禁锁死，发散图合并排序、对称轴、随行数高度、Loaded 设两榜 / Failed 清空 / 导出不碰已展示图）；Phase 33-part1：单字历史轨迹耗时区间图已落地（见 ADR-213：新增三线同轴毫秒区间图组件，最快 / 平均 / 最慢三线，minMs 为 0 的天最快线断开（哨兵表示当日无正确击键，不是 0ms），轴底 10ms、1.15 裕度，文本明细之后、同门控同一 series，后端一行未动）；Phase 33 已收口完成（见 ADR-214：领域 + Service + CLI + QML 四路同口径门禁锁死，四图断点分段、区间三线同轴毫秒、min 哨兵断线、Loaded 设 series / Failed 清空 / 导出不碰已展示图）；Phase 34-part1：单字历史轨迹错误字数折线图已落地（见 ADR-215：新增错误字数单线组件，警示色，轴底 5 字、1.15 裕度、刻度取整、无 100 上限，同断点语义，展示区最前、错误率图之前，同门控同一 series，后端一行未动）；Phase 34 已收口完成（见 ADR-216：领域 + Service + CLI + QML 四路同口径门禁锁死，五图断点分段、同错误率不同错误量的两天在错误字数图上不再同高、错误字数轴底 5 字刻度取整无上限、Loaded 设 series / Failed 清空 / 导出不碰已展示图）；Phase 35-part1：单字历史轨迹正确字数折线图已落地（见 ADR-217：新增正确字数单线组件，成功色，轴底 5 字、1.15 裕度、刻度取整、无 100 上限，同断点语义，展示区最前、错误字数图之前，同门控同一 series，后端一行未动，正确字数由 QML 侧 charCount − errorCharCount 精确派生；Phase 34 两处五图全局计数快照因图集有意扩为六张而同步更新为 6）；Phase 35 已收口完成（见 ADR-218：领域 + Service + CLI + QML 四路同口径门禁锁死，六图断点分段、同击键数不同正确量的两天在正确字数图上不再同高、正确字数轴底 5 字刻度取整无上限、Loaded 设 series / Failed 清空 / 导出不碰已展示图）；Phase 36-part1：单字历史轨迹当日总耗时折线图已落地（见 ADR-219：单日项新增 totalMs（当日原值加总，1 位小数，非平均值反推）、区间 totals 新增 total_ms，新增总耗时单线组件，主色，轴底 10ms、1.15 裕度、刻度一位小数，同断点语义，耗时区间图之后、同门控同一 series，六图相对顺序与区块计数原样不动）；Phase 36 已收口完成（见 ADR-220：领域 + Service + CLI + QML 四路同口径门禁锁死，七图断点分段、同平均耗时不同总投入的两天在总耗时图上不再同高、总耗时轴底 10ms 刻度一位小数无上限、Loaded 设 series / Failed 清空 / 导出不碰已展示图）；Phase 37-part1：按日趋势不同字数分图已落地（见 ADR-221：通用单指标组件加 distinct_chars 分支，不同字数单线、成功色、轴底 5 字、1.15 裕度、刻度取整，平均耗时图之后、文本明细之前，同门控同一 days 列表，后端一行未动，Phase 10 两处两张分图计数快照因图集有意扩为三张而同步更新为 3）；Phase 37 已收口完成（见 ADR-222：领域 + Service + Adapter + QML 四路同口径门禁锁死，四图同门控同一 days 列表、同顺序、同高度，查看 → 导出往返同源，同击键总量不同广度的两天在不同字数图上不再同高、缺失天不进图不补 0、空区间只显示占位、Loaded 设 days / Failed 清空 / 导出不碰已展示图）；Phase 38-part1：按日趋势当日总耗时分图已落地（见 ADR-223：build_daily_totals 单日项新增 total_ms（当日原值加总，1 位小数，非平均值反推），通用单指标组件加 total_ms 分支（当日总耗时单线、主色、轴底 10ms、1.15 裕度、刻度一位小数），不同字数图之后、文本明细之前，同门控同一 days 列表，Phase 10 / Phase 37 四处三张分图计数快照因图集有意扩为四张而同步更新为 4）；Phase 38 已收口完成（见 ADR-224：领域 + Service + Adapter + QML 四路同口径门禁锁死，五图同门控同一 days 列表、同顺序、同高度，查看 → 导出往返同源，同均速不同总投入的两天在总耗时图上不再同高、缺失天不进图不补 0、空区间只显示占位、Loaded 设 days / Failed 清空 / 导出不碰已展示图）；Phase 39-part1：按日明细区间汇总总耗时字段已落地（见 ADR-225：build_daily_range_summary 新增 total_ms 原值加总 1 位小数、Adapter 导出校验纳管、设置页区间汇总展示行追加总耗时，CLI daily-summary 与查看 / 导出自动同口径；区间榜单 / 对比 totals 本轮不动，属后续候选）；Phase 39 已收口完成（见 ADR-226：领域 + Service + CLI + Adapter + QML 五路同口径门禁锁死，同均速不同总投入的两区间在总耗时上不再同高、原值加总 1 位小数非平均值反推、区间外行不计入、空区间 0.0、查看 → 导出往返同源、损坏汇总导出失败零写盘、展示行十一项顺序不动、榜单 / 对比 totals 原样不动——该“不动”属 Phase 39 收口时的状态，Phase 40-part1 起已跟随下发 total_ms，见 ADR-227）；Phase 40-part1：按日明细区间榜单与双区间对比总耗时字段已落地（见 ADR-227：榜单 totals 直取区间汇总已取整 1 位的原值加总，对比 totals_delta 为未舍入原值之差再取整 1 位、可为负，Adapter 两路导出校验纳管，设置页榜单行、对比基准 / 对比行与总量差行末尾追加总耗时，CLI daily-range-ranking / daily-range-comparison 自动同口径；Phase 27 / 28 / 39 收口断言同步演进为六项）；Phase 40 已收口完成（见 ADR-228：领域 + Service + CLI + Adapter + QML 五路同口径门禁锁死，同均速不同总投入的两区间在榜单总耗时上不再同高、在对比总耗时差上不再为 0 且带符号、未舍入差再取整、空区间 0.0、区间外行不计入、totals 不受 min_count 影响、查看 → 导出往返同源、损坏载体导出失败零写盘、展示行既有顺序不动只追加总耗时）；Phase 41-part1：按日单字榜单总耗时字段已落地（见 ADR-229：单日榜单 totals 新增 total_ms 原值加总 1 位小数、不由 avg_ms 反推，Adapter 单日榜单导出校验纳管，设置页单日榜单展示行末尾追加总耗时，CLI daily-ranking 自动同口径；Phase 9-part1 与 Phase 9 收口全等断言同步演进为六项；至此按日链路全部 totals 口径均已下发 total_ms）；Phase 41 已收口完成（见 ADR-230：领域 + Service + CLI + Adapter + QML 五路同口径门禁锁死，同均速不同总投入的两天在单日榜单总耗时上不再同高、原值加总 1 位小数非平均值反推、空日 0.0、他日行不计入、totals 不受 min_count 影响、查看 → 导出往返同源、损坏载体导出失败零写盘、展示行既有顺序不动只追加总耗时）；Phase 42-part1：累计学习分析报告总耗时字段已落地（见 ADR-231：报告 totals 新增 total_ms 原值加总 1 位小数、不由 avg_ms 反推，Adapter 报告导出校验纳管，设置页报告总量行末尾追加总耗时，CLI report 自动同口径；按日链路之外累计报告 totals 至此亦下发 total_ms）；Phase 42 已收口完成（见 ADR-232：领域 + Service + CLI + Adapter + QML 五路同口径门禁锁死，同均速不同总投入的两库在报告总耗时上不再同高、原值加总 1 位小数非平均值反推、空库 0.0、totals 不受 min_count 影响、查看 → 导出往返同源、损坏载体导出失败零写盘、展示行既有顺序不动只追加总耗时）；Phase 43-part1：区间单字榜单条目总耗时字段已落地（见 ADR-233：三榜条目新增 totalMs 原值加总 1 位小数、不由 avgMs 反推，Adapter 区间榜单导出校验纳管条目 totalMs，设置页区间榜单三档文本行末尾追加条目总耗时，CLI daily-range-ranking 自动同口径；区间榜单 totals 与条目至此均已下发总耗时）；Phase 43 已收口完成（见 ADR-234：领域 + Service + CLI + Adapter + QML 五路同口径门禁锁死，同均速不同总投入的两字在条目总耗时上不再同高、原值加总 1 位小数非平均值反推、三榜条目键集恰六项且不含单日极值、空区间三榜为空、totals 不受 min_count 影响、区间外行不计入、查看 → 导出往返同源、损坏条目导出失败零写盘、展示行既有顺序不动只追加总耗时）；Phase 44-part1：双区间对比条目两端总耗时字段已落地（见 ADR-235：两榜条目新增 baseTotalMs / compareTotalMs 原值加总 1 位小数、不由 avgMs 反推，Adapter 对比导出校验纳管两端总耗时，设置页变化榜文本行末尾追加两端总耗时，CLI daily-range-comparison 自动同口径，不新增 deltaTotalMs；对比 totals 与条目至此均已下发总耗时）；Phase 44 已收口完成（见 ADR-236：领域 + Service + CLI + Adapter + QML 五路同口径门禁锁死，同均速不同总投入的两端在条目总耗时上不再同高、原值加总 1 位小数非平均值反推、两榜条目键集恰十一项且不含条目总耗时差、空区间两榜为空、totals 不受 min_count 影响、区间外行不计入、单侧字不进榜、查看 → 导出往返同源、损坏条目导出失败零写盘、展示行既有顺序不动只追加两端总耗时、发散图只读错误率）；Phase 45-part1：实体级 to_dict() 总耗时字段已落地（见 ADR-237：CharStat / DailyCharStat.to_dict() 各新增 totalMs 原值取整 1 位、不由 avgMs 反推，累计报告与单日榜单三榜条目随之同口径，Adapter 两路导出校验纳管条目 totalMs，设置页两卡三档文本行末尾追加条目总耗时，CLI report / daily-ranking 自动同口径；快照与明细载体继续用原始字段往返，行为不动；薄弱字页本轮不动）；Phase 45 已收口完成（见 ADR-238：实体 + 报告 + 榜单 + Service + CLI + Adapter + QML 七路同口径门禁锁死，两实体键集各恰九项、原值取整 1 位非平均值反推、查看 → 导出往返同源、损坏条目导出失败零写盘、展示行既有顺序不动只追加条目总耗时、快照与明细载体仍用原始字段往返精确、报告卡与榜单卡失败语义如实区分）；Phase 46-part1：薄弱字卡片总耗时展示已落地（见 ADR-239：Worker 载体 Phase 45 已含 totalMs，本轮只补展示——卡片新增 totalMs 属性、第二行错误率之后显示“总耗时 %1 ms”（缺失以 0 兜底），页面委托补 model.totalMs 接线，后端零改动，卡片高 72 与首行、进度条、排序、权重均不动，页面注释合并一行后仍为 100 行预算内）；Phase 46 已收口完成（见 ADR-240：Worker 载体、卡片展示与页面接线三路同口径门禁锁死，九项载体键集与原值取整口径、卡片七属性与第二行位置、页面 100 行与委托接线顺序、模型载入与练习接线原样不动）；Phase 47-part1：单字逐日轨迹文本明细总耗时展示已落地（见 ADR-241：series 单日项 Phase 36 已含 totalMs，本轮只补文本明细——有记录天行末追加总耗时，缺失以 0 兜底，无记录天仍为“无记录”，后端零改动，折线图与区间图、汇总行、导出均不动）；Phase 47 已收口完成（见 ADR-242：载体、文本明细与卡片描述三路同口径门禁锁死，series 九项键集与原值取整口径、有记录天行末总耗时与缺失兜底、无记录天不画总耗时、文本函数不画图不导出、导出账本入口原样不动）；Phase 48-part1：单字逐日轨迹汇总行总耗时展示已落地（见 ADR-243：totals 区间 total_ms Phase 36 已下发，本轮只补汇总行——行末追加总耗时，缺失以 0 兜底，失败分支仍清空汇总行，后端零改动，折线图与文本明细、导出均不动）；Phase 48 已收口完成（见 ADR-244：载体、汇总行与卡片描述三路同口径门禁锁死，totals 五项键集与原值取整口径、汇总行十三项与缺失兜底、失败分支清空不画假汇总、文本明细原样不动、汇总行函数不画图不导出）；Phase 49-part1：每日趋势文本明细逐日行总耗时展示已落地（见 ADR-245：days 单日项 Phase 38 已含 total_ms，本轮只补文本明细——每行末追加总耗时，缺失以 0 兜底，空区间占位文案不动，后端零改动，折线图与分图、导出均不动）；Phase 49 已收口完成（见 ADR-246：载体、文本明细与卡片描述三路同口径门禁锁死，days 七项键集与原值取整口径、文本行五项顺序不动行末追加总耗时与缺失兜底、空区间占位不动、Loaded 设 days 与文本失败分支清空 days 不画假行、文本函数不画图不导出）；Phase 50-part1：个人中心统计卡片总耗时展示已落地（见 ADR-247：历史记录单场 time 原值加总 1 位小数、不由平均速度反推，Gateway get_summary() 新增 total_time_seconds、Bridge 新增 typingHistoryTotalTimeSeconds 属性、ProfileSnapshot 同步、ProfilePage 下发、ProfileStatsCards 新增第七张卡片分档显示秒 / 分钟 / 小时，既有六卡顺序与列数判定不动，趋势图与最近成绩、导出与快照均不动）；Phase 50 已收口完成（见 ADR-248：摘要、桥接、快照、页面与卡片五路同口径门禁锁死，摘要键集恰六项且总耗时末位、同均速不同总投入的两库在总耗时卡片上不再同高、原值加总 1 位小数非平均速度反推、空库 0.0、缺失非法负值不计入、跟打结束即发摘要信号卡片随之刷新、快照活动期同步、七卡顺序固定总耗时末位、分档秒分钟小时、趋势图与最近成绩原样不动）；Phase 51-part1：个人中心最近成绩表单场耗时列已落地（见 ADR-249：记录单场 time 原值分档显示秒 / 分钟 / 小时、数值 1 位小数、缺失非法负值以 "-" 兜底，表头与行末新增耗时列，既有五列顺序与取值、行高、斑马纹、键准着色、右键复制、空态均不动，后端零改动，统计卡片与趋势图、导出与快照均不动）；Phase 51 已收口完成（见 ADR-250：载体、表头六列与行末单元格、分档三档与 "-" 兜底、行高与斑马纹与键准着色与右键复制与空态、快照下发链路、统计卡片与趋势图原样不动六路同口径门禁锁死，同速度不同耗时的两场在耗时列上不再同高、缺失非法归一化为 0.0 且负值由显示侧兜底、表头六列顺序固定耗时末位宽 70 右对齐）；Phase 52-part1：个人中心趋势图总耗时系列已落地（见 ADR-251：网关趋势四粒度逐周期新增 timeSeconds（各记录 time 原值加总，1 位小数，不由字数或平均速度反推，缺失非法负值不计入，共用 _safe_time_seconds 守卫），趋势项键集恰四项；ProfileTrendChart 新增指标切换 Segmented（字数 / 耗时，缺省字数），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式，范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 50 收口两处断言同步演进）；Phase 52 已收口完成（见 ADR-252：载体、指标切换与范围切换、横轴标签与柱宽分档与图表高度与无数据占位、快照下发链路、统计卡片与最近成绩表与设置页按日趋势原样不动八路同口径门禁锁死，同字数不同耗时的两天在耗时指标下不再同高、缺失非法负值不计入、趋势项键集恰四项、指标切换缺省字数纯展示）；Phase 53-part1：个人中心趋势图错误字数系列已落地（见 ADR-253：网关趋势四粒度逐周期新增 errorChars（各记录 wrongNum 原值相加，int，不由字数或平均速度反推，缺失非法负值由 _safe_int 钳制为 0），趋势项键集恰五项；ProfileTrendChart 指标切换补第三项错误字（字数 / 耗时 / 错误字，缺省字数），同一柱状图按指标切换绘图值 / 轴上限 /刻度格式（错误字轴底 5、刻度取整）与柱色（错误字系列用警示色 systemCriticalColor），范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52 收口断言同步演进）；Phase 53 已收口完成（见 ADR-254：载体、指标切换与范围切换、横轴标签与柱宽分档与图表高度与无数据占位、快照下发链路、统计卡片与最近成绩表与设置页按日趋势与单字轨迹错误字数图原样不动九路同口径门禁锁死，同字数同耗时不同错误量的两天在错误字指标下不再同高、缺失非法负值钳制为 0、趋势项键集恰五项、指标切换缺省字数纯展示、错误字轴底 5 刻度取整柱色警示色）；Phase 54-part1：个人中心趋势图正确字数系列已落地（见 ADR-255：网关趋势四粒度逐周期新增 correctChars（已归一的逐周期字数减错误字数，下限钳制为 0，防脏数据 wrongNum 大于 charNum，不由字数或平均速度反推，与 Phase 35 正确字数折线图同款派生口径），趋势项键集恰六项；ProfileTrendChart 指标切换补第四项正确字（字数 / 耗时 / 错误字 / 正确字，缺省字数），同一柱状图按指标切换绘图值 / 轴上限 / 刻度格式（正确字轴底 5、刻度取整）与柱色（正确字系列用成功色 systemSuccessColor），范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53 收口断言同步演进）；Phase 54 已收口完成（见 ADR-256：载体、指标切换与范围切换、横轴标签与柱宽分档与图表高度与无数据占位、快照下发链路、统计卡片与最近成绩表与设置页按日趋势与单字轨迹正确字数图与错误字数图原样不动十路同口径门禁锁死，同字数同耗时不同正确量的两天在正确字指标下不再同高、脏数据错误字大于字数时正确字钳制为 0、趋势项键集恰六项、指标切换缺省字数纯展示、正确字轴底 5 刻度取整柱色成功色）；Phase 55-part1：个人中心趋势图正确率系列已落地（见 ADR-257：网关趋势四粒度逐周期新增 accuracy（正确字数 / 字数 × 100、取整 1 位小数，无字周期 0.0），趋势项键集恰七项；ProfileTrendChart 指标切换补第五项正确率（字数 / 耗时 / 错误字 / 正确字 / 正确率，缺省字数），同一柱状图按指标切换绘图值 / 轴上限（封顶 100）/ 刻度格式（一位小数）与柱色（正确率系列用主色），范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54 收口断言同步演进）；Phase 55 已收口完成（见 ADR-258：载体、指标切换、范围切换、横轴标签、柱宽分档、图表高度、无数据占位、快照下发链路、统计卡片、最近成绩表、设置页按日趋势、单字轨迹错误率图与正确字数图原样不动十三路同口径门禁锁死，同字数不同正确率的两天在正确率指标下不再同高、脏数据错误字大于字数时正确率为 0.0、无字周期正确率为 0.0、趋势项键集恰七项、指标切换缺省字数纯展示、正确率轴封顶 100 刻度一位小数柱色主色）；Phase 56-part1：个人中心趋势图速度系列已落地（见 ADR-259：网关趋势四粒度逐周期新增 speed——周期内各场 speed 原值的均值、取整 1 位小数，无有效速度的周期 0.0，不由字数或总耗时反推，与 get_summary() 的 average_speed 同口径，趋势项键集恰八项；ProfileTrendChart 指标切换补第六项速度，缺省字数，速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动）；Phase 56 已收口完成（见 ADR-260：载体、指标切换、范围切换、横轴标签、柱宽分档、图表高度、无数据占位、快照下发链路、统计卡片、最近成绩表、设置页按日趋势、单字轨迹平均耗时图与正确字数图与错误率图原样不动十四路同口径门禁锁死，同字数同耗时不同速度的两天在速度指标下不再同高、速度为各场原值均值不由字数或总耗时反推、缺失非法负值不计入均值分母、无有效速度的周期速度为 0.0、趋势项键集恰八项、指标切换缺省字数纯展示、速度轴底 10 刻度一位小数柱色主色）；Phase 57-part1：个人中心统计卡片总错误字数展示已落地（见 ADR-261：Gateway get_summary() 新增 total_error_chars（各记录 wrongNum 原值相加，int，缺失非法负值由 _safe_int 钳制为 0，空库 0）、Bridge 新增 typingHistoryTotalErrorChars 属性、ProfileSnapshot 同步、ProfilePage 下发、ProfileStatsCards 新增第八张卡片总错误字数（总耗时之后、模型末位，整数字数、单位“字”、图标 ic_fluent_dismiss_20_regular），摘要键集恰七项且总错误字数末位，既有七卡顺序与列数判定不动；Phase 50 收口两处断言与整页卡片测试同步演进为八卡）；Phase 57 已收口完成（见 ADR-262：摘要、桥接、快照、页面与卡片五路同口径门禁锁死，摘要键集恰七项且总错误字数末位、同字数同键准不同错误总量的两库在总错误字数卡片上不再同高、原值相加 int 非字数减正确字数反推、空库 0、缺失非法负值钳制为 0、跟打结束即发摘要信号卡片随之刷新、快照活动期同步、八卡顺序固定总错误字数末位、整数字数单位“字”、趋势图与最近成绩原样不动）；Phase 58-part1：个人中心最近成绩表单场错误字数列已落地（见 ADR-263：记录单场 wrongNum 原值整数字数、单位“字”、缺失非法负值以 "-" 兜底，表头与行末新增错字列，既有六列顺序与取值、行高、斑马纹、键准着色、右键复制、空态均不动，后端零改动，统计卡片与趋势图、导出与快照均不动）；Phase 58 已收口完成（见 ADR-264：载体、表头七列与行末单元格、分档与 "-" 兜底、行高与斑马纹与键准着色与右键复制与空态、快照下发链路、统计卡片与趋势图原样不动七路同口径门禁锁死，同速度同字数同耗时不同错字数的两场在错字列上不再同高、缺失非法归一化为 0 且负值由显示侧兜底、表头七列顺序固定错字末位宽 50 右对齐）；Phase 59-part1：个人中心统计卡片总正确字数展示已落地（见 ADR-265：Gateway get_summary() 新增 total_correct_chars（各记录已归一的单场字数减错误字数，下限钳制为 0 后相加，int，空库 0）、Bridge 新增 typingHistoryTotalCorrectChars 属性、ProfileSnapshot 同步、ProfilePage 下发、ProfileStatsCards 新增第九张卡片总正确字数（总错误字数之后、模型末位，整数字数、单位“字”、图标 ic_fluent_checkmark_20_regular），摘要键集恰八项且总正确字数末位，既有八卡顺序与列数判定不动；Phase 50 / 57 收口断言与整页卡片测试同步演进为九卡）；Phase 59 已收口完成（见 ADR-266：摘要、桥接、快照、页面与卡片五路同口径门禁锁死，摘要键集恰八项且总正确字数末位、同总字数同错误总量不同正确总量的两库在总正确字数卡片上不再同高、逐场钳制相加 int 非总字数减总错误字数反推、空库 0、缺失非法负值钳制为 0、跟打结束即发摘要信号卡片随之刷新、快照活动期同步、九卡顺序固定总正确字数末位、整数字数单位“字”、趋势图与最近成绩原样不动）；Phase 60-part1：个人中心最近成绩表单场正确字数列已落地（见 ADR-267：单场正确字数由行内 charNum − wrongNum 派生、下限钳制为 0，整数字数、单位“字”、缺失非法负值以 "-" 兜底，表头与行末新增正确字列，既有七列顺序与取值、行高、斑马纹、键准着色、右键复制、空态均不动，后端零改动，统计卡片与趋势图、导出与快照均不动）；Phase 60 已收口完成（见 ADR-268：载体、表头八列与行末单元格、派生钳制与 "-" 兜底、行高与斑马纹与键准着色与右键复制与空态、快照下发链路、统计卡片与趋势图原样不动七路同口径门禁锁死，同字数不同错字数的两场在正确字列上不再同高、单场正确字数行内派生下限钳制为 0 非总字数减总错误字数反推、缺失非法归一化为 0 且负值由显示侧兜底、表头八列顺序固定正确字末位宽 50 右对齐）；Phase 61-part1：个人中心趋势图场次系列已落地（见 ADR-269：网关趋势四粒度逐周期新增 sessions——落入该周期的记录条数，int，无记录的周期为 0，不由字数或总耗时反推，与 get_summary() 的 total_sessions 同口径，趋势项键集恰九项；ProfileTrendChart 指标切换补第七项场次，缺省字数，场次轴上限 max(5, ceil(max × 1.15))、刻度取整、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56 收口断言同步演进）；Phase 61 已收口完成（见 ADR-270：载体、指标切换与范围切换、横轴标签与柱宽分档与图表高度与无数据占位、快照下发链路、统计卡片与最近成绩表与设置页按日趋势与单字轨迹错误字数图与正确字数图原样不动十五路同口径门禁锁死，同字数同耗时不同场次的两天在场次指标下不再同高、同一窗口内逐周期场次之和与摘要总场次同口径、场次只计记录条数、趋势项键集恰九项、指标切换缺省字数纯展示、场次轴底 5 刻度取整柱色主色）；Phase 62-part1：个人中心趋势图最高速度系列已落地（见 ADR-271：网关趋势四粒度逐周期新增 maxSpeed——周期内各场 speed 原值的最大值，取整 1 位小数，无有效速度的周期 0.0，不由字数或总耗时反推，与 get_summary() 的 max_speed 同口径，不是记录 peakSpeed 场内峰值的最大值，趋势项键集恰十项；ProfileTrendChart 指标切换补第八项最高速度，缺省字数，最高速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61 收口断言同步演进）；Phase 62 已收口完成（见 ADR-272：载体、指标切换与范围切换、横轴标签与柱宽分档与图表高度与无数据占位、快照下发链路、统计卡片与最近成绩表与设置页按日趋势与单字轨迹错误字数图与正确字数图原样不动十五路同口径门禁锁死，同字数同平均速度不同峰值的两天在最高速度指标下不再同高、同一窗口内逐周期最高速度的最大值与摘要最高速度同口径、最高速度只取各场 speed 原值的最大值不是 peakSpeed、趋势项键集恰十项、指标切换缺省字数纯展示、最高速度轴底 10 刻度一位小数柱色主色）；Phase 63-part1：个人中心趋势图平均键准系列已落地（见 ADR-273：网关趋势四粒度逐周期新增 keyAccuracy——周期内各场 keyAccuracy 原值的均值、取整 1 位小数，无有效键准的周期 0.0，不由字数或正确率反推，与 get_summary() 的 average_key_accuracy 同口径，不是字符正确率 accuracy，趋势项键集恰十一项；ProfileTrendChart 指标切换补第九项键准，缺省字数，键准轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62 收口断言同步演进）；Phase 63 已收口完成，见 ADR-274；Phase 64-part1：个人中心趋势图场内峰值速度系列已落地（见 ADR-275：网关趋势四粒度逐周期新增 peakSpeed——周期内各场 peakSpeed 原值的最大值、取整 1 位小数，无有效峰值的周期 0.0，不由字数或总耗时反推，不是最高速度 maxSpeed，趋势项键集恰十二项；ProfileTrendChart 指标切换补第十项峰值速度，缺省字数，峰值速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63 收口断言同步演进）；Phase 64 已收口完成，见 ADR-276；Phase 65-part1：个人中心最近成绩表单场峰值速度列已落地（见 ADR-277：记录单场 peakSpeed 原值直读、数值 1 位小数，与速度列同款无单位裸数显示、柱色主色，缺失 / 非法 / 负值以 "-" 兜底，表头与行末新增峰值速度列，既有八列顺序与取值、行高、斑马纹、键准着色、右键复制、空态均不动，后端零改动；Phase 51/57/58/60/61/62/63/64 收口与整页断言同步演进为九列）；Phase 65 已收口完成，见 ADR-278；Phase 66-part1：个人中心统计卡片最高峰值速度展示已落地（见 ADR-279：Gateway get_summary() 新增 max_peak_speed、Bridge 新增 typingHistoryMaxPeakSpeed 属性、ProfileSnapshot 同步、ProfilePage 下发、ProfileStatsCards 新增第十张卡片最高峰值速度，取整 1 位小数，不是最高速度 maxSpeed）；Phase 66 已收口完成，见 ADR-280；Phase 67-part1：个人中心统计卡片平均正确率展示已落地（见 ADR-281：Gateway get_summary() 新增 average_accuracy、Bridge 新增 typingHistoryAverageAccuracy 属性、ProfileSnapshot 同步、ProfilePage 下发、ProfileStatsCards 新增第十一张卡片平均正确率，数值 1 位小数、单位“%”，不是平均键准）；Phase 67 已收口完成，见 ADR-282；Phase 68-part1：个人中心最近成绩表单场正确率列已落地（见 ADR-283：单场正确率由行内 charNum − wrongNum 派生、下限钳制为 0，数值 1 位小数、单位“%”，与键准列同款百分数量纲、阈值着色；Phase 51/57/58/60/61/62/63/64/65/66/67 收口与整页断言同步演进为十列；Phase 68 已收口完成，见 ADR-284；Phase 69-part1：个人中心趋势图平均峰值速度系列已落地（见 ADR-285：网关趋势四粒度逐周期 avgPeakSpeed——周期内各场 peakSpeed 原值的均值，取整 1 位小数，无有效峰值的周期 0.0，不由字数或总耗时反推，不是场内峰值速度 peakSpeed，+ 指标切换补第十一项平均峰值速度，缺省字数，平均峰值速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；Phase 52/53/54/55/56/61/62/63/64 收口与 part1 及 Phase 65/66/67/68 收口断言同步演进为十一指标 / 十三键；Phase 69 已收口完成，见 ADR-286；Phase 70-part1：个人中心统计卡片平均峰值速度展示已落地（见 ADR-287：Gateway get_summary() 新增 average_peak_speed、Bridge 新增 typingHistoryAveragePeakSpeed 属性、ProfileSnapshot 同步、ProfilePage 下发、ProfileStatsCards 新增第十二张卡片平均峰值速度，取整 1 位小数，不是最高峰值速度 max_peak_speed；Phase 50/57/59/60/65/66/67/68/69 收口与 part1 及整页断言同步演进为十一项 / 十二卡）；Phase 70 已收口完成，见 ADR-288；Phase 71-part1：个人中心趋势图平均正确率系列已落地（见 ADR-289：网关趋势四粒度逐周期新增 avgAccuracy——周期内各场正确率原值的均值，取整 1 位小数，无有效正确率的周期 0.0，不由字数或总耗时反推，不是逐周期正确率 accuracy；ProfileTrendChart 指标切换补第十二项平均正确率，缺省字数，平均正确率轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十二指标 / 十四键）；Phase 71 已收口完成，见 ADR-290；Phase 72-part1：个人中心趋势图总击键数系列已落地（见 ADR-291：网关趋势四粒度逐周期新增 keyStrokes——周期内各场 keyStroke 原值的和，int，无有效击键的周期 0，不由字数或平均速度反推，不是逐周期字数 chars；ProfileTrendChart 指标切换补第十三项总击键数，缺省字数，总击键数轴上限 max(5, ceil(max × 1.15))、刻度取整、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十三指标 / 十五键）；Phase 72 已收口完成，见 ADR-292；Phase 73-part1：个人中心趋势图总修正次数系列已落地（见 ADR-293：网关趋势四粒度逐周期新增 corrections——周期内各场 correctionCount 原值的和，int，无有效修正的周期 0，不由字数、总击键数或平均速度反推，不是逐周期总击键数 keyStrokes；ProfileTrendChart 指标切换补第十四项总修正次数，缺省字数，总修正次数轴上限 max(5, ceil(max × 1.15))、刻度取整、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十四指标 / 十六键）；Phase 73 已收口完成，见 ADR-294；Phase 74-part1：个人中心趋势图总退格次数系列已落地（见 ADR-295：网关趋势四粒度逐周期新增 backspaces——周期内各场 backspaceCount 原值的和，int，无有效退格的周期 0，不由字数、总击键数、总修正次数或平均速度反推，不是逐周期总修正次数 corrections；ProfileTrendChart 指标切换补第十五项总退格次数，缺省字数，总退格次数轴上限 max(5, ceil(max × 1.15))、刻度取整、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十五指标 / 十七键）；Phase 74 已收口完成，见 ADR-296；Phase 75-part1：个人中心趋势图总标顶次数系列已落地（见 ADR-297：网关趋势四粒度逐周期新增 biaoDings——周期内各场 biaoDingCount 原值的和，int，无有效标顶的周期 0，不由字数、总击键数、总修正次数、总退格次数或平均速度反推，不是逐周期总退格次数 backspaces；ProfileTrendChart 指标切换补第十六项总标顶次数，缺省字数，总标顶次数轴上限 max(5, ceil(max × 1.15))、刻度取整、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十六指标 / 十八键）；Phase 75 已收口完成，见 ADR-298；Phase 76-part1：个人中心趋势图平均码长系列已落地（见 ADR-299：网关趋势四粒度逐周期新增 avgCodeLength——周期内各场 codeLength 原值的均值，取整 2 位小数，无有效码长的周期 0.0，不由字数或总击键数反推，不是逐周期总击键数 keyStrokes；ProfileTrendChart 指标切换补第十七项平均码长，缺省字数，平均码长轴上限 max(5, ceil(max × 1.15))、刻度两位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十七指标 / 十九键）；Phase 76 已收口完成，见 ADR-300；Phase 77-part1：个人中心趋势图平均打词率系列已落地（见 ADR-301：网关趋势四粒度逐周期新增 avgWordTypingRate——周期内各场 wordTypingRate 原值的均值，取整 1 位小数，无有效打词率的周期 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长 avgCodeLength；ProfileTrendChart 指标切换补第十八项平均打词率，缺省字数，平均打词率轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十八指标 / 二十键）；Phase 77 已收口完成，见 ADR-302；Phase 78-part1：个人中心趋势图峰值码长系列已落地（见 ADR-303：网关趋势四粒度逐周期新增 peakCodeLength——周期内各场 peakCodeLength 原值的最小值，取整 2 位小数，无有效峰值的周期 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长 avgCodeLength；ProfileTrendChart 指标切换补第十九项峰值码长，缺省字数，峰值码长轴上限 max(5, ceil(max × 1.15))、刻度两位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为十九指标 / 二十一键）；Phase 78 已收口完成，见 ADR-304；Phase 79-part1：个人中心趋势图平均峰值码长系列已落地（见 ADR-305：网关趋势四粒度逐周期新增 avgPeakCodeLength——周期内各场 peakCodeLength 原值的均值，取整 2 位小数，无有效峰值的周期 0.0，不由字数、总击键数或平均码长反推，不是逐周期峰值码长 peakCodeLength；ProfileTrendChart 指标切换补第二十项平均峰值码长，缺省字数，平均峰值码长轴上限 max(5, ceil(max × 1.15))、刻度两位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为二十指标 / 二十二键）；Phase 79 已收口完成，见 ADR-306；Phase 80-part1：个人中心趋势图峰值击键系列已落地（见 ADR-307：网关趋势四粒度逐周期新增 peakKeyStroke——周期内各场 peakKeyStroke 原值的最大值，取整 1 位小数，无有效峰值的周期 0.0，不由字数、总击键数或平均速度反推，不是逐周期峰值速度 peakSpeed，也不是逐周期总击键数 keyStrokes；ProfileTrendChart 指标切换补第二十一项峰值击键，缺省字数，峰值击键轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为二十一指标 / 二十三键）；Phase 80 已收口完成，见 ADR-308；Phase 81-part1：个人中心趋势图平均峰值击键系列已落地（见 ADR-309：网关趋势四粒度逐周期新增 avgPeakKeyStroke——周期内各场 peakKeyStroke 原值的均值，取整 1 位小数，无有效峰值的周期 0.0，不由字数、总击键数或平均速度反推，不是逐周期峰值击键 peakKeyStroke，也不是逐周期总击键数 keyStrokes；ProfileTrendChart 指标切换补第二十二项平均峰值击键，缺省字数，平均峰值击键轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为二十二指标 / 二十四键）；Phase 81 已收口完成，见 ADR-310；Phase 82-part1：个人中心趋势图平均击键系列已落地（见 ADR-311：网关趋势四粒度逐周期新增 avgKeyStroke——周期内各场 keyStroke 原值的均值，取整 1 位小数，无有效击键速率的周期 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数 keyStrokes，也不是逐周期峰值击键 peakKeyStroke，也不是逐周期平均峰值击键 avgPeakKeyStroke；ProfileTrendChart 指标切换补第二十三项平均击键，缺省字数，平均击键轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81 收口与 part1 及 Phase 65/66/67/68/70 收口断言同步演进为二十三指标 / 二十五键）；Phase 82 已收口完成，见 ADR-312；Phase 83-part1：峰值码长注册表 label 正名已落地（见 ADR-313：peakCodeLength 的 label 由“最长码长”正名为“最短码长”，单场峰值码长是会话内逐次提交 codeLength 的最小值，键名 / 取值 / 精度 / 键顺序 / 成绩文本 / 趋势图指标名均不动）；Phase 83 已收口完成，见 ADR-314；Phase 84-part1：个人中心趋势图平均有效速度系列已落地（见 ADR-315：网关趋势四粒度逐周期新增 avgEffectiveSpeed——周期内各场有效速度派生值（单场 speed × 单场正确率 / 100，正确率同 Phase 71 派生口径）的均值，取整 1 位小数，无有效场的周期 0.0，不由字数、总耗时或平均速度反推，不是逐周期速度 speed、平均正确率 avgAccuracy 或周期速度 × 周期正确率 / 100；历史记录不落库 effectiveSpeed，网关内由 speed 与 charNum / wrongNum 派生；ProfileTrendChart 指标切换补第二十四项平均有效速度，缺省字数，平均有效速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83 收口断言同步演进为二十四指标 / 二十六键；get_trend docstring 顺手补全平均击键与平均有效速度两项）；Phase 84 已收口完成，见 ADR-316；Phase 85-part1：个人中心趋势图峰值有效速度系列已落地（见 ADR-317：网关趋势四粒度逐周期新增 peakEffectiveSpeed——周期内各场有效速度派生值（单场 speed × 单场正确率 / 100，正确率同 Phase 71 派生口径）的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总耗时或平均速度反推，不是逐周期速度 speed、平均有效速度 avgEffectiveSpeed 或最高速度 maxSpeed；历史记录不落库 effectiveSpeed，网关内由 speed 与 charNum / wrongNum 派生，复用 Phase 84 已收集的各粒度 effective_speeds 列表；ProfileTrendChart 指标切换补第二十五项峰值有效速度，缺省字数，峰值有效速度轴上限 max(10, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84 收口断言同步演进为二十五指标 / 二十七键；get_trend docstring 顺手补全峰值有效速度一项）；Phase 85 已收口完成，见 ADR-318；Phase 86-part1：个人中心趋势图峰值正确率系列已落地（见 ADR-319：网关趋势四粒度逐周期新增 peakAccuracy——周期内各场正确率派生值的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总耗时或平均速度反推，不是逐周期正确率 accuracy、平均正确率 avgAccuracy 或周期正确率与周期速度的乘积；历史记录不落库单场正确率，网关内由 charNum / wrongNum 派生，复用 Phase 71 已收集的各粒度 accuracies 列表；ProfileTrendChart 指标切换补第二十六项峰值正确率，缺省字数，峰值正确率轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85 收口断言同步演进为二十六指标 / 二十八键；get_trend docstring 顺手补全峰值正确率一项）；Phase 86 已收口完成，见 ADR-320；Phase 87-part1：个人中心趋势图峰值打词率系列已落地（见 ADR-321：网关趋势四粒度逐周期新增 peakWordTypingRate——周期内各场 wordTypingRate 原值的最大值，取整 1 位小数，无有效打词率的周期 0.0，不由字数、总击键数或平均速度反推，不是逐周期平均打词率 avgWordTypingRate；单场 wordTypingRate 由历史记录直接落库，复用 Phase 77 已收集的各粒度 word_typing_rates 列表；ProfileTrendChart 指标切换补第二十七项峰值打词率，缺省字数，峰值打词率轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86 收口断言同步演进为二十七指标 / 二十九键；get_trend docstring 顺手补全峰值打词率一项）；Phase 87 已收口完成，见 ADR-322；Phase 88-part1：个人中心趋势图峰值键准系列已落地（见 ADR-323：网关趋势四粒度逐周期新增 peakKeyAccuracy——周期内各场 keyAccuracy 原值的最大值，取整 1 位小数，无有效键准的周期 0.0，不由字数或正确率反推，不是逐周期平均键准 keyAccuracy；单场 keyAccuracy 由历史记录直接落库，复用 Phase 63 已收集的各粒度 key_accuracies 列表；ProfileTrendChart 指标切换补第二十八项峰值键准，缺省字数，峰值键准轴上限 min(100, max(5, ceil(max × 1.15)))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87 收口断言同步演进为二十八指标 / 三十键；get_trend docstring 顺手补全峰值键准一项）；Phase 88 已收口完成，见 ADR-324；Phase 89-part1：个人中心趋势图平均错误字数系列已落地（见 ADR-325：网关趋势四粒度逐周期新增 avgErrorChars——周期内各场 wrongNum 原值的均值，取整 1 位小数，无有效场的周期 0.0，不由字数或总错误字数反推，不是逐周期错误字 errorChars；单场 wrongNum 由历史记录直接落库，新增各粒度 error_counts 收集列表；ProfileTrendChart 指标切换补第二十九项平均错字，缺省字数，平均错字轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88 收口断言同步演进为二十九指标 / 三十一键；get_trend docstring 顺手补全平均错误字数一项）；Phase 89 已收口完成，见 ADR-326；Phase 90-part1：个人中心趋势图峰值错误字数系列已落地（见 ADR-327：网关趋势四粒度逐周期新增 peakErrorChars——周期内各场 wrongNum 原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总错误字数或平均错误字数反推，不是逐周期错误字 errorChars 或平均错误字数 avgErrorChars；单场 wrongNum 由历史记录直接落库，复用 Phase 89 已收集的各粒度 error_counts 列表，不新增收集、不新增 _safe_int 调用点；ProfileTrendChart 指标切换补第三十项峰值错字，缺省字数，峰值错字轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89 收口断言同步演进为三十指标 / 三十二键；get_trend docstring 顺手补全峰值错误字数一项）；Phase 90 已收口完成，见 ADR-328；Phase 91-part1：个人中心趋势图平均修正次数系列已落地（见 ADR-329：网关趋势四粒度逐周期新增 avgCorrections——周期内各场 correctionCount 原值的均值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数或总修正次数反推，不是逐周期总修正次数 corrections；单场 correctionCount 由历史记录直接落库，新增各粒度 correction_counts 收集列表（缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入分母，与总量 corrections 的 isinstance ≥ 0 守卫不同，见 ADR-329）；ProfileTrendChart 指标切换补第三十一项平均修正，缺省字数，平均修正轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90 收口断言同步演进为三十一指标 / 三十三键；get_trend docstring 顺手补全平均修正次数一项）；Phase 91 已收口完成，见 ADR-330；Phase 92-part1：个人中心趋势图峰值修正次数系列已落地（见 ADR-331：网关趋势四粒度逐周期新增 peakCorrections——周期内各场 correctionCount 原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数、总修正次数或平均修正次数反推，不是逐周期总修正次数 corrections 或平均修正次数 avgCorrections；单场 correctionCount 由历史记录直接落库，复用 Phase 91 已收集的各粒度 correction_counts 列表，不新增收集、不新增 _safe_int 调用点；ProfileTrendChart 指标切换补第三十二项峰值修正，缺省字数，峰值修正轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91 收口断言同步演进为三十二指标 / 三十四键；get_trend docstring 顺手补全峰值修正次数一项）；Phase 92 已收口完成，见 ADR-332；Phase 93-part1：个人中心趋势图平均退格次数系列已落地（见 ADR-333：网关趋势四粒度逐周期新增 avgBackspaces——周期内各场 backspaceCount 原值的均值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数、总修正次数或总退格次数反推，不是逐周期总退格次数 backspaces 或平均修正次数 avgCorrections；单场 backspaceCount 由历史记录直接落库，新增各粒度 backspace_counts 收集列表（缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入分母，与总量 backspaces 的 isinstance ≥ 0 守卫不同，见 ADR-333）；ProfileTrendChart 指标切换补第三十三项平均退格，缺省字数，平均退格轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92 收口断言同步演进为三十三指标 / 三十五键；get_trend docstring 顺手补全平均退格次数一项）；Phase 93 已收口完成，见 ADR-334；Phase 94-part1：个人中心趋势图峰值退格次数系列已落地（见 ADR-335：网关趋势四粒度逐周期新增 peakBackspaces——周期内各场 backspaceCount 原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数、总修正次数、总退格次数或平均退格次数反推，不是逐周期总退格次数 backspaces 或平均退格次数 avgBackspaces；单场 backspaceCount 由历史记录直接落库，复用 Phase 93 已收集的各粒度 backspace_counts 列表，不新增收集、不新增 _safe_int 调用点；ProfileTrendChart 指标切换补第三十四项峰值退格，缺省字数，峰值退格轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93 收口断言同步演进为三十四指标 / 三十六键；get_trend docstring 顺手补全峰值退格次数一项）；Phase 94 已收口完成，见 ADR-336；Phase 95-part1：个人中心趋势图平均标顶次数系列已落地（见 ADR-337：网关趋势四粒度逐周期新增 avgBiaoDings——周期内各场 biaoDingCount 原值的均值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数 biaoDings 或平均修正次数 avgCorrections；单场 biaoDingCount 由历史记录直接落库，新增各粒度 biao_ding_counts 收集列表（缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入分母，与总量 biaoDings 的 isinstance ≥ 0 守卫不同，见 ADR-337）；ProfileTrendChart 指标切换补第三十五项平均标顶，缺省字数，平均标顶轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94 收口断言同步演进为三十五指标 / 三十七键；get_trend docstring 顺手补全平均标顶次数一项）；Phase 96-part1：个人中心趋势图峰值标顶次数系列已落地（见 ADR-339：网关趋势四粒度逐周期新增 peakBiaoDings——周期内各场 biaoDingCount 原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数、总修正次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数 biaoDings 或平均标顶次数 avgBiaoDings；单场 biaoDingCount 由历史记录直接落库，复用 Phase 95 已收集的各粒度 biao_ding_counts 列表（缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 biaoDings 的 isinstance ≥ 0 守卫不同，见 ADR-339），新增 _max_biao_dings 辅助函数；ProfileTrendChart 指标切换补第三十六项峰值标顶，缺省字数，峰值标顶轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95 收口断言同步演进为三十六指标 / 三十八键；get_trend docstring 顺手补全峰值标顶次数一项）；Phase 97-part1：个人中心趋势图平均耗时系列已落地（见 ADR-341：网关趋势四粒度逐周期新增 avgTime——周期内各场 time 原值的均值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数、总修正次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时 timeSeconds 或峰值标顶次数 peakBiaoDings；单场 time 由历史记录直接落库，新增各粒度 times 收集列表（缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入均值，与总量 timeSeconds 同款守卫，见 ADR-251），新增 _mean_time 辅助函数；ProfileTrendChart 指标切换补第三十七项平均耗时，缺省字数，平均耗时轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96 收口断言同步演进为三十七指标 / 三十九键；get_trend docstring 顺手补全平均耗时一项）；Phase 97 已收口完成，见 ADR-342；Phase 98-part1：个人中心趋势图峰值耗时系列已落地（见 ADR-343：网关趋势四粒度逐周期新增 peakTime——周期内各场 time 原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时 timeSeconds 或平均耗时 avgTime；单场 time 由历史记录直接落库，复用 Phase 97 已收集的各粒度 times 列表（缺失 / 非法 / 负值由 _safe_time_seconds 钳制为 0.0 计入峰值，与总量 timeSeconds 的守卫相同，见 ADR-251），新增 _max_time 辅助函数；ProfileTrendChart 指标切换补第三十八项峰值耗时，缺省字数，峰值耗时轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97 收口断言同步演进为三十八指标 / 四十键；get_trend docstring 顺手补全峰值耗时一项）；Phase 99-part1：个人中心趋势图平均字数系列已落地（见 ADR-345：网关趋势四粒度逐周期新增 avgChars——周期内各场 charNum 原值的均值，取整 1 位小数，无有效场的周期 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数 chars 或平均耗时 avgTime；单场 charNum 由历史记录直接落库，新增各粒度 char_counts 收集列表（缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与总量 chars 的守卫相同，见 ADR-253），新增 _mean_chars 辅助函数；ProfileTrendChart 指标切换补第三十九项平均字数，缺省字数，平均字数轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98 收口断言同步演进为三十九指标 / 四十一键；get_trend docstring 顺手补全平均字数一项）；Phase 100-part1：个人中心趋势图峰值字数系列已落地（见 ADR-347：网关趋势四粒度逐周期新增 peakChars——周期内各场 charNum 原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由字数、总字数或平均字数反推，不是逐周期字数 chars 或平均字数 avgChars；单场 charNum 由历史记录直接落库，复用 Phase 99 已收集的各粒度 char_counts 列表（缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 的守卫相同，见 ADR-253），新增 _max_chars 辅助函数；ProfileTrendChart 指标切换补第四十项峰值字数，缺省字数，峰值字数轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99 收口断言同步演进为四十指标 / 四十二键；get_trend docstring 顺手补全峰值字数一项）；Phase 101-part1：个人中心趋势图平均正确字数系列已落地（见 ADR-349：网关趋势四粒度逐周期新增 avgCorrectChars——周期内各场正确字数原值的均值，取整 1 位小数，无有效场的周期 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数 correctChars 或平均字数 avgChars；单场正确字数 = max(charNum - wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257，新增各粒度 correct_char_counts 收集列表，新增 _mean_correct_chars 辅助函数；均值 × 场次恒等于单场正确字数之和，但不恒等于周期总量 correctChars（周期总量在周期级钳制一次，均值在单场级钳制后求均，脏数据下两者可以不同，见 ADR-349 钳制测试）；ProfileTrendChart 指标切换补第四十一项平均正确字数，缺省字数，平均正确字数轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100 收口断言同步演进为四十一指标 / 四十三键；get_trend docstring 顺手补全平均正确字数一项）；Phase 102-part1：个人中心趋势图峰值正确字数系列已落地（见 ADR-351：网关趋势四粒度逐周期新增 peakCorrectChars——周期内各场正确字数原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数 correctChars 或平均正确字数 avgCorrectChars；单场正确字数 = max(charNum - wrongNum, 0)，与总量 correctChars 同款派生口径，见 ADR-257，复用 Phase 101 已收集的各粒度 correct_char_counts 列表，不新增收集、不新增 _safe_int 调用点，新增 _max_correct_chars 辅助函数；峰值恒 ≥ 均值、恒 ≤ 周期字数总量，脏数据下峰值可以大于周期总量 correctChars（周期总量在周期级钳制一次，峰值在单场级钳制后取最大，见 ADR-351 钳制测试）；ProfileTrendChart 指标切换补第四十二项峰值正确字数，缺省字数，峰值正确字数轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101 收口断言同步演进为四十二指标 / 四十四键；get_trend docstring 顺手补全峰值正确字数一项）；Phase 103-part1：个人中心趋势图平均单场击键总数系列已落地（见 ADR-353：指标注册表“键数”指标 history_key 由 None 改为 keyStrokeCount（补单场击键总数落库缺口）+ _normalize_record 白名单补 keyStrokeCount；网关趋势四粒度逐周期新增 avgKeyStrokeCount——周期内各场击键总数原值的均值，取整 1 位小数，无有效场的周期 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数 keyStrokes 或平均击键 avgKeyStroke；单场击键总数由历史记录 keyStrokeCount 原值直读，与总量 keyStrokes 同款来源，见 ADR-325，新增 _mean_key_stroke_count 辅助函数；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入均值，与平均修正次数同款守卫，见 ADR-329，旧记录缺键归一为 0 会拉低新旧混合周期均值；ProfileTrendChart 指标切换补第四十三项平均击键总数，缺省字数，平均击键总数轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101/102 收口断言同步演进为四十三指标 / 四十五键；get_trend docstring 顺手补全平均击键总数一项）；Phase 104-part1：个人中心趋势图峰值单场击键总数系列已落地（见 ADR-355：网关趋势四粒度逐周期新增 peakKeyStrokeCount——周期内各场击键总数原值的最大值，取整 1 位小数，无有效场的周期 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数 keyStrokes、平均击键 avgKeyStroke 或平均击键总数 avgKeyStrokeCount；单场击键总数由历史记录 keyStrokeCount 原值直读，复用 Phase 103 已收集的各粒度 key_stroke_counts 列表，不新增收集、不新增 _safe_int 调用点，新增 _max_key_stroke_count 辅助函数；峰值恒 ≥ 均值、恒 ≤ 单场击键总数之和；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入峰值，与总量 chars 同款守卫，见 ADR-253，钳制后 0.0 不影响最大值；ProfileTrendChart 指标切换补第四十四项峰值击键总数，缺省字数，峰值击键总数轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101/102/103 收口断言同步演进为四十四指标 / 四十六键；get_trend docstring 顺手补全峰值击键总数一项）；Phase 105-part1：个人中心趋势图总击键总数系列已落地（见 ADR-357：网关趋势四粒度逐周期新增 totalKeyStrokeCount——周期内各场击键总数原值之和，取整 1 位小数，无有效场的周期 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数 keyStrokes、平均击键 avgKeyStroke、平均击键总数 avgKeyStrokeCount 或峰值击键总数 peakKeyStrokeCount；单场击键总数由历史记录 keyStrokeCount 原值直读，复用 Phase 103 已收集的各粒度 key_stroke_counts 列表，不新增收集、不新增 _safe_int 调用点，新增 _total_key_stroke_count 辅助函数；总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次）、恒 ≥ 峰值击键总数；缺失 / 非法 / 负值由 _safe_int 钳制为 0 计入总量，与总量 chars 同款守卫，见 ADR-253；ProfileTrendChart 指标切换补第四十五项总击键总数，缺省字数，总击键总数轴上限 max(5, ceil(max × 1.15))、刻度一位小数、柱色主色；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；Phase 52/53/54/55/56/61/62/63/64/69/71/72/73/74/75/76/77/78/79/80/81/82 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101/102/103/104 收口断言同步演进为四十五指标 / 四十七键；get_trend docstring 顺手补全总击键总数一项）；Phase 101-part1 已落地，见 ADR-349；Phase 101 已收口完成，见 ADR-350；Phase 102-part1 已落地，见 ADR-351；Phase 102 已收口完成，见 ADR-352；Phase 103-part1 已落地，见 ADR-353；Phase 103 已收口完成，见 ADR-354；Phase 104-part1 已落地，见 ADR-355；Phase 104 已收口完成，见 ADR-356；Phase 105-part1 已落地，见 ADR-357；Phase 105 已收口完成，见 ADR-358；Phase 106-part1 已落地，见 ADR-359；Phase 106 已收口完成，见 ADR-360；Phase 107-part1 已落地，见 ADR-361；Phase 107 已收口完成，见 ADR-362；Phase 108-part1 已落地，见 ADR-363；Phase 109-part1 已落地，见 ADR-365；Phase 108 已收口完成，见 ADR-364；Phase 109 已收口完成，见 ADR-366；Phase 110-part1 已落地，见 ADR-367；Phase 110 已收口完成，见 ADR-368；Phase 111-part1 已落地，见 ADR-369；Phase 111 已收口完成，见 ADR-370；Phase 112-part1 已落地，见 ADR-371；Phase 112 已收口完成，见 ADR-372；Phase 113-part1 已落地，见 ADR-373；Phase 113 已收口完成，见 ADR-374；Phase 114-part1 已落地，见 ADR-375；Phase 114 已收口完成，见 ADR-376；Phase 115-part1 已落地，见 ADR-377；Phase 115 已收口完成，见 ADR-378；Phase 116-part1 已落地，见 ADR-379；Phase 116 已收口完成，见 ADR-380；Phase 117 已收口完成，见 ADR-382；Phase 118 已收口完成，见 ADR-384；Phase 119-part1 已落地，见 ADR-385；Phase 120-part1 已落地，见 ADR-387；Phase 121-part1 已落地，见 ADR-389；Phase 122-part1 已落地，见 ADR-391；Phase 123-part1 已落地，见 ADR-393；Phase 124-part1 已落地，见 ADR-395；Phase 125-part1 已落地，见 ADR-397；Phase 125 已收口完成，见 ADR-398；Phase 126-part1 已落地，见 ADR-399；Phase 126 已收口完成，见 ADR-400；Phase 127-part1 已落地，见 ADR-401；Phase 127 已收口完成，见 ADR-402；Phase 128-part1 已落地，见 ADR-403；Phase 128 已收口完成，见 ADR-404；Phase 129-part1 已落地，见 ADR-405；Phase 129 已收口完成，见 ADR-406；Phase 130-part1 已落地，见 ADR-407；Phase 130 已收口完成，见 ADR-408；Phase 131-part1 已落地，见 ADR-409；Phase 131 已收口完成，见 ADR-410；Phase 132-part1 已落地，见 ADR-411；Phase 132 已收口完成，见 ADR-412；Phase 133-part1 已落地，见 ADR-413；Phase 133 已收口完成，见 ADR-414；D1-part1 联邦注册表索引骨架已落地（ott-source-hub dev/hub-rebuild c437de2，见该仓 ADR-001：registry.json + schema + 治理/下架 + 零依赖校验；注册表只做发现、不做信任；个人中心系列止于 Phase 133，A/B/C 搁置，新主线为 OTT 去中心化 D1–D6，见设计文档）；D1-part2 注册表发布签名流程与客户端发现页只读展示已落地（ott-source-hub dev/hub-rebuild 94b3106，见该仓 ADR-002：registry_sign + registry_check --verify；客户端 ott_sdk.registry 只读解析/验签/列出 + RegistryAdapter/Bridge 发现页接线 + HubRegistryDiscoveryDialog 只读展示，不自动订阅，见 ADR-415；D1 已收口）；D2-part1 订阅 tag 钉扎后端已落地（ott_sdk.pinning + SourceRepoEntry.pinned_ref + RepoManifestCache 钉扎槽 + 联邦摘要透传 + RegistryAdapter.setRepoPinnedRef，见 ADR-416）；D2-part2 订阅管理 UI 钉扎控件已落地（Bridge.setRepoPinnedRef 槽位 + RepoConfigDialog 钉扎输入/更新到新 tag/清除钉扎 + SubscriptionsDialog 钉扎徽章，见 ADR-417；D2 已收口）；D3-part1 背书格式与验签后端已落地（ott-source-hub dev/hub-rebuild 94ef5c2，见该仓 ADR-003：registry_endorse sign/aggregate + registry_check --verify-endorsements + 背书文件格式；客户端 ott_sdk.endorsements 验签 + registry.py 已验背书数展示，见 ADR-418；D3-part2 发现页背书展示收口已落地（见 ADR-419；D3 已收口）；D4-part1 L1 文本投稿已落地（ott-source-hub dev/hub-rebuild：texts/ 社区文本库 + texts_check 门禁 + 静态 profile 生成 + texts-library instance 接入，见该仓 ADR-004；客户端零生产代码改动，消费证明见 tests/test_ott_sdk_texts_library.py，见 ADR-420；D4-part2 收口已落地（normalize_summary 透传 author / license / source + 快照指纹感知权利变化 + 列表行“作者 · 许可”展示，见 ADR-421；D4 已收口）；Phase 124 已收口完成，见 ADR-396；Phase 123 已收口完成，见 ADR-394；Phase 122 已收口完成，见 ADR-392；Phase 121 已收口完成，见 ADR-390；Phase 120 已收口完成，见 ADR-388；Phase 119 已收口完成，见 ADR-386；Phase 100-part1 已落地，见 ADR-347；Phase 100 已收口完成，见 ADR-348；Phase 99-part1 已落地，见 ADR-345；Phase 99 已收口完成，见 ADR-346；Phase 98 已收口完成，见 ADR-344；Phase 96 已收口完成，见 ADR-340；Phase 95 已收口完成，见 ADR-338；多设备水位同步与 52dazi 官方格式仍属后续候选） |
| 低 | 更细粒度学习分析 |

---

## RinUI 本地修改概要

RinUI 是 vendored 第三方框架。必要的修改记录在 `RinUI/LOCAL_MODIFICATIONS.md`。

当前已记录的修改：
1. `ContextMenu.qml` — 下拉弹出位置修复 + height 动画修复
2. `NavigationBar.qml` — Back 按钮水平对齐
3. `NavigationView.qml` — StackView 重构为单实例
4. `FluentPage.qml` — 移除 OpacityMask（GPU 阻塞）+ anchors 替换为 x/y + 头部容器与内容列同宽（ADR-824）
5. `core/config.py` — ui 段形状收口（ADR-713）+ 主题色值域/平台 build 解析（ADR-714）
6. `core/theme.py` / `core/launcher.py` / `themes/theme.qml` — 主题直达面形状收口（ADR-714）
7. `components/Text/Text.qml` — 静态文字 StaticText/Heading 默认（ADR-798/802）+ 状态文案 opt-in 播报 announceOnChange（ADR-808）

---

## 当前限制

客户端暂无防作弊措施。联网内容（OTT 订阅、规则/脚本源）以来源自身可信度为准；晴发文/AI 为第三方即时服务，受第三方可用性与账号限制影响。
