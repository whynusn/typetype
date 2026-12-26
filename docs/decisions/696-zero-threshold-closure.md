# ADR-696: 零阈值收口——合法 0 不再被或或默认值吞掉，达标开关显式落盘

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/qml/helpers/SliceCriteria.js`（取值单点
> `pickDefined`）、`HubLoadDispatcher.loadSlicePrefs`、
> `HubLaunchHandler._criteriaFor` / 物化启动路、
> `TextLoadHubPage` 偏好回读/保存接线、后端
> `utils/slice_criteria.infer_condition_on`（推断单点）、
> 指标偏好 store/usecase/bridge 保存签名、
> `bridge.getRestoredSliceSettings`。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审；texts/hub 的
> PAT 无权限未查。voyager SSH 连接关闭，待推积压不变
> （typetype 75e2d28..5df8a3a + 本轮、hub
> c525c27..f2fb7b6），下轮先补推。

## 背景

达标阈值的 0 是合法值：三个 SpinBox 均 `from: 0`，把
速度设 0 即只卡击键 + 键准；后端判定 `speed >= 0` 恒
过，Python 落盘也原样存 0。但三处取值口径把 0 当缺失：

- `loadSlicePrefs`：击键直传（0 保留），速度/键准用
  `prefs.speed_min || 100`、`|| 95`。探针：落盘
  0/0/0 + 连达标 3 次，回读面板变 0/100/95——关掉的
  两项阈值无声复活，下次开始按 100/95 卡达标反复重打；
  save 路再把复活值写回偏好，错误自我固化。
- `_criteriaFor`（恢复路）：save/set 两份逐字重复共
  12 处 `||`，恢复的 0 阈值被当前面板值覆盖，击键 0
  在此也不保留（与偏好路矛盾）；降幅 0 同样复活。
  且关达标时 save 路把面板阈值清零落盘，下次打开
  面板值已丢（靠 `||` 复活 100/95 掩盖）。
- `getRestoredSliceSettings` 由「任一阈值非 0 或
  on_fail≠none」反推 `condition_on`，漏
  `pass_count_min`：全 0 + 连达标 3 次 + 不重打被判
  关，连达标被强制回 1；on_fail=retype 时又触发
  `_criteriaFor` 把面板 6/100/95 全套强加回来。
- 物化启动路直取面板值组 `setupSliceMode` 参数：
  关达标也把面板阈值写进进度 metrics，恢复时反推
  成开；恢复的 0 阈值被面板覆盖。
- 偏好文件根本不存达标开关，回读不恢复
  `conditionChecked`，开关状态每次打开文库页重置。

## 决定

1. **QML 取值单点 `helpers/SliceCriteria.js`
   `pickDefined(value, fallback)`**：只在 undefined /
   null 时回退，0 / false / "" 原样保留。
   `loadSlicePrefs` 与 `_criteriaFor` 全部数值/布尔/
   字符串字段改走它，`||` 数值回退清零。
2. **save/set 分工明确**：`_criteriaFor` 先以
   pickDefined 组一份 values（恢复值优先、缺键回退
   面板）；save 路原样保存 values + `conditionOn`
   （关达标不清零，面板设置下次还在）；set 路为会话
   生效值（关达标清零阈值、达标次数回 1、失败
   不重打），语义与旧口径一致。
3. **物化路走 set 生效值**：`startMaterializedText`
   与其它启动路同口径取 `criteria.set`，不再直取
   面板值。
4. **达标开关显式落盘**：偏好新增 `condition_on`
   （默认 False，与面板默认关一致），保存签名
   bridge/usecase 各加一参（Python 侧默认 False，
   旧调用不破）；回读恢复 `conditionChecked`。
5. **推断单点 `utils.slice_criteria.infer_condition_on`**
   只用于旧数据缺键：任一阈值非 0 或连达标 > 1 判开；
   进度 metrics 的 on_fail 是会话生效值（关恒 none）
   计入，偏好旧文件的 on_fail 是面板原值不计入
   （关达标存下的 retype 不误判开）。bridge 恢复
   推断与偏好 store 旧文件补齐共用本函数。
   进度 metrics 不新增字段：全 0 + 达标 1 次 +
   不重打与关达标生效值逐字相同，判关无语义损失。

## 验证

- 新增收口测试 10 则（`test_adr696_zero_threshold_closure.py`）：
  QJSEngine 实跑 pickDefined（0/false/"" 保留、缺键
  回退）、推断三口径、偏好 0 阈值 + 开关往返、旧文件
  推断两例、bridge 全 0 + pass 3 恢复判开、QML 三处
  接线静态锁死（无 `||` 吞值、save 保留/set 清零、
  物化走 set、页面回读/保存开关）。
- 旧断言同步：`test_qml_hub_load_dispatcher`、
  `test_qml_hub_launch_handler`、`test_adr482`
  （保存组装多 condition_on 一键）。
- ruff / 分层 / 动态执行 / ADR 索引检查过；全量测试
  与基线比对见提交信息。无界面变化（面板控件不变，
  只是回读值与开关恢复正确）。

## 已知局限

- 旧偏好「开达标 + 全 0 + 达标 1 次 + retype」与
  「关达标」落盘形态相同，推断判关；阈值全 0 本身
  不丢，仅失败重打行为回退为不重打，用户重新打开
  开关即恢复。此后保存带显式开关，不再有歧义。
- 分片综合成绩未加权平均 + 键准未钳制（审计备选）
  当前无界面承接（死槽登记在案），接回界面前再修。
