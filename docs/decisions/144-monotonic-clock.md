# ADR-144: 单调时钟实测用时（重实现）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

旧实现由 150ms QTimer 每 tick 无条件 += 0.15 累加，与真实经过时间
无关：QTimer 默认 CoarseTimer 且事件循环繁忙时 tick 被延迟/合并，
用时漂移、随负载时快时慢，成绩有水分。完成时又不补发刷新信号，
上方实时用时停在最后一次 tick 的值，与随后写入历史记录的快照值
对不上（0.1~0.5s，分片模式每片重现）。fork wllwwa 99c7c87 修了这两
点，但它是直接改旧 TypingService 的 score_data.time，dev 已事件源化，
直接贴会绕过事件、破坏回放等价，故在此重实现。

## 决策

- TypingService 注入 clock，默认 time.monotonic，只用于时长，绝不
  用于日期；历史记录日期仍由 datetime.now() 单独打戳。
- 服务侧维护 _elapsed_base（已结算秒数）+ _run_start（本次连续运行
  起点，None 表示未运行）。用时 = 已结算 +（现在 - 起点）。
  start() 已在运行不重锚，stop() 先结算冻结再记停止事件，clear()/
  reset() 归零；暂停本就是 stop()/start()，暂停区间自然不计入。
  二者是算时间的草稿，不进 TypingState，回放比对不看它们。
- 用时本身绝不直接赋值：update_elapsed() 算出应有总用时，减去状态
  已有时间，差值 > 0 才记 TimeAdvanced(差值) 事件，apply_event 再
  加到时间上。事件结构不变，回放加差值即与实时一致，且回放不需时钟。
  差值 <= 0 不记事件（已结算、时钟未前进、或旧测试混用固定步长推前时）。
- 逐字/标点/开始三处时间戳统一改用同一单调时钟 *1000：字段名
  timestamp_ms 不动，但注明其为单调毫秒、只看差值、绝对值无意义，
  绝不与墙钟混用。char_commit_times 同域。
- 适配器定时器退化为纯刷新触发器：_refresh_time 只调
  update_elapsed() 再发信号，不再累加固定步长；tick 频率只影响显示
  平滑度。_check_typing_complete 在 stop() 后补发时间/速度/击键/键准
  信号，使上方实时值刷到最终结算值，与历史记录快照一致。
- ScoreArea 用时显示 toFixed(1) 改 toFixed(2)，与记录 round(,2) 对齐，
  属显示对齐，非计时修正。
- accumulate_time 保留作遗留/测试用，生产适配器不再调用；同一会话
  内不与 update_elapsed 混用（见其 docstring）。

## 后果

- 用时不再随事件循环负载漂移；tick 合并只影响显示刷新频率。
- 暂停/失焦区间不计入；完成时上下两处用时一致。
- 测试可用假时钟精确推进，无需真实等待；生产默认时钟不变。
- 不改 CHANGELOG：用时口径修正属内部精度修正，无新增用户功能。
