"""Build only the SDK runtime. Never collect unrelated dist files."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
MOD = "Adam-0-SDK"

def package(reuse_nro=False):
    if not reuse_nro:
        subprocess.run(["cargo", "forge", "build", "--release"], check=True, cwd=ROOT)
    data = (ROOT / "adam_sdk_runtime.nro").read_bytes()
    if data[16:20] != b"NRO0":
        raise ValueError("Invalid Adam SDK NRO")
    target = ROOT / "dist" / MOD / "romfs/nativeNX/plugins/adam-sdk.nro"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    out = ROOT / "dist" / (MOD + ".zip")
    payload = {"mods/" + target.relative_to(out.parent).as_posix(): target.read_bytes(),
               "README.md": (ROOT / "README.md").read_bytes()}
    pending = out.with_suffix(".zip.pending")
    with ZipFile(pending, "w", ZIP_DEFLATED) as z:
        for name, data in payload.items():
            z.writestr(name, data)
    with ZipFile(pending) as z:
        assert z.testzip() is None and z.namelist() == list(payload)
        assert all(z.read(name) == data for name, data in payload.items())
    pending.replace(out)
    print(out, sha256(out.read_bytes()).hexdigest())

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-nro", action="store_true", help="repackage an existing release build")
    package(parser.parse_args().reuse_nro)
