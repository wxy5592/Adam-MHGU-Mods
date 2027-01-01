# Adam 武器公共组件 v3.2.2

[安装与升级](../../docs/adam.md) · [发布清单](../../RELEASE-CONTENTS.md) · [武器与派生](../../WEAPONS.md) · [验证清单](测试说明.txt)

在暂停菜单选择「Adam模组设置 → 武器风味强化」，按 A 进入武器页。左右翻页，选中设置后按 A 编辑，左右调整，A 保存，B 取消或返回。只显示已注册的功能。村庄、集会所和任务共用当前角色的配置。

## 安装

请按[分目录版安装指南](../../docs/adam.md)配置 Forge、随包的 `0-mhgu-sdk`、`Adam-0-SDK` 和 `Adam-1-武器公共组件`。升级前备份完整存档与模组，把旧控制器和旧版独立 Hook 配套移到 `mods` 外，保留上游 `1-frontier-weapons`。

| 可选组件 | 作用与依赖 |
| --- | --- |
| [双刀双持](../dual-wield/README.md) | 原生双刀也能配对。双持和 50% 省斩分别设置，初始开启。 |
| [穿龙棍肉质反转](../tonfa-inversion/README.md) | 需要穿龙棍本体和资源。短棍打击反转与 50% 省斩分别设置，初始开启。 |
| [武器日](../weapon-day/README.md) | 对应极之型生效，十种武器分别保存，初始关闭。 |
| [武器纹章](../weapon-sigils/README.md) | 含特效和声音。通用纹章支持原生武器，部分专用效果需要对应极之型。 |

**控制器分布**　`Adam-1-边境武器配套` 提供大剑、太刀、片手剑、双刀、铳枪和斩斧 F，`Adam-1-武器基础资源` 提供磁斩锤和穿龙棍。两个目录都排在 `1-frontier-weapons` 之后。轻弩和大锤分别使用 `10-light-bowgun-extreme` 与 `11-hammer-extreme`。[各武器操作和源码](../README.md#极之型控制器)可按武器名查阅。

### 秘传

同时启用武器公共组件、`Adam-1-战斗组件` 和 [Adam-2-边境技能](../forntier-skills/README.md)即可设置，无需武器日或纹章。14 类武器各有 4 档，初始关闭。例如大剑可选「关 / 剑王 / 皆传 / 达人 / 未熟」。可先设置其他武器，装备对应武器时才生效。

秘传保存在边境技能的角色配置 `savedata:/05-forntier-skills-{0..2}.bin`（`FSK1`）。按武器查阅[秘传说明](../../docs/guide/hiden/README.md)。

### 刹那之守护

启用武器纹章与 `Adam-1-战斗组件` 后，在对应武器的「专属强化」中选关、小、中或大，默认大。小的有效期和间隔分别为 6、10 帧，中和大为 8、8 帧。只有大自带反击。联动反射另需边境技能。

大剑、片手剑、长枪、铳枪、盾斧、穿龙棍在防御起手触发。太刀用极之型化解，斩斧 F 用吸收防御，磁斩锤用斩击反击或打击精防，双刀用勇气防御点。穿龙棍长短形态共用一个开关。各武器仍须满足原动作的防御条件。详见[判定和回放](../forntier-skills/src/skills/setsuna.md)。

## 普通纹章

本版提供 9 项通用纹章和 58 行专用设置。按武器分开保存，详见[武器强化表](../../RELEASE-CONTENTS.md#武器强化)和[纹章手册](../../docs/guide/sigils/README.md)。

- 苍辉适用于片手剑、长枪、大剑、太刀、双刀、大锤。联机时双方应使用同版公共组件、武器纹章和特效。队友的苍辉显示与边境技能的队友特效开关分开。
- 铳枪可同时启用炮击变化与炮击强化。缩容会裁去超额装填，扩容后需要重新装填。装备详情显示生效的炮型和等级。
- 轻弩九个弹种分别配置，另有 J 槽延长、散弹打击化与扩散弹大爆炸。具体选项见[轻弩纹章](../../docs/guide/sigils/轻弩.md)。

## 公共服务

[注册协议](../../crates/mhfz-sdk/src/flavor/component.rs)使用 `AWP1` 注册四类功能，`AWH1` 通知宿主，控制器通过 `WFL1` 查询设置。[公共组件](src/components.rs)负责派发，菜单条目见 [list.rs](src/menu/list.rs)。

- [武器设置](src/menu/storage.rs)沿用 `savedata:/07-forntier-weapons-{0..2}.bin`（`FWP1`）。双刀和穿龙棍的省斩选项分别占用 755、756 位。
- [双刀配对](src/persistence.rs)通过 Adam SDK 另存到 `savedata:/adam-dual-wield-{0..2}.bin`（`ACF1`），无需扩展道具。`paired::SaveV1` 仍提供 `DB01` 接口。
- `paired::OffhandV1`（`OFF1`）只在本机副手重算期间认领临时对象，供[游戏平衡调整](../game-balance/README.md)识别。

## 操作

开启双持后在「更改·出售装备」中更换双剑。确认第一件后，在游戏内弹窗用方向键选择「双手更换」「左手」「右手」，按 A 确认。先选的手为主手。选择单手后，回到原装备箱移动光标和翻页，选另一件双剑交给剩下的一只手。第一件和其他类型的装备变暗且不能确认。按 B 取消整次换装，保留原配对。只有一件时可选「双手更换」。

先选的武器提供孔位、装饰品、防御和装备技能。配对由公共组件按角色记录，读档时检查主手装备位置、两件双剑的格号、编号与强化等级。不匹配时不恢复。装备组合只记录主手，换套装、移动、出售或强化后请重新配对。副手没有独立的原版已装备标记。

恢复配对时仅检查原生装备箱前 2,000 格。请将两件双刀都放在前 20 页内。关闭双持会解除配对，重新开启后需要再选一次。

## 装备详情和斩味

双剑配对后进入暂停菜单的「装备详情」，选中武器。前两页都是主手在上、副手在下。第一页显示各自的攻击、会心和斩味等信息，等级行最右端标明「左手」或「右手」，保留原版「插槽」文字。副手孔位固定显示 ---，不修改实际装备或装饰品。第二页分别显示两件双剑的原版说明。选中防具时隐藏下框，原版页数不变。

任务左上角的斩味数值显示剩余点数和计入匠的上限。两件武器的总点数相同时，颜色分布仍可不同。

## 结算

- 单手命中按该件武器两项原值计算，异常分别判定。双手或没有明确手别的近战命中按两把武器分别计算物理与属性伤害后取平均。双手命中时，异常各自独立判定，同种异常先合计成功项，再取 70% 并向下取整。毒 34 和毒 40 同时触发时合计 51（动作倍率为 1）。双手弹刀采用较高斩味等级，保留动作的弹刀豁免。异种异常分别积蓄。额外异常不重复触发物理伤害，也不保证有第二套特效。强制异常模组可能改写游戏判定表。
- 两手各自应用匠和斩味等级。每次实际斩味损耗同步扣除，回复时各自封顶。开启对应的省斩开关后，双刀（含未配对）和穿龙棍各有一次 50% 免耗判定，未生效时继续原有 GU 流程。利刃对通常的单点消耗再判一次。
- 短穿龙棍按当前可用部位的打击肉质，以最高值加最低值减去命中部位值。长棍、队友、属性、异常和独立的断尾积蓄不反转。

## 换装排查

若选择双刀后直接换装，请先核对 `adam-sdk.nro`、`paired-weapons.nro`、`dual-wield.nro` 的加载日志和双持开关。再查 `main+71808c`（装备箱输入）、`main+5b91e8`（装备箱图标）、`main+16c0c8`（命中）与 `main+57f558`（详情绘制）的入口。替换后完全退出并重开游戏。

## 验证边界

换装弹窗、提示和网格使用 GU 原生界面。仅任务中的双斩味条使用 Forge ImGui 叠加层。收刀与持刀复用 GU 两个模型槽。双剑在模型绑定时替换副手，要求副手使用原版 w11 资源命名。自定义资源、同模型或未重新触发绑定时可能沿用主手外观。装备预览、其他玩家看到的副手及装备组合没有单独同步。尚未实机确认模型、界面、特殊动作和最终伤害取整。双手按物理、属性和会心系数加权，再由 GU 执行一次最终取整。与两次完整结算各自取整后求平均可能有差异。原版特殊会心、特殊斩味扣除和非武器槽的追击需另测。

## 构建与回放

按[构建指南](../../docs/build.md)准备 Rust nightly、rust-src、cargo forge 和 Python。资源转换时将 `MHFZ_DAT` 设为本机边境客户端的 `dat` 目录，`MHGU_ROMFS` 设为包含 `nativeNX` 的 GU ROMFS 根目录。以下命令从仓库根目录运行。

**只生成资源并编译公共组件**。首条命令转换并检查七组特效和配套音效，写入编译所需的 `target/*/routes.bin`，将解包后的资源放到纹章暂存目录。

```powershell
python -B -X utf8 plugins/paired-weapons/package.py --assets-only
Push-Location plugins/paired-weapons
cargo forge build --release
Pop-Location
```

**构建公共组件和四个可选插件**。以下命令可独立运行，自动准备缺少的资源。在 `plugins/paired-weapons/dist/发布/v3.2.2-Adam-012/` 生成五个组件 ZIP 和 `SHA256SUMS.txt`，不含极之型控制器或完整分目录版。

```powershell
python -B -X utf8 plugins/paired-weapons/package.py
```

加 `--effects` 可强制重新转换资源。已有同版五个 NRO 时才使用 `--no-build`。`--legacy-hooks`、`--hook-update`、`hook_assets.py` 的旧配套打包流程和 `package_setsuna.py` 的独立整合包仅供历史版本核对，不用于当前分目录版。

**离线回放**还需 Unicorn、本机 `mhgu/main.elf`、Adam SDK 和对应插件的 NRO 与符号。`$sdk` 是随包的 `mhgu-sdk.nro`。秘传需要战斗组件和边境技能，批量回放另需边境 ELF、`mhfdat.bin` 和 `frontier-combat.nro`。

```powershell
python -B -X utf8 plugins/paired-weapons/tests/verify_pair.py $sdk
python -B -X utf8 plugins/paired-weapons/tests/verify_components.py $sdk
python -B -X utf8 plugins/paired-weapons/tests/verify_hiden_menu.py $sdk
python -B -X utf8 plugins/paired-weapons/tests/verify_batch.py $sdk $frontierElf $mhfdat $combat
```

苍辉专项由 `verify_batch.py` 调用。`azure_pc.py` 和 `azure_emitter_frontier.py` 直接读取与 `mhfdat.bin` 同目录的原版 `effect.bin`，分别回放边境插值和发射程序。`azure_mesh.py`、`azure_material.py` 与 `azure_continuity.py` 比对打包目录中的模型、贴图及 GU 在 30 和 60 帧下的绘制参数。`azure_target.py` 继续运行至 GU 材质选择与绘制目标绑定，比较输入 Alpha 254、255 的分支。离线环境使用模拟绘制目标，实机仍要核对站立时的整圈蓝焰和转身时的跟随。
