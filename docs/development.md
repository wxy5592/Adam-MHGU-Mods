# 开发指引

[文档导航](README.md) · [本地环境与打包](build.md) · [编号约定](content-ids.md) · [回归与交付](validation.md)

除非用户明确指定例外，边境技能默认必须在联机环境下生效。分别记录双端离线回放和双机实测结果。涉及怪物时核对自己控怪、队友控怪及换控后的实际结算。

## 先确定改动范围

| 需求 | 修改位置 | 核对依据 |
| --- | --- | --- |
| 识别原文件的新记录或编码目标资源 | [源格式](../tools/mhfz2mhgu/crates/mhf-resource/src) 与 [GU 格式](../crates/mhgu-resource/src) | 原表字段、边界、空槽、解包后逐项比对 |
| 将共用表转换成可加载的内容 | [武器](../tools/mhfz2mhgu/README.md)、[怪物](https://github.com/super-wzk/mhgu-mods/blob/main/tools/mhfz-monster-port/README.md)、[场地](https://github.com/super-wzk/mhgu-mods/blob/main/tools/mhfz-stage-port/README.md)工具 | 同格式至少对照一个既有样本，确认旧成品是否变化 |
| 转换 MHXR 资源、复用探险动作与粒子 | mhxr2mhgu 与 [mhxr-sdk](https://github.com/super-wzk/mhgu-mods/blob/main/crates/mhxr-sdk/README.md) | 动作库、发生器遮罩、挂点、私有资源与控制器生命周期 |
| 复用 MHF-Z 时钟、事件、渲染与物种注册 | [mhfz-sdk](../crates/mhfz-sdk/README.md) | 源逻辑刻、跨帧行为、资源归属与登记条件 |
| 某个招式的条件、某个变种的专表、实际产出 | [内容插件](../plugins/README.md)的构建入口、配置或运行时 | 原生调用链、实际加载的变种、插件的移植取舍 |
| 增加 GU 的通用服务 | [mhgu-sdk](../crates/mhgu-sdk/README.md) 和 [mhgu-sdk-runtime](../plugins/mhgu-sdk-runtime/README.md) | 服务版本、默认路径、注册路径、加载顺序 |
| 新增技能、道具、武器强化、面板上限或菜单 | [按组件选择工作流](#adam-sdk-与合集验收) | 查现行注册、持久化、前置、回退及共存路径，按内容分包 |

同一事实只维护一处。文件能给出字段和映射时，由解析器读取。原生函数按物种或战斗状态决定的分支，由插件按调用条件实现。任务平衡、剥取与主报酬等有意选择写入对应内容清单。新增配置前，先回答“换一个资源包，这个值还能从同一张表读到吗”。

## SDK 职责边界

边境插件依赖 `mhfz-sdk`，探险插件依赖 `mhxr-sdk`，两者分别依赖 `mhgu-sdk`。内容可直接使用 GU SDK。`mhgu-sdk` 和 `mhgu-sdk-runtime` 只提供 GU 原生绑定、数据和通用扩展机制。

1. **独立构建**。两者不直接或间接依赖边境库、探险库、内容插件、移植资源、路径或其他游戏规则。
2. **原生回退**。未注册、未配置或无匹配对象时，保留 GU 原有输入、动作、伤害、资源与存档行为。
3. **显式启用**。时钟、倍率、阈值、粒子绘制、命名空间和归档清单由内容方提供。优先用已有服务的注册和提交接口。
4. **验证两条路径**。改动共用入口后，先单独加载 SDK，再启用匹配内容。复测不匹配的原生对象、两种加载顺序和退出后的清理。见[共用入口验收](validation.md#共用入口验收)。

## 新增独立模组

1. **确认功能归属。** 先读[插件索引](../plugins/README.md)、[职责边界](#sdk-职责边界)、[构建前置](build.md#本地输入和构建)与最近的同类实现。原表、资源、武器、怪物或任务接入沿对应[移植流程](README.md)，新增技能仍先调研并确认。判断能否复用现有内容插件、注册服务或数据清单。独立开关、前置和发布范围确定后，列明目标 GU 版本、既有 Hook、角色配置、联机归属与退出清理。需求只到设计或调研时在这里汇报。
2. **建立工程。** 在 `plugins/<独立名称>/` 建立单独包。Rust/Forge 菜单插件参考游戏平衡的 [Cargo.toml](../plugins/game-balance/Cargo.toml)、[ARM 目标](../plugins/game-balance/.cargo/config.toml)、[工具链](../plugins/game-balance/rust-toolchain.toml)、[构建脚本](../plugins/game-balance/build.rs)、[链接文件](../plugins/game-balance/link/)和[入口](../plugins/game-balance/src/lib.rs)。同步检查目标规格、包名、符号、依赖相对路径和忽略规则。仅复用必要结构，勿复制成品、存档或其他玩法。使用 `no_std`、`cdylib` 及 Forge 入口。非 Adam 插件按目标 SDK 注册。
3. **接入共享能力。** 仅需 GU 通用服务时查[标准 SDK](../crates/mhgu-sdk/README.md)。Adam 客户端按[接口示例](../crates/adam-sdk/README.md)和[运行时流程](../plugins/adam-sdk-runtime/README.md)注册。菜单子页参考[平衡菜单](../plugins/game-balance/src/menu.rs)。只为自己的功能分配稳定配置键与版本。选择兼容的服务版本，新共享能力在对应层提供，避免复制面板或战斗 Hook。新增内容编号按[编号与清单](content-ids.md)核对。
4. **验证和交付。** 参考[单包打包器](../plugins/game-balance/package.py)及[ARM 回放](../plugins/game-balance/tests/verify.py)。从模块目录构建，在仓库根调用模块的打包和测试入口。核对 `mods/<目录>/romfs/nativeNX/plugins/<插件>.nro`、资源、依赖与哈希。验收关闭、缺少前置、重复或反向注册、保存重读、切角色、退出清理和相关插件共存。新增模块同步写 README、适用的子工作流、测试与手册，更新[插件索引](../plugins/README.md)。纳入 Adam 合集时再按[发行检查](#发行检查)维护清单与集成回放，其他发行方式查[常规打包](build.md#整合包与归档)。

## Adam SDK 与合集验收

**先确定交付范围。** Adam 的 [12 份组件和升级关系](adam.md#按需安装)由各模块独立构建。只动一项时先按对应工作流选回放。要交付整套时按本节联调。上游常规 `tools/package_release.py` 用于[另一套发行流程](build.md#整合包与归档)，Adam 合集使用 [tools/package_adam.py](../tools/package_adam.py)。历史版本记录中的编号、安装目录、菜单路径和依赖只说明当时的实现。

| 改动 | 必读与验收重点 |
| --- | --- |
| 公共菜单、角色配置、整数输入、面板 Hook | [接口](../crates/adam-sdk/README.md)与[运行时](../plugins/adam-sdk-runtime/README.md)。从客户端 `adam_sdk::when_ready` 注册，标准 `0-mhgu-sdk` 保留。无内容时 Adam 不接管菜单，无订阅时不装 `E3FF8`。 |
| 技能、队友特效、刹那、防御 | [技能](../plugins/forntier-skills/README.md)、[战斗组件](../plugins/forntier-skills/README.md)。同一次打包产出注册与战斗两份 ZIP，武器纹章启用刹那时另需战斗组件，无须技能注册器。 |
| 面板物攻、切换武器 | [游戏平衡](../plugins/game-balance/README.md)。确认关、固定值和原始武器浮动，技能后再限值，检查主副手、换槽、联机与旧值回读。 |
| 道具、道具箱 | [道具流程](../plugins/extra-items/README.md)与[道具箱回放](#扩展道具箱)。检查四份清单、原版保存、扩展库存、冲突和迁移。 |
| 猎人装备组合扩页 | [装备箱与装备组合](../plugins/equipment-vault/README.md)和[组合回放](#猎人装备组合扩页)。核对原版第 40 套、扩展第 41 套、角色隔离、保存及与道具箱共存。 |
| 武器设置、四个功能包、八个控制器 | [公共组件](../plugins/paired-weapons/README.md)、[武器配套](porting/weapons.md#weapon-companions)。逐个加载受影响的插件与控制器，验证未安装时回退、旧设置、角色切换和组合。 |

### 构建前置与顺序

按[发行目录对照](adam.md#按需安装)命名游戏目录和 ZIP。前缀 `Adam-0-` 用于 SDK，`Adam-1-` 用于共享组件与武器配套，`Adam-2-` 用于具体玩法。保持源码路径、NRO 和存档键稳定。控制器依[文件覆盖规则](adam.md#加载顺序)排在所有同路径武器包之后。[装备箱与装备组合](../plugins/equipment-vault/README.md)同时提供独立包并纳入合集，保留测试版说明。只重新封装已验证的 SDK 或装备测试包时，可给对应打包命令追加 `--reuse-nro`。

从独立仓库根执行，准备[本地环境](build.md#本地输入和构建)。本工作区的 PowerShell 示例中可将 `python` 换为 `& $python`，`$sdk` 只指向当前标准版 `mhgu-sdk.nro`。先确认 `mhgu/main.elf` 和 Rust、Forge、Python、Unicorn 可用。首次构建还需 `MHFZ_DAT` 和 `MHGU_ROMFS`。先构建 Adam SDK，按[控制器流程](porting/weapons.md#weapon-companions)准备同批八份控制器和 ELF。技能首次构建或资源变化时给下方技能打包命令追加 `--effect-bin "$env:MHFZ_DAT/effect.bin" --romfs "$env:MHGU_ROMFS"`。纹章资源变化时给武器打包命令追加 `--effects`。测试专用的无特效包和诊断构建不能用于发布。

~~~powershell
python -B -X utf8 plugins/adam-sdk-runtime/package.py
python -B -X utf8 plugins/forntier-skills/package.py
python -B -X utf8 plugins/extra-items/package.py
python -B -X utf8 plugins/equipment-vault/package.py
python -B -X utf8 plugins/game-balance/package.py
python -B -X utf8 plugins/paired-weapons/package.py
~~~

构建失败先定位原因，不能沿用旧 ZIP。技能与战斗组件位于 `plugins/forntier-skills/dist/`，Adam SDK、道具、装备组合和平衡分别位于各自的 `dist/`，六个武器包位于 `plugins/paired-weapons/dist/发布/v<当前版本>-Adam-012/`，ZIP 保留 `-v<当前版本>` 后缀。用相应工作流选专项回归。全量联调包括以下检查。

~~~powershell
python -B -X utf8 plugins/adam-sdk-runtime/tests/verify_runtime.py --sdk $sdk --balance plugins/game-balance/game_balance.nro
python -B -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --only menu
python -B -X utf8 plugins/forntier-skills/tests/verify_setsuna.py $sdk
python -B -X utf8 plugins/extra-items/tests/verify.py $sdk
python -B -X utf8 plugins/equipment-vault/tests/verify.py $sdk
python -B -X utf8 plugins/paired-weapons/tests/verify_components.py $sdk
python -B -X utf8 plugins/game-balance/tests/verify.py $sdk
python -B -X utf8 tools/package_adam.py
python -B -X utf8 tools/package_adam.py --check
python -B -X utf8 plugins/adam-sdk-runtime/tests/verify_bundle.py --sdk $sdk
~~~

### 仅对已发行合集增补组件

仅在要求保留原合集所有组件时使用 `python -B -X utf8 tools/package_adam.py --extend <原合集的64位小写SHA256>`。先核对原合集及其 `.zip.sha256`，准备新增分包，更新安装指南中的实际版本。工具在 `dist/基础合集/` 保存以 SHA-256 命名的原包，核验整包、内部清单、组件路径及冲突，保留旧组件的发行内容和原始分包摘要。只对新增组件读取当前分包与构建产物。工具替换前复核原包，防止误覆盖另一版合集。若仅将武器秘传合入 12 组件合集，使用 `--update-hiden <原合集的64位小写SHA256>`，只替换战斗组件、边境技能、武器公共组件和配套，保留另外八包的发行文件和摘要，基准摘要记录在 `Adam说明/秘传更新基础合集SHA256.txt`。其他现有组件更新走默认完整构建。

增补后照常运行 `--check` 和合集回放，另逐项比对旧包保留的游戏文件。开发验收会按包内 `Adam说明/基础合集SHA256.txt` 查找本地原包快照，并核对新增分包及指南。玩家只下载新版 ZIP 和校验文件即可。

### 发行检查

1. [合集工具](../tools/package_adam.py)默认读取 12 份独立 ZIP，逐项比对本地 NRO、资源、装备组合的 `.sha256` 与使用说明、武器包校验表和允许的挂载路径，拒绝不安全路径及同一虚拟路径重复。添加插件、道具或资源时同步检查组件清单、构建产物映射、允许目录、资源完整性、数量断言及[合集回放](../plugins/adam-sdk-runtime/tests/verify_bundle.py)。禁止夹带上游 SDK、原始客户端、个人存档、日志、备份或加载顺序表。
2. 交付 `dist/Adam-全功能整合包.zip` 和同名 `.zip.sha256`。包中 `mods/` 保留独立目录，`Adam安装指南.md` 来自 [docs/adam.md](adam.md)，`Adam说明/` 含分包说明、分包 ZIP 哈希和文件校验表。仅检查已有合集用 `--check`，仍需同批输入。任一分包或安装指南变化后，发布前重新合包并检查。
3. 从合集加载 19 个 NRO 与标准 SDK，先完成初始化再进入首帧。按 ZIP 内的 0、1、2 目录顺序和逆序分别加载，检查 Hook 地址、8 字节覆盖范围、两套主菜单、四个设置页、预览、取消、返回和切换角色。装备组合回放检查第 40 套地址、第 41 套写入与按角色回读、末端越界。技能列表核对三页 17 项、反射强化后的档位和末尾的「↑」标记，回到详情核对保存的基础档位。若有 Purple-lib r34，在合集回放命令后追加 `--purple $purple` 检查原生「选项」和「Mod选项」。夹具模拟宿主、内存存档和部分控件，不能证明真实渲染、资源加载与联机结果。按[验收记录](validation.md#验收记录)分别报告。只有用户要求时才执行实际安装、卸载或发布。

## 调查原生入口

按 `function_list.txt`、`strings.txt`、调用关系及地址定位 `decompiled.c` 片段，再对照转换器解析值。本工作区使用 `../mhfz反编译文件/`、`../mhgu反编译文件/`，其他环境可用 `mhfz/out/`、`mhgu/out/`。记录平台、版本、函数地址、调用者、目录索引、行宽、字段单位和触发条件。反编译无法确认跳转、虚表目标或浮点传参时再查对应指令。区分文件偏移、运行时指针与 GU 相对地址。

```sh
rg -n 'func-address: 0x2b72d4' ../mhgu反编译文件/decompiled.c
rg -n 'func-address: 0x81001712' ../mhfz反编译文件/decompiled.c
```

追踪一次真实调用，记录“输入状态 → 选中哪个表项 → 引擎收到什么 → 何时退出”。再选一个不满足条件的反例。仅在文件里找到编号，尚不能说明某个变种或招式会调用它。

## 实现与生命周期

- 在游戏线程的回调内使用活对象与借用句柄。长期由引擎读取的描述符和表使用常驻存储。读取任务字段前区分集会所与任务猎人，角色交接时不要解引用失效对象。
- 原生内存读写、ABI 和桥接留在 GU SDK 与运行时。新增接口优先接收值或受检查的借用句柄。时机敏感的参数由内容提供，运行时在正确的原生阶段提交。
- 内容通过对应的 `when_ready` 注册。登记成功后再绑定后续服务，避免重复挂接。已发布的函数签名或布局不兼容时分配新版本，并一起构建运行时与使用方。

## 文档同步

| 信息变化 | 唯一维护位置 |
| --- | --- |
| 玩家按键、派生、槽位、可见机制 | 插件 README，玩家操作同步进本插件 `src/manual.txt`。游戏内只放操作表与简短提示 |
| 单个插件的逆向地址、阶段表、适配差异、复现步骤 | `plugins/<插件>/docs/`。从本插件首页链接，通用流程只引用实例 |
| 通用移植步骤、阶段门槛与复用经验 | [移植流程](README.md#adam-开发入口)与[共用排查](troubleshooting.md) |
| SDK 契约、运行时派发、数据格式及参数 | 各自模块的 README 和 `docs/`。链接真实声明、入口和测试文件 |
| 交付范围与未完成验证 | [验收记录](validation.md#验收记录)、[问题索引](known-issues.md)和发布时的[更新日志](../CHANGELOG.md) |

修改前读本页和对应插件首页。交付前复核文件名、命令参数、链接锚点和验收覆盖，移除失效入口。手册改动需重建对应 NRO 并检查两个游戏入口。示例从仓库根目录运行，路径使用相对路径或环境变量。游戏数据、离线导出、临时存档、日志和构建产物只留在本地。

## 边境技能回放

现行入口为[技能与战斗组件工作流](../plugins/forntier-skills/README.md)及[构建与验收](../plugins/forntier-skills/README.md)。技能注册器 `frontier-skills.nro` 加共用战斗提供方 `frontier-combat.nro`。从「暂停主菜单 → Adam模组设置」打开「边境技能」或「队友技能特效开关」。角色配置仍用原 FSK1 文件名。以下是各次专项改动与历史验证记录，整套命令按[现行流程](#adam-sdk-与合集验收)。

[狮子奋迅常驻光效](../plugins/forntier-skills/src/skills/lion/README.md#常驻光效可见性)改动涉及资源。使用 `skills_fx.py <effect.bin> <GU的romfs目录>` 重新生成，再执行 `package.py`。使用标准 SDK 运行 `tests/verify_skills.py <SDK> --only lion` 检查本机升段后 38 帧及每 30 帧的挂点提交，运行 `tests/verify_lion_fx.py <SDK>` 对照深度图开启和缺失时的常驻绘制。上述脚本路径均相对 `plugins/forntier-skills/`。旧发行版只需覆盖 `frontier_lion/e56.efl` 至 `e69.efl`。

v1.12.0 将确认键改为打开[技能详情](../plugins/forntier-skills/src/menu/list.rs)。全局入口「队友技能特效开关」紧跟「边境技能」。[存档位](../plugins/forntier-skills/新增技能规范.md)沿用 140 字节 FSK1，旧角色自动使用默认开。武器限制只锁技能开关。三项本机显伤在 HDM2 派发时逐来源过滤，不影响原生结算和 DPS。已有 25 个战斗入口，标准 SDK 不变。

### v1.26.1 缠雷持刀位移

与武器公共组件 v3.1.1 共用 [281F00](../crates/mhfz-sdk/src/flavor/travel.rs)。按[缠雷验证记录](../plugins/forntier-skills/src/skills/thunder/README.md#持刀位移回放)构建战斗、技能和武器公共组件后，运行以下回放。缠雷单装不需要武器公共组件。混装需验证两种加载顺序。

~~~powershell
& $python -B -X utf8 plugins/forntier-skills/tests/verify_thunder_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -B -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --only thunder --paired plugins/paired-weapons/paired_weapons.nro
& $python -B -X utf8 plugins/forntier-skills/tests/verify_hiden_sns.py $sdk ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
~~~

### v1.26.0 武器秘传

与武器公共组件 v3.1.0 配套。按[原版依据和模块清单](mhfz-hiden.md)核对 14 个武器系。先按[配套流程](porting/weapons.md#weapon-companions)构建八个控制器，再生成战斗组件、技能和武器组件包。涉及资源时同步更新转换结果和归档，使用同一批 ELF 与 NRO。

以下命令在独立仓库根运行。先设置 `MHFZ_DAT`、`MHGU_ROMFS`、`$python`、`$mods`、`$sdk`，并按原流程生成 Adam SDK 包。独立秘传包使用五个组件，不覆盖全功能合集。

~~~powershell
& $python -B -X utf8 plugins/forntier-skills/package.py --effect-bin "$env:MHFZ_DAT/effect.bin" --romfs $env:MHGU_ROMFS
& $python -B -X utf8 plugins/paired-weapons/package.py
& $python -B -X utf8 plugins/paired-weapons/tests/verify_hiden_package.py "$mods/1-frontier-weapons/romfs/nativeNX"
& $python -B -X utf8 tools/tests/verify_hiden_batch.py $sdk ../mhfz主文件.elf ../MHF/dat/mhfdat.bin --jobs 3
& $python -B -X utf8 tools/package_hiden.py
& $python -B -X utf8 tools/package_hiden.py --check
~~~

批量回放分进程执行，不会重建插件。冻结本次成品后再开始，避免更新中的本地符号和发行包错配。另做[公共组件组合、菜单和纹章回归](../plugins/paired-weapons/README.md)、[技能和特效注册表回归](../plugins/forntier-skills/README.md)。

### v1.25.0 激励

[激励](../plugins/forntier-skills/src/skills/encourage/README.md)新增一个公共 Stun 入口，复用队伍状态包同步档位。首次构建或更新资源时，`effect.bin` 同目录需要 PC 客户端的 `mhf.bin`。鼓图标内嵌于技能注册器。用标准 SDK 和同批符号回放。

~~~powershell
$fs = 'plugins/forntier-skills'
& $python -B -X utf8 "$fs/tests/verify_encourage_frontier.py" ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -B -X utf8 plugins/adam-sdk-runtime/package.py
& $python -B -X utf8 "$fs/package.py" --effect-bin ../MHF/dat/effect.bin --romfs $env:MHGU_ROMFS
& $python -B -X utf8 "$fs/tests/verify_skills.py" $sdk --only encourage
& $python -B -X utf8 "$fs/tests/verify_registry.py"
& $python -B -X utf8 "$fs/tests/verify_levels.py" $sdk
& $python -B -X utf8 "$fs/tests/verify_skills.py" $sdk
~~~

双端专项使用内存中的 GU 数据包，绘制回调用替代接口核对坐标、颜色和闪动。跨区实际转发、画面位置及笛子效果另做双机实测。

### v1.24.0 要塞

[要塞](../plugins/forntier-skills/src/skills/fortress/README.md)新增 GuardAngle、GuardPower、Wyvern 三处共用入口。先按武器流程生成配套，再用标准 SDK、同批插件及符号回放。下列命令使用本机环境中的 `$python` 和 `$sdk`。

```powershell
$fs = 'plugins/forntier-skills'
& $python -B -X utf8 "$fs/tests/verify_fortress_frontier.py" ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -B -X utf8 "$fs/tests/verify_fortress.py" $sdk
& $python -B -X utf8 "$fs/tests/verify_fortress_weapons.py" $sdk
& $python -B -X utf8 "$fs/tests/verify_registry.py"
```

### v1.22.0 喝

[赤魂与青魂](../plugins/forntier-skills/src/skills/katsu/README.md)按 E458、E459 共用 T182 一行。FSK1 位 15 和 478–479 保存基础档，499 保存两向共用的 Z024，队友光效永久槽 6。复用 9 个入口，战斗 Hook 总数仍为 29。原版回放按实际八个余数检查伤害字段。GU 回放还核对两种冲刺扣耐、三人传播、特效五条路由和请求 114。实机另验同区传播、救援动作、闪光及音量。

```powershell
& $python -X utf8 plugins/forntier-skills/tests/verify_katsu_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -X utf8 plugins/forntier-skills/package.py --effect-bin ../MHF/dat/effect.bin --romfs ../MHGURecomp/data/romfs
& $python -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --only katsu
```

### v1.21.0 猛进

[猛进](../plugins/forntier-skills/src/skills/moushin/README.md)使用永久位 14、强化位 498、队友特效槽 5。新增一个 GU 公共入口 2A3E50，合计 29 个。原程序使用边境 ELF 和 PC 表，成品回放使用 GU 1.4、同次构建的 ELF / NRO 和标准 SDK。双持测试调用本地 ELF 的符号，须传匹配该 ELF 的 NRO。

```powershell
& $python -X utf8 plugins/forntier-skills/tests/verify_moushin_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -X utf8 plugins/forntier-skills/package.py --effect-bin ../MHF/dat/effect.bin --romfs ../MHGURecomp/data/romfs
& $python -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --only moushin --paired plugins/paired-weapons/paired_weapons.nro
& $python -X utf8 plugins/forntier-skills/tests/verify_lion_fx.py $sdk
& $python -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --paired plugins/paired-weapons/paired_weapons.nro
```

勇气双刀 GP 每次成功防御怪物攻击加 10000 点，普通双剑格挡和勇气纳刀不增加。关闭强化不得超过二段，三段第 901 次递减回到二段。核对实际收刀、切区、强制显隐、重复包、音效请求 89 和 3017 的六条路由。联机实测另查双端面板及切换控怪后的实际扣血。

### v1.20.0 技能等级与 07 v2.5

[等级表](../plugins/forntier-skills/src/skills/levels.rs) 按 T 合并菜单，保留每档独立 E。辿异强化默认第一档。对照[永久位分配](../plugins/forntier-skills/新增技能规范.md)，刹那三档在 07 原武器行选择。按下节先构建 05 和 07，再从仓库根运行以下脚本，最后用 07 的 package_setsuna.py 生成两份配套包的合集。

```powershell
& $python -X utf8 plugins/forntier-skills/tests/verify_levels_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -X utf8 plugins/forntier-skills/tests/verify_levels.py $sdk
& $python -X utf8 plugins/forntier-skills/tests/verify_setsuna.py $sdk
& $python -X utf8 plugins/paired-weapons/tests/verify_menu.py $sdk --skills plugins/forntier-skills/frontier_skills.nro
```

### v1.19.0 刹那之守护【大】

[刹那之守护【大】](../plugins/forntier-skills/src/skills/setsuna.md)由 07 v2.4 提供十一项武器设置，05 负责格挡、伤害、特效和队友显示。先构建两份插件与 07 配套武器，保留对应 ELF。标准 SDK 路径传给 `$sdk`。边境回放核对狩人珠 89 的武器、型、耐力、窗口和动作值。GU 回放覆盖普通防御、极之型太刀化解、各武器开关、原版音画请求、反射+4 合并、狮子奋迅和双端显示。

```powershell
$tests = 'plugins/forntier-skills/tests'
& $python -X utf8 "$tests/verify_lion_frontier.py" ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -X utf8 "$tests/verify_setsuna.py" $sdk
```

### v1.18.0 缠雷

发行包「边境技能模组v2.0.7」新增 [T201 / E494](../plugins/forntier-skills/src/skills/thunder/README.md)，FSK1 位 13，队友特效槽 4。复用 27 个战斗入口中的 12 个，无新增 Hook。转换器 `thunder-effects` 从 PC 粒子组 3004 提取四条路线。首次构建用 `package.py --effect-bin ../MHF/dat/effect.bin --romfs ../MHGURecomp/data/romfs`。

从独立仓库根目录运行 `python plugins/forntier-skills/tests/verify_thunder_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin` 和 `python plugins/forntier-skills/tests/verify_skills.py $sdk --only thunder --paired $paired --recomp $exe`。全量回放用与本地双持 ELF 同次构建的 NRO，双持装备菜单读取该 ELF 的内部符号。复合技能另跑 `python plugins/forntier-skills/tests/verify_registry.py`。

### v1.17.0 不退之构

发行包「边境技能模组v2.0.6」新增 [T206 / E501](../plugins/forntier-skills/src/skills/futai/README.md)，FSK1 位 12，队友特效槽 3。E180 独立计算低血量加成，E033 与剑神共用。正会心与饿狼合并发射一次，根性否决在原生扣血前生效。新增 1 个属性肉质入口 173944，共 27 个战斗 Hook。标准 SDK 不变。

运行 `python plugins/forntier-skills/tests/verify_futai_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin`，再运行 `python plugins/forntier-skills/tests/verify_skills.py $sdk --only futai --paired $paired --recomp $exe`。联机回放入口支持已核实的 MHGURecomp 0.22.1 和 0.22.4。其他版本须先核对文件哈希及地址。

### v1.16.0 伤害显示与队友特效

发行包「边境技能模组v2.0.5」将队友特效模式改称「强制全开」「强制全关」，沿用原存档值与灰显规则。技能详情的「伤害显示」复用 FSK1 原有三位。反射+4 仍可开关，剑神+3 和怪奇的原开、关分别映射为独立、合并显示。

[接触分发](../plugins/forntier-skills/src/skills/events/contact.rs)在每次 `176AD0` 内单独保存待合并的首击。E368 通过 BeforeStrike 请求合并时，首击也走 `1770AC` 显式采样，避免 SDK 自动上报首击造成重复。第二击仍由首击成功后的 FollowUp 决定。[显伤派发](../plugins/forntier-skills/src/skills/events/utilities.rs)先按怪奇选项决定是否拆出蓝字，再按剑神选项合并同次接触、同猎人、同部位的两击主伤。只汇总防御取整后的数值。保留 26 个战斗入口、标准 SDK 和联机协议。

用 `verify_skills.py <SDK> --only menu --purple <Purple-lib>` 验证标签、灰显、重启与角色隔离。用 `verify_skills.py <SDK> --only utilities --utilities <Utilities> --paired <双持> --dps <DPS> --recomp <游戏 EXE>` 检查四种组合、单击、会心、最小伤害、实际扣血和联机报告。示例 26+43、5+1 在两项合并时只显示 75，控怪端体力从 3000 降至 2925。实机仍需确认菜单宽度与飘字位置。

### v1.15.3 绝伦回避门槛与扣耐

发行包「边境技能模组v2.0.4」采用用户实测通过的 75 门槛和 75 消耗。持刀开启拔纳术+2，GU 原生前滚、方向回避、跳步与八个扩展风格按同一标准起手。斩斧配合饿狼+2，满 150 连滚两次后归零。提前消耗 0.5 是回放构造的边界条件，第一次侧跳后剩 74.5，无法立即再跳。保留 26 个战斗入口及原存档位。验证沿用下方原生回避命令和 [绝伦对照记录](../plugins/forntier-skills/src/skills/zetsurin/README.md#v1153-回避门槛与扣耐对照)。

### v1.15.2 绝伦子技能和原生回避

[绝伦](../plugins/forntier-skills/src/skills/zetsurin/README.md)改为引用 GU 长跑健将（系统 78，效果 154）和体术+2（系统 79，效果 156）。增加 1 个公共 Hook `2A5CBC`，共 26 个。仅对绝伦生效的本机猎人将原生标准回避门槛由 150 改为 74。`verify_registry.py` 的临时菜单分别验证长跑健将、体术+2、绝伦、拔纳术+2 和更外层来源，检查收刀、移除父项、远端隔离及缺失入口。`verify_skills.py <SDK> --only zetsurin` 另核对 GU 体术+2 的原生装备、实际扣耐和 `2EC14C` 查询。

以下命令额外执行 GU 原生回避输入测试。斩斧前滚从 B 键映射进入，左右方向和跳步使用映射后的命令位，分别核对起手和扣除。

```powershell
& $python -X utf8 plugins/forntier-skills/tests/zetsurin_styles.py $sdk ../MHGURecomp/mods/1-frontier-weapons/romfs/nativeNX/plugins --quest ../MHGURecomp/data/romfs/nativeNX/arc/player/quest
```

### v1.15.1 绝伦连续回避

[绝伦取整](../plugins/forntier-skills/src/skills/zetsurin/README.md#v1151-回避取整)沿用 `2864C4`，将边境每次回避的 37 单位折算为 GU 74，格挡、强走和持续消耗不变。使用下方 v1.14.0 的三条命令验证。GU 回放连续执行两次翻滚扣除。扩展武器回放核对八种风格的预判及扣除，另以斩斧侧跳和饿狼+2 验证满 25 耐力及提前消耗 0.5 内部单位的连跳。保留 25 个战斗入口，标准 SDK 和武器插件无需重建。

### v1.15.0 拔纳术+2 和饿狼光效预加载

[拔纳术+2](../plugins/forntier-skills/src/skills/batsunou/README.md) 为 T203 / E497，保存在第 11 位。绝伦原位 10 停用。技能列表第一行恢复饿狼+2，第七行为拔纳术+2。沿用 25 个战斗入口。姿态条件声明在父项，编译时沿技能图展开，查询时检查实际持刀状态。E353 同时由熟练提供。饿狼+2 在本机任务启用后提前排队加载正会心资源，见[周期特效对照](../plugins/forntier-skills/src/skills/garou/README.md#脚下光效核查)。

从独立仓库根目录执行，完整回放另见插件 README。

```powershell
& $python -X utf8 plugins/forntier-skills/tests/verify_batsunou_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -X utf8 plugins/forntier-skills/tests/verify_garou_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --only batsunou
& $python -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --only zetsurin --paired $paired
& $python -X utf8 plugins/forntier-skills/tests/verify_registry.py
```

### v1.14.2 技能列表颜色

GU 1.4 的 `5E635C` 在列表和详情间复用八组控件，改写文字时保留颜色。原先解除灰显时两列都使用调色板 0，导致右侧开关变白。[技能菜单](../plugins/forntier-skills/src/menu/list.rs)在每行首次变灰前通过 `547288(panel+36 所指布局, 组号, 子项, 0)` 分别读取名称和数值颜色。连续重绘保留首次读数，解除限制、切页或隐藏时用 `56E6FC` 还原。不新增 Hook。

运行 `verify_skills.py <标准 SDK NRO> --only menu`，可加 `--purple <purple_lib.nro>`。回放用不同颜色模拟左右两列，检查武器限制、强制特效模式、返回列表和退出。实机可将队友特效设为强制全开，进入饿狼+2 详情再返回，检查列表中饿狼+2 的开关仍为黄色。再用不满足武器条件的技能检查灰显行，退出后核对原生选项颜色。

### v1.14.1 怪奇装备详情

执行 `verify_skills.py <标准 SDK NRO> --only kaiki`，配合对应构建的双持 ELF 和 `--paired <双持 NRO>` 检查双手方向及未配对情况。[详情用例](../plugins/forntier-skills/tests/kaiki_detail.py) 从 GU 暂停菜单 `674880` 进入，比较原生计算结果、控件收到的数字、颜色和结算后的装备快照。使用构造的异常槽覆盖 14 种武器类别，其他武器专有控件和资源读取由测试替代。

### v1.14.0 绝伦

[绝伦](../plugins/forntier-skills/src/skills/zetsurin/README.md) 在现有 `2864C4` 处理跑者与体术+2 查询。GU `2A5CE4 / 2A60EC` 处理持续消耗与冲刺，`2A609C → 2A5EBC` 处理格挡，扩展武器的回避门槛也查询 156。按角色使用第 10 位，菜单首项。技能菜单共 11 项、33 页说明，怪奇移到第二页。

在独立仓库根目录运行以下回放。最后一条使用本机加载的八个扩展武器 NRO，校验版本后调用各自的回避耐力判断。全套 `--paired` 需要双持 NRO 与本地符号文件来自同一次构建。只测绝伦可直接传入已安装的双持插件。

```powershell
& $python -X utf8 plugins/forntier-skills/tests/verify_zetsurin_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
& $python -X utf8 plugins/forntier-skills/tests/verify_skills.py $sdk --only zetsurin --paired $paired
& $python -X utf8 plugins/forntier-skills/tests/zetsurin_styles.py $sdk ../MHGURecomp/mods/1-frontier-weapons/romfs/nativeNX/plugins
```

### v1.13.1 技能详情

[技能菜单](../plugins/forntier-skills/src/menu/list.rs)的「详情」行在浏览状态下用左右键或确认键切换三段说明，取消返回原技能。每次进入技能从第一页开始。列表简介、开关帮助和只读详情分开，沿用原存档和联机协议。

GU 1.4 的 `65E5BC(4, 0, 1, 14, ...)` 经 `6429A4 / 642A78` 使用 `window_mainmap.gui` 的 `Three_line` 布局，`642B6C` 使用 512 字节格式化缓冲。每页标题单独占一行，正文一至两行。简中 `chS/GUI/02_common/font/font_festa.gfd` 缺少两个不等号，饿狼+2 用「耐力上限不超过25」说明原有判断（上限字段每点为 6 个内部单位，阈值 150）。

运行 `python plugins/forntier-skills/tests/verify_skills.py $sdk --only menu --purple $purple`。十个技能的 30 页标题与正文、翻页循环、列表定位、开关及存档回放通过。回放捕获送入说明框的文字，最终字距和边缘裁切仍需实机确认。

### v1.13.0 队友技能特效

新增技能按[队友特效同步规范](../plugins/forntier-skills/新增技能规范.md#队友特效同步)分配槽位、变体和空间编号。[特效表](../plugins/forntier-skills/src/skills/events/party/visuals/catalog.rs)同时驱动菜单和播放。[收发层](../plugins/forntier-skills/src/skills/events/party/visuals.rs)作为独立的可选订阅复用 `CollisionStart / SendStats / ReceiveStats`。缺失抗性入口 `2864C4` 时仍能同步狮子奋迅。缺失面板收发入口时保留技能本身可用的本机表现。正式版仍为 25 个战斗 Hook，不修改 SDK。

**包结构。** GU 1.4 的 `203ADC → 203C44 → 9FC3D8` 发送 `0x1040`。虚表 `1743418` 的 `20BD08` 声明三个 16 位会心字段及 64 位参数，`1E4D14` 按声明写出，接收端先执行原生 `203C68`。猎人使用 +8 和参数位 0–10、33–46，47–63 保留手练和饿狼标记。特效只在补发猎人快照时使用 +10、+12 和参数位 11–32。猎猫原生使用近远程字段，发送者装备类别为 15 或角色 +5068 的掩码 4 非零时跳过写入。猎猫玩家仍可观看同区猎人。其他模组若占用相同字段需另验。

+12 的高八位为区域，中六位为循环序号，低两位为类型。按任务、队员对象、装备和区域识别来源，拒绝重复及倒序事件，180 场景帧无有效消息后重置序号。+10 的标记和 22 位负载按下表解释。

| 标记 | 类型 | 数据 |
| --- | --- | --- |
| `F51C` | 1、2、3 | 反射格挡、命中、饿狼正会心。沿用三个 7 位有符号相对坐标和精度位，步长 12 或 96 GU 单位 |
| `F51C` | 0 | 兼容接收 v1.12.0 狮子奋迅的单次粒子，不启动定时器。旧版不能识别新版的持续状态 |
| `F51D` | 0 | 低 16 位为连续八个永久槽的两位状态，16–20 为组号，21 标记状态变化。每组覆盖全部八项，零表示结束 |
| `F51D` | 1、2 | 挂点、闪光。高 10 位为 E，低 12 位为变体，只允许已登记的本地回调 |
| `F51D` | 3 | 高 6 位为空间编号减 4，其余为三个 5 位有符号相对坐标和精度位，步长 48 或 384 GU 单位 |

[发送调度](../plugins/forntier-skills/src/skills/events/party/visuals/wire.rs)每四个场景帧补一个发送额度，最多积累两个。持续状态和瞬间事件轮流发送，状态组轮询。变化时同步整组，非零组每 90 帧进入待校准队列。接收端本地定时播放，300 帧未收到该组消息就停止。瞬间队列最多八项，相同类型和编号更新到最新位置或变体，超出 12 帧清除，已满时舍弃新条目。高压下可能漏掉瞬时画面或延迟更新。每包仍有正常面板数据，限流范围仅为特效额外发包。

从独立仓库根目录运行，`$sdk` 指向标准 SDK，`$paired` 使用与本地双持 ELF 同次构建的 NRO。压力测试还需要 Rust 主机编译器。临时扩展只在测试目录构建，正式包不含模拟技能。

```powershell
python plugins/forntier-skills/tests/verify_registry.py
python plugins/forntier-skills/tests/verify_fx_registry.py $sdk
python plugins/forntier-skills/tests/peer_fx.py $sdk
python plugins/forntier-skills/tests/peer_stress.py $sdk
python plugins/forntier-skills/tests/verify_skills.py $sdk --purple $purple --utilities $utilities --paired $paired --dps $dps --recomp $exe
python plugins/forntier-skills/tests/verify_lion_fx.py $sdk --native
```

**离线验证记录。** 成品 NRO 的 SHA-256 前缀为 `D6D99DFEA6EF`。以下数字来自调度器模拟或 ARM 回放。内存传递快照代替实际网络，不能测出联机时延、带宽和画面帧率。

- [调度器](../plugins/forntier-skills/tests/fx_scheduler.rs)在 10,000 场景帧中注入 1,000 万次空间请求并不断改变 256 项状态，发出 2,501 个特效包，其中 1,250 个为空间事件。最慢一组间隔 256 帧，低于 300 帧超时。八项稳定同组状态在 3,600 帧内共 40 包。此项没有同时渲染 256 个技能。
- [压力与猎猫](../plugins/forntier-skills/tests/peer_stress.py)验证四人混合名单、猎猫发出 512 组近远程面板的六个字段、猎猫观看与关闭显示、无插件 GU 接收端、切换身份、缺失入口和丢失开始或停止。640 帧内实际执行 2,560 次正会心判定，额外发送 161 包。每七包丢一包，余包重复和乱序传入，恰好播放 138 次。
- [双端光效](../plugins/forntier-skills/tests/peer_fx.py)检查三组资源实际提交、设置锁定、校准、切区、力尽和换人。[临时登记](../plugins/forntier-skills/tests/verify_fx_registry.py)覆盖挂点、闪光、空间编号 67、槽 255 和存档位 507，拒绝重复 E、重复槽、重复空间编号和无对应菜单的登记。

实机待核对同区四人混合队伍、房主切换、丢包和拥挤场景的表现。两端分别核对猎猫面板、队友光效、显伤、DPS 与控怪端实际扣血。

### 既有技能回放

v1.11.0 加入[饿狼+2](../plugins/forntier-skills/src/skills/garou/README.md)，仅开放 T116 的 E252，永久位 9。复用面板、回避查询、碰撞及同步入口。新增 `178AF4` 的正会心事件，合计 24 个战斗入口。手练和饿狼共享面板包高位。双方建议使用同一版。以下从独立仓库根目录运行，`$mods` 指向游戏的 mods，`$paired` 是待测双持插件路径。

```powershell
$sdk = "$mods/0-mhgu-sdk/romfs/nativeNX/plugins/mhgu-sdk.nro"
python plugins/forntier-skills/tests/verify_garou_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_skills.py $sdk --only garou --paired $paired --recomp ../MHGURecomp/MHGURecomp.exe
python plugins/forntier-skills/tests/verify_skills.py $sdk --only shuren
python plugins/forntier-skills/tests/accel_axe.py $sdk "$mods/4-xr-weapons/romfs/nativeNX/plugins/accel_axe.nro"
python plugins/forntier-skills/tests/verify_lion_fx.py $sdk --native
```

饿狼专项以标准 SDK 与已安装双持回放。完整联动回放使用与本地 ELF 符号匹配的双持 NRO，另传 `--utilities`、`--dps` 和 `--recomp`。核对基础会心恢复、两端独立开关、手练与饿狼同时发送、剑神双击一次报告、爆速斧后空翻和三组光效。离线回放不能验证游戏内实际外观或网络时延。

v1.11.1 的[剑神+3 双击](../plugins/forntier-skills/src/skills/kenshin/README.md#mhgu-utilities-双击显伤)、[怪奇追伤](../plugins/forntier-skills/src/skills/kaiki/README.md#mhgu-utilities-显伤)和反射仅适配 MHGU Utilities 的 `DamageNumbersV1` 与标准 SDK 的 `HunterDamageV2`。新增可选 GU 入口 `1770AC`，共 25 个。显伤插件内不安装 Hook。无需替换或修改共享 SDK 源码。

```powershell
$sdk = "$mods/0-mhgu-sdk/romfs/nativeNX/plugins/mhgu-sdk.nro"
$utilities = "$mods/5-mhgu-utilities/romfs/nativeNX/plugins/mhgu-utilities.nro"
python plugins/forntier-skills/tests/verify_skills.py $sdk --only utilities --utilities $utilities --paired $paired --dps $dps --recomp $exe
```

[成品回放](../plugins/forntier-skills/tests/utilities_display.py)核对两种加载顺序、来源开关、正负会心、蓝色追伤绘制、肉质阈值、最小伤害和可选入口缺失。检查 HDM2 各行之和等于部位结算，DPS 每击只收一次合计，控怪端按一次报告扣血。

v1.10.1 的[怪奇斩击斧异常瓶](../plugins/forntier-skills/src/skills/kaiki/README.md)复用手部攻击与命中事件，共 23 个战斗入口。使用标准 SDK 执行 `verify_skills.py <SDK> --only kaiki --paired <双持 NRO>`。核对毒瓶和麻痹瓶从 10/30 提升到 30/30，斧模式、禁瓶与其他瓶种不变，核对触发时的积蓄与物攻、剑神二段、狮子奋迅及结算后恢复。完整回放带 `--utilities`、`--dps` 和 `--recomp`，检查毒麻追击拆分、一次合计以及控怪端扣血。

开发边境技能时，依赖模组统一从 [super-wzk/mhgu-mods](https://github.com/super-wzk/mhgu-mods) 下载，记录模组名与版本。检查用户提供的边境 MHF-Z PC 客户端文件。缺少客户端或相关资源时，向用户索取文件或本机路径。PC 客户端仅供开发提取资源，玩家安装成品无需提供。

**原版技能有特效时，必须同步移植并随技能交付。** 逐项核实触发、命中、持续和结束等分支，从 PC 客户端提取对应特效。记录原版有无特效的依据、资源映射、离线回放和实机对照结果。缺文件或缺证据时标为待核实。

新增技能先看[新增技能规范](../plugins/forntier-skills/新增技能规范.md)，按[开发记录模板](../plugins/forntier-skills/templates/skill/README.md)记录原版证据、适配决定和验收结果。已有案例见[反射+4](../plugins/forntier-skills/src/skills/reflect/README.md)和[狮子奋迅](../plugins/forntier-skills/src/skills/lion/README.md)。菜单统一按[原版发动效果与档位](../plugins/forntier-skills/新增技能规范.md#技能名称与等级)命名。技能在 `src/skills/` 下定义，共用技能可按机制分组。复制[模板](../plugins/forntier-skills/templates/skill/mod.rs)后，在[注册表](../plugins/forntier-skills/src/skills/mod.rs)中声明模块并将完整 `Skill` 加入 `NODES`，需要独立开关时才添加 `MENU` 行。初始化与分发均按 T、E 升序。菜单按系统 T 升序、同系统按效果 E 升序排列，角色开关按永久存档位查找。

首次构建或特效资源、转换规则变化时，用下方命令读取边境 PC 客户端的 `dat/effect.bin`，以 GU 1.4 的 `w00.arc` 为模板转换光效。同时从同一客户端的 `dat/motion/plcom.mot` 和 `dat/mhfsdt.bin` 生成并校验踢击动作。资源和规则未变时可直接运行 `package.py` 复用转换结果。`--no-fx` 仅供测试。带 `--damage-trace` 生成独立诊断包，重启后筛选 `[FS4]`。当时普通包与诊断包共用 23 个战斗入口。现行入口见[战斗组件](../plugins/forntier-skills/README.md)。模型绘制由同进程的边境插件共用一个 `C90380` 钩子。

移植前先核对[公共事件表](../plugins/forntier-skills/新增技能规范.md#插件内部公共事件)。防御、接触、碰撞、受击、异常抗性、咆哮、武士道回避和面板计算均由[技能插件](../plugins/forntier-skills/src/skills/events/mod.rs)内部统一分发。技能在 `Skill.events` 中声明必需的 `Source`，复用现有来源无需新增 Hook 或修改 SDK。技能专用入口的签名和安装仅放在[公共入口表](../plugins/forntier-skills/src/skills/events/hooks.rs)，共享的 `E3FF8` 由[Adam SDK](../plugins/adam-sdk-runtime/src/lib.rs)按需校验安装，战斗组件通过回调接入。检查 `verify_registry.py` 的多订阅回放和 `verify_skills.py` 的实际安装次数、缺失签名与技能隔离。

v1.10.0 [蓄力威力提升+2](../plugins/forntier-skills/src/skills/charge_power/README.md) 在 `2B76CC` 记录攻击来源，在 `176AD0` 临时调整动作值与属性。沿用 23 个战斗入口。第九个菜单项启用翻页，检查旧存档、跨页编辑和取消。执行 `verify_skills.py <标准 SDK NRO> --only charge_power`，加 `--paired <双持 NRO> --recomp <重编译程序>` 检查双持共存、剑神追击、狮子奋迅蓄积与控怪端扣血。爆速斧用下方 `accel_axe.py` 回放。

v1.9.3 修复[剑神+3 的扩展武器详情](../plugins/forntier-skills/src/skills/kenshin/README.md)漏显示匠和底层类别为弓弩时的近战误锁。沿用 `E0DA0`。运行 `plugins/forntier-skills/tests/accel_axe.py <标准 SDK NRO> <XR 的 accel_axe.nro>`，保留 XR 包内的表和资源。分别核对村内详情、任务初始化、固定扣斩、满斩和非本机副本。

v1.9.0 的怪奇远程扩展复用接触和追击结算，新增 `1786A4`。使用 `--only kaiki` 回放弓、轻弩和重弩的异常积蓄、攻击、睡眠弹肉质、毒麻追击和普通弹箭对照。完整回放同时传 `--recomp` 和 `--utilities`，验证远程显伤事件及一次命中报告。

v1.8.4 用 `--only menu` 回放弓弩下反射与剑神的灰色开关、保留已保存值、编辑时换武器、普通和强制退出恢复原色、怪奇可选。使用 GU `5E635C` 的分组和 `550354` 的禁用色，替代调色板数据与绘制后端。

v1.8.3 配合双持 v1.2.3，`--only kenshin` 核对村内装备和原生详情副本的匠、原生技能共存及 25/50 点边界。加 `--paired <双持NRO>` 检查左右手分别截断到原上限。参见[村内匠和关闭规则](../plugins/forntier-skills/src/skills/kenshin/README.md)。

v1.8.2 配合双持 v1.2.2 修复[剑神+3 双持斩味](../plugins/forntier-skills/src/skills/kenshin/README.md)。用本次构建的双持 ELF 和 NRO 执行 `--only kenshin --paired <双持NRO>`。回放配对、主副手上限、进任务后补算、途中切换、实际副手等级查询和两栏装备详情。实机另查任务左上角、暂停菜单和第三方斩味显示。

v1.8.1 在 `9D89C` 追加可选显伤入口，保留原始合并结算。给完整回放同时传 `--paired`、`--utilities`、`--recomp`，检查双持异种麻痹、毒追击拆分、显伤入口缺失和控怪端实际扣血。

v1.8.0 新增[怪奇](../plugins/forntier-skills/src/skills/kaiki/README.md)，FSK1 位 7，直接子项 E495、E474 和 E071。复用面板、接触和狮子奋迅的武器映射，新增 `2ACFB8 / 16DC80 / 177554`。执行 `--only kaiki`，配套双持 v1.1.1 的 NRO 和本地 ELF 用 `--paired` 检查双持异种异常和短棍反转。使用 `--recomp` 检查毒追击和剑神二段合并同步。

v1.7.0 新增[剑神+3](../plugins/forntier-skills/src/skills/kenshin/README.md)，第 7 个菜单开关使用 FSK1 位 6。新增 `E0DA0` 和 `2AD2D8`，复用技能查询、碰撞开始与接触回调。通过 `--only kenshin` 验证磨刀与二段命中，加 `--paired <双持NRO>` 检查两种加载顺序。完整回放加 `--recomp <MHGURecomp可执行文件>` 可检查反射及剑神的双端命中同步。

v1.6.0 将四项复合技能和 16 项子技能统一为完整的 `Skill`。按[原版组合表](mhfz-skills.md#复合技能父子关系)记录直接子 E。父项可有独立逻辑，例如手练+2 的队友保护。编译时[解析父子引用](../plugins/forntier-skills/src/skills/graph.rs)，检查所有技能的循环、未知 E 和重复子项，汇总每个菜单项必需的事件。战斗时同一 E 每次事件只执行一次。一个菜单项缺少入口时，其他完整来源仍可生效。原六个开关、存档位和 16 个 Hook 保持不变。

复合技能遵守[子技能独立复用规范](../plugins/forntier-skills/新增技能规范.md#复合技能与独立复用)。v1.5.1 将豪放+3 的三项反应保护和状态异常无效【多种】的七项 GU 抗性拆成独立组件。毒无效同时声明两个来源。除臭、爆破耐性共享 GU 技能编号，按返回地址区分。注册回放将这十项和熟练四项逐一单开，再检查与各自复合项重叠、关闭及保存。原菜单、角色存档位和 Hook 总数不变。

[状态异常无效【多种】](../plugins/forntier-skills/src/skills/immunity/README.md) 复用 `2F0F04` 暂时屏蔽剧毒输入，新增 `2864C4` 公共查询，只在指定调用处授予抗性。[GU 回放](../plugins/forntier-skills/tests/immunity.py) 使用 `--only immunity` 检查全部毒级、其他抗性、非目标技能、扣血和两端开关。边境原表与 Vita 阈值见下方 `verify_immunity_frontier.py`。

[豪放+3](../plugins/forntier-skills/src/skills/gouhou/README.md) 复用 `2F0F04` 的未格挡事件，在原生伤害后免除风压与震动硬直。新增 `2F1918` 查询覆盖普通和骑乘咆哮。[GU 回放](../plugins/forntier-skills/tests/gouhou.py) 可用 `verify_skills.py <SDK的NRO路径> --only gouhou` 单独运行，检查 17 类反应、扣血、力尽、一次性耳栓、骑乘和两端开关。[狮子奋迅抗性回放](../plugins/forntier-skills/tests/lion_resistance.py) 可用 `--only lion_resistance` 单独运行。对照实际扣血、是否选择硬直动作与下一刻段位，覆盖耳塞、风压、耐震、复合技能、豪放+3 及狩技金刚之躯。原 `2F0F04` 同时分发结算前后的事件，未增加 Hook。适时防御和 GP 蓄积由 `lion.py` 验证。

[反射光效回放](../plugins/forntier-skills/tests/reflect_fx.py)由 `verify_skills.py` 的 `hit` 测试调用。格挡成功按关节 6 的原始坐标播放 `3010:32`，命中提交后才在最近点播放类型 44 的两个附加效果。[光效资源回放](../plugins/forntier-skills/tests/verify_lion_fx.py)检查两套资源的材质、图集及 GU 模型绘制，包含反射的逐帧换模和三种命中火花。实际透明边缘、亮度和叠加效果仍需实机查看。

[熟练](../plugins/forntier-skills/src/skills/udeki/README.md) 通过 `children` 引用[四个独立子技能](../plugins/forntier-skills/src/skills/components/mod.rs)。快吃复用 `2864C4`，移动与拔收刀共用 `29BF34`，真根性使用 `2F0C9C`。用 `--only udeki` 检查快吃、动作倍率、体力与耐力上限、麻痹及爆破、两端开关。注册回放另将四项单独挂到菜单，与复合开关并用，验证不重复加速。联机和实际移动距离需实机复核。

[手练+2](../plugins/forntier-skills/src/skills/shuren/README.md) 复用集中查询、碰撞时钟及受击事件，增加 `2B76CC`、`203C44`、`203C68`，分别处理徒手攻击与攻击面板收发。[GU 回放](../plugins/forntier-skills/tests/shuren.py) 使用 `--only shuren`，核对动作资源、蓄力、救援和攻击者开关。双端测试传递内存包，真实联机需另测。

[狮子奋迅回放](../plugins/forntier-skills/tests/lion.py)从 `17260C` 观察碰撞时钟，在 `2EECC4` 识别武士道成功。在 `16BE9C → 178B00` 返回后的 `16BEA0` 读取受击威力，结合 `2F0F04` 未格挡分支复核降段。SDK 首次注册怪物受击回调时会接管 `178B00`，用[怪物回调回放](../plugins/forntier-skills/tests/monster_hit.py)检查两种注册顺序。用[爆速斧回放](../plugins/forntier-skills/tests/accel_axe.py)验证原地格挡、同次攻击去重及伤害。`E3FF8` 在本机角色的面板计算中应用增益。[属性与双端测试](../plugins/forntier-skills/tests/lion_stats.py)覆盖 `E1FE4 → E6890`、独立弹药、双持副手和两个 GU 实例间 `203ADC → 203C68` 的原生攻击包。诊断记录 `lion stage=` 表示段位变化。

要追查反射伤害，详见[诊断字段](../plugins/forntier-skills/src/skills/reflect/README.md#反射伤害诊断)。测试用长枪虚表 `174B4F0` 经过 `2EE508` 成功分支，按 `17C11C` 提交，最终执行 `97DDC` 到 `9A828` 反应前，断言实际生命值和硬直。诊断只读 `status+1160` 的八个有符号伤害值和 `status+880` 的实际生命值。后续回调重新核对同一出生个体，目标变更时放弃观察。不要把伤害缓冲区、归属统计或显伤事件当作扣血凭据。

先用 `python tools/mhfz_skill_index.py 反射` 查系统、效果、辿异强化和等级。用 `python tools/mhfz_skill_index.py --check ../mhfz反编译文件/decompiled.c` 核对常量调用者。反射+4 是 `E518`。在 [技能索引](mhfz-skills.md#反射) 核对原版武器、型、偏移、半径及攻击行，用 `python plugins/forntier-skills/tests/verify_frontier.py ../mhfz主文件.elf` 回放边境程序。

```sh
python plugins/forntier-skills/tests/verify_charge_power_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_kaiki_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_kenshin_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_udeki_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_shuren_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_immunity_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_gouhou_frontier.py ../mhfz主文件.elf ../MHF/dat/mhfdat.bin
python plugins/forntier-skills/tests/verify_reflect_impact.py ../mhfz主文件.elf
python plugins/forntier-skills/tests/verify_lion_frontier.py ../mhfz主文件.elf ../mhfz反编译文件/mhfdat.bin
python plugins/forntier-skills/package.py --effect-bin ../MHF/dat/effect.bin --romfs ../MHGURecomp/data/romfs
python plugins/forntier-skills/tests/verify_registry.py
python plugins/forntier-skills/tests/verify_skills.py
python plugins/forntier-skills/tests/verify_skills.py <SDK的NRO路径>
python plugins/forntier-skills/tests/verify_lion_fx.py <SDK的NRO路径> --native
python plugins/forntier-skills/tests/lion_fx.py <SDK的NRO路径> <配套极型铳枪NRO路径>
python plugins/forntier-skills/tests/verify_skills.py <SDK的NRO路径> --purple <purple_lib.nro路径> --only menu
python plugins/forntier-skills/tests/verify_skills.py <SDK的NRO路径> --utilities <mhgu-utilities.nro路径> --only utilities
python plugins/forntier-skills/tests/verify_skills.py <SDK的NRO路径> --recomp <mhgurecomp.exe路径> --only hit
```

[反射显伤](../plugins/forntier-skills/src/skills/reflect/hit/display.rs) 在防御成功时保存部位行副本和最近点。碰撞后复验目标，以猎人身份同步调用 `170968`，此入口保留联机和 DPS 观察。下游 `176AD0` 只消费本次临时接触地址。其他命中保留四个寄存器参数、四个栈参数和返回值，跳板重放 `E92D4FF0 E24DD004`。反射接触使用类型 66，`+65` 位 0 避开特殊怪物分支，即使接触绕过拦截，原生处理也只记录接触。仅在本机控怪且本次未提交伤害时回退到直接提交。

反射按选中部位的打击肉质和 `9D6F8` 的实际正返回值向 HDM2 上报一次，伤害仍按防御时快照结算。[显伤回放](../plugins/forntier-skills/tests/utilities_display.py)检查反射事件来源。实机另查样式与飘字位置。安装包不分发第三方插件。

反射的归属 `9DD40`、命中标志 `status+1092`、部位伤害 `9D6F8` 和打击破坏值（虚表 +1036）都在同一次 `170968` 内提交。仅处理本机猎人。按结算时的怪物控制权分流，本机控制的目标仍用 SDK 的 `queue_part_hit`。远端目标按 GU 猎人碰撞调用原生部位结算，保留控制权，依靠内置延迟补偿同步。0.22.1 只接收 `set_id < 10000` 的目标。两端均须开启延迟补偿。原生分发不可用时只对本机目标回退，避免误报和重复提交。

[双端联机回放](../plugins/forntier-skills/tests/hitsync.py) 以本机 0.22.1 的 SHA-256 锁定版本，用两个独立的 x86-64 模拟环境运行发送端 `hit / report_send` 和控怪端 `hitsync_aux_received / en_apply`。在 ARM 与 PC 调用交界处回放实际长枪反射的状态变化。内存传输替代网络，时钟、系统调用和仇恨统计由测试替代。控怪端执行 GU `97DDC` 核对实际扣血，复查不重复消费。另测格挡、吼叫、双向控制权转交、角色和目标更换。实机还需核对两台设备的延迟补偿状态与控怪端 HP。

当前版本由 Adam SDK 将「Adam模组设置」追加到暂停主菜单末尾，村庄和集会所共 17 行，任务 14 行。进入设置后选择边境技能或队友技能特效页。原有「选项」索引保留 14 和 10，Purple-lib 的子菜单继续由它自己管理。下段描述早期版本。

GU 1.4 村庄和任务菜单的「选项」索引分别为 14 和 10。插件核对两张可写虚表 `177E424 / 177AEB8`，接管 +176、+156、+104、+140 的子菜单准备、填行、选择分发和提示。保留原虚表地址和原函数调用。只装基础 SDK 时显示「选项」「边境技能」「队友技能特效开关」。若 Purple-lib r34 已创建「Mod选项」，就在其下方追加后两行。返回时按原行数还原光标的绝对行号，避免最后一行被重置。SDK 的 `66F0A8` 和说明书均不变。

[边境技能列表](../plugins/forntier-skills/src/menu/list.rs) 在选中本插件的任一入口后借用第 31 号窗口。以 `1772C88` 的原始表和 `1772B0C` 的基础选项方法生成专用虚表，保留 GU 的显示、浏览、翻页和绘制。原生 `5E635C` 每页最多八行，第 8 类选项提供文字、二值开关、三项单独设置或四项全局设置。详情切换使用 54EDEC / 54EE34 重设分页，返回时恢复原页与原行。左下角用 `65E5BC` 和 `CommonMsg[14]` 写入三行以内的简介。编辑值暂存在窗口 +124，确认时才按角色槽写入。正常返回及强制退出均由窗口 +28 还原原表。

`--purple` 使用本地 Purple-lib r34 成品，分别验证插件的两种加载顺序、无其他设置和已注册设置、容量不足时保留原行。回放中的系统查询、设置提供者、绘制和存档由测试替代，安装包仅包含本插件和说明。

[GU 回放](../plugins/forntier-skills/tests/verify_skills.py) 使用本次成品、对应符号和 GU 1.4 ELF。需要 SDK 时只传入 `0-mhgu-sdk` 的 `mhgu-sdk.nro`。可选用与标准 SDK 匹配的极型太刀，附加 `--long-sword <极型太刀NRO路径>` 检查真实化解。覆盖原生选项列表、双列文字、左下角介绍、按槽读写、预览与取消、强制退出、零伤吼叫、盾斧与双剑 GP、排除勇气纳刀、半径边界、同区最近部位、七档斩味、怪物防御和连续命中。实机另查按键提示、页面排版、其他模组、判定位置和联机控制权。插件不改变任何武器的动作手册。

## 猎人装备组合扩页

[equipment-vault](../plugins/equipment-vault/README.md) 独立构建，依赖标准 SDK 和 Adam SDK。第 41 套起使用角色独立文件。见[入口、存档和限制](../plugins/equipment-vault/开发记录.md)。构建后运行 `python plugins/equipment-vault/tests/verify.py $sdk`，检查原版套装、自动翻页、装备格变动、异常保存和道具箱共存。单包不含 SDK，也不覆盖原有 NRO。

## 扩展道具箱

移植边境道具先读[单件移植流程](../plugins/extra-items/README.md)和[原版道具索引](mhfz-items.md)。按名称查出 F 编号，再查既有 GU 定义和实际效果。原表解析与检索回归使用 `python -X utf8 tools/tests/verify_mhfz_item_index.py`。

[extra-items](../plugins/extra-items/README.md) 由 [额外存档和新版道具箱](../plugins/extra-items/src/vault/mod.rs) 与 [新增道具注册表](../plugins/extra-items/src/items/mod.rs) 组成。新增道具参照[新增道具规范](../plugins/extra-items/新增道具规范.md)。运行需要标准 SDK 和 Adam SDK，双持可选。针对库存先读[迁移与存档](../plugins/extra-items/README.md)，按[道具验收](../plugins/extra-items/README.md)准备当次依赖。升级时将 item-vault 移出 mods，保留原有 item-vault-*.bin 和备份，停用旧版 999-ItemBox，保留同批 system 与 itembox_999.bin。运行以下命令，`$sdk` 指向已安装的标准版 NRO，`$mods` 为游戏 mods 目录。回放同时读取本次构建的双持 NRO。

```powershell
python plugins/adam-sdk-runtime/package.py
python plugins/paired-weapons/package.py
python plugins/extra-items/package.py
python plugins/extra-items/tests/manifests.py
python plugins/extra-items/tests/battle_return_frontier.py
python plugins/extra-items/tests/battle_return.py $sdk
python plugins/extra-items/tests/yellow_drug_frontier.py
python plugins/extra-items/tests/yellow_drug.py $sdk
python plugins/extra-items/tests/potion_g2_frontier.py
python plugins/extra-items/tests/potion_g2.py $sdk
python plugins/extra-items/tests/premium_whetstone_frontier.py
python plugins/extra-items/tests/premium_whetstone.py $sdk
python plugins/extra-items/tests/verify.py $sdk
python plugins/extra-items/tests/registry.py $sdk
python plugins/extra-items/tests/compat.py $sdk $mods
rustc --edition 2024 --test -O plugins/extra-items/tests/model.rs -o ../.build/vault-model.exe
& ../.build/vault-model.exe
```

默认使用构造的旧档。可给 verify.py 追加含 system 和 itembox_999.bin 的目录，只读核对本机第一条记录和 GU 1.4 对应箱区。已有 IV01 额外档时，用 `python plugins/extra-items/tests/upgrade.py $sdk $saveDir` 检查槽 0 的旧档格位，目录内的 system 和 item-vault-0.bin 应来自同次保存。测试只在内存写入。registry.py 在临时目录用模板构建测试插件，检查 SDK 首次注册道具时启用的入口、原版存档排除扩展道具、缺少定义时隐藏及恢复。兼容回放使用已安装的营地箱、报酬箱和自动补货，替代系统内存查询，检查观察到的 Hook 是否覆盖相同的 ARM 指令。实机检查日志中的 `[vault]` 和插件警告，验证卸载后原档能读取，重装后库存增减只合并一次。

首次迁移只认领唯一匹配的有效 IBX2 记录。回放覆盖匹配失败、重复命中、错误长度和文件头，检查按官方库存创建 IV01、原文件逐字节不变、重新保存与跨角色认领。已有 IV01 的损坏、猎人名冲突和无法判定的中断保存仍应触发保护。

数量回放同时检查取出菜单和详情栏的数字与颜色参数。总数 10000 时应显示红色 9999，选中余下的 1 件时单格仍显示 1。总数降到 9999 时恢复普通颜色。用模拟布局节点执行 GU 原生坐标读写，覆盖 9→10、99→100、999→1000、5859 重绘及回到 1 件，检查「×」与数字间距和纵坐标。实机复查两栏的颜色和排版，确认切换物品后没有残留红色。

[战斗回归球](../plugins/extra-items/src/items/battle_return/README.md)的边境回放在 F1537 分支入口设置寄存器和队伍，验证目标选择。GU 回放使用发行 ZIP 内的清单和对应 NRO，检查商店、动作 17、消耗、入口选择、切区请求、原版回归球和库存重读。队伍和场景由测试构造，联机同步及实际地图仍需实机验证。安装时同时保留 NRO 与清单，旧版 battle-ball 及其备份目录可能被自动加载。

战斗回归球 v1.2.1 的出生区回归执行 GU 写入场景 +74 和复制到 +73 的指令，覆盖营地 0、野外 1 和 3、同区入口、异区请求、无队友与过场拦截。保留首次换区前的出生区值，换区收尾后再检查 0xFF 空闲值，避免只模拟已经换过区的情况。

[剧毒【黄】](../plugins/extra-items/src/items/yellow_drug/README.md)的边境回放执行 F1548 起手、扣除和耐力上限结算。GU 回放检查四件共存、商店扣款、携带、打断、节食、强走药与旋律、上限和当前耐力、远端隔离、缺定义重读。可选联动先构建边境技能与双持，再运行 `python plugins/extra-items/tests/yellow_drug_garou.py $sdk`，检查饿狼+2 的会心变化、关闭和恢复耐力上限。实机另验显示、饮用音画、换区与双机同步。

[回复药G2](../plugins/extra-items/src/items/potion_g2/README.md)的边境回放执行 F4358 原版使用检查和回血分支。GU 回放同时扫描发行包的四份清单，检查商店共存、付款、整理、携带 10 瓶、满血禁用、两种动作、节食阈值、实际回血和扣除、远端隔离、缺定义保存与恢复。用标准 SDK 和本次构建的双持 NRO，界面、动作时钟、部分状态与音画由测试替代。实机另验双端、切区、买卖界面与喝药表现。

[高级高速砥石](../plugins/extra-items/src/items/premium_whetstone/README.md)的边境回放使用 PC 武器表与 Vita 指令核对起手和结算。GU 回放用标准 SDK 和发行包，执行商店付款、动作 90、快速研磨、扣除、回满、刚刃、满斩与远端隔离，比较普通砥石和速磨修改开关。另有可选联动回放，先构建配套的边境技能和双持，再运行 `python plugins/extra-items/tests/premium_whetstone_kenshin.py $sdk`，检查剑神保护刷新和到期。四件道具的清单共用[发行包读取夹具](../plugins/extra-items/tests/release_items.py)，回放内存与游戏存档隔离。

## 双持装备回放

当前武器系列以 `plugins/paired-weapons/package.py` 分发公共组件、双刀双持、穿龙棍肉质反转、武器日、武器纹章和边境武器配套六个独立 ZIP。先按[武器组件说明](../plugins/paired-weapons/README.md)完成验证。下列 v2 及更早的架构和目录说明仅用于历史回归。

v2.0 起由 [07 武器风味强化](../plugins/paired-weapons/README.md) 统一提供双持和短棍反转开关。[07 开发与回放流程](../plugins/paired-weapons/README.md)列出菜单、斩斧 F 武器日、双刀刃打术和配套包的验证命令。菜单在村内与任务中接续已验证的 05 选项处理，未增加 Forge 代码钩子。新武器逻辑通过 [WFL1](../crates/mhfz-sdk/src/flavor.rs) 查询设置，GU SDK 保持不变。

v2.3 的普通纹章使用 07 内部入口和可选 SigilFxV1。构建前设置 `MHFZ_DAT` 与 `MHGU_ROMFS`。v2.3.11 的 `package.py --effects` 重提取七组光效与四套声音，并核对八个配套 NRO。v2.3.2 整合版起默认发布一个目录，旧参数 --with-styles 仍兼容。`verify_batch.py <标准 SDK> <Vita ELF> <PC mhfdat.bin> <05 NRO>` 串行回放六种苍辉、原生招式、缓存、互动、任务结算及未匹配动作基线。片手刀刃与波的共同命中另跑 [verify_flavor.py](../plugins/sword-shield-extreme/tests/verify_flavor.py)。参见[本次接入记录](移植完成记录.md)。

v1.2.1 在 `57F558` 复用主手详情绘制入口。回放覆盖主手左右互换、毒与麻痹双异常、混合属性、原生异常强化和绘制后装备数据不变。

[双持装备插件](../plugins/paired-weapons/README.md) 不新增风格。运行 `python plugins/paired-weapons/package.py` 将主插件和八个已构建的武器插件打入同一 Adam 目录，再运行 `python plugins/paired-weapons/tests/verify_pair.py <SDK的NRO路径>` 核对两种加载路径、确认与取消、双剑两种主手的资源绑定、穿龙棍直接换装、双剑前两页主副手详情、左右手标记、三个锁定孔位、原生页数和防具切换、逐击字段、斩味和短棍反转。实机启动还要核对日志中 `main+307f20` 和 `main+57f558` 的注册结果，离线回放无法模拟 Forge 的解释器限制。

v1.0.4 配对回放覆盖毒 34／火 30 和雷 40／麻痹 22、雷麻配单毒、重复属性及四种异常。两种主手方向都需通过单手全值、双手物理和属性取平均、双手异常合计后取 70%（毒 34 与毒 40 分别验证 0、23、28、51，两件毒 34 都触发时验证 47）、无明确手别、同一击重复取值、异常分别触发及同时触发测试。执行 11BAD38、2ACFB8、302208 和 E2DB4，测试控制额外随机数，怪物回调由替身记录。详情回放执行 57F9BC 和 586574，检查副手毒 40、原版技能 78 生效后 49 及主手不变。未加载怪奇等第三方异常模组，需实机验证最终积蓄、特效、特殊会心及其他模组联动。

v1.0.5 通过原版 2AD288 检查左右手单击的实际扣斩、武器省斩、利刃与返还。用模拟直接写入 hunter+10100 复现追加命中返还，借副手斩味等级查询参数核对点数。覆盖两种主手、两次扣斩之间的外部变化、副手为零和正常恢复。未加载第三方追加命中插件。

双持回放只使用标准 `0-mhgu-sdk`。v1.1 在 WPN9（SHA-256 前缀 4887152C6842）上用测试武器注册并确认 equipped 返回 0x10011。检查服务标识错误时跳过反转，恢复后短棍 20 与 65 互换，长棍和远端猎人直通。仅测试环境适配注册夹具，插件查询真实服务。
