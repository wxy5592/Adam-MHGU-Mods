"""Validate the four original Gap cues through the packaged GU sound banks."""
import struct
import sys
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_setsuna_audio import DIST, decode

BANK = "sound/se/pl/frontier_gap/"
PREFIX = "mods/Adam-2-边境技能/romfs/nativeNX/" + BANK
CUES = (
    ("heavy", "heavy13", 47, 108835),
    ("light", "light07", 47, 108835),
    ("bow", "bow21", 47, 108835),
    ("hit", "hit130", 101, 47999),
)


def verify():
    with ZipFile(DIST / "Adam-2-边境技能.zip") as z:
        clips = {n.removeprefix(PREFIX): z.read(n) for n in z.namelist() if n.startswith(PREFIX)}
    with ZipFile(DIST / "Adam-1-战斗组件.zip") as z:
        assert not any(BANK in n for n in z.namelist())
    assert len(clips) == 12
    for key, name, cue, expected in CUES:
        sr, sb = clips[key + ".srqr"], clips[key + ".sbkr"]
        assert struct.unpack_from("<4sII", sr) == (b"SRQR", 5, 1)
        assert struct.unpack_from("<4sIII", sb) == (b"SBKR", 4, 1, 1)
        assert (BANK + key + "\0").replace("/", "\\").encode() in sr
        req, note, gain = struct.unpack_from("<HBB", sr, 52)
        assert req == 0x1000 + cue and gain > 0 and sr[82:84] == sb[20:22]
        path, row = sb[32:].split(b"\0", 1)
        assert path.decode().replace("\\", "/") == BANK + name
        assert len(row) == 80 and row[9] > 0 and row[75:78] == bytes([note]) * 3
        pcm, rate = decode(clips[name + ".adpcm"])
        assert rate == 48000 and len(pcm) == expected
        assert sum(abs(x) > 256 for x in pcm) > 480
        print(f"{key} cue {cue}: {name}, {rate} Hz, {len(pcm)} samples")


if __name__ == "__main__":
    verify()
