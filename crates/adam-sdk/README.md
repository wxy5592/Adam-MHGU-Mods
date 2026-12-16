# adam-sdk

开发流程 · [注册与回放](../../plugins/adam-sdk-runtime/README.md) · [合集验收](../../docs/development.md#adam-sdk-与合集验收)

适用于 GU 1.4 ARM32 的 Rust `no_std` 编译接口。游戏进程只加载一份 [Adam SDK 运行时](../../plugins/adam-sdk-runtime/README.md)。本地依赖路径为 `../../crates/adam-sdk`，只在 Forge 初始化线程和游戏线程使用。跨 NRO 回调采用 C ABI，所有注册字符串和函数在进程期间保持有效。

```rust
#[forge::entry]
fn main() {
    adam_sdk::when_ready(register);
}

extern "C" fn register() {
    if !adam_sdk::menu::register(40, c"游戏平衡调整", c"设置物理攻击力上限。", menu::attach) {
        forge::log::prelude::warn!("settings page unavailable");
    }
}
```

- 每个客户端仅在初始化入口调用一次 `when_ready`。服务未加载时排队，重复的运行时无法替换原服务。回调不跨进程或卸载边界。
- `menu::register` 接受次序、标题、说明和 `unsafe extern "C" fn(owner: u32, panel: u32) -> bool`。按次序和标题排序，最多 256 项，拒绝空标题与重复标题。子页需初始化自身的视图并替换 panel 的虚表，失败时保留原表。SDK 切换游标并绘制首屏。浏览状态的最外层 B 先清理自定义颜色和状态，再调用 `menu::back(panel)`。强制退出由子页的 hide 恢复原生虚表。
- `slot()` 返回 0、1、2 或 None。配置键为 1 到 48 个 ASCII 字母、数字、下划线或短横线。每槽 32 个 u32，`config::load` 缺文件时返回全零，`config::store` 成功后再更新内存值。内容插件管理自己的数据版本和字段范围。
- `input::adjust` 接受整数、上下限、原生按下掩码和连发掩码。左减右增，两侧同时按下保持当前值，到边界停止。
- `stats::register_skill` 与 `stats::register_limit` 各支持一个分发器。通过 `E3FF8` 同步处理原生装备面板，禁止缓存本次调用收到的装备指针。技能分发器必须执行一次 SDK 传入的原函数。
