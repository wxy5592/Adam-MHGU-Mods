# Adam-MHGU-Mods

为 **MHGURecomp · GU 1.4** 提供边境武器、技能和按角色保存的玩法设置。当前分目录版支持 **10 种极之型武器**、**27 系边境技能**，并提供 **132 个武器节点**。

**[下载分目录整包](https://github.com/wxy5592/Adam-MHGU-Mods/releases/tag/adam-2026.12.27)**　·　[安装与升级](docs/adam.md)　·　[玩家手册](docs/guide/README.md)　·　[反馈问题](docs/guide/faq.md#反馈问题)

## 从这里开始

1. 退出游戏，备份 `save` 和原有 `mods`。准备 Forge 和[上游标准全套](https://github.com/super-wzk/mhgu-mods/tree/0f76432b9c780df37a0de1ccea74eff04a1abcae)，保留 `1-frontier-weapons`。
2. 在发行页下载 **Adam-MHGU-Mods-2026.12.27.zip**。将其中的 `mods` 合并到游戏根目录，按《推荐加载顺序.txt》核对现有目录。旧版用户请先看[升级步骤](docs/adam.md)。
3. 在暂停菜单末页打开「Adam模组设置」。装备与道具仍从游戏中的工房、商店和道具箱进入。

## 这版有哪些内容

| 玩法 | 内容与查询入口 |
| --- | --- |
| [武器与派生](WEAPONS.md) | 较上游净增 54 个磁斩锤、57 个穿龙棍、1 个斩斧节点。另有 16 个名剑改编节点及 4 个上游基础节点。可按名称查询生产、派生与满级面板。 |
| [极之型](plugins/README.md#武器) | 大剑、太刀、片手剑、双刀、铳枪、斩斧 F、磁斩锤、穿龙棍、轻弩、大锤。 |
| [边境技能](docs/guide/skills/README.md) | 27 系共 48 个基础档，含[复合技能查询](docs/guide/skills/组合.md)、[辿异强化](docs/guide/skills/强化.md)和队友特效设置。 |
| [武器强化](docs/guide/sigils/README.md) | 9 项通用纹章、58 行专用设置、[武器日](docs/guide/day.md)、[14 系秘传](docs/guide/hiden/README.md)和[刹那之守护](docs/guide/sigils/刹那之守护.md)。 |
| [双刀双持](docs/guide/dual.md)和[穿龙棍肉质反转](docs/guide/tonfa.md) | 左右手分别选装双刀，短棍按反转后的打击肉质结算。两类武器各有独立省斩开关。 |
| [扩展道具](docs/guide/items.md)和[装备管理](docs/guide/equipment.md) | 4 件商店道具、扩容道具箱和装备箱、120 套猎人装备组合。 |
| [物攻上限](docs/guide/balance.md) | 可以按固定数值或武器基础物攻的百分比调整。 |

[32 项完整发布清单](RELEASE-CONTENTS.md) · [兼容性](docs/guide/compatibility.md) · [更新记录](CHANGELOG.md) · [已知限制](docs/guide/issues.md)

## 源码与致谢

本项目基于 [super-wzk/mhgu-mods](https://github.com/super-wzk/mhgu-mods)。感谢上游项目和各位贡献者。详见[致谢与来源](CREDITS.md)和[上游许可](LICENSE.upstream)。

源码归档供开发使用。编译部分插件需要从本地游戏数据生成资源，输入文件不随源码提供。参见[构建与检查](docs/build.md)、[插件索引](plugins/README.md)和[开发文档](docs/README.md)。
