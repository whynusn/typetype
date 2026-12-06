# ADR-597: wenlai_provider.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`wenlai_provider.py` 剩余单点盲区目标测试收口（`tests/test_adr597_src_gaps.py` 新增 36 则）；生产代码零改动；QML 一字未动
> 前置：ADR-596（其“下轮候选”点名 wenlai_provider.py 32 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-596 轮）显示 `src/backend/integration/wenlai_provider.py` 73%（139 句 / 32 缺失 / 13 未走完弧），为全仓 src/ 缺失最多。既有测试（`tests/test_wenlai_provider.py`，9 则）只覆盖了随机文解析主路径、长度参数省略、相邻段导航两种参数组合、难度与分类的 levelStats 主路径、401 与 `last_error` 重抛；`login` 整方法、`_parse_difficulty_list` 整方法、`_data` 的无 last_error 与非 200 码分支、`_safe_int` 转换失败分支、空 token 鉴权头、`update_base_url`、`_url` 无前导斜杠分支、难度列表分支、分类脏条目、`_parse_text` 的非 dict 与空标题空内容分支从未被驱动。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。晴发文 Provider 只依赖注入的 `ApiClient`（`request` 返回 dict / None，`last_error` 属性），全部以 `MagicMock` 替身驱动，无真实网络、无平台分支。定向覆盖跑（仅本文件 + 既有 wenlai 三文件）复现了与全量报告完全一致的缺失清单（32 行，含 244->237 一条未走完弧），无报告外追加行。
- 本轮缺口逐项（ADR-596 轮全量报告），按函数分组：
- `update_base_url`：32（整方法）。
- `_url`：36（无前导斜杠分支）。
- `_auth_headers`：42（空 token 返回 `{}`）。
- `_data`：67（无响应且无 `last_error` 时抛错）、72-75（非 200 非 401 码的 msg/message/默认三路）。
- `_safe_int`：86-87（转换失败返回 0）。
- `login`：104-117（整方法从未调用）。
- `get_difficulties`：194（列表分支）、196（非 dict 非列表返回 `[]`）、211（无 levelStats 返回 `[]`）。
- `_parse_difficulty_list`：214-225（整方法从未调用）。
- `get_categories`：235（非列表返回 `[]`）、239（非 dict 条目跳过）、244->237（无 code 条目跳过的未走完弧）。
- `_parse_text`：250（非 dict 抛错）、254（空标题默认“未知标题”）、259（空内容抛错）。
- 另补一条报告未列为缺失、但分支未锁死的默认：`fetch_adjacent_text` 的 `category or "wangwen"`（既有相邻段测试只传过非空 category，`or` 的假一侧从未走过），以 H1 锁死。

## 决定

1. **新测试 `tests/test_adr597_src_gaps.py` +36 则**，分 8 组：
- A URL 与鉴权头 ×4：`update_base_url` 去尾斜杠并生效（A1，32）；`_url` 补前导斜杠（A2，36）；空字符串 token（A3，42）与 None token（A4，42）均不发鉴权头。
- B `_data` 错误分支 ×6：无响应且无 `last_error`（B1，67）；非 200 取 msg（B2）、取 message（B3）、两者皆无取默认（B4，72-75）；空 msg 穿透到 message（B5，`or` 链）；缺 code 键不抛错、正常返回 data（B6，76 行的 `response.get("data", response)` 默认分支）。
- C 安全转换守卫 ×5：`_safe_int` 坏字符串返回 0（C1，86-87）；首键 None 落到次键（C2，82-83 的 `continue`）；`_safe_float` 坏字符串（C3）与 None（C5）返回 0.0；`_safe_str` 非字符串标题回落到 name（C4，99-101）。
- D `login` 整方法 ×6：全字段成功解析并断言 POST 地址与 json 载荷（D1，104-117）；`accessToken` 回落（D2，112）；非 dict 响应（D3，110-111）；缺 token（D4，113-114）；用户名回落到入参、displayName 默认空（D5，115-116）；401 抛鉴权错（D6，69-70 经 login 路径）。
- E `get_difficulties` 列表分支与 `_parse_difficulty_list` ×5：列表解析 + 跳过非 dict 条目 + 按 id 排序（E1，194、214-225）；非 dict 非列表（E2，196）；dict 无 levelStats（E3，211）；未知标签过滤、count 为 None 记 0（E4，204、207）；空 levelStats（E5，209 空列表排序）。
- F `get_categories` 脏条目 ×4：非列表（F1，235）；跳过非 dict 条目（F2，239）；跳过无 code 与空 code 条目（F3，244->237 未走完弧）；name 缺省时取 code（F4，245 的 `or code`）。
- G `_parse_text` 标题与内容守卫 ×5：非 dict 抛错（G1，250）；无标题键取“未知标题”（G2，254）；name 回落并截 `#` 后缀（G3，252、255）；空内容（G4）与非字符串内容（G5，257-259）。
- H `fetch_adjacent_text` 参数默认 ×1：空 category 默认 `wangwen`（H1，`or` 假一侧）。
2. **测试夹具**：`_provider()` 以 `MagicMock` 替 ApiClient（`request.return_value` 预置响应，`last_error` 默认 None——注意 MagicMock 默认属性为真值替身，B1 必须显式置 None）；`_random_data()` 预置 `{bookName, content}` 的 200 响应并以关键字覆盖字段。
3. **覆盖率**：`wenlai_provider.py` 73%→100%（139 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 36 passed（0.65s；与既有 `test_wenlai_provider.py` 同跑 45 passed）；定向覆盖跑实测 0 缺失，与全量报告一致，无报告外追加行。
- ruff check 与 format --check 全仓通过（目标测试文件经 `ruff format` 一次整理后复跑仍 36 passed）。
- 变异探针 `hidden_files/probe_adr597_src_gaps.py`：33 个，抓获 33，预期无操作 0，问题 0（日志 `hidden_files/probe_adr597_src_gaps.log`）。首轮 31/33 + 2 问题：P08 锚点缩进取错（`_safe_float` 的 except 在 8 列、`_safe_int` 的在 12 列，探针误用后者）与 P21 锚点子串碰撞（12 列的 `return sorted` 行包含 8 列锚点文本，计数为 2），两者修正锚点后复跑抓获；探针全程恢复校验哈希一致。探针脚本本身无反斜杠（`py_compile` + 反斜杠计数 0 校验，AGENTS.md 教训）。
- 全量（覆盖跑，830.74s）：10426 passed / 0 failed / 1 warning（上轮 10390，+36 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：wenlai_provider.py 73%→100%（32→0 缺失、13→0 未走完弧）；src/ 整体 98%→99%（263→231 缺失、87→74 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-596 轮相同）。

## 已知局限

- 各测试只锁 `wenlai_provider.py` 的分支逻辑，不覆盖真实晴发文服务的联通（以 MagicMock 替身锁定请求构造与响应解析）；`ApiClient.request` 本身的真实网络行为由 infrastructure 层测试覆盖，不在本轮口径内。
- `login` 的密码以明文 dict 经 `_request` 递出：本轮只锁“发了什么”，不改传输形态（与既有 `ApiClient` 的 HTTPS 假设一致）。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（ADR-596 轮报告：wenlai_gateway.py 17 行、source_status_store.py 22 行、smart_router.py 20 行，均需先分类可测与平台/网络残留）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`wenlai_provider.py` 的 32 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——H1 锁死的 `category or "wangwen"` 假一侧除外，已记入决定。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 既有 wenlai 三文件）实测 32 行缺失，与全量报告一致，无报告外追加行；H1 是报告清单之外、人工走查发现的未锁死分支，同样收口。
- `MagicMock` 的 `last_error` 必须显式置 None：默认属性是真值替身，B1 若不置 None 会走到重抛分支而非 67 行——替身默认值的陷阱，写进夹具注释。
- 变异锚点必须按实际缩进逐字取、并防子串包含（P08/P21 教训）：同名结构出现在不同缩进时，锚点只取行首空格数会数出 0 或 2；修正办法是按真实缩进取锚点、或把上一行上下文并进锚点。
