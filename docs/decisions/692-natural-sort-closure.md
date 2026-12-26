# ADR-692: 自然序收口——名称列表排序归折叠自然序单点

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/utils/text_normalize.py`（自然序单点）、
> `src/backend/utils/file_scan.py`（去重尾序）、
> `src/backend/integration/file_local_article_repository.py`、
> `src/backend/integration/file_trainer_repository.py`（删自有
> `_natural_key`）、`src/qml/helpers/NaturalSort.js`（新建 QML
> 同口径单点）、`src/qml/hub/HubRegistryDiscoveryDialog.qml`
> 前置：ADR-686 本地文件身份、ADR-691 搜索折叠。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审（Copilot 评审
> 2026-12-08 一条）；voyager SSH 连接关闭，待推积压不变
> （typetype 75e2d28..a9c852a + 本轮、hub c525c27..f2fb7b6）。

## 背景

名称列表的排序口径此前只有练单器一处自然序（且只做
`lower`），其余用户可见列表全是码点序。探针按旧口径实测：

1. **本地文章**（`_article_paths` 相对路径码点序）：
   `第10章` 排在 `第2章` 前——分章长文最常见的命名恰好
   被排反；`B1` 排 `a2` 前（大写码点小）；全角
   `第２章`/`第１０章` 整体沉到半角之后。
2. **字体/字提示**（`dedupe_by_stem` 尾序文件名码点序）：
   `Font10` 在 `font2` 前，同上三类问题。
3. **注册表发现页**（`_compareHubs` 名称码点序 + 标签
   `out.sort()`）：`hub10` 在 `hub2` 前、大写名沉底。
4. **练单器自有 `_natural_key`**：只 `lower` 不折叠，
   全角数字靠 `\d` 的 Unicode 语义勉强算数值、全角字母
   与半角不同值；数字串走 `int()`，远程名称若带数千位
   数字会撞 Python int 转换上限（文件名有长度上限、
   远程名称没有）。

开源文库条目顺序是源方策展顺序（模型保序），不在本轮
范围——排序收口只动「按名称排」的列表，不动策展序。

## 决定

1. **自然序单点（双实现同口径）**：Python
   `utils.text_normalize.natural_sort_key` 与 QML
   `helpers/NaturalSort.js` 的 `compareNatural` 均为：
   先走搜索折叠（NFKC + casefold，ADR-691 同口径，全角
   数字/字母、① 等兼容形与半角同值），再把 ASCII 数字串
   按数值比。数值比较用（去前导零后的长度, 数字串）而非
   `int()`/`Number`：任意长数字串不撞上限、不丢精度，
   双实现逐字一致。折叠后相等（`01`/`1`、`A`/`a`、全角/
   半角）以原文码点序收尾（JS 逐码点比，不用 UTF-16
   码元序，星平面字与 BMP 私用区字序不反转），保证全序
   确定、与输入顺序无关。收口测试以样本表（位宽/前导零/
   大小写/全角/兼容数字/ß/星平面/40 位数字）锁死双实现
   排序结果一致。
2. **四处接线**：本地文章同层按相对路径自然序（层级
   优先不变）；`dedupe_by_stem` 尾序改自然序（字体/字
   提示列表即此序，胜出规则本身仍是文件名码点序，身份
   确定性不随展示序漂移）；练单器删自有 `_natural_key`
   改走单点；发现页名称比较与标签排序走
   `NaturalSort.compareNatural`（背书优先的并列规则不变）。

## 已知局限

- 中文数字（一/二/十）不算数值：「第十章」与「第二章」
  仍按码点序。需中文数字解析词典，属新功能而非口径
  收口；阿拉伯数字分章（主流命名）已覆盖。
- 非 ASCII 十进制数字（阿拉伯-印度数字 ٢ 等）折叠后
  不是 ASCII 数字，按文本比——练单器旧 `\d` 口径曾把
  它们算数值，这是为双实现一致付的代价，中文用户面
  无此命名习惯。
- 小数/负号不作数值语义：`1.10` 与 `1.2` 按两段整数比
  （1=1、10>2），与文件管理器自然序同口径。
- JS `normalize` 与 Python `unicodedata` 的 Unicode
  版本差同 ADR-691，只影响极生僻兼容字。

## 影响

- 分章文章/词库/字体/方案/发现页名称按人读顺序排；
  无数字的纯中文名顺序不变（折叠对中文恒等，码点序
  保持）。
- 7 则收口测试（`tests/test_adr692_natural_sort_closure.py`，
  QJSEngine 实跑 JS 单点 + 双实现样本一致 + 四面接线
  实测）。
- 无界面变化（布局与文案不变，仅列表顺序），不附截图。
