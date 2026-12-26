# ADR-138: Phase 7 完成宣告——字符统计快照同步 QML 入口收口（Phase 7-part4）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 7 自 part1（ADR-135）起，把 Phase 6（ADR-134 已收口）的离线
快照闭环接到设置页：part1 落导出 / 导入入口，part2 关闭增量导出
写盘失败的水位回滚问题，part3 以安全网版收回“恢复仍只走 CLI”
的排除决定。part3 之后，设置页快照同步已完整：导出（全量 /
增量）、导入（预览 / 合并）、恢复（预览删除清单 + 确认对话框 +
恢复前备份）全部进界面，CLI 仍保留为程序化与运维路径。本轮不再
抽取新子系统：实地审计 Phase 7 的既定范围是否全部落地，把收口
不变量固化为自动化门禁，并宣告 Phase 7 完成；未完成或有意不做的
项如实列在“不做 / 后续”中，不以宣告掩盖。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part3 每轮一篇 ADR，编号 135–137 连续

| 轮次 | 落地内容 | ADR |
|:---|:---|:---|
| part1 | CharStatsAdapter 新增 exportSnapshot / importSnapshot 与三路信号（导出 / 导入 / 失败；导入先干跑再真实导入，故总带 changed_chars），Bridge 转发信号并提供对话框槽与直写路径槽，settings/CharStatsSyncSection.qml 为设置页第八区块（导出卡全量 / 增量、导入卡预览 / 合并、状态行），SettingsPage 只做实例化；同步语义与 CLI 完全一致（max 合并、幂等、非法快照零写盘）；恢复有意不进界面、仍只走 CLI | 135 |
| part2 | 增量导出写盘确认两段提交：服务层新增 prepare_delta_snapshot() / confirm_delta_export()（确认只标准备时列出的字，空增量空操作，非增量确认拒绝），export_delta_snapshot() 收窄为内存内调用语义；CLI export --delta 与 QML 入口均改为写盘成功后才推进水位，写盘失败返回码 2 / 发 failed 信号且水位不动；快照格式与合并语义不变，Bridge 与 QML 区块零改动 | 136 |
| part3 | 恢复 QML 入口（安全网版）：服务层新增 preview_restore()（干跑删除清单，只接受全量快照，增量包拒绝），Adapter 新增 previewRestoreSnapshot() / restoreSnapshot() 两步入口（预览 → 确认对话框确认 → 恢复，确认时恒写恢复前备份，备份写失败取消恢复、库未改动），Bridge 转发两路新信号并提供对话框槽与直写路径槽，CharStatsSyncSection 新增恢复卡与确认对话框（删除清单前 20 字 + 备份路径）；取代 ADR-135 的“恢复仍只走 CLI”排除决定，CLI 仍保留 | 137 |

### 2. 界面闭环的另一端：经 Adapter 的双库端到端往返

收口门禁 `tests/test_phase7_closure.py` 用真实 SQLite 库、经
CharStatsAdapter 信号跑通整条界面链路，而非只断言文件存在：A 全量
导出 → B 干跑预览与真实导入报告一致、重复导入幂等（new=0、
changed=0）；B 增量导出走两段提交、写盘成功后水位推进、再次导出
为空；B 经预览删除清单 + 恢复前备份恢复到 A 的全量快照、库精确
等于快照、备份为恢复前全集且可作下一次 restore 的输入；增量包
恢复与非法快照均发 failed 且零写盘。

### 3. 链路文件与格式不变量

- QML：`src/qml/settings/CharStatsSyncSection.qml`（导出卡 / 导入卡 /
  恢复卡 + 恢复确认对话框 + 状态行），SettingsPage 只做实例化，
  `src/qml/settings/qmldir` 已注册。
- Bridge：五路信号（exported / imported / failed / restorePreviewed /
  restored）转发齐全，对话框槽与直写路径槽齐全（导出 / 导入 /
  恢复预览 / 恢复四组）。
- Adapter：exportSnapshot / importSnapshot / previewRestoreSnapshot /
  restoreSnapshot 四个入口齐全，无服务时均发 failed、不抛异常。
- 服务：export_snapshot / prepare_delta_snapshot /
  confirm_delta_export / import_snapshot / preview_import /
  preview_restore / restore_snapshot 齐全；CLI export / import /
  restore 三子命令与 --delta / --no-mark-synced / --dry-run /
  --backup-to 齐全（Phase 6 既有，Phase 7 全程未改语义）。
- 格式：schema_version 恒为 1、条目按码点排序、kind 缺失视为
  full、未知 kind 整包拒绝、恢复只接受全量快照、合并仍为 max
  语义（跨设备合计是下限而非求和）。

## 决策

- 宣告 Phase 7 完成：范围 = 字符统计快照同步的 QML 入口（设置页
  导出 / 导入 / 恢复完整闭环）与增量导出写盘确认两段提交。
  后续字符统计工作按新需求立项，不再挂 Phase 7 名下。
- 新增收口门禁 `tests/test_phase7_closure.py`（10 测）：ADR
  135–137 连续且 138 存在、Adapter 与 Bridge 与 QML 的界面表面
  齐全、经 Adapter 的全量导出 → 干跑预览 → 真实导入 → 幂等重导
  往返、增量两段提交与水位、预览删除清单 + 备份 + 恢复往返、
  增量恢复拒绝与非法快照零写盘、快照格式不变量。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `test_phase7_closure.py` 10 测 + part1 / part2 /
  part3 既有同步测试 + phase6 收口与字符统计同步组。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，LD_LIBRARY_PATH=hidden_files/qtlibs +
  QT_QPA_PLATFORM=offscreen）：1975 passed / 28 failed / 4 skipped /
  6 errors；总数较 Phase 7-part3 基线（1970 passed / 26 failed /
  4 skipped / 3 errors）+10 恰为本轮新增测试，非 ui_probe 失败集
  与基线逐项一致；ui_probe 9 项失败（3 failed + 6 errors）经
  git stash 对照验证为改动前既存失败，与本轮改动无关（本轮只改
  测试与文档，未动代码与 QML）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做远端传输（无服务端点、无账号、无自动同步；且与“不依赖
  额外服务器资源”的目标相冲突，属下一阶段候选）。
- 不改 max 合并语义：求和式合并（设备维度增量协议）仍未立项，
  跨设备合计仍是下限而非求和，不得把本轮载体说成“已求和”或
  “已远端同步”。
- 不做快照签名：按 ADR-133 的信任模型，快照文件是用户自选通道
  搬运的本地文件，不当成不可信输入做验签；导入校验仍只保证格式
  与范围合法。
- 不给恢复加跳过确认的参数进 QML 路径：对话框确认是 part3 的
  安全核心，程序化直写槽不经过对话框是显式选择，不是缺口。
- 不动三仓中的另外两仓（open-typing-texts / ott-source-hub）与
  main 分支；本轮只改 typetype 的 dev/overhaul，提交只留本地。

## 后续

- Phase 7-part4 完成；下一轮按新需求立项（远端传输、AI Typing
  Coach、更细粒度学习分析均为候选）。
- 快照格式升级时 schema_version 递增；恢复仍只接受全量快照，
  kind 枚举新增值时旧客户端读到未知 kind 必须整包拒绝。
