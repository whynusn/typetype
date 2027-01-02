# ADR-783: 相对临时目录预检——更新暂存与脚本临时文件不再落进启动目录

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–782）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，远端 CI 仍是旧 head 的结果，
> ADR-726–782 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3`、hub PR #2 远端 `c525c27`
> 公开 API 实查，hub verify 无签名为既有
> 治理例外；voyager 不在线（SSH Connection
> closed），三仓积压待推。

## 背景（实证）

- ADR-780/781/782 收了 PATH、动态链接器与
  Qt 代码加载路径的 cwd 相对条目，同一
  cwd 解析面还有临时目录一侧此前无人
  判定：`TMPDIR` / `TMP` / `TEMP` 为相对值
  且该目录在当前目录下存在时，Python
  `tempfile`（依次查三变量）与 Qt
  `QDir.tempPath()`（查 `TMPDIR`）都按
  当前目录解析。开发环境常全局带
  `TMPDIR=./tmp` 之类相对值，从不可信
  目录（下载目录、解压的压缩包、共享
  目录）启动时，本应用的临时文件随之
  落进该目录。
- 实测：cwd 下建 `tmp/` 后
  `TMPDIR=./tmp` 时 `tempfile.gettempdir()`
  与 `QDir.tempPath()` /
  `QStandardPaths` TempLocation 均指向
  cwd/tmp，`mkdtemp` 在其中建目录；本
  应用三处 `mkdtemp` 消费面——更新下载/
  暂存目录、updater 副本目录（复制后
  执行）、OTT 沙箱脚本临时目录——全部
  走此口径。相对值指向不存在目录或
  普通文件时 tempfile 本就回落系统临时
  目录（实测 `./nonexist`、`./afile` 均
  回落 `/tmp`）；相对 `XDG_RUNTIME_DIR`
  实测被 Qt 当未设置忽略（回落临时目录
  下 runtime 子目录），不在本轮判定。

## 决策

- `inherited_state` 同单点扩
  `sanitize_relative_temp_env`：main 最前
  （worker 分发与一切临时目录使用之前）
  判定三个变量，非空相对值整变量剔除并
  明说，回落系统临时目录，子进程继承
  净化后环境。
- 逐字保留：未设、空串、绝对值（含
  不存在，tempfile 自行回落）。逃生开关
  `TYPETYPE_KEEP_RELATIVE_TEMP_DIR=1`
  整段跳过（确需相对临时目录的开发形态
  自担）；bootstrap() 程序化调用不改
  宿主环境；守卫不成为新启动失败源。
- 已知局限：绝对路径指向可写共享目录
  是用户显式配置，不在此判定（同
  ADR-780）；`XDG_CACHE_HOME` 等相对值
  已由 ADR-745 口径忽略，不重复判定。

## 影响

- 带相对临时目录从不可信目录启动的
  用户，启动时看到明说警告后照常运行，
  更新暂存/updater 与沙箱脚本临时文件
  改落系统临时目录；正常环境（未设/空/
  全绝对）逐字不变、无警告。界面无可见
  变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （133 → 135）：判定矩阵（未设/空串/绝对
  不动、三变量相对值剔除、逃生开关不动）
  与子进程形态（`TMPDIR=./tmp` 警告播满、
  逃生开关不警告播满、`--help` 退出 0
  警告走 stderr、接线顺序在 worker 分发
  之前且 bootstrap 不改宿主）；safe_write
  计数 23 → 24。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
