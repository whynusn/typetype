# ADR-785: CI 三平台收口二轮——播种计数口径、同文件判定与平台前提

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，PR #55 首推新 head `4970c853`
> （ADR-783）后三平台 CI 首轮完整结果收口；
> ADR-784（`98ba2be5`）同批推送。

## 背景（实证）

2026-12-16 上午三仓积压经 voyager 推送后，PR #55
CI 在新 head 重跑：`ci.yml` 五项全绿；
Multi-Platform Tests Linux 16 failed / macOS
25 failed（Windows 见下）。texts PR #2 全绿；
hub PR #2 仅 verify 无签名一项（既有治理例外，
checksum 一致），不在本 ADR 范围。

失败归类与根因：

1. **播种计数把 Qt 缓存算进阈值**（Linux 16、
   macOS 11）：launch 测试以隔离 HOME 文件数
   >=100 判「播满拉起」。本地隔离实测 114 =
   数据 31 + 配置 2 + Qt QML/着色器缓存 81；
   CI 三平台缓存不落盘，恒 33/36 假红，且等待
   循环白等满期限（单测最长 240 秒）。
2. **大小写不敏感文件系统上变体清理删自己**
   （macOS）：字提示导入 `scheme.TXT` 覆盖既有
   `Scheme.txt` 时，落盘后变体清理只比字符串，
   把同一目录项的另一拼写当变体 unlink——导入
   报成功、载入 FileNotFound。文章只改自己
   大小写重命名同理被误判碰撞拒绝。
3. **QML 通用字体名 monospace 无替身**
   （macOS 场景噪声）：fontconfig 会映射通用名，
   macOS/Windows 的 Qt 找不到名为 Monospace
   的字体，每次启动刷 font family aliases 警告。
4. **测试前提在 macOS 造不出**：文件系统编码恒
   utf-8（ascii locale 两测）；preexec 里
   setrlimit(RLIMIT_AS/RLIMIT_STACK) 直接抛错
   （内存/栈两测）；配置目录走
   `~/Library/Application Support/TypeType` 而非
   XDG（单实例锁、不可写目录两测按 Linux 路径
   拼，应用看不见）；大小写变体双份共存前提
   在 APFS 不成立（adr686 三测）。

## 决策

- **播种计数口径单点**（测试层）：
  `_seeded_count(home)` 只数应用播种文件，
  排除 `.cache`/`Caches`/`cache`/`qmlcache`
  目录；播满阈值 `_SEEDED_FULL = 30`（本体
  33 留余量）。等待循环改「播满且稳定 3 秒」
  （`_full_and_settled`）：旧口径等缓存凑数
  天然带沉降期，新口径播种落完即达标，逃生
  开关形态（播种后才崩）须沉降期内自行退出、
  退出码如实，不被 terminate 成 -15。逃生
  开关退化证据改看各自后果（RangeError 洪泛、
  建不出线程、退出码、挂死存活），不再以
  播种数判——播种本体在退化形态下也能落满；
  文件大小上限形态播种真落不满，保留计数断言。
- **同一文件判定单点**（产品）：
  `file_scan.same_file`（os.path.samefile，
  不存在回 False）。字提示变体清理遇同文件
  只订正目录项大小写、不删；文章重命名碰撞
  判定按同文件放行只改自己大小写/NFC 形态。
- **monospace 替身登记**（产品）：
  `setup_app_font` 把通用名 monospace/Monospace
  登记为系统等宽字体（QFontDatabase FixedFont），
  三平台同口径，不再刷字体别名警告。
- **平台前提按平台给齐**（测试层）：单实例锁
  路径与 env 按 app_paths 口径分平台拼
  （Linux XDG / macOS Library / Windows
  APPDATA）；不可写目录 macOS 以 Library
  普通文件同堵配置与数据；ascii locale 与
  RLIMIT_AS/STACK 两组在 macOS 跳过并注明
  前提造不出；大小写变体双份前提以探针判定
  文件系统敏感性后跳过。

## 后果

- launch 测试等待不再依赖 Qt 缓存落盘，CI 与
  本地同口径，且每测省下等缓存的数秒至数分钟。
- 字提示导入与文章重命名在 APFS/NTFS 上不再
  自删/误拒；Linux 行为逐字不变（samefile
  对不同文件恒 False，清理路径不变）。
- 打字区回退字体在 macOS/Windows 解析为系统
  等宽字体，场景噪声门禁恢复干净。
