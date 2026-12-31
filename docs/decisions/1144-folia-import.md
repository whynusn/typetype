# ADR-1144: FoLiA .folia 导入

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> FoLiA 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音/标注族已认至 NAF 标注交换形 .naf
（ADR-1143），唯 FoLiA 标注交换形 .folia
全路不认：拖放/粘贴/命令行/转发、文本对
话框、文件夹成员都不收。.folia 是 FoLiA
（Format for Linguistic Annotation）的 XML
交换形（metadata 元数据、text/p/s/w 词形带
lemma/pos、entity 实体、dependency 依存经
wref 指词），形态与既有标注不同，不能靠既
有口径冒充；.folia 是区分该格式的独立后
缀。

## 决策

新增 FoLiA 展开（与 NAF 同口径）：严格解析
.folia 的标注层，抽成单个纯文本 .txt 进
typetype-import-folia 缓存，首行
「FoLiA 标注 文件名」，逐句渲染词形并逐条
渲染词项/实体/依存：

- 根须为 FoLiA（命名空间只认
  http://ilk.uvt.nl/folia 或无命名空间），
  子层只认 metadata/text 且 text 必在；
- text/p/s 层级固定且每层非空，xml:id 全文
  唯一，w 的 xml:id 必在；
- w 必有 t 且在首位，lemma/pos 至多各一且
  class 必在；标注（entity/dependency）只
  能跟在词之后；
- entity 的 class 必在，wref 目标须为已出现
  的词且不重复；dependency 恰含 hd/dep，
  头与从不重叠、三元组不重复；空文件/纯文
  本/未知层整份拒绝。

只渲染不做 NLP 分析；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点，XML 声明与 DOCTYPE 剥掉、ENTITY
拒绝；文件封顶 64MiB，行/字数封顶同
NAF。

承接面与 NAF 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.folia 在
*.naf 后）、文件夹成员都认；命令行至多
20 个、坏文件明说退出 2、kind="folia"
标签「FoLiA」，usage 同步；压缩包内成员
不递归。过滤器断言串同步更新既有测试文
件（计数见提交信息）。

## 验证

新增 8 则守卫（示例、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳过/去重、压缩包
内不递归、命令行接受/坏文件/上限、文本
对话框展开与过滤器、大写后缀）。目标测
试、ruff check/format、ADR 索引/分层/动
态执行门禁与全量测试结果见提交信息。无
界面变化（过滤器后缀除外），无截图。
