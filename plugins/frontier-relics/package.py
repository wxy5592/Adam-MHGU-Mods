"""Build local GU 1.4 relics against the 53-entry w16 expansion."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
sys.path[:0]=[str(ROOT),str(REPO/'tools')]
from routes import ROUTES, expand

ARC = ROOT/'target/relics.arc'
PATH = r'arc\adam\relics'
W16 = 'table/equipment/weapon/w16/magnet_spike.json'
KAD = 'table/kireajiData.kad'
CURVES = {145:[50,90,140,210,280,360,450],147:[50,100,150,230,300,370,450],
          149:[70,130,190,270,330,410,450],153:[60,110,170,250,320,380,450]}
SWORDS = [
 (11,477,'邪剑【戴因斯雷夫】',320,15,4,38,145,120,'暗色双刃，剑锋染毒。\r\n龙 38　毒 25'),
 (1,478,'神剑【加拉廷】',330,20,7,32,147,134,'剑锋所及，猎物四肢麻痹。\r\n麻痹 32'),
 (0,321,'王剑【誓约胜利】',340,25,8,45,153,130,'剑身凝聚的光芒令人沉眠。\r\n睡眠 45')]
def encode(data):
    return json.dumps(data,ensure_ascii=False,indent=2).encode()

def sword(kind,model,name,attack,aff,elem,value,curve,sound,details):
    row=dict(attack=attack,affinity=aff,element_value=value,slots=3,
             sharpness_type=curve,sharpness_level=10)
    item=dict(id=200,sort_id=200,name=name,details=details,rarity=10,price=90000,
              shop=True,sound_request=sound,sound_material=1,element=elem,
              model=rf'weapon\adam\relics\wk{model}',levels=[row],
              pwl=dict(gmk_mot_no=0,disp_type=0,carry_type=0,sub_param=[0]*4))
    if kind:
        item['offhand_model']=item['model']+'_off'
    if kind==11:
        item['element2']=6
        row['element_value2']=25
    return encode(dict(weapon=kind,archive=PATH,equipments=expand(kind,item)))

def payload(romfs,mods):
    table=romfs/'nativeNX/table'
    stock=(mods/'1-frontier-weapons/romfs/nativeNX'/W16).read_bytes()
    if hashlib.sha256(stock).hexdigest()!='4b4809edfbe6e25365d29769466242b8029a984a05a0dfbd92423b3c6a5ef353':
        raise ValueError('Recheck expansion before replacing 4129')
    used=set()
    for f in table.glob('weapon*LevelData.*'):
        data=f.read_bytes()
        width=(len(data)-8)//struct.unpack_from('<I',data,4)[0]
        if width<=17:
            used.update(data[14::width])
    for f in mods.glob('*/romfs/nativeNX/table/equipment/weapon/**/*.json'):
        if f.as_posix().endswith(W16) and f.read_bytes()!=stock:
            raise ValueError(f'Different expansion: {f}')
        data=json.loads(f.read_bytes())
        for item in data.get('equipments',[]):
            if data.get('weapon') in ROUTES and item.get('id') in range(200,201+len(ROUTES[data['weapon']])):
                raise ValueError(f'Equipment ID occupied: {f}')
            used.update(row.get('sharpness_type') for row in item.get('levels',[]))
    for f in mods.glob('*/romfs/nativeNX/'+KAD):
        raise ValueError(f'Conflicting sharpness table: {f}')
    assert not used.intersection(CURVES)
    kad=bytearray((romfs/'nativeNX'/KAD).read_bytes())
    assert len(kad)==8+164*14
    for i,bounds in CURVES.items():
        struct.pack_into('<7H',kad,8+i*14,*bounds)
    ms=json.loads(stock)
    meat,=[x for x in ms['equipments'] if x['id']==4129]
    assert meat['element']==9 and len(meat['levels'])==3
    meat.update(name='烤肉斩锤',details='艾露猫举起刀叉，烤肉正好！\r\n合锤后敲出爆破的火花。',
                archive=PATH,model=r'weapon\adam\relics\wk476')
    meat['levels'][-1].update(attack=330,slots=3,sharpness_type=149)
    files={W16:encode(ms),KAD:kad,'arc/adam/relics.arc':ARC.read_bytes()}
    for spec in SWORDS:
        files[f'table/equipment/weapon/adam_relic_{spec[0]:02}.json']=sword(*spec)
    return files

if __name__=='__main__':
    dat = Path(os.environ["MHFZ_RELIC_SOURCE"])
    romfs=Path(os.environ['MHGU_ROMFS'])
    assert hashlib.sha256(dat.read_bytes()).hexdigest()=='9a01505168134a726c0f1e53dde9ab33667652a3687850caff9da66f0a7549a9'
    ARC.parent.mkdir(exist_ok=True)
    subprocess.run(['cargo','run','--locked','--offline','--release','--','frontier-relics',dat,
        '--material-template',romfs/'nativeNX/arc/enemy/em030_00.arc','-o',ARC],
        check=True,cwd=REPO/'tools/mhfz2mhgu')
    for path, raw in payload(romfs, Path(os.environ["ADAM_RELIC_INPUT_MODS"])).items():
        print(hashlib.sha256(raw).hexdigest(), path)
