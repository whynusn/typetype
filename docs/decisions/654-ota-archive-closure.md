# ADR-654: OTA 归档面收口——打包判定单点、zip 恢复权限位、成员先全量校验

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`utils/packaging.py`（新）、
> `integration/worker_command.py`、`presentation/adapters/update_adapter.py`
> 前置：ADR-648–653 修掉 PR CI 三平台已知红因与编码/文件系统/路径/
> 打包/日志面，修复积压待 voyager 上线推送；本轮继续预审计平台假设——
> OTA 更新归档面（ADR-014 链路的解压与安装定位段）

## 背景

开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台测试红为已知
（ADR-648–653 修复在本地未推）；Copilot 评审仍为 2026-12-08 的
一条、无新评审；texts/hub 公开 API 限流查不到，记账不假装查过；
voyager SSH 仍 Connection closed，待推积压不变。

本轮盘点 OTA 归档面，发现三处缺陷（均实测复现）：

1. **更新侧打包判定漏 Nuitka 形态**：`_install_dir` 与
   `_updater_script_path` 只认 `sys.frozen`（PyInstaller 口径），
   Nuitka 只注入 `__compiled__`、不设 `sys.frozen`（ADR-652 已
   坐实）。真实发布包里 OTA 永远走开发形态：安装目录按
   `sys.argv[0]` 猜、macOS 不认 `.app` 包（会把
   `Contents/MacOS` 当安装目录交给 updater 替换）、updater
   脚本按 `__file__` 上溯四层找仓库根（打包后不存在）——
   更新在最后一步恒失败或替换错目录。ADR-652 的判定当时只
   收敛在 integration 层，presentation 层够不着（分层门禁禁
   presentation → integration），两处各判一处、口径还不一致。
2. **zip 解压丢 Unix 权限位**：`zipfile.extract` 不恢复成员的
   `external_attr` 模式位。macOS 资产是 ditto 打的 zip，解出
   的 `main.app/Contents/MacOS/main` 权限 0o660、无 +x——
   updater.sh 重启判定 `[ -x ]` 恒假，更新后应用起不来
   （实测：0o755 成员解出 0o660）。
3. **归档成员校验只挡越界**：重复成员、仅大小写不同的成员
   （Windows/macOS 默认大小写不敏感文件系统上后者静默覆盖
   前者）、文件与目录同名/文件充当父目录，解压结果取决于
   成员顺序；`CON.txt` 等 Windows 保留设备名、`a/b:c` 的
   NTFS ADS 冒号、段尾点/空格（Windows 落地静默改名）、
   反斜杠（校验按 `/` 切段、POSIX 解压却落成单个怪名文件）
   全部放行，且校验与解压交错进行——非法成员排在后面时
   stage 已半解压。tar 侧 `extract` 不带 filter：setuid 位
   原样保留（实测 0o4755 解出仍 0o4755），且口径随 Python
   版本漂移（3.12 DeprecationWarning、3.14 改默认 data）。

## 决定

1. **打包判定单点**：新增叶子模块 `utils/packaging.py`
   `is_compiled()`（`__compiled__` 或 `sys.frozen`），任何层
   可导入；`worker_command` 与 `update_adapter` 共用。
   `ott_script_runner` 独立脚本运行、自带同口径一份不变。
2. **先全量校验、再解压**：两格式都先把全部成员规划成
   （规范化路径段， 是否目录）并逐个校验类型（zip 符号链接/
   FIFO 等特殊文件、tar 链接/设备/非文件目录一律拒），再做
   碰撞检查（重复、大小写碰撞、文件/目录同名、文件充当父
   目录；tar 根成员 `./` 跳过），全部通过才解压第一个成员
   ——非法归档不留半解压 stage。
3. **成员名跨平台口径**：拒绝反斜杠、Windows 非法字符
   （含冒号/ADS）、保留设备名（CON/PRN/AUX/NUL/COM1-9/
   LPT1-9，含带扩展名形态）、段尾点或空格、控制字符；
   `.` 段与空段规范化（tar `./` 前缀、双斜杠合法）。
   三平台同一口径，不等落地平台替我们改名。
4. **权限位恢复与剥离同口径**：zip 只认 `create_system=3`
   成员的模式位，POSIX 上恢复，剥 setuid/setgid/sticky 与
   组/其他写位，并保证属主可读写（目录可穿越）防 updater
   被自己解出的只读权限挡住；目录权限全部解压完后逆序套。
   tar 显式 `filter="data"`，与 zip 同剥离口径、不随
   Python 版本漂移。

## 影响

- OTA 在真实发布包里首次走对安装目录/updater 定位；
  macOS 更新后主程序保留 +x。非法/碰撞归档在解压前整体
  拒绝，错误经既有 statusChanged error 路径呈现，界面不变。
- 新增 `tests/test_ota_archive_closure.py` 22 则收口测试：
  打包判定、compiled 形态 .app/updater 定位、zip +x 恢复与
  setuid 剥离、目录权限后套、FIFO/碰撞/保留名/ADS/段尾/
  反斜杠拒绝且 stage 为空、tar data filter 剥位与重复拒绝。
- 无界面变化，不附截图。
- 后续候选：`app_paths` 资源根与 `qt_local_text_loader` 仍按
  `__file__`/`argv[0]` 上溯定位打包资源，Nuitka 下
  `__file__` 语义未实测，留待能跑打包验证的轮次。
