# Adam-2-双刀双持

[安装与升级](../../docs/adam.md) · [发布清单](../../RELEASE-CONTENTS.md) · [武器与派生](../../WEAPONS.md) · [双持操作](../paired-weapons/README.md#操作)

启用 Forge、随包的 `0-mhgu-sdk`、`Adam-0-SDK` 和 `Adam-1-武器公共组件` 后，可在「Adam模组设置 → 武器风味强化 → 双刀」分别调整双持与 50% 省斩。两项初始开启，支持 GU 原生双刀。

在装备箱前 20 页选择两件双刀，先选的一件为主手。武器公共组件按角色将配对另存到 `savedata:/adam-dual-wield-{0..2}.bin`，无需扩展道具。读档时会核对格号、武器编号与强化等级。关闭双持、换套装或移动武器后，请重新配对。

## 开发与验证

[注册器](src/lib.rs)使用配置位 0 和 755。在本目录运行 `cargo forge build --release` 可单独编译。从仓库根目录运行 `python -B -X utf8 plugins/paired-weapons/package.py` 可生成武器公共组件与四个可选插件，依赖准备和验证见[构建与回放](../paired-weapons/README.md#构建与回放)。
