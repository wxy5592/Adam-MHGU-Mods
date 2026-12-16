"""Build one independent game-balance NRO and validate the exact ZIP."""
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
MOD = "Adam-2-游戏平衡调整"


def main():
    subprocess.run(["cargo", "forge", "build", "--release"], cwd=ROOT, check=True)
    dist = ROOT / "dist"
    file = Path(MOD, "romfs", "nativeNX", "plugins", "game-balance.nro")
    target = dist / file
    target.parent.mkdir(exist_ok=True, parents=True)
    data = (ROOT / "game_balance.nro").read_bytes()
    target.write_bytes(data)
    bundle = dist / (MOD + ".zip")
    payload = {"mods/" + file.as_posix(): data, "README.md": (ROOT / "README.md").read_bytes()}
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
        for name, raw in payload.items():
            archive.writestr(name, raw)
    with ZipFile(bundle) as archive:
        assert archive.namelist() == list(payload) and archive.testzip() is None
        assert all(archive.read(k) == v for k, v in payload.items())
    print(bundle)


if __name__ == "__main__":
    main()
