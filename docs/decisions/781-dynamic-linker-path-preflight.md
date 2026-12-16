# ADR-781: 动态链接器路径预检——空/相对条目不再让当前目录假库顶替系统库

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–780）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，远端 CI 仍是旧 head 的结果，
> ADR-726–780 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3` CI success、hub PR #2 远端
> `c525c27` CI failure 为 verify 无签名既有
> 治理例外，公开 API 实查；voyager 不在线
> （SSH Connection closed），三仓积压待推。

## 背景（实证）

- ADR-780 收了继承 `PATH` 的空/相对条目，
  同一 cwd 查找面还有动态链接器一侧此前
  无人判定：`LD_LIBRARY_PATH` 的空条目
  （`:`、首尾冒号——shell 里
  `LD_LIBRARY_PATH=$LD_LIBRARY_PATH:/opt`
  在变量未设时拼出的正是首冒号）与相对
  条目都指当前目录，Qt 导入时加载的
  `libfontconfig` 等系统库会先在 cwd 找。
- 实测（offscreen 隔离 HOME，cwd 放假
  `libfontconfig.so.1`）：`LD_LIBRARY_PATH=:`
  与 `LD_LIBRARY_PATH=/usr/lib:` 两形态
  播种 1/114 后 PySide6 导入因假库缺符号
  裸 traceback 退出 1；带构造器的假库
  让 `fc-list` 子进程启动即执行假库代码
  后失败。`LD_PRELOAD=./evil.so` /
  `LD_AUDIT=./evil.so` 相对路径同面加载
  cwd 文件；裸库名 `LD_PRELOAD=evil.so`
  走系统缓存不查 cwd（cwd 有同名文件仍
  报 cannot open 忽略）。
- 关键约束：加载器在进程启动时就缓存
  搜索路径，事后删环境变量救不了本进程
  ——实测删 `LD_LIBRARY_PATH` 后 dlopen
  仍命中 cwd 假库、Qt 导入仍崩。故本
  预检不能只净化环境（ADR-780 的 PATH
  查找在 exec 时读环境，净化即生效），
  必须净化后自重启一次（同 ADR-768
  PYTHONINSPECT 口径）。
- 同轮排除（播满 114 存活）：
  `LD_LIBRARY_PATH` 整串为空（加载器
  忽略，与空条目不同）、绝对不存在
  目录、`DYLD_LIBRARY_PATH=.`（Linux
  不读）；`LD_PRELOAD` 不存在文件
  ADR-769 已排除。

## 决策

- `inherited_state` 同单点扩
  `sanitize_dynamic_linker_env`：main
  最前、一切库加载（ssl/Qt）与子进程
  之前、PATH 净化之前（免重启后警告
  重复）判定八个变量——目录表
  `LD_LIBRARY_PATH` / `DYLD_LIBRARY_PATH`
  / `DYLD_FALLBACK_LIBRARY_PATH` /
  `DYLD_FRAMEWORK_PATH` /
  `DYLD_FALLBACK_FRAMEWORK_PATH` 剔空/
  相对条目，对象表 `LD_PRELOAD` /
  `LD_AUDIT` / `DYLD_INSERT_LIBRARIES`
  剔带 `/` 的相对路径条目；明说被剔
  条目，净化后带防环标记
  `TYPETYPE_DYNAMIC_LINKER_REEXEC=1`
  自重启一次，子进程继承净化后环境。
- 逐字保留：绝对条目（含不存在）、
  `$ORIGIN`/`${LIB}`/`$PLATFORM` 等
  加载器令牌条目、macOS
  `@loader_path`/`@executable_path`/
  `@rpath` 条目、预载裸库名（走系统
  缓存）、整串为空与未设。剔完为空
  整变量删除。`LD_PRELOAD` 的空白
  分隔形态（glibc 口径）净化后统一
  冒号连接。
- 已重启过仍有危险条目、启动形态
  无法重构（`-c`/`-m`/stdin）或 exec
  失败时明说降级、按现状继续（环境
  已净化，子进程干净）；逃生开关
  `TYPETYPE_KEEP_DYNAMIC_LINKER_PATH=1`
  整段跳过（确需相对条目的开发形态
  自担）；Windows 的 DLL 查找语义
  不同，不动记局限；bootstrap()
  程序化调用不改宿主环境；守卫不
  成为新启动失败源。`--help` 时
  警告走 stderr、帮助照常退出 0。
- 已知局限：解释器本体启动时已加载
  的库（libc/libpython）若已被 cwd
  假库顶替，应用代码够不着；预载
  库构造器在第一 incarnation 已
  执行的副作用无法撤销，自重启只
  保后续加载干净。

## 影响

- 带空/相对链接器条目从不可信目录
  启动的用户，启动时看到明说警告、
  自重启一次后照常运行，cwd 假库
  不再顶替系统库；正常环境（全
  绝对/令牌/未设）逐字不变、无
  警告、无重启。界面无可见变化，
  无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （129 → 131）：判定矩阵（未设/空串/
  全绝对/令牌/裸库名不动、空相对混排
  剔除并自重启带防环标记、剔完删除、
  重启过只警告、逃生开关/Windows
  不动）与子进程形态（Linux：
  `LD_LIBRARY_PATH=:` + cwd 假
  libfontconfig 警告播满、逃生开关
  原样 Qt 导入崩退出 1、`--help`
  退出 0、接线顺序在 PATH 净化与
  worker 分发之前且 bootstrap 不改
  宿主）；safe_write 计数 22 → 23。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
