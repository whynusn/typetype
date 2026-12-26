# ADR-901: 办公文档变体抽正文导入（宏/模板/放映/绘图/扁平 ODF）

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 办公展开
> 单点扩后缀 + cli_args/bridge 承接面。无新
> 界面文字（R2）：覆盖层角标/预览队列/对话
> 框全部复用既有口径，文本对话框过滤器加
> 变体后缀。

## 盘点结论

办公家族只认 .docx/.odt/.pptx/.xlsx/.odp/
.ods 六个正体（ADR-871/875），同容器的变
体全路不认——本轮探针实证合法 .docm/.odg/
.fodt 顶层分类均回 []。老师/同事发的宏文
档 .docm、模板 .dotx、放映 .ppsx、LibreOffice
绘图 .odg 与另存的扁平 .fodt 装的都是现成
正文，与正体只差后缀与 [Content_Types] 声
明（扁平 ODF 是单文件 XML），只能先转 txt
是无谓摩擦。stdlib zipfile/ElementTree 零
依赖即可抽，不新增依赖。

## 决策

- **同展开单点扩后缀**：OFFICE_SUFFIXES
  在六正体外加 OOXML 宏/模板/放映
  （.docm/.dotx/.dotm、.pptm/.potx/.potm/
  .ppsx/.ppsm、.xlsm/.xltx/.xltm）、ODF 模
  板与绘图（.ott/.otp/.ots、.odg/.otg）与
  扁平 ODF（.fodt/.fodp/.fods/.fodg），正
  文抽成单个纯文本 .txt 落缓存
  typetype-import-office（同封顶/7 天自
  清），kind 恒为 text 进同一分组封顶
  （20）与预览队列，下游零改动。
- **变体与正体同成员结构**：文字处理读
  word/document.xml、ODF zip 读
  content.xml、演示走 presentation.xml 播
  放序、表格走 workbook.xml 表序、.ots/
  .fods 走 ODS 行列口径、绘图文字框按段落
  抽（备注子树跳过同 .odp）。修订删除/域
  代码/隐藏文字/注音注释/批注/隐藏页表等
  跳过口径全部沿用 ADR-871/875。
- **宏从不读、不执行**：vbaProject.bin 等
  宏部件不在正文成员路径上，展开只读正文
  XML；扁平 ODF 的 office:scripts 子树由
  跳过表整段跳过。导入宏文档不引入任何代
  码执行面。
- **扁平 ODF 对账**：单文件 XML 根只认
  office:document，body 子元素类型与后缀
  对账（.fodt=text、.fods=spreadsheet、
  .fodp=presentation、.fodg=drawing），改
  扩展名的 XML 与互改的四种扁平文档回 []
  不冒充；只抽 body，meta/settings/
  scripts/styles/automatic-styles 跳过。
  带 ENTITY 声明的拒绝防实体膨胀；编码声
  明 expat 不认识（如 gbk）时回落网页解码
  单点按声明解（同 FB2/XLIFF 口径）。文件
  封顶 64MiB、抽出行封顶同办公口径。
- **全路同口径**：顶层拖放/剪贴板粘贴/命
  令行/单实例转发、文本对话框过滤器、文
  件夹内成员都认；命令行至多 20 个、坏文
  件/无正文明说退出 2、usage 同步；压缩
  包内成员不递归（同其余展开类口径）。

## 不认的边界

- 二进制 .xlsb（工作表是 .bin 部件）与旧
  .doc/.ppt/.xls/.wps 不认：无 stdlib 解
  码，等有真实需求再评估。
- .odf 公式/.odc 图表/.odi 图像等 ODF 边
  缘类型不认：正文文字稀少，非跟打材料。
- .vsdx 绘图、.pub 出版物不认：另一套成
  员结构，留待后续盘点。

## 验证

- 新增 tests/test_adr901_office_variants_import.py
  14 则：Word 宏/模板变体与宏部件不进、
  演示宏/模板/放映五变体、表格宏/模板三
  变体、ODF 模板与绘图、扁平四型与
  meta/settings/scripts/styles 跳过、扁
  平错配/假根/ENTITY/坏文件、GBK 编码声
  明回落、大写后缀、文件夹位置与坏文件跳
  过、包内不递归、命令行接受/坏文件/封
  顶、对话框过滤器与展开、转发入口。
- ruff check/format、ADR 索引、分层与动
  态执行门禁、全量测试与基线比对结果见
  提交信息。
