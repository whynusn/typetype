# ADR-719: gateway/usecase 公开直达面形状收口——毒化不派发、假 bool 不冒充、回包不驻留

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `application/gateways/` 全部（font/local_article/score/
> text_source/trainer/typing_history/typing_totals/wenlai/
> ziti）+ `application/usecases/` 全部 +
> `application/services/snapshot_catalog_service.py` 公开方法 +
> `utils/safe_numbers.py` 新增清洗单点。承接 ADR-718 已知
> 局限（gateway/usecase 程序化直达面复查）。typing_history
> 记录值域已由 ADR-681/682 收口，本轮只补其公开参数面
> （append/set_max_records/get_records/get_daily_trend）。

## 背景

探针实测（`hidden_files/adr719_probe.py`，记录型替身 +
真实对象，毒化输入 None/list/dict/bool/"false"/10**30/
十万字/空串/NUL/unhashable）：

- 薄网关（font/local/trainer/ziti）：身份/路径/段参数毒化
  全量派发仓储（仓储未知 id 异常回显整串十万字）；bool
  回包 `"false"` 真值透传；list 回包非 list 冒充。
- text_source：`plan_load("")` 经 `key or default` 冒充
  默认源，十万字 key 整串回显进异常；`load_from_plan`
  非对象裸崩、路径容器直达 loader、非 str 正文冒充成功。
- wenlai：`login` 凭据毒化先派发 provider，回包 token
  容器进密钥环、十万字 username/user_id 巨数落盘，非对象
  回包裸崩；`update_config` 任一字段毒化整包派发 config
  落盘（strict_length="false"、base_url 容器在 config 内
  先改内存后崩）；fetch 参数毒化直达 provider 网络面。
- score：`update_score_text_config` items int 裸崩、字符串
  迭代冒充键集清空配置，毒化直达 config；`slice_count`
  容器/十万字整串进成绩文本；非 SessionStat 裸崩。
- totals/history：`record_session(True/"5")` 冒充字数；
  store 回包非 dict 裸崩；`append_record` 非 dict 裸崩、
  `set_max_records` 毒化先写 `_max_records` 后崩/巨数驻留、
  `get_records` limit 毒化裸崩、`get_daily_trend` 巨数
  days 造无界零填列表。
- snapshot_catalog：`load_entry/refresh_source/refresh_repo`
  身份毒化派发 federation/store 并驻留 last_refresh；
  `refresh_repo_url/remove_repo` 容器裸崩；
  `refresh_and_list_all(force="false")` 真值冒充手动总
  刷新；`now` 毒化（nan/inf/巨数/字符串）直达调度判定与
  状态落盘；`max_per_source="false"` 驻留。
- usecase：ai `weak_char_limit` 毒化裸崩/巨数派发仓储、
  非 str chunk 裸崩、max_chars 毒化裸崩、on_chunk 非
  callable 中途裸崩；weak 参数毒化直达取字/生成
  （repetitions/line_length 裸崩、weighted="false" 真值、
  weights 容器直达排序）；local/trainer 段参数毒化先
  派发、回包计数巨数溢出 Qt int/标题十万字驻留；
  wenlai `direction` unhashable 裸崩、current 非对象先
  派发后崩；load_text plan 非对象裸崩、回包
  `success="false"` 冒充载文成功、content 容器/text_id
  巨数/标题十万字驻留、剪贴板非 str 裸崩、段号十万字
  驻留；slice prefs 任一字段毒化整包派发存储（存储层
  ADR-701 清洗是第二道防线）；slice progress key 容器
  被 `str()` 冒充身份（`__trainer__:[]`）、collect 快照
  毒化裸崩/十万字 key+title 派发落盘、current_slice
  毒化落盘、hash 键毒化直达删除；text_session 段参数
  毒化裸崩/除零、seed 毒化在 Feistel `to_bytes` 裸崩。

## 决策

沿用 ADR-715~718 口径：身份整串拒绝不截断、展示截断、
bool 只认真 bool、计数钳 Qt 界、校验在派发/落盘/写状态
之前、失败不写状态、回包非 dict/list 不冒充。界限与
adapter/config 值域对齐（id/名称 ≤512、path/URL ≤4096、
标签 ≤512、wenlai length 0–1000000/difficulty 0–1000、
token ≤8192、密码 ≤4096）。

1. **safe_numbers 新增单点**：`is_valid_identity_text`
   （真 str、非空、无 NUL、不超长，与 adapter 层
   `_valid_identity` 同口径）、`clamp_integral`（只认真
   int/整数值 float，bool/字符串数字/非整数 float 回
   default，巨数钳界）。
2. **薄网关**：身份/路径先校验，毒化不派发仓储；查询类
   回中性值（None/False/""），动作类抛有界 ValueError
   （与仓储未知 id 抛错语义一致，adapter 已捕获）；段号/
   组大小/预览上限钳界，≤0 组大小/段大小保持抛错语义；
   bool 回包只认真 True（flush 保留 ADR-683 显式 False
   口径），list 回包非 list 回空，内容只认 str，计数
   钳界。
3. **text_source/wenlai/score 网关**：空键不冒充默认源、
   异常不回显毒化 key；wenlai 凭据/fetch 参数派发前
   校验、update_config 任一字段毒化整包拒绝不落盘、
   登录回包清洗（token 身份、username/display 截断、
   user_id 钳 config 值域）后才进密钥环/config；score
   配置更新整包校验（items 只认 list/tuple、limit 只认
   整数钳 1–10），slice_count 只认整数钳 Qt 界（非法以
   实际快照条数为准），成绩构建只认 SessionStat。
4. **totals/history 网关**：增量只认整数（True/"5" 不
   冒充字数）；store 非 dict 回空形状不裸崩；append 非
   dict 拒绝不写；max_records 钳 [0,100000]（config
   值域封顶）、非法 set 整动作拒绝不先写状态；limit
   非法回默认 50、days 封顶 3660（daily 键上限同口径）；
   today_provider 回包非 date 回退今天。记录值域维持
   ADR-681/682 不动。
5. **snapshot_catalog**：authority/entry_id/repo_id 身份
   先校验，毒化不派发 federation/store、不驻留
   last_refresh；url 身份校验；remove_repo 任一路毒化
   只忽略该路匹配不误删；force 只认真 True；now 只认
   有限数值钳 [0, 9999-12-31]，非法回当前时间；
   max_per_source 钳 [1,1000]。
6. **usecase 全部**：参数清洗/校验在派发下游之前
   （ai limit/chunk/max_chars、weak n/排序/weights/
   遍数/行长/seed/加权、local/trainer 段参数与回包
   清洗、wenlai direction/current 类型门、load_text
   plan/回包形状与 success 只认真 True/剪贴板非 str/
   段号截断 64、slice prefs 整包校验、slice progress
   key 身份与 collect 快照清洗后落盘/hash 键只认
   64 位 hex、text_session 段参数钳界与 seed 只认
   生成口径）。slice prefs 存储层 ADR-701 清洗保留为
   第二道防线。

合法数据逐字不变。旧测试五处断言按新口径更新：
test_local_article_usecase 网关回包 MagicMock 透传改
具体值；test_adr482 on_fail_action 非法枚举值 "skip"
改合法 "shuffle"（存储层清洗本就将其丢弃回默认）；
test_adr563 slow_chars_limit 字符串 "5" 不再转换；
test_adr606 wenlai login 返回清洗后等值副本；
test_adr611 trainer 段号 0 归一为 1。

## 验证

- 收口测试 362 则
  （`tests/test_adr719_gateway_usecase_shape_closure.py`，
  参数化覆盖每个确认缺陷的毒化与合法两路）。
- ruff/分层/动态执行/ADR 索引与全量测试结果见提交信息。
  无界面变化。

## 已知局限

- 正文类内容（本地文章正文、预览、AI/晴发文正文、
  剪贴板文本）只认 str 不设长度上限——合法长文可超
  十万字；身份/标题/段号等已全部有界。
- DTO 回包（FontEntry/TrainerLexicon/ZitiSchemeData 等）
  本体不做字段级清洗，adapter 层 ADR-718 已清洗展示面；
  网关只守容器形状与标量回包。
- 直达面系列至此覆盖 adapter + gateway/usecase；下一
  候选为 QML 侧参数形状复查，或回到「布局自己会说话」
  主线未尽项（父级定方向）。
