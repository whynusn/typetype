# ADR-1015: MathML 数学公式 .mml 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> MathML 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

W3C 侧已认 SCXML 状态图（ADR-1009）、
VoiceXML 语音应用（ADR-1010）、SRGS
语法（ADR-1011）、SSML 语音合成
（ADR-1012）、EMMA 多模态标注
（ADR-1013）与 SMIL 多媒体演示
（ADR-1014），唯 MathML 数学公式
.mml 全路不认——公式只能在文本编
辑器里逐行看标签。格式事实：.mml
是 W3C MathML（Mathematical Markup
Language）数学公式（math 根，
mi/mn/mo/mtext/ms 记号，mrow/
mfenced 分组，mfrac/msqrt/mroot
分式根式，msub/msup/msubsup/
munder/mover/munderover/
mmultiscripts 上下标，mtable/
mtr/mtd 表格，semantics/
annotation 标注）。有界 XML 扫描，
零新依赖，不跟随外部 href、不联网
拉取、不运行 MathML 渲染引擎。

## 决策

- **认的形**：.mml 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对（只认无命名空间与
  MathML 官方命名空间）、display 不
  对（只认 block/inline）、分式/根式/
  上下标子式数不对、记号为空、表格行/
  单元格形不对、未知 MathML 元素、语
  法损坏整份拒绝，不按后缀猜。
- **正文口径**：alttext 与 display 作
  首行；顶层子式逐行线性化——分式
  (分子)/(分母)、根式 √(...) 与
  root[指数](...)、上下标 ^/_、围栏
  按 open/close/separators、表格逐
  行（单元格以 | 分隔）、semantics
  标注逐行带 encoding。外部 href 只
  出文件名不跟随。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  mathml 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有 W3C 格式口
  径）。行/字数封顶同 SMIL（100000
  行 / 16000000 字），文件封顶 64MiB，
  XML 走 _parse_outline_xml 有界单点
  （ENTITY 声明拒绝、GBK 编码声明回
  落）。
- **没有公式内容不认**：只有根声明、空
  分组或空表格、没有记号文字的文档整份
  拒绝，调用方按空包承接。

## 验证

新增守卫（分式/根式/上标/alttext、表
格/标注/围栏/无命名空间、上下标/根
式/求和/文本、GBK 编码、坏形拒绝、
文件夹位置与去重、包内不递归、命令
行接受/坏文件/封顶、对话框过滤器与
展开、桥接导入地址与大写后缀）。目标
与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见
提交信息。本阶段无可见界面变化（过滤
器后缀除外），无截图。
