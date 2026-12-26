# ADR-1018: RIF 规则 .rif 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> RIF 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

规则族已认 SPARQL（ADR-990）、
Notation3（ADR-1017），唯 W3C
RIF .rif 全路不认——规则交换
文件只能在文本编辑器里逐层看
XML。格式事实：.rif 是 RIF
（Rule Interchange Format）
XML 形：Document 根，
Prefix/Import 声明，payload
里 Group 的 sentence 是规则本
体，Forall/Exists 量词、
Implies 蕴含、Atom 原子、
Frame 框架、Equal/Member/
Subclass、And/Or/Neg、
External 外部调用。有界 XML
扫描，零新依赖，不跟随
Import、不联网拉取、不运行规
则引擎、不求值公式。

## 决策

- **认的形**：.rif 后缀（大小写两形，
  判定一律 name.lower().endswith）。
  根/命名空间不对、没有 sentence
  （只有前缀/导入）、公式形不对
  （Atom 缺 op、Const 为空、
  Implies 缺 then、量词无 declare、
  空 And、Frame 槽不成对）、未知
  RIF 元素、XML 损坏整份拒绝，不
  按后缀猜。
- **正文口径**：导入逐行，前缀声明
  不进正文；每条 sentence 渲染成
  一行可读规则——量词出「对所有/
  存在 ?X：…」，蕴含出「若 … 则
  …」，Atom 出谓词(参数)，Frame
  出对象槽值串，Member/Subclass/
  Equal 出关系行，And/Or/Neg/
  External 出「且/或/非/外部」，
  meta 标注随行，List 以、连。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  rif 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有规则格式口
  径）。行/字数封顶同 Notation3
  （100000 行 / 16000000 字），文件
  封顶 64MiB，编码走
  _parse_outline_xml 本地文本单点
  （GBK 编码声明回落）。

## 验证

新增守卫（量词/蕴含/框架、成员/
子类/等值/逻辑、标注/外部/或、
GBK 编码、坏形拒绝、文件夹位
置与去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤器与展
开、桥接导入地址与大写后缀）。目标
与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见
提交信息。本阶段无可见界面变化（过滤
器后缀除外），无截图。
