"""生产代码动态执行面静态门禁（ADR-499，口径扩展 ADR-500、ADR-501、ADR-502、ADR-508、ADR-510、ADR-512、ADR-513、ADR-515、ADR-518）。

对 ``src/backend`` + 仓根 ``main.py`` 做 AST 静态扫描，断言生产代码里
不存在未登记的动态代码执行调用——``eval`` / ``exec`` / ``compile``
三形态（裸名、``builtins`` 属性形、别名还原、``getattr(builtins,
\"eval\" | \"exec\" | \"compile\")`` 即时调用形、``__builtins__``
下标 / 属性形、属性 / 下标绑定还原、``getattr`` 经属性取得、
双重嵌套 ``getattr`` 即时调用形、字符串常量传播后的非常量键、
字符串常量名字链传播）。
只判定“执行调用”，不判定“取得引用”：``x = eval``
（不调用）、``ev = builtins.exec``（只绑定）不管，调用时才报。

用法：
  python3 scripts/check_dynamic_exec.py [--root DIR]

退出码：0 = 无违规；1 = 有违规（逐条打印 ``文件:行: 动态执行调用``）。
``tests/test_adr499_dynamic_exec_gate.py``、
``tests/test_adr500_dynamic_exec_attr_subscript.py``、
``tests/test_adr501_dynamic_exec_remaining.py``、
``tests/test_adr502_cross_base_alias.py`` 与
``tests/test_adr508_dynamic_exec_const_name_chain.py`` 以合成小树单测
本规则，并对真实 ``src/backend`` 树跑一次全量断言。

判定口径（与分层门禁 ADR-491/498 的三分法同源，但只管执行面、不管
导入面；``__import__`` / ``import_module`` 仍归
``scripts/check_layering.py``，本门禁不重复判定）：
- 裸名调用：``eval(...)`` / ``exec(...)`` / ``compile(...)``（任何
  mode——``compile`` 无 mode 参数时默认就是 ``"exec"``，故不分 mode，
  裸 ``compile`` 调用一律计入）。
- 属性形：``builtins.eval(...)`` / ``builtins.exec(...)`` /
  ``builtins.compile(...)``，以及 ``import builtins as b`` 后的
  ``b.eval(...)``；``__builtins__.eval(...)`` 同款。
- 别名还原：``ev = eval`` / ``from builtins import eval as ev`` /
  ``ev = builtins.exec`` / ``ev = getattr(builtins, \"exec\")`` 后
  ``ev(...)`` 与原名同一规则判定；``getattr`` 本身被别名时
  （``from builtins import getattr as g`` / ``g = getattr`` /
  ``g = builtins.getattr``）同样还原。
- 即时调用形：``getattr(builtins, \"eval\")(...)`` /
  ``builtins.getattr(builtins, \"exec\")(...)``——成员名须是字符串
  字面量且属于三形态；成员名非常量（``getattr(builtins, name)``）
  静态不可见，不报（已知局限，见下）。
- 下标形：``__builtins__[\"eval\"](...)``（键须是字符串字面量且属于
  三形态；键非常量不报）。
- 属性 / 下标绑定还原（ADR-500，ADR-498 同款；嵌套属性基 ADR-513）：
  ``self.ev = eval`` 后 ``self.ev(...)``、``d[\"ev\"] = eval`` 后 ``d[\"ev\"](...)`` 与
  名字别名同一规则判定；嵌套属性基同样还原——
  ``self.obj.ev = eval`` 后 ``self.obj.ev(...)``、
  ``mod.holder.ev = eval`` 后 ``mod.holder.ev(...)``（经其他模块属性
  取得）、``self.obj[\"ev\"] = eval`` 后 ``self.obj[\"ev\"](...)`` 与
  单层同规则判定（绑定键是（规范基路径，属性名 / 常量键），基路径
  是根名经基别名还原后的点分链）；链式 ``ev2 = self.ev`` /
  ``ev2 = d[\"ev\"]`` 经名字绑定还原；``getattr(self, \"ev\")(...)``
  （成员名是属性绑定名）与 ``self.g(builtins, \"eval\")(...)``
  （``self.g = getattr``，getattr 经属性取得）同样还原；未绑定的
  下标字面量形 ``d[\"eval\"](...)`` 按站点收口（报违规，须登记）。
  未绑定的属性形 ``obj.eval(...)`` 不管——属性名是方法名
  （``dialog.exec()`` 同款），只有绑定过的属性名才按执行面判定，
  与分层门禁 ADR-498 的未解析属性形处理不同。
- 模块别名经属性 / 下标持有（ADR-518）：``self.b = builtins`` 后
  ``self.b.eval(...)``、``d["b"] = builtins`` 后 ``d["b"].eval(...)``
  与单名 ``b = builtins`` 后 ``b.eval(...)`` 同规则判定（种类
  "builtins.eval" 等）；嵌套属性基（``self.obj.b`` / ``mod.holder.b``）
  与根别名处绑定并调用（``h = self.obj`` 后 ``h.b = builtins`` 再
  ``h.b.eval(...)``）同款；链式 ``ev = self.b.eval`` /
  ``ev = d["b"].eval`` 后 ``ev(...)`` 经名字绑定还原（种类 "eval"）；
  ``getattr(self.b, "eval")(...)`` → "getattr-builtins:eval"；
  ``self.b.getattr(builtins, "eval")(...)``（getattr 经属性持有的
  模块别名取得）同款。绑定侧自 ADR-500 起即把模块别名记进属性 /
  下标绑定表（值是 "builtins"，与危险种类 / "getattr" 同表；解包 /
  ``for`` / ``with`` / 海象目标经同一条 ``_bind_target`` funnel，
  同款登记），本轮只补读取侧：新增 ``_resolve_module``（名字 /
  属性 / 下标表达式是否解析为 builtins 模块），``_resolve_value`` /
  ``_is_getattr_expr`` / ``_resolve_getattr_call`` / ``_call_kind``
  的属性 / 下标分支同款经它判定。下标调用形 ``self.b["eval"] (...)``
  仍按站点收口（种类 "subscript:eval" 不变）；名字绑定形
  ``ev = self.b["eval"]`` 经下标右值还原（种类 "eval"）。
- 模块别名经 getattr / 下标间接取得（ADR-518，ADR-517 同款设计搬到
  执行面）：``getattr`` 调用返回模块时（``getattr(self, "b")``，
  ``self.b = builtins``；嵌套属性基 ``getattr(self.obj, "b")`` 与根别名
  ``getattr(h, "b")``（``h = self``）同款；成员名可经常量，``getattr(self, k)``，
  ``k = "b"``，同款），``_resolve_getattr_module`` 按属性绑定表一元组
  命中还原为模块，``_resolve_module`` 的 Call 分支与
  ``_resolve_value`` 的 Call 分支（名字链 ``g = getattr(self, "b")``
  后 ``g`` 即 builtins 别名）承接——``getattr(self, "b").eval(...)`` /
  ``getattr(getattr(self, "b"), "eval")(...)`` /
  ``getattr(self, "b")["eval"] (...)`` /
  ``ev = getattr(self, "b").eval`` 后 ``ev(...)`` /
  双重嵌套 ``getattr(getattr(self, "b"), "getattr")(builtins,
  "eval") (...)`` 均按危险调用判定（种类 "builtins.eval" /
  "getattr-builtins:eval"）；下标调用形的基本身放宽为下标形
  （``d["b"]["eval"] (...)`` / ``ev = d["b"]["eval"]``，基经
  ``_resolve_module`` 还原，种类 "subscript:eval" / "eval"）与调用形
  （``getattr(self, "b")["eval"]``）；下标形 getattr
  （``self.b["getattr"]`` / ``d["b"]["getattr"]`` /
  ``builtins["getattr"]`` / ``b["getattr"]``，``b`` 为 builtins 别名）
  里基解析为 builtins 模块时认，与属性形 ``self.b.getattr`` 同款。
  ``getattr(d, "b")`` 不在口径内——getattr 读的是属性、不是 dict 项，
  ``d["b"] = builtins`` 后运行时取不到该模块；下标在属性路径中间
  （``d["k"].b.eval``）仍不在口径内。绑定侧一字不动。
- 参数遮蔽（ADR-500）：Lambda / 函数定义的参数名在各自作用域内
  遮蔽同名 builtin（``lambda eval: eval(...)`` / ``def f(eval):
  return eval(...)`` 调的是参数，不报）；遮蔽只作用于裸名调用，
  属性 / 下标绑定仍按全文件收集判定（ADR-495 同款近似口径——方法内
  ``self.ev(...)`` 的基名 ``self`` 本身就是参数，参数遮蔽若作用于
  属性基会使该形态整体失效，故不作用）。
- 推导式目标遮蔽（ADR-501）：推导式（列表 / 集合 / 字典 / 生成器）
  的目标名在推导式作用域内遮蔽同名 builtin（``[eval(x) for eval in
  funcs]`` 里的 ``eval`` 是循环变量，不报）；遮蔽同样只作用于裸名
  调用。推导式的可迭代对象部分在外层作用域求值（``[x for x in
  eval("...")]`` 里的 ``eval`` 仍是 builtin，照报）；后一个生成器
  的可迭代对象与条件可见前一个生成器的目标名（``[f(b) for a in xs
  for b in a]`` 同款顺序）。推导式目标不进绑定收集——目标名只在
  推导式内有效，不清文件级的 ``exec_names``（推导式之后同文件的
  ``eval(...)`` 仍是 builtin调用，照报）。
- 双重嵌套 getattr 即时调用形（ADR-501）：``getattr(self, "g")
  (builtins, "eval") (...)``（``self.g = getattr``）与
  ``getattr(builtins, "getattr")(builtins, "exec") (...)``——外层
  调用的 func 本身是一次返回 getattr 的 getattr 调用，两层还原后
  与单层即时调用形同一规则判定（种类仍是 "getattr-builtins:<种类>"）；
  只取到 getattr 本身的调用（``getattr(self, "g")(builtins,
  "getattr")``）不是执行调用，不管。链式 ``ev = getattr(self, "g")
  (builtins, "eval")`` 后 ``ev(...)`` 经右值还原同样报。
- 字符串常量传播（ADR-501）：简单赋值 ``k = "eval"`` 把名字记为
  字符串常量，下标键 / getattr 成员名是该名字时按其常量值判定
  （``d[k] (...)`` / ``getattr(builtins, k) (...)`` / ``d[k] = eval``
  后 ``d["ev"] (...)``）；重绑为非常量或别的字符串时清除（``k =
  "open"`` / ``k = other`` 之后 ``d[k] (...)`` 不报）。常量表与
  绑定表同款全文件单趟、后绑覆盖先绑（ADR-495 同款近似口径——
  函数内局部常量在文件别处同名使用时同样按常量解析）。
- 字符串常量名字链传播（ADR-508，ADR-507 同款抄录搬到执行面）：
  右值是已记录的字符串常量名时按快照语义抄录当前值（``j = k``，
  ``k = "eval"``：``j`` 同样记为常量；多级链逐级抄录；源名后续重绑
  / ``del`` 不影响已抄录的值；先用后定不传播——全文件单趟近似）；
  抄录后的名字与字面量同款参与下标键 / getattr 成员名判定；自赋值
  ``k = k`` 保留常量记录（旧口径下自赋值会把记录清掉）。
- 字符串常量拼接 / 格式化折叠传播（ADR-510，ADR-509 同款折叠搬到
  执行面；扩展形态 ADR-512，ADR-511 同款折叠搬到执行面）：右值是静态可折叠字符串表达式时记折叠值（``+`` 拼接两边
  都可折叠、``%`` 格式化模板与全部实参都可折叠（元组 / 单实参 / 字典映射同款）、
  ``.format()`` 位置 / 关键字实参都可折叠且转换 ``!s`` / ``!r`` / ``!a`` 与格式规约同款按 Python 语义求值、
  f-string 全部段可折叠且转换与格式规约同款（嵌套规约递归折叠）、字符串重复
  ``"ab" * 2`` / ``2 * "ab"`` 一边折叠为字符串、一边是整数字面量时）；内联在下标键 /
  getattr 成员名处的同款表达式同样按折叠值判定；折叠只取折叠时刻
  源名的当前值（快照语义同款：源名后续重绑 / ``del`` 不影响已折叠
  的值，先用后定不传播）；单次折叠结果超过 4096 字符即不可折叠；折叠失败即不可见（超限重复 /
  ``%`` 字典缺键 / 非字符串键 / ``**`` 解包 / 关键字实参非常量 / 非法规约 /
  重复次数非整数字面量 / 非常量实参 / 拼接非字符串 / ``%`` 实参数量不匹配），按不可见收口，不抛
  异常、不静默漏过（执行面无站点概念，不可见即不报，靠 code review
  补位）。
- 跨基名别名还原（ADR-502）：简单赋值 ``h = self`` 把 ``h`` 记为
  ``self`` 的基别名，属性 / 下标绑定与调用一律按规范基名判定
  （``h = self`` 后 ``h.ev(...)`` / ``h.ev = eval`` / ``d2 = d`` 后
  ``d2["ev"] (...)`` / ``getattr(h, "ev") (...)`` / ``h.g(builtins,
  "eval") (...)`` 与 ``self`` / ``d`` 本体同一规则判定）；别名链
  传递还原（``h2 = h`` + ``h = self`` 后 ``h2.ev(...)`` 同报）；
  ``b = __builtins__`` 后 ``b["eval"]`` 按 ``__builtins__`` 下标形
  还原（链式 ``ev = b["eval"]`` 后 ``ev(...)`` 同报）；基名本身被
  重绑时清掉该基的全部绑定，重绑前已有含义（别名 / 执行绑定 /
  名下属性 / 下标绑定）时清掉指向该名的别名（``h = other`` /
  ``self = other`` 之后 ``h.ev(...)`` 不报）；名下无含义时指向它
  的别名是先登记的正向引用、保留（``h2 = h`` 先于 ``h = self``，
  ``h2.ev(...)`` 仍还原到 ``self``）。绑定与调用双向走规范基：
  经别名绑定的属性 / 下标落在规范基名下（``h.ev = eval`` 后
  ``self.ev(...)`` 同报），别名被重绑后规范基下的绑定仍在
  （``h.ev = eval`` 后 ``h = other``，``self.ev(...)`` 照报）。
- 绑定收集按源码顺序进行：后绑覆盖先绑，重绑为非执行值时清除绑定
  （``ev = print`` 之后 ``ev(...)`` 不再是动态执行；``def eval(): ...``
  定义同名函数后同文件内的 ``eval(...)`` 调用的是本地函数，不报）。
  ``for`` / ``with`` / 海象目标：可迭代对象 / 上下文表达式是元组 /
  列表字面量时逐项对齐绑定，否则清空目标内名字（ADR-497 同款；
  ``for`` 目标按 ADR-498 同款 ``_bind_for_target``：元组目标取首个
  元素逐项绑定）。基名本身被重绑时清掉该基的全部属性 / 下标绑定；
  属性 / 下标被重绑为非执行值时只清该键；下标键非常量时清掉该基的
  全部下标绑定（ADR-498 同款）。
- 与三形态无关的调用不管：``dialog.exec()``（Qt 对话框方法）、
  ``re.compile(...)`` / ``obj.compile(...)``（属性基名不是 builtins）、
  ``getattr(obj, \"eval\")``（基名不是 builtins）、
  ``getattr(builtins, \"open\")``（成员名不是三形态）。

登记制（与 ADR-494 的站点白名单同款）：三形态调用点必须逐个登记在
``DYNAMIC_EXEC_ALLOWLIST``（键：仓库根相对路径 + 包围函数限定名 +
调用种类），未登记即违规。今天全仓只有沙箱 runner 的两处调用
（``integration/ott_script_runner.py`` 的 ``run_script`` 内
``compile`` + ``exec``）：那是用户脚本的执行入口，脚本源码先经
``ott_sdk/script_safety.py`` 的 AST 检查（``ott_script_client.py``
调用 ``validate_script_source``），再进独立子进程、受限 globals
执行——不是生产代码的任意动态执行。调用种类按形态编码：裸名 / 别名
还原后是 "eval" | "exec" | "compile"；builtins 属性形是
"builtins.eval" 等；属性绑定形是 "attr:eval" 等；下标绑定 / 未绑定
下标字面量形是 "subscript:eval" 等；getattr 即时调用形是
"getattr-builtins:eval"（经 builtins 解析）或 "getattr-attr:eval"
（经属性绑定解析）；``__builtins__`` 下标形是
"__builtins__['eval']" 等（repr 形式）。

不在口径内（已知局限，见 ADR-518）：
- ``getattr(<基>, <非常量>)``（成员名不可见——既不是字符串字面量
  也不是已记录的字符串常量）、
  ``getattr`` 外层调用的目标不是名字（``getattr(f(), "g")(builtins,
  "eval") (...)`` 的三重嵌套目标形）。跨基名只还原单名别名链：
  别名经属性 / 下标取得后跨基调用（``self.obj.ev = eval`` 后
  ``h = self.obj`` 再 ``h.ev(...)``，ADR-502 同款）不在口径内；
  下标在属性路径中间（``d["k"].ev``）不在口径内；模块别名经
  ``getattr`` 取得后调用（``getattr(d, "b").eval(...)``，getattr 读
  属性、不是 dict 项）不在口径内；下标调用形的基本身是下标形
  （``d["b"]["eval"] (...)``）与下标形 getattr
  （``self.b["getattr"] (...)``）已由 ADR-518 收口，不再列入本段；
  基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，
  与 ADR-498 的属性 / 下标绑定同款）。分层门禁
  （``scripts/check_layering.py``）的嵌套属性基已由 ADR-514 收口
  （ADR-513 同款设计搬到分层门禁）；分层门禁的跨基名
  已由 ADR-503 收口（ADR-502 同款基别名还原搬到分层门禁）。
- 名字链只认单名右值：属性 / 下标右值（``j = d["k"]`` /
  ``j = obj.k``）不传播；折叠只认扩展后的形态：超限重复（结果超 4096 字符）、
  ``%`` 字典缺键 / 非字符串键 / ``**`` 解包、``.format()`` 关键字实参非常量 /
  ``**`` 解包 / 非法规约、f-string 非法规约、重复次数非整数字面量（名字 /
  调用结果 / ``bool``）不在口径内；
  折叠失败即不可见，不抛异常。先用后定不传播（全文件单趟近似，
  见 ADR-501）。
- ``tests/`` 与 ``tools/`` 不在门禁内（ADR-491 同款口径）；QML 侧
  的 ``eval`` 不在门禁内，仍靠 ``ui_probe`` 静态规则。
- 剩余分支收口（ADR-526，口径不变）：9 个门禁测试文件合跑后脚本分支
  覆盖率 91%，本轮以目标测试逐项收口折叠器 / 解析器 / 绑定清除 /
  ``del`` / ``for`` 清除 / 导入 / 异步 / 推导式 / 调用判定 / 文件 /
  入口的剩余盲区到 99%，仅剩 ``__main__`` 接线 1 行在 pytest 进程内
  统计缺失（子进程冒烟已锁行为）；``_call_kind`` 属性分支的第二重
  ``_is_builtins_name`` 检查已删——与 ``_resolve_module`` 对名字节点的
  判定条件完全相同，恒不可达，删除前后行为一致。
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path

DANGEROUS: frozenset[str] = frozenset({"eval", "exec", "compile"})

# 登记制白名单：键 =（仓库根相对路径，包围函数限定名，调用种类）。
# 调用种类：裸名 / 别名还原后是 "eval" | "exec" | "compile"；
# builtins 属性形是 "builtins.eval" 等；属性绑定形是 "attr:eval" 等；
# 下标绑定 / 未绑定下标字面量形是 "subscript:eval" 等；getattr 即时
# 调用形是 "getattr-builtins:eval"（经 builtins 解析）或
# "getattr-attr:eval"（经属性绑定解析）；__builtins__ 下标形是
# "__builtins__['eval']" 等（repr 形式）。
DYNAMIC_EXEC_ALLOWLIST: dict[tuple[str, str, str], str] = {
    (
        "src/backend/integration/ott_script_runner.py",
        "run_script",
        "compile",
    ): "OTT 脚本执行入口：编译用户脚本源码（先经 script_safety AST 检查，见 ADR-034）",
    (
        "src/backend/integration/ott_script_runner.py",
        "run_script",
        "exec",
    ): "OTT 脚本执行入口：执行已编译脚本（受限 globals + 独立子进程，见 ADR-034）",
}

BACKEND_ROOT = Path("src") / "backend"


@dataclass(frozen=True)
class Violation:
    """一条动态执行面违规。"""

    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


@dataclass
class _Bindings:
    """绑定收集结果（全文件单趟源码顺序，后绑覆盖先绑）。

    exec_names：名字 -> 其解析到的危险种类（"eval" / "exec" /
    "compile"）；三 builtin 原名默认在表内，同名重绑为非执行值时清除。
    builtins_names：解析到 builtins 模块的名字（默认 "builtins" 与
    "__builtins__"，含 import 别名）。
    getattr_names：解析到 builtin getattr 的名字（默认 "getattr"，含
    别名）。
    attr_bindings：（规范基路径，属性名）-> 解析到的值（危险种类 /
    "builtins" / "getattr"，ADR-500，ADR-498 同款；ADR-513：基路径
    是根名经基别名还原后的点分链，``self.obj.ev`` 的键是
    (("self", "obj"), "ev")，单层仍是 (("self",), "ev")；ADR-515：
    值为 "builtins" 的条目即经属性持有的模块别名，读取侧经
    ``_resolve_module`` 还原为模块，``self.b = builtins`` 后
    ``self.b.eval(...)`` 按 "builtins.eval" 判定）。
    sub_bindings：（规范基路径，常量键）-> 解析到的值（同上，ADR-500；
    ADR-513 同款基路径；ADR-515 同款模块别名读取）。
    const_strings：名字 -> 简单赋值绑定的字符串常量值（ADR-501：
    ``k = "eval"`` 后 ``d[k]`` / ``getattr(builtins, k)`` 按 "eval"
    判定；重绑为非常量或别的字符串时清除；ADR-508：右值是已记录
    的字符串常量名时按快照语义抄录当前值，``j = k`` 后 ``j`` 同样
    记为常量；ADR-510：右值是静态可折叠字符串表达式时记折叠值，
    ``k = "ev" + "al"`` 后 ``k`` 同样记为常量）。
    base_aliases：基别名 -> 规范基名（ADR-502：``h = self`` 后
    ``h`` 的规范基是 ``self``；属性 / 下标绑定与调用一律按规范基
    名查表；重绑时清除以该名为键与以该名为目标的别名）。
    bound_names：本文件内曾被绑定过的名字（赋值 / 解包 / for /
    with / 海象目标、函数 / 类名、导入绑定、函数 / Lambda 参数，
    ADR-502）：重绑前据此判断该名是否已有含义——已有含义时清掉
    指向它的别名，首次绑定时保留先登记的正向引用。
    """

    exec_names: dict[str, str] = field(
        default_factory=lambda: {name: name for name in DANGEROUS}
    )
    builtins_names: set[str] = field(
        default_factory=lambda: {"builtins", "__builtins__"}
    )
    getattr_names: set[str] = field(default_factory=lambda: {"getattr"})
    attr_bindings: dict[tuple[tuple[str, ...], str], str] = field(default_factory=dict)
    sub_bindings: dict[tuple[tuple[str, ...], str], str] = field(default_factory=dict)
    const_strings: dict[str, str] = field(default_factory=dict)
    base_aliases: dict[str, str] = field(default_factory=dict)
    bound_names: set[str] = field(default_factory=set)


def _resolve_base(name: str, bindings: _Bindings) -> str:
    """基名经基别名表还原为规范基名（ADR-502）。

    跟随别名链（``h2 = h`` + ``h = self`` 后 ``h2`` 的规范基是
    ``self``，调用时现算、与绑定顺序无关）；遇环时停在环入口
    （``a = b`` + ``b = a`` 不死循环、不报）。
    """
    seen = {name}
    current = name
    while True:
        target = bindings.base_aliases.get(current)
        if target is None or target in seen:
            return current
        seen.add(target)
        current = target


def _resolve_module(node: ast.AST, bindings: _Bindings) -> str | None:
    """表达式是否解析为 builtins 模块（ADR-515，调用分支 ADR-518）。

    名字：``builtins_names`` 表内（原名 / ``__builtins__`` / import
    别名，含 ``_bind_name`` 登记的属性 / 下标→名字链）；属性 /
    下标：其（规范基路径，属性名 / 常量键）在 ``attr_bindings`` /
    ``sub_bindings`` 里的值是 ``"builtins"``（``self.b = builtins`` /
    ``d["b"] = builtins`` 后，绑定侧自 ADR-500 起即按此登记，与危险
    种类 / ``"getattr"`` 同表；解包 / ``for`` / ``with`` / 海象目标
    经同一条 ``_bind_target`` funnel，同款登记）；调用：``getattr``
    调用返回模块别名时（ADR-518：``getattr(self, "b")``，``self.b =
    builtins``，经 ``_resolve_getattr_module`` 还原）。其余返回 None。
    属性 / 下标 / 调用节点本身的解析是严格变小的 AST，递归必终止。
    """
    if isinstance(node, ast.Name):
        return "builtins" if node.id in bindings.builtins_names else None
    if isinstance(node, (ast.Attribute, ast.Subscript)):
        return "builtins" if _resolve_value(node, bindings) == "builtins" else None
    if isinstance(node, ast.Call):
        return _resolve_getattr_module(node, bindings)
    return None


def _resolve_getattr_module(node: ast.Call, bindings: _Bindings) -> str | None:
    """``getattr(<基>, "<成员>")`` 调用是否返回 builtins 模块（ADR-518）。

    只认属性绑定命中模块别名（``getattr(self, "b")``，``self.b =
    builtins``；嵌套属性基 ``getattr(self.obj, "b")`` 与根别名
    ``getattr(h, "b")``（``h = self``）经规范基路径查表同款；成员名
    可经字符串常量表解析，``getattr(self, k)``，``k = "b"``，同款）。
    下标绑定不参与：``getattr(d, "b")`` 读的是属性、不是 dict 项
    （``d["b"] = builtins`` 后 ``getattr(d, "b")`` 运行时取不到该模块），
    仍按未解析属性形收口。目标本身是模块别名时
    （``getattr(builtins, "b")``）成员不可见，返回 None。
    本函数只在更小的子表达式（func / 目标 / 成员名）上再调
    ``_is_getattr_expr`` / ``_resolve_attr_path`` /
    ``_resolve_const_key``，递归必终止。
    """
    if not _is_getattr_expr(node.func, bindings):
        return None
    if len(node.args) < 2:
        return None
    target, member = node.args[0], node.args[1]
    if not isinstance(target, (ast.Name, ast.Attribute)):
        return None
    member_value = _resolve_const_key(member, bindings)
    if member_value is None:
        return None
    path = _resolve_attr_path(target, bindings)
    if path is None:
        return None
    hit = bindings.attr_bindings.get((path, member_value))
    if hit == "builtins":
        return "builtins"
    return None


def _resolve_attr_path(node: ast.AST, bindings: _Bindings) -> tuple[str, ...] | None:
    """属性链解析为规范基路径（ADR-513）。

    ``Name`` → （规范基名，）；``Attribute`` → 递归解析其 value
    后追加本属性名（``self.obj`` → ``("self", "obj")``，
    ``a.b.c`` → ``("a", "b", "c")``）；根名经基别名表还原
    （``h = self`` 后 ``h.obj`` 落在 ``("self", "obj")``）。
    value 是下标 / 调用等其余形态时返回 None（下标在路径中间
    ``d["k"].ev`` 不在口径内，见 ADR-513 已知局限）。
    """
    if isinstance(node, ast.Name):
        return (_resolve_base(node.id, bindings),)
    if isinstance(node, ast.Attribute):
        base = _resolve_attr_path(node.value, bindings)
        if base is None:
            return None
        return base + (node.attr,)
    return None


_MAX_FOLDED_STR_LEN = 4096
"""单次折叠结果的长度上限（ADR-512，ADR-511 同款）：成员名 / 键都是短字符串，
超限即不可折叠——既防 ``"a" * 100000`` 式超大分配，也防 ``%`` / ``.format()`` /
f-string 里 ``{:>100000}`` 式宽度规约撑出的超大串。"""


def _fold_const_int(node: ast.AST) -> int | None:
    """整数字面量求值（ADR-512，ADR-511 同款）：``int`` 常量与一元 ``+`` / ``-``，``bool`` 除外。

    只认字面量——常量表只记字符串，名字不产出整数。任一部分不是整数字
    面量时返回 None（调用方按不可折叠处理，不抛异常）。
    """
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, int)
        and not isinstance(node.value, bool)
    ):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _fold_const_int(node.operand)
        if value is None:
            return None
        return -value if isinstance(node.op, ast.USub) else value
    return None


def _format_width_too_large(text: str) -> bool:
    """格式文本里的数字段是否超过折叠上限（ADR-512，ADR-511 同款）。

    ``%`` 宽度（``"%100000s"``）、``.format()`` / f-string 宽度规约
    （``"{:>100000}"``）会按宽度分配结果串——数字段超过上限时直接判不
    可折叠，不求值。精度段（``".100"``）不撑大结果，但同款数字段一并
    拒掉：宁可保守回落为不可见，也不冒险求值。
    """
    number = ""
    for char in text:
        if char.isdigit():
            number += char
        elif number:
            if int(number) > _MAX_FOLDED_STR_LEN:
                return True
            number = ""
    return bool(number) and int(number) > _MAX_FOLDED_STR_LEN


def _fold_const_str(node: ast.AST, const_strings: dict[str, str] | None) -> str | None:
    """静态可折叠字符串表达式求值（ADR-510，扩展形态 ADR-512，ADR-511 同款折叠搬到执行面）。

    字面量 / 已记录的常量名直接取值；``+`` 拼接（两边都折叠为字符串时）、
    ``%`` 格式化（模板与全部实参都可折叠时，元组 / 单实参 / 字典映射同款）、
    ``.format()``（模板与全部位置 / 关键字实参都可折叠时，转换 ``!s`` /
    ``!r`` / ``!a`` 与格式规约同款按 Python 语义求值）、f-string（全部段
    是字面量或可折叠名字，转换与格式规约同款，嵌套规约递归折叠）、字符串
    重复（``"ab" * 2`` / ``2 * "ab"``，一边折叠为字符串、一边是整数字面量
    时）按 Python 语义折叠。任一部分不可折叠或求值报错（实参数量不匹配、
    类型不对、规约非法等）时返回 None——折叠失败即不可见，不抛异常。
    单次折叠结果超过 ``_MAX_FOLDED_STR_LEN`` 即不可折叠。
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return (const_strings or {}).get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _fold_const_str(node.left, const_strings)
        right = _fold_const_str(node.right, const_strings)
        if left is None or right is None:
            return None
        return left + right
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        left_str = _fold_const_str(node.left, const_strings)
        right_str = _fold_const_str(node.right, const_strings)
        left_int = _fold_const_int(node.left)
        right_int = _fold_const_int(node.right)
        if left_str is not None and right_int is not None:
            string, count = left_str, right_int
        elif right_str is not None and left_int is not None:
            string, count = right_str, left_int
        else:
            return None
        if not string or count <= 0:
            return ""
        if len(string) * count > _MAX_FOLDED_STR_LEN:
            return None
        return string * count
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        template = _fold_const_str(node.left, const_strings)
        if template is None or _format_width_too_large(template):
            return None
        args = node.right
        if isinstance(args, ast.Tuple):
            values = [_fold_const_str(elt, const_strings) for elt in args.elts]
            if any(value is None for value in values):
                return None
            try:
                return template % tuple(values)
            except (TypeError, ValueError):
                return None
        if isinstance(args, ast.Dict):
            mapping: dict[str, str] = {}
            for key_node, value_node in zip(args.keys, args.values):
                if key_node is None:  # {**other} 解包不在口径内
                    return None
                key = _fold_const_str(key_node, const_strings)
                value = _fold_const_str(value_node, const_strings)
                if key is None or value is None:
                    return None
                mapping[key] = value
            try:
                return template % mapping
            except (TypeError, ValueError, KeyError):
                return None
        value = _fold_const_str(args, const_strings)
        if value is None:
            return None
        try:
            return template % value
        except (TypeError, ValueError):
            return None
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
    ):
        template = _fold_const_str(node.func.value, const_strings)
        if template is None or _format_width_too_large(template):
            return None
        values = [_fold_const_str(arg, const_strings) for arg in node.args]
        if any(value is None for value in values):
            return None
        kwargs: dict[str, str] = {}
        for keyword in node.keywords:
            if keyword.arg is None:  # **kwargs 解包不在口径内
                return None
            kw_value = _fold_const_str(keyword.value, const_strings)
            if kw_value is None:
                return None
            kwargs[keyword.arg] = kw_value
        try:
            return template.format(*values, **kwargs)
        except (IndexError, KeyError, ValueError, TypeError, AttributeError):
            return None
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                folded = _fold_const_str(value.value, const_strings)
                if folded is None:
                    return None
                if value.format_spec is not None:
                    spec = _fold_const_str(value.format_spec, const_strings)
                    if spec is None or _format_width_too_large(spec):
                        return None
                else:
                    spec = ""
                if value.conversion == 115:  # !s
                    converted = str(folded)
                elif value.conversion == 114:  # !r
                    converted = repr(folded)
                elif value.conversion == 97:  # !a
                    converted = ascii(folded)
                elif value.conversion == -1:
                    converted = folded
                else:
                    return None
                try:
                    parts.append(format(converted, spec))
                except (ValueError, TypeError):
                    return None
            else:
                return None
        return "".join(parts)
    return None


def _resolve_const_key(node: ast.AST, bindings: _Bindings) -> str | None:
    """下标键 / getattr 成员名表达式解析为字符串常量值。

    委托给 ``_fold_const_str``（ADR-512）：字面量 / 名字直接取值，
    拼接 / ``%`` / ``.format()`` / f-string / 重复五形态按折叠值判定
    （ADR-511 同款）；其余返回 None（成员名 / 键不可见）。
    """
    return _fold_const_str(node, bindings.const_strings)


def _is_builtins_name(node: ast.AST, bindings: _Bindings) -> bool:
    return isinstance(node, ast.Name) and node.id in bindings.builtins_names


def _resolve_value(node: ast.AST, bindings: _Bindings) -> str | None:
    """把右值表达式解析为 "eval" / "exec" / "compile" / "builtins" /
    "getattr"，其余返回 None。"""
    if isinstance(node, ast.Name):
        if node.id in bindings.exec_names:
            return bindings.exec_names[node.id]
        if node.id in bindings.builtins_names:
            return "builtins"
        if node.id in bindings.getattr_names:
            return "getattr"
        return None
    if isinstance(node, ast.Attribute):
        if isinstance(node.value, (ast.Name, ast.Attribute)):
            path = _resolve_attr_path(node.value, bindings)
            if path is not None:
                hit = bindings.attr_bindings.get((path, node.attr))
                if hit is not None:
                    return hit
        if _is_builtins_name(node.value, bindings):
            if node.attr in DANGEROUS:
                return node.attr
            if node.attr == "getattr":
                return "getattr"
        if _resolve_module(node.value, bindings) == "builtins":
            # 模块经属性 / 下标持有（ADR-518）：``self.b.eval`` /
            # ``d["b"].eval`` 里 ``self.b`` / ``d["b"]`` 本身解析为
            # builtins 模块，成员名是危险名 / getattr 时同款还原。
            if node.attr in DANGEROUS:
                return node.attr
            if node.attr == "getattr":
                return "getattr"
        return None
    if isinstance(node, ast.Subscript):
        if isinstance(node.value, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)):
            key = _resolve_const_key(node.slice, bindings)
            if key is None:
                return None
            path = _resolve_attr_path(node.value, bindings)
            if path is not None:
                hit = bindings.sub_bindings.get((path, key))
                if hit is not None:
                    return hit
                if path == ("__builtins__",) and key in DANGEROUS:
                    return str(key)
            if key in DANGEROUS and _resolve_module(node.value, bindings) == "builtins":
                # 模块经属性 / 下标持有（ADR-518）：``self.b["eval"]`` /
                # ``d["b"]["eval"]`` 的基解析为 builtins 模块时，名字
                # 绑定形按危险名还原（调用形仍按站点收口，见 _call_kind）。
                # 调用形的基本身是调用形（ADR-518）：
                # ``getattr(self, "b")["eval"]`` 同款。
                return str(key)
            if key == "getattr" and _resolve_module(node.value, bindings) == "builtins":
                # 下标形 getattr 经模块别名（ADR-518）：``self.b["getattr"]`` /
                # ``d["b"]["getattr"]`` / ``builtins["getattr"]`` /
                # ``b["getattr"]`` 里基解析为 builtins 模块时，名字绑定形
                # 按 getattr 还原（调用形见 _is_getattr_expr）。
                return "getattr"
        return None
    if isinstance(node, ast.Call):
        # 模块别名经 getattr 间接取得（ADR-518）：``getattr(self, "b")``
        # 返回 builtins 模块本身时，名字链按模块别名还原（``g =
        # getattr(self, "b")`` 后 ``g`` 即 builtins 别名）；返回危险
        # 函数 / getattr 时仍走下方的 _resolve_getattr_call。
        if _resolve_getattr_module(node, bindings) == "builtins":
            return "builtins"
        # getattr(builtins, "<危险名>") 的返回值就是该危险可调用对象；
        # getattr(self, "<属性绑定名>") 同款（ADR-500）。
        resolved = _resolve_getattr_call(node, bindings)
        if resolved is None:
            return None
        return resolved[0]
    return None


def _is_getattr_expr(func: ast.AST, bindings: _Bindings) -> bool:
    """调用的 func 是否为 ``getattr``（原名 / 别名 / 属性形 / 下标形）。

    覆盖裸 ``getattr``、``from builtins import getattr as g`` /
    ``g = getattr`` / ``g = builtins.getattr`` 后的别名 ``g``、
    ``builtins.getattr`` / ``b.getattr``（``b`` 为 builtins 模块别名）
    属性形，以及属性 / 下标绑定形态（ADR-500）：``self.g = getattr``
    后 ``self.g(…)``、``d["g"] = getattr`` 后 ``d["g"](…)`` 同样认；
    下标形 getattr 经模块别名（ADR-518）：``self.b["getattr"]`` /
    ``d["b"]["getattr"]`` / ``builtins["getattr"]`` /
    ``b["getattr"]`` 里基解析为 builtins 模块时认（绑定表命中优先）；
    func 本身是一次返回 getattr 的 getattr 调用时（双重嵌套，
    ADR-501：``getattr(self, "g")`` / ``getattr(builtins,
    "getattr")``）同样认——每层剥掉一层 Call，AST 严格变小，
    递归必终止。
    """
    if isinstance(func, ast.Name):
        return func.id in bindings.getattr_names
    if isinstance(func, ast.Attribute):
        if _is_builtins_name(func.value, bindings) and func.attr == "getattr":
            return True
        if isinstance(func.value, (ast.Name, ast.Attribute)):
            path = _resolve_attr_path(func.value, bindings)
            if path is not None:
                if bindings.attr_bindings.get((path, func.attr)) == "getattr":
                    return True
        if (
            func.attr == "getattr"
            and _resolve_module(func.value, bindings) == "builtins"
        ):
            # getattr 经属性 / 下标持有的模块别名取得（ADR-518）：
            # ``self.b.getattr`` / ``d["b"].getattr`` 里 ``self.b`` /
            # ``d["b"]`` 本身解析为 builtins 模块。
            return True
        return False
    if isinstance(func, ast.Subscript):
        # 下标形 getattr 经模块别名（ADR-518）：``self.b["getattr"]`` /
        # ``d["b"]["getattr"]`` / ``builtins["getattr"]`` /
        # ``b["getattr"]``（``b`` 为 builtins 别名）里基解析为 builtins
        # 模块时认——与属性形 ``self.b.getattr`` / ``builtins.getattr``
        # 同款；绑定表命中优先（``self.b["getattr"] = getattr`` 绑的是
        # 下标槽，与模块属性形是不同槽，查表在前）。
        key = _resolve_const_key(func.slice, bindings)
        if isinstance(func.value, (ast.Name, ast.Attribute)):
            path = _resolve_attr_path(func.value, bindings)
            if path is not None and key is not None:
                hit = bindings.sub_bindings.get((path, key))
                if hit is not None:
                    return hit == "getattr"
        if key == "getattr" and _resolve_module(func.value, bindings) == "builtins":
            return True
        return False
    if isinstance(func, ast.Call):
        resolved = _resolve_getattr_call(func, bindings)
        return resolved is not None and resolved[0] == "getattr"
    return False


def _resolve_getattr_call(
    node: ast.Call, bindings: _Bindings
) -> tuple[str, str] | None:
    """``getattr(<基>, \"<成员>\")`` -> （危险种类 / "getattr"，解析路径）。

    解析路径 "builtins"：基是 builtins 模块名、成员是危险名字面量
    （或 "getattr" 本身）；"attr"：成员名是属性绑定名（``self.ev``
    绑定为危险函数 / ``self.g`` 绑定为 getattr，ADR-500）。成员名
    是字符串字面量或已记录的字符串常量名时解析（ADR-501：``k =
    "eval"`` 后 ``getattr(builtins, k)`` 按 "eval" 判定）；成员名
    非常量、基不是名字、两者皆不命中时返回 None。目标本身是一次
    返回模块的 getattr 调用时（ADR-518：``getattr(getattr(self,
    "b"), "eval")`` / ``getattr(getattr(self, "b"), "getattr")``，
    ``self.b`` 是模块别名），经 ``_resolve_module`` 的 Call 分支
    还原为模块再按成员名返回种类。
    """
    if not _is_getattr_expr(node.func, bindings):
        return None
    if len(node.args) < 2:
        return None
    target, member = node.args[0], node.args[1]
    if not isinstance(target, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)):
        return None
    member_value = _resolve_const_key(member, bindings)
    if member_value is None:
        return None
    path = _resolve_attr_path(target, bindings)
    if path is not None:
        hit = bindings.attr_bindings.get((path, member_value))
        if hit is not None:
            if hit in DANGEROUS:
                return (hit, "attr")
            if hit == "getattr":
                return ("getattr", "attr")
            return None
    if (
        not _is_builtins_name(target, bindings)
        and _resolve_module(target, bindings) != "builtins"
    ):
        # 基是属性 / 下标持有的模块别名（ADR-515）：``getattr(self.b,
        # "eval")`` / ``getattr(d["b"], "eval")`` 里 ``self.b`` /
        # ``d["b"]`` 本身解析为 builtins 模块。
        return None
    if member_value in DANGEROUS:
        return (str(member_value), "builtins")
    if member_value == "getattr":
        return ("getattr", "builtins")
    return None


class _DynamicExecAliasCollector(ast.NodeVisitor):
    """收集名字 / 属性 / 下标 -> 危险种类 / builtins / getattr 的绑定。

    名字绑定（单名目标 + 解包 / for / with / 海象）与属性绑定
    （（基名，属性名），ADR-500）/ 下标绑定（（基名，常量键），ADR-500）
    走同一趟源码顺序遍历，后绑覆盖先绑，重绑为非执行值时清除绑定；
    基名本身被重绑时清掉该基的全部属性 / 下标绑定。
    """

    def __init__(self) -> None:
        self.bindings = _Bindings()

    # -- 绑定目标 ----------------------------------------------------

    def _drop_base_bindings(self, name: str) -> None:
        """清掉以 ``name`` 为根的全部属性 / 下标绑定（基名本身被重绑）。

        根名是基路径的首段：``self`` 被重绑时 ``self.obj.ev`` 等嵌套
        路径下的绑定同样失效（ADR-513）。
        """
        for key in [k for k in self.bindings.attr_bindings if k[0][0] == name]:
            del self.bindings.attr_bindings[key]
        for key in [k for k in self.bindings.sub_bindings if k[0][0] == name]:
            del self.bindings.sub_bindings[key]

    def _drop_nested_bindings(self, path: tuple[str, ...]) -> None:
        """清掉基路径在 ``path`` 之下（含 ``path`` 本身）的全部属性 /
        下标绑定（ADR-513：路径上的对象被重绑）。

        ``self.obj`` 被重绑时 ``self.obj.ev``（基路径 ``("self",
        "obj")``）与更深的 ``self.obj.ev.sub``（基路径 ``("self",
        "obj", "ev")``）全部失效；调用方在绑定（``path`` 去掉末段，
        末段属性名）之后调本方法。
        """
        for key in [
            k for k in self.bindings.attr_bindings if k[0][: len(path)] == path
        ]:
            del self.bindings.attr_bindings[key]
        for key in [k for k in self.bindings.sub_bindings if k[0][: len(path)] == path]:
            del self.bindings.sub_bindings[key]

    def _drop_sub_bindings(self, path: tuple[str, ...]) -> None:
        """清掉基路径恰为 ``path`` 的全部下标绑定（下标键非常量，键不可见）。

        只清该路径本身：``self.obj[k] = ...``（``k`` 非常量）不影响
        ``self.obj.ev`` 等属性绑定与更深路径下的下标绑定。
        """
        for key in [k for k in self.bindings.sub_bindings if k[0] == path]:
            del self.bindings.sub_bindings[key]

    def _had_binding(self, name: str) -> bool:
        """``name`` 在当前表里是否已有可观察的含义（ADR-502）。

        曾被绑定过（``bound_names``：赋值目标 / 函数 / 类名 / 导入
        绑定 / 函数 / Lambda 参数）或别名 / 执行绑定 / builtins /
        getattr 别名 / 名下属性 / 下标绑定任一在即算有。重绑时只在
        “已有含义”时清掉指向该名的别名：名下无含义时，指向它的别名
        可能是先登记的正向引用（``h2 = h`` 先于 ``h = self``），本次
        重绑正是该名第一次获得含义，别名链应继续经它还原（见
        ``_bind_name``）。
        """
        bindings = self.bindings
        return (
            name in bindings.bound_names
            or name in bindings.base_aliases
            or name in bindings.exec_names
            or name in bindings.builtins_names
            or name in bindings.getattr_names
            or any(k[0][0] == name for k in bindings.attr_bindings)
            or any(k[0][0] == name for k in bindings.sub_bindings)
        )

    def _drop_aliases_to(self, name: str) -> None:
        """清掉指向 ``name`` 的基别名（ADR-502：该名被重绑且重绑前
        已有含义，旧体上的属性 / 下标绑定已随 ``_drop_base_bindings``
        失效，别名再指向它会把旧对象错认成新对象）。调用方须先用
        ``_had_binding`` 判断——名下无含义时不调（正向引用保留）。"""
        for alias in [
            a for a, target in self.bindings.base_aliases.items() if target == name
        ]:
            del self.bindings.base_aliases[alias]

    def _bind_name(self, name: str, value: ast.AST | None) -> None:
        # 重绑前先记该名是否已有含义（更新会改写各表，之后再判就晚了）。
        had = self._had_binding(name)
        resolved = _resolve_value(value, self.bindings) if value is not None else None
        # 字符串常量传播（ADR-501，ADR-508 补名字链，ADR-507 同款，
        # ADR-510 补拼接 / 格式化折叠，ADR-512 补扩展形态，ADR-511 同款）：右值静态可折叠
        # 为字符串时记折叠值（字面量直接记；名字链 ``j = k`` 仍按快照
        # 语义抄录源名的当前值——折叠器的名字分支读表时值即当前值；
        # 拼接 / 格式化右值记折叠时刻的表值；多级链逐级折叠；源名后续
        # 重绑 / ``del`` 不影响已折叠的值；先用后定不传播——全文件单趟
        # 近似，见 ADR-501）。其余右值（非字符串常量 / 不可折叠）清除
        # 该名字的常量记录。右值解析在前、常量登记在后——右值里的
        # ``d[k]`` 按旧表解析，不受本次赋值影响。
        folded = (
            _fold_const_str(value, self.bindings.const_strings)
            if value is not None
            else None
        )
        if folded is not None:
            self.bindings.const_strings[name] = folded
        else:
            self.bindings.const_strings.pop(name, None)
        if resolved in DANGEROUS:
            self.bindings.exec_names[name] = resolved
        else:
            self.bindings.exec_names.pop(name, None)
        if resolved == "builtins":
            self.bindings.builtins_names.add(name)
        elif name in self.bindings.builtins_names and name not in (
            "builtins",
            "__builtins__",
        ):
            # builtins 别名被重绑为别的值：该名字不再指 builtins 模块。
            self.bindings.builtins_names.discard(name)
        if resolved == "getattr":
            self.bindings.getattr_names.add(name)
        elif name in self.bindings.getattr_names and name != "getattr":
            self.bindings.getattr_names.discard(name)
        # 跨基名别名（ADR-502）：右值是单名时记基别名。右值是危险
        # 函数 / getattr 时名字本身已是执行绑定，不再记别名；右值
        # 是 builtins 模块名时同样记别名（``b = __builtins__`` 后
        # ``b["eval"]`` 按 ``__builtins__`` 下标形还原）；右值不是
        # 单名（属性 / 调用 / 字面量）时清除该名的旧别名。规范基在
        # 记录时现算一次、使用时再跟链还原，别名登记顺序不影响调用
        # 判定（``h2 = h`` 先于 ``h = self`` 同样还原到 ``self``）。
        if isinstance(value, ast.Name):
            if resolved is None:
                canonical = _resolve_base(value.id, self.bindings)
                if canonical != name:
                    self.bindings.base_aliases[name] = canonical
                else:
                    self.bindings.base_aliases.pop(name, None)
            elif resolved == "builtins":
                self.bindings.base_aliases[name] = value.id
            else:
                self.bindings.base_aliases.pop(name, None)
        else:
            self.bindings.base_aliases.pop(name, None)
        # 基名本身被重绑：旧对象上的属性 / 下标绑定全部失效；重绑
        # 前已有含义时，指向该名的别名同样失效（见 ``_had_binding``）。
        self._drop_base_bindings(name)
        if had:
            self._drop_aliases_to(name)
        # 该名自此有含义：后续重绑即按“已有含义”处理；参数名同样
        # 由此集覆盖（见 ``visit_FunctionDef`` / ``visit_Lambda``）。
        self.bindings.bound_names.add(name)

    def _clear_name(self, name: str) -> None:
        had = self._had_binding(name)
        self.bindings.exec_names.pop(name, None)
        self.bindings.const_strings.pop(name, None)
        self.bindings.base_aliases.pop(name, None)
        if name not in ("builtins", "__builtins__"):
            self.bindings.builtins_names.discard(name)
        if name != "getattr":
            self.bindings.getattr_names.discard(name)
        self._drop_base_bindings(name)
        if had:
            self._drop_aliases_to(name)
        self.bindings.bound_names.add(name)

    def _bind_attribute_target(self, target: ast.Attribute, value: ast.AST) -> None:
        """属性目标 ``<基>.<属性> = <右值>`` 的绑定（ADR-500，ADR-498 同款；
        嵌套属性基 ADR-513）。

        基是单名（``self`` / ``holder``）或点分属性链（``self.obj`` /
        ``mod.holder``，根名先经基别名表还原为规范基，ADR-502 同款）；
        下标 / 调用等其余形态的基不在口径内。右值可还原为危险种类 /
        builtins / getattr 时登记（规范基路径，属性名），否则只清该键；
        该属性被重绑后，其路径之下的深层绑定全部失效（ADR-513：
        ``self.obj.ev = print`` 之后 ``self.obj.ev.sub`` 不再指旧对象）。
        """
        if not isinstance(target.value, (ast.Name, ast.Attribute)):
            return
        path = _resolve_attr_path(target.value, self.bindings)
        if path is None:
            return
        key = (path, target.attr)
        resolved = _resolve_value(value, self.bindings)
        if resolved is not None:
            self.bindings.attr_bindings[key] = resolved
        else:
            self.bindings.attr_bindings.pop(key, None)
        self._drop_nested_bindings(path + (target.attr,))

    def _bind_subscript_target(self, target: ast.Subscript, value: ast.AST) -> None:
        """下标目标 ``<基>["<键>"] = <右值>`` 的绑定（ADR-500，ADR-498 同款；
        嵌套属性基 ADR-513）。

        基是单名或点分属性链（``self.obj``，根名先经基别名表还原为
        规范基，ADR-502 同款）、键须是字符串常量（或已记录的字符串
        常量名，ADR-501：``k = "ev"`` 后 ``d[k] = eval`` 按 ``d["ev"]``
        登记）；键非常量且不可解析时该基路径的下标绑定全部失效（键
        不可见，沿用重绑清除口径）。右值可还原为危险种类 / builtins /
        getattr 时登记（规范基路径，键），否则只清该键。
        """
        if not isinstance(target.value, (ast.Name, ast.Attribute)):
            return
        path = _resolve_attr_path(target.value, self.bindings)
        if path is None:
            return
        key = _resolve_const_key(target.slice, self.bindings)
        if key is None:
            self._drop_sub_bindings(path)
            return
        key = (path, key)
        resolved = _resolve_value(value, self.bindings)
        if resolved is not None:
            self.bindings.sub_bindings[key] = resolved
        else:
            self.bindings.sub_bindings.pop(key, None)

    def _bind_target(self, target: ast.AST, value: ast.AST | None) -> None:
        if isinstance(target, ast.Name):
            self._bind_name(target.id, value)
        elif isinstance(target, ast.Attribute):
            self._bind_attribute_target(target, value)
        elif isinstance(target, ast.Subscript):
            self._bind_subscript_target(target, value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            # 解包：右值是元组 / 列表字面量时逐项对齐，否则清空。
            if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(
                target.elts
            ):
                for elt_target, elt_value in zip(target.elts, value.elts):
                    self._bind_target(elt_target, elt_value)
            else:
                for elt_target in target.elts:
                    self._bind_target(elt_target, None)
        elif isinstance(target, ast.Starred):
            self._bind_target(target.value, None)
        # 其余目标形态：不在口径内。

    def _clear_target(self, target: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self._clear_name(target.id)
        elif isinstance(target, ast.Attribute):
            if isinstance(target.value, (ast.Name, ast.Attribute)):
                path = _resolve_attr_path(target.value, self.bindings)
                if path is not None:
                    self.bindings.attr_bindings.pop((path, target.attr), None)
                    self._drop_nested_bindings(path + (target.attr,))
        elif isinstance(target, ast.Subscript):
            if isinstance(target.value, (ast.Name, ast.Attribute)):
                path = _resolve_attr_path(target.value, self.bindings)
                if path is None:
                    return
                key = _resolve_const_key(target.slice, self.bindings)
                if key is not None:
                    self.bindings.sub_bindings.pop((path, key), None)
                else:
                    self._drop_sub_bindings(path)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._clear_target(elt)
        elif isinstance(target, ast.Starred):
            self._clear_target(target.value)

    # -- 访客 --------------------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name.split(".")[0]
            if alias.name == "builtins":
                self._clear_name(bound)
                self.bindings.builtins_names.add(bound)
            else:
                # import x as eval：名字被重绑为模块，不再是 builtin。
                self._clear_name(bound)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module == "builtins":
            for alias in node.names:
                bound = alias.asname or alias.name
                # 先清旧绑定（别名可能复用曾绑危险函数 / builtins 的名字），
                # 再按本次导入建新绑定。
                self._clear_name(bound)
                if alias.name in DANGEROUS:
                    self.bindings.exec_names[bound] = alias.name
                elif alias.name == "getattr":
                    self.bindings.getattr_names.add(bound)
        else:
            for alias in node.names:
                bound = alias.asname or alias.name
                if bound in DANGEROUS or bound in self.bindings.getattr_names:
                    self._clear_name(bound)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._bind_target(target, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._bind_target(node.target, node.value)
        self.generic_visit(node)

    def _bind_for_target(self, target: ast.AST, iter_node: ast.AST) -> None:
        """``for <目标> in <可迭代对象>`` 的绑定（ADR-500，ADR-498 同款）。

        可迭代对象是元组 / 列表字面量时按位置绑定：单名 / 属性 /
        下标目标只认单元素可迭代对象（元素即一次迭代值）；元组 /
        列表目标在每个元素都是等长元组 / 列表字面量时按首个元素逐项
        绑定（复用 ``_bind_target`` 的解包规则）；其余形态清空目标
        内全部名字（元素不可见，沿用重绑清除口径）。
        """
        if (
            isinstance(target, (ast.Name, ast.Attribute, ast.Subscript))
            and isinstance(iter_node, (ast.Tuple, ast.List))
            and len(iter_node.elts) == 1
        ):
            self._bind_target(target, iter_node.elts[0])
        elif (
            isinstance(target, (ast.Tuple, ast.List))
            and isinstance(iter_node, (ast.Tuple, ast.List))
            and iter_node.elts
            and all(
                isinstance(elt, (ast.Tuple, ast.List))
                and len(elt.elts) == len(target.elts)
                for elt in iter_node.elts
            )
        ):
            self._bind_target(target, iter_node.elts[0])
        else:
            self._clear_target(target)

    def visit_For(self, node: ast.For) -> None:
        self._bind_for_target(node.target, node.iter)
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.visit_For(node)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            if item.optional_vars is not None:
                self._bind_target(item.optional_vars, item.context_expr)
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self.visit_With(node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self._bind_target(node.target, node.value)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        # 同名函数定义遮蔽 builtin：之后同文件内的调用不再是 builtin。
        self._clear_name(node.name)
        # 参数名自此有含义：方法内 ``self`` 被重绑即按“已有含义”处理
        # （ADR-502：``h = self`` 的旧别名随 ``self = other`` 失效）。
        for arg in _arg_names(node.args):
            self.bindings.bound_names.add(arg)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for arg in _arg_names(node.args):
            self.bindings.bound_names.add(arg)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._clear_name(node.name)
        self.generic_visit(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            self._clear_target(target)
        self.generic_visit(node)


def _collect_bindings(tree: ast.AST) -> _Bindings:
    collector = _DynamicExecAliasCollector()
    collector.visit(tree)
    return collector.bindings


def _arg_names(arguments: ast.arguments) -> set[str]:
    """``ast.arguments`` 里的全部参数名（位置 / kwonly / *args / **kwargs）。"""
    names = {
        arg.arg
        for arg in list(arguments.posonlyargs)
        + list(arguments.args)
        + list(arguments.kwonlyargs)
    }
    if arguments.vararg is not None:
        names.add(arguments.vararg.arg)
    if arguments.kwarg is not None:
        names.add(arguments.kwarg.arg)
    return names


def _comprehension_target_names(target: ast.AST) -> set[str]:
    """推导式目标里的全部绑定名（单名 / 元组 / 列表 / 星号目标）。"""
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for elt in target.elts:
            names |= _comprehension_target_names(elt)
        return names
    if isinstance(target, ast.Starred):
        return _comprehension_target_names(target.value)
    return set()


class _DynamicExecVisitor(ast.NodeVisitor):
    """扫描调用点：三形态执行调用未登记即违规。"""

    def __init__(self, rel: str, bindings: _Bindings) -> None:
        self.rel = rel
        self.bindings = bindings
        self.scope: list[str] = []
        self._shadows: list[set[str]] = []
        self.violations: list[Violation] = []

    def _is_shadowed(self, name: str) -> bool:
        """名字是否被某层 Lambda / 函数定义的参数遮蔽（ADR-500）。

        只作用于裸名调用：参数在各自作用域内遮蔽同名 builtin。
        属性 / 下标绑定不走这条——方法内 ``self.ev(...)`` 的基名
        ``self`` 本身就是参数，遮蔽若作用于属性基会使该形态整体
        失效（ADR-495 同款近似口径，见模块 docstring）。
        """
        return any(name in shadow for shadow in self._shadows)

    def _visit_scoped(
        self, node: ast.AST, name: str, shadow_names: set[str] | None = None
    ) -> None:
        self.scope.append(name)
        if shadow_names:
            self._shadows.append(shadow_names)
        self.generic_visit(node)
        if shadow_names:
            self._shadows.pop()
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_scoped(node, node.name, _arg_names(node.args))

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_scoped(node, node.name, _arg_names(node.args))

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._shadows.append(_arg_names(node.args))
        self.generic_visit(node)
        self._shadows.pop()

    def _visit_comprehension(self, node: ast.AST, body_nodes: list[ast.AST]) -> None:
        """推导式访问：目标名在推导式作用域内遮蔽同名 builtin（ADR-501）。

        生成器按源码顺序处理：可迭代对象在外层作用域（+ 已见目标名）
        求值，目标名加入遮蔽后再访条件；元素 / 键 / 值在全部目标名
        遮蔽下访问。只作用于裸名调用（与参数遮蔽同款）；推导式不进
        作用域限定名（``scope`` 不变）。
        """
        pushed = 0
        accumulated: set[str] = set()
        try:
            for gen in node.generators:  # type: ignore[attr-defined]
                self.visit(gen.iter)
                accumulated |= _comprehension_target_names(gen.target)
                self._shadows.append(set(accumulated))
                pushed += 1
                for cond in gen.ifs:
                    self.visit(cond)
            for body in body_nodes:
                self.visit(body)
        finally:
            for _ in range(pushed):
                self._shadows.pop()

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comprehension(node, [node.elt])

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comprehension(node, [node.elt])

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comprehension(node, [node.key, node.value])

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comprehension(node, [node.elt])

    def _call_kind(self, node: ast.Call) -> str | None:
        """调用点的危险种类；与执行面无关返回 None。"""
        func = node.func
        if isinstance(func, ast.Name):
            if self._is_shadowed(func.id):
                return None
            return self.bindings.exec_names.get(func.id)
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, (ast.Name, ast.Attribute, ast.Subscript)):
                path = _resolve_attr_path(func.value, self.bindings)
                if path is not None:
                    hit = self.bindings.attr_bindings.get((path, func.attr))
                    if hit is not None:
                        if hit in DANGEROUS:
                            return f"attr:{hit}"
                        return None
            if _resolve_module(func.value, self.bindings) == "builtins":
                # 模块经属性 / 下标持有（ADR-515）：``self.b.eval`` /
                # ``d["b"].eval`` / ``self.obj.b.eval`` 里基本身解析为
                # builtins 模块，成员名是危险名时按 builtins 属性形判定；
                # 模块别名经 getattr 间接取得（ADR-518）：
                # ``getattr(self, "b").eval`` 里基是返回模块的 getattr
                # 调用，同款经 _resolve_module 的 Call 分支判定。
                # 注（ADR-526）：旧第二重 ``_is_builtins_name`` 检查已删——
                # 它与 ``_resolve_module`` 对名字节点的判定条件完全相同，
                # 恒不可达；``builtins.eval`` 等仍由本分支返回。
                if func.attr in DANGEROUS:
                    return f"builtins.{func.attr}"
            return None
        if isinstance(func, ast.Subscript):
            # 下标调用形：已绑定的下标名按表还原；__builtins__ 下标形
            # 按原规则；未绑定的下标字面量形（键是危险名）按站点收口。
            # 键是字符串字面量或已记录的字符串常量名时解析（ADR-501）；
            # 基名先经基别名表还原为规范基（ADR-502：``d2 = d`` 后
            # ``d2["ev"] (...)`` 与 ``d["ev"] (...)`` 同规则判定，
            # ``b = __builtins__`` 后 ``b["eval"] (...)`` 按
            # ``__builtins__`` 下标形判定）；基是点分属性链时同款
            # （ADR-513：``self.obj["ev"] (...)`` 按 ``self.obj``
            # 路径下的绑定判定）。
            if isinstance(func.value, (ast.Name, ast.Attribute)):
                path = _resolve_attr_path(func.value, self.bindings)
                if path is None:
                    return None
                key = _resolve_const_key(func.slice, self.bindings)
                if key is not None:
                    hit = self.bindings.sub_bindings.get((path, key))
                    if hit is not None:
                        if hit in DANGEROUS:
                            return f"subscript:{hit}"
                        return None
                    if path == ("__builtins__",) and key in DANGEROUS:
                        return f"__builtins__[{key!r}]"
                    if key in DANGEROUS:
                        return f"subscript:{key}"
            if isinstance(func.value, (ast.Subscript, ast.Call)):
                # 下标调用形的基本身是下标 / 调用形（ADR-518）：
                # ``d["b"]["eval"] (...)`` / ``getattr(self, "b")["eval"] (...)``
                # 里基解析为 builtins 模块时按下标调用形收口（种类
                # "subscript:eval" 不变，与 ADR-515 的 ``self.b["eval"]``
                # 同款）；基解析不到模块时不在口径内。
                key = _resolve_const_key(func.slice, self.bindings)
                if (
                    key is not None
                    and key in DANGEROUS
                    and _resolve_module(func.value, self.bindings) == "builtins"
                ):
                    return f"subscript:{key}"
            return None
        if isinstance(func, ast.Call):
            # getattr 即时调用形：经 builtins 解析为
            # "getattr-builtins:<种类>"，经属性绑定解析为
            # "getattr-attr:<种类>"；解析为 getattr 本身的调用
            # （如 getattr(builtins, "getattr")(...)）只是取 getattr，
            # 不是执行调用。
            resolved = _resolve_getattr_call(func, self.bindings)
            if resolved is None:
                return None
            kind, form = resolved
            if kind == "getattr":
                return None
            if form == "attr":
                return f"getattr-attr:{kind}"
            return f"getattr-builtins:{kind}"
        return None

    def visit_Call(self, node: ast.Call) -> None:
        kind = self._call_kind(node)
        if kind is not None:
            qualname = ".".join(self.scope)
            if (self.rel, qualname, kind) not in DYNAMIC_EXEC_ALLOWLIST:
                self.violations.append(
                    Violation(
                        file=self.rel,
                        line=node.lineno,
                        message=(
                            f"动态执行调用 {kind}（{qualname or '<模块级>'}）："
                            "生产代码禁止 eval/exec/compile；如确需执行用户"
                            "脚本，登记 DYNAMIC_EXEC_ALLOWLIST 并说明理由"
                            "（ADR-518）"
                        ),
                    )
                )
        self.generic_visit(node)


def check_file(file: Path, repo_root: Path) -> list[Violation]:
    """检查单个文件，返回违规列表。"""
    try:
        rel = file.relative_to(repo_root).as_posix()
    except ValueError:
        rel = str(file)
    try:
        tree = ast.parse(file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        # ADR-730：解析不了的文件不许静默跳过——跳过即假绿。
        return [
            Violation(
                rel,
                getattr(exc, "lineno", 0) or 0,
                f"文件无法解析，动态执行面未验收：{exc}（ADR-730）",
            )
        ]
    bindings = _collect_bindings(tree)
    visitor = _DynamicExecVisitor(rel, bindings)
    visitor.visit(tree)
    return visitor.violations


def check_tree(repo_root: Path) -> list[Violation]:
    """扫描整仓 src/backend + 仓根 main.py，返回全部违规。"""
    backend_root = repo_root / BACKEND_ROOT
    violations: list[Violation] = []
    files: list[Path] = (
        [f for f in sorted(backend_root.rglob("*.py")) if "__pycache__" not in f.parts]
        if backend_root.is_dir()
        else []
    )
    if not files:
        # ADR-730：根写错 / 树缺失时零扫描不许报通过。
        return [
            Violation(
                str(backend_root),
                0,
                "未扫描到任何 backend 文件，动态执行面未验收（ADR-730）",
            )
        ]
    entry = repo_root / "main.py"
    if entry.exists():
        files.append(entry)
    for file in files:
        violations.extend(check_file(file, repo_root))
    return violations


def _ensure_utf8_stdio() -> None:
    """stdout/stderr 切 UTF-8：非 UTF-8 locale（Windows cp1252/C）下中文 print 不崩（ADR-649）。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="检查 src/backend 动态执行面规则（ADR-518）。"
    )
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    violations = check_tree(repo_root)
    for violation in violations:
        print(violation)
    if violations:
        print(f"动态执行面违规 {len(violations)} 条（ADR-518）")
        return 1
    print("动态执行面规则通过（ADR-518）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
