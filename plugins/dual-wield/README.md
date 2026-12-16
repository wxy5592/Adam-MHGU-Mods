# Adam-2-双刀双持

[玩家使用说明](../../docs/guide/dual.md)

开发、验证和发行

依赖 Forge、标准版 0-mhgu-sdk、Adam-0-SDK 和 Adam-1-武器公共组件。可单独用于 GU 原生双刀。选择两件双刀分别装备，独立控制 50% 省斩。配置位 0 与 755。由公共组件提供配对存档，兼容扩展道具旧档。

从主菜单进入「Adam模组设置 → 武器风味强化」。注册项与默认值见 [src/lib.rs](src/lib.rs)。[公共说明与回放](../paired-weapons/README.md)。

在仓库根目录运行 `python -B -X utf8 plugins/paired-weapons/package.py` 统一生成版本一致且可单独安装的发行包。源代码编译可在本目录运行 `cargo forge build --release`。
