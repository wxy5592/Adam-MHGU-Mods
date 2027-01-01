# Adam-2-扩展道具 v1.7.0

[安装与升级](../../docs/adam.md) · [发布清单](../../RELEASE-CONTENTS.md) · [武器与派生](../../WEAPONS.md) · [道具使用说明](使用说明.txt)

在普通道具店购买以下四件道具。需要 Forge、随包标准版 `0-mhgu-sdk` 与 [Adam-0-SDK](../adam-sdk-runtime/README.md)。本插件没有独立设置页。

| 道具 | 边境编号 | GU 编号 | 基价 | 随身上限 | 效果 |
| --- | --- | ---: | ---: | ---: | --- |
| [战斗回归球](src/items/battle_return/README.md) | F1537 | 21537 | 500 z | 3 | 移动到队友区域的入口，优先选择有大型怪物的区域。无有效队友时不消耗。 |
| [剧毒【黄】](src/items/yellow_drug/README.md) | F1548 | 21548 | 500 z | 3 | 耐力上限降至 25，不扣体力。强走期间仍消耗，但不降低上限。 |
| [回复药G2](src/items/potion_g2/README.md) | F4358 | 24358 | 1000 z | 10 | 恢复自身 200 点体力，最多回到当前上限。 |
| [高级高速砥石](src/items/premium_whetstone/README.md) | F4750 | 24750 | 1000 z | 10 | 近战研磨一次回满斩味，生效前中断不消耗。 |

## 库存与升级

随包标准 SDK 负责道具箱和猎人装备箱（各 100 页，每页 100 格）、每格最多 9,999 件道具及 120 套猎人装备组合。[双刀配对](../paired-weapons/README.md#操作)另存于 `adam-dual-wield-*.bin`。

**从旧版升级前请完整备份同一次保存的 `save` 目录，并用副本核对库存和组合。** 新版标准 SDK 使用 `mhgu-sdk-*.json`，不会自动导入 `item-vault-*.bin`、`itembox_999.bin` 或 `equipment-vault-*.bin`。若数量或组合不符，请勿覆盖原档。回退时恢复同一批备份与原模组组合。

## 注册与打包

[入口](src/lib.rs)等待 Adam SDK 就绪，标准 SDK 通过 `ITM1` 处理道具注册。单件定义在 [src/items](src/items/) 的各子目录，共用[商店、动作和消耗入口](src/items/hooks.rs)。打包时 [package.py](package.py) 从各 `item.json` 生成四份清单。安装时保留 `extra-items.nro` 和 `table/item/extra-items/` 下的 `f1537.json`、`f1548.json`、`f4358.json`、`f4750.json`。

## 验证

按[构建说明](../../docs/build.md)准备开发环境。从仓库根目录运行以下命令，`$sdk` 指向随包的 `mhgu-sdk.nro`。回放还需本机 `mhgu/main.elf`、Adam SDK、武器公共组件及双持相关构建产物。

```powershell
python -B -X utf8 plugins/extra-items/package.py
python -B -X utf8 plugins/extra-items/tests/verify.py $sdk
```

[离线回放](tests/verify.py)通过内存存档检查道具注册、使用、切换角色、保存失败及旧文件保留。游戏内显示与双机表现需另行实测。
