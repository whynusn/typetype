# ADR-853: 拖入/粘贴仓库链接进添加订阅（预填 + 自动预览）

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ott_sdk 分类、剪贴板判定、桥接槽/信号、
> 拖放/粘贴路由、添加订阅对话框预填。无新文字（R2）。

## 盘点结论

ADR-850/851 让添加订阅对话框认 GitHub 仓库主页/clone/
blob/tree 与 Gitee/GitLab 文件页地址，拖放线（ADR-841–
848）与粘贴线（ADR-849/852）让文本/字体/快照/纯文本任意
页进窗。剩的对称缺口是仓库链接本身：从浏览器把仓库主页
拖到窗口上，uri-list 非 file 被 entered 拒绝（ADR-846
防把地址当正文）；复制链接后 Ctrl+V，跟打页把地址当正文
载入、其他页毫无反应。用户得自己找到开源文库、打开添加
订阅、再粘贴——地址明明已经在手边。

## 决策

- **判定口径单点在后端**：`ott_sdk.normalize.
  classify_repo_subscription_url`——能被 ADR-850/851
  规范化转成 manifest 的仓库地址，或本身已是 manifest
  形（https/file 以 ott-repo.json 结尾，与对话框校验
  同口径），回规范形；普通链接/图片/仓库子页/正文夹
  链接（整串判定、串内空白不认）回空。QML 不再镜像
  一份规范化规则，拖放判定经桥接 `classifyRepoUrl` 槽。
- **拖入**：UploadDropArea 扩认 kind `repo`（文库图标，
  无提示文字）——uri-list 第一个可订阅链接、或纯文本
  整串是仓库地址，发 `repoDropped`；MainDropImport
  `routeRepo` 先 push 载文页、核对 currentPage、再调
  桥接 `requestOpenAddRepo`（再分类一次、只发规范形
  `openAddRepoRequested` 信号）。
- **粘贴**：用例 `clipboard_repo_url`（剪贴板含 file://
  时文件优先回空）；跟打页 Ctrl+V 经桥接在
  `loadTextFromClipboard` 分流（与字体/快照同款
  `clipboardImportRequested("repo", [url])`，会话不动、
  Esc 可取消），非跟打页 MainPasteImport 经
  `clipboardRepoUrl` peek 后同路 `routeRepo`。其余纯
  文本行为逐字不变。
- **对话框预填 + 自动预览**：HubAddRepoDialog
  `openWithUrl` 预填规范形，onOpened 填框后自动预览
  （预览派发抽 `_startPreview` 与预览按钮共用）；
  Connections 挂对话框自身（常驻无 active 守卫）。
  **不自动订阅**——确认与信任门仍归用户，与快照拖放
  只干跑预览（ADR-845）同口径。
- 桥接槽 183→186、信号 155→156（adr614 计数同步）。

## 验证

- `tests/test_adr853_repo_link_drop_paste.py`：分类
  （仓库形规范化、manifest 形直通、普通链接/子页/正文
  夹链接/毒化输入拒绝）、用例剪贴板判定（文件优先、
  毒化 reader）、桥接槽/信号/分流（文件分流优先于
  仓库链接、纯文本不变、毒化回包再分类）、QML 接线
  静态契约。
- 离屏探针（真 QML MainDropImport+MainPasteImport+
  HubAddRepoDialog+假桥接）：拖链接判定 repo+规范形、
  普通链接拒绝、纯文本整串 repo/正文夹链接 plain、
  routeRepo push 载文页+对话框预填+自动预览且零
  addRepo、非跟打页粘贴同路、普通文本粘贴不动作，
  全过。截图 hidden_files/screenshots/adr853-after/。
