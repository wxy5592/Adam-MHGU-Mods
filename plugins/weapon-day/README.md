# Adam-2-武器日

[八种武器的实际加成与发动条件](../../docs/guide/day.md)

开发、验证和发行

依赖 Forge、标准版 0-mhgu-sdk、Adam-0-SDK 和 Adam-1-武器公共组件。另装 Adam-1-边境武器配套与其基础资源。八个极之型控制器读取按角色和武器保存的 WFL1 设置，默认关闭。

从主菜单进入「Adam模组设置 → 武器风味强化」。注册项与默认值见 [src/lib.rs](src/lib.rs)。[公共说明与回放](../paired-weapons/README.md)。

在仓库根目录运行 `python -B -X utf8 plugins/paired-weapons/package.py` 统一生成版本一致且可单独安装的发行包。源代码编译可在本目录运行 `cargo forge build --release`。
