# Adam-2-武器纹章

**[按武器查效果](../../docs/guide/sigils/README.md) · [通用纹章](../../docs/guide/sigils/通用纹章.md) · [刹那之守护](../../docs/guide/sigils/刹那之守护.md)**

开发、验证和发行

依赖 Forge、标准版 0-mhgu-sdk、Adam-0-SDK 和 Adam-1-武器公共组件。发行包自带特效和声音。通用纹章可用于 GU 原生武器。专属极之型效果需要 Adam-1-边境武器配套与原资源。刹那之守护另需 Adam-1-战斗组件。

从主菜单进入「Adam模组设置 → 武器风味强化」。注册项与默认值见 [src/lib.rs](src/lib.rs)。[公共说明与回放](../paired-weapons/README.md)。

在仓库根目录运行 `python -B -X utf8 plugins/paired-weapons/package.py` 统一生成版本一致且可单独安装的发行包。源代码编译可在本目录运行 `cargo forge build --release`。
