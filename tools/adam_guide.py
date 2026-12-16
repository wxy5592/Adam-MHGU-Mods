"""Refresh the player guide from Adam's menus. Run with --check for read-only verification."""
import argparse
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / 'docs/guide'
SKILLS = ROOT / 'plugins/forntier-skills/src/skills'
WEAPONS = ROOT / 'plugins/paired-weapons/src/menu'
pages = {}


def read(path):
    return path.read_text(encoding='utf-8-sig')


def page(name, content):
    path = GUIDE / (name + '.md')
    if path in pages:
        raise ValueError(name)
    pages[path] = content.strip() + '\n'


def table(headers, rows):
    def line(columns):
        return '| ' + ' | '.join(columns) + ' |'
    return '\n'.join([line(headers), line(['---'] * len(headers)), *map(line, rows)])


def captures(pattern, string):
    match = re.search(pattern, string, re.S)
    if not match:
        raise ValueError(pattern)
    return match.group(1)


def guide_text(name):
    # A heading starts each entry in the editable text. No generated links here.
    content = read(ROOT / ('tools/adam_guide/' + name + '.md.in'))
    entries = {}
    for title, body in re.findall(r'^# (.+?)\n(.*?)(?=^# |\Z)', content, re.S | re.M):
        if title in entries:
            raise ValueError(title)
        entries[title] = body.strip()
    return entries


def weapon_rows():
    menu = read(WEAPONS / 'list.rs')
    groups = captures(r'static WEAPONS:.*?= &\[(.*?)\n\];', menu)
    return {int(i): (name, body) for i, name, body in re.findall(
        r'Weapon \{\s*id: (\d+),\s*name: c"([^"]+)",(.*?)\n    \},', groups, re.S)}


def hiden(rows, names, children, locations, conditions):
    text = guide_text('hiden')
    families = re.findall(r'family!\((\d+), c"([^"]+)"\)', read(WEAPONS / 'hiden.rs'))
    src = read(SKILLS / 'hiden/mod.rs')
    ids = re.findall(r'\((\d+), (\d+)\)', captures(r'const IDS:.*?= \[(.*?)\];', src))
    # Read the actual ordered match arms. Fail closed on new Rust syntax.
    arms = captures(r'let children:.*?match \(kind, rank\) \{(.*?)\};', src)
    index = []
    for (kind, top), (_, base) in zip(families, ids, strict=True):
        kind, base = int(kind), int(base)
        weapon = rows[kind][0]
        ranks = []
        for rank, label in enumerate(['未熟', '达人', '皆传', top], 1):
            effect = base + 4 - rank
            for arm in arms.strip().splitlines():
                test, value = arm.strip().rstrip(',').split(' => ')
                if test != '_':
                    k, r = test.strip('()').split(', ')
                    if k != '_' and str(kind) not in k.split(' | '):
                        continue
                    if r != '_' and rank not in (range(2, 4) if r == '2..=3' else [int(r)]):
                        continue
                children[effect] = list(map(int, re.findall(r'\d+', value)))
                break
            names[effect] = f'{weapon}·{label}'
            locations[effect] = f'hiden/{weapon}'
            ranks.append(effect)
        if kind == 7:
            conditions[base, 293] = '实际练气达到 100'
        index.append((weapon, top, ranks, text.pop(top)))
    if text:
        raise ValueError(text)
    return index


def skill_graph():
    source = read(SKILLS / 'mod.rs')
    levels = read(SKILLS / 'levels.rs')
    menu = re.findall(r'(\w+)::MENU,', captures(r'const MENU:.*?menu_order\(\[(.*?)\]\)', source))
    lower = {int(top): list(map(int, seq.split(', '))) for top, seq in re.findall(
        r'(\d+) => &\[([\d, ]+)\]', captures(r'const fn lower(.*?)impl MenuEntry', levels))}
    titles = dict(re.findall(r'(\d+) => c"([^"]+)"', captures(r'fn title\((.*?)_ =>', levels)))
    labels = {int(k): re.findall(r'c"([^"]+)"', v)[1:] for k, v in re.findall(
        r'(\d+) => &\[(.*?)\]', captures(r'fn labels\((.*?)_ =>', levels), re.S)}
    children, conditions, names, locations = {}, {}, {}, {}
    systems = []
    for module in menu:
        src = read(SKILLS / module / 'mod.rs')
        for block in re.findall(r'const \w+: Skill = Skill \{(.*?)\n\};', src, re.S):
            if 'children:' not in block:
                continue
            parent = int(captures(r'effect_id: (\d+)', block))
            value = captures(r'children: &\[(.*?)\]', block)
            value = value.replace('super::gu_id(154)', '-154')
            children[parent] = [int(x) for x in value.split(',') if x.strip()]
        for a, b, pose in re.findall(r'\((\d+), (\d+), Stance::(\w+)\)', src):
            conditions[int(a), int(b)] = {'Drawn': '持刀', 'Sheathed': '收刀'}[pose]
        row = captures(r'const MENU:.*?MenuEntry \{(.*?)\n\};', src)
        key = captures(r'effect_id: ([\w.]+)', row)
        top = int(key) if key.isdigit() else int(captures(
            r'const ' + key.split('.')[0] + r': Skill = Skill \{.*?effect_id: (\d+)', src))
        title = titles.get(str(top)) or captures(r'name: c"([^"]+)"', row)
        ranks = lower.get(top, []) + [top]
        rank_labels = labels.get(top, [title]).copy()
        if top in (518, 517):
            rank_labels.append({518: '反射+4', 517: '激励+2（突破）'}[top])
        for effect, label in zip(ranks, rank_labels, strict=True):
            names[effect] = label
            locations[effect] = 'skills/' + title
        system = int(captures(r'system_id: (\d+)', src))
        systems.append((system, title, ranks, module))
    # GU's native IDs occupy a separate namespace from Frontier E numbers.
    native = captures(r'children: &\[(.*?)\]', read(SKILLS / 'zetsurin/mod.rs'))
    children[289] = [{'RUNNER': -154, 'CONSTITUTION_2': -156}[x]
                     for x in re.findall(r'components::(\w+).effect_id', native)]
    timed = int(captures(r'TIMED_PARENT:.*?Some\(\((\d+),', source))
    for child in children[timed]:
        conditions[timed, child] = '蓄满后的有效期'
    upgrades = {int(a): int(b) for a, b in re.findall(
        r'(\d+) => Some\(\(\d+, (\d+)\)\)', levels)}
    return sorted(systems), children, conditions, names, locations, upgrades


def generate_skills(rows):
    systems, children, conditions, names, locations, upgrades = skill_graph()
    families = hiden(rows, names, children, locations, conditions)
    text = guide_text('skills')
    secondary = {}
    for key, body in guide_text('children').items():
        effect, title = key.split(' ', 1)
        effect = int(effect)
        names[effect] = title
        locations[effect] = 'skills/' + title
        secondary[effect] = body
    incoming = defaultdict(list)
    for a, ids in children.items():
        for b in ids:
            if a in incoming[b]:
                raise ValueError(f'duplicate {a} -> {b}')
            incoming[b].append(a)
    if set(secondary) - set(incoming) or set(incoming) - set(names):
        raise ValueError('Unreferenced or missing child skill')
    if set(conditions) - {(a, b) for b in incoming for a in incoming[b]}:
        raise ValueError('orphan grant condition')
    if len(names) != len(captures(r'const COMMON:.*?= &\[(.*?)\];', read(SKILLS / 'mod.rs')).split(',')) - 1 + 4 * len(families):
        raise ValueError('Check COMMON and secret skill coverage')
    for a in (413, 414, 517):
        for b in children[a]:
            conditions[a, b] = '仅发动者' if b == 212 else '同任务猎人'
    for b in children[517]:
        conditions[517, b] += '，需突破'

    def link(e):
        return f'[{names[e]}](../{locations[e].replace(" ", "%20")}.md)'

    def edge(a, b, reverse=False):
        label = link(a if reverse else b)
        return label + (f'（{conditions[a, b]}）' if (a, b) in conditions else '')

    def links(a):
        return '、'.join(edge(a, b) for b in children.get(a, [])) or '无'

    def grants(ids):
        blocks = []
        direct = [(names[a], links(a)) for a in ids if children.get(a)]
        if direct:
            blocks.append('## 直接子技能\n\n' + table(['来源档位', '基础组合（点击查看效果）'], direct))
        for b in ids:
            if b in incoming:
                title = '## 获得途径' if len(ids) == 1 else '## ' + names[b] + '的其他来源'
                blocks.append(title + '\n\n' + '\n'.join('- ' + edge(a, b, True) for a in incoming[b]))
            if b in upgrades:
                blocks.append('对应辿异强化提升一档后为' + link(upgrades[b]) + '。')
            for source, target in upgrades.items():
                if b == target:
                    blocks.append('也可通过' + link(source) + '的对应辿异强化升到本档。')
        return '\n\n'.join(blocks)

    nav = '[技能总表](README.md) · [复合关系](组合.md) · [辿异强化](强化.md) · [玩家手册](../README.md)'
    summary = []
    for system, title, ranks, module in systems:
        body = text.pop(title)
        summary.append((f'[{title}]({title}.md)', ' / '.join(
            names[i] for i in ranks if i not in (517, 518)) if len(ranks) > 1 else '开', body.splitlines()[0]))
        blocks = [f'# {title}', nav, body, grants(ranks),
                  f'[实现与验证记录](../../../plugins/forntier-skills/src/skills/{module}/README.md) · {nav}']
        page(locations[ranks[0]], '\n\n'.join(filter(None, blocks)))
    if text:
        raise ValueError(text)
    for b, body in secondary.items():
        tag = f'E{b:03}' if b > 0 else f'GU {-b}'
        page(locations[b], f'# {names[b]}\n\n{nav}\n\n{body}\n\n{grants([b])}\n\n'
             f'本项没有独立的边境技能开关。任一有效来源即可提供，同一效果不重复结算。编号 {tag}。')
    page('skills/README', f"""# 边境技能

[玩家手册](../README.md) · [辿异强化](强化.md) · [按子技能反查来源](组合.md) · [武器秘传](../hiden/README.md)

先按[安装指南](../../adam.md)配齐战斗组件和边境技能。在「Adam模组设置 → 边境技能」按 A 进入，选第一行再按 A，左右切换，A 保存、B 取消。在「详情」按左右可读游戏内说明。列表按游戏顺序排列。

新角色的基础技能默认关，辿异强化默认开或 +1。下表列可直接选择的发动名。反射+4 和激励突破需要强化。灰色代表当前武器不适用，换回合适的武器可恢复已存设置。除明确写出队伍或赋予效果外，说明均指本人。

{table(['技能', '基础选择（另可关闭）', '效果与条件'], summary)}

## 队友特效

进入「Adam模组设置 → 队友技能特效开关」。默认开或默认关只作用于跟随默认的项目，强制全开或强制全关会暂时覆盖单项设置。单项偏好在技能详情内调整。关闭显示不改变结算，武器苍辉也不由这里控制。
""")
    ordered = [e for _, _, ranks, _ in systems for e in ranks] + sorted(secondary)
    ordinary = [(link(a), links(a)) for a in ordered if children.get(a)]
    page('skills/组合', f"""# 复合技能与子技能

{nav}

按直接关系列出。先找子技能，再点来源可查看具体档位。多层效果逐层传递，例如缠雷蓄满 → 状态异常无效 → 毒无效。来源有多个时，同一效果只结算一次，全部失效后才撤销。姿态和计时条件也会传给下一层。

## 从复合技能查效果

{table(['来源', '直接子技能（强化替换前）'], ordinary)}

## 从子技能反查来源

表中含[武器秘传](../hiden/README.md)的直接授予。强化替换见[辿异强化](强化.md)。条件相似但独立结算的加成不列入，例如饿狼的回避效果。

{table(['效果', '直接来源及条件'], [(link(b), '、'.join(edge(a, b, True) for a in incoming[b])) for b in sorted(incoming)])}
""")
    index = []
    for weapon, top, ranks, description in families:
        kind = next(k for k, (name, _) in rows.items() if name == weapon)
        factors = ['0.80', '1.00', '1.20' if kind == 1 else '1.10',
                   '1.30' if kind in (1, 4, 6, 10) else '1.20']
        url = weapon.replace(' ', '%20')
        index.append((f'[{weapon} · {top}]({url}.md)', '×' + factors[-1], description.split('。')[0]))
        page('hiden/' + weapon, f"""# {weapon} · {top}

[秘传总表](README.md) · [同武器纹章](../sigils/{url}.md) · [复合关系](../skills/组合.md)

{table(['档位', '基础物攻倍率', '直接子技能'], [(names[e].split('·')[1], '×' + f, links(e)) for e, f in zip(ranks, factors)])}

## {top}的专属效果

{description}

除特别注明的低档效果外，专属效果需要选择「{top}」。更换为其他武器后保留该选择，改按实际装备的秘传计算。
""")
    page('hiden/README', f"""# 武器秘传

[玩家手册](../README.md) · [配套安装](../../mhfz-hiden-install.md) · [子技能来源](../skills/组合.md)

在「Adam模组设置 → 武器风味强化 → 武器名 → 秘传」按 A，左右选择，再按 A 保存。默认关。无需安装武器日或纹章。可以预设其他武器，只按当前装备发动。盾斧、操虫棍、爆速斧和猎猫没有秘传。

每系从菜单的最高档往后依次是皆传、达人、未熟。**未熟会把物攻降至 80%。** 已取消大秘传与二重装备，旧档大秘传按普通最高档生效。表内倍率只计秘传的基础部分，点武器查看四档子技能和额外条件。

{table(['武器与最高档', '最高档物攻', '效果举例'], index)}
""")
    for child, parents in incoming.items():
        for parent in parents:
            for a, b in ((parent, child), (child, parent)):
                if link(b) not in pages[GUIDE / (locations[a] + '.md')]:
                    raise ValueError(f'Missing backlink {a} -> {b}')
    print(f'{len(systems)} skill families, {len(families)} weapon families, '
          f'{len(names)} nodes, {sum(map(len, incoming.values()))} direct edges')


def generate_sigils(rows):
    menu = read(WEAPONS / 'list.rs')
    text = guide_text('sigils')

    def effects(name):
        return dict(line.split('｜', 1) for line in text.pop(name).splitlines())

    common = effects('通用纹章')
    shared = effects('弩')
    helpers = dict(re.findall(r'const fn (\w+)\([^)]*\) -> OptionRow \{\s*OptionRow \{'
                              r'[^}]*?label: c"([^"]+)"', menu))
    order = re.findall(r'(\w+)\(w\)', captures(r'const fn common\(.*?\{(.*?)\}', menu))
    if set(common) != {helpers[k] for k in order}:
        raise ValueError('Check common sigils')
    common_table = table(['纹章', '触发与限制'], [(helpers[k], common[helpers[k]]) for k in order])
    page('sigils/通用纹章', f"""# 通用纹章

[武器目录](README.md) · [玩家手册](../README.md)

每把武器都有下列选项，均默认关闭，按角色和武器分别保存。寻宝与报酬能手可左右逐个百分点调整。

{common_table}
""")
    bursts = re.findall(r'\(\d+, \[(\d+),', captures(
        r'const RAPID:.*?= \[(.*?)\];', read(WEAPONS.parent / 'sigil_loadout.rs')))
    family_ids = set(map(int, re.findall(r'family!\((\d+),', read(WEAPONS / 'hiden.rs'))))
    index, days, counter = [], [], 0
    for kind, (name, body) in rows.items():
        if f'common: &common({kind})' not in body:
            raise ValueError(name)
        url = name.replace(' ', '%20')
        labels = body.split('specific: &[')[1]
        specific = re.findall(r'label:\s*c"([^"]+)"', labels)
        items = effects(name) if name in text else {}
        ammo = re.findall(r'ammo\(\d+, c"([^"]+)"\)', labels)
        if 'scatter(' in labels and 'cluster(' in labels:
            specific.extend([helpers['scatter'], helpers['cluster']])
            items.update(shared)
        azure = next((x for x in specific if x.startswith('苍辉')), None)
        if azure:
            items[azure] = '一枚变长，两枚达到极长，三枚与两枚相同。适用攻击物攻减 25 一次，改变刀刃或锤头判定，贴身可能挥空。'
        if set(items) != set(specific) or len(items) != len(specific):
            raise ValueError((name, items.keys(), specific))
        counter += len(ammo) + len(specific)
        setsuna = f'setsuna({kind})' in body
        day = re.search(r'day\(flavor::\w+, c"([^"]+)"', body)
        more = []
        if setsuna:
            more.append('[刹那之守护](刹那之守护.md)')
        if kind in family_ids:
            more.append(f'[秘传](../hiden/{url}.md)')
        if day:
            more.append('[武器日](../day.md)')
            days.append(name)
        if kind == 11:
            more.append('[双持与省斩](../dual.md)')
        if kind == 17:
            more.append('[短棍反转与省斩](../tonfa.md)')
        index.append((f'[{name}]({url}.md)', '、'.join(specific + (['九种速射设置'] if ammo else [])) or '无',
                      '有' if setsuna else '—'))
        content = [f'# {name} · 武器纹章', '[武器目录](README.md) · [通用纹章](通用纹章.md) · [玩家手册](../README.md)']
        if more:
            content.append('同武器其他设置　' + ' · '.join(more))
        if items:
            data = [(label, '开' if label == '真空回旋斩' else '原样' if label in
                     ('炮击变化', '曲射', '第一音色', '第二音色', '第三音色') else '关', items[label])
                    for label in specific]
            content.append('## 专用纹章\n\n' + table(['名称', '初始值', '效果与条件'], data))
        else:
            content.append('这把武器可使用全部九项[通用纹章](通用纹章.md)。当前没有「专用纹章」子页。')
        if azure:
            content.append('苍辉改变匹配攻击的判定和蓝焰。双持按各手计算，片手剑的盾和真空波不延长。'
                           '同区队友使用同版公共组件和纹章资源即可看到蓝焰，无需给自己的武器开启苍辉。')
        if kind == 12:
            content.append('每个音色独立选择原样、白、紫、蓝、黄、红、绿、天蓝。恢复原样使用武器原本音色。')
        if ammo:
            content.append('## 逐弹选择速射\n\n每行可选原样、速射、取消速射。默认原样。只修改本来能装填的弹种。'
                           '原有速射保留原参数。以下为新增速射的基础发数，连发数技能另计。\n\n' +
                           table(['弹种', '每轮发数'], zip(ammo, bursts, strict=True)))
        page('sigils/' + name, '\n\n'.join(content))
    if text:
        raise ValueError(text)
    day_notes = guide_text('day')
    if set(day_notes) != set(days):
        raise ValueError('Check weapon day coverage')
    page('day', """# 武器日

[玩家手册](README.md) · [武器纹章](sigils/README.md) · [安装顺序](../adam.md)

在「Adam模组设置 → 武器风味强化 → 对应武器 → 武器日」开关。默认关，可给多把武器预设，不看现实日期。只在对应的极之型生效。需要武器公共组件、武器日和同版边境武器配套，配套排在基础武器包之后。

任务里本人姓名旁的武器图标会向白色渐变。全白图标变化不明显。大厅和队友行不变。

""" + table(['武器', '触发条件和效果'], [(name, day_notes[name]) for name in days]))
    page('sigils/README', f"""# 武器纹章

[玩家手册](../README.md) · [通用纹章](通用纹章.md) · [刹那之守护](刹那之守护.md) · [武器日](../day.md) · [秘传](../hiden/README.md)

在「Adam模组设置 → 武器风味强化」先选武器。按 A 打开通用或专用列表，选中一行再按 A，左右调整，A 保存，B 放弃。每个角色和武器独立保存。专用列表为空时游戏会隐藏该入口。

- 每把武器都有[九项通用纹章](通用纹章.md)。专用项目见下表，点击武器查看数值和默认状态。
- 刹那在武器主页的「专属强化」行，默认【大】，另需战斗组件。其余专属强化如双持由各自插件提供。
- 专用招式必须实际用出相应动作。极之型还要装匹配的武器配套。表中的动作值倍率只改命中参数，最终伤害仍受肉质、会心和取整影响。
- 联机建议双方用同版。部分武器表现会同步，不能假定所有原生纹章的开关都传给队友。

{table(['武器', '专用纹章', '刹那'], index)}
""")
    print(f'{len(rows)} weapons, {len(common)} common and {counter} specific menu rows, '
          f'{sum("setsuna(" in b for _, b in rows.values())} guard settings, {len(days)} weapon days')


def verify_links():
    files = set(GUIDE.rglob('*.md')) | pages.keys()
    files.update([ROOT / 'CREDITS.md', ROOT / 'tools/adam_guide/README.md'])
    for path in files:
        for raw in re.findall(r'\]\(([^)]+)\)', pages[path] if path in pages else read(path)):
            if raw.startswith(('https://', 'http://')):
                continue
            file, _, anchor = raw.partition('#')
            ref = unquote(file)
            target = (path.parent / ref).resolve()
            if not target.is_relative_to(ROOT) or (target not in pages and not target.is_file()):
                raise ValueError(f'{path.name} -> {ref}')
            if anchor:
                body = pages[target] if target in pages else read(target)
                if unquote(anchor) not in re.findall(r'^#+ (.+)$', body, re.M):
                    raise ValueError(f'{path.name} -> {raw}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    rows = weapon_rows()
    generate_skills(rows)
    generate_sigils(rows)
    verify_links()
    changed = []
    for path, content in pages.items():
        if not path.exists() or read(path) != content:
            changed.append(str(path.relative_to(ROOT)))
            if not args.check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding='utf-8', newline='\n')
    if args.check and changed:
        raise SystemExit('Guide is stale:\n' + '\n'.join(changed))
    print(f'Checked {len(pages)} generated pages. Updated {len(changed)}.')


if __name__ == '__main__':
    main()
