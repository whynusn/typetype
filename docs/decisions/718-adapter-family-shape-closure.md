# ADR-718: ai/wenlai/ziti/font/trainer/local_article 直达面形状收口——假 bool 不驻留、毒化不落盘、不先派发后崩

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `presentation/adapters/ai_text_adapter.py` +
> `presentation/adapters/wenlai_adapter.py` +
> `presentation/adapters/ziti_adapter.py` +
> `presentation/adapters/font_adapter.py` +
> `presentation/adapters/trainer_adapter.py` +
> `presentation/adapters/local_article_adapter.py` +
> `presentation/bridge.py` 转发层。承接 ADR-717 已知局限
> （ai/wenlai/ziti/font/trainer/local_article 未收口）。

## 背景

探针实测（adapter 公开方法是 QML/程序化直达面、worker 回包
是程序化直达面、Bridge Slot 是 QML 直达面）：

- ai 面：`updateBaseUrl/updateModel/updateApiFormat` 对
  None/list/dict/十万字直达 config 落盘并驻留 LLM 配置；
  `updateMaxChars("false"/None/True/10**30)` 原样驻留；
  `updateApiKey` 容器/十万字进密钥环；回包
  `success="false"` 真值冒充正文、非对象回包在
  `result.success` 裸崩、title 十万字整串 emit、非 str
  chunk 靠 Qt 转换吞成空串。
- wenlai 面：`login` 凭据 None/list/十万字/空串先派发
  worker；`updateConfig` 任一字段毒化（base_url 容器、
  length/difficulty 假 bool/巨数、category 十万字、
  segment_mode 容器、strict_length="false"）整包落盘；
  难度/分类回包非 list 裸崩、dict 静默冒充空列表、id/count
  巨数溢出 Qt int、name/code 十万字 emit；载文回包先写
  `_current_text/_is_active` 后在 content 上裸崩，失败也
  留下毒化状态；失败消息 None 在标记检查裸崩、十万字整串
  emit。
- ziti 面：`setEnabled("false")` 驻留为真值字符串；
  `loadScheme/importScheme` path 家族先派发 worker 后崩；
  `get_hint(123)` 裸崩；方案列表回包非 list/巨数
  entryCount 直达 QML；方案回包先写当前方案名（十万字）
  后在 hints 上裸崩，hints 键值毒化整表驻留；导入回包
  非 str 名照样派发两个 worker。
- font 面：`addFont/removeFont` path/name 毒化直达网关，
  remove 失败文案回显十万字 name（100007 字）；条目回包
  name/filePath 十万字、`isBundled="false"` 直达 QML。
- trainer/local_article 面：段参数（id 容器/十万字、段号/
  组大小假 bool/巨数/0、full_shuffle="false"、seed=True/
  十万字）先派发 worker 并占 loading；预览 unhashable id
  在缓存查找裸崩、非 str 预览内容进缓存驻留；delete/
  rename id/标题毒化先派发；目录/段回包非 dict 冒充、
  巨数 index/entryCount 溢出 Qt int、标题十万字 emit；
  Bridge 段入口先清状态建请求后转发，段回包
  `payload.get/int(index)` 对毒化形状裸崩、容器 id 被
  `str()` 冒充身份。

## 决策

沿用 ADR-715~717 口径：身份整串拒绝不截断、展示截断、
bool 只认真 bool、fail-closed、计数钳 Qt 界、派发/落盘/
写状态之前先校验、失败不写状态。界限与既有 config 值域
对齐（URL ≤4096、标签 ≤512、ai max_chars 50–100000、
wenlai length 0–1000000 / difficulty 0–1000）。

1. **AiTextAdapter**：base_url/model/api_format/max_chars
   非法整动作拒绝，不落盘不驻留，只发 configChanged 回滚
   控件；api_key 身份 ≤8192；属性读侧有界化。回包只认
   `success is True` 且 text 为 str，title 截断 512，非
   对象/假 bool 走有界失败信号；非 str chunk 丢弃；失败
   文案有界化（worker 已净化，只截断）。
2. **WenlaiAdapter**：login 凭据形状（用户名 ≤512、密码
   ≤4096、非空无 NUL）先校验，毒化回 loginResult 失败不
   派发；updateConfig 六字段整包校验（segment_mode 枚举、
   strict_length 真 bool），任一毒化不落盘、configChanged
   回滚。难度/分类回包非 list 走 optionsLoadFailed 不冒充
   空列表，条目身份拒绝/名称截断/计数钳 Qt 界、列表封顶
   1000；载文回包 content 只认 str，校验通过才写当前文本
   状态，标题截断 512；失败文案有界化，标记检查先认 str。
3. **ZitiAdapter**：setEnabled 只认真 bool，毒化发
   zitiStateChanged 回滚开关；loadScheme 方案名身份 ≤512、
   importScheme path 身份 ≤4096，派发前校验；get_hint 非
   str 回空串。方案列表回包非 list 回失败、条目身份拒绝/
   计数钳界；方案回包校验（名身份 + hints dict）通过才写
   状态，hints 只留单字键、值截断 512、封顶 200000；
   导入回包名毒化回失败不派发。
4. **FontAdapter**：addFont path 身份 ≤4096、removeFont
   name 身份 ≤512，非法回失败且文案不回显未校验输入；
   条目回包非 list 回失败，身份非法条目丢弃、isBundled
   只认真 True、列表封顶 1000；list_fonts 非 list 回空
   （仅供 Bridge 删当前字体回退查找）。
5. **Trainer/LocalArticle Adapter**：id 身份 ≤512、段号/
   组大小/段大小只认非 bool 正 int ≤Qt 界、full_shuffle
   真 bool、seed 排除 bool 且 0–2^63-1，派发前校验、非法
   发本方法失败信号不占 loading；预览 id 先校验（不再
   unhashable 裸崩），预览 content 只认 str、非 str 回
   失败不进缓存；delete/rename id/标题身份校验。目录/段
   dict 清洗单点：身份拒绝、标题截断 512、计数钳 Qt 界、
   时间戳有限钳制、items 只认 str 列表、isBundled 只认
   真 True；网关回包非 list 在 worker 内抛有界 ValueError
   走失败信号。local 直读（content/title/path）id 先校验、
   返回值清洗。
6. **Bridge 转发层**：先做副作用的入口（trainer/local 段
   加载清状态建请求、removeFont 切回退字体）参数先在本层
   同口径校验，毒化不清状态；段回包 payload/id/index 形状
   守卫，容器 id 不再 `str()` 冒充；AI chunk/generated/
   failed 回包形状守卫与文案有界化。其余纯转发入口由
   Adapter 收口，转发契约不变。

合法数据逐字不变：正常配置/登录/载文/预览/段加载行为与
改前一致。旧测试一处断言按新口径更新（目录回包清洗，
test_adr590）。

## 验证

- 收口测试 307 则
  （`tests/test_adr718_adapter_family_shape_closure.py`，
  参数化覆盖每个确认缺陷的毒化与合法两路）。
- ruff/分层/动态执行/ADR 索引与全量测试结果见提交信息。
  无界面变化。

## 已知局限

- QML 侧 bool 参数传 `"false"` 在 Qt 转换层已变 True，
  Python 收口防程序化直达（与 ADR-716 同款说明）。
- 正文类内容（AI 生成文本、晴发文正文、预览全文）只认
  str 不设长度上限——合法长文可超十万字，封顶会截断
  用户内容；标题/名称等展示与身份类已全部有界。
- 直达面系列至此覆盖全部 adapter 家族；下一候选为
  gateway/usecase 公开直达面复查或 QML 侧参数形状。
