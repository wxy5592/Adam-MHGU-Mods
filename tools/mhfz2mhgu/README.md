# mhfz2mhgu

开发流程 · 特效与声音 · [A=255 的适用条件及复验](../../docs/troubleshooting.md#fx-alpha-255)

当前武器纹章由 [Adam-2-武器纹章](../../plugins/weapon-sigils/README.md) 发行。下文的 07 是历史编号，转换仍由 `plugins/paired-weapons/package.py --effects` 统一调用。保留已有原始行号和命令。

07 v2.3.11 使用 `vacuum-effects <MHFZ_DAT> --gu-weapon <w00.arc> -o <输出目录>` 单独转换片手 3013:10。四层直线波沿用参数行 61 的速度，输出到 `frontier_vac`，Alpha 峰值限于 254。原有片手档案与苍辉蓝焰使用独立路径。

转换 Frontier 武器的动作、粒子、音频和 HUD，供 GU 1.4 风格插件打包使用。七把武器各自包含 `feedback.vib`，其中的三种手柄波形按 FZ 原版的强度和持续时间生成。CLI 还支持检查 PAC、导出通用模型和动作，以及构建包含外观资源的 ARC。

```sh
cargo run --release --manifest-path tools/mhfz2mhgu/Cargo.toml -- --help
cargo test --workspace --manifest-path tools/mhfz2mhgu/Cargo.toml
```

`effects` 模块也供[怪物转换器](https://github.com/super-wzk/mhgu-mods/blob/main/tools/mhfz-monster-port/docs/presentation.md)使用，可将 Frontier 发射器、粒子网格及纹理写成 GU PEL、EFL 及其依赖。特效网格省略 FMOD 渲染参数块时，导出为线性过滤、重复寻址的 GU 材质。

`sound::MonsterRequests` 解码共用请求表，在各怪物 SNP 中定位唯一有效的程序并按音符查找音区。每条波形按自身采样率编码为 GU 单声道 DSP ADPCM，同时生成 SBKR 和 SRQR。极吼的私有路径、绑定和原版触发时序见[怪物音效](https://github.com/super-wzk/mhgu-mods/blob/main/tools/mhfz-monster-port/docs/presentation.md)。

武器构建使用各插件的打包脚本，输入为 Frontier 的 `dat` 目录及 GU RomFS。见[开发指引](../../docs/build.md#本地输入和构建)和[武器风格移植流程](../../docs/reference/weapon-runtime.md#动作资源与时序)。

[mhf-resource](crates/mhf-resource) 读取 Frontier 的 PAC、模型、骨架、动作、场地表与 NSO 场景包（`stage`）及场地碰撞（`hits`）。[mhgu-resource](../../crates/mhgu-resource) 读写对应的 GU 资源（含任务二进制编解码 `quest`、场景碰撞 `sbc`、场景元数据 `stage` 及带顶点色静态场景模型/材质编码）。工具使用本地游戏输入，生成物由调用方指定输出路径。独立场地移植见 [mhfz-stage-port](https://github.com/super-wzk/mhgu-mods/blob/main/tools/mhfz-stage-port/README.md)。

## 粒子转换与换模验证

[粒子转换器](src/hunter_fx/native.rs)按同一目录拆分发射器、向量、颜色、整数键、短定义和宽定义。短定义把位移轨首值加到出生位置，后续交给 GU 积分。纯竖向移动保留相机基底。标记为 `0x40` 的粒子用区域尘色替换 RGB，Alpha 沿用源轨。目前使用构建时的基础区域色。

短、宽定义的换模分别对照 Vita `81F4BF40` 和 `81F4ED5E`。[整数键取样](src/hunter_fx/tracks.rs)按发射倍率缩放键时间，在每个双帧刻选择首个时间不小于当前年龄的模型。对循环轨先取余。连续相同模型合并为一段。GU 单层 EFL 只绑定一个模型，拆出的各段共享出生延迟与随机姿态。GU 从年龄 1 画到寿命末帧，源区间 `[start, end)` 对应 GU 的 `(start, end]`。等待中的段通过 `FZF` 第 4 位跳过零缩放绘制。

[宽定义](src/hunter_fx/wide.rs)按 Vita `81F47A58` 读取速度、角速度和缩放增量的基值与随机范围，三组起点分别在 +20、+44、+68，范围在各自基值后 12 字节。`81F4F50E` 与 `81F4F9B6` 每两帧先累加当前值，再应用 +14、+16、+18 的倍率轨。构建时写入基准曲线和随机偏差的累计系数。GU 在出生时提供随机样本，渲染每一帧时沿用这些样本。

[模型转换](src/effects.rs)按 FMOD 渲染块的第 1 号字选择顶点色或逐材质漫反射色。前者按 0–255 归一化，后者写入 GU 的 `CBMaterial` 并把顶点色设为中性。第 8 号字为 1 或 2 的层关闭雾。换模、分格图和烘焙图集按原始网格编号绑定。粒子定义的混合模式优先于网格的默认混合。

| 模型参数偏移 | 用途 |
| --- | --- |
| +114、+116 至 +127 | `FZR` 标记、共享缩放、宽定义系数表相对偏移、换模组和分段顺序。短路径须在 +114 前结束 |
| +128 至 +135 | 原有 `FZD1` 镜头偏移轨 |
| +136 至 +143 | `FZF`、绘制标志和深度淡化阈值。标志位 5 关闭雾，位 6 禁止写深度，位 7 在缺少深度图时只绘制一次 |

构建大剑、穿龙棍、斩斧和 SDK 后，在仓库根目录运行 `python3 tools/tests/verify_frontier_mesh_tracks.py`。回放从本地 `target/assets` 读取原表，在 Vita 执行取样函数，逐帧核对 GU 成品的模型、空帧、重叠和结束时间。覆盖 `4011:0` 的两种倍率、`4012:0` 的延迟宽定义和 `4014:26` 的 0.6 倍率。

## 主要子命令与模块

| 子命令 / 模块 | 用途 |
| --- | --- |
| `weapon-model` | 从 MHA 武器包按成员名取出 PAC，将 FMOD/FSKL/贴图转为 GU 的 MOD/MRL/TEX。 |
| `magnet-spike-icon` | 从 `mhf.bin` 导出磁斩锤 64×64 武器图标 TEX。 |
| `magnet-spike-battle` | 导出磁斩锤动作/武器 ARC、HTS、音效表 `frontier_ms_sound.flse`、状态表 `magnet_spike.fmsa` 及粒子路由。 |
| `shuren-motions` | 从 PC 客户端提取手练+2 的回旋踢、飞踢，用男女猎人骨架生成同一份 GU LMT，并校验 `mhfsdt.bin` 的踢击行。 |
| `garou-effects` | 从 MHF-Z 的 `effect.bin` 提取饿狼+2 正会心的模型 0 与图集 3，重建 `41:16:2` 两层命中闪光。 |
| `katsu-effects` | 与 `reflect-effects` 参数相同。转换 3010 组 6–9、模型 37 的免伤闪光和 `sound/common01.snd` 请求 114，输出独立的 frontier_katsu 粒子和声音资源。 |
| `moushin-effects` | 与 `reflect-effects` 参数相同。读取 `effect.bin` 的 3017:21、19、22、20、32、31 和同目录 `sound/common01.snd` 的请求 89，生成[猛进](../../plugins/forntier-skills/src/skills/moushin/README.md)三段光效及本机提示音。 |
| `hiden-effects` | 从 PC effect.bin 转换[剑王格挡](../../plugins/forntier-skills/src/skills/hiden/great.md)的 13:21（模型 64、65）和[钝器兽瞬击](../../plugins/forntier-skills/src/skills/hiden/hammer.md)的 13:35（模型 74、81、38、59），各六层。 |
| `reflect-effects` | 从 MHF-Z 的 `effect.bin` 取反射 +4 的格挡闪光 `3010:32` 和类型 44 的命中模型。 |
| `lion-effects` | 从 MHF-Z 的 `effect.bin` 取狮子奋迅的升档和持续粒子，转换 3020 组第 1–4 项。 |
| 通用武器转换（`src/hunter.rs` 等） | 导出各极之型武器动作、音效、粒子、HUD 与 `feedback.vib` 手柄震动波形。 |

`weapon-model` 从 MHA 武器包按成员名取出 PAC，将 FMOD 网格、FSKL 骨骼和原贴图转换为 GU 的 MOD、MRL 和 TEX。磁斩锤打包脚本提供资源路径与材质模板。[磁斩锤构建](../../plugins/magnet-spike/README.md)

## 边境技能转换

`lion-effects "$MHFZ_DAT/effect.bin" --gu-weapon "$MHGU_ROMFS/nativeNX/arc/player/quest/w00.arc" -o OUTPUT_DIR` 输出 `routes.bin` 和 `geometry.arc`。源文件的 PAC 成员 18 存放发射器，成员 0 和 1 提供网格与贴图。转换后按选择器 1、2、3、4 排列，分别供满档升档、普通升档、满档持续和普通持续效果使用。保留各层出生等待，按 60 Hz 运行曲线。仅 `frontier_lion` 的 3020 选择器 3、4 关闭深度淡化，避免贴身光效在无深度图时向猎人后方偏移。升段选择器 1、2 仍保留原始阈值。[边境技能构建脚本](../../plugins/forntier-skills/skills_fx.py)解包到私有资源路径 `effect/frontier_lion/`。[资源回放](../../plugins/forntier-skills/tests/verify_lion_fx.py)用 `--native` 核对 GU 原生绘制，传入 SDK 的 NRO 路径可检查插件成品。

`reflect-effects` 使用相同参数，指定单独的输出目录。路由 0 把 `3010:32` 的 9 层展开为 30 个 EFL，保留两组换模时序。路由 1 为命中模型 76，路由 2–4 为随机火花 32–34，后四条按 30 Hz 运行。三个透明度阈值分别写入独立图集副本。技能脚本将资源解包到 `effect/frontier_reflect/`，将路由表保存为 `reflect.bin`。详见[反射光效](../../plugins/forntier-skills/src/skills/reflect/README.md#反射光效)。

`cargo run --locked --release -- shuren-motions <MHF的dat目录> -o kicks.lmt` 读取 `motion/plcom.mot` 的 487/587 与 486/586 两对动作层，写入槽 0、1、128、129。正式打包由[技能脚本](../../plugins/forntier-skills/package.py)调用，输出到 `player/mot/frontier_shuren/kicks.lmt`。

## 各武器的转换依据

- [磁斩锤的动作、贴图和音库](../../plugins/magnet-spike/docs/implementation.md#模型音库与粒子产物)
- [穿龙棍的循环与握把](../../plugins/tonfa/docs/implementation.md#动画转换)
- [铳枪的炮击与声音](../../plugins/gunlance-extreme/docs/implementation.md#转换产物)

### 07 普通招式纹章

`sigil-effects <effect.bin> --gu-weapon <w00.arc> -o <输出目录>` 提取 87/3 使用的 3013:12，生成两层 EFL、PEL、资源和路由。使用 [07 打包脚本](../../plugins/paired-weapons/package.py) 的 `--effects` 可重做转换并校验两层路由。

同样参数的 `azure-effects` 提取 3013 的十四条路线、70 层蓝焰。片手剑的长和极长对应 2、3，其他五种见[适配表](../../docs/移植完成记录.md#v23-接续)。转换为单次发射，07 每 42 GU 帧更新，并在装备变化时清理。`scatter-effects` 提取 3017:0 两层。

以下命令的首个参数用边境客户端 dat 目录，其他参数不变。由 07 的 `package.py --effects` 统一执行并检查路由与资源。原客户端文件只读，发行包内只含转换结果。

| 命令 | 效果 | 声音 |
| --- | --- | --- |
| `drill-effects` | 3013:8 的四层长枪突进 | we03 第 22 项 |
| `cluster-effects` | 3004:3–6 的附着和地面、空中爆炸 | we01、we05 的 43、44 |
| `cut-arc-effects` | 4005:3、2 及 0:352 的切断曲射 | we10 的 0、4、8 |

## 激励状态图标

在转换器目录运行 `cargo run --locked --release -- encourage-hud <MHF/dat> -o <输出文件>`。读取 PC `mhf.bin` 的成员 20 和 2，核对序列 17、18，导出 DRM1 两层 20×20 RGBA 和 81 帧透明度。此工具只用于原版研究。边境技能 1.26.2 起不再打包大秘传图标。

## 大秘传状态图标

在转换器目录运行 `cargo run --locked --release -- hiden-hud <MHF/dat> -o <输出文件>`。读取 PC `mhf.bin` 成员 2 的 256×512 图集，从 (220,276) 取 20×20 原色 RGBA，输出 1604 字节的 HDH1。带 `--effect-bin` 的边境技能打包流程自动调用并校验摘要。图集索引、原版显示比例及回放见[大秘传图标](../../plugins/forntier-skills/src/skills/hiden/hud.md)。
