"""HRK1 exports raw E092/E093/E288 grants and independent Z007 preferences."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import start, select_character
from verify_style import api_for
from verify_hiden import api
from verify_levels import select
from verify_overview import record, PATH
from lion import write
import gouhou


def tables(path):
    from verify_hiden_source import load_dat
    data = load_dat(path)
    rows = struct.unpack_from("<I", data, 0xAA8)[0]
    conditions = struct.unpack_from("<I", data, 0xAB0)[0]
    for i in range(1, 4):
        assert struct.unpack_from("<5H", data, rows+10*(16+i)) == (7, i, 36, i, 0)
        assert struct.unpack_from("<3H", data, conditions+6*i) == (16+i, 4, 1)
    print("PC L017..019, T036 and Q004 threshold passed")


def saved(rank, boost):
    base = (1 << 2) | ((3-rank) << 452) if rank else 0
    return base | ((boost ^ 1) << 482)


def query(g):
    gouhou.setup(g)
    write(g, g.actor+5078, "h", 100)
    ranks = g.get(api_for(g, b"adam::HearingRanksV1", b"HRK1"))
    assert not any(g.run(ranks, actor) for actor in (0, g.remote, 1))
    return lambda: g.run(ranks, g.actor)


def no_registration(sdk):
    import verify_skills as sk
    order = [(sdk, 0x9000000), (sk.adam.PLUGIN, sk.adam.BASE), (sk.PLUGIN, sk.BASE)]
    for reverse in (False, True):
        g = sk.boot(sk.ELF, None, order=())
        g.put(0x188C76C, sk.MANAGER)
        g.inline_hooks |= sk.SITES
        g.grid_hooks |= sk.SITES
        exports = [g.load(path, base, {"mhgu_sdk_runtime_wait_for_host": lambda *_: 0})
                   for path, base in (order[::-1] if reverse else order)]
        for stage in ("forge_onLoad", "forge_onInit", "forge_onUpdate"):
            for item in exports:
                if stage in item:
                    g.run(item[stage], sk.MANAGER)
        try:
            api_for(g, b"adam::HearingRanksV1", b"HRK1")
        except AssertionError:
            continue
        raise AssertionError("combat alone must not provide HRK1")
    print("No skill registration: HRK1 absent in both load orders")


def verify(sdk):
    no_registration(sdk)
    for reverse in (False, True):
        for rank in range(4):
            for boost in range(4):
                files = {PATH.format(0): record(0, saved(rank, boost))}
                g = start(sdk, dict(files), reverse=reverse)
                ranks = query(g)
                assert ranks() == rank | (boost << 8), (rank, boost, reverse)
                for kind in (40, 43):
                    ordinary = bool(rank and (kind == 40 or rank+boost >= 2))
                    assert g.run(0x2F1918, g.actor, kind, 0, 0) == ordinary
                assert g.files == files
    print("FSK1 Gouhou x Z007 4x4 in both load orders, local/peer and ordinary GU roars passed")

    # Hiden supplies raw E288. Losing the last qualified source must take
    # effect immediately. Neither an ineligible rank nor two copies add up.
    files = {PATH.format(i): record(i, bits) for i, bits in
             enumerate((saved(1, 1), saved(3, 0), saved(3, 1)))}
    g = start(sdk, dict(files))
    ranks = query(g)
    write(g, g.eq+1236, "B", 1)
    _, change, _ = api(g)
    assert ranks() == 0x101
    assert change(1, 3) and ranks() == 0x101
    assert change(1, 4) and ranks() == 0x103
    write(g, g.eq+1236, "B", 14)
    assert ranks() == 0x101
    write(g, g.eq+1236, "B", 1)
    select(g, "豪放", "豪放+3")
    assert change(1, 0) and ranks() == 0x103
    select(g, "豪放", "关")
    assert ranks() == 0x100
    assert change(1, 4) and ranks() == 0x103
    for slot, expected in ((1, 3), (2, 0x103), (0, 0x103)):
        select_character(g, slot)
        assert ranks() == expected
    g.put(g.actor+5068, 5)
    assert not ranks()
    g.put(g.actor+5068, 1)
    assert ranks() == 0x103
    write(g, g.actor+5078, "h", 0)
    assert not ranks()
    g = start(sdk, {PATH.format(0): record(0, saved(3, 3))}, missing=0x2F1918)
    assert query(g)() == 0x300
    print("Hiden E288, overlap, last source removed, weapons, slots, Prowler, missing 2F1918 passed")


if __name__ == "__main__":
    tables(Path(sys.argv[2]))
    verify(Path(sys.argv[1]))
