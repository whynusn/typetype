# ADR-650: Windows 文件系统面收口——行尾口径、msvcrt 文件锁、symlink 守卫、文件名长度

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：仓库行尾口径、配置写入文件锁、测试夹具、上传文件名
> 前置：ADR-648/649 修掉 PR CI 三平台已知红因与编码面，修复积压待 voyager 上线推送；本轮按 ADR-649 点名的下一批平台假设（路径分隔符、文件锁、symlink 权限）继续预审计，不在红 PR 上堆功能

## 背景

开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台测试红为已知
（ADR-648/649 修复在本地未推）；Copilot 评审仍是额度不足、无实质
意见；texts/hub 公开 API 限流查不到（hub verify 无签名维持既有
治理例外）。voyager SSH 仍 Connection closed，待推积压不变。

本轮预审计 Windows 文件系统面，逐项盘点结果：

1. **无 .gitattributes，行尾随平台漂移**：Windows 检出
   （core.autocrlf 默认开）把全部文本转 CRLF，`updater.sh` 亦然；
   反过来 `updater.bat` 在仓库里是 LF-only，cmd.exe 对 LF-only
   批处理的标签/goto 解析不可靠（当前脚本无标签，但加一个就中招）。
   CRLF 模拟实跑（独立 worktree 把 1972 个文本文件转 CRLF 跑
   全量）：11202 passed / 31 skipped / 0 failed——31 条 skip
   逐项核实均为 worktree 在 /tmp、无兄弟仓的跨仓测试跳过，
   与行尾无关。即 CRLF 检出本身不掀翻测试面，.gitattributes
   是口径锁死而非救火：行尾不再随检出平台漂移，updater.sh
   不会被转 CRLF、updater.bat 在 Windows 检出必为 CRLF。
2. **配置写入文件锁只有 fcntl 一条路**：`runtime_config` 四处
   加锁点全是 `if fcntl is not None: lockf`，Windows 上 fcntl
   缺失即完全无锁——config.json「读-合并-写」临界区在 Windows
   真机裸奔，并发写（主进程 + RinUI AppUIConfigManager）可
   lost-update。这不是 CI 问题，是真机行为缺口。
3. **两则测试裸建 symlink**：test_local_article_repository 与
   test_adr545 直接 `symlink_to`，Windows 无管理员/开发者模式时
   抛 WinError 1314，测试以环境错误报红而非跳过，被测的拒绝
   逻辑根本无从触发。
4. **上传文件名段无长度上限**：`_safe_filename_part` 清洗字符
   但不截断，长标题使整名逼近单分量 255 字节 / Windows
   MAX_PATH，open 直接失败。保留设备名（CON/PRN 等）经盘点
   不构成问题：整名恒为 `key_title.txt`，前缀 + 后缀使整名
   永不等于保留名。

盘点确认已守卫、不动：regex_worker 的 SIGALRM（hasattr 守卫）、
ott_script_client 的 getuid（hasattr 守卫）、update_adapter 的
/bin/bash（win32 分支走 cmd）、归档路径校验（PurePosixPath +
盘符判定）、app_paths 三平台目录、大小写碰撞文件名（git ls-files
折叠后无重复）、zoneinfo（未使用）。

## 决定

1. **.gitattributes 锁死行尾**：`* text=auto eol=lf` 全仓 LF
   检出；`*.bat`/`*.cmd` 例外 `text eol=crlf`；字体/图片/qm 等
   二进制显式 `binary` 禁转换。`git check-attr` 实测四类文件
   口径正确。
2. **文件锁双路**：抽 `_lock_file_exclusive(f)` 单点——POSIX 走
   `fcntl.lockf(LOCK_EX)`，Windows 走 `msvcrt.locking(LK_LOCK, 1)`
   （先 seek(0) 保证各进程锁同一区间，空文件亦可锁；LK_LOCK
   重试约 10 秒仍失败抛 OSError，与 fcntl 失败同级静默降级）。
   锁随句柄关闭释放，两平台一致，调用方不显式解锁。四处加锁点
   全部改走助手，生产面不许再写 fcntl-only 站点（扫描锁死）。
   既有 test_adr559/560 把假 fcntl 钉在模块命名空间上的注入
   方式不变（助手读模块全局）。
3. **symlink 守卫**：两则测试建链接包 try/except OSError →
   pytest.skip（与 ADR-648「不 skipif、真走分支」不冲突：能建
   的平台照常真走被测分支，不能建的平台被测逻辑无从触发，
   跳过是唯一诚实口径）。扫描断言锁死测试面 symlink_to 必在
   try 内。
4. **文件名段截 60 字符**：截断后再 strip `._-`，防尾随点落在
   Windows 不接受的位置；整名上限约 125 字符，远离 255 字节
   与 MAX_PATH。
5. **收口断言锁死**：新增 `tests/test_windows_fs_closure.py`
   9 则——.gitattributes 口径、锁助手三路（fcntl 优先 / msvcrt
   回退含 seek 复位 / 双缺失无操作）与失败降级、双后端导入
   回退子进程、生产面裸锁站点扫描、symlink 守卫扫描、文件名
   截断。

R3 三重收益：UX（Windows 真机配置并发写有锁、长标题上传不再
失败、updater.bat 行尾合规）、DX（三平台检出同一行尾口径，
CI 红因不再混入行尾噪声）、AX（四面扫描断言防回退）。

## 影响

- 生产行为仅 Windows 面：配置锁从无到有、上传文件名超长截断；
  POSIX 行为不变（fcntl 路径与原四处逐字等价）。
- 无界面变化，不出截图。
- 待推积压：typetype 75e2d28..本轮提交（ADR-640–650）、hub
  c525c27..f2fb7b6，voyager 上线后先补推再看三平台 CI 新暴露面。
