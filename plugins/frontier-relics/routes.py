"""Frontier progression. Each row pays for entry into that exact stage."""
from copy import deepcopy

# Attack, affinity, main element, slots, curve, sharpness rank, material pairs, poison.
# The two G50 phases in each family are condensed into GU levels 1..3.
ROUTES = {
    11: [
        ('戴因斯雷夫','wi865',8,20000,[
            (230,0,18,1,61,8,[(1444,3),(453,2),(334,3)],10),
            (250,0,22,1,61,9,[(1441,4),(1174,3),(333,1)],12),
            (265,5,25,1,61,10,[(1447,2),(1182,2),(441,1)],14)]),
        ('魔剑【戴因斯雷夫】','wi867',9,42000,[
            (280,5,28,2,52,10,[(1451,2),(1456,1),(444,2)],16),
            (295,10,32,2,114,10,[(1460,2),(453,4),(338,1)],19),
            (310,10,35,2,126,10,[(1447,3),(474,2),(1775,1)],22)]),
    ],
    1: [
        ('加拉廷','wi503',8,20000,[
            (240,5,14,1,61,8,[(1240,3),(456,2),(334,3)]),
            (260,5,16,1,61,9,[(1243,3),(465,2),(333,1)]),
            (275,10,18,1,61,10,[(1254,2),(394,5),(441,1)])]),
        ('神剑【加拉廷】·原型','wi565',9,42000,[
            (290,10,22,2,52,10,[(1249,2),(1256,1),(444,2)]),
            (305,15,25,2,114,10,[(1246,2),(456,4),(338,1)]),
            (320,15,28,2,126,10,[(1254,3),(474,2),(1775,1)])]),
    ],
    0: [
        ('双手剑Ⅰ','wf050',1,900,[(80,0,8,0,4,3,[(318,4),(319,2),(364,2)])]),
        ('双手剑Ⅱ','wf050',2,1800,[(100,0,11,0,4,4,[(320,3),(457,1)])]),
        ('双手剑Ⅲ','wf050',3,3200,[(125,5,14,0,4,5,[(325,3),(457,2),(324,1)])]),
        ('石中剑','wf050',4,5800,[(150,10,18,1,35,6,[(329,4),(458,2),(1773,1)])]),
        ('石中剑F','wf050',5,8500,[(175,10,21,1,35,7,[(331,4),(458,3),(332,1)])]),
        ('石中剑FX','wf050',6,12000,[(195,10,24,1,35,8,[(335,3),(440,1),(442,2)])]),
        ('誓约胜利之剑','wh058',7,16000,[(215,15,26,1,61,9,[(1467,4),(458,4),(443,2)])]),
        ('誓约胜利之剑G','wh058',8,22000,[
            (235,15,28,1,61,9,[(334,4),(459,2),(1774,1)]),
            (255,15,30,1,61,10,[(333,2),(459,3),(441,1)]),
            (275,20,32,1,52,10,[(1471,3),(444,1),(338,1)])]),
        ('圣剑【誓约胜利】','wi550',9,45000,[
            (290,20,35,2,52,10,[(1474,2),(1481,1),(444,2)]),
            (305,20,38,2,114,10,[(1477,2),(459,4),(338,2)]),
            (320,25,41,2,126,10,[(1485,2),(474,2),(1775,1)])]),
    ],
}
FINAL_COST = {
    11: [(1457,1),(1460,2),(453,5),(1778,1)],
    1: [(1257,1),(1246,2),(456,5),(1778,1)],
    0: [(1482,1),(1474,2),(459,5),(1778,1)],
}

def expand(kind, final):
    # Keep the existing shop and save identity first, including its automatic model slot.
    items = [final]
    for index,(name,model,rarity,price,rows) in enumerate(ROUTES[kind],201):
        item = deepcopy(final)
        item.update(id=index,sort_id=index,name=name,rarity=rarity,price=price,
                    shop=False,model='weapon\\adam\\relics\\'+model,levels=[])
        if kind:
            item['offhand_model']=item['model']+'_off'
        for n,(attack,affinity,value,slots,curve,rank,cost,*poison) in enumerate(rows):
            level=dict(attack=attack,affinity=affinity,element_value=value,slots=slots,
                       sharpness_type=curve,sharpness_level=rank)
            if poison:
                level['element_value2'],=poison
            if n:
                item['levels'][-1]['upgrade_recipe']=dict(materials=cost)
            elif index==201:
                item['forge_recipe']=dict(materials=cost,keys=[2,0,0,0])
            else:
                item['derived_from']={'from':index-1,'level':len(items[-1]['levels']),
                                      'recipe':dict(materials=cost)}
            item['levels'].append(level)
        items.append(item)
    final['derived_from']={'from':items[-1]['id'],'level':len(items[-1]['levels']),
                           'recipe':dict(materials=FINAL_COST[kind])}
    for item,child in zip(items[1:],items[2:]+[final]):
        item['details']=f"强化至Lv.{len(item['levels'])}可派生为\r\n{child['name']}。"
    return items
