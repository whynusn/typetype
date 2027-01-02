# ADR-710: 本地文件索引缓存/展开状态读回形状收口——毒化缓存不再崩取片与驻留

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/integration/file_segment_provider.py` +
> `src/backend/integration/open_library_view_state_store.py`。
> 承接 ADR-698–709 读回/远端形状收口链：大文件稀疏索引
> 缓存与开源文库组展开状态此前只验信封一角。开轮查 CI：
> typetype PR #55 远端仍 75e2d28，Linux/macOS 红为已知
> （修复在未推积压），Copilot 评审无新增；voyager SSH
> 连接关闭，待推不变。

## 背景

探针实测：

- 索引缓存 `load_index_cache` 只验 version/size/mtime，
  encoding/total_chars/index 原样灌入：容器编码取片
  AttributeError、未知/十万字 codec LookupError、非文本
  codec（base64 等）解码产 bytes；total_chars 容器/负数/
  字符串/bool/10**400 原样返回消费端；index 整数对直接
  TypeError 崩 load、字符串/字典对与三元对让取片
  TypeError/ValueError、负字节偏移 OSError、浮点偏移
  TypeError、非单调/无零起点/越文件尾偏移静默错位。
  工厂命中后回写同一份毒化索引，永久驻留；且工厂只回写
  命中缓存、未命中现场重建后从不落盘——生产路径缓存
  永远建不起来，毒化缓存也永不自愈。
- 展开状态读回只滤 bool 值：十万字键、五千条幽灵组原样
  返回并在每次保存写回驻留（保存截尾 500 只在写时生效，
  读回与 baseline 不一致）；写入侧照单全收，非 bool/
  容器值与超长键直接落盘；`expanded` 非 dict 时静默回空
  不隔离，与顶层非 dict 的 ADR-673 口径不一致。

## 决策

1. **索引缓存全有全无校验**（`_valid_index_cache`）：
   version 只认非 bool int 且等于当前版；path/size/mtime
   与源文件逐字一致（mtime 只认有限数）；encoding 只认
   ≤64 字的真文本 codec（`_is_text_encoding`，拒
   base64/hex/rot13 等变换 codec）；total_chars 只认
   非 bool int 且 0 ≤ total ≤ 字节数（每字至少一字节）；
   index 字符偏移恰为生产者序列 0/10000/20000…≤total、
   首点 (0, 0)、字节偏移非 bool int 严格递增且不越
   文件尾。任一毒化整份拒载、不污染现有状态，工厂随后
   现场重建。合法缓存逐字不变。
2. **缓存真正落盘与自愈**：工厂预热查过缓存后，现场
   重建的索引在首次取片时顺手 `save_index_cache`
   （未查缓存的直用路径不写盘、无副作用）；save 先补齐
   total_chars/encoding、只写能通过读回校验的状态，
   写失败静默放弃（缓存是纯优化，不挡取片）。毒化缓存
   随重建被干净索引覆盖。
3. **展开状态清洗单点**（`clean_expanded_state`）：只留
   {非空 ≤4096 字键: bool}、条数封顶 500 保最后写入；
   读回、写入侧、合并结果同口径，baseline/暂存/落盘
   一致；`expanded` 存在但非 dict 按损坏隔离
   （ADR-673 口径）。

## 验证

- 收口测试 48 则
  （`tests/test_adr710_index_cache_view_state_shape_closure.py`）：
  编码/总字数/索引/信封四路毒化参数化拒载且重建取片
  正确、合法往返不变、工厂重建回写干净缓存、save 补齐
  与拒写毒化自状态、展开状态键长/条数/写入侧/隔离。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 形状合法但内容错误的缓存（合法 codec 名写错编码、
  字节偏移在界内但指向别处、total 与索引自洽但非真值）
  无法在不重扫文件的前提下识别——那正是缓存要省的
  扫描；size/mtime 绑定使自然过期路径不受影响，手工
  毒化自洽缓存的残余风险有界且可删缓存自愈。
- 展开状态形状合法的幽灵组在 500 上限内保留（同
  ADR-709：无法与源暂时不在区分）。
