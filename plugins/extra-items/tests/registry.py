"""Build a private example from the template. Never replace the distributable NRO."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import ROOT, SAVE, find_service, setup, load, stream, save

ID = 5000
SERVICE = b'mhgu::ItemRegistry'

def registered(g):
    api = find_service(g, SERVICE, b'ITM1')
    return g.run(g.get(api + 8), ID)

def replay(plugin):
    g = setup(plugin=plugin)
    assert registered(g), g.logs
    load(g, bytes(9200))
    assert g.run(0x1990dc, g.box, ID, 10000, 0) == 0
    assert g.run(0x199048, g.box, ID) == 10000
    native = stream(g)
    assert native == bytes(9200)
    save(g)
    g = setup({SAVE: g.files[SAVE]})
    assert not registered(g), 'fixture item leaked into release'
    load(g, native)
    assert g.run(0x199048, g.box, ID) == 10000
    native = stream(g)
    save(g)
    g = setup({SAVE: g.files[SAVE]}, plugin=plugin)
    load(g, native)
    assert g.run(0x199048, g.box, ID) == 10000
    print('PASS template registration, split, native exclusion, missing definition and restoration')

def main():
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target, prefix='registry-') as folder:
        test = Path(folder).resolve()
        assert test.parent == target.resolve()
        for name in ('.cargo', 'link', 'src'):
            shutil.copytree(ROOT / name, test / name)
        for name in ('Cargo.lock', 'build.rs', 'rust-toolchain.toml', 'armv7a-none-eabi.json'):
            shutil.copy2(ROOT / name, test / name)
        manifest = (ROOT / 'Cargo.toml').read_text('utf8')
        (test / 'Cargo.toml').write_text(manifest.replace('../../crates/', '../../../../crates/'), 'utf8')
        items = test / 'src/items'
        template = (ROOT / 'templates/item/mod.rs').read_text('utf8')
        (items / 'fixture.rs').write_text(template.replace('material(0,', f'material({ID},'), 'utf8')
        registry = items / 'mod.rs'
        code = registry.read_text('utf8')
        start = code.index('const ITEMS:')
        end = code.index('const _:', start)
        registry.write_text(code[:start] + 'mod fixture;\nconst ITEMS: &[ItemDefinition] = &[fixture::ITEM];\n' + code[end:], 'utf8')
        subprocess.run(['cargo', 'forge', 'build', '--release'], cwd=test, check=True)
        replay(test / 'extra_items.nro')

if __name__ == '__main__':
    main()
