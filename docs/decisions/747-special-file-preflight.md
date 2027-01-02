# ADR-747: 特殊文件预检——FIFO/设备读面拒绝不挂死

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–746）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–746 修复全在本地待推。本轮补前几轮未覆盖
> 的一面：特殊文件（FIFO / 字符设备 / socket）。

## 背景（实证）

- FIFO 打开即阻塞：无写入端时 `open(fifo, "rb")`
  永不返回。ADR-664 的有界读救不了 open 本身——
  上限在读循环里，挂死发生在进循环之前。探针实证：
  config/store 路径换成 FIFO 后 `read_text_limited`
  与 `JsonTypingTotalsStore.load()` 双双挂死
  （timeout 124），无超时、无报错、进程假死。
- 触发面真实：同步工具/备份残留、误操作把数据文件
  换成管道、file:// 订阅指向任意本地路径（恶意或
  误填）、日志路径被 `TYPETYPE_LOG_FILE` 指到 FIFO
  （RotatingFileHandler 在 import 期打开，挂死在
  启动最前面）。字符设备同理：`/dev/stdin` 可阻塞，
  `/dev/zero` 靠读上限截断才不挂。
- 静态盘点读打开面：`file_read` 有界读两处、config
  两处、JSON store 八处、快照/源状态/缓存五处、
  本地文章/分段五处、bridge 预览、ott_sdk file://
  两处、script-runner 脚本读、atomic_copy_file 源；
  第三方库内部打开四面（charset_normalizer
  from_path ×2、QFile、sqlite3.connect、
  RotatingFileHandler）。此前全部裸打开。

## 决策

- `utils/file_read.py` 新增单点：`open_regular_file`
  （`O_NONBLOCK` 打开 → fstat 验 `S_ISREG` → 非普通
  文件抛 `OSError(EINVAL)`，符号链接跟随目标判定，
  链到普通文件照常读）与 `ensure_regular_file`
  （stat 预检，供第三方库内部打开的面；stat 不阻塞，
  与库内打开之间有 TOCTOU 窗口，只防静态特殊文件）。
  有界读两入口改走 `open_regular_file`。
- 全部产品读打开面切换：config、JSON store、快照、
  源状态、缓存、本地文章、分段、bridge 预览。
  抛出的 `OSError` 由各调用方既有损坏/缺失处理
  原样吸收（回空/回默认/跳过），不新增失败形态，
  也不触发损坏隔离（隔离只认解析失败，ADR-673）。
- 第三方打开面先预检：from_path 两处、QFile
  （qrc 资源跳过）、sqlite 库路径（已存在且非普通
  文件抛 `OperationalError`，非损坏标记不隔离，
  与 locked/readonly 同口径）、日志文件（非普通
  文件走既有关文件日志降级）。
- 旁路锁文件被预置特殊文件时降级无锁（与锁不可用
  同口径），不打开它；atomic_copy_file 源只认普通
  文件，FIFO 源抛错且目标不落盘、无 staged 残留。
- ott_sdk（零依赖）与 script-runner（独立脚本）
  内联同口径判定，注释标明同步关系。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （34 → 38）：FIFO/设备/目录/链到 FIFO 拒绝行为锁
  （POSIX）、产品代码裸读打开 AST 扫描（白名单只留
  自有 staged 写面与已预检面，扫描为空也红）、
  第三方打开面预检静态钉、锁/SQLite/复制/file://
  订阅降级行为锁。探针验证：临时植入裸 `open`
  读面，AST 门禁报红，移除后恢复全绿。

## 影响

- 特殊文件从「永久挂死」变为既有损坏/缺失口径的
  即时降级；普通文件与符号链接到普通文件的路径
  逐字不变。界面无可见变化，无截图。
- Windows 无 FIFO 文件类型，`O_NONBLOCK` 缺失时
  回落 0，fstat 判定照常（目录/设备仍拒绝）；
  行为门禁在无 mkfifo 平台跳过 POSIX 部分。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；
  三仓积压待推不变（typetype 本轮提交、texts
  `4d58bff`、hub `e6e7c38`）；hub verify 无签名
  维持治理例外。
