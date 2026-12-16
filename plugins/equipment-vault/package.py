"""Build only the independent equipment plugin."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import subprocess

root = Path(__file__).resolve().parent
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reuse-nro', action='store_true', help='repackage an existing release build')
    if not parser.parse_args().reuse_nro:
        subprocess.run(['cargo','forge','build','--release'], cwd=root, check=True)
    mod = 'Adam-2-装备箱与装备组合'
    rel = Path('mods',mod,'romfs/nativeNX/plugins/equipment-vault.nro')
    data = (root/'equipment_vault.nro').read_bytes()
    if data[16:20] != b'NRO0':
        raise ValueError('Invalid equipment-vault NRO')
    out = root/'dist'/(mod+'.zip')
    staged = out.parent / rel.relative_to('mods')
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(data)
    pending = out.with_suffix('.zip.pending')
    with ZipFile(pending,'w',ZIP_DEFLATED) as z:
        z.writestr(rel.as_posix(),data)
        z.write(root/'README.md','使用说明.md')
    with ZipFile(pending) as z:
        assert z.namelist()==[rel.as_posix(),'使用说明.md'] and z.read(rel.as_posix())==data
        assert z.read('使用说明.md') == (root/'README.md').read_bytes()
    pending.replace(out)
    out.with_suffix('.sha256').write_text(sha256(out.read_bytes()).hexdigest()+'  '+out.name+'\n','utf8')
    print(out)
