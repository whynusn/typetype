# ADR-777: 错模式与异步信号标准流预检——只读 stdout 不再静默假成功、stdin 数据到达不再 SIGIO 杀进程

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–776）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为
> 2026-12-08 旧 COMMENTED；远端 CI 仍是旧
> head 的结果，ADR-726–776 修复全在本地待推）；
> texts PR #2 远端 `52f9bb3` CI success、hub
> PR #2 远端 `c525c27` CI failure 为 verify
> 无签名既有治理例外（公开 API 实查）；
> voyager 不在线（SSH Connection closed），
> 三仓积压待推。

## 背景（实证）

- 标准 fd 的访问模式跨 exec 保留：父进程把
  只读文件 dup 到 stdout 时 `--help` 写出
  EBADF 被 safe_write 吞掉，静默零输出退出
  0（假成功）；只读 stderr 让未知参数的错误
  说明整段丢失（退出 2 零输出）；只写 stdin
  让 regex worker 读不到输入以 `bad_input`
  失败。ADR-756 只修缺失流、ADR-776 只清
  O_NONBLOCK，模式面无人判定。
- O_ASYNC 同为打开文件描述状态、跨 exec
  保留：stdin 管道带 O_ASYNC 且属主为本
  进程时，数据一到 SIGIO 默认杀进程——探针
  实证播种 30 时退出 -29，无 flush、无说明。
- 同轮排除的环境面：`COLUMNS` 0/1/2/负数/
  非数/巨值下 `--help` 逐字正常（帮助文本
  固定排版不读终端宽）；非法 UTF-8 argv 判
  未知选项退出 2 并明说；stdout O_DIRECT
  在 tmpfs 上照常写出（对齐要求被文件系统
  忽略，本机无法实证咬人，不预检）；stderr
  O_ASYNC 写入不产生信号、正常播满。
  O_PATH/目录形态的标准 fd 在解释器预初始
  化 `init_sys_streams` 即 fatal（退出 1），
  应用代码够不着，记局限。

## 决策

- `inherited_state` 同单点扩
  `repair_wrong_mode_standard_fds`：stdin
  只许 O_RDONLY/O_RDWR、stdout/stderr 只
  许 O_WRONLY/O_RDWR，错模式 fd 以 devnull
  占位（既有 sys 流对象随之落到 devnull，
  不再 EBADF）并明说；警告路由到未被修复
  的输出流（stderr 被修复时走 stdout）保
  可见。模式正确逐字不动；Windows 不动；
  单 fd 失败降级跳过。
- `clear_nonblocking_standard_fds` 同单点
  扩清 O_ASYNC（与 O_NONBLOCK 同为打开文
  件描述状态），警告文案同步「非阻塞/异步
  信号」；其余标志保留。
- 接线在 main 入口最前（继承状态预检同处、
  worker 分发与一切判定之前）；逃生开关
  `TYPETYPE_KEEP_WRONG_MODE_STDIO=1` /
  `TYPETYPE_KEEP_NONBLOCK_STDIO=1` 分别
  整段跳过；bootstrap() 程序化调用不改
  宿主 fd。

## 影响

- 被错模式或异步信号标准流拉起的用户启动
  时看到明说警告后照常运行，不再静默丢判
  定输出或数据到达即被杀；正常拉起逐字不
  变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （121 → 123）：判定矩阵（错模式修复、合
  法不动、O_ASYNC 同清、逃生/Windows/失败
  降级）与子进程形态（只读 stdout 警告走
  stderr 退出 0、只读 stderr 警告改道
  stdout 退出 2、逃生开关无警告、O_ASYNC
  清除后播满存活、逃生开关 SIGIO 原样杀
  进程、接线顺序）；safe_write 计数不变
  （警告走变量流）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
