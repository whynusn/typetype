# ADR-778: 环境配置文件预检——指向 FIFO/特殊设备不再启动无限挂死

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–777）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，远端 CI 仍是旧 head 的结果，
> ADR-726–777 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3` CI success、hub PR #2 远端
> `c525c27` CI failure（schema 旧 tag 与 verify
> 无签名，ADR-012/013 修复在本地待推、verify
> 为既有治理例外，公开 API 实查）；voyager
> 不在线（SSH Connection closed），三仓积压
> 待推（typetype 139 个提交、texts 1 个、
> hub 2 个）。

## 背景（实证）

- 继承环境里启动期会被整文件读取的配置变量
  若指向 FIFO，读取方打开即阻塞等待写入方，
  启动无限挂死且零输出：实测（offscreen 隔离
  HOME）`OPENSSL_CONF` 指向 FIFO 播种 0、
  `FONTCONFIG_FILE` 与 `QT_QUICK_CONTROLS_CONF`
  指向 FIFO 各播种 30 后 20 秒不返回、无任何
  stderr；`FONTCONFIG_FILE=/dev/zero` 同款挂死
  （无尽读取），`OPENSSL_CONF=/dev/zero` 播满
  但拖到 15.4 秒。不存在/目录/坏内容形态各库
  自行明说降级（ADR-763/765/773 已排除），
  唯独特殊文件形态无人判定。全局环境里把
  这类变量指到管道/设备并不常见，但一旦发生
  症状是「双击没反应、终端零输出」，与自身
  设置完全对不上号。
- 同轮排除的环境面：`OPENSSL_CONF` 坏内容
  （垃圾字节）播满 114 正常；失效
  `DBUS_SESSION_BUS_ADDRESS` 指向只接受不回
  话的 unix socket 播满正常；`SSLKEYLOGFILE`
  指向 FIFO 已由 ADR-773 探写 ENXIO 剔除
  明说；`XAUTHORITY` 指向 FIFO 在 offscreen
  下播满（xcb 未启用，真 X 会话未实证，不
  判定）；`FONTCONFIG_FILE` 指向目录播满正常。
  文件形 `TZ`（`:/path` 或 `/path`）指向 FIFO
  同样挂死，但挂点在解释器初始化的 tzset
  （`python3 -c` 同挂），应用代码够不着，
  同 `PYTHONHOME` 失效记局限；`TZ=:/dev/zero`
  解释器可存活，不构成判定面。

## 决策

- `inherited_state` 同单点扩
  `sanitize_special_env_files`：对
  `OPENSSL_CONF` / `FONTCONFIG_FILE` /
  `QT_QUICK_CONTROLS_CONF` 只 stat 不打开
  （判定本身永不阻塞）——存在且非普通文件、
  非目录、非 /dev/null（空配置的合法写法）
  时整变量剔除并明说，按各库默认继续启动；
  普通文件、目录、不存在、空串逐字不动
  （各库对这些形态自行明说降级，不重复判定）。
- 接线在 main 入口最前（继承状态预检同处），
  必须排在一切 ssl 导入之前：ADR-773/774
  预检导入 ssl 时 OpenSSL 已读
  `OPENSSL_CONF`，排其后连警告都出不来
  （实测初版排 ssl 预检之后三变量同指 FIFO
  仍播种 0 挂死，提前后播满 114）。
  逃生开关 `TYPETYPE_KEEP_SPECIAL_ENV_FILES=1`
  整段跳过；bootstrap() 程序化调用不改宿主
  环境；子进程继承净化后环境。

## 影响

- 环境配置文件变量指向管道/特殊设备的用户
  启动时看到明说警告后照常运行，不再无限
  挂死零输出；正常环境逐字不变。界面无可见
  变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （123 → 125）：判定矩阵（FIFO//dev/zero/
  socket 剔除、普通文件/目录//dev/null/不存在/
  空串不动、TZ 不判定、逃生开关）与子进程
  形态（三变量同指 FIFO 警告明说播满存活、
  逃生开关原样挂死播种不足、接线顺序在 ssl
  预检与 worker 分发之前）；safe_write 计数
  18 → 19。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
