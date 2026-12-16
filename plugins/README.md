# 插件索引

[项目首页](../README.md) · [移植流程](../docs/README.md) · [构建与安装](../docs/build.md) · [验收记录](../docs/validation.md)

## Adam 模组

[玩家手册](../docs/guide/README.md) · [安装清单](../docs/adam.md) · [按技能反查来源](../docs/guide/skills/组合.md) · [按武器查纹章](../docs/guide/sigils/README.md)

[安装指南](../docs/adam.md) · [Adam SDK 运行时](adam-sdk-runtime/README.md) · [Rust 接口](../crates/adam-sdk/README.md)

[边境技能](forntier-skills/README.md)、[游戏平衡调整](game-balance/README.md)与武器功能共用暂停主菜单末页的「Adam模组设置」。[扩展道具](extra-items/README.md)直接接入原生道具箱。保留 Forge、标准版 `0-mhgu-sdk` 和 `Adam-0-SDK`，再按[加载顺序](../docs/adam.md#加载顺序)添加编号 1 的共享组件和编号 2 的玩法。

开发先查[Adam SDK](adam-sdk-runtime/README.md)和[程序集成与发行](../docs/development.md#adam-sdk-与合集验收)。各模块的工作流如下。

- [技能与战斗组件](forntier-skills/README.md)、[扩展道具与道具箱](extra-items/README.md)、[物理攻击力上限](game-balance/README.md)。
- [Adam-2-装备箱与装备组合](equipment-vault/README.md)已纳入 Adam 合集，也可单独安装。测试版提供猎人装备组合自动加页，仍保留原版和 SDK 两个装备箱。
- [武器公共组件](paired-weapons/README.md)、[双刀双持](dual-wield/README.md)、[短棍肉质反转](tonfa-inversion/README.md)、[武器日](weapon-day/README.md)、[武器纹章](weapon-sigils/README.md)。刹那之守护额外需要[战斗组件](forntier-skills/README.md)，可不装技能注册器。
- [边境武器配套](../docs/porting/weapons.md#weapon-companions)提供下表前八种武器的控制器。选择相应 AGENTS 和 README 核对极型联动。爆速斧单独走探险流程。

## 武器

[武器公共组件](paired-weapons/README.md)按角色管理双刀双持、穿龙棍短棍肉质反转、八种极之型武器日与普通纹章。四项功能独立安装，极型效果共用一份边境武器配套。参见[原版效果与进度](../docs/mhfz-weapon-flavor.md)。

点击武器名查看操作和构建命令。FZ 编号决定源表和动作包，GU 类型决定装备与派发，风格 ID 用于注册和角色选择。三者分别记录。

八把边境武器共用[边境装备控制器组](../crates/mhfz-sdk/src/weapon.rs)，一次只启用当前武器的成员。核对[标准运行时](mhgu-sdk-runtime/README.md)版本。使用 Adam 时按配套流程更新控制器，保留上游资源。风格、装备和存档编号保持不变。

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


### 共用操作

六种原生武器在装备箱切换风格。持刀时向同一方向连推两次摇杆，中间回中，进入持刀冲刺。刹停中可先推一次，恢复行动时再推一次。两次都在刹停结束前完成时需重新双推。冲刺和刹停时可发动已蓄满的狩技。方向、肩键与道具栏的实际优先级以各武器操作表和游戏键位设置为准。
