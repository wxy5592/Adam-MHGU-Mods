# Adam 构建与检查

[项目首页](../README.md) · [安装指南](adam.md) · [发布单元](../tools/adam_modules.json)

## 本地输入和构建

准备 Rust nightly、rust-src、cargo-forge 和 Python 3.11 或更高版本。插件以 GU 1.4 的 ARM32 环境为目标，回放使用 Unicorn 2。游戏输入和生成物均留在本机。

| 输入 | 用途 |
| --- | --- |
| `MHFZ_DAT` | 本地 MHF-Z PC 客户端的 dat 目录 |
| `MHGU_ROMFS` | GU 1.4 RomFS 根目录，下一层为 nativeNX |
| `mhgu/main.elf` 和 `mhfz/eboot.bin.elf` | 按回放及资源工具要求提供 |
| 登记版分目录 ZIP | 核对武器表、获取同版插件和[准备煌黑龙折叠姿态](../plugins/alatreon-fold/README.md) |

## 单插件构建

本版保留三个批次的接口，依赖由各自的 Cargo 清单指定。

- `crates/runtime/` 对应标准 SDK 换区修复版，不含 Z 位服务。
- `crates/companions/` 对应合入 Adam 配套逻辑的大剑、太刀、片手剑、双刀、铳枪、斩斧 F、磁斩锤和穿龙棍。
- `crates/` 下其余编译库供 Adam 玩法、轻弩、大锤和资源转换工具使用。

进入目标插件目录运行 `cargo check --release --locked`。有 `include_bytes!` 的插件先按[各插件说明](../plugins/README.md)用本地数据准备 `target/assets` 等输入。资源转换器为 `tools/mhfz2mhgu`。编译 NRO 使用 `cargo forge build --release`，同一批次的控制器与转换资源配套使用。已有成品与这份源码的编译检查分开核验，未逐个复建并比对全部二进制。

## 整合包与归档

在仓库根目录查看已登记的 32 个发布单元，或对从发行页下载的原 ZIP 运行以下命令。派生表输出目录需为空，检查时指定刚生成的目录。

~~~sh
python -B -X utf8 tools/adam_full_overlay.py --list
python -B -X utf8 tools/adam_weapon_tree.py Adam-MHGU-Mods-2026.12.27.zip target/weapon-guide
python -B -X utf8 tools/adam_weapon_tree.py Adam-MHGU-Mods-2026.12.27.zip target/weapon-guide --check
~~~

[发布登记](../tools/adam_split_release.json)保存分目录版的 SHA-256。增量重打包还需要同一批次的内部单目录基线、逐文件清单及本地生成资源，源码仓库未附这些构建输入。旧 `package_adam.py` 面向历史布局，不能单独还原本版发布包。

## 安装和验证

参见[安装步骤](adam.md)、[已知限制](guide/issues.md)和[各项回放](validation.md)。线下回放不覆盖实机联机、画面、音效和个人存档。
