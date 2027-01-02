# ADR-739: CI 等价预检——单进程全量 + Windows 静态危害收口

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检。起因：PR #55 远端 head
> `8d1a345` 三平台测试仍红，修复（ADR-726–738）全在
> 本地、voyager 不在线推不上去。红的成因已修，但推送
> 后 CI 还会跑到本地六分片全量覆盖不到的面：单进程
> 全量（顺序污染）、annotate 插件、整仓 ruff、
> Windows/macOS 专属失败。本轮逐面预检，能修的先修，
> 免得推送后第二轮红。

## 背景（逐面实测）

- 单进程全量（CI Linux 口径：offscreen + 单进程
  pytest）：14767 passed / 0 failed，与六分片一致，
  无顺序污染。整仓 `ruff check .` / `format --check .`
  全过。annotate 插件 0.4.3 在 pytest 9.0.3 下加载
  与失败标注路径正常（探针含一则故意失败）。
- Windows 静态危害实锤 6 处（本地 Linux 跑不出）：
  1. ADR-529 测试子类化 `PosixPath`——Windows 实例化
     即 `NotImplementedError`。
  2. ADR-596 b13/b14 裸用 `signal.SIGALRM` /
     `signal.alarm`——Windows 无此常量/函数，
     `AttributeError`。
  3. ADR-723 两则 `S_IMODE` 权限位断言无守卫——
     Windows 权限位是合成的（0o666/0o444），断言
     0o600/0o644 必红（同仓 atomic_write/ota 已有
     posix_only 先例，此文件漏了）。
  4. update_adapter 的 bash 分支测试不钉平台——
     Windows CI 走 cmd 分支，断言 `/bin/bash` 必红
     （win32 分支测试都钉了，唯独它没钉）。
  5. ADR-545 断言 `args[0] == "cmd.exe"`，但 src 取
     `COMSPEC`——真 Windows 上是
     `C:\Windows\system32\cmd.exe`，必红。
  6. ui_probe 沙箱只改写 `HOME`——Windows 的
     `Path.home()` 读 `USERPROFILE`、platformdirs/Qt
     读 `APPDATA`/`LOCALAPPDATA`，隔离在 Windows
     上失效，验收会写进用户真实数据（与 env.py
     文档记载的 XDG 预置同类问题）。连带 ADR-615
     嵌套沙箱父目录断言在 Windows 也不成立。

## 决策

- 逐处按同仓既有口径修：Path 子类改子类化平台别名
  `Path`；信号处理测试传字面 signum + alarm 测试
  `skipif(not hasattr(signal, "alarm"))`；权限位
  断言收进 `os.name == "posix"` 分支（内容断言三
  平台照跑，不整测跳过）；bash 测试钉
  `sys.platform = "linux"`；cmd 断言与 src 同口径取
  `COMSPEC`；`apply_env_overrides` 增写
  `USERPROFILE`/`APPDATA`/`LOCALAPPDATA`（POSIX
  无人读、无害），嵌套沙箱断言随之三平台成立。
- 门禁进 `tests/test_ci_platform_closure.py`（+4
  则）：AST 扫测试禁 PosixPath/WindowsPath 名字、
  POSIX 信号 API 须带 hasattr 守卫、S_IMODE 文件
  须带 POSIX 守卫、沙箱 Windows 键行为断言。
  任一回潮本地即红，不等远端。

## 影响

- 产品代码只动 ui_probe 工具的 env 改写（Windows
  隔离从无效变有效），无界面变化。目标测试 318 +
  门禁 9 passed；全量见提交信息。
- CI 转绿仍须推送后远端重跑确证：macOS/Windows
  运行时特有失败（Qt 原生平台、文件锁语义等）
  静态预检覆盖不到的部分只能远端暴露。voyager
  不在线，三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
