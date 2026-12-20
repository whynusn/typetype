# ADR-893: Windows CI 收口（二）——剩余失败逐类 + 子集字体真 TTF

<!-- 状态: accepted | 决策日期: 2026-12-20 | 最后验证: 2026-12-20 -->

> 日期：2026-12-20 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，产品四处小修 + 子集字体二进制 +
> 测试平台口径，无界面变化（字体在 Windows 上
> 从加载失败变正常加载）。

## 背景（实证）

ADR-892 收口掩盖层与最大三类后，Windows 完整
失败清单（242 failed / 103 例 setup/teardown
ERROR）剩余 79 例逐类归因：

- 路径分隔符：扫描类测试用 `str(relative_to)`
  与正斜杠登记表比对（adr666/794/795/803/808/
  815/834、packaging 清单报告），Windows 上
  全是反斜杠。
- 对话框/剪贴板路径形态：对话框路径经
  `absolute().as_uri()` 规范化后是
  `D:/tmp/...`，测试期望写死 `/tmp/...`；
  剪贴板测试 helper 用 `pathname2url` 在
  Windows 拼出五斜杠非法 URL。
- CRLF：脚本缓存播种 `write_text` 默认行尾
  转换把 LF 缓存写成 CRLF、校验和不符；
  子进程字节断言让子进程写文本流，Windows
  把 `\n` 转 CRLF；预览测试播种 `\r\n` 被
  再转成 `\r\r\n`。
- POSIX 专属未门控：Landlock `os.O_DIRECTORY`
  在 Windows os 上不存在裸崩；seccomp 探针
  假管道在 Windows `select` 只认 socket；
  凭据 fd 注入产品恒拒绝 Windows、测试未钉
  平台；`/dev/input/by-id` 与 Wayland socket
  用 `os.path.join` 拼反斜杠；`_is_owner`
  无 `getuid` 先行回 True 挡住 stat 分支；
  `verify-framework.sh` 在 Windows 的 bash
  是 WSL 启动器；错模式 stdio 测试先
  `import fcntl` 后查平台；ascii locale
  前提在 Windows 恒 utf-8 造不出；
  `PYTHONEXECUTABLE=/bin/false` 在 Windows
  让解释器进 main 前就找不到标准库。
- 实例锁：持锁期间读锁文件 pid 在 Windows
  被 msvcrt 字节锁拒绝（产品行为正确，
  测试读法不对）。
- 子集字体：两份 `-subset.ttf` 实为 WOFF2
  容器，Linux/macOS Qt 能加载、Windows Qt
  字体引擎不能——打字区默认字体与 UI 字体
  在 Windows 上静默加载失败（场景噪声
  FontLoader Cannot load font 实证），且
  退出期「Cannot find font directory」良性
  警告漏过 `parse_exit_messages` 过滤。

## 决策

- 相对路径登记/报告统一 `as_posix()`；
  对话框期望同口径 `absolute().as_posix()`；
  剪贴板测试 URL 改 `Path.as_uri()`。
- 缓存/预览播种显式 `newline="\n"`/`""`；
  子进程字节断言让子进程写 `buffer`。
- 产品小修四处：Landlock `O_DIRECTORY`
  用 `getattr` 兜底（已门控 Linux，Linux
  逐字不变）；by-id 与 Wayland socket 恒
  `/` 拼接；`parse_exit_messages` 良性
  噪声与 `_record` 同口径过滤；打包清单
  报告路径 `as_posix()`。
- 两份子集字体由 WOFF2 无损转真 TTF
  （fontTools 解包，字形/cmap 逐项核对
  不变：4057/4111 字形），文件名不变；
  体积合计 +1.35 MiB，换 Windows 上字体
  真加载。守卫锁死子集字体不得再是
  WOFF2 容器。
- 测试平台口径：凭据类钉 linux（win32
  分支既有显式用例覆盖）；seccomp 假探针
  改 socketpair；install_dir 期望同口径
  `resolve()`；updater `.sh` 用例钉
  linux；PYTHONPATH 分隔符用 `os.pathsep`；
  实例锁 pid 改释放后读；ascii 前提与
  PYTHONEXECUTABLE 启动实跑在 Windows
  跳过并写明理由（判定逻辑 matrix 用例
  三平台覆盖）；shell 门禁实跑 Windows
  跳过；错模式测试平台门控先于 fcntl
  导入；file URI 往返 Windows 补盘符。

## 后果

- Windows 剩余失败应只剩 ui_probe 真机
  三例（窗口渲染/隔离/冒烟发现，摘要被
  超时截断未拿到断言细节）待下一轮 CI
  以 `--tb=short` 细节收口；以推送后
  三平台 CI 复核为准。
- 本地验证：改动测试文件 1016 passed +
  ci_platform 目标 10 passed；ruff
  check/format、ADR 索引、分层门禁过。
