# 维护 Adam 玩家百科

[玩家手册](../../docs/guide/README.md) · [生成脚本](../adam_guide.py) · [开发指引](../../docs/development.md)

在独立仓库根目录用 Python 3.10 或更高版本执行。无需客户端、编译工具链或游戏存档。

```powershell
python -B -X utf8 tools/adam_guide.py
python -B -X utf8 tools/adam_guide.py --check
```

第一条在内存生成并检查，再写出有变化的页面。第二条只读比对，适合发布前检查。不会删除旧页面。移除或重命名条目时，需另外核对残留文件和引用。

## 修改入口

| 变动 | 维护位置 |
| --- | --- |
| 技能基础档、直接子项、持刀或收刀条件 | 核对[注册表](../../plugins/forntier-skills/src/skills/mod.rs)、[等级表](../../plugins/forntier-skills/src/skills/levels.rs)、各模块的 children 及姿态条件 |
| 技能与子项文字 | [技能正文](skills.md.in)、[子技能编号和正文](children.md.in)。负编号区分 GU 原生节点。首段会进入技能总表 |
| 秘传 | [专属效果](hiden.md.in)、[武器菜单](../../plugins/paired-weapons/src/menu/hiden.rs)、[档位与授予关系](../../plugins/forntier-skills/src/skills/hiden/mod.rs) |
| 纹章和武器日 | [纹章说明](sigils.md.in)、[武器日说明](day.md.in)与[菜单](../../plugins/paired-weapons/src/menu/list.rs)。纹章用全角竖线分隔名称和正文 |
| 非生成页 | 直接编辑玩家手册首页、各功能说明、强化规则、刹那、兼容性、存档、FAQ 和更新记录 |

正文中的相对链接以最终页面为基准。生成范围包括 skills 中除强化外的页面、全部 hiden 页面、sigils 中除刹那外的页面及 day.md。生成页不宜直接手改。

脚本按当前 Rust 声明形式读取菜单、基础档、技能关系和速射发数。校验生成结果、双向链接、关联页面和本地文件。数值、特例、适用范围、默认值和部分条件需要依据结算代码与回放人工复查。声明形式、注册策略、技能提升映射或秘传公式有变化时同时检查脚本。复合关系页展示基础授予，强化替换另列，运行中临时加成不自动认作子技能。

本工具只处理仓库文档。ZIP 中自带的说明须能单独阅读。不要把依赖源码目录的相对链接插入由打包脚本原样复制的玩家文件。
