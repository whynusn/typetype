# ADR-669: 子进程输出有界读取收口——上限查在全量读入之后等于没有上限

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `utils/subprocess_output.py`（新增单点）+
> `integration/ott_script_client.py`（L3 脚本沙箱）、
> `integration/ott_dsl.py`（regex worker）、
> `integration/wayland_clipboard_reader.py`（wl-paste）、
> `config/font_setup.py`（fc-list）、
> `integration/system_identifier.py`（loginctl）、
> `integration/ott_script_runner.py`（seccomp 探针内联版）
> 前置：ADR-663/664/666 收了远程响应体、本地文件与总时长；
> 子进程管道输出是同类无界物化面。开轮查 CI：typetype
> PR #55 远端仍 75e2d28，三平台红为已知（ADR-648 已修、
> ADR-640–668 未推）；voyager SSH Connection closed，
> 待推积压不变（typetype 75e2d28..f54c9b8 + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实测：子进程 0.69s 向 stdout 写出 256 MiB，
`communicate()` 把它全量读入父进程（RSS 涨到 524 MiB）
之后，L3 脚本沙箱才查 `STDOUT_MAX_BYTES`（10 MiB）——
检查在物化之后，等于没有上限。脚本执行超时 30s，
`RLIMIT_FSIZE` 不管管道，恶意或失控的第三方脚本可在
超时前把数 GiB 灌进主进程内存；stderr 更无上限，成功
与失败路径都全量保留后只取最后一行做摘要。同款形态
散布全部子进程面：regex worker、wl-paste（剪贴板文本
无上限）、fc-list、loginctl、seccomp 探针一律
`capture_output=True` 全量读入。

## 决策

- **有界单点** `utils/subprocess_output.run_bounded`：
  双读线程 `read1` 逐块边读边计字节（跨平台，Windows
  管道不支持 select），stdin 独立写线程防管道写阻塞，
  总时长 deadline 到期 kill 并收尸。启动失败抛 OSError、
  管道读错误抛 OSError，与原 `subprocess.run`/
  `communicate` 失败口径一致。
- **stdout 超限即 kill**：结果本就会被拒绝，不等子进程
  写完；保留已读的上限内字节并置 `stdout_overflow`。
  恰达上限不算超限，上限 +1 字节即超。
- **stderr 只留尾部、继续排空**：异常摘要取最后一行，
  尾部保留（脚本 256 KiB、其余 64 KiB）信息不丢；
  stderr 刷屏不 kill、不改变成功语义（原口径成功时
  stderr 本就被忽略），置 `stderr_overflow` 供调用方知情。
- **各面限额**：L3 脚本 stdout 沿用 10 MiB；regex
  worker 8 MiB（输入 ≤10k 字符，合法结果远小于此）；
  wl-paste 32 MiB 与本地文本物化面同口径（ADR-664），
  超限不截断（截断静默丢内容）、回退 Qt 剪贴板；
  fc-list 8 MiB、loginctl 64 KiB，超限/超时按原失败
  回退（subset 字体 / Unknown 显示服务器）。
- **seccomp 探针内联版**：runner 独立运行不 import
  包内模块，内联 select 有界读（该路径仅 Linux），
  超 64 KiB 或 2s 未完 kill 按不可用计。
- **语义变化一处**：脚本 stdout 非法 UTF-8 原来在
  `communicate(text=True)` 抛 UnicodeDecodeError 穿透
  调用方，现按 `errors="replace"` 解码后走既有
  bad_json 拒绝路径——失败可见、不崩主流程。
- wl-paste 的 `command_runner` 注入缝删除，生产与
  测试统一走有界路径；updater 的 DEVNULL Popen 不读
  输出，不在口径内。

## 已知局限

- Qt 剪贴板回退路径的文本已由 Qt 物化在本进程内，
  本轮只收 wl-paste 子进程面；Qt 侧超大剪贴板仍由
  载文分段路径承接。
- stderr 排空丢弃仍消耗子进程 CPU 到其自然结束或
  总时长 deadline；stdout 超限已 kill，stderr 单独
  刷屏的 CPU 消耗有界于各面超时。
- 读线程 join 上限 5s：子进程被 kill 后管道应 EOF；
  若孙进程继承管道写端不放（脚本沙箱禁 fork，其余
  面为系统工具），线程 daemon 不阻塞退出，结果以
  已收集字节为准。

## 验证

- 新增 `tests/test_adr669_subprocess_output.py` 11 则：
  256 MiB 洪流在 1 MiB 上限处 kill（<5s、保留恰上限
  字节）、恰达上限放行/+1 拒绝、stderr 洪流留尾且
  成功语义不变、超时 kill、512 KiB stdin 回环、子进程
  早关 stdin 不报错、启动失败 OSError、退出码保留、
  regex worker 真通道仍通、AST 盘点锁死
  `capture_output`/`communicate` 全仓清零与裸
  `subprocess.Popen/run` 只许三处登记点。
- 既有替身测试同步新接口（wayland/adr540/adr549/
  adr556/adr591/ott_script_client），语义断言不变。
- 无界面变化（子进程读取层收口，QML 无改动）。
