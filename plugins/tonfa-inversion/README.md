# Adam-2-穿龙棍肉质反转

[玩家使用说明](../../docs/guide/tonfa.md)

开发、验证和发行

依赖 Forge、标准版 0-mhgu-sdk、Adam-0-SDK 和 Adam-1-武器公共组件。安装穿龙棍及基础资源后可用。短棍只调整打击肉质，长棍与属性不变。配置位 1 与 756 分别控制反转和 50% 省斩。计算回调见 [inversion.rs](src/inversion.rs)。

从主菜单进入「Adam模组设置 → 武器风味强化」。注册项与默认值见 [src/lib.rs](src/lib.rs)。[公共说明与回放](../paired-weapons/README.md)。

在仓库根目录运行 `python -B -X utf8 plugins/paired-weapons/package.py` 统一生成版本一致且可单独安装的发行包。源代码编译可在本目录运行 `cargo forge build --release`。
