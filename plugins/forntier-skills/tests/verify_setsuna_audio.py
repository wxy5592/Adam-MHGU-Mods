"""Check both Setsuna voices in the actual combat ZIP, through decoded DSP samples."""
import argparse
from pathlib import Path
import struct
import wave
from zipfile import ZipFile

DIST = Path(__file__).resolve().parents[1] / "dist"
PREFIX = "mods/Adam-1-战斗组件/romfs/nativeNX/"
BANK = "sound/se/pl/frontier_setsuna/"


def decode(data):
    coeff = struct.unpack_from("<16h", data, 24)
    count, rate = struct.unpack_from("<II", data, 96)
    pcm = []
    last = older = 0
    for start in range(0, count, 14):
        off = 120 + (start // 14) * 8
        predictor, scale = divmod(data[off], 16)
        a, b = coeff[2 * predictor:2 * predictor + 2]
        for i in range(min(14, count - start)):
            nibble = (data[off + 1 + i // 2] >> (0 if i % 2 else 4)) & 15
            sample = ((last*a + older*b + 1024) >> 11) + (((nibble ^ 8) - 8) << scale)
            last, older = max(-32768, min(32767, sample)), last
            pcm.append(last)
    return pcm, rate


def verify(preview=None):
    with ZipFile(DIST / "Adam-1-战斗组件.zip") as z:
        audio = {n.removeprefix(PREFIX + BANK): z.read(n)
                 for n in z.namelist() if n.startswith(PREFIX + BANK)}
    with ZipFile(DIST / "Adam-2-边境技能.zip") as z:
        assert not any(BANK in n for n in z.namelist())
    assert set(audio) == {"guard.srqr", "guard.sbkr", "w156.adpcm", "w63.adpcm"}
    sr, sb = audio["guard.srqr"], audio["guard.sbkr"]
    assert struct.unpack_from("<4sII", sr) == (b"SRQR", 5, 2)
    assert struct.unpack_from("<4sIII", sb) == (b"SBKR", 4, 1, 2)
    assert (BANK + "guard\0").replace("/", "\\").encode() in sr
    records = {}
    for i in range(2):
        off = 52 + 132*i
        req, note, gain = struct.unpack_from("<HBB", sr, off)
        assert gain > 0 and sr[off+30:off+32] == sb[20:22]
        records[note] = req
    p = 32
    for req, name, samples in [(4213, "w156", 54399), (4343, "w63", 47067)]:
        end = sb.index(0, p)
        assert sb[p:end].decode().replace("\\", "/") == BANK + name
        row = sb[end+1:end+81]
        assert row[9] > 0 and row[75] == row[76] == row[77]
        assert records[row[75]] == req
        pcm, rate = decode(audio[name + ".adpcm"])
        assert rate == 48000 and len(pcm) == samples
        peak = max(map(abs, pcm))
        assert sum(abs(x) > 256 for x in pcm) > 480
        print(f"{req} -> {name}, {rate} Hz, {len(pcm)} samples, peak {peak}, gain {row[9]}")
        if preview and req == 4213:
            with wave.open(str(preview), "wb") as out:
                out.setparams((1, 2, rate, 0, "NONE", ""))
                out.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
        p = end + 81
    assert p == len(sb)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path)
    verify(parser.parse_args().preview)
