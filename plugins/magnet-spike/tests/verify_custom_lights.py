"""Replay the optional M06 fixture against the local Adam controller and symbols."""
import sys
from pathlib import Path

plugin = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import fixture as fx

fx.CONTROLLER = fx.ms.PLUGIN = plugin / "magnet_spike.nro"
fx.SYMBOLS = plugin / "target/armv7a-none-eabi/release/libmagnet_spike.so"
for item in (4198, 4176, 4194):
    track = fx.Track(("sdk", "controller"), item)
    track.g.put(track.part + 252, 16)
    track.g.put(track.part + 1168, 11)
    before = bytes(track.g.cpu.mem_read(track.part + 272, 64))
    for track.drawn in (0, 1, 0):
        track.update()
        assert bytes(track.g.cpu.mem_read(track.part + 272, 64)) == before, item
    print(item, "ordinary draw mask unchanged")

track = fx.Track(("sdk", "controller"), 4198)
assert track.update() == [0]
track.drawn = 1
track.boost()
assert track.update() == [0, 49]
track.boost(1, 1, 1)
for level in range(12):
    mask = track.update()
    assert len(mask) == 3 and mask[0] == 0 and 1 <= mask[1] <= 36 and mask[2] == 37 + level, mask
track.drawn = 0
track.boost()
assert track.update(12) == [0]
print("M06 stored, drawn, boosted, stored passed")
