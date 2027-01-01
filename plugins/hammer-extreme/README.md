# 极之型大锤

分目录版由 `11-hammer-extreme` 提供 `hammer_extreme.nro`，本次发行文件的 SHA-256 前八位为 `134ecd79`。

[安装与升级](../../docs/adam.md) · [控制器源码](src/lib.rs) · [游戏内手册](src/manual.txt)

GU 1.4 原生大锤的独立风格。保留原有大锤装备和其他风格，新增「极之型大锤」及三格狩技。单装需要 Forge 和标准版 `0-mhgu-sdk`。选择大锤后在风格列表切换，在猎人笔记中查看三页操作指南。

## 操作

| 起手 | 输入 | 后续 |
| --- | --- | --- |
| 收锤移动 | X | 拔锤上挥，接纵振、横挥或蓄力 |
| 持锤 | X / A | 纵振三连，或横挥后接纵振、蓄力 |
| 持锤站定 | 按住 R | 回转蓄力，松开后在下一次终结窗口打出末击。第三圈起末击威力达到上限 |
| 持锤推杆 | 按住 R | 移动蓄力。摇杆回中可继续原地蓄力，松 R 或按 X 释放，按 A 转横挥 |
| 持锤 | 同向双推摇杆，中间回中 | 拔刀冲刺。按 X 砸击，按 R 边跑边蓄力，B 翻滚，Y 收锤 |
| 冲刺蓄力 | 松 R / X / A | 按阶段释放或接横挥 |
| 翻滚后半 | X / A | 接纵振或横挥，侧滚后接对应方向的动作 |

原地回转不消耗耐力，耐力为零也能起手或继续回转。持续按住 R 可以继续打出每圈的攻击，达到最高档后不会强制收招。

普通蓄力和冲刺蓄力到达最高阶段后继续蓄会掉档。二阶段释放时，推杆可接回转连击，原地则为砸地。回转连击可以反复按 X 续接，A 转终结。空中攻击沿用 GU 的原生操作。

## 可选联动

本体独立运行，Adam 为选装。武器日开启时，按边境程序的气绝 ×1.5 处理。使用配套时还可接入瞬击、蓄力威力、移动蓄力、上挥与挥击纹章，以及苍辉长度。具体开关由相应组件管理。

**最高档回转末击的基础气绝**有一处差异。单装本体或仅加武器公共组件时，标准 SDK 上限为 127。启用支持大锤的 Adam 战斗组件后可在该次结算恢复边境的 130。这个差异仅影响回转末击的 SDT 259，三档末击的动作值仍为 10、70、160。

## 构建与验证

先按[开发指引](../../docs/development.md)准备本机环境，在独立仓库根运行。游戏客户端和原版数据均只读。

```powershell
& $python -B -X utf8 plugins/hammer-extreme/package.py $env:MHFZ_DAT $env:MHGU_ROMFS
cargo +nightly test --manifest-path plugins/hammer-extreme/Cargo.toml --locked --offline --target x86_64-pc-windows-gnu --lib
& $python -B -X utf8 plugins/hammer-extreme/tests/verify_source.py "$root\mhfz主文件.elf"
& $python -B -X utf8 plugins/hammer-extreme/tests/verify_hammer.py $sdk
& $python -B -X utf8 plugins/hammer-extreme/tests/verify_package.py $sdk
```

`--assets-only` 可只准备转换输入。完整构建在 `dist/hammer-extreme`，可单独装载。最后一项测试依赖其余七个原生风格与标准 SDK 的现成发行目录，使用本插件的临时目录。散装本体和合集内的同名控制器只保留一份。

[开发记录与验收边界](../../docs/porting/hammer-extreme.md)列有表行、动作路由和待实机确认项。
