# ADR-649: 非 UTF-8 locale 编码面收口——CLI stdio、seccomp 探测、显式 encoding

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：CLI 脚本、沙箱探测、字体/系统识别子进程、测试夹具
> 前置：ADR-648 修掉 PR CI 三平台已知红因，但 Windows/macOS 全量从未跑完；推送积压待 voyager 上线，本轮在本地预审计下一批平台假设

## 背景

用 ASCII locale 模拟非 UTF-8 环境全量实跑（`LC_ALL=C` +
`PYTHONCOERCECLOCALE=0` + `PYTHONUTF8=0`，关掉 PEP 538 的 C locale
强制与 UTF-8 模式）：11141 passed / 88 failed。逐条分类后，真问题
（Windows cp1252 管道同样中招）三类：

1. **CLI 脚本中文 print 崩溃**（约 60 条）：`scripts/` 八个脚本与
   mini-client 示例的 `main()` 从不切 stdio 编码，中文输出在
   cp1252/ascii stdout 上抛 `UnicodeEncodeError`，退出码从 0/3 变 1。
   主程序早有 `ensure_utf8_stdio()`（font_setup，main.py 启动即调），
   脚本群漏了——Windows 用户跑 `char_stats_sync.py report`、
   `debug_rule.py`、门禁脚本都会直接崩。
2. **seccomp 探测源码含中文注释**：`_SECCOMP_PROBE` 经
   `subprocess.run([sys.executable, "-c", probe])` 的 argv 传递，
   非 UTF-8 文件系统编码下编码 argv 即抛 `UnicodeEncodeError`，
   且 `seccomp_available()` 只捕获 Timeout/OSError——收集期就掀翻
   整个测试会话，生产上也会掀翻沙箱可用性判定。
3. **隐式 encoding 随 locale 漂移**：`fc-list` / `loginctl` 子进程
   `text=True` 不写 encoding（字体族名含非 ASCII 时解码崩或乱码，
   且异常不在捕获名单内）；测试面 87 处 `subprocess.run(text=True)`
   与 36 处 `read_text()/write_text()` 不写 encoding，子进程切
   UTF-8 输出后父进程按 locale 解码必然乱码/崩。

模拟产物（不修、记录备查）：中文文件名在 ASCII 文件系统编码下
无法编码约 20 条——Windows 文件系统编码恒 UTF-8，Linux 正常
C locale 又被 PEP 538 强制为 C.UTF-8，不构成真实场景；ui_probe
3 条是 Qt 的 C locale 警告噪声，Windows 无此警告。

## 决定

1. **脚本群统一入口保护**：`scripts/` 八个脚本与
   `docs/examples/ott-sdk-mini-client/main.py` 各加
   `_ensure_utf8_stdio()`（与主程序同款：reconfigure UTF-8 +
   errors=replace、无流跳过），`main()` 首行调用——argparse 的
   中文 description/--help 也在保护内。脚本保持独立可运行，不
   import 带 Qt 的 font_setup，故每脚本一份小助手。
2. **seccomp 探测纯 ASCII**：探测源码注释改英文，
   `seccomp_available()` 捕获名单补 `UnicodeError`，编码失败与
   OSError 同级降级为不可用。
3. **显式 encoding 全面补齐**：生产面 `fc-list`/`loginctl` 补
   `encoding="utf-8", errors="replace"`；测试面 123 处
   （subprocess text 87 + read/write_text 36）机械补齐，子进程
   另加 errors=replace。13 个运行时门禁测试的 driver 模板打印
   中文违规信息，模板内先 reconfigure UTF-8；一处 `-c` 测试代码
   的中文注释改英文（同探测源码的 argv 编码问题）。
4. **收口断言锁死**：新增 `tests/test_locale_encoding_closure.py`
   4 则——AST 全仓扫描（src/scripts/tests/docs/examples）隐式
   encoding 为 0、每脚本入口保护在位、探测源码纯 ASCII、捕获
   名单含 UnicodeError。

R3 三重收益：UX（Windows 用户跑 CLI 工具不再崩、字体探测不乱码）、
DX（CI 三平台编码口径与本地一致，红因可定位）、AX（扫描断言防
新写隐式 encoding 回退）。

## 影响

- 生产行为仅编码面：输出内容与退出码口径不变，非 UTF-8 环境从
  崩溃变为正常输出。
- 无界面变化，不出截图。
- 推送后 Windows CI 若再暴露新平台假设（路径分隔符、文件锁、
  symlink 权限等本轮模拟够不着的面），按 CI 红先修 CI 继续。
