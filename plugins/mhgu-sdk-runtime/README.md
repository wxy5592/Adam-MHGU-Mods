# 标准 SDK 运行时

该目录对应分目录覆盖版使用的非 Z 位标准运行时，含换区时的扩展装备记录检查。目标为 GU 1.4，编译依赖见 [Cargo.toml](Cargo.toml) 和[构建说明](../../docs/build.md)。

在本目录执行 `cargo forge build --release`。成品在发行包中提供为 `0-mhgu-sdk/romfs/nativeNX/plugins/mhgu-sdk.nro`。游戏中只加载一份标准 SDK，Adam 设置服务另由 [Adam SDK](../adam-sdk-runtime/README.md) 提供。

[安装指南](../../docs/adam.md) · [公共回放脚本](tests/gu_replay.py) · [上游许可](../../LICENSE.upstream)
