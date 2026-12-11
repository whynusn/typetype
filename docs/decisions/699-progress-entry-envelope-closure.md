# ADR-699: 分片进度条目信封值域收口——标题/片号/推进模式/乱序 seed 清洗单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/utils/slice_snapshot.py`（信封清洗单点）、
> `application/usecases/slice_progress_usecase.py`（find/get/
> save/collect 出口）、`integration/text_slice_progress_store.py`
> （落盘/读出）、`presentation/bridge.py`（恢复 JSON 入口、
> 本地长文/练单器片号比较与 seed 复现、信息/设置/prepare
> 展示面）。承接 ADR-698 已知局限「进度文件其余字段不在
> 本轮口径内」。开轮查 CI：typetype PR #55 远端仍 75e2d28，
> Linux/macOS 红为已知（修复在未推积压内），Copilot 评审
> 仅 COMMENTED、无 review comments；voyager SSH 连接关闭，
> 待推积压不变，下轮先补推。

## 背景

ADR-698 收口了进度条目四路数据（快照/达标次数/指标）的
恢复值域，但条目信封字段仍由各消费面直用。探针实测
毒化输入的崩溃面：

- `current_slice`/`total_slices` 为字符串：本地长文与
  练单器 loader 的 `1 <= saved_slice <= saved_total`
  抛 TypeError（ADR-698 只修了文本型 `_apply_slice_setup`
  一处）；信息弹窗 `current_slice - 1` 同样抛错。
- `metrics` 非 dict（list/str）：信息/设置/prepare 三面
  `metrics.get` 抛 AttributeError；`slice_pass_counts`
  非 list 时 `len()` 抛 TypeError。
- `text_title`/`last_accessed` 非字符串：标题回退扫描
  `startswith`/时间比较抛 AttributeError/TypeError，
  一条毒化条目让整个查找崩掉。
- `shuffle_seed` 为字符串/float：`random.Random` 虽接受，
  大文本 Feistel 路径 `seed.to_bytes` 抛 AttributeError；
  负数/≥2**256 抛 OverflowError；list/dict seed 在
  `random.Random` 本身抛 TypeError。合法 seed 生成口径
  恒为 `randint(0, 2**31 - 1)`。
- `advance_mode` 任意字符串直达 pending 参数与 QML
  展示并随保存写回；`on_fail_action` 为 list 等不可
  哈希值时枚举成员判定本身抛 TypeError（ADR-698
  清洗路径同有此洞，本轮一并修）。
- 毒化值随下一次保存写回进度文件永久驻留，不自愈。

## 决定

1. **信封清洗单点 `sanitize_progress_entry`**（与 ADR-698
   同模块）：非 dict 回 None（条目视为不存在）；dict 归一
   为落盘形状——文本字段有界字符串、片号/总片数/片大小
   `clamp_count`（数字字符串恢复，同 ADR-698 口径）、四路
   数据形状与值域同 ADR-698、未知键丢弃（落盘本就只写
   已知键）。合法条目逐字不变（含键序）。
   - `metrics`/`slice_metrics` 保持**部分字典语义**：只留
     合法已知键、缺键不补全——补全会把「没保存」误报成
     「保存了默认值」，覆盖用户当前面板参数；非法值丢键
     回退，与旧恢复口径一致。
   - `advance_mode` 只认 sequential/random，非法**省略键**
     而非填 sequential：消费者对缺键有各自回退（信息弹窗
     回退面板值、恢复不覆盖 pending），毒化值不冒充用户
     显式选择。落盘形状恒有枚举值，store 保存时缺键回
     sequential。
   - `shuffle_seed` 只认生成口径 `[0, 2**31)` 内 int，
     其余回 None 让调用方重新生成——毒化 seed 本就无法
     复现原排列，保留只会崩 Feistel 或驻留。
2. **出口统一清洗**：UseCase `find`（hash 直查与标题扫描
   候选先清洗再比）/`get_progress`/`save_progress`/
   `collect`（advance_mode/seed 落盘前净化），Store
   `get_progress`/`save_progress`（落盘前清洗，毒化不
   写回）。`update_current_slice` 经 find+save 自动自愈。
3. **bridge 入口同口径**：`setupSliceMode` 的恢复 JSON
   解析后经信封清洗；本地长文/练单器片号比较经
   `finite_int`（补 ADR-698 漏掉的两处）、三处 seed
   复现经 `sanitize_shuffle_seed`；信息/设置/prepare
   三面消费清洗后条目，pending 只存清洗后条目。

## 验证

- 新增收口测试 8 则
  （`test_adr699_progress_entry_envelope_closure.py`）：
  合法条目往返逐字不变、毒化信封归一安全形状、非 dict
  条目不存在、seed/advance_mode 值域、metrics 部分语义、
  find 双路清洗、store 落盘自愈。
- 旧断言同步：`test_adr583_src_gaps` 5 则（进度 metrics
  的非法 `on_fail_action: "retry"` 改合法枚举、pending
  不再与原 dict 同一对象）、`test_adr582_src_gaps` 2 则
  （恢复 JSON 透传改为清洗后信封形状断言）。
- ruff / 分层 / 动态执行 / ADR 索引检查与全量测试
  结果见提交信息。无界面变化。

## 已知局限

- 清洗只在读/写边界，下一次保存时毒化值才被清洗后的
  值覆盖自愈；不做启动全文件扫描（同 ADR-698）。
- 信封未知键读侧丢弃：未来版本新增字段在旧版本读-改-写
  时丢失，与既有落盘只写已知键的口径一致。
- 毒化 seed 回 None 后重新生成新排列，已打分片的达标
  次数/快照仍按片号恢复（排列已变，语义上是新一轮乱序）。
