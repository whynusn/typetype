# ADR-686: 本地文件身份 / 扩展名大小写收口

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `utils/file_scan.py`（新）、`config/app_paths.py`、
> `integration/file_font_repository.py`、
> `integration/file_ziti_repository.py`、
> `integration/file_trainer_repository.py`、
> `integration/file_local_article_repository.py`
> 前置：ADR-664 本地文件有界读取、ADR-676 外部输入校验
> （导入校验与落盘同口径——本轮补扫描口径）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审；texts PR #2
> 远端 52f9bb3、hub PR #2 远端 c525c27（修复 f2fb7b6 在
> 未推积压、verify 无签名为治理例外）；voyager SSH
> Connection closed，待推积压不变（typetype
> 75e2d28..c6083da + 本轮、hub c525c27..f2fb7b6）。

## 背景

探针实证两类「成功是假的 / 身份撞车」：

- **大小写扩展名隐形**：`Path.glob("*.txt")` 在 Linux 上
  区分大小写。字提示导入 `Scheme.TXT` 报成功（导入校验
  按 `suffix.lower()` 放行、落盘保留源名），列表为空、
  `load_scheme` 抛 FileNotFound；练单器 `Words.TXT`、
  本地文章 `Book.TXT`（含子目录）同样整目录扫描漏掉。
  Windows / macOS 的 glob 又不区分大小写，同一目录在
  不同平台可见集不同——从网盘 / Windows 拷来的文件在
  Linux 上凭空消失。
- **同主干双份身份撞车**：字体 / 字提示 / 练单器的身份
  键都是文件主干。`A.ttf` 在册时添加 `A.otf` 只查同名
  文件、放行双份同名条目；`remove_font("A")` 只删排序
  第一份，另一份以同名「复活」，删除报成功却删不掉。
  `Dup.txt` + `Dup.TXT` 同理是同一 trainer_id / 方案名
  的两个文件，列表与载入各认一份。

## 决策

- **扫描单点 `utils/file_scan.py`**：
  `paths_with_suffixes(dir, suffixes, recursive=False)`
  走 iterdir / rglob 后按 `suffix.lower()` 过滤，三平台
  同口径；只管扩展名，is_file / 符号链接口径仍归各
  仓储（字体跟随链接、文本仓储排除链接，不变）。
  `dedupe_by_stem` 按主干去重，规范小写扩展名优先、
  其次文件名序，胜出确定。
- **字体**：列表同主干只展示一份；添加时同主干已有
  任意扩展名即 `FileExistsError`（与同名拒绝同文案）；
  删除同主干全部文件一并 unlink，不留复活份。
- **字提示**：导入落盘名规范化为 `<stem>.txt`，同主干
  大小写变体清理（删不掉也不遮蔽，去重偏好 `.txt`）；
  手工拷入的 `.TXT` 方案列表 / 载入可见，同主干双份
  去重。
- **练单器**：`.TXT` 词库可见，同主干双份去重
  （trainer_id 唯一），自然序不变。
- **本地文章**：递归扫描大小写不敏感；文章 id 含相对
  路径摘要，`A.txt` 与 `A.TXT` 是两个 id，不去重。
- **播种**：四处 `ensure_user_*_seeded` 收敛到
  `_seed_dir` 单点——扫描大小写不敏感，目标已有同主干
  文件或本轮已播种同主干时跳过，永不覆盖、不制造
  同名双份（如内置 `Font.TTF` + `Font.otf` 只播一份）。

## 验证

- 新增 `tests/test_adr686_local_file_identity_closure.py`
  11 则：扫描大小写 / 缺目录、去重偏好、字提示导入
  `.TXT` 可见可载且落盘规范化、覆盖大小写变体、手工
  双份去重、字体同主干拒绝 / 列表一份 / 删除全清、
  练单器 `.TXT` 可见去重、本地文章 `.TXT`（含子目录）
  可见、播种大小写与主干感知、本地扫描点无
  `glob("*.txt")` 残留。
- 相关套件与全量见提交信息；ruff check/format 过。
  无界面变化（列表条目口径修正，走既有展示面）。

## 已知局限

- 主干大小写不同（`A.ttf` 与 `a.otf`）仍是两个身份：
  Linux 上本就是两个名字，QML 按名精确匹配；Windows /
  macOS 大小写不敏感文件系统上同名文件无法共存，
  跨扩展名同主干不同大小写仍可共存并展示两条——
  名字本身不同，不构成删除复活，未做 casefold 合并。
- 本地文章同题双份（`Book.txt` + `Book.TXT`）展示两条
  同题条目，id 不同、进度各记；合并会丢一份内容，
  保留现状由用户自行清理。
- 条目快照 / 源状态等内部 JSON 缓存的 `*.json` 扫描
  是程序自写小写名，不在用户文件口径内，未动。
