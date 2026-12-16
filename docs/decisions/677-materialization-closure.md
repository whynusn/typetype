# ADR-677: 物化放大收口——字节上限挡不住逐字/逐日物化

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `integration/file_trainer_repository.py`（条目上限 + 计数/预览
> 不物化）、`ports/trainer_repository.py` /
> `application/gateways/trainer_gateway.py`（load_preview）、
> `presentation/adapters/trainer_adapter.py`（预览改走前缀拼装）、
> `domain/services/trainer_service.py`（session 不双持词库）、
> `domain/services/char_daily_report.py`（逐日展开跨度上限）
> 前置：ADR-664 本地文件有界读、ADR-676 已知局限两项。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （修复在未推积压内），无新评审；voyager SSH Connection
> closed，待推积压不变（typetype 75e2d28..9135a27 + 本轮、
> hub c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

双探针实证两处同病——已有粗粒度上限，但物化放大倍率未封：

- **练单器 variable 逐字物化**：首行非字母且最长行 >4 时整库
  逐字拆成单字 `str` 对象元组，与 group_size 无关全量物化；
  非 Latin-1 字符无单字缓存、每字独立对象。实测 GB18030
  构造 2M 字 / 3.81 MiB 文件 load 后 RSS +134 MiB（~35x），
  按 32 MiB 字节上限外推 ~1.1 GiB；service 再复制为
  list 且 session 双持 lexicon。预览为看前 1000 字全量载入
  再拼回整库字符串，进 50 条只限条数不限字节的缓存。列表
  计数同样逐文件全量物化行列表。fixed 模式满屏单字行同理
  每行一个 str 对象。
- **日历史逐日展开无界**：`build_daily_char_history` 逐日造
  占位 dict，`check_day_range` 只校验格式与顺序、无跨度
  上限。设置页自由文本日期框误输 `0001-01-01` 至
  `9999-12-31` 即展开 365 万天（外推 ~6s / 1.2 GiB），
  结果回主线程后 QML 逐行拼文本再放大。删除 / 汇总 / 榜单
  只过滤已有行、大区间合法，不能一刀切封共享校验。

## 决策

- **条目上限统一封顶**：`MAX_TRAINER_ITEMS = 1_000_000`
  （fixed 行数 / variable 总字数）。行物化迭代中途超限即
  抛、variable 逐字拆分前先数总字数，超限抛 `ValueError`
  走既有失败信号。真实词库在万级量级，余量充足；改表示
  （行字符串 + 按段切分）留作后续，不在本轮冒险动
  session 乱序语义。
- **计数与预览不物化**：`list_trainers` 扫描计数（超大词库
  仍在列表、载入时才报超限）；新增 `load_preview` 与旧
  「全量载入再拼回」同口径（variable 逐行 strip、fixed
  保留原行、换行连接非空行）但只拼前 4000 字，超大词库
  预览照常可用，预览缓存单条随之封顶。
- **session 只留元数据**：不再与 groups 双持整库条目引用表。
- **逐日展开跨度上限**：`MAX_DAILY_HISTORY_DAYS = 3660`
  （约 10 年）只加在展开点 `build_daily_char_history`，
  超限抛 `ValueError` 由适配层既有 failed 信号承接；
  共享的 `check_day_range` 不动，删除 / 汇总大区间不受影响。
- 旧测试同步：ADR-593 / 失败路由的预览 mock 改走
  `load_preview`。

## 已知局限

- variable 表示仍是逐字对象，上限内最坏约 1M 字 ~70 MiB
  量级；行字符串表示改造未做。
- 预览仍全量读文件文本（32 MiB 有界）做模式判定扫描，
  只是不再物化条目与整库回程。
- 跨进程面（多进程同库累计覆盖 / JSON 整文件覆盖 /
  atomic_write 合法符号链接被替换 / config 锁护不住）探针
  已实证，留后续轮次（单实例锁属产品口径，不擅自决定）。
- 无界面变化（超限走既有失败信号，预览内容口径不变）。
