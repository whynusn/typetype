"""架构分层规则检查（ADR-491）。

对 ``src/backend`` 做 AST 静态扫描，断言 ADR-478–490 逐轮收口的分层
不变量；``TYPE_CHECKING`` 导入同样计入（ADR-487/488/489 都是先清
TYPE_CHECKING 直引再落 Port 的，类型期直引一样是耦合）。

用法：
  python3 scripts/check_layering.py [--root DIR]

退出码：0 = 无违规；1 = 有违规（逐条打印 ``文件:行: 源层 -> 目标层``）。
``tests/test_adr491_layering_conformance.py`` 以合成小树单测本规则，
并对真实 ``src/backend`` 树跑一次全量断言。

规则（以实测现状为准，不是凭空立的）：
- 层 = ``src/backend`` 下顶层目录；另有 ``entry``（仓根 ``main.py``）。
- 叶子模块（纯数据/纯异常/纯路径，无 I/O，可被任何层导入，
  ``ott_sdk`` 除外——纯核心连叶子也不得导入）：
  ``config.runtime_config``、``config.app_paths``、
  ``config.text_source_config``、``infrastructure.network_errors``、
  ``version``，以及整个 ``models``、``utils`` 层。
- ``config/container.py`` 是唯一组合根，可导入任何层；反过来，
  ``config.container`` 与 ``config.font_setup`` 只允许被 ``main.py``
  导入。``config`` 层其余文件（runtime_config 等叶子）只可导入
  ``config`` 自身、``models``、``utils``、``ott_sdk``。
- ``ott_sdk`` 是零依赖纯核心：不得导入任何 backend 层。
- 各层允许的目标层（不含自身与叶子）：
    domain:         models / ports / utils
    application:    domain / ports / ott_sdk
    ports:          ott_sdk
    presentation:   application / domain / ports / workers / ott_sdk
    workers:        application / domain
    integration:    ports / security / infrastructure / ott_sdk
    infrastructure: （无）
    security:       （无）
  其中 ``models`` / ``utils`` / 叶子模块对所有层开放，故不在上表重复列出。
  ``ott_sdk`` 是零依赖纯核心：application / ports / presentation /
  integration / config 以“纯函数 + 调用方注入 I/O”的方式使用它
  （如 ``registry_index_to_dict`` 配注入的 ``fetch_json``），
  domain / workers / infrastructure / security 今天不用它，门禁也不放行。
- 动态导入同样计入（ADR-492）：``importlib.import_module("...")`` /
  ``__import__("...")`` 首参为字符串字面量或常量表内的名字时（ADR-506：
  ``mod = "backend.integration.x"`` 后 ``import_module(mod)`` 按解析值
  判定），按字面量指向的模块走
  与静态导入同一条判定；相对字面量（``"..integration.x"``）按调用方
  所在包解析。变量名参数不拦截——沙箱 runner 的受限
  ``__import__(name, ...)``（``integration/ott_script_runner.py``）
  只接受变量名、只放行白名单模块，那是用户脚本的执行入口，不是
  backend 层间直引；``importlib.metadata.version(...)`` 等非导入
  调用也不在规则内。
- 非字面量动态导入站点白名单（ADR-494）：首参既不是字符串字面量、
  也不在常量表内（ADR-506）的动态导入调用（``import_module(name)`` /
  ``__import__(name)`` / 任意 ``*.​__import__(name)``），目标模块静态
  不可见——此类调用点
  必须逐个登记在 ``DYNAMIC_IMPORT_ALLOWLIST``（键：仓库根相对路径
  + 包围函数限定名），未登记即违规。今天全仓只有沙箱 runner 的两处
  受限 ``__import__``（都只放行 ``ALLOWED_MODULES`` 白名单的标准库 /
  第三方模块，不可能指向 backend 层）。字面量调用点不计入本站点
  检查（目标可见，走边规则判定）。
- 别名动态导入（ADR-495）：``from importlib import import_module as
  im`` / ``import importlib as il`` / ``import builtins as b`` /
  ``from builtins import __import__ as bi`` 等别名写法，按别名还原后
  与原名同一规则判定（字面量走边规则、非字面量走站点白名单）；未解
  析的属性形（``foo.import_module(...)``，``foo`` 不是 importlib /
  builtins 及其别名）目标不可判定，字面量也不豁免，一律按站点收口
  （必须登记，未登记即违规）。三者合起来是动态导入的三分法：可判定
  字面量 → 边规则；其余一切动态导入形态 → 站点白名单；与两者无关
  的调用 → 不管。运行时门禁不受别名影响（见 ADR-493：任何形态的动
  态导入在目标首次导入时都走 ``find_spec``），本轮只改静态门禁。
- 赋值别名与 getattr 形态（ADR-496）：``im = importlib.import_module``
  / ``im = builtins.__import__`` / 链式 ``im2 = im`` /
  ``im = il.import_module`` / ``im = getattr(importlib,
  "import_module")`` 等赋值绑定，与导入别名同一规则判定——收集按
  源码顺序进行，后绑覆盖先绑，重绑为非导入值时清除绑定（``im =
  lambda s: None`` 之后 ``im("...")`` 不再是动态导入）；
  ``getattr(importlib, "import_module")("...")`` 直接调用形态同样
  计入（可判定字面量走边规则、其余走站点白名单）；``getattr(foo,
  "import_module")``（``foo`` 未解析）与 ``getattr(importlib, name)``
  （成员名非常量）一律按站点收口；``getattr(importlib, "metadata")``
  等成员名是字面量但不是导入函数的，不管。三分法口径不变，只是
  “可判定”的范围扩到赋值绑定与 getattr 形态。运行时门禁同样不受
  影响（三种新形态在目标首次导入时都走 ``find_spec``，ADR-496 以
  子进程测试锁死）。
- 剩余绑定形态（ADR-497）：解包赋值（``im, _ = importlib.import_module,
  x`` / ``[im] = […]`` / 嵌套解包，含星号目标一律清空）、``for`` 目标
  （``for im in [importlib.import_module]:``）、``with … as`` 目标
  （``with importlib.import_module as im:``）与海象绑定（``(im :=
  importlib.import_module)``）按同一规则判定——绑定只认可还原的值
  （右值 / 可迭代对象 / 上下文表达式是元组 / 列表字面量时逐项对齐，
  否则清空目标内名字）；``getattr`` 本身被别名时（``from builtins
  import getattr as g`` / ``g = getattr`` / ``g = builtins.getattr``
  / ``b.getattr(…)``）同样按别名还原判定（``g(importlib,
  "import_module")(…)`` 与裸 ``getattr`` 同款）。属性 / 下标目标
  （``self.im = …``）见 ADR-498，已收口。运行时门禁同样不受影响
  （新形态在目标首次导入时都走 ``find_spec``，ADR-497 以子进程测试锁死）。
- 属性 / 下标目标（ADR-498）：``self.im = importlib.import_module``
  / ``holder.im = il.import_module`` / ``d["im"] =
  getattr(importlib, "import_module")`` 等属性与下标赋值绑定，按
  （基名，属性名 / 常量键）建表还原——调用形 ``self.im(…)`` /
  ``holder.im(…)`` / ``d["im"](…)``、链式 ``im2 = self.im`` 后
  ``im2(…)``、以及 ``getattr(self, "im")(…)``（成员名是属性绑定名）
  与 ``self.g(importlib, "import_module")(…)``（``self.g`` 绑定为
  getattr 本身）均与名字别名同一规则判定（可判定字面量走边规则、
  其余走站点白名单）。重绑语义与名字绑定一致：基名本身被重绑
  （``holder = Holder()``）时清掉该基的全部属性 / 下标绑定；属性 /
  下标被重绑为非导入值时只清该键；下标键非常量时清掉该基的全部
  下标绑定。收集仍是全文件单趟源码顺序（与名字别名同一近似口径：
  不区分同名局部变量与跨类 ``self``，见 ADR-495 已知局限）。嵌套属性基
  （``self.obj.im = …``）自 ADR-514 起按（规范基路径，属性名 / 常量键）
  建表还原，不再列入不在口径内；下标调用键非常量（``d[k](…)``）与
  ``getattr(<基>, <非常量>)(…)`` 仍不在口径内；经其他模块属性取得的
  导入函数（``mod.holder.im = …`` 后 ``mod.holder.im(…)``）自 ADR-514
  起同样按基路径还原。未解析的下标形
  （``d["import_module"](…)``，``d["import_module"]`` 未绑定）与
  未解析的属性形同款按站点收口（字面量也不豁免）。运行时门禁同样
  不受影响（新形态在目标首次导入时都走 ``find_spec``，ADR-498 以
  子进程测试锁死）。
- 跨基名别名还原（ADR-503，ADR-502 同款设计搬到分层门禁）：简单
  赋值 ``h = self`` 把 ``h`` 记为 ``self`` 的基别名，属性 / 下标
  绑定与调用一律按规范基名判定（``h = self`` 后 ``h.im(…)`` /
  ``h.im = …`` / ``d2 = d`` 后 ``d2["im"](…)`` / ``d2["im"] = …`` /
  ``getattr(h, "im")(…)`` / ``h.g(importlib, "import_module")(…)``
  与本体同一规则判定；别名链传递还原，正向引用保留）；基名本身被
  重绑时清掉该基的全部绑定，重绑前已有含义时清掉指向该名的别名
  （``h = other`` / ``self = other`` 之后 ``h.im(…)`` 不报；别名
  重绑后规范基下的绑定仍在）；模块别名下标形（``b = builtins`` 后
  ``b["__import__"](…)``）按模块属性形判定（边规则，旧为站点违
  规）；getattr 经下标绑定取得（ADR-500 同款）：``d["g"] = getattr``
  后 ``d["g"](importlib, "import_module")(…)`` 同样还原（旧门禁连
  站点都不报，本轮补上）。别名只认单名右值（``h = self.obj`` 不在
  口径内）；解包 / ``for`` / ``with`` / 海象目标同样记别名，``del``
  同样清别名。运行时门禁同样不受影响（新形态在目标首次导入时都走
  ``find_spec``，ADR-503 以子进程测试锁死）。
- 字符串常量传播（ADR-504，ADR-501 同款设计搬到分层门禁）：简单
  赋值 ``k = "import_module"`` 把 ``k`` 记为字符串常量，下标键 /
  getattr 成员名是该名字时按记录值判定（``getattr(importlib, k)(…)``
  / ``getattr(self, k)(…)``（``k`` 是属性绑定名）/ ``d[k](…)`` /
  ``d[k] = …`` / ``b[k](…)``（模块别名下标形）与字面量同款；成员名
  是常量但不是导入函数名时不管，如 ``getattr(importlib, k)``，
  ``k = "metadata"``——旧门禁按“目标 importlib + 成员名不可见”报
  站点，本轮放行；未绑定的下标形 ``d[k](…)``，``k = "import_module"``
  时按未解析下标形收口为站点）；重绑语义与名字绑定一致：重绑为别
  的字符串 / 非字符串 / ``del`` 时清除该名字的常量记录（``k`` 重绑
  为 ``"metadata"`` 后 ``getattr(importlib, k)(…)`` 不报，``k`` 重绑
  为 ``5`` 后仍按成员名不可见报站点）。常量认直接字面量赋值
  （``k = "import_module"``）与名字链（ADR-507：``j = k`` 时按快照
  语义抄录 ``k`` 的当前值，多级链逐级抄录；源名后续重绑 / ``del``
  不影响已抄录的值，先用后定不传播）、解包 /
  ``for`` / ``with`` / 海象 / 带注解赋值目标同样记常量（走同一条
  ``_bind_assignment`` / ``_clear_target``  funnel）。拼接 / 格式化
  折叠（ADR-509，扩展形态 ADR-511）：右值是静态可折叠字符串表达式时记折叠值——``+``
  拼接（两边都可折叠）、``%`` 格式化（模板与全部实参都可折叠，元组 /
  单实参 / 字典映射同款）、``.format()``（位置 / 关键字实参同款，转换
  与格式规约同款按 Python 语义求值）、f-string（全部段可折叠，转换与
  格式规约同款，嵌套规约递归折叠）、字符串重复（``"ab" * 2`` /
  ``2 * "ab"``）；单次折叠结果超过 4096 字符即不可折叠；内联在首参 /
  下标键 / 成员名处的同款表达式同样按折叠值判定。动态导入首参
  （目标模块名）自 ADR-506 起同样走常量传播（``import_module(mod)``，
  ``mod = "backend.integration.x"``，按解析值走边规则；首参名字不在
  常量表内时仍按非字面量站点收口）。运行
  时门禁同样不受影响（新形态在目标首次导入时都走 ``find_spec``，
  ADR-504 以子进程测试锁死）。
- 嵌套属性基（ADR-514，ADR-513 同款设计搬到分层门禁）：``self.obj.im =
  importlib.import_module`` / ``mod.holder.im = importlib.import_module``
  / ``self.obj["im"] = importlib.import_module`` 等嵌套属性基绑定，按
  （规范基路径，属性名 / 常量键）建表还原——调用形 ``self.obj.im(…)`` /
  ``mod.holder.im(…)`` / ``self.obj["im"](…)``、链式 ``im2 = self.obj.im``
  后 ``im2(…)``、``getattr(self.obj, "im")(…)``（成员名是属性绑定名）与
  ``self.obj.g(importlib, "import_module")(…)``（``self.obj.g`` 绑定为
  getattr 本身）均与名字别名同一规则判定（可判定字面量走边规则、其余走
  站点白名单）。重绑语义随路径加深一层：单层只清该键 / 该基全部绑定；
  嵌套路径上的对象被重绑时，其路径之下的深层绑定必须同样失效——
  ``self.obj`` 重绑后 ``self.obj.im`` 不再指旧对象，``self.obj.im`` 重绑后
  ``self.obj.im.sub`` 同样失效；根名本身被重绑时以该名为根的全部路径
  失效。基路径是根名经基别名还原后的点分链（``h = self`` 后 ``h.obj.im``
  落在 ``("self", "obj")`` 名下），与 ADR-503 的跨基名别名还原天然组合。
  模块属性形（``importlib.import_module`` / ``il.import_module`` /
  ``builtins.getattr`` / ``b["__import__"]``）只认单段基路径。运行时门禁
  同样不受影响（新形态在目标首次导入时都走 ``find_spec``，ADR-498 已以
  子进程测试锁死嵌套属性基的运行时拦截）。
- 模块别名经属性 / 下标持有（ADR-516，ADR-515 同款设计搬到分层门禁）：
  ``self.b = importlib`` 后 ``self.b.import_module(...)`` /
  ``d["b"] = importlib`` 后 ``d["b"].import_module(...)`` /
  ``self.obj.b = importlib`` 后 ``self.obj.b.import_module(...)`` /
  ``self.b = builtins`` 后 ``self.b.__import__(...)`` 等，基解析为
  importlib / builtins 模块时按模块属性形判定（可判定字面量走边规则、
  其余走站点白名单）；链式 ``im = self.b.import_module`` 后 ``im(...)``、
  下标成员形 ``self.b["import_module"] (...)`` / ``im =
  self.b["import_module"]``、``getattr`` 经模块别名
  （``getattr(self.b, "import_module") (...)`` /
  ``getattr(d["b"], "import_module") (...)`` /
  ``self.b.getattr(importlib, "import_module") (...)``（``self.b`` 是
  builtins 别名）/ 双重嵌套 ``getattr(self.b, "getattr")(importlib,
  "import_module") (...)``）同款。绑定侧自 ADR-498 起即把模块别名记
  为属性 / 下标绑定表里的一元组值（``self.b = importlib`` 的键是
  ``(("self",), "b")``，值是 ``("importlib",)``；解包 / ``for`` /
  ``with`` / 海象目标经同一条 ``_bind_target`` funnel，同款登记），
  本轮只补读取侧：新增 ``_resolve_module_alias``（名字 / 属性 / 下标
  表达式是否解析为 importlib / builtins 模块），``_resolve_dynamic_expr``
  / ``_is_getattr_func`` / ``_resolve_getattr_dynamic`` 同款经它判定。
  模块由成员名定（``import_module`` → importlib、``__import__`` →
  builtins），与单段模块属性形分支同口径，不按基模块校验。重绑语义
  复用既有清表函数（属性 / 下标目标重绑只清该键、路径上的对象被重绑
  时其路径之下的深层绑定全部失效、根名被重绑时清掉以该名为根的全部
  路径、下标键非常量只清该基路径的下标绑定）。下标形的基本身是下标形
  （``d["b"]["import_module"] (...)`` 与名字形 ``im =
  d["b"]["import_module"]``）与下标形 getattr（``self.b["getattr"](...)``）
  不在口径内；模块别名经 ``getattr`` 取得（``getattr(self,
  "b").import_module(...)``）与下标在属性路径中间（``d["k"].b.import_module(...)``）
  同样不在口径内。运行时门禁同样不受影响（新形态在目标首次导入时都走
  ``find_spec``，ADR-498 已以子进程测试锁死嵌套属性基的运行时拦截）。
- 模块别名经 getattr / 下标间接取得（ADR-517）：``getattr`` 调用返回
  模块时（``getattr(self, "b")``，``self.b = importlib`` /
  ``builtins``；嵌套属性基 ``getattr(self.obj, "b")`` 与根别名
  ``getattr(h, "b")``（``h = self``）同款；成员名可经常量，``getattr(self, k)``，
  ``k = "b"``，同款），``_resolve_getattr_module`` 按属性绑定表一元组
  命中还原为模块，``_resolve_module_alias`` 的 Call 分支与
  ``_resolve_dynamic_expr`` 的 Call 分支（一元组模块别名）承接——
  ``getattr(self, "b").import_module(...)`` /
  ``getattr(getattr(self, "b"), "import_module")(...)`` /
  ``getattr(self, "b")["import_module"] (...)`` /
  ``g = getattr(self, "b")`` 后 ``g.import_module(...)`` /
  双重嵌套 ``getattr(getattr(self, "b"), "getattr")(importlib,
  "import_module") (...)`` 均按模块属性形判定；下标调用形的基本身
  放宽为下标形（``d["b"]["import_module"] (...)`` /
  ``im = d["b"]["import_module"]``，基经 ``_resolve_module_alias``
  还原）与调用形（``getattr(self, "b")["import_module"]``）；下标形
  getattr（``self.b["getattr"]`` / ``d["b"]["getattr"]`` /
  ``builtins["getattr"]`` / ``b["getattr"]``，``b`` 为 builtins 别名）
  里基解析为 builtins 模块时认，与属性形 ``self.b.getattr`` 同款。
  ``getattr(d, "b")`` 不在口径内——getattr 读的是属性、不是 dict 项，
  ``d["b"] = importlib`` 后运行时取不到该模块；下标在属性路径中间
  （``d["k"].b.import_module(...)``）仍不在口径内（绑定侧基路径只认
  点分属性链，见 ADR-514 已知局限）。运行时门禁同样不受影响（新形态
  在目标首次导入时都走 ``find_spec``）。
- 运行时门禁同样计入（ADR-493）：``scripts/layering_runtime_guard.py``
  以 ``sys.meta_path`` 首位的守卫 finder 在测试会话里拦截运行时导入
  （``import`` 语句 / ``__import__`` / ``importlib.import_module``
  三形态在目标首次导入时都会走 ``find_spec``）；判定函数是本模块的
  ``_edge_violation_names``（纯模块名口径，静态扫描与运行时门禁共用
  同一份规则，不各写一份）。运行时检查只在目标模块首次导入时触发
  （已缓存的 ``import`` 语句不走 ``find_spec``），故运行时门禁是静态
  门禁的纵深补充——主攻非字面量动态导入，不替代静态扫描。裸包导入
  （``from ..config import X``，名字由包 ``__init__`` 重导出）是静态
  与运行时唯一分歧：静态判违规、运行时因父包导入不判定而跳过——
  生产代码无此写法，静态门禁是该形态的后盾（ADR-494 以分歧契约测试
  锁死该行为）。
- 门禁同时是 CI 的 ``layering`` job（``.github/workflows/ci.yml``，
  ADR-492）：无依赖、只跑本脚本，push / PR 到 main、develop、
  dev/overhaul 时先于重型测试跑。
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

# 层 -> 允许导入的目标层（不含自身；models/utils/叶子模块对所有层开放）。
ALLOWED: dict[str, frozenset[str]] = {
    "domain": frozenset({"ports"}),
    "application": frozenset({"domain", "ports", "ott_sdk"}),
    "ports": frozenset({"ott_sdk"}),
    "presentation": frozenset({"application", "domain", "ports", "workers", "ott_sdk"}),
    "workers": frozenset({"application", "domain"}),
    "integration": frozenset({"ports", "security", "infrastructure", "ott_sdk"}),
    "infrastructure": frozenset(),
    "security": frozenset(),
    "ott_sdk": frozenset(),
    # config 层分两种身份：container.py 是组合根（见下）；其余文件是叶子。
    "config": frozenset({"ott_sdk"}),
}

# 任何层都可导入的层（纯数据 / 纯工具，无 I/O 方向）。
OPEN_LAYERS = frozenset({"models", "utils"})

# 任何层都可导入的叶子模块（相对 src/backend 的虚模块路径）。
LEAF_MODULES = frozenset(
    {
        "config.runtime_config",
        "config.app_paths",
        "config.text_source_config",
        "infrastructure.network_errors",
        "version",
    }
)

# 只允许被仓根 main.py 导入的模块（组合根与启动期装配）。
ENTRY_ONLY_MODULES = frozenset(
    {
        "config.container",
        "config.font_setup",
    }
)

# 非字面量动态导入站点白名单（ADR-494）。
# 键：（仓库根相对路径，包围函数限定名——含嵌套函数与类，点号连接）；
# 值：登记理由。首参既不是字符串字面量、也不在常量表内（ADR-506）的动态导入调用（import_module /
# __import__ / 任意 *.​__import__），目标模块静态不可见，此类调用点
# 必须逐个登记，未登记即违规。改名/移位会使键失效而报违规（有意为之：
# 宁可误报，不可让受限入口悄悄换地方）。
DYNAMIC_IMPORT_ALLOWLIST: dict[tuple[str, str], str] = {
    (
        "src/backend/integration/ott_script_runner.py",
        "_make_safe_import._safe_import",
    ): "沙箱受限 __import__：仅放行 ALLOWED_MODULES 白名单模块，用户脚本执行入口",
    (
        "src/backend/integration/ott_script_runner.py",
        "_import_allowed_module",
    ): "白名单模块预热：同上，只导入 ALLOWED_MODULES 成员",
}

BACKEND_ROOT = Path("src") / "backend"


@dataclass(frozen=True)
class Violation:
    """一条分层违规。"""

    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


def _resolve_module(
    file: Path, backend_root: Path, module: str | None, level: int
) -> str:
    """把 ImportFrom 的 module/level 解析为相对 src/backend 的虚模块路径。"""
    if level == 0:
        return module or ""
    rel = file.relative_to(backend_root)
    parts = list(rel.parts[:-1])
    for _ in range(level - 1):
        if parts:
            parts.pop()
    if module:
        parts.append(module)
    return ".".join(parts)


def _target_layer(module: str) -> str | None:
    """虚模块路径 -> 目标层（非 backend 模块返回 None）。"""
    if module.startswith("src.backend."):
        rest = module[len("src.backend.") :]
        return rest.split(".")[0] if rest else None
    first = module.split(".")[0] if module else ""
    if first in ALLOWED or first in OPEN_LAYERS or first == "version":
        return first
    return None


def _source_layer(file: Path, backend_root: Path, repo_root: Path) -> str | None:
    """文件 -> 源层；仓根 main.py 为 entry；其余非 backend 文件返回 None。"""
    if file == repo_root / "main.py":
        return "entry"
    try:
        rel = file.relative_to(backend_root)
    except ValueError:
        return None
    return rel.parts[0]


def _edge_violation_names(
    src_layer: str,
    src_short: str,
    target: str,
    short: str,
    verb: str,
) -> str | None:
    """一条“源层 -> 目标层”边是否违规（纯模块名口径）；None = 合法边。

    静态扫描（``_edge_violation``）与运行时门禁
    （``scripts/layering_runtime_guard.py`` 的 ``check_import``）共用
    同一份判定，规则只在此处写一份。``src_short`` / ``short`` 均为
    相对 src/backend 的虚模块路径（如 ``config.container`` /
    ``integration.update_checker``）。
    """
    if short in LEAF_MODULES:
        return None  # 叶子模块：任何层可导入
    if short in ENTRY_ONLY_MODULES and src_layer != "entry":
        return f"{src_layer} -> {short}（组合根/启动装配只允许 main.py 导入）"
    if src_layer == "entry":
        return None  # 入口可导入任何层
    if src_layer == "config":
        # container.py 是组合根；其余 config 文件按 config 行规则。
        if src_short != "config.container" and target == "config":
            return None
        if src_short == "config.container":
            return None
    if target == src_layer:
        return None
    if src_layer == "ott_sdk":
        # 纯核心零依赖：连 models/utils 叶子也不得导入。
        return f"ott_sdk -> {target}（纯核心不得{verb} backend 层：{short}）"
    if target in OPEN_LAYERS:
        return None
    if target in ALLOWED.get(src_layer, frozenset()):
        return None
    return f"{src_layer} -> {target}（{verb} {short}）"


def _edge_violation(
    src_layer: str,
    file: Path,
    target: str,
    short: str,
    lineno: int,
    verb: str,
) -> Violation | None:
    """一条“源层 -> 目标层”边是否违规；None = 合法边。

    ``verb`` 说明边的来源（“导入”/“动态导入”），拼进违规信息。
    叶子与组合根/入口的豁免与静态导入同一口径。
    """
    message = _edge_violation_names(
        src_layer, f"{src_layer}.{file.stem}", target, short, verb
    )
    if message is None:
        return None
    return Violation(file.as_posix(), lineno, message)


def _resolve_base(name: str, base_aliases: dict[str, str] | None) -> str:
    """基名经基别名表还原为规范基名（ADR-503，ADR-502 同款）。

    跟随别名链（``h2 = h`` + ``h = self`` 后 ``h2`` 的规范基是
    ``self``，调用时现算、与绑定顺序无关）；遇环时停在环入口
    （``a = b`` + ``b = a`` 不死循环、不报）。
    """
    seen = {name}
    current = name
    while True:
        target = (base_aliases or {}).get(current)
        if target is None or target in seen:
            return current
        seen.add(target)
        current = target


def _resolve_attr_path(
    node: ast.AST, base_aliases: dict[str, str] | None
) -> tuple[str, ...] | None:
    """属性链解析为规范基路径（ADR-514，ADR-513 同款搬到分层门禁）。

    ``Name`` → （规范基名，）；``Attribute`` → 递归解析其 value
    后追加本属性名（``self.obj`` → ``("self", "obj")``，
    ``a.b.c`` → ``("a", "b", "c")``）；根名经基别名表还原
    （``h = self`` 后 ``h.obj`` 落在 ``("self", "obj")``）。
    value 是下标 / 调用等其余形态时返回 None（下标在路径中间
    ``d["k"].im`` 不在口径内，见 ADR-514 已知局限）。
    """
    if isinstance(node, ast.Name):
        return (_resolve_base(node.id, base_aliases),)
    if isinstance(node, ast.Attribute):
        base = _resolve_attr_path(node.value, base_aliases)
        if base is None:
            return None
        return base + (node.attr,)
    return None


def _resolve_module_alias(
    node: ast.AST,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    const_strings: dict[str, str] | None = None,
) -> str | None:
    """表达式是否解析为 importlib / builtins 模块（ADR-516，ADR-515 同款搬到分层门禁）。

    名字：``aliases`` 表内一元组（原名 / import 别名，含
    ``_bind_assignment`` 登记的属性 / 下标→名字链，如 ``h = self.b``
    后 ``h``）；属性 / 下标：其（规范基路径，属性名 / 常量键）在
    ``attr_bindings`` / ``sub_bindings`` 里的值是一元组模块别名
    （``self.b = importlib`` / ``d["b"] = importlib`` /
    ``self.obj.b = builtins`` 后，绑定侧自 ADR-498 起即按此登记，与
    二元组成员别名同表；解包 / ``for`` / ``with`` / 海象目标经同一条
    ``_bind_target`` funnel，同款登记）。调用：``getattr`` 调用返回
    模块别名时（ADR-517：``getattr(self, "b")``，``self.b = importlib``，
    经 ``_resolve_dynamic_expr`` 的 Call 分支还原为一元组）。
    其余返回 None。属性 / 下标 / 调用节点本身经
    ``_resolve_dynamic_expr`` 解析——该函数只在更小的子表达式上再调
    本函数（调用节点的 target / 成员名严格更小），递归必终止。
    """
    if isinstance(node, ast.Name):
        resolved = aliases.get(node.id)
        if resolved is not None and len(resolved) == 1:
            return resolved[0]
        return None
    if isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        resolved = _resolve_dynamic_expr(
            node, aliases, attr_bindings, sub_bindings, base_aliases, const_strings
        )
        if resolved is not None and len(resolved) == 1:
            return resolved[0]
        return None
    return None


def _resolve_getattr_module(
    node: ast.AST,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    const_strings: dict[str, str] | None = None,
) -> str | None:
    """``getattr(<目标>, "<成员>")`` 表达式是否解析为 importlib / builtins 模块（ADR-517）。

    只认属性绑定命中一元组模块别名（``getattr(self, "b")``，``self.b =
    importlib`` / ``builtins``；嵌套属性基 ``getattr(self.obj, "b")``
    与根别名 ``getattr(h, "b")``（``h = self``）经规范基路径查表同款；
    成员名可经字符串常量表解析，``getattr(self, k)``，``k = "b"``，同款）。
    下标绑定不参与：``getattr(d, "b")`` 读的是属性、不是 dict 项
    （``d["b"] = importlib`` 后 ``getattr(d, "b")`` 运行时取不到该模块），
    仍按未解析属性形收口。目标本身是模块别名时（``getattr(importlib, "b")``）
    成员不可见，返回 None——模块内容不在门禁口径内。
    本函数内部只做直接查表（``_resolve_attr_path`` +
    ``_resolve_const_key``），不回调 ``_resolve_module_alias`` /
    ``_resolve_getattr_dynamic``，无递归环。
    """
    if not isinstance(node, ast.Call):
        return None
    if not _is_getattr_func(
        node.func, aliases, attr_bindings, base_aliases, sub_bindings, const_strings
    ):
        return None
    if len(node.args) < 2:
        return None
    target, member = node.args[0], node.args[1]
    if not isinstance(target, (ast.Name, ast.Attribute, ast.Subscript)):
        return None
    key = _resolve_const_key(member, const_strings)
    if key is None:
        return None
    path = _resolve_attr_path(target, base_aliases)
    if path is None:
        return None
    hit = (attr_bindings or {}).get((path, key))
    if hit is not None and len(hit) == 1:
        return hit[0]
    return None


_MAX_FOLDED_STR_LEN = 4096
"""单次折叠结果的长度上限（ADR-511）：模块名 / 成员名 / 键都是短字符串，
超限即不可折叠——既防 ``"a" * 100000`` 式超大分配，也防 ``%`` / ``.format()`` /
f-string 里 ``{:>100000}`` 式宽度规约撑出的超大串。"""


def _fold_const_int(node: ast.AST) -> int | None:
    """整数字面量求值（ADR-511）：``int`` 常量与一元 ``+`` / ``-``，``bool`` 除外。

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
    """格式文本里的数字段是否超过折叠上限（ADR-511）。

    ``%`` 宽度（``"%100000s"``）、``.format()`` / f-string 宽度规约
    （``"{:>100000}"``）会按宽度分配结果串——数字段超过上限时直接判不
    可折叠，不求值。精度段（``".100"``）不撑大结果，但同款数字段一并
    拒掉：宁可保守回落为站点，也不冒险求值。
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
    """静态可折叠字符串表达式求值（ADR-509，扩展形态 ADR-511）。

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


def _resolve_const_key(
    node: ast.AST, const_strings: dict[str, str] | None
) -> str | None:
    """下标键 / getattr 成员名表达式解析为字符串常量值（ADR-504，ADR-501 同款）。

    字符串字面量直接取值；名字在 ``const_strings`` 表内时取其记录值；
    静态可折叠的拼接 / 格式化表达式（ADR-509，扩展形态 ADR-511：``+`` /
    ``*`` / ``%`` / ``.format()`` / f-string）按折叠值取值；其余返回 None（键 / 成员名不可见）。
    """
    return _fold_const_str(node, const_strings)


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


def _is_getattr_func(
    func: ast.AST,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    const_strings: dict[str, str] | None = None,
) -> bool:
    """调用的 func 是否为 ``getattr``（原名 / 别名 / 属性形 / 下标形）。

    覆盖裸 ``getattr``、``from builtins import getattr as g`` /
    ``g = getattr`` / ``g = builtins.getattr`` 后的别名 ``g``，以及
    ``builtins.getattr`` / ``b.getattr``（``b`` 为 builtins 模块别名）
    属性形（ADR-497）。``getattr`` 本身被别名时曾不在口径内，见
    ADR-496 已知局限。属性绑定形态（ADR-498）：``self.g = getattr``
    后 ``self.g(…)`` 同样认（``(基名, "getattr")`` 绑定为
    ``("builtins", "getattr")`` 时）。基名先经基别名表还原为规范基
    （ADR-503：``h = self`` 后 ``h.g(…)`` 与 ``b.getattr``（``b`` 为
    builtins 基别名）同款）。下标绑定形态（ADR-503，ADR-500 同款）：
    ``d["g"] = getattr`` 后 ``d["g"](…)`` 同样认。下标键可经字符串常量表
    解析（ADR-504）：``d[k]``，``k = "g"``，同款。
    嵌套属性基（ADR-514，ADR-513 同款）：``self.obj.g = getattr`` 后
    ``self.obj.g(…)`` / ``self.obj["g"] = getattr`` 后
    ``self.obj["g"](…)`` 同样认——绑定键是（规范基路径，属性名 /
    常量键），``self.obj.g`` 的键是 ``(("self", "obj"), "g")``；
    模块属性形（``builtins.getattr`` / ``b.getattr``）只认单段基路径
    （``self.obj.getattr`` 不是 builtins 属性，除非绑定表命中）。
    模块别名经属性 / 下标持有（ADR-516，ADR-515 同款）：``self.b.getattr``
    / ``d["b"].getattr`` 里基解析为 builtins 模块时认（``self.b =
    builtins`` 后 ``self.b.getattr(...)`` 与裸 ``builtins.getattr`` 同款）；
    基解析为 importlib 时不认。
    下标形 getattr 经模块别名（ADR-517）：``self.b["getattr"]`` /
    ``d["b"]["getattr"]`` / ``builtins["getattr"]`` /
    ``b["getattr"]``（``b`` 为 builtins 别名）里基解析为 builtins 模块
    时认（与属性形同款；下标成员形是 ADR-516 下标成员形的 getattr
    版，同一过近似——模块本身不可下标，运行时即 TypeError，门禁按
    其指代的成员判定）；绑定表命中优先。
    双重嵌套（ADR-505，ADR-501 同款 Call 形递归）：func 本身是一次返回
    getattr 的 getattr 调用（``getattr(self, "g")`` /
    ``getattr(builtins, "getattr")``）时同样认——每层剥掉一层 Call，
    AST 严格变小，递归必终止。
    """
    if isinstance(func, ast.Name):
        return func.id == "getattr" or aliases.get(func.id) == (
            "builtins",
            "getattr",
        )
    if isinstance(func, ast.Attribute) and func.attr == "getattr":
        path = _resolve_attr_path(func.value, base_aliases)
        if path is not None:
            if len(path) == 1:
                if path[0] == "builtins":
                    return True
                if aliases.get(path[0]) == ("builtins",):
                    return True
            if (attr_bindings or {}).get((path, "getattr")) == (
                "builtins",
                "getattr",
            ):
                return True
        # 模块经属性 / 下标持有（ADR-516）：``self.b.getattr`` /
        # ``d["b"].getattr`` 里基解析为 builtins 模块时认；基是
        # importlib 时不认（``importlib.getattr`` 运行时即 AttributeError）。
        return (
            _resolve_module_alias(
                func.value,
                aliases,
                attr_bindings,
                sub_bindings,
                base_aliases,
                const_strings,
            )
            == "builtins"
        )
    if isinstance(func, ast.Attribute):
        # 属性绑定形态（ADR-498）：``self.g`` 本身绑定为 getattr
        # （属性名不叫 getattr，查表判定）；嵌套属性基（ADR-514）：
        # ``self.obj.g`` 按基路径查表。
        path = _resolve_attr_path(func.value, base_aliases)
        if path is None:
            return False
        return (attr_bindings or {}).get((path, func.attr)) == (
            "builtins",
            "getattr",
        )
    if isinstance(func, ast.Subscript):
        # 下标绑定形态（ADR-503）：``d["g"]`` 绑定为 getattr 本身时认；
        # 否则 ``d["g"](…)`` 不是 getattr 调用（ADR-498 的遗留盲区：
        # 旧门禁连站点都不报，本轮补上）。下标键可经字符串常量表解析
        # （ADR-504）：``d[k]``，``k = "g"``，同款；键不可解析时不认。
        # 嵌套属性基（ADR-514）：``self.obj["g"]`` 按基路径查表。
        # 下标形 getattr 经模块别名（ADR-517）：``self.b["getattr"]`` /
        # ``d["b"]["getattr"]`` / ``builtins["getattr"]`` /
        # ``b["getattr"]``（``b`` 为 builtins 别名）里基解析为 builtins
        # 模块时认——与属性形 ``self.b.getattr`` / ``builtins.getattr``
        # 同款；绑定表命中优先（``self.b["getattr"] = getattr`` 绑的是
        # 下标槽，与模块属性形是不同槽，查表在前）。
        key = _resolve_const_key(func.slice, const_strings)
        if key is None:
            return False
        if key == "getattr":
            if (
                _resolve_module_alias(
                    func.value,
                    aliases,
                    attr_bindings,
                    sub_bindings,
                    base_aliases,
                    const_strings,
                )
                == "builtins"
            ):
                return True
            path = _resolve_attr_path(func.value, base_aliases)
            if path is not None and len(path) == 1:
                if path[0] == "builtins":
                    return True
                if aliases.get(path[0]) == ("builtins",):
                    return True
        path = _resolve_attr_path(func.value, base_aliases)
        if path is None:
            return False
        return (sub_bindings or {}).get((path, key)) == (
            "builtins",
            "getattr",
        )
    if isinstance(func, ast.Call):
        # 双重嵌套（ADR-505）：func 本身是一次返回 getattr 的 getattr
        # 调用，剥掉一层 Call 后仍是 getattr 调用即认；``_resolve_getattr_dynamic``
        # 只在成员名是导入函数名时返回种类，成员名是 ``"getattr"`` 本身时
        # 同样返回 ``"getattr"``（见该函数），故此处直接比对返回值。
        return (
            _resolve_getattr_dynamic(
                func, aliases, attr_bindings, base_aliases, sub_bindings, const_strings
            )
            == "getattr"
        )
    return False


def _resolve_getattr_dynamic(
    node: ast.AST,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    const_strings: dict[str, str] | None = None,
) -> str | None:
    """``getattr(<模块>, "<成员>")`` 表达式 -> 动态导入种类；非该形态返回 None。

    认裸 ``getattr``、getattr 别名（``g``，见 ``_is_getattr_func``）
    与 ``builtins.getattr`` / ``b.getattr`` 属性形。模块须是
    ``importlib`` / ``builtins`` 原名或其一元组别名（``il``），成员须是
    ``"import_module"`` / ``"__import__"`` 字符串字面量。返回成员名本身
    （``"import_module"`` / ``"__import__"``）。成员名是 ``"getattr"``
    本身且基是 builtins 原名或其一元组模块别名时返回 ``"getattr"``
    （ADR-505：``getattr(builtins, "getattr")`` 的返回值就是 getattr
    本身，供双重嵌套的 Call 形递归判定；基不是 builtins 时不认）。
    属性绑定形态（ADR-498）：``getattr(self, "im")``（``self.im`` 绑定
    为动态导入）与 ``getattr(self, "g")``（``self.g`` 绑定为 getattr
    本身）同样还原——成员名是属性绑定名时按绑定表判定，不认模块名。
    基名先经基别名表还原为规范基（ADR-503：``getattr(h, "im")``，
    ``h = self``，与 ``getattr(self, "im")`` 同款）。下标绑定形态
    （ADR-503，ADR-500 同款）：``d["g"] = getattr`` 后 ``d["g"](…)``
    同样认。成员名可经字符串常量表解析（ADR-504）：``getattr(importlib, k)``，
    ``k = "import_module"``，与字面量同款；成员名不可解析时不认。
    嵌套属性基（ADR-514，ADR-513 同款）：``getattr(self.obj, "im")``
    （``self.obj.im`` 绑定为动态导入）与 ``getattr(self.obj, "g")``
    （``self.obj.g`` 绑定为 getattr 本身）按基路径查表还原；模块名 /
    builtins 分支只认单段基路径（``getattr(self.obj, "getattr")``
    不是 builtins 属性，除非绑定表命中）。
    模块别名经属性 / 下标持有（ADR-516，ADR-515 同款）：
    ``getattr(self.b, "import_module")`` / ``getattr(d["b"],
    "import_module")`` / ``getattr(self.obj.b, "import_module")``
    里基解析为 importlib / builtins 模块时按成员名返回种类；
    ``getattr(self.b, "getattr")``（``self.b`` 是 builtins 别名）返回
    ``"getattr"``，供双重嵌套的 Call 形递归判定；目标是下标形时
    （``getattr(d["b"], ...)``）基路径不可取，只走模块别名分支。
    模块别名经 getattr 间接取得（ADR-517）：目标本身是一次返回模块
    的 getattr 调用（``getattr(getattr(self, "b"), "import_module")`` /
    ``getattr(getattr(self, "b"), "getattr")``，``self.b`` 是模块别名）
    时，经 ``_resolve_module_alias`` 的 Call 分支还原为模块再按成员
    名返回种类；``getattr(d, "b")``（``d["b"]`` 是下标绑定）不在此列——
    getattr 读的是属性、不是 dict 项，运行时取不到该模块。
    双重嵌套（ADR-505）：``getattr(self, "g")`` / ``getattr(builtins,
    "getattr")`` 返回 getattr 本身后立即调用（``…(importlib,
    "import_module") (…)``），外层经 ``_is_getattr_func`` 的 Call 分支
    还原为 getattr 调用，与单层即时调用形同一规则判定。
    """
    if not isinstance(node, ast.Call):
        return None
    if not _is_getattr_func(
        node.func, aliases, attr_bindings, base_aliases, sub_bindings, const_strings
    ):
        return None
    if len(node.args) < 2:
        return None
    target, member = node.args[0], node.args[1]
    if not isinstance(target, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)):
        return None
    key = _resolve_const_key(member, const_strings)
    if key is None:
        return None
    path = _resolve_attr_path(target, base_aliases)
    if path is not None:
        hit = (attr_bindings or {}).get((path, key))
        if hit is not None:
            if len(hit) == 2 and hit[1] in ("import_module", "__import__"):
                return hit[1]
            if hit == ("builtins", "getattr"):
                return "getattr"
            return None
    module = _resolve_module_alias(
        target, aliases, attr_bindings, sub_bindings, base_aliases, const_strings
    )
    if key == "getattr":
        # 成员名是 getattr 本身（ADR-505）：基是 builtins 原名或其一元组
        # 模块别名时返回 "getattr"——``getattr(builtins, "getattr")`` 的
        # 返回值就是 getattr 本身，供双重嵌套的 Call 形递归判定；基不是
        # builtins（如 ``getattr(importlib, "getattr")``，运行时即
        # AttributeError）不认。嵌套基路径（ADR-514）不在此分支。
        # 模块经属性 / 下标持有（ADR-516）：``getattr(self.b, "getattr")``
        # 里 ``self.b`` 解析为 builtins 模块时同款返回 "getattr"。
        if module == "builtins":
            return "getattr"
        if path is not None and len(path) == 1:
            if path[0] == "builtins":
                return "getattr"
            if aliases.get(path[0]) == ("builtins",):
                return "getattr"
        return None
    if key not in ("import_module", "__import__"):
        return None
    if module is not None:
        return key
    if path is None or len(path) != 1:
        return None
    if path[0] in ("importlib", "builtins"):
        return key
    resolved = aliases.get(path[0])
    if resolved is not None and len(resolved) == 1:
        return key
    return None


def _resolve_dynamic_expr(
    node: ast.AST,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    const_strings: dict[str, str] | None = None,
) -> tuple[str, ...] | None:
    """表达式 -> 其指代的动态导入绑定；不指代动态导入返回 None。

    覆盖：裸 ``import_module`` / ``__import__``（二元组）；已收集的
    别名（原样返回一元组模块别名或二元组成员别名，如链式赋值
    ``im2 = im``）；``importlib.import_module`` / ``il.import_module``
    等属性形（二元组）；``getattr(importlib, "import_module")``
    调用形（二元组，ADR-496）。``getattr`` 本身也按绑定返回
    （``("builtins", "getattr")``，ADR-497）：裸名、已收集的 getattr
    别名、``builtins.getattr`` / ``b.getattr`` 属性形——供
    ``_resolve_getattr_dynamic`` 与赋值绑定（``g = getattr``）还原；
    双重嵌套即时调用形（ADR-505）：``getattr(self, "g")(importlib,
    "import_module")`` / ``getattr(builtins, "getattr")(importlib,
    "import_module")`` 经 Call 分支递归还原为二元组；只取到 getattr
    本身的调用（``getattr(self, "g")(builtins, "getattr")``）返回
    ``("builtins", "getattr")``，不是动态导入。
    ``_resolve_dynamic_call`` 只把 ``import_module`` / ``__import__``
    当动态导入种类，``"getattr"`` 绝不充当边种类。返回元组与
    ``_collect_bindings`` 的绑定格式一致。
    属性 / 下标形态（ADR-498）：``self.im`` / ``holder.im``（基名
    + 属性名在属性绑定表内）与 ``d["im"]``（基名 + 常量键在下标绑
    定表内）按绑定表还原；``getattr(self, "im")``（成员名是属性绑
    定名）经 ``_resolve_getattr_dynamic`` 的属性绑定分支还原。嵌套
    属性基（ADR-514，ADR-513 同款）：``self.obj.im`` / ``mod.holder.im``
    / ``self.obj["im"]`` 按（规范基路径，属性名 / 常量键）查表还原；
    模块属性形（``importlib.import_module`` / ``il.import_module`` /
    ``builtins.getattr``）只认单段基路径。非常量下标键（``d[k]``）
    不在口径内。
    跨基名别名（ADR-503）：属性 / 下标查表前基名先经基别名表还原
    为规范基（``h = self`` 后 ``h.im`` / ``d2 = d`` 后 ``d2["im"]``
    与本体同款）；模块别名下标形（``b = builtins`` 后 ``b["__import__"]`` /
    ``il = importlib`` 后 ``il["import_module"]``）按模块属性形判定。
    字符串常量传播（ADR-504）：下标键是已记录的字符串常量名时按
    记录值查表（``d[k]``，``k = "im"``，与 ``d["im"]`` 同款；模块别名
    下标形 ``b[k]``，``k = "__import__"``，同款）；键不可解析时不认。
    模块别名经属性 / 下标持有（ADR-516，ADR-515 同款）：
    ``self.b.import_module`` / ``d["b"].import_module`` /
    ``self.obj.b.import_module`` / ``self.b.__import__`` 里基解析为
    importlib / builtins 模块时按模块属性形判定（模块由成员名定，与
    单段分支同口径）；``self.b.getattr`` / ``d["b"].getattr`` 里基解析
    为 builtins 模块时返回 ``("builtins", "getattr")``；下标成员形
    ``self.b["import_module"]`` 里基是属性形时同款按模块属性形判定；
    基是下标形（``d["b"]["import_module"]``）不在口径内。
    模块别名经 getattr / 下标间接取得（ADR-517）：``getattr`` 调用返回
    模块时 Call 分支返回一元组模块别名（``g = getattr(self, "b")``
    后 ``g`` 即模块别名，``g.import_module(...)`` 与 ``self.b`` 同款），
    供 ``_resolve_module_alias`` 的 Call 分支还原（``getattr(self, "b")
    .import_module`` / ``getattr(getattr(self, "b"), "import_module")`` /
    ``getattr(self, "b")["import_module"]``）；下标成员形的基放宽为
    属性 / 下标 / 调用形（``d["b"]["import_module"]`` /
    ``im = d["b"]["import_module"]``，基经 ``_resolve_module_alias``
    还原）；下标形 getattr（``self.b["getattr"]`` /
    ``d["b"]["getattr"]`` / ``builtins["getattr"]`` /
    ``b["getattr"]``）里基解析为 builtins 模块时返回
    ``("builtins", "getattr")``。下标在属性路径中间
    （``d["k"].b.import_module``）仍不在口径内。
    """
    attr_bindings = attr_bindings or {}
    sub_bindings = sub_bindings or {}
    if isinstance(node, ast.Name):
        if node.id == "import_module":
            return ("importlib", "import_module")
        if node.id == "__import__":
            return ("builtins", "__import__")
        if node.id == "getattr":
            return ("builtins", "getattr")
        return aliases.get(node.id)
    if isinstance(node, ast.Attribute):
        path = _resolve_attr_path(node.value, base_aliases)
        if path is not None:
            hit = attr_bindings.get((path, node.attr))
            if hit is not None:
                return hit
        if node.attr == "getattr":
            if path is None or len(path) != 1:
                # 模块经属性 / 下标持有（ADR-516）：``self.b.getattr`` /
                # ``d["b"].getattr`` 里基解析为 builtins 模块时认。
                if (
                    _resolve_module_alias(
                        node.value,
                        aliases,
                        attr_bindings,
                        sub_bindings,
                        base_aliases,
                        const_strings,
                    )
                    == "builtins"
                ):
                    return ("builtins", "getattr")
                return None
            if path[0] == "builtins":
                return ("builtins", "getattr")
            resolved = aliases.get(path[0])
            if resolved == ("builtins",):
                return ("builtins", "getattr")
            return None
        if node.attr not in ("import_module", "__import__"):
            return None
        # 模块经属性 / 下标持有（ADR-516）：``self.b.import_module`` /
        # ``d["b"].import_module`` / ``self.obj.b.import_module`` 里基解析
        # 为 importlib / builtins 模块时按模块属性形判定（模块由成员名定，
        # 与单段分支同口径）。
        module = _resolve_module_alias(
            node.value,
            aliases,
            attr_bindings,
            sub_bindings,
            base_aliases,
            const_strings,
        )
        if module is not None:
            return (
                "importlib" if node.attr == "import_module" else "builtins",
                node.attr,
            )
        if path is None or len(path) != 1:
            return None
        if path[0] in ("importlib", "builtins"):
            module = "importlib" if node.attr == "import_module" else "builtins"
            return (module, node.attr)
        resolved = aliases.get(path[0])
        if resolved is not None and len(resolved) == 1:
            module = "importlib" if node.attr == "import_module" else "builtins"
            return (module, node.attr)
        return None
    if isinstance(node, ast.Subscript):
        key = _resolve_const_key(node.slice, const_strings)
        if key is None:
            return None
        path = _resolve_attr_path(node.value, base_aliases)
        if path is not None:
            hit = sub_bindings.get((path, key))
            if hit is not None:
                return hit
            # 模块别名下标形（ADR-503）：基名还原后是 importlib /
            # builtins 原名或其一元组模块别名，且键是对应的导入函数
            # 名时，按模块属性形判定（边规则，旧为站点违规）。键可经
            # 字符串常量表解析（ADR-504）：``b[k]``，``k = "__import__"``，同款。
            # 只认单段基路径（ADR-514）：``self.obj["__import__"]`` 不是
            # 模块属性形，除非绑定表命中。
            if key in ("import_module", "__import__") and len(path) == 1:
                module: str | None = None
                if path[0] in ("importlib", "builtins"):
                    module = "importlib" if key == "import_module" else "builtins"
                else:
                    resolved = aliases.get(path[0])
                    if resolved is not None and len(resolved) == 1:
                        module = "importlib" if key == "import_module" else "builtins"
                if module is not None:
                    return (module, key)
        # 模块经属性 / 下标持有（ADR-516）与间接取得（ADR-517）：
        # ``self.b["import_module"]`` 里基是属性形、``d["b"]["import_module"]``
        # 里基是下标形、``getattr(self, "b")["import_module"]`` 里基是调用形
        # 时，基经 ``_resolve_module_alias`` 解析为 importlib / builtins
        # 模块后按模块属性形判定（模块由成员名定，与单段分支同口径）。
        if key in ("import_module", "__import__"):
            module = _resolve_module_alias(
                node.value,
                aliases,
                attr_bindings,
                sub_bindings,
                base_aliases,
                const_strings,
            )
            if module is not None:
                return (
                    "importlib" if key == "import_module" else "builtins",
                    key,
                )
        # 下标形 getattr（ADR-517）：``self.b["getattr"]`` /
        # ``d["b"]["getattr"]`` 里基解析为 builtins 模块时返回
        # ``("builtins", "getattr")``；单段基是 builtins 原名或其一元组
        # 别名时（``builtins["getattr"]`` / ``b["getattr"]``）同款——
        # 与属性形 ``builtins.getattr`` / ``b.getattr`` 同口径。
        if key == "getattr":
            module = _resolve_module_alias(
                node.value,
                aliases,
                attr_bindings,
                sub_bindings,
                base_aliases,
                const_strings,
            )
            if module == "builtins":
                return ("builtins", "getattr")
            if path is not None and len(path) == 1:
                if path[0] == "builtins":
                    return ("builtins", "getattr")
                resolved = aliases.get(path[0])
                if resolved == ("builtins",):
                    return ("builtins", "getattr")
        return None
    if isinstance(node, ast.Call):
        kind = _resolve_getattr_dynamic(
            node, aliases, attr_bindings, base_aliases, sub_bindings, const_strings
        )
        if kind is not None:
            module = "importlib" if kind == "import_module" else "builtins"
            return (module, kind)
        # 模块别名经 getattr 间接取得（ADR-517）：``getattr(self, "b")``
        # 返回模块本身时返回一元组模块别名（``g = getattr(self, "b")``
        # 后 ``g`` 即模块别名），供 ``_resolve_module_alias`` 的 Call
        # 分支与名字绑定还原；``("builtins", "getattr")`` 二元组仍由上
        # 一分支返回，不经此处。
        module = _resolve_getattr_module(
            node, aliases, attr_bindings, base_aliases, sub_bindings, const_strings
        )
        if module is not None:
            return (module,)
        return None
    return None


class _DynamicImportAliasCollector(ast.NodeVisitor):
    """按源码顺序收集文件内 importlib / builtins 的绑定（ADR-495/496/497/498/503/504/514）。

    导入绑定与赋值绑定走同一趟顺序遍历：导入在前、赋值在后是常见
    形状，后绑覆盖先绑；赋值右值不是动态导入时清除同名绑定（重绑
    为非导入值后不再按动态导入判定，如 ``im = lambda s: None``）。
    赋值只认单名目标（``x = ...`` / ``x: T = ...`` / 多目标
    ``a = b = ...`` 逐个登记）；解包、属性、下标目标不在口径内。
    赋值目标除单名外还认解包（元组 / 列表目标按右值元组 / 列表逐项
    绑定，长度不等时清空目标内全部名字；含一个星号时前段从左对齐、
    后段从右对齐、星号本身清空，ADR-497）、``for``
    目标（可迭代对象是元组 / 列表字面量时按位置绑定，否则清空）、
    ``with … as`` 目标（上下文表达式可还原时绑定，否则清空）与海象
    绑定（``(im := importlib.import_module)``，ADR-497）。属性 /
    下标目标（ADR-498）：``self.im = …`` / ``holder.im = …`` 按
    （基名，属性名）建表，``d["im"] = …`` 按（基名，常量键）建表；
    调用形 ``self.im(…)`` / ``d["im"](…)`` 按表还原，链式
    ``im2 = self.im`` 经名字绑定还原，``getattr(self, "im")(…)``
    经属性绑定还原。基名本身被重绑时清掉该基的全部属性 / 下标绑
    定；属性 / 下标被重绑为非导入值时只清该键；下标键非常量时清掉
    该基的全部下标绑定。嵌套属性基（ADR-514，ADR-513 同款）：
    ``self.obj.im = …`` / ``mod.holder.im = …`` 按（规范基路径，
    属性名 / 常量键）建表，路径上的对象被重绑时其路径之下的深层
    绑定全部失效，根名本身被重绑时清掉以该名为根的全部路径。
    ``getattr`` 本身也按绑定收集（``("builtins", "getattr")``，导入 /
    赋值同款），供 getattr 形态还原（ADR-497）；``self.g = getattr``
    同样进属性绑定表（ADR-498）。
    跨基名别名（ADR-503）：简单赋值 ``h = self`` 把 ``h`` 记为
    ``self`` 的基别名（``base_aliases``），属性 / 下标绑定与调用
    一律按规范基名查表；基名被重绑且重绑前已有含义时清掉指向该名
    的别名（``_had_binding`` / ``_drop_aliases_to``，ADR-502 同款），
    名下无含义时指向它的别名是先登记的正向引用、保留；函数 / 类名
    与函数 / Lambda 参数进 ``bound_names``（方法内 ``self`` 被重绑
    即按“已有含义”处理）。
    字符串常量传播（ADR-504，ADR-501 同款）：简单赋值字符串字面量
    （``k = "import_module"``）把 ``k`` 记入 ``const_strings``，下标键 /
    getattr 成员名是该名字时按记录值判定；重绑为别的字符串 / 非字符串
    / ``del`` 时清除记录。名字链（ADR-507）：右值是已记录的字符串
    常量名时按快照语义抄录当前值（``j = k``；多级链逐级抄录；源名
    后续重绑 / ``del`` 不影响已抄录的值；先用后定不传播）；拼接 /
    格式化折叠（ADR-509，扩展形态 ADR-511：字符串重复 / ``%`` 字典映射 /
    ``.format()`` 关键字实参 / 转换与格式规约）：右值是静态可折叠字符串表达式（``+`` /
    ``%`` / ``.format()`` / f-string）时记折叠值，内联在首参 / 下标键 /
    成员名处的同款表达式同样按折叠值判定。解包 /
    ``for`` / ``with`` / 海象 / 带注解赋值目标走同一条
    ``_bind_assignment`` / ``_clear_target`` funnel，同样记 / 清常量。
    """

    def __init__(self) -> None:
        self.aliases: dict[str, tuple[str, ...]] = {}
        # 属性绑定：（规范基路径，属性名）-> 动态导入绑定（ADR-498；
        # ADR-514：基路径是根名经基别名还原后的点分链，``self.obj.im``
        # 的键是 ``(("self", "obj"), "im")``，单层仍是 ``(("self",), "im")``）。
        self.attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] = {}
        # 下标绑定：（规范基路径，常量键）-> 动态导入绑定（ADR-498；
        # ADR-514 同款基路径）。
        self.sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] = {}
        # 基别名：别名 -> 规范基名（ADR-503）。
        self.base_aliases: dict[str, str] = {}
        # 本文件内曾被绑定过的名字（ADR-503）。
        self.bound_names: set[str] = set()
        # 字符串常量：名字 -> 简单赋值绑定的字符串常量值（ADR-504）。
        self.const_strings: dict[str, str] = {}

    def visit_Import(self, node: ast.Import) -> None:
        for name in node.names:
            self.bound_names.add(name.asname or name.name.split(".")[0])
            if name.name in ("importlib", "builtins"):
                self.aliases[name.asname or name.name] = (name.name,)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module in ("importlib", "builtins"):
            for name in node.names:
                if name.name == "*":
                    continue
                self.bound_names.add(name.asname or name.name)
                if node.module == "importlib" and name.name == "import_module":
                    self.aliases[name.asname or name.name] = (
                        "importlib",
                        "import_module",
                    )
                elif node.module == "builtins" and name.name == "__import__":
                    self.aliases[name.asname or name.name] = (
                        "builtins",
                        "__import__",
                    )
                elif node.module == "builtins" and name.name == "getattr":
                    self.aliases[name.asname or name.name] = (
                        "builtins",
                        "getattr",
                    )
        else:
            for name in node.names:
                if name.name != "*":
                    self.bound_names.add(name.asname or name.name)
        self.generic_visit(node)

    def _drop_base_bindings(self, name: str) -> None:
        """清掉以 ``name`` 为根的全部属性 / 下标绑定（基名本身被重绑）。

        根名是基路径的首段：``self`` 被重绑时 ``self.obj.im`` 等嵌套
        路径下的绑定同样失效（ADR-514，ADR-513 同款）。
        """
        for key in [k for k in self.attr_bindings if k[0][0] == name]:
            del self.attr_bindings[key]
        for key in [k for k in self.sub_bindings if k[0][0] == name]:
            del self.sub_bindings[key]

    def _drop_nested_bindings(self, path: tuple[str, ...]) -> None:
        """清掉基路径在 ``path`` 之下（含 ``path`` 本身）的全部属性 /
        下标绑定（ADR-514，ADR-513 同款：路径上的对象被重绑）。

        ``self.obj`` 被重绑时 ``self.obj.im``（基路径 ``("self",
        "obj")``）与更深的 ``self.obj.im.sub``（基路径 ``("self",
        "obj", "im")``）全部失效；调用方在绑定（``path`` 去掉末段，
        末段属性名）之后调本方法。
        """
        for key in [k for k in self.attr_bindings if k[0][: len(path)] == path]:
            del self.attr_bindings[key]
        for key in [k for k in self.sub_bindings if k[0][: len(path)] == path]:
            del self.sub_bindings[key]

    def _drop_sub_bindings(self, path: tuple[str, ...]) -> None:
        """清掉基路径恰为 ``path`` 的全部下标绑定（下标键非常量，键不可见）。

        只清该路径本身：``self.obj[k] = ...``（``k`` 非常量）不影响
        ``self.obj.im`` 等属性绑定与更深路径下的下标绑定（ADR-514，
        ADR-513 同款）。
        """
        for key in [k for k in self.sub_bindings if k[0] == path]:
            del self.sub_bindings[key]

    def _had_binding(self, name: str) -> bool:
        """``name`` 在当前表里是否已有可观察的含义（ADR-503，ADR-502 同款）。

        曾被绑定过（``bound_names``：赋值目标 / 函数 / 类名 / 导入
        绑定 / 函数 / Lambda 参数）或别名 / 名下属性 / 下标绑定任一
        在即算有。重绑时只在“已有含义”时清掉指向该名的别名：名下无
        含义时，指向它的别名可能是先登记的正向引用（``h2 = h`` 先于
        ``h = self``），本次重绑正是该名第一次获得含义，别名链应继
        续经它还原（见 ``_bind_assignment``）。
        """
        return (
            name in self.bound_names
            or name in self.aliases
            or name in self.base_aliases
            or any(k[0][0] == name for k in self.attr_bindings)
            or any(k[0][0] == name for k in self.sub_bindings)
        )

    def _drop_aliases_to(self, name: str) -> None:
        """清掉指向 ``name`` 的基别名（ADR-503：该名被重绑且重绑前
        已有含义，旧体上的属性 / 下标绑定已随 ``_drop_base_bindings``
        失效，别名再指向它会把旧对象错认成新对象）。调用方须先用
        ``_had_binding`` 判断——名下无含义时不调（正向引用保留）。"""
        for alias in [a for a, target in self.base_aliases.items() if target == name]:
            del self.base_aliases[alias]

    def _clear_name(self, name: str) -> None:
        """清除 ``name`` 的全部绑定（ADR-503：函数 / 类定义同名遮蔽，
        ADR-502 同款）。

        名字绑定清除 + 基别名清除 + 基名重绑语义（清掉该基的全部
        属性 / 下标绑定；重绑前已有含义时清掉指向该名的别名）+ 记入
        ``bound_names``。字符串常量记录同样清除（ADR-504）。
        """
        had = self._had_binding(name)
        self.aliases.pop(name, None)
        self.const_strings.pop(name, None)
        self.base_aliases.pop(name, None)
        self._drop_base_bindings(name)
        if had:
            self._drop_aliases_to(name)
        self.bound_names.add(name)

    def _bind_assignment(self, name: str, value: ast.AST) -> None:
        # 重绑前先记该名是否已有含义（更新会改写各表，之后再判就晚了）。
        had = self._had_binding(name)
        binding = _resolve_dynamic_expr(
            value,
            self.aliases,
            self.attr_bindings,
            self.sub_bindings,
            self.base_aliases,
            self.const_strings,
        )
        # 字符串常量传播（ADR-504，ADR-501 同款；ADR-507 补名字链；ADR-509
        # 补拼接 / 格式化折叠；ADR-511 补扩展形态——重复 / % 字典映射 /
        # .format() 关键字实参 / 转换与格式规约）：右值静态可折叠为字符串时记录折叠值
        # （字面量直接记；名字链 ``j = k`` 按快照语义抄录源名的当前值，
        # 多级链逐级抄录；拼接 / 格式化 ``k = "a" + "b"`` /
        # ``k = "%s" % "x"`` / ``k = "{}.{}".format("a", "b")`` /
        # ``k = f"{base}.x"`` 同款记折叠值；源名后续重绑 / ``del`` 不影响
        # 已抄录 / 已折叠的值；先用后定不传播——全文件单趟近似，见
        # ADR-504）。其余右值（非字符串常量 / 不可折叠）清除该名字的
        # 常量记录。右值解析在前、常量登记在后——右值里的 ``d[k]`` 按旧
        # 表解析，不受本次赋值影响。
        folded = _fold_const_str(value, self.const_strings)
        if folded is not None:
            self.const_strings[name] = folded
        else:
            self.const_strings.pop(name, None)
        if binding is not None:
            self.aliases[name] = binding
            self.base_aliases.pop(name, None)
        else:
            self.aliases.pop(name, None)
            # 跨基名别名（ADR-503）：右值是单名时记基别名（``h = self`` /
            # ``h2 = h`` / ``d2 = d``）；右值不是单名（属性 / 调用 /
            # 字面量）时清除该名的旧别名。规范基在记录时现算一次、
            # 使用时再跟链还原，别名登记顺序不影响调用判定（``h2 = h``
            # 先于 ``h = self`` 同样还原到 ``self``）。
            if isinstance(value, ast.Name):
                canonical = _resolve_base(value.id, self.base_aliases)
                if canonical != name:
                    self.base_aliases[name] = canonical
                else:
                    self.base_aliases.pop(name, None)
            else:
                self.base_aliases.pop(name, None)
        # 基名本身被重绑：旧对象上的属性 / 下标绑定全部失效；重绑
        # 前已有含义时，指向该名的别名同样失效（见 ``_had_binding``）。
        self._drop_base_bindings(name)
        if had:
            self._drop_aliases_to(name)
        # 该名自此有含义：后续重绑即按“已有含义”处理；参数名同样
        # 由此集覆盖（见 ``visit_FunctionDef`` / ``visit_Lambda``）。
        self.bound_names.add(name)

    def _bind_attribute_target(self, target: ast.Attribute, value: ast.AST) -> None:
        """属性目标 ``<基名>.<属性> = <右值>`` 的绑定（ADR-498）。

        基是单名（``self`` / ``holder``）或点分属性链（``self.obj`` /
        ``mod.holder``，ADR-514，ADR-513 同款；根名先经基别名表还原
        为规范基，ADR-503：``h = self`` 后 ``h.obj.im = …`` 落在
        ``self.obj`` 名下）；下标 / 调用等其余形态的基不在口径内。
        右值可还原为动态导入时登记（规范基路径，属性名），否则只清该键；
        该属性被重绑后，其路径之下的深层绑定全部失效（ADR-514：
        ``self.obj.im = print`` 之后 ``self.obj.im.sub`` 不再指旧对象）。
        """
        if not isinstance(target.value, (ast.Name, ast.Attribute)):
            return
        path = _resolve_attr_path(target.value, self.base_aliases)
        if path is None:
            return
        key = (path, target.attr)
        binding = _resolve_dynamic_expr(
            value,
            self.aliases,
            self.attr_bindings,
            self.sub_bindings,
            self.base_aliases,
            self.const_strings,
        )
        if binding is not None:
            self.attr_bindings[key] = binding
        else:
            self.attr_bindings.pop(key, None)
        self._drop_nested_bindings(path + (target.attr,))

    def _bind_subscript_target(self, target: ast.Subscript, value: ast.AST) -> None:
        """下标目标 ``<基名>["<键>"] = <右值>`` 的绑定（ADR-498）。

        基是单名或点分属性链（``self.obj``，ADR-514，ADR-513 同款；
        根名先经基别名表还原为规范基，ADR-503：``d2 = d`` 后
        ``d2["im"] = …`` 落在 ``d`` 名下）、键须是字符串常量（或已记录
        的字符串常量名，ADR-504：``k = "im"`` 后 ``d[k] =
        importlib.import_module`` 按 ``d["im"]`` 登记）；键非常量且
        不可解析时该基路径的下标绑定全部失效（键不可见，沿用重绑清除
        口径）。右值可还原为动态导入时登记（规范基路径，键），否则只清该键。
        """
        if not isinstance(target.value, (ast.Name, ast.Attribute)):
            return
        path = _resolve_attr_path(target.value, self.base_aliases)
        if path is None:
            return
        key_value = _resolve_const_key(target.slice, self.const_strings)
        if key_value is None:
            self._drop_sub_bindings(path)
            return
        key = (path, key_value)
        binding = _resolve_dynamic_expr(
            value,
            self.aliases,
            self.attr_bindings,
            self.sub_bindings,
            self.base_aliases,
            self.const_strings,
        )
        if binding is not None:
            self.sub_bindings[key] = binding
        else:
            self.sub_bindings.pop(key, None)

    def _clear_target(self, target: ast.AST) -> None:
        """清空目标内全部名字绑定（重绑为不可判定值，同款 _bind_assignment 的清除分支）。

        单名目标按 ``_clear_name`` 清除（名字绑定 + 基别名 + 该基的
        全部属性 / 下标绑定；重绑前已有含义时清掉指向该名的别名）；
        属性 / 下标目标只清该键（基名先还原为规范基，不碰同基的其
        他键）；元组 / 列表 / 星号目标逐项递归。旧实现用 ``ast.walk``
        会把属性目标的基名（如 ``self``）当成被绑定的名字而清掉整
        基——新实现按目标形态精确清除。
        """
        if isinstance(target, ast.Name):
            self._clear_name(target.id)
        elif isinstance(target, ast.Attribute):
            if isinstance(target.value, (ast.Name, ast.Attribute)):
                path = _resolve_attr_path(target.value, self.base_aliases)
                if path is not None:
                    self.attr_bindings.pop((path, target.attr), None)
                    self._drop_nested_bindings(path + (target.attr,))
        elif isinstance(target, ast.Subscript):
            if isinstance(target.value, (ast.Name, ast.Attribute)):
                path = _resolve_attr_path(target.value, self.base_aliases)
                if path is None:
                    return
                key = _resolve_const_key(target.slice, self.const_strings)
                if key is not None:
                    self.sub_bindings.pop((path, key), None)
                else:
                    self._drop_sub_bindings(path)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._clear_target(elt)
        elif isinstance(target, ast.Starred):
            self._clear_target(target.value)
        # 其余目标形态：不在口径内。

    def _bind_target(self, target: ast.AST, value: ast.AST) -> None:
        """赋值目标 <- 右值表达式的绑定（ADR-497）。

        单名目标按右值还原绑定；元组 / 列表目标在右值是等长元组 /
        列表字面量时逐项递归绑定（嵌套解包同款），否则清空目标内
        全部名字；含一个星号目标时前段从左对齐、后段从右对齐、星号
        本身清空（星号绑到中间一段列表，不可还原为动态导入）；属性 /
        下标目标按（基名，属性名 / 常量键）建表（ADR-498），嵌套属
        性基与非常量下标键按清除口径处理。
        """
        if isinstance(target, ast.Name):
            self._bind_assignment(target.id, value)
        elif isinstance(target, ast.Attribute):
            self._bind_attribute_target(target, value)
        elif isinstance(target, ast.Subscript):
            self._bind_subscript_target(target, value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            starred = [
                i for i, elt in enumerate(target.elts) if isinstance(elt, ast.Starred)
            ]
            if not isinstance(value, (ast.Tuple, ast.List)):
                self._clear_target(target)
            elif len(starred) == 1:
                s = starred[0]
                n_after = len(target.elts) - s - 1
                if len(value.elts) < len(target.elts) - 1:
                    self._clear_target(target)
                else:
                    for elt_t, elt_v in zip(target.elts[:s], value.elts[:s]):
                        self._bind_target(elt_t, elt_v)
                    self._clear_target(target.elts[s])
                    tail = value.elts[len(value.elts) - n_after :] if n_after else []
                    for elt_t, elt_v in zip(target.elts[s + 1 :], tail):
                        self._bind_target(elt_t, elt_v)
            elif not starred and len(value.elts) == len(target.elts):
                for elt_target, elt_value in zip(target.elts, value.elts):
                    self._bind_target(elt_target, elt_value)
            else:
                self._clear_target(target)
        elif isinstance(target, ast.Starred):
            self._clear_target(target)
        # 其余目标形态：不在口径内。

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._bind_target(target, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self._bind_target(node.target, node.value)
        self.generic_visit(node)

    def _bind_for_target(self, target: ast.AST, iter_node: ast.AST) -> None:
        """``for <目标> in <可迭代对象>`` 的绑定（ADR-497）。

        可迭代对象是元组 / 列表字面量时按位置绑定：单名目标只认
        单元素可迭代对象（元素即一次迭代值）；元组 / 列表目标在
        每个元素都是等长元组 / 列表字面量时按首个元素逐项绑定（复用
        ``_bind_target`` 的解包规则，含星号对齐）；其余形态清空目标
        内全部名字（元素不可见，沿用重绑清除口径）。属性 / 下标目标
        （``for self.im in [importlib.import_module]:``，ADR-498）
        与单名目标同款：单元素字面量时绑定，否则只清该键。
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
        ):
            if all(
                isinstance(elt, (ast.Tuple, ast.List))
                and len(elt.elts) == len(target.elts)
                for elt in iter_node.elts
            ):
                self._bind_target(target, iter_node.elts[0])
            else:
                self._clear_target(target)
        else:
            self._clear_target(target)

    def visit_For(self, node: ast.For) -> None:
        self._bind_for_target(node.target, node.iter)
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self._bind_for_target(node.target, node.iter)
        self.generic_visit(node)

    def _bind_with_item(self, item: ast.withitem) -> None:
        """``with <上下文> as <目标>`` 的绑定（ADR-497）。

        目标是单名时按上下文表达式还原绑定；元组 / 列表目标在上下
        文是等长元组 / 列表字面量时逐项绑定；其余形态清空目标内
        全部名字。无 ``as`` 目标时无绑定。属性 / 下标目标
        （``with importlib.import_module as self.im:``，ADR-498）
        与单名目标同款。
        """
        if item.optional_vars is None:
            return
        self._bind_target(item.optional_vars, item.context_expr)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            self._bind_with_item(item)
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        for item in node.items:
            self._bind_with_item(item)
        self.generic_visit(node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self._bind_assignment(node.target.id, node.value)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        # 同名函数定义遮蔽动态导入别名（ADR-503，ADR-502 同款）；
        # 参数名自此有含义：方法内 ``self`` 被重绑即按“已有含义”处理
        # （``h = self`` 的旧别名随 ``self = other`` 失效）。
        self._clear_name(node.name)
        for arg in _arg_names(node.args):
            self.bound_names.add(arg)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for arg in _arg_names(node.args):
            self.bound_names.add(arg)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._clear_name(node.name)
        self.generic_visit(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            self._clear_target(target)
        self.generic_visit(node)


@dataclass
class _Bindings:
    """一次收集的全部动态导入绑定（ADR-495/496/497/498/503/504/514）。

    ``aliases``：名字 -> 规范形态（模块别名一元组 / 成员别名二元组）；
    ``attr_bindings``：（规范基路径，属性名）-> 绑定（ADR-498；
    ADR-514：``self.obj.im`` 的键是 ``(("self", "obj"), "im")``，
    单层仍是 ``(("self",), "im")``）；值为一元组的条目即经属性持有
    的模块别名（ADR-516：``self.b = importlib`` 的值是
    ``("importlib",)``，读取侧经 ``_resolve_module_alias`` 还原为模块）；
    ``sub_bindings``：（规范基路径，常量键）-> 绑定（ADR-498；
    ADR-514 同款基路径；ADR-516 同款一元组模块别名值）。
    ``base_aliases``：基别名 -> 规范基名（ADR-503：``h = self`` 后
    ``h`` 的规范基是 ``self``；属性 / 下标绑定与调用一律按规范基
    名查表；重绑时清除以该名为键与以该名为目标的别名）。
    ``bound_names``：本文件内曾被绑定过的名字（赋值 / 解包 / for /
    with / 海象目标、函数 / 类名、导入绑定、函数 / Lambda 参数，
    ADR-503）：重绑前据此判断该名是否已有含义——已有含义时清掉
    指向它的别名，首次绑定时保留先登记的正向引用。
    ``const_strings``：名字 -> 简单赋值绑定的字符串常量值（ADR-504，
    ADR-501 同款）：``k = "import_module"`` 后 ``d[k]`` /
    ``getattr(importlib, k)`` 按 ``"import_module"`` 判定；名字链
    （ADR-507）与拼接 / 格式化折叠（ADR-509）同款登记；重绑为别的
    字符串 / 非字符串 / ``del`` 时清除。
    """

    aliases: dict[str, tuple[str, ...]]
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]]
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]]
    base_aliases: dict[str, str]
    bound_names: set[str]
    const_strings: dict[str, str]


def _collect_bindings(tree: ast.AST) -> _Bindings:
    """收集文件内 importlib / builtins 的全部绑定（ADR-495/496/497/498/503/504/514）。

    名字绑定口径：模块别名记一元组（``("importlib",)``），成员别名记
    二元组（``("importlib", "import_module")``），无 ``as`` 的导入也
    登记（名字即模块/成员本身）。除导入别名外，赋值绑定也登记
    （``im = importlib.import_module`` / 链式 ``im2 = im`` /
    ``im = getattr(importlib, "import_module")``，ADR-496；解包赋值 /
    ``for`` 目标 / ``with … as`` 目标 / 海象绑定，ADR-497）；另加
    属性绑定（``self.im = …``，基名 + 属性名）与下标绑定
    （``d["im"] = …``，基名 + 常量键），ADR-498；嵌套属性基
    （``self.obj.im = …``，规范基路径 + 属性名 / 常量键），ADR-514；
    另加基别名
    （``h = self``，别名 -> 规范基名）与 ``bound_names``（曾被绑定
    过的名字），ADR-503；另加字符串常量（``k = "import_module"``，
    名字 -> 字符串常量值），ADR-504。收集按源码顺序进行，同名后绑覆盖先绑、
    重绑非导入值清除绑定；基名本身被重绑时清掉该基的全部属性 /
    下标绑定；路径上的对象被重绑时其路径之下的深层绑定全部失效
    （ADR-514）。``getattr`` 本身也登记为
    ``("builtins", "getattr")``（导入 / 赋值 / 属性形
    ``builtins.getattr``，ADR-497；属性形 ``self.g = getattr``，
    ADR-498），仅供 getattr 形态还原，不充当动态导入边种类。局部同
    名变量遮蔽别名时仍按别名判定——与门禁其余名字口径一致（裸
    ``import_module`` 同样不区分局部定义），见 ADR-495 已知局限。
    只收 ``importlib`` 与 ``builtins``：其余模块的同名方法不在动态
    导入口径内（``foo.import_module`` 见下）。
    """
    collector = _DynamicImportAliasCollector()
    collector.visit(tree)
    return _Bindings(
        aliases=collector.aliases,
        attr_bindings=collector.attr_bindings,
        sub_bindings=collector.sub_bindings,
        base_aliases=collector.base_aliases,
        bound_names=collector.bound_names,
        const_strings=collector.const_strings,
    )


def _resolve_dynamic_call(
    node: ast.Call,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    const_strings: dict[str, str] | None = None,
) -> str | None:
    """调用节点 -> 动态导入种类（``"import_module"`` / ``"__import__"``），非动态导入返回 None。

    覆盖裸调用、``importlib`` / ``builtins`` 原名调用、别名还原后
    的调用（``im(...)`` / ``il.import_module(...)`` / ``b.__import__(...)`` /
    ``bi(...)``，ADR-495），以及赋值别名调用（``im(...)``，其中
    ``im = importlib.import_module``，ADR-496）与
    ``getattr(importlib, "import_module")(...)`` 直接调用形
    （ADR-496），以及解包 / ``for`` / ``with`` / 海象绑定后的别名调用
    与 getattr 别名调用形（``g(importlib, "import_module")(...)``，
    ADR-497），以及属性 / 下标绑定后的调用（``self.im(...)`` /
    ``d["im"](...)`` / ``getattr(self, "im")(...)`` /
    ``self.g(importlib, "import_module")(...)``，ADR-498），以及跨基
    名别名还原后的调用（``h = self`` 后 ``h.im(...)`` /
    ``d2 = d`` 后 ``d2["im"](...)`` / ``getattr(h, "im")(...)`` /
    ``h.g(importlib, "import_module")(...)``，ADR-503），以及字符串常量
    传播后的调用（``k = "import_module"`` 后 ``getattr(importlib, k)(...)`` /
    ``d[k](...)``（``d["im"]`` 已绑）/ ``b[k](...)``（模块别名下标形），
    ADR-504），以及双重嵌套 getattr 即时调用形（``getattr(self, "g")
    (importlib, "import_module")(...)`` / ``getattr(builtins, "getattr")
    (importlib, "import_module")(...)``，ADR-505，ADR-501 同款 Call 形递归），以及模块别名经属性 /
    下标持有后的调用（``self.b = importlib`` 后 ``self.b.import_module(...)`` /
    ``d["b"] = importlib`` 后 ``d["b"].import_module(...)`` /
    ``self.b["import_module"] (...)`` / ``getattr(self.b, "import_module")(...)`` /
    ``self.b.getattr(importlib, "import_module")(...)``，ADR-516），以及模块别名经 getattr /
    下标间接取得后的调用（``getattr(self, "b").import_module(...)`` /
    ``getattr(getattr(self, "b"), "import_module")(...)`` /
    ``d["b"]["import_module"] (...)`` /
    ``self.b["getattr"](importlib, "import_module")(...)``，ADR-517）。未解析的
    属性形（``foo.import_module(...)``，``foo`` 不是 importlib /
    builtins 及其别名）返回 None——目标不可判定，由站点检查按
    “未解析形态”收口，不由边规则判定。``getattr`` 本身的绑定
    （``("builtins", "getattr")``）绝不充当边种类。
    """
    binding = _resolve_dynamic_expr(
        node.func, aliases, attr_bindings, sub_bindings, base_aliases, const_strings
    )
    if (
        binding is not None
        and len(binding) == 2
        and binding[1] in ("import_module", "__import__")
    ):
        return binding[1]
    return None


def _dynamic_import_literal(
    node: ast.Call,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    const_strings: dict[str, str] | None = None,
) -> str | None:
    """动态导入调用的首参字符串常量值；非动态导入 / 首参不可见返回 None。

    首参是字符串字面量直接取值，是常量表内的名字时取其记录值
    （ADR-506：``mod = "backend.integration.x"`` 后 ``import_module(mod)``
    按解析值走边规则）；其余（参数、调用结果、关键字形）返回 None。

    覆盖 ``importlib.import_module("...")``、裸 ``import_module("...")``、
    内置 ``__import__("...")``，以及别名还原后的同款调用（ADR-495）、
    赋值别名调用（``im = importlib.import_module`` 后 ``im("...")``，
    ADR-496）与 ``getattr(importlib, "import_module")("...")``
    （ADR-496），以及解包 / ``for`` / ``with`` / 海象绑定后的别名调用
    与 getattr 别名调用形（ADR-497），以及属性 / 下标绑定后的调用
    （``self.im("...")`` / ``d["im"]("...")`` /
    ``getattr(self, "im")("...")``，ADR-498），以及跨基名别名还原
    后的调用（``h = self`` 后 ``h.im("...")`` / ``d2 = d`` 后
    ``d2["im"]("...")`` / ``getattr(h, "im")("...")``，ADR-503），以及
    字符串常量传播后的调用（``k = "import_module"`` 后
    ``getattr(importlib, k)("...")`` / ``d[k]("...")``，ADR-504），以及
    双重嵌套 getattr 即时调用形（``getattr(self, "g")(importlib,
    "import_module")("...")`` / ``getattr(builtins, "getattr")(importlib,
    "import_module")("...")``，ADR-505），以及首参经常量传播后的调用
    （``mod = "backend.integration.x"`` 后 ``import_module(mod)`` /
    ``__import__(mod)`` / 别名 / getattr / 下标 / 双重嵌套形，ADR-506），以及模块别名经属性 /
    下标持有后的调用（``self.b = importlib`` 后 ``self.b.import_module("...")`` /
    ``d["b"] = importlib`` 后 ``d["b"].import_module("...")`` /
    ``self.b["import_module"]("...")`` / ``getattr(self.b, "import_module")("...")`` /
    ``self.b.getattr(importlib, "import_module")("...")``，ADR-516），以及模块别名经 getattr /
    下标间接取得后的调用（``getattr(self, "b").import_module("...")`` /
    ``d["b"]["import_module"]("...")`` /
    ``self.b["getattr"](importlib, "import_module")("...")``，ADR-517）。
    不在常量表内的变量名参数不拦截：沙箱 runner 的受限 ``__import__(name, ...)`` 只
    接受变量名、只放行白名单模块——那是用户脚本的执行入口，不是
    backend 层间直引；变量名形态由站点白名单收口（ADR-494）。
    """
    if (
        _resolve_dynamic_call(
            node, aliases, attr_bindings, sub_bindings, base_aliases, const_strings
        )
        is None
    ):
        return None
    if not node.args:
        return None
    return _resolve_const_key(node.args[0], const_strings)


def _resolve_dynamic_literal(file: Path, backend_root: Path, literal: str) -> str:
    """动态导入字面量 -> 相对 src/backend 的虚模块路径。

    绝对字面量（``backend.…`` / ``src.backend.…``）去前缀；相对字面量
    （``"..integration.x"``）按调用方所在包解析，与 ImportFrom 同口径。
    """
    if not literal.startswith("."):
        return literal.removeprefix("src.backend.").removeprefix("backend.")
    level = len(literal) - len(literal.lstrip("."))
    rest = literal.lstrip(".")
    rel = file.relative_to(backend_root)
    parts = list(rel.parts[:-1])
    for _ in range(level - 1):
        if parts:
            parts.pop()
    if rest:
        parts.extend(rest.split("."))
    return ".".join(parts)


def _is_dynamic_import_call(
    node: ast.Call,
    aliases: dict[str, tuple[str, ...]],
    attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
    base_aliases: dict[str, str] | None = None,
    const_strings: dict[str, str] | None = None,
) -> bool:
    """调用形态是否为动态导入。

    覆盖裸 ``__import__`` / 裸 ``import_module`` / 别名还原后的同款调用
    （ADR-495）/ 赋值别名调用（ADR-496）/ ``getattr(importlib,
    "import_module")(...)`` 直接调用形（ADR-496）/ 解包 / ``for`` /
    ``with`` / 海象绑定后的别名调用与 getattr 别名调用形（ADR-497）/
    属性 / 下标绑定后的调用（``self.im(...)`` / ``d["im"](...)`` /
    ``getattr(self, "im")(...)`` / ``self.g(importlib,
    "import_module")(...)``，ADR-498）/ 跨基名别名还原后的调用
    （``h = self`` 后 ``h.im(...)`` / ``d2 = d`` 后 ``d2["im"](...)`` /
    ``getattr(h, "im")(...)`` / ``h.g(importlib,
    "import_module")(...)``，ADR-503）/ 字符串常量传播后的调用
    （``k = "import_module"`` 后 ``getattr(importlib, k)(...)`` /
    ``d[k](...)``（``d["im"]`` 已绑）/ ``b[k](...)``（模块别名下标形），
    ADR-504）/ 双重嵌套 getattr 即时调用形（``getattr(self, "g")
    (importlib, "import_module")(...)`` / ``getattr(builtins, "getattr")
    (importlib, "import_module")(...)``，ADR-505）/ 模块别名经属性 /
    下标持有后的调用（``self.b.import_module(...)`` /
    ``d["b"].import_module(...)`` / ``self.b["import_module"] (...)`` /
    ``getattr(self.b, "import_module")(...)`` /
    ``self.b.getattr(importlib, "import_module")(...)``，ADR-516）/ 模块别名经 getattr /
    下标间接取得后的调用（``getattr(self, "b").import_module(...)`` /
    ``d["b"]["import_module"] (...)`` /
    ``self.b["getattr"](importlib, "import_module")(...)``，ADR-517）/ 任意属性形
    ``*.import_module`` / ``*.​__import__`` / 未解析的下标形
    ``d["import_module"]`` / ``d["__import__"]``（ADR-498，与未解析
    属性形同款；键可经字符串常量表解析时同款，ADR-504：``d[k]``，
    ``k = "import_module"``），以及两类 getattr 未解析形态：
    ``getattr(<任意>, "import_module" | "__import__")(...)``
    （成员名是导入函数字面量，目标模块不可判定）与
    ``getattr(importlib | builtins | 其别名, <非常量>) (...)``（成员名
    不可见，可能是导入函数）。``getattr(importlib, "metadata")`` 等
    成员名是字面量但不是导入函数的，不管——成员名是已记录的字符串
    常量时同款（ADR-504：``k = "metadata"`` 后 ``getattr(importlib, k)(...)``
    不管）。``getattr`` 本身被别名时
    （``g(...)`` / ``b.getattr(...)`` / ``self.g(...)``）按同一规则
    判定（ADR-497/498）。
    比 ``_dynamic_import_literal`` 的口径宽一档：未解析的属性形
    （``foo.import_module``）与未解析的下标形（``d["import_module"]``）
    边规则判不了目标，站点检查宁可多报——多报的调用点要么登记白名单、
    要么改写，绝不静默漏过。
    ``importlib.metadata.version(...)`` 等非导入调用不在此列。
    """
    if (
        _resolve_dynamic_call(
            node, aliases, attr_bindings, sub_bindings, base_aliases, const_strings
        )
        is not None
    ):
        return True
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr in (
        "import_module",
        "__import__",
    ):
        return True
    if isinstance(func, ast.Subscript):
        key = _resolve_const_key(func.slice, const_strings)
        if key is not None and key in ("import_module", "__import__"):
            return True
    if isinstance(func, ast.Call) and _is_getattr_func(
        func.func, aliases, attr_bindings, base_aliases, sub_bindings, const_strings
    ):
        if len(func.args) < 2:
            return False
        target, member = func.args[0], func.args[1]
        key = _resolve_const_key(member, const_strings)
        if key is not None:
            return key in ("import_module", "__import__")
        if isinstance(target, ast.Name):
            base = _resolve_base(target.id, base_aliases)
            if base in ("importlib", "builtins"):
                return True
            resolved = aliases.get(base)
            if resolved is not None and len(resolved) == 1:
                return True
    return False


class _DynamicImportSiteVisitor(ast.NodeVisitor):
    """收集单个文件内全部动态导入调用点（带包围作用域限定名）。

    sites 条目：（行号，限定名，首参是否为“可判定字面量”）。限定名由
    包围的函数 / 异步函数 / 类名点号连接；模块顶层调用限定名为空串。
    “可判定字面量” = 调用可解析为动态导入（原名、别名、赋值别名、
    解包 / ``for`` / ``with`` / 海象绑定、getattr 形态或属性 / 下标
    绑定形态或跨基名别名还原形态或字符串常量传播形态或双重嵌套 getattr
    即时调用形或首参经常量传播形态或模块别名经属性 / 下标持有形态
    或模块别名经 getattr / 下标间接取得形态，
    ADR-495/496/497/498/503/504/505/506/516/517）且首参是字符串字面量或常量表内
    的名字（ADR-506）——只有这种
    调用点走边规则判定，不计入站点；未解析的属性形、未解析的下标形
    与未解析的 getattr 形即使首参是字面量也不豁免（边规则判不了目标，
    须登记）。
    """

    def __init__(
        self,
        aliases: dict[str, tuple[str, ...]],
        attr_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
        sub_bindings: dict[tuple[tuple[str, ...], str], tuple[str, ...]] | None = None,
        base_aliases: dict[str, str] | None = None,
        const_strings: dict[str, str] | None = None,
    ) -> None:
        self._aliases = aliases
        self._attr_bindings = attr_bindings or {}
        self._sub_bindings = sub_bindings or {}
        self._base_aliases = base_aliases or {}
        self._const_strings = const_strings or {}
        self.stack: list[str] = []
        self.sites: list[tuple[int, str, bool]] = []

    def _visit_scoped(self, node: ast.AST, name: str) -> None:
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_Call(self, node: ast.Call) -> None:
        if _is_dynamic_import_call(
            node,
            self._aliases,
            self._attr_bindings,
            self._sub_bindings,
            self._base_aliases,
            self._const_strings,
        ):
            first = node.args[0] if node.args else None
            literal = (
                _resolve_dynamic_call(
                    node,
                    self._aliases,
                    self._attr_bindings,
                    self._sub_bindings,
                    self._base_aliases,
                    self._const_strings,
                )
                is not None
                and _resolve_const_key(first, self._const_strings) is not None
            )
            self.sites.append((node.lineno, ".".join(self.stack), literal))
        self.generic_visit(node)


def list_dynamic_import_sites(
    repo_root: Path,
) -> list[tuple[str, str, int, bool]]:
    """全部动态导入调用点（仓库根相对路径，限定名，行号，是否字面量）。

    扫描范围与 ``check_tree`` 相同（src/backend + 仓根 main.py）。
    供测试断言真实树的非字面量站点集合与白名单精确相等。
    """
    backend_root = repo_root / BACKEND_ROOT
    files = sorted(backend_root.rglob("*.py"))
    entry = repo_root / "main.py"
    if entry.exists():
        files.append(entry)
    sites: list[tuple[str, str, int, bool]] = []
    for file in files:
        if "__pycache__" in file.parts:
            continue
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        bindings = _collect_bindings(tree)
        visitor = _DynamicImportSiteVisitor(
            bindings.aliases,
            bindings.attr_bindings,
            bindings.sub_bindings,
            bindings.base_aliases,
            bindings.const_strings,
        )
        visitor.visit(tree)
        rel = file.relative_to(repo_root).as_posix()
        for lineno, qualname, literal in visitor.sites:
            sites.append((rel, qualname, lineno, literal))
    return sites


def check_dynamic_import_sites(repo_root: Path) -> list[Violation]:
    """非字面量动态导入站点白名单检查（ADR-494/495/496/497/498/503/504/505/506/516/517）。

    可判定字面量调用点不计入（目标可见，走边规则判定）；其余动态导入
    调用点——非字面量、别名非字面量、赋值别名非字面量、解包 / ``for`` /
    ``with`` / 海象绑定别名非字面量、getattr 别名非字面量、属性 / 下标
    绑定别名非字面量、跨基名别名非字面量、双重嵌套 getattr 即时调用形
    非字面量（ADR-505）、首参经常量传播形非字面量（首参名字不在常量表
    内，ADR-506）、模块别名经属性 / 下标持有非字面量（ADR-516）、模块别名经 getattr /
    下标间接取得非字面量（ADR-517）、未解析的属性形、未解析的下标
    形与未解析的 getattr 形（字面量也不豁免，ADR-495/496/497/498/503/504）——必须登记在
    ``DYNAMIC_IMPORT_ALLOWLIST``，否则即违规。
    登记键含包围函数限定名——同一文件换个函数写动态导入同样报违规。
    """
    violations: list[Violation] = []
    for rel, qualname, lineno, literal in list_dynamic_import_sites(repo_root):
        if literal:
            continue
        if (rel, qualname) in DYNAMIC_IMPORT_ALLOWLIST:
            continue
        violations.append(
            Violation(
                (repo_root / rel).as_posix(),
                lineno,
                f"非字面量动态导入站点未登记（{qualname}）：首参不是字符串"
                "字面量，静态门禁无法判定目标模块；确需动态导入请在 "
                "DYNAMIC_IMPORT_ALLOWLIST 登记并说明理由",
            )
        )
    return violations


def check_file(file: Path, backend_root: Path, repo_root: Path) -> list[Violation]:
    """检查单个文件，返回违规列表。"""
    src_layer = _source_layer(file, backend_root, repo_root)
    if src_layer is None:
        return []
    try:
        tree = ast.parse(file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        # ADR-730：解析不了的文件不许静默跳过——跳过即假绿。
        return [
            Violation(
                file.as_posix(),
                getattr(exc, "lineno", 0) or 0,
                f"文件无法解析，分层未验收：{exc}（ADR-730）",
            )
        ]
    bindings = _collect_bindings(tree)
    violations: list[Violation] = []
    for node in ast.walk(tree):
        imported: list[str] = []
        if isinstance(node, ast.Import):
            imported = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported = [_resolve_module(file, backend_root, node.module, node.level)]
        for module in imported:
            if not module:
                continue
            target = _target_layer(module)
            if target is None:
                continue  # 第三方 / 标准库：不管
            short = module.removeprefix("src.backend.")
            violation = _edge_violation(
                src_layer, file, target, short, node.lineno, "导入"
            )
            if violation is not None:
                violations.append(violation)
        if isinstance(node, ast.Call):
            literal = _dynamic_import_literal(
                node,
                bindings.aliases,
                bindings.attr_bindings,
                bindings.sub_bindings,
                bindings.base_aliases,
                bindings.const_strings,
            )
            if literal is None:
                continue
            module = _resolve_dynamic_literal(file, backend_root, literal)
            target = _target_layer(module)
            if target is None:
                continue  # 第三方 / 标准库：不管
            violation = _edge_violation(
                src_layer, file, target, module, node.lineno, "动态导入"
            )
            if violation is not None:
                violations.append(violation)
    return violations


def check_tree(repo_root: Path) -> list[Violation]:
    """扫描整仓 src/backend + 仓根 main.py，返回全部违规。

    含静态导入 / 字面量动态导入（含别名还原与赋值别名、getattr 形态、
    解包 / ``for`` / ``with`` / 海象绑定、getattr 别名、属性 / 下标
    绑定与跨基名别名还原与双重嵌套 getattr 即时调用形与首参经常量传播
    形与模块别名经属性 / 下标持有形与模块别名经 getattr / 下标间接取得形，
    ADR-495/496/497/498/503/504/505/506/507/509/511/516/517）的边违规（ADR-491/492）
    与非字面量动态导入站点白名单违规（ADR-494/495/496/497/498/503/504/505/506/507/509/511/516/517）。
    """
    backend_root = repo_root / BACKEND_ROOT
    violations: list[Violation] = []
    files = [
        f for f in sorted(backend_root.rglob("*.py")) if "__pycache__" not in f.parts
    ]
    if not files:
        # ADR-730：根写错 / 树缺失时零扫描不许报通过。
        return [
            Violation(
                backend_root.as_posix(),
                0,
                "未扫描到任何 backend 文件，分层未验收（ADR-730）",
            )
        ]
    entry = repo_root / "main.py"
    if entry.exists():
        files.append(entry)
    for file in files:
        violations.extend(check_file(file, backend_root, repo_root))
    violations.extend(check_dynamic_import_sites(repo_root))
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
        description="检查 src/backend 分层依赖规则（ADR-491/517）。"
    )
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    violations = check_tree(repo_root)
    for violation in violations:
        print(violation)
    if violations:
        print(f"分层违规 {len(violations)} 条（ADR-491/517）")
        return 1
    print("分层规则通过（ADR-491/517）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
