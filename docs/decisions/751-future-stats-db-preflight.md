# ADR-751: 字统计库未来版预检——旧版不降级改写新版库

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–750）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–750 修复全在本地待推。ADR-750 补了版本轴
> 的 JSON 面（配置/打字历史），本轮补同一轴漏网的
> SQLite 面：字统计库从不盖 schema 版本章。

## 背景（实证）

- 探针构造未来版库（`char_stats` 新增
  `device_id TEXT NOT NULL` 无默认列、
  `user_version=99`，一行存量数据）：旧版
  `init_db` 与 `get` 照常，但每次 `save` /
  `replace_all` 抛 `IntegrityError: NOT NULL
  constraint failed`——打字 flush 路径逐次裸抛，
  统计再也落不了盘。
- 新列带默认值时更隐蔽：写照常成功，但
  `replace_all` 的 DELETE+INSERT 把新列数据
  静默清成默认值（探针实证 `dev-1` → `''`），
  升回新版也找不回。触发面与 ADR-750 相同：
  装回旧版、双机同步数据目录一台先升级、
  OTA 回滚后旧二进制首启。
- 库此前从不写 `PRAGMA user_version`（恒 0），
  旧版无从分辨「本版库」与「未来版库」。

## 决策

- 盖章（`sqlite_char_stats_repository`）：
  `_SCHEMA_VERSION = 1` 为当前四表结构版；
  `_create_tables` 对存量/新建库盖章
  `user_version = 1`，已超版绝不降写。今后改
  任一表结构必须同步 +1（常量处注释钉死）。
- 打开前只读探针 `_detect_future_schema`：
  文件库先过 ADR-747 特殊文件守卫（FIFO 的 ro
  打开同样挂死），再以 URI `mode=ro` 读
  `user_version` 与四表列名，全程不写原库
  一个字节（不切 WAL、不 checkpoint）。
  `user_version` 超版、或已知表出现未知列
  （漏 bump/异源库）任一成立即判定未来版。
  探不出（损坏/不可读/空文件）返回 None，
  走既有路径：损坏隔离 ADR-673、不可写降级
  ADR-749 原样生效。
- 未来版只读播种降级（同 ADR-750 口径）：
  已知列行播种进内存库（`INSERT OR IGNORE`
  跳过撞本版 NOT NULL 的毒行，读路径清洗
  ADR-711 再兜一层），本会话统计可见、打字
  照常、改动不落盘，记 log_error；原库逐字
  不动，升回新版数据完好。不调 `init_db` 的
  只读第二实例同路（探针在 `_connection`）。
  运行期文件被换成未来版不在本轮范围：已打开
  连接持旧 inode，不写穿新文件。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （50 → 54）：未来版库播种可读 + 写不崩 +
  原库逐字不动、未知列未盖章同判未来版且
  `replace_all` 不销毁、存量库盖章后落盘与
  重开不误判、只读第二实例无 init 直读。

## 影响

- 降级/双机版本不一致时旧版能打开、统计
  可见、打字不崩，新版库零销毁；本会话统计
  改动不落盘并有日志。正常库仅 init 时多一次
  `user_version` 盖章写，读写逐字不变。
  界面无可见变化，无截图。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
