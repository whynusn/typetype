# ADR-892: Windows CI 收口（一）——摘要超时掩盖 + 超长参数 id + 路径口径

<!-- 状态: accepted | 决策日期: 2026-12-20 | 最后验证: 2026-12-20 -->

> 日期：2026-12-20 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，CI workflow + tests/conftest +
> scripts/check_layering + 导入类测试辅助函数，
> 无界面变化。

## 背景（实证）

ADR-891 推送后 PR #55 head `de66b73` CI：
Linux/macOS/格式/风格/分层/ADR 索引/配置兼容
双事件全过；Windows 双事件在跑满约 92/95 分钟后
被取消（job `timeout-minutes: 90`）。取 job 日志
（85MB）实查：测试本体 12:58–13:32 UTC 跑完
（14348 passed / 242 failed / 80 skipped /
5 error，最后一例 13:31:58 到 100%），随后失败
摘要逐例倾倒整份 QML 源码 repr，日志以约
0.6MB/分钟刷出，58 分钟未刷完即撞超时被取消——
真实失败被摘要本身掩盖，此前两轮 Windows 也都
在约 1 小时时被新推送取消、从未跑完，这次是
第一次拿到完整失败清单。texts PR #2 全绿、
assetdeck PR #1 全绿、hub PR #2 仅 hub-checks
红（manifest 无签名治理例外，等用户拍板）。

242 例失败与 103 例 setup/teardown ERROR 的
根因分布（annotation 逐例归类）：

- 103 例 ERROR：参数化把整份 QML 源码/十万字
  毒串当参数，默认 id 即参数原文，nodeid 数万
  字符；pytest setup/teardown 把 nodeid 写进
  `PYTEST_CURRENT_TEST` 环境变量，Windows 环境
  变量上限 32767 字符，超限即
  `ValueError: the environment variable is
  longer than 32767 characters`。
- 约 90 例导入类失败：测试辅助函数用
  `Path(unquote(url.replace("file://", "")))`
  裸剥前缀，Windows 上得到 `\C:\Users\...`
  无效路径（Errno 22）；产品侧
  `file_url_to_path` 本就处理盘符，缓存文件
  已正确生成，坏的只是测试读回。
- 约 50 例分层门禁失败：`check_layering.py`
  站点相对路径与 Violation 显示用 OS 分隔符，
  Windows 上 `src\backend\...` 与登记表
  `src/backend/...` 键不匹配，已登记站点被
  误报未登记。
- 其余：路径分隔符断言（src\qml\...）、CRLF
  （子进程输出/脚本缓存）、POSIX 专属功能未
  门控（O_DIRECTORY/fcntl/管道凭据//dev/input
  解析等）、对话框/剪贴板路径形态、实例锁
  PermissionError 等，留待后续轮次逐类收口。

## 决策

- 三平台测试命令加 `--tb=short`：失败摘要不再
  逐例倾倒源码 repr，annotation 插件仍逐例给出
  失败信息；失败照常红，只是不再被摘要拖过
  job 超时掩盖。（该 workflow 改动因 PAT 无
  Workflows 权限单独成提交待推，见 ADR-894
  前置说明；其余改动先行推送。）
- `tests/conftest.py` 加
  `pytest_make_parametrize_id` 钩子：长于 64 的
  str/bytes 参数 id 改「参数名-长度-内容指纹」，
  短参数保持默认 id；nodeid 从此有界，
  PYTEST_CURRENT_TEST 不再超限。
- `scripts/check_layering.py` 站点相对路径与
  Violation 文件显示统一 POSIX 分隔符
  （`as_posix()`），登记表键三平台同口径。
- 导入类测试（adr865–887）file URL 读回统一走
  产品单点 `file_url_to_path`；hub 订阅类测试
  `f"file://{path}"` 拼接改 `Path.as_uri()`
  （Windows 上前者生成 `file://C:\...` 无效
  URI，订阅恒回 None）。
- 新增守卫 `test_adr892_windows_ci_closure`
  锁死以上四条（workflow 短摘要、id 短化、
  分层 POSIX、测试内无裸剥 file://）。

## 后果

- Windows job 应在测试本体时长（约 34 分钟）
  内给出确定红/绿，剩余失败逐类可见、可收口；
  以推送后 CI 复核为准。
- 本轮不改产品行为；剩余 Windows 失败按
  路径断言 → CRLF → POSIX 门控 → 对话框/
  剪贴板/实例锁的顺序在后续轮次收口，
  直到三平台全绿（hub 无签名治理例外除外）。
