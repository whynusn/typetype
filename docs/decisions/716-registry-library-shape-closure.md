# ADR-716: 开源文库直达面形状收口——毒化订阅不落盘、幽灵组不驻留、回包不冒充

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `utils/safe_numbers.py` + `models/dto/catalog_entry.py` +
> `presentation/adapters/registry_adapter.py` +
> `presentation/models/open_library_model.py`。承接 ADR-715
> 列出的其余 adapter Slot 候选（本轮取开源文库子系统；
> text/upload/char_stats 探针已确认缺陷，留下一轮）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压）；voyager SSH 连接关闭，
> 待推不变。

## 背景

探针实测（RegistryAdapter Slot 是 QML 直达面、worker 回包
是程序化直达面、OpenLibraryListModel 经 openLibraryModel
属性 QML 直达）：

- URL 类 Slot `(url or "").strip()`：list/dict/True/巨数
  裸崩；十万字 URL 直达 worker 联网、addRepo 落一条空
  url 订阅写盘；QML 容器经 Qt 转成 `"[object Object]"`/
  `"x,y"`/`"null"` 等合法 str，全部落盘为订阅并物化——
  类型检查挡不住这一层，必须语义校验。
- `setRepoEnabled(enabled="false")` 走启用+物化并把
  `"false"` 写进 config.json；`refreshRegistryIndex`
  的 force 同款绕缓存。
- `setRepoPinnedRef(valid, list)` 清掉已有钉扎并写盘，
  还走成功路径刷新；None 与空串清钉不可区分。
- `refreshSourceEntries(list)` 先把容器驻留刷新集合再
  unhashable 裸崩，后续清理同样崩；十万字 authority
  驻留并经信号发 QML。
- 回包面：repos 为 dict 时缓存变键列表、十万字串变
  十万单字列表 emit；registry payload 非 dict 裸崩；
  claims 十万字 claimed_by 注入条目、条目 `_repo_id`
  为 list 时查表裸崩且穿出 loadFederatedEntries；
  entries refreshed 的 ok/failed 为字符串时逐字发
  状态信号、failed 含 dict 时 join 裸崩；失败消息
  十万字整串 emit。
- 模型面：set_entries 传 dict/str 静默清空现有条目、
  True 裸崩、十万条无上限；toggleGroup 未知/毒化键
  建幽灵条目并落盘（QML 容器转字符串的幽灵键真实
  写盘）；setSearch 非 str 裸崩、十万字驻留逐条匹配；
  store 返回 `{"a": "false"}` 让 expanded 角色把
  字符串发 QML；CatalogEntry 的 max_entries 巨数经
  maxEntries 角色进 QML 溢出、身份/展示字段超长驻留。

## 决策

1. **身份字符串清洗单点**（safe_numbers）：
   `clean_identity_text(value, max_len)` 非 str/空/超长
   整串拒绝回空串，不截断冒充（与 clean_text_id 同
   口径）。URL/authority/repo_id/group key 上限 4096
   （config/view-state 既有口径），ref 上限 128。
2. **RegistryAdapter 入口收口**：add/preview 在类型
   清洗外加 http(s)://host 语义校验（挡 QML 容器转
   字符串），非法回失败信号、不起 worker、不写配置；
   查找类 Slot（remove/confirm/reject/refreshRepo）
   先清洗再查存在性，未知不空转 worker、不写配置，
   `_repo_missing` 形状非法 fail-closed；enabled/force
   只认真 bool；ref 非 str 不清钉、只有空串清钉；
   authority/repo_id 先校验后改刷新状态。
3. **回包载荷收口**：repos/entries 只认 dict 列表并
   封顶（500/20000）；registry payload 非 dict 按
   加载失败；claims 键有界、claimed_by 截断 128，
   查表前校验条目身份为有界 str；ok/failed 只留
   有界 str 名；result 非 dict 按刷新失败且保快照
   视图不清空；失败消息截断 512、非 str 回默认
   文案；preview 回包非 dict 回 error dict、url/
   error 有界；flush 只认真 True、source_statuses
   只留有界键 dict 值。刷新完成条目同走 claims
   注解（与 loadFederatedEntries 同口径）。
4. **模型收口**：set_entries 非 list 忽略保现有状态
   （None 保持清空语义）、条目封顶 20000；
   toggleGroup/toggleHistory 只认当前已知组，幽灵键
   不驻留不落盘；setSearch 非 str 忽略、超长截断
   512（查询非身份）；setSourceFilter 非 str/超长
   忽略保筛选；store 返回按 clean_expanded_state
   同口径清洗；data/rowCount/is_expanded 毒化守卫；
   flush 只认真 True。
5. **CatalogEntry 有界化**：身份字段超 4096 整串
   拒绝、展示字段截断 512（tags 64×128）、
   char_count/max_entries 钳 [0, MAX_QT_INT]；
   preview 全文与 raw 是载入/搜索所需，不截断。

合法数据逐字不变：正常订阅/钉扎/刷新/展开/搜索行为
与改前一致；未知组 toggle 此前形状上即 no-op，现连
幽灵落盘一并消除。旧测试两处 mock 补真实 repos 形状。

## 验证

- 收口测试 60 则
  （`tests/test_adr716_registry_library_shape_closure.py`）：
  清洗单点、URL/bool/ref/identity 毒化与合法两路、
  回包载荷、模型幽灵键/搜索/筛选/store、DTO 值域。
- ruff/分层/动态执行/ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- text_adapter / upload_text_adapter /
  char_stats_adapter 直达面探针已确认缺陷（bool
  误触发推进水位/绕重叠守卫、weights 裸崩、path
  家族先派发后崩等），下一轮 ADR-717 收口。
- QML 侧 bool 参数传 `"false"` 在 Qt 转换层已变
  True，Python 收口防程序化直达；str 容器靠语义
  校验兜底，bool 靠调用点静态契约。
