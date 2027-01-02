# ADR-760: 标准流编码预检——中文判定输出不再静默消失/变转义串

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–759）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查
> check-runs success）、voyager 不在线，
> ADR-726–759 修复全在本地待推。本轮补继承
> 进程状态的编码面：ADR-746 管文件系统编码、
> ADR-756 管标准流缺失/破裂管道，标准流自身
> 的编码没人判定。同轮探针排除：
> `PYTHONWARNINGS=error`、`PYTHONDEVMODE=1`
> 正常拉起；`QML_IMPORT_PATH`/
> `QML2_IMPORT_PATH`/`QT_PLUGIN_PATH`/
> `QT_QPA_PLATFORM_PLUGIN_PATH` 指向不存在
> 目录、`PATH=`、`SHELL=/nonexistent/sh`
> 均正常拉起（Qt/既有降级吸收）。

## 背景（实证）

- 父进程带 `PYTHONIOENCODING=ascii`（或
  `cp1252`/`iso8859-1`，Windows 控制台代码页
  同类）拉起时，stdout 是 strict 的窄编码：
  `typetype --help` 的中文写出即抛
  UnicodeEncodeError，被 ADR-756 的
  `safe_write` 当破裂管道吞掉——退出 0、
  零字节输出，静默假成功。`gbk` 能装下中文
  但字节与后续 UTF-8 日志不一致。
- stderr 是 backslashreplace：未知参数/无
  显示/单实例的错误说明变成
  `\u9519\u8bef: \u672a\u77e5...` 转义串，
  用户看不懂、出路说明等于没说。
- 既有 `font_setup.ensure_utf8_stdio` 早已
  定下政策（stdout/stderr 切 UTF-8 +
  errors="replace"，防 RinUI 启动 print
  崩），但它在 main 模块 Qt 导入之后才执行；
  CLI/显示/单实例/Qt 环境判定全在其之前，
  判定输出享受不到。

## 决策

- 单点收进 `utils/inherited_state`：
  新增 `ensure_utf8_output_streams`，与旧
  `ensure_utf8_stdio` 同政策——stdout/stderr
  reconfigure 为 UTF-8 + errors="replace"；
  stdin 不动（worker 协议自有口径：regex
  通道 ensure_ascii、script-runner 自强制
  UTF-8）。无 reconfigure（StringIO 等）、
  流为 None、切换抛错一律保持原样降级，
  守卫绝不成为启动失败源。
- 接线：`ensure_inherited_process_state`
  在标准流占位之后、umask 之前调用，即
  main 入口最前——worker 分发、locale
  自重启、一切判定输出之前。`--help`
  本身即受益，不再零输出。
- `font_setup.ensure_utf8_stdio` 改为委托
  该单点（幂等重切），政策只剩一份；
  bootstrap() 程序化调用仍不改宿主进程
  的流（同 ADR-756 口径）。

## 影响

- `PYTHONIOENCODING=ascii/cp1252/gbk`
  下 `--help` 输出完整中文（UTF-8）、
  `--bogus` 错误说明中文可读退出 2、
  无显示错误说明中文可读退出 1 零播种。
  正常 UTF-8 环境逐字不变。界面无可见
  变化，无截图。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （82 → 86）：切换矩阵（ascii 真流切后
  写中文、无 reconfigure/失败/None 降级）、
  三种窄编码子进程 `--help`/`--bogus`
  字节级 UTF-8 断言、ascii 下显示错误
  说明 + 零播种、接线顺序 + font_setup
  委托单点 + bootstrap 不改宿主。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
