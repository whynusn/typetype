# ADR-788: macOS CI 残差收口——平台默认值不再假警告、venv 自重启走对解释器

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-785（`bb410b2a`）推送后
> PR #55 CI 二轮 macOS 结果收口。

## 背景（实证）

ADR-786 记「macOS 2 failed」是误数：双事件两轮
日志实查 macOS 分别 7 / 8 failed（Linux 1、
Windows 超时取消）。字体别名噪声（786 已修）与
keyboard-nav 场景间歇抖动（1/2 轮出现，仍记
既有抖动）之外，6 条 launch 失败同属一类：
**把 Linux 的平台默认值/工具面当成三平台前提**，
且其中数条是真产品问题——macOS 用户每次启动
都会吃假警告：

1. **CPU 上限无穷形态**：macOS `RLIM_INFINITY`
   是 INT64_MAX 不是 -1，抬升后警告印出
   「上限为 9223372036854775807 秒」，
   「已抬升为无上限」分支永不命中。
2. **进程数警告线**：当前任务数数不到的平台
   （macOS 无 /proc）按 4096 目标判警告，而
   macOS 每用户软上限默认仅 1333–2000，
   每次启动假警告。
3. **栈警告线**：macOS 主线程栈默认 8176 KiB，
   低于 8 MiB 抬升目标 16 KiB，按目标判警告
   同样每次启动假警告（日志实证）。
4. **不可写目录标签**：配置/数据同根
   （macOS/Windows）探针去重后只报「配置目录」，
   用户会以为数据还落得了盘；测试断言两处
   分别警告在 darwin 永不成立。
5. **PYTHONEXECUTABLE 自重启**：venv 形态下
   `sys._base_executable` 是 venv 外宿主解释器，
   拿它自重启丢 site-packages，播种 1/33 后
   PySide6 导入崩——自重启把「能救」变「必崩」。
6. **测试前提面**：macOS 管道 O_ASYNC 不投递
   SIGIO（逃生开关 wait 满 30 秒超时）；fc-list
   在 darwin 早退、loginctl 非 macOS 工具，
   PATH 假工具执行前提不成立。

## 决策

- **CPU 无穷归一**：生效值等于平台无穷或
  ≥2^62 时状态统一记 -1，警告/危险判定口径
  不变。
- **进程数警告线分平台口径**：当前数可数时
  仍为当前+128；数不到时生效值 <512 才警告
  （应用稳态约 8 线程，危险判定仍靠 16 线程
  实探）。
- **栈警告线独立于抬升目标**：新单点
  `stack_limit_warning`，生效值 <4 MiB 才警告，
  危险线（256 KiB）下只退出不重复警告；
  main 改走该单点。
- **探针标签合并**：同目录去重只探一次，
  失败标签合并为「配置目录/数据目录」明说
  两处同堵。
- **venv 自重启走 venv 解释器**：`VIRTUAL_ENV`
  在场且其 bin/python（Scripts/python.exe）
  存在时，值恰等于它视为正确不动、不一致时
  以它自重启、降级时 sys.executable 修回它；
  无 venv 时维持 base 口径。
- **测试前提按平台给齐**：wrong-mode 逃生
  SIGIO 杀进程断言、inherited-path 假工具
  执行断言只在 Linux 判，darwin 验不警告+
  播满/存活；unwritable darwin 断言合并标签。

## 后果

- macOS 正常启动不再刷进程数/栈两条假警告；
  真余量薄（<512 / 栈 <4 MiB）仍警告。
- 从宿主进程继承坏 PYTHONEXECUTABLE 且在
  venv 中启动时，自重启后依赖包完整、播满。
- Linux 行为逐字不变（警告线在当前数可数时
  同旧口径；栈 512 KiB 形态仍警告）。
- keyboard-nav 场景抖动未在本 ADR 处理，
  待推送后 CI 三轮观察是否复现。
