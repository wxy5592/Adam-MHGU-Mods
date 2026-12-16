# MHF-Z 道具原表与检索

[道具移植](../plugins/extra-items/README.md) · [库存与存档](../plugins/extra-items/README.md) · [新增道具规范](../plugins/extra-items/新增道具规范.md) · [读取工具](../tools/mhfz_item_index.py) · [共用解码](../tools/mhfz_dat.py) · [回归](../tools/tests/verify_mhfz_item_index.py)

本机 PC 客户端有 **16,701 个编号槽**，范围 F0 至 F16700，共 16,501 个不同日文名。包含空槽、重复名和开发预留项。完整索引从本机原表生成，不随仓库或模组分发。

名称也可能指装备技能时交叉查[猎人技能索引](mhfz-skills.md)。精确唯一匹配先查既有清单、原表与实际获取及使用分支。仅模糊命中或有多个规格时先列 F 号和区别请用户确认。编号命中不代表已移植，完成范围以[插件说明](../plugins/extra-items/README.md)和单件记录为准。回放和发布见[构建与验收](../plugins/extra-items/README.md)。检索本身不需要加载游戏插件。

## 本机命令

从工作区根目录打开 PowerShell，工具读取 `MHF/dat/mhfdat.bin`，用仓库已有的 Rust ECD 和 JKR 读取器在临时目录编译解码程序。

```powershell
$root = (Get-Location).Path
$env:CARGO_HOME = "$root\.build\cargo"
$env:RUSTUP_HOME = "$root\.build\rustup"
$env:Path = "$env:CARGO_HOME\bin;$root\.build\zig;$env:Path"
$env:CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER = 'rust-lld'
$python = "$root\.build\py\python.exe"
$mods = "$root\MHGURecomp\mods"
$sdk = "$mods\0-mhgu-sdk\romfs\nativeNX\plugins\mhgu-sdk.nro"
Set-Location "$root\Adam-MHGU-Mods"
```

以下命令按需执行。日常定位用名称与 F 编号，`--export` 只用于本地导出，最后一条用于索引回归。

```powershell
& $python -X utf8 tools/mhfz_item_index.py "根性札" --check --refs
& $python -X utf8 tools/mhfz_item_index.py "毅力符G"
& $python -X utf8 tools/mhfz_item_index.py F1546 --refs
& $python -X utf8 tools/mhfz_item_index.py GU21313
& $python -X utf8 tools/mhfz_item_index.py --check --export
& $python -X utf8 tools/tests/verify_mhfz_item_index.py
```

- `1546`、`0x60A`、`F1546` 均查边境编号，`GU21546` 反查映射。名称按全半角、大小写和常见异体字归一，精确命中排在相关项前。默认最多显示 15 项，可用 `--limit 50`。简中简称可补入 `ALIASES` 并加回归。匹配数量不等于有效物品数。
- `--export` 写工作区 `.build/mhfz-items.tsv`，UTF-8 BOM、制表符分隔，原说明内换行转为 `\n`。含 F、GU 候选、原名、中文提示、别名、占位提示、三个偏移、字段原值、36 字节十六进制行与原说明。每次查找重新读取客户端。
- `--dat` 可指定同一版本的原文件或解码文件。`--translation` 指定含 ja、zh、ptr 的本地目录。默认查找 PC 目录下的 `MHF External tool 5.39d-0822`，只读数据。日文块与解码后 `0xBE0` 起的 3,325,472 字节逐字节比对，中文块和指针块核对哈希，按 `ptr[0x1DAAD0 + 4×F] - 1` 取中文偏移。Windows 另转简体辅助搜索。缺省目录缺失或校验不符时仍可查日文、编号及内置别名。F16700 的中文提示有名称，原名却是占位，不能凭提示认定已实装。
- `--mods` 可指定安装目录。扫描仓库 `plugins/*/materials.json`、`plugins/extra-items/src/items/*/item.json` 单件清单和本机 `mods/*/romfs/nativeNX/table/item/**/*.json`，输出同号文件。清单可能未启用，Rust 动态注册和其他生成来源仍需查源码与运行日志。

## 已核对的版本和结构

原文件 SHA-256 为 `593c418fa1408b76f655f0bb8d7df8aa307cd89613a7734eb057a175825a4da5`。解码后 26,454,976 字节，SHA-256 为 `9331becf8fad14237f9dbd714c876863d79817ae6497aa9ff9291b26917b8814`。其他版本需重新定位和校验。下列为解码后文件偏移，指针均为小端 u32，文本按 CP932 读到 NUL。

| 数据 | 头部指针及目标 | 第 F 项 |
| --- | --- | --- |
| 参数 | `+0xFC → 0xBAC5A0` | `0xBAC5A0 + 36×F`，末行后 12 字节对齐，下一表 `+0xA70 → 0xC3F240` |
| 原名 | `+0x100 → 0xB9C0A0` | 读取 `0xB9C0A0 + 4×F` 处的文本指针 |
| 原说明 | `+0x12C → 0xB8BB40` | 跳过 24 项，读取 `0xB8BBA0 + 4×F` 处的文本指针 |

边境 Vita 反编译中从 `dword_82BB48C0` 追表，名称入口见 `0x81028490`。下表地址为边境函数线索。移植时按对应分支重核运算与单位。

| 行偏移 | 原值用途 | 核对入口 |
| --- | --- | --- |
| +2、+3 各 u8 | 稀有度与携带数 | `0x812B5AFE`、`0x812DD5D6` |
| +5、+6 各 u8 | 图标与颜色 | `0x8131BB70`、`0x8144CAC0` |
| +12 u32 | 买价，部分路径存在右移一位 | `0x81403A20` |
| +16 u32 | 卖价 | `0x81379AB8` |

`+1` 标志及其余字段保留原始值。携带原值存在 255，GU 自定义行只允许 1 至 99。稀有度、图标、颜色、价格和类别需对照 GU 表与实际显示。F1313 原始稀有度 4、图标 9，仓库现有素材行使用 6、12，不能直接照抄原始字节。

## 可复核的样例

| F 编号 | 原名 | 参数偏移 | GU 候选 | 核对重点 |
| --- | --- | --- | --- | --- |
| 7 | 回復薬 | 0xBAC69C | 20007 | 携带 10、买卖原值 66 和 7，先核对 GU 原生物品 |
| 1313 | 飛竜種の翼 | 0xBB7E44 | 21313 | [已有素材行](https://github.com/super-wzk/mhgu-mods/blob/main/plugins/em110-supremacy-doragyurosu/materials.json)，避免重复注册 |
| 1546 | 根性札 | 0xBB9F08 | 21546 | 名称 0x2A88C5、说明 0x23DC99，持有和消耗调用者 0x81742C8C |
| 1548 | 劇薬【黄】 | 0xBB9F50 | 21548 | [剧毒【黄】](../plugins/extra-items/src/items/yellow_drug/README.md)，动作 88，`818276F2` 向 `81843FDC` 传入 −450，耐力上限最低 75（显示 25） |
| 4358 | 回復薬Ｇ２ | 0xBD2A78 | 24358 | [回复药G2](../plugins/extra-items/src/items/potion_g2/README.md)，动态扣除 0x81823B26，跳表分支 0x818267DC |
| 4360 | 根性札グレート | 0xBD2AC0 | 24360 | 强化版，持有和消耗调用者 0x81742EF4 |
| 4392 | 支給用根性札 | 0xBD2F40 | 24392 | 另核对支给品回收 |
| 4750 | 高級高速砥石 | 0xBD6198 | 24750 | [高级高速砥石](../plugins/extra-items/src/items/premium_whetstone/README.md)，别名「高级高速磨刀石」。动作 97，动态扣除 `817E0ACC`，回复量 `817E0CFC` |

`--refs` 在查询词后使用，可追加 IDA 导出路径。默认扫描 `../mhfz反编译文件/decompiled.c`，按函数边界找 `0x818412EE` 持有数量和 `0x81841CCA` 数量增减的第二个常量参数。需进一步检查参数符号、触发条件、表驱动分派与间接调用。没有命中不能据此判定没有效果。表中的 GU 编号仅代表映射关系。
