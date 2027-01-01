# 插件索引

[项目首页](../README.md) · [安装与升级](../docs/adam.md) · [发布清单](../RELEASE-CONTENTS.md) · [武器与派生](../WEAPONS.md) · [构建](../docs/build.md)

## Adam 模组

分目录版将 32 个发布单元装入 16 个目录。请按[安装指南](../docs/adam.md)保留上游基础包和 `1-frontier-weapons`，使用随包的 `0-mhgu-sdk`。道具箱、猎人装备箱与装备组合的扩容由标准 SDK 提供。

[Adam SDK 运行时](adam-sdk-runtime/README.md)负责设置菜单和角色配置，开发接口见 [Rust SDK](../crates/adam-sdk/README.md)。在暂停菜单末页打开「Adam模组设置」，即可调整已注册的项目。

| 功能 | 插件与说明 |
| --- | --- |
| 技能与战斗 | [边境技能与战斗组件](forntier-skills/README.md)提供 27 系技能、48 个基础档，另有 20 种辿异强化。 |
| 武器风味强化 | [武器公共组件](paired-weapons/README.md)管理[双刀双持](dual-wield/README.md)、[穿龙棍肉质反转](tonfa-inversion/README.md)、[武器日](weapon-day/README.md)和[武器纹章](weapon-sigils/README.md)。 |
| 物攻上限 | [游戏平衡调整](game-balance/README.md)支持固定值或按武器原始攻击力设置百分比。 |
| 道具 | [扩展道具](extra-items/README.md)在普通道具店增加 4 件商品，直接在游戏内购买和使用。 |

## 武器

### 新增武器合集

[武器表](../WEAPONS.md)列出 6 类武器的 132 个节点，含净新增 112 个、名剑路线改编 16 个和沿用上游的 4 个。磁斩锤与穿龙棍的扩充装备表在 `Adam-新增武器合集`，控制器和合并资源在 `Adam-1-武器基础资源`。

- 装备与外观可查[名剑路线与烤肉斩锤](frontier-relics/README.md)、[绝帝征剑斧【圣王】](guan-axe/README.md)、[雷狼龙武器](zin-weapons/README.md)、[煌黑龙磁斩锤](alatreon-fold/README.md)、[蚀日背负](eclipse-carry/README.md)和[黑龙邪眼](fatalis-gaze/README.md)。
- 属性效果可查[武器复合属性](frontier-elements/README.md)与[蚀日同击龙毒](stygian-spike/README.md)。数据补丁及所属目录见[完整清单](../RELEASE-CONTENTS.md#全部发布单元)。

### 极之型控制器

前六项由 `Adam-1-边境武器配套` 提供，磁斩锤、穿龙棍由 `Adam-1-武器基础资源` 提供。轻弩、大锤分别在 `10-light-bowgun-extreme`、`11-hammer-extreme`。FZ 编号对应源表与动作文件，GU 类型对应装备和派发，风格 ID 用于注册与选择。

| 插件 | 源编号与动作文件 | GU 类型 | 风格 ID | 开发与排查 |
| --- | --- | ---: | ---: | --- |
| [大剑](great-sword-extreme/README.md) | 0 · `w00.mot` | 0 | 10 | [蓄力、精防、辉烈剑](great-sword-extreme/docs/implementation.md) |
| [双剑](dual-blades-extreme/README.md) | 6 · `w06.mot` | 11 | 11 | [鬼人、分段取消、刃打](dual-blades-extreme/docs/implementation.md) |
| [太刀](long-sword-extreme/README.md) | 7 · `w07.mot` | 7 | 12 | [化解、瞬斩与解放](long-sword-extreme/docs/implementation.md) |
| [斩斧 F](switch-axe-extreme/README.md) | 12 · `w12.mot` | 8 | 13 | [变形、双槽、吸收](switch-axe-extreme/docs/implementation.md) |
| [单手剑](sword-shield-extreme/README.md) | 4 · `w04.mot` | 1 | 14 | [刃药、盾击与真空波](sword-shield-extreme/docs/implementation.md) |
| [铳枪](gunlance-extreme/README.md) | 9 · `w09.mot` | 9 | 15 | [炮击与点火](gunlance-extreme/docs/implementation.md) · [故障](gunlance-extreme/docs/troubleshooting.md) |
| [磁斩锤](magnet-spike/README.md) | 13 · `w13.mot`、`w13w.mot` | 16 | 16 | [战斗入口](magnet-spike/docs/battle.md) · [验收](magnet-spike/docs/validation.md) · [故障](magnet-spike/docs/troubleshooting.md) |
| [穿龙棍](tonfa/README.md) | 11 · `w11goku.mot` | 17 | 17 | [空中派生与龙气](tonfa/docs/implementation.md) · [故障](tonfa/docs/troubleshooting.md) |
| [轻弩](light-bowgun-extreme/README.md) | 5 · `w05.mot` | 6 | 19 | [操作手册](light-bowgun-extreme/src/manual.txt) |
| [大锤](hammer-extreme/README.md) | 2 · `w02.mot` | 2 | 20 | [操作手册](hammer-extreme/src/manual.txt) |

### 共用操作

原生武器在装备箱切换风格。支持持刀冲刺的武器可向同一方向连推两次摇杆，中间回中。具体招式、肩键组合与道具栏优先级请查对应武器的操作表和游戏键位设置。
