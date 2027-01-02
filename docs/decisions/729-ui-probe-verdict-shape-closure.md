# ADR-729: ui_probe 验收判定层假成功收口——没验收到不许绿灯

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> `tools/ui_probe/` 判定层（`report.py` 聚合、`suite.py`
> 编排、各层 CLI 退出码、`scenario.py` 隔离子进程回传、
> `lint.py` 扫描计数）。起因：PR #55 CI 三平台测试仍红
> （远端 head `8d1a345` 未变，本地 ADR-726–728 修复待
> voyager 推送后远端重跑，voyager 本轮仍不在线）；
> Copilot 评审仍为 2026-12-08 一条 COMMENTED，无新意见；
> texts PR #2 远端 `52f9bb3` CI 绿，hub PR #2 远端
> `c525c27` schema/hub-checks 红（本地 `f2fb7b6` 已修
> schema 待推，verify 无签名为既有治理例外）。本轮延续
> 假成功审计到判定层：引擎修得再对，判定层假绿等于没修。

## 背景

探针实测（改前）判定层假绿成组存在：

- `build_ui_report` 什么层都不提供判 PASS；空 dict、零
  目标、零场景、零步骤、真机窗口不可见 + 对象树为空、
  summary 说失败但明细为空、步骤 `skipped`/`error` 状态、
  大写 `Warning` severity、`ok: false` 但无 load_errors，
  全部判 PASS。畸形形状（target 缺键、finding 缺键、step
  缺 status、section 是 list）则裸崩 KeyError/AttributeError，
  整份报告产不出来。
- `suite` 全 `--skip` + 空仓 lint 判 PASS exit 0；`--skip`
  拼错静默不生效；层子进程写了干净报告又非零退出照样
  ok；报告坏 JSON / 层超时裸崩丢报告；lint 只跑规则 2，
  规则 3（未声明信号参数）一键验收漏跑、只在 pytest 里；
  lint 扫到 0 个 QML 与扫干净不可区分。
- 各层 CLI 退出码与判定层口径不一：冒烟警告/绑定环/零
  目标 exit 0，真机警告/绑定环/窗口不可见 exit 0，场景
  errors/warnings 非零 exit 0，快照 root 在但有
  load_errors exit 0；`--wait-ms -1`、快照零/负根尺寸
  照跑。
- 场景隔离子进程：报告坏 JSON / `scenarios` 空表裸崩；
  非零退出但报告自称全过按报告绿灯；超时裸崩。

## 决策

- **判定口径**（`report.py`）：`None` = 该层显式跳过；
  提供了报告的层必须形状完整且真的验收了东西。空报告、
  零目标/零场景/零步骤（装配失败除外）、summary 计数与
  明细不一致（计数只认非负真 int，bool/str/None 是形状
  异常）、未知 severity（大小写归一后判）、未知步骤
  状态、真机窗口未可见/零尺寸/对象树为空、summary 缺
  关键计数，一律记失败行判 FAIL；畸形形状记失败行，不
  裸崩。全部层未提供（含 lint）判 FAIL；`lint=[]` 视为
  已扫描（调用方断言），单层干净子集仍 PASS。
  `SmokeReport.from_dict` 形状不对抛 ValueError。
- **suite 编排**：未知 `--skip` 直接 exit 2 不猜；全跳过
  判 FAIL（报告照落盘）；lint 两条规则都跑且扫描文件数
  为 0 判未验收；层子进程超时/报告不可读/非对象记
  `stage_error`；写了报告又非零退出保留报告明细并附
  `stage_error` 进 failures。
- **退出码同口径**：冒烟（零目标/加载失败/警告/绑定环）、
  快照（失败或 load_errors、根尺寸非正 exit 2）、真机
  （errors/warnings/绑定环/窗口不可见/对象树空、
  `--wait-ms` 负数 exit 2）、场景（failed 或噪声计数）
  与判定层一致，不再单独报 0。
- **场景隔离回传**：超时/报告不可读统一产出 setup_error
  失败报告；非零退出但报告自称全过记 setup_error，报告
  已判失败时退出码 1 是预期形态不重复记。

## 后果

- 产品代码零改动，无界面变化、无截图。旧测试 15 处钉的
  正是假绿口径（全跳过 PASS、零场景 PASS、tmp 仓 lint
  零扫描 PASS、真机警告 exit 0、全 None 判 PASS 等），
  按新口径修正并注明 ADR-729；假报告补全 window/tree、
  场景替身空表替成一条通过报告，保持各测试原意。
- 新增守卫 `tests/test_ui_probe_verdict_adr729.py` 61 则：
  合法子集仍过、假绿参数化全判 FAIL、suite 编排与各层
  退出码、隔离子进程回传。
- CI 是否转绿仍要等积压推送（voyager 不在线，本地待推
  积压含本轮）后远端重跑验证；Windows 红因 annotation
  无节点信息仍未确证同源，不预先猜修。
