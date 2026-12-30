# ADR-1111: JJTree .jjt 导入

> 日期：2026-12-30 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> JJTree 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

解析器生成器族已认 ANTLR .g4
（ADR-1079）、JavaCC .jj
（ADR-1093）、CUP .cup
（ADR-1094）、JFlex .flex/.jflex
（ADR-1095）、Bison .y/.ypp
（ADR-1096）、Flex .l/.lex
（ADR-1097）、Menhir .mly
（ADR-1101）、ocamllex .mll
（ADR-1102）、Rascal .rsc
（ADR-1109）、Alex .x
（ADR-1110）等，唯 JavaCC 的
树构建预处理器 JJTree 的文法
.jjt 全路不认：拖放/粘贴/命
令行/转发、文本对话框、文件
夹成员都不收，树文法文件只
能当未知文件丢弃。JJTree 与
JavaCC 同源但多了节点标注，
不能靠 .jj 口径冒充。

## 决策

新增 JJTree 展开（与 Alex
同口径）：严格解析 .jjt 文
法，抽成单个纯文本 .txt 进
typetype-import-jjtree 缓
存，首行「JJTree 文法 文件
名」，逐件带类别标签渲染：

- 可选 options { 名 = 值; }：
  JavaCC 选项加 MULTI /
  NODE_DEFAULT_VOID /
  NODE_FACTORY / NODE_PACKAGE /
  NODE_PREFIX / NODE_SCOPE_HOOK /
  NODE_USES_PARSER / TRACK_TOKENS /
  VISITOR / VISITOR_DATA_TYPE /
  VISITOR_EXCEPTION /
  VISITOR_RETURN_TYPE 等
  JJTree 选项，名不分大小
  写、不许重复，值按选项分
  bool/int/字符串；
- PARSER_BEGIN(名) 与
  PARSER_END(名) 之间是 Java
  编译单元，须含同名 class，
  只扫描不执行；
- 词法产生式（可选 <状态列
  表|*> + TOKEN /
  SPECIAL_TOKEN / SKIP / MORE
  + 可选 [IGNORE_CASE]，规
  格为正则 + 可选 Java 动作
  + 可选 : 状态转移）、BNF
  产生式（[修饰] 返回类型
  名(参数) [throws …] [节点
  标注] : 声明块 { 展开 }，
  至少一条）、JAVACODE 产生
  式与至多一份
  TOKEN_MGR_DECLS；
- 节点标注（JJTree 独有）：
  产生式头或展开单元后
  #void / #节点名 / #(Java
  条件) / #节点名(Java 条
  件)，条件只占位不渲染；
- 展开含 LOOKAHEAD、Java 动
  作块、[...] 可选组、分组
  后缀 +/*/?、[类型] 变量 =
  单元赋值、非终结调用与词
  法引用；正则含字符串、
  <EOF>、<标签> 引用、
  <[#]标签: 复杂正则>、字符
  列表 ~[...] 与分组。

选项/非终结/词法标签不许重
复，名称不许用 JavaCC 保留
字或 Java 关键字，空字符
串、坏转义、字符范围倒置、
未知形态与未闭合整份拒绝。
顶层四路+对话框过滤器
（*.jjt 在 *.x 后）+文件夹
全认，命令行至多 20 个、坏
文件明说退出 2、kind="jjtree"
标签「JJTree」，包内不递归。

## 后果

- 正面：JJTree 树文法可直接
  当打字文本导入，与其他解
  析器生成器规格同一队列、
  同一缓存口径；节点标注保
  留，树结构信息不丢。
- 代价：过滤器断言串同步更
  新既有测试文件；解析为严
  格子集，非文法形态整份拒
  绝而非部分抽取。
- 无界面变化（过滤器后缀除
  外），无截图。
