# ADR-749: 写失败预检——配置/数据根不可写时启动降级不裸崩

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–748）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–748 修复全在本地待推。本轮补前几轮未覆盖
> 的一面：写失败轴（只读文件系统 / 磁盘满 / 权限收回）。

## 背景（实证）

- 探针：`XDG_CONFIG_HOME=/proc XDG_DATA_HOME=/proc`
  （只读文件系统，root 也写不进）跑启动初始化，
  `ensure_user_config_exists` 在 mkdir 处抛
  `FileNotFoundError` 裸崩——首次启动配置缺失时窗口
  都打不开。配置已存在时 `_ensure_config_sections`
  与 `_save_to_file`（ADR-684 待落盘重试）本就降级，
  缺口只在「首次生成」这一条路。
- 同类启动裸崩点逐个实证：四类种子播种
  （`_seed_dir` mkdir/原子复制无捕获）、
  `RepoManifestCache` / `ScriptCache` 构造期 eager
  mkdir、联邦实例缓存懒构造 mkdir、字统计库
  `init_db`（mkdir 抛 OSError 不在 DatabaseError
  口径内；存量只读库 connect 能成、建表抛
  OperationalError 后原样上抛，ADR-673 口径）。
  修复第一批后完整 bootstrap 探针又抓到
  `create_providers` 的 manifest 缓存构造崩点。
- 已收口面确认无缺口：日志文件（ADR-653 降级关
  文件日志）、历史/汇总 gateway（暂存内存待重试）、
  索引缓存与各 JSON store 保存（OSError 吸收）、
  用户主动写入（导入字体/字提示/上传文本上抛给
  UI 报错——那是正确口径，不静默吞）。

## 决策

- 启动降级、原文件不动、环境恢复后重启自愈：
  - `ensure_user_config_exists` 写失败记 log_error
    并照常返回路径，`load_from_file` 对缺失文件
    走内存默认（内置来源就绪），保存经既有
    `_save_pending` 重试。
  - `ensure_app_initialized` 逐类播种捕获 OSError：
    跳过该类、记 log_error、后续类照常；下次启动
    重试，半途失败不留半截文件（原子复制）。
  - `RepoManifestCache` / `ScriptCache` / 联邦实例
    缓存构造 mkdir 失败静默：写缓存路径自带
    mkdir + OSError 降级，无缓存运行（现拉）。
  - 字统计库文件不可用（mkdir/connect/建表任一
    失败，含 ADR-747 的 FIFO 路径）降级内存库：
    本会话统计照常、不落盘、记 log_error；降级
    时立即建表，因为同进程第二个仓库实例
    （use_cases 侧）从不调 `init_db`、只读 `get`，
    无表内存库会让读路径以 no such table 裸崩。
    损坏库隔离重建口径（ADR-673）不变；降级只
    发生一次，不反复重试坏路径。此口径取代
    ADR-747「FIFO 库路径 OperationalError 上抛」
    与 ADR-673「locked/readonly 原样抛给调用方」
    的启动面结论——搬走活库仍绝不做。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （42 → 46）：配置根不可写降级内存默认、播种
  失败不挡启动与后续播种、字统计内存库往返 +
  只读第二实例、缓存构造容忍不可写根。写失败
  形态用「普通文件当父目录」——跨平台稳定，
  root 权限位与 /proc 都不构成可移植探针。
  ADR-747 的 FIFO 库断言同步改为降级口径。

## 影响

- 只读/满盘环境下应用能打开、能打字，设置与
  统计本会话有效但不落盘，日志有明确记录；
  正常环境逐字不变。界面无可见变化，无截图。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；
  三仓积压待推不变（typetype 本轮提交、texts
  `4d58bff`、hub `e6e7c38`）；hub verify 无签名
  维持治理例外。
