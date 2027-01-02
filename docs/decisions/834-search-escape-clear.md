# ADR-834: 搜索框 Esc 清空收口（opt-in 基类单点）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-828–833 键盘收口的搜索框补全。

## 盘点结论（实证）

三处搜索框（开源文库条目搜索、发现弹窗搜索、文本源
列表搜索）的清除钮都是 NoFocus、不进 Tab 链，键盘
用户清空搜索词只能逐字退格或全选删除。离屏探针
实证：条目搜索框输入 abc 后按 Esc，文本纹丝不动；
发现弹窗搜索框输入 xyz 后按 Esc，弹窗直接关闭、
搜索词保留——Esc 的第一语义在搜索框里应是清空
（浏览器/文件管理器同口径），关窗是第二下。

## 决策

RinUI `TextField.qml` 加 opt-in 属性
`escapeClearEnabled`（默认关，LOCAL_MODIFICATIONS
修改 41），三处搜索框开启，文字一字不删：

- **有词 Esc 清空**：`text = ""` 与清除钮同路，
  各框既有 onTextChanged 去抖随之恢复全表；事件
  吞掉，弹窗不关。
- **空框 Esc 不接管**：不设 accepted，事件继续
  冒泡到弹窗内容根的关窗兜底（ADR-433），第二下
  Esc 关窗。实现用通用 `Keys.onPressed` 而非
  `onEscapePressed`——特定键处理器默认吞键，
  accepted=false 也放行不了（探针实证空框关不
  了窗，改通用处理器后恢复）。
- **表单字段默认不开**：设置/登录/标签等输入框
  Esc 语义不变，不会误清已填内容；ComboBox 内层
  frameless 框不开，弹窗 Esc 语义不变。

## 验证

- 目标测试 tests/test_adr834_search_escape_clear.py
  （基类 opt-in/吞键与放行/三处开启静态锁）+
  ruff check/format 过。
- 探针改前：条目搜索 Esc 后文本仍 abc；发现弹窗
  Esc 直接关窗、xyz 保留。改后：条目搜索 Esc
  清空、焦点保留；发现弹窗 Esc1 清空不关窗、
  Esc2（空框）关窗。截图
  hidden_files/screenshots/adr834-after/，改前对照
  adr834-before/。探针须带 QML_DISABLE_DISK_CACHE=1，
  否则磁盘缓存会让基类改动不生效（本轮实证）。
- 全量分片与空基线比对见提交信息。
