# ADR-890: 等宽族名须经字体库校验——FixedFont 解析结果本身可能是通用名

<!-- 状态: accepted | 决策日期: 2026-12-20 | 最后验证: 2026-12-20 -->

> 日期：2026-12-20 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，`font_setup.system_fixed_font_family`
> 单点 + 测试替身，无界面变化。

## 背景（实证）

ADR-889 推送后 PR #55 新 head `55df6b19` CI：
Linux 双事件与格式/风格/分层/ADR 索引/配置兼容
全过；macOS 双事件由 3 failed 降为 1 / 2 failed
（15652 / 15651 passed）——信箱与进程上限两处
已清，剩 `test_scenarios_are_free_of_qml_noise`：
全部 app 场景（真实 bootstrap 装配）各一条
`missing font family "Monospace"`。另一事件另有
`app-typing-keyboard-nav` 焦点断言失败，为
ADR-786 已记录的既有间歇抖动（双事件一过一挂）。

关键证据：警告点名的是首字母大写的 `Monospace`，
而源码里 QML 回退写的是小写 `monospace`，且
app 场景走真实 bootstrap、ADR-786 起就注入
`systemFixedFontFamily`，ADR-889 补的探针注入
对 app 场景不构成变量。结论：macOS 上
`QFontDatabase.systemFont(FixedFont).family()`
解析结果本身就是通用名 `Monospace`，而字体库
无此族——ADR-786 换了注入路径，却没校验解析
出的族名是否真实存在，警告原样保留。Linux 上
FixedFont 为 `monospace` 且 fontconfig 族表含
`Monospace`，故本地恒绿、掩盖了这一点。

texts PR #2 与 hub PR #2 本轮公开 API 限流
（403 rate limit）未能复核；上轮已核 texts 全绿、
hub 仅 verify 无签名治理例外，两仓无新提交。
Windows 双事件本轮核查时仍在跑，结果下轮看。

## 决策

- `system_fixed_font_family()` 解析后先与
  `QFontDatabase.families()` 核对（大小写不敏感）：
  在库则逐字返回（Linux `monospace` 不变）；
  不在库按偏好序（Menlo / SF Mono / Monaco /
  Consolas / Cascadia Mono / Courier New /
  DejaVu Sans Mono / Liberation Mono /
  Noto Sans Mono / monospace）挑真实存在且
  `isFixedPitch` 的族，再不行取库中首个等宽族、
  系统通用族（同样须在库），全无才回退通用名。
- `setup_app_font` 替身登记的跳过条件改大小写
  不敏感比较，解析结果为 `Monospace` 形态时
  不再登记自指替身。
- 测试替身 `_make_font_db` 补 `families` /
  `isFixedPitch` / `GeneralFont`；新增 5 则
  用例锁死五条回落路径（含 macOS 实测形态）。

## 后果

- macOS 打字区字体未就绪时回退到真实等宽族
  （Menlo），启动与场景不再刷字体别名警告；
  场景噪声门禁的 macOS 残差应随之清零，
  以推送后 CI 复核为准。
- 每次启动多一次 `families()` 枚举（字体库
  本已在 setup 阶段填充），无可见行为变化。
