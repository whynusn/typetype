# ADR-656: 持久化原子写收口——utils.atomic_write 单点

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/atomic_write.py`（新）、
> config（runtime_config/app_paths）、integration 各 store 与缓存、
> presentation 导出/上传、security/secure_storage
> 前置：平台假设预审计续面（ADR-648–655 后）；开轮查 CI：typetype
> PR #55 远端仍 75e2d28，三平台红为已知（ADR-648–655 修复未推）；
> Copilot 评审无实质内容（配额不足）；texts/hub 公开 API 查不到；
> voyager SSH Connection closed，待推积压不变。

## 背景

盘点全仓写盘点，发现「原子写」各写各的、口径分叉：

1. **固定临时文件名**：11 处 store/缓存用 `<name>.tmp`、
   OTA 下载用 `<name>.part`、runtime_config 用 `config.json.tmp`。
   两个进程（双开）或同进程两线程同时保存同一文件时写同一个
   临时文件：内容交错后被 replace 进目标（JSON 损坏，下次启动
   按损坏回退默认/空），先 replace 的一方还把对方的临时文件
   移走，使其 replace 抛 FileNotFoundError。
2. **不 fsync**：除 runtime_config 外都不 fsync。掉电时
   replace 的目录项可能已落盘而数据未落盘，目标变零长/损坏；
   目录本身也从不 fsync。
3. **直写截断**：文章/练单器进度、加密数据、char_stats 13 处
   导出、上传文本、首次生成 config 直接 `write_text`/`open("w")`
   写目标——写一半崩溃/磁盘满即截断原有完好文件；导出覆盖旧
   文件时新旧一起丢。
4. **先截断后加锁**：runtime_config `_ensure_config_sections`
   两处先 `open("w")` 截断 config.json 再 `_lock_file_exclusive`
   ——锁形同虚设，并发读者看到空文件。
5. **copy2 播种半截残留**：app_paths 五处播种（文本/ziti/
   练单器/字体×2）与字体/ziti 导入、上传复制用 `shutil.copy2`
   直写目标；复制一半崩溃留半截文件，而播种见目标存在即跳过
   ——半截字体/文本永久残留。
6. **失败残留**：多处 `except OSError: pass` 后把 `.tmp` 留在
   数据目录。

## 决定

1. **单点模块** `utils/atomic_write.py`（叶子，任何层可导入）：
   `atomic_write_text` / `atomic_write_bytes` / `atomic_copy_file`
   = 同目录 mkstemp 唯一名临时文件 → 写 → flush + fsync →
   权限对齐 → `os.replace` → 目录 fsync（失败静默降级，
   Windows 无目录 fsync 语义）；任一步失败清理临时文件并原样
   抛错，目标保持原内容。两段式 `make_staged_path` /
   `stage_bytes` / `commit_staged` / `discard_staged` 供流式写
   （OTA 下载）与持锁备好、关句柄后 replace（runtime_config，
   Windows 不能替换被打开的文件）；commit 前统一 fsync staged。
2. **权限口径**：目标已存在沿用其权限位；不存在 0o644
   （mkstemp 的 0600 会改变新文件可见性）；敏感文件显式
   `mode=0o600`（secure_storage 加密数据，此前直写默认权限）。
   chmod 失败静默（Windows 权限位语义有限）。
3. **不建父目录**：父目录缺失与旧直写一样抛错（导出路径打错
   不静默建目录）；需建目录的调用方自己 mkdir。临时名前缀截
   64 字符，目标名近 255 字节上限时 mkstemp 不因
   ENAMETOOLONG 失败。文本统一 UTF-8 + LF（旧 `open("w")` 在
   Windows 转 CRLF，同一数据文件跨平台字节不一致；读取侧
   两种行尾都认）。
4. **全量迁移**：11 处固定 tmp store/缓存、OTA 下载（唯一名
   staged + 顺手清理旧版残留 `.part`）、runtime_config 四处
   （含先截断后加锁两处改持锁 staged）、进度/导出/上传直写、
   五处播种 + 字体/ziti 导入 + 上传复制改 `atomic_copy_file`
   （不保留源时间戳）。登记例外三处写全新私有临时文件：
   沙箱脚本写 mkdtemp(0700)、updater 脚本拷进新建 mkdtemp、
   OTA 下载写 staged 本身。
5. **盘点锁死**：`tests/test_atomic_write_closure.py` AST 盘点
   src 内 write_text/write_bytes/shutil.copy*/open 写模式调用
   点，登记表外新增即失败，防直写回潮。

## 影响

- 并发保存同一文件不再交错损坏（8 线程 × 10 次同目标写测试
  锁死：终态必为某一份完整 payload、无残留）；掉电耐久补齐
  文件 + 目录 fsync；写失败原文件完好（replace/fsync 失败
  注入测试锁死）。
- 旧钉子更新：adr559/560 的 tmp 残留断言改唯一名 glob；
  合并写失败模拟从拦 `open("w")` 改拦 `os.replace`；序列化
  失败模拟从 `json.dump` 改 `json.dumps`。
- 无界面变化，不附截图。
- 后续候选：推送积压后看三平台 CI 新暴露面；scripts/ 下
  char_stats_sync 导出/备份直写（独立 CLI，未走单点）。
