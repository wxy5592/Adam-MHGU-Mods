"""Load the actual release manifests into ITM1 in an isolated GU replay."""
import struct
from unicorn import arm_const as arm
from zipfile import ZipFile
from verify import ROOT, find_service, gt

ITEMS = {1537: "battle_return", 4358: "potion_g2", 4750: "premium_whetstone", 1548: "yellow_drug"}


def fixture(g):
    def alloc(size):
        return g.calloc(1, size)

    def stub(pc, fn):
        if pc in g.traps:
            g.cpu.hook_del(g.traps.pop(pc))
        g.stub(pc, fn)

    def byte(p, n):
        g.cpu.mem_write(p, bytes([n]))

    def half(p, n):
        g.cpu.mem_write(p, struct.pack("<H", n))

    def listing(n):
        g.cpu.reg_write(arm.UC_ARM_REG_R4, shop)
        g.cpu.reg_write(arm.UC_ARM_REG_R6, shop + 60)
        g.cpu.reg_write(arm.UC_ARM_REG_R7, n)
        g.run(0x72f100, until=0x72f108)
        return g.cpu.reg_read(arm.UC_ARM_REG_R1)

    shop = alloc(13200)
    return alloc, stub, byte, half, listing, shop


def scan(g):
    alloc = lambda size: g.calloc(1, size)
    stub = g.stub
    # The fake allocator never frees ITM1's intermediate expanded tables.
    # Keep them in a dedicated arena below the fixed replay actors.
    g.cpu.mem_map(0x6000000, 0x1000000)
    g.next = 0x6000000
    scene = alloc(512)
    g.put(0x188ca48, scene)
    g.cpu.mem_write(scene + 165, bytes([8]))
    table, empty, gmd = alloc(128), alloc(128), alloc(64)
    data = alloc(8 + 2991 * 56)
    g.put(data, 56)
    g.put(data + 4, 2991)
    g.put(table + 100, 2991)
    g.put(table + 108, data + 8)
    g.put(g.item + 28, table)
    g.put(0x18583ac, gmd)
    g.put(g.item + 56, gmd)
    if 0x194228 in g.traps:
        g.cpu.hook_del(g.traps.pop(0x194228))
    stub(0x152960, lambda _, k, *a: table if k == 56790 else (empty if k == 56791 else gmd))
    stub(0x1937c4, lambda *_: 0)
    stub(0x1938c4, lambda *_: 0)
    with ZipFile(ROOT / "dist/Adam-2-扩展道具.zip") as z:
        base = "mods/Adam-2-扩展道具/romfs/"
        plugin = base + "nativeNX/plugins/extra-items.nro"
        assert z.read(plugin) == (ROOT / "extra_items.nro").read_bytes()
        names = {plugin, "使用说明.txt"}
        for n, name in ITEMS.items():
            path = f"nativeNX/table/item/extra-items/f{n}.json"
            names.add(base + path)
            manifest = z.read(base + path)
            assert manifest == (ROOT / "src/items" / name / "item.json").read_bytes()
            g.files["app:/" + path] = manifest
        assert set(z.namelist()) == names
    gt(g, g.hooks[0x19355c], g.item)
    assert g.next < 0x7000000
    api = find_service(g, b"mhgu::ItemRegistry", b"ITM1")
    for item in ITEMS:
        assert g.run(g.get(api + 8), item + 20000) == 1, g.logs[-4:]
