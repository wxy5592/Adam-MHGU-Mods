# 极之型轻弩

分目录版由 `10-light-bowgun-extreme` 提供 `light_bowgun_extreme.nro`，本次发行文件的 SHA-256 前八位为 `56555be1`。

[安装与升级](../../docs/adam.md) · [控制器源码](src/lib.rs) · [游戏内手册](src/manual.txt)

[操作与配装](../../docs/guide/light-bowgun.md) · [移植与源表](../../docs/porting/light-bowgun-extreme.md) · [专属纹章](../../docs/guide/sigils/轻弩.md) · [铳杰](../../docs/guide/hiden/轻弩.md)

在装备箱给现有轻弩选择「极之型轻弩」，保留三个狩技槽。独立运行需要 Forge 和标准版 `0-mhgu-sdk`。轻弩本体使用私有资源，可与原有八个控制器共存。将独立包的 `mods/10-light-bowgun-extreme` 放到游戏的 mods 下，只加载一份。无需覆盖上游公共归档、配套或 SDK。

## 默认操作

先选一款弹仓容量至少两发、没有速射的通常弹。普通射击和瞄准沿用 GU。确认出弹时 J 槽立即显示，游标先停在左端，后坐越大起步越晚。等游标进入黄色成功区再按下一次。每次成功追射会重开一个窗口。

| 时机 | 按键 | 动作 |
| --- | --- | --- |
| 持弩站立或走动 | 同方向推两次，中间回中 | 冲刺。松开刹停，B 回避，Y 收弩 |
| 冲刺 | X ／ X+A | 冲刺装填 ／ 滑行回避 |
| 持弩 | X+A | 近战敲击，可接三段 |
| J 成功区 | A | 精准追射，锁定首发射角 |
| J 成功区 | 左右+A ／ X+A | 水平回避射击 ／ 终结射击，结束连段 |
| J 成功区 | X | 精准装填 |
| J 成功区 | 左右+B | 侧跳，斜向也按对应侧处理。可再向左或右跳一次 |
| J 成功区 | 回中或向后+B | 后跳一次。J 槽显示期间向前+B 不跳、不翻滚 |
| 铳杰、持弩站立或走动 | R+Y | 使用所选道具，按 GU 资格判定，成功退出瞄准。单按 Y 收弩 |
| 超速射组末 | A | 衔接下一组，组内多一枚，每组只消费一发 |

## 可选联动

安装 Adam SDK 和武器公共组件后，在「Adam模组设置 → 武器风味强化 → 轻弩」选择。联动包只提供武器公共组件、武器日、武器纹章、战斗组件、边境技能。战斗组件和边境技能请使用同一发行包中的版本，保留旧角色设置。基础 J 槽无需这些组件。

- **武器日**只对极之型轻弩生效。异常弹积蓄 ×1.20。符合条件的主弹适正距离系数 1.70，空隙前段 2.14。普通散弹不吃距离加成。见[命中规则](../paired-weapons/src/light_day.rs)。
- **秘传**沿用 T138 物攻和达人起的防反弹。仅铳杰 E341 解锁完美射击和持弩道具。普通成功区为相对计数 12–27，完美区为 16–19，空隙蓄满后 35 秒内扩大到 14–21。精准／完美追射为 ×1.30／1.40，终结 ×2.60／2.80，回避射击 ×0.78／0.84。支援弹的发射倍率保持 1。
- **纹章**的 J 槽延长把成功区延至 35，完美区不变。九弹种可分开选择原样、速射、超速射、取消速射。仅极之型使用 48 号超速射。扩散大爆炸和散弹打击化沿用原条件。详见[弹种与威力](../../docs/mhfz-sigils.md#轻弩超速射与-j-槽)。
- **弹种**按当前猎人的有效弹仓判定。索引 0–73 中除龙击弹 33 外，进入普通单发动作且后坐力符合时可派生。速射、超速射、单发容量、专用蓄力动作及没有独立发射命令的狩技子弹不开 J 槽。

## 贯通弹 1 超速射联机

双方都使用修复版轻弩本体。第 4 组剩两枚时获准续射，第 17 发起双方均按 30% 发射。剩一枚时获准则从第 18 发起切换。没有获准时，本组全程为 37.5%。其余八种超速射弹的倍率和所有弹种的扣弹规则不变。

接收端只在已得知续射尚未确定时等待，单枚上限为 12 个场景帧。若完全没有收到状态、决定超时或混用旧版，未确认的弹丸沿用 37.5%。已生成的弹丸不会重发或改写。详见[联机时序](../../docs/porting/light-bowgun-extreme.md#贯通弹-1-第-4-组)。

## 构建与验证

按[开发环境](../../docs/build.md)准备工具，从独立仓库根执行。测试使用用户本地的两端原表、对应的 ARM ELF 和 NRO。发行包不含游戏原文件、符号、用户设置和存档。

~~~powershell
$w = 'plugins/light-bowgun-extreme'
$vita = '../mhfz主文件.elf'
$dat = '../MHF/dat/mhfdat.bin'
& $python -B -X utf8 "$w/package.py" $env:MHFZ_DAT $env:MHGU_ROMFS
if ($LASTEXITCODE) { throw 'package' }
cargo test --manifest-path "$w/Cargo.toml" --locked --offline --target x86_64-pc-windows-gnu --lib
if ($LASTEXITCODE) { throw 'host' }
foreach ($name in 'source','items_frontier','assets','fire','j','aim','evade','actions','items','peer','rapid_sync','package') {
    $params = @(switch ($name) {
        source { $vita; $dat }
        items_frontier { $vita }
        assets {}
        package {}
        peer { $sdk; '--adam'; '--adam-sdk'; "$mods/Adam-0-SDK/romfs/nativeNX/plugins/adam-sdk.nro" }
        default { $sdk }
    })
    & $python -B -X utf8 "$w/tests/verify_$name.py" @params
    if ($LASTEXITCODE) { throw $name }
}
~~~

仅验证本体时给 `verify_peer.py` 传标准 SDK，省去 Adam 参数。发行归档测试还会读取本地已有的其他风格构建，使用临时目录。原版程序、GU 弹体发射、消费、动作派生、资源、Adam 组合与收发包分别验证。各脚本开头列出替代的游戏服务。

**首次安装**　本体 `40f718d3` 通过初版回放，标准 SDK `9fa866da` 与 Adam SDK `a159d8b1` 完成正反加载。实机启动日志确认本体、135 个文件与联动组件加载。未在任务内实测伤害、操作或双机联机。仰角迟包只修正后续射击。

**联机修复**　本体 `8cb6bdb2`、标准 SDK `808893b7` 与 Adam SDK `a159d8b1` 通过离线回放。新包中仅轻弩 NRO 变化，未安装或启动游戏。[双端逐弹回放](tests/verify_rapid_sync.py)默认验证新版。加 `--nro <旧版NRO> --baseline` 可复现旧版时差，加 `--previous <旧版NRO>` 可验证新旧版混用的两个方向。

**J 槽显示修复**　本体 `56895be1` 在合格单发与精准追射确认时显示整条，取消、打断或切换速射后清除。原版负计数与成品显示的[回放依据](../../docs/porting/light-bowgun-extreme.md#j-槽首帧显示)分别见 [verify_assets.py](tests/verify_assets.py) 和 [verify_j.py](tests/verify_j.py)。射击输入窗口与联网协议未变。

**瞄准 2 简易准心**　本体 `3dbb34e2` 保留首发转后坐、精准追射与冲刺刹停时的瞄准仰角。瞄准 1、开镜和未瞄准保持原有行为，保留 J 槽首帧显示和精准追射锁角。[原生准心回放](tests/verify_aim.py)可加 `--baseline <旧版NRO>` 复现偏移。详见[验证记录](../../docs/porting/light-bowgun-extreme.md#瞄准-2-简易准心)。未安装，实机待验证。

**J 槽侧跳与后跳**　本体 `56555be1` 改用轻弩的左右侧跳动作，保留准心与首帧出条修复。仅在原版有效窗口接受起跳，回中和向后按 B 的单次后跳为本地适配。双方都需更新本体，避免联机时看到旧版前后位移。[方向与位移回放](tests/verify_evade.py)可加 `--baseline <旧版NRO>` 复现旧问题。详见[动作、时机和回放](../../docs/porting/light-bowgun-extreme.md#j-槽侧跳与后跳)。未安装，实机和双机待验证。

## 回退

退出游戏后将轻弩目录移出 mods 并移除对应顺序行。若要回到整批更新前，使用安装备份中的五个旧目录和原始顺序表，避免残留新资源。不要覆盖仍在使用的角色存档。
