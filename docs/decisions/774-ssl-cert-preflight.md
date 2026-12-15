# ADR-774: SSL 证书环境预检——失效的 SSL_CERT_FILE/DIR 不再把信任库压到零

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–773）。
> PR #55 远端 head `8d1a345` 未变（PAT/公开 API
> 实查：open、无新评审，Copilot 评审仍为旧
> COMMENTED；远端 CI 测试 job 红在旧 head 上，
> ADR-726–773 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3` 公开 API 实查 CI success，hub
> PR #2 远端 `c525c27` CI failure 为 verify 无
> 签名既有治理例外；voyager 不在线（SSH
> Connection closed），三仓积压待推。

## 背景（实证）

- 企业代理/自备 CA 场景常在 shell profile 全局设
  `SSL_CERT_FILE`（或 `SSL_CERT_DIR`）；目录被删、
  换机后路径失效、指向无证书文件时，OpenSSL 静默
  加载 0 张 CA 不报错。实测：双变量失效（或单
  `SSL_CERT_FILE` 失效且平台无默认哈希目录，如
  Windows/macOS 常见形态）时
  `ssl.create_default_context().cert_store_stats()`
  为全 0，本地 TLS 实证验证必败
  `CERTIFICATE_VERIFY_FAILED`；剔除两变量后恢复
  系统默认 121 张。空串同为失效形态。
- 故障面自相矛盾：httpx 客户端走 certifi 照常
  工作，urllib 路径（OTT 注册表/hub 抓取
  `urlopen_with_redirect_policy`，默认 context）
  一切 HTTPS 验证全败，用户无从把「开源文库刷不
  出来」与一个失效的调试/企业变量联系起来。
- 判定不能只看 stats：capath 哈希目录是惰性查找，
  stats 恒 0 也能验证（本地 CA 哈希目录实证连通）；
  `SSL_CERT_FILE` 坏但默认 capath 可用时（Linux
  常见）验证其实正常，不得误剔。反之 capath 指向
  空目录/未 rehash 的 .pem 堆放目录时查找永远
  落空，stats 同样为 0 却是真零信任。
- 同轮排除的环境面（均正常播满 114 拉起）：
  已删除 cwd（仅 fontconfig 一条自明错误）、cwd
  无执行权限/只读、`QSG_RHI_BACKEND`/
  `QSG_RENDER_LOOP` 未知值（Qt 自行明说回退）、
  `QT_QUICK_BACKEND=software`、`PYTHONBREAKPOINT`
  失效、`GSETTINGS_SCHEMA_DIR`/`GIO_MODULE_DIR`/
  `GTK_PATH`/`QT_PLUGIN_PATH` 不存在、
  `XAUTHORITY` 不存在、`MESA_LOADER_DRIVER_OVERRIDE`
  未知、`TZDIR`/`LOCALE_ARCHIVE` 不存在、
  `QT_WAYLAND_SHELL_INTEGRATION` 未知、
  `PYTHONSTARTUP` 不存在、`REQUESTS_CA_BUNDLE`/
  `CURL_CA_BUNDLE`/`NODE_EXTRA_CA_CERTS` 不存在
  （本应用不读）。

## 决策

- `ssl_keylog_preflight` 同单点扩
  `sanitize_ssl_cert_env`：以
  `ssl.get_default_verify_paths()` 解析结果判定
  ——cafile 供不出证书（非普通文件/不可读/无 PEM
  证书块，`O_NONBLOCK`+fstat 防 FIFO 挂死）且
  capath 无哈希条目（空目录/未 rehash 不算可用）、
  且两变量至少一个在场时，剔除两者恢复系统默认
  CA、明说原值与出路后照常启动。任一来源可用
  逐字不动；两变量都不在场不动手（系统本无默认
  CA 时如 Windows 证书存储口径不误判）。
- 接线在 main 入口 worker 分发之前（与 ADR-773
  同处，子进程继承净化后环境）；逃生开关
  `TYPETYPE_KEEP_SSL_CERT=1` 整段跳过；
  bootstrap() 程序化调用不改宿主环境；判定异常
  降级放行，守卫不成为新失败源。

## 影响

- 全局设了失效 `SSL_CERT_FILE`/`SSL_CERT_DIR`
  的用户启动时看到一条明说警告后 OTT 网络功能
  恢复系统 CA，不再面对半边网络静默全败；合法
  自备 CA（含 capath 惰性查找形态）逐字不动；
  正常环境逐字不变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （115 → 117）：零信任矩阵（双坏/无证书块+空
  目录/未 rehash 目录剔除，合法 PEM/哈希 capath/
  未设/逃生开关不动，回显清洗）与子进程形态
  （双坏警告后播满、逃生开关无警告、合法 CA 无
  警告、接线顺序）；safe_write 计数 14 → 15。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；
  三仓积压待推不变（typetype 本轮提交、texts
  `4d58bff`、hub `e6e7c38`）；hub verify 无签名
  维持治理例外。
