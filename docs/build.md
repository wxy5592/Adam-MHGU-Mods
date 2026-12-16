# Adam 构建与检查

[项目首页](../README.md) · [安装指南](adam.md) · [开发指引](development.md#adam-sdk-与合集验收)

## 本地输入和构建

从仓库根目录运行命令。使用 Python 3.11 或更高版本，回放依赖 Unicorn 2，可用 `uv sync --frozen` 准备。构建需 Rust、各插件指定的 nightly 和 rust-src、cargo forge。先用 `cargo forge --help` 检查环境。

| 输入 | 用途 |
| --- | --- |
| `MHFZ_DAT` | 自备的边境 PC 客户端 dat 目录，按需提取原表、动作、声音、特效 |
| `MHGU_ROMFS` | GU 1.4 RomFS 根目录，下一级为 nativeNX |
| `mhgu/main.elf` 与 `mhfz/eboot.bin.elf` | GU 和边境回放所需本地输入 |
| 标准版 `mhgu-sdk.nro` | 由上游 0-mhgu-sdk 提供，按各脚本要求传入路径。部分回放默认从 plugins/mhgu-sdk-runtime/dist 下读取 |

仅检查玩家手册可直接运行 `python -B -X utf8 tools/adam_guide.py --check`，无需游戏数据。

## 单插件构建

按[各插件说明](../plugins/README.md)准备依赖，运行对应 package.py。八种配套武器先分别构建，再由武器公共组件统一打包。首次生成或更新资源时检查各包的特效参数。

## 整合包与归档

按[构建顺序和联调](development.md#adam-sdk-与合集验收)准备全部组件，再用 `python -B -X utf8 tools/package_adam.py` 和 `python -B -X utf8 tools/package_adam.py --check` 生成及检查合集。tools/package_release.py 为共享归档函数的来源，不能代替 Adam 合集脚本。

## 安装和确认

参见[顺序与依赖](adam.md)和[存档与卸载](guide/saves.md)。生成 ZIP 不会安装到游戏。

## 解码原表

参考[技能索引](mhfz-skills.md)、[道具索引](mhfz-items.md)和[转换器](../tools/mhfz2mhgu/README.md)。原始客户端、反编译输出、转换产物和日志不要加入版本库。
