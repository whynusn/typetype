# ADR-773: SSL 密钥日志预检——坏掉的 SSLKEYLOGFILE 不再裸 traceback

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–772）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、CI success、无新评审，Copilot 评审仍为
> 旧 COMMENTED）；texts PR #2 远端 `52f9bb3`
> 公开 API 实查 CI success，hub PR #2 远端
> `c525c27` CI failure 为 verify 无签名既有治理
> 例外；voyager 不在线（SSH Connection closed），
> ADR-726–772 修复与 texts/hub 提交全在本地待推。

## 背景（实证）

- 开发者为 Wireshark 抓包解密常在 shell profile
  全局设 `SSLKEYLOGFILE`；目录被删、换机后路径
  失效、指向目录时，CPython
  `ssl.create_default_context` 给 context 赋
  `keylog_filename` 直接抛 `FileNotFoundError` /
  `IsADirectoryError`。全仓 httpx 客户端都带
  `trust_env=False`，但 httpx 建 SSL context 走
  `ssl.create_default_context`，该变量不归
  trust_env 管、照样被读。实测（offscreen 隔离
  HOME）：`SSLKEYLOGFILE=/nonexistent-dir/key.log`
  时播种约 30/114 文件后在 `create_infra` 建第
  一个 httpx 客户端处裸 traceback 退出 1。
  ADR-769 曾记「SSLKEYLOGFILE 坏路径启动期不
  复现不作判定面」，本轮实测复现——客户端在
  bootstrap 期即建，此前判定有误，本轮纠正。
  空串 ssl 自行忽略、`/dev/null` 与相对可写
  路径正常。
- 同轮排除的环境面（均正常播满 114 拉起）：
  `FONTCONFIG_FILE` 不存在/坏 XML（fontconfig
  自行明说降级）、`DBUS_SESSION_BUS_ADDRESS`
  失效、未知 `QT_IM_MODULE`、`XDG_RUNTIME_DIR`
  不存在、`TMPDIR` 只读/相对、`XDG_CACHE_HOME`
  相对、未知 `QT_QPA_PLATFORMTHEME`、
  `XCURSOR_SIZE=999999`、`PYTHONINTMAXSTRDIGITS=640`、
  `GIT_DIR`/`GIT_WORK_TREE` 失效、`SHELL`
  不存在、`PATH` 未设、`USER`/`LOGNAME` 未设、
  `OPENSSL_CONF` 坏值。`PATH=""` 播 113 且
  loginctl 探测警告明说、自行降级，不预检。
  `PYTHONHASHSEED=abc` / `PYTHONMALLOC=bad` /
  `PYTHONINTMAXSTRDIGITS=100` 在解释器预初始化
  期 fatal、进程内预检够不着，记局限（同
  PYTHONHOME 口径）。

## 决策

- 新增 `ssl_keylog_preflight.sanitize_ssl_keylog_env`
  单点：变量非空时以 ssl 同口径探可写性
  （`O_WRONLY|O_CREAT|O_APPEND` 打开即关，
  `O_NONBLOCK` 防指向 FIFO 时探针挂死；新建
  文件 mode 0o600，密钥日志不该宽权限）。
  探不过从环境剔除该变量、明说路径/原因/出路
  后照常启动——坏掉的调试变量不拖死应用，
  网络功能不受影响。空串/未设置/探得过逐字
  不动。
- 接线在 main 入口 worker 分发之前（worker 与
  脚本子进程继承净化后环境）；逃生开关
  `TYPETYPE_KEEP_SSL_KEYLOG=1` 整段跳过；
  bootstrap() 程序化调用不改宿主环境；探针抛
  非 OSError 时降级放行，守卫不成为新失败源。

## 影响

- 全局设了失效 `SSLKEYLOGFILE` 的用户启动时
  看到一条明说警告后正常使用，不再面对与真实
  原因对不上的裸 traceback；合法密钥日志照常
  写（探针预建 0o600 文件）；正常环境逐字
  不变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （113 → 115）：剔除矩阵（未设/空串/合法
  0o600/父目录不存在/指向目录/逃生开关/探针
  异常降级/回显清洗）与子进程形态（坏路径
  警告后播满无 traceback、逃生开关原样退出 1、
  合法路径无警告且日志非空、接线顺序）；
  safe_write 计数 13 → 14。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
