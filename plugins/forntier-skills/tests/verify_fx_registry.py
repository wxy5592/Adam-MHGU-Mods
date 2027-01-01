"""Compile synthetic routes in an isolated plugin. Nothing here enters the release package."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_skills as replay
import garou
import menu
import peer_fx
from lion import tick

# Borrow an existing menu entry in the temporary build so all gameplay hooks stay identical.
EXTRA = """
    Entry {
        joint: Some(Pulse {variants: 2, play: |a,v| unsafe {lion::fx::emit(a,v as usize+1,false)}}),
        flash: Some(Pulse {variants: 2, play: |a,v| unsafe {lion::fx::emit(a,v as usize+1,true)}}),
        points: &[Point {code: 67,play: |a,p| unsafe {garou::impact(a,p)}}],
        ..Entry::new(401,255)
    },
"""
PROBE = """
core::arch::global_asm!(".hidden fx_test_send");
#[inline(never)]
#[unsafe(export_name="fx_test_send")]
pub unsafe extern "C" fn test_send(actor:u32,kind:u32,variant:u16){
    unsafe {
        if kind==3 {point(actor,401,67,[-192.,96.,240.]);}
        else {pulse(actor,401,kind==1,variant);}
    }
}
"""


def build(root):
    for folder in (".cargo", "link", "src"):
        shutil.copytree(replay.ROOT/folder, root/folder)
    for name in ("Cargo.lock","build.rs","armv7a-none-eabi.json","rust-toolchain.toml"):
        shutil.copyfile(replay.ROOT/name,root/name)
    routes = Path("target/skills-fx")
    (root/routes).mkdir(parents=True)
    for name in ("gap.bin","ammo_save.bin","vampire.bin","adapt.bin","garou.bin","reflect.bin","routes.bin","thunder.bin","moushin.bin","katsu.bin","hiden.bin","kougeki.bin","kouryu.bin","makunashi.bin","shifuku.bin"):
        shutil.copyfile(replay.ROOT/routes/name,root/routes/name)
    toml=(replay.ROOT/"Cargo.toml").read_text(encoding="utf8")
    (root/"Cargo.toml").write_text(toml.replace("../../crates/","../../../../crates/"),encoding="utf8")
    path = root/"src/skills/events/party/visuals/catalog.rs"
    src = path.read_text(encoding="utf8").replace("pub(super) const ENTRIES: &[Entry] = &[",
            "pub(super) const ENTRIES: &[Entry] = &["+EXTRA)
    env=dict(os.environ,FSK_SKILL_FX="1",FSK_DAMAGE_TRACE="0")
    for a,b,msg in [("401,255","401,2","duplicate FX slot"),
                    ("code: 67","code: 3","invalid FX point code"),
                    ("401,255","252,255","invalid FX effect"),
                    ("401,255","900,255","FX owner must have a menu setting")]:
        path.write_text(src.replace(a,b),encoding="utf8")
        r=subprocess.run(["cargo","build","--release"],cwd=root,env=env,
                         stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        assert r.returncode and msg.encode() in r.stdout,r.stdout[-2000:]
    path.write_text(src,encoding="utf8")
    module=path.parent.parent/"visuals.rs"
    module.write_text(module.read_text(encoding="utf8").replace(
        "unsafe fn tick() {","unsafe fn tick() { core::hint::black_box(test_send as *const ());")+PROBE,encoding="utf8")
    subprocess.run(["cargo","forge","build","--release"],cwd=root,env=env,check=True)


def verify(sdk):
    src=garou.setup(replay.start(sdk))
    dest=garou.setup(replay.start(sdk,reverse=True))
    take=peer_fx.capture(src)
    deliver=peer_fx.observer(dest)
    def trigger(kind,variant):
        src.run(src.symbols["fx_test_send"],src.actor,kind,variant)
        tick(src,4)
    trigger(1,2)
    assert not take.pending
    trigger(1,1)
    assert len(deliver(take(1),"lion"))==12
    trigger(2,0)
    assert len(deliver(take(2),"lion"))==15
    trigger(3,0)
    assert deliver(take(3),"garou")[0][-1]==(-192.,96.,240.)
    menu.preference(dest,"豪放",peer_fx.OPTION,"跟随默认","关")
    words=int.from_bytes(dest.files["savedata:/05-forntier-skills-0.bin"][8:136],"little")
    assert (words>>507)&3==2
    trigger(1,0)
    deliver(take(1))
    print("Synthetic E401 slot 255: joint, flash, point 67, variant exclusion, menu bit 507 and four registry errors passed")


if __name__=="__main__":
    sdk=Path(sys.argv[1]).resolve()
    with TemporaryDirectory(dir=replay.ROOT/"target") as folder:
        root=Path(folder)
        build(root)
        with patch.multiple(replay,ROOT=root,BUILD=root,PLUGIN=root/"frontier_skills.nro"):
            verify(sdk)
