# ADR-780: 继承 PATH 预检——空/相对条目不再让当前目录假工具冒充系统工具

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–779）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，远端 CI 仍是旧 head 的结果，
> ADR-726–779 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3`、hub PR #2 远端 `c525c27`
> 公开 API 实查（open），hub verify 无签名为
> 既有治理例外；voyager 不在线（SSH
> Connection closed），三仓积压待推。

## 背景（实证）

- 应用以裸名拉起系统工具：`fc-list`（字体
  枚举，font_setup）、`loginctl`（显示服务器
  探测，system_identifier）、`wl-paste`
  （Wayland 剪贴板），查找走继承的 `PATH`，
  此前无人判定。POSIX 口径下空条目与 `.`
  都指当前目录，相对条目按执行时当前目录
  解析：shell profile 里 `PATH=.:$PATH` /
  `PATH=:$PATH` 的老写法、或包装脚本拼出的
  相对条目，都会让当前目录进入查找面。
- 实测（offscreen 隔离 HOME，cwd 放同名假
  脚本）：`PATH=.` 与 `PATH=:/usr/bin:/bin`
  两形态启动即执行 cwd 里的假 `fc-list` 与
  假 `loginctl`（marker 双双落盘，播满
  114/113）；从下载目录/解压的压缩包/共享
  目录启动时，目录里预置的同名脚本即以用户
  身份执行。`wl-paste` 启动期不调用、读
  剪贴板时同面。`PATH` 为空串时
  `os.get_exec_path` 返回 `['']`，查找面
  只剩当前目录：真工具全找不到（实测
  loginctl 探测警告、字体/剪贴板降级），
  假工具照样执行。
- 同轮排除的环境面（播满 114 存活）：已删
  cwd、PATH 未设（解释器用 defpath）、
  nice 19、`RLIMIT_LOCKS=0`、
  `RLIMIT_MEMLOCK=0`、`LOCALE_ARCHIVE`
  指向 FIFO、`DBUS_SESSION_BUS_ADDRESS`
  指向 FIFO、`XAUTHORITY` 指向 FIFO
  （offscreen 不读）、`MALLOC_CHECK_=3`、
  `GLIBC_TUNABLES=glibc.malloc.check=3`、
  `SHELL` 失效/`USER`/`LOGNAME` 为空。

## 决策

- `inherited_state` 同单点扩
  `sanitize_inherited_path`：main 最前、
  worker 分发与一切子进程之前剔除 PATH 的
  空/相对条目并明说（列出被剔条目），子
  进程继承净化后环境。绝对条目逐字保留
  （含不存在、重复、`/tmp` 之类可写目录
  ——那是用户显式配置，不在此判定）。
- 剔完为空（PATH 为空串或只剩相对条目）
  时回落 `os.defpath`（/bin:/usr/bin），
  真 `fc-list`/`loginctl`/`wl-paste`
  仍可达；PATH 未设逐字不动（解释器查找
  本就用 defpath）。
- 逃生开关 `TYPETYPE_KEEP_INHERITED_PATH=1`
  整段跳过（确需相对条目如
  `node_modules/.bin` 的开发形态自担）；
  Windows 的 PATH 语义与 CreateProcess
  当前目录查找不同，不动记局限；
  bootstrap() 程序化调用不改宿主环境；
  写入失败降级放行，守卫不成为新启动
  失败源。`--help` 时警告走 stderr、
  帮助照常输出退出 0。

## 影响

- 带空/相对 PATH 条目从不可信目录启动的
  用户，启动时看到明说警告后照常运行，
  当前目录假工具不再冒充系统工具执行；
  PATH 为空串时真工具恢复可达；正常
  PATH（全绝对）逐字不变、无警告。
  界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （127 → 129）：判定矩阵（未设/空串/`.`/
  空条目/相对混排/全绝对/不存在与重复
  绝对保留/逃生开关/Windows 不动）与
  子进程形态（PATH=. 警告播满且 cwd 假
  工具零执行、逃生开关假 fc-list/loginctl
  原样被执行且无警告、`--help` 退出 0、
  接线顺序在 worker 分发之前且 bootstrap
  不改宿主）；safe_write 计数 21 → 22。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
