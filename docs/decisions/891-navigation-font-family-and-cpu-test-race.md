# ADR-891: 导航量宽字体改读 Utils.fontFamily + CPU 上限逃生开关测试竞态收口

<!-- 状态: accepted | 决策日期: 2026-12-20 | 最后验证: 2026-12-20 -->

> 日期：2026-12-20 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，RinUI NavigationBar 量宽单点 +
> `test_ci_platform_closure` 两处断言，无界面变化。

## 背景（实证）

ADR-890 推送后 PR #55 新 head `4a03352` CI：
格式/风格/分层/ADR 索引/配置兼容双事件全过；
macOS 双事件各剩 1 failed（15657 passed）——
`test_scenarios_are_free_of_qml_noise`，全部
app 场景各一条
`missing font family "Microsoft YaHei"`，
Monospace 警告已清零；Linux 双事件一过一挂，
挂的一件剩 1 failed（15692 passed）——
`test_cpu_limit_launch_and_escape_hatch`
断言 `assert 143 in (-9, -24)`。Windows 双
事件核查时仍在跑。texts PR #2 / hub PR #2 /
assetdeck PR #1 公开 API 本轮限流（403 rate
limit）未能复核；上轮已核 texts 全绿、hub 仅
verify 无签名治理例外、assetdeck 全绿，三仓
无新提交。

根因一：`RinUI/themes/utils.qml` 的
`fontFamily` 早已平台门控（Windows 才
Microsoft YaHei、其余应用字体），但
`NavigationBar.qml` 量宽 `TextMetrics`
硬编码 `font.family: "Microsoft YaHei"`——
macOS 无此族刷别名警告，且量宽字体与导航
标签实际字体（`Utils.fontFamily`）不一致，
非 Windows 平台宽度本就量错。全仓 QML
`font.family` 字面量仅此一处。

根因二：逃生开关形态硬上限 1 CPU 秒，原
断言假设播种耗 CPU 必超 1 秒、进程被系统
杀（-9/-24）。快 runner 上播种可在 1 CPU
秒内完成，进程空转不再耗 CPU，沉降判定
（播满 + 存活 3 秒）先成立，测试 terminate
后走 ADR-752 优雅关停退出 143（128+SIGTERM）。
143 不是被杀也不是误退出，是竞态的另一
合法结局；另一 Linux 事件同轮通过即为
竞态实证。

## 决策

- NavigationBar 量宽 `TextMetrics` 的
  `font.family` 改读 `Utils.fontFamily`，
  与导航标签同族；Windows 仍为 Microsoft
  YaHei 逐字不变，其余平台量宽与标签一致。
- 新增守卫
  `test_qml_font_family_never_hardcoded_literal`：
  RinUI + src 全部 QML 的 `font.family`
  字面量形态清零锁死，族名一律经
  `Utils.fontFamily` / `Utils.iconFontFamily`
  或注入的真实族名。
- CPU 上限逃生开关断言认两种结局：被系统
  杀（-9/-24），或播满存活被 terminate
  优雅退出（143/-15 且播种数达阈值）；两种
  结局都须 stderr 无「CPU 时间上限」说明。
  证明力不降：逃生开关失效被抬升必印上限
  说明，误判危险线退出必是退出码 1 且零
  播种，两者仍被断言抓住。

## 后果

- macOS 场景噪声的最后一类字体别名警告
  应清零，导航量宽在非 Windows 平台与
  标签同字体；以推送后 CI 复核为准。
- CPU 上限测试不再依赖 runner 播种速度，
  快慢两种机器结局都确定。
