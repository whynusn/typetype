# ADR-653: 日志面收口——路径归一 app_paths、格式化不污染、导入不崩

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/logger.py`、`config/app_paths.py`、`config/__init__.py`、`tools/ui_probe/message_capture.py`、RinUI `themes/theme.qml` + `components/Text/TextArea.qml`（本地修改 9）
> 前置：ADR-648–652 修掉 PR CI 三平台已知红因与编码/文件系统/路径/打包面，
> 修复积压待 voyager 上线推送；本轮继续预审计平台假设——日志面

## 背景

开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台测试红为已知
（ADR-648–652 修复在本地未推）；Copilot 评审仍为额度不足的
无实质内容；voyager SSH 仍 Connection closed，待推积压不变。

本轮盘点日志面，发现三处缺陷：

1. **日志路径与数据目录分裂**：`logger._setup_logging` 硬编码
   `Path.home() / ".typetype" / "app.log"`，不走 ADR-651 已归一的
   `app_paths`——XDG / Flatpak 沙箱 / APPDATA / Application Support
   全不跟，排障找不到日志、沙箱里写回真实 HOME。且 `Path.home()`
   在 try 外：HOME 不可解析时抛 `RuntimeError`（非 `OSError`），
   经导入期 `_setup_logging()` 直接让 `import logger` 崩——
   domain 层都导入 logger，等于全应用起不来。
2. **彩色格式化污染文件日志**：`ColoredFormatter.format` 永久
   改写 `record.levelname`；同一 record 按 handler 顺序逐个
   格式化，console 先跑，文件 handler 随后写出带 ANSI 转义的
   levelname，`%(levelname)-8s` 对齐也失效（实测复现）。
   非 tty（CI、stderr 重定向）同样上色。
3. **root handler 无差别清理**：`_setup_logging` 删除 root 全部
   handler（嵌入方/pytest 的一并删），且被替换的 file handler
   不 close——fd 泄漏，Windows 上旧日志文件保持锁定、轮转/删除
   受阻。

修复第 1 条时撞出第四个问题：`config/__init__.py` 急切导入
`runtime_config`，而 `runtime_config` 导入 `utils.logger`——
logger 先被导入时，哪怕惰性导入叶子模块 `config.app_paths`，
也会经包 `__init__` 绕回半初始化的 logger 循环崩溃（实测）。

## 决定

1. **路径单点**：`app_paths.log_file_path()` =
   `user_data_dir() / "logs" / "app.log"`（Linux
   `~/.local/share/typetype/logs/`、Windows
   `%APPDATA%\TypeType\logs\`、macOS
   `~/Library/Application Support/TypeType/logs/`，XDG 覆盖同
   ADR-651）。`TYPETYPE_LOG_FILE` 环境变量可覆盖（排障/CI 指定
   落点）。旧 `~/.typetype/app.log` 不迁移——日志是诊断数据，
   轮转即弃；旧目录不再新建。
2. **格式化不污染**：`ColoredFormatter` 上色后在 `finally` 恢复
   `record.levelname`；新增 `use_color`，console handler 按
   stream `isatty()` 决定——非终端输出纯文本。
3. **只替换自有 handler**：自装 handler 打 `_typetype_owned_handler`
   标记，重装时只移除并 close 带标记的（标记在 handler 本体上，
   模块 reload 后仍认得）；外来 handler 不动。
4. **文件日志降级不崩导入**：路径解析 + 建目录 + 建 handler
   全包 `except (OSError, RuntimeError)`，失败只警告、console
   照常。
5. **`config` 包导出惰性化（PEP 562）**：`RuntimeConfig` /
   `TextSourceConfig` / `TextSourceEntry` 改 `__getattr__`
   字面量导入（非 `import_module` 变量名形态，分层门禁
   ADR-494 口径不变）。叶子模块（`app_paths` 等）从此可被
   任何层导入而不拖入兄弟模块副作用，与 ARCHITECTURE 分层
   例外「叶子模块可被任何层导入」的声明对齐——此前声明与
   实现不一致，靠导入顺序侥幸没崩。logger 侧仍惰性导入
   `app_paths`（双保险）。

6. **去色揭开的退出期噪声一并修掉**：全量首跑场景噪声门禁红——
   ui_probe 退出期 stderr 解析正则期望 `[WARNING]` 纯文本，此前
   ANSI 上色让它永远匹配不上，退出期警告被整段掩盖（HEAD 对照
   实测绿、去色后红，机制坐实）。被掩盖的真缺陷两条：
   `theme.qml` 的 ThemeManager 守卫只判 `undefined`，退出期
   context property 先清成 `null`，绑定重算对 null 调
   `get_theme_name()` 刷 TypeError（守卫加 null 判、
   `getTheme()` 无管理器静默回退当前主题）；`TextArea.qml`
   background `anchors.fill: parent` 与 implicitHeight 推导成环
   刷 anchor loop（删锚定，Control 自动设 background 尺寸）。
   解析器侧再剥一层 ANSI 防回归掩盖。RinUI 改动记
   LOCAL_MODIFICATIONS 修改 9。

## 影响

- 日志位置变更（用户可见面）：见决定 1；CHANGELOG 记一条。
- 新增 `tests/test_logger_closure.py` 9 则收口测试：格式化不
  污染、无色模式、路径归一、环境覆盖、HOME 不可解析降级、
  外来 handler 保留 + 自有 close 不累积、config 惰性导出、
  旧硬编码路径不再出现。
- 无界面变化，不附截图。
