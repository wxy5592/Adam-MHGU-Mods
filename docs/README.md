# Adam 开发文档

[项目首页](../README.md) · [玩家手册](guide/README.md) · [按组件查源码](../plugins/README.md)

| 工作 | 入口 |
| --- | --- |
| 准备环境、独立构建、合集验收 | [构建](build.md) · [Adam 工作流](development.md#adam-sdk-与合集验收) · [回放与验收](validation.md) |
| 接入菜单和战斗事件 | [Adam SDK](../crates/adam-sdk/README.md) · [运行时](../plugins/adam-sdk-runtime/README.md) · [战斗组件](../plugins/forntier-skills/combat.md) |
| 技能与道具 | [技能规范](../plugins/forntier-skills/新增技能规范.md) · [技能索引](mhfz-skills.md) · [道具规范](../plugins/extra-items/新增道具规范.md) · [道具索引](mhfz-items.md) |
| 武器强化 | [武器日](mhfz-weapon-flavor.md) · [纹章原表](mhfz-sigils.md) · [秘传](mhfz-hiden.md) · [接入记录](移植完成记录.md) |
| 控制器和资源 | [配套控制器](porting/weapons.md) · [武器动作](reference/weapon-runtime.md) · [资源转换](../tools/mhfz2mhgu/README.md) |
| 排查与维护 | [故障排查](troubleshooting.md) · [已知限制](guide/issues.md) · [更新玩家手册](../tools/adam_guide/README.md) |

## Adam 开发入口

Adam 组件使用独立的打包入口。部分研究记录沿用早期包名，涉及其他项目的测试依赖需要自行准备。当前安装范围和版本以[安装指南](adam.md)为准。
