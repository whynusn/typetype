# ADR-1016: InkML 数字墨迹 .inkml 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> InkML 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

W3C 侧已认 SCXML 状态图（ADR-1009）、
VoiceXML 语音应用（ADR-1010）、SRGS
语法（ADR-1011）、SSML 语音合成
（ADR-1012）、EMMA 多模态标注
（ADR-1013）、SMIL 多媒体演示
（ADR-1014）与 MathML 数学公式
（ADR-1015），唯 InkML 数字墨迹
.inkml 全路不认——手写标注只能在
文本编辑器里逐行看标签。格式事实：
.inkml 是 W3C InkML（Ink Markup
Language）数字墨迹（ink 根，
definitions/context 定义通道与墨
源，brush 画笔，trace 笔迹点串，
traceGroup 笔迹组，annotation/
annotationXML 标注——手写识别文
字多在此）。有界 XML 扫描，零新依
赖，不跟随外部引用、不联网拉取、
不运行墨迹渲染/识别引擎。

## 决策

- **认的形**：.inkml 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对（只认无命名空间与
  InkML 官方命名空间）、trace type 不
  对（只认 penDown/penUp/
  indeterminate）、duration 为负或非
  数、通道缺 name 或 type 不对（只认
  decimal/integer/boolean）、笔迹点不
  是数或点内通道数不齐、标注为空、笔
  迹组为空、未知 InkML 元素、语法损
  坏整份拒绝，不按后缀猜。
- **正文口径**：标注逐行带 type（识别文
  字是跟打正文主体）；通道/墨源/画笔
  逐行；笔迹组逐行，笔迹逐行出
  id/type/时长/点数与起止点，不倾倒
  全部坐标（坐标串对跟打无意义且可达
  数万点）。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  inkml 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有 W3C 格式口
  径）。行/字数封顶同 MathML（100000
  行 / 16000000 字），文件封顶 64MiB，
  XML 走 _parse_outline_xml 有界单点
  （ENTITY 声明拒绝、GBK 编码声明回
  落）。
- **没有笔迹不认**：只有标注或定义、没有
  trace 笔迹的文档整份拒绝，调用方按空
  包承接。

## 验证

新增守卫（标注/通道/笔迹组、画笔/
annotationXML/无命名空间、嵌套组/
布尔通道、GBK 编码、坏形拒绝、文件
夹位置与去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤器与展
开、桥接导入地址与大写后缀）。目标
与相关回归、ruff check/format、ADR
索引/分层/动态执行与全量分片结果见
提交信息。本阶段无可见界面变化（过滤
器后缀除外），无截图。
