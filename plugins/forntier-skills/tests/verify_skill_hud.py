"""Exercise both HUD selectors in release ARM binaries with no save or network I/O."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_skills import start
from verify_style import api_for
from verify_levels import select
from lion import tick, write
import garou
import katsu
import lion_stats
import menu
import skill_hud_render as renderer


def client(sdk, reverse=False, *, gifts=False, **options):
    g = start(sdk, reverse=reverse, registration_host=renderer.host, **options)
    g.icons = api_for(g, b"adam::SkillHudV1", b"SHD1")
    g.drum = api_for(g, b"adam::DrumV1", b"DRM1")
    if gifts:
        katsu.prepare(g)
    else:
        garou.setup(g)
        menu.set_lion(g, False)
    return g


def check(g, name=0, status=0, frame=0, *, draw=False):
    actual = g.get(g.icons).to_bytes(4, "little")
    expected = bytes((name, status, frame, 0))
    assert actual == expected, (tuple(actual), tuple(expected))
    assert g.get(g.drum) == frame
    if draw:
        renderer.check(g, name, status, frame)


def expire(g):
    for _ in range(3):
        g.run(g.skill_exports["forge_onUpdate"])
    check(g, draw=True)


def rotation(sdk, reverse):
    g = client(sdk, reverse)
    a = g.actor
    check(g, draw=True)
    for rank in ("红焰的威光+1", "红焰的威光+2"):
        select(g, "红焰的威光", rank)
        for hp, icon in ((41, 0), (40, 1), (1, 1), (0, 0)):
            write(g, a + 5078, "h", hp)
            tick(g)
            check(g, icon, draw=hp == 40)
    write(g, a + 5078, "h", 40)
    menu.set_futai(g)
    tick(g)
    check(g, 1, draw=True)
    select(g, "红焰的威光", "关")
    for hp, icon in [(41, 0), (40, 1), (1, 1), (0, 0), (100, 0)]:
        write(g, a + 5078, "h", hp)
        tick(g)
        check(g, icon, draw=hp == 40)
    for rank in ("饿狼+1", "饿狼+2"):
        select(g, "饿狼", rank)
        for cap, juice, melody, icon in [(151, 0, 0, 0), (150, 0, 0, 3),
                                        (150, 1, 0, 0), (150, 0, 1, 0),
                                        (0, 0, 0, 0), (150, 0, 0, 3)]:
            garou.capacity(g, cap, juice=juice, melody=melody)
            check(g, icon, draw=bool(icon))
    select(g, "激励", "激励+1")
    menu.preference(g, "激励", "鼓舞强化", "鼓舞强化+1", "关")
    write(g, a + 5078, "h", 40)
    expire(g)
    # No timer advance from drawing, even with a changed display size.
    tick(g, 0)
    check(g, 1, frame=1, draw=True)
    renderer.check(g, 1, 0, 1, size=(1920., 1080.))
    for dt, icon in ((59.5, 1), (.5, 3), (0, 3), (60, 6), (60, 1)):
        tick(g, dt)
        check(g, icon, frame=1, draw=True)
    select(g, "激励", "激励+2")
    elapsed = 180
    for dt in (119, 1, 1, 1, 58, 130710, 2):
        elapsed = (elapsed + dt) % 131072
        tick(g, dt)
        check(g, (1, 3, 7)[elapsed // 60 % 3], frame=2 + (elapsed // 2 * 2) % 81, draw=True)
    # Rebuild immediately on a vanished entry. One active skill has no empty cycle.
    write(g, a + 5078, "h", 100)
    write(g, a + 10500, "f", 120.)
    for dt in (1, 60, 60):
        elapsed = (elapsed + dt) % 131072
        tick(g, dt)
        check(g, 7, frame=2 + (elapsed // 2 * 2) % 81, draw=True)
    saved = dict(g.files)
    g.put(g.quest + 164, 0)
    tick(g)
    check(g, draw=True)
    g.put(g.quest + 164, g.alloc(4096))
    tick(g, 0)
    check(g, 7, frame=2)
    expire(g)
    assert g.files == saved
    print("E179/E180, E251/252, E413/414, phase, clock wrap, removal, quest and expiry passed", reverse)


def gifts(sdk):
    src, dst = client(sdk, gifts=True), client(sdk, True, gifts=True)
    send, strike = lion_stats._transport(src), katsu.direct(dst)

    def receive(color):
        select(src, "喝", color)
        send(dst, lion_stats._snapshot(src, src.actor))
        strike()
        tick(dst, 0)

    select(dst, "喝", "青魂")
    tick(dst)
    check(dst)  # The menu alone never owns a gift timer.
    select(dst, "喝", "关")
    select(dst, "饿狼", "饿狼+1")
    garou.capacity(dst, 150)
    check(dst, 3)
    katsu.boost(src, False)
    receive("赤魂")
    check(dst, 3, 23, draw=True)
    receive("青魂")
    # All five conditions are now live. Track both clocks without modifying
    # their counters, including a frozen frame and two different boundaries.
    menu.set_futai(dst)
    select(dst, "激励", "激励+1")
    menu.preference(dst, "激励", "鼓舞强化", "鼓舞强化+1", "关")
    write(dst, dst.actor + 5078, "h", 40)
    expire(dst)
    previous = 0
    for elapsed in (0, 39, 40, 40, 60, 80, 119, 120, 160):
        tick(dst, elapsed - previous)
        check(dst, (1, 3, 6)[elapsed // 60], (22, 23)[elapsed // 40 % 2], 1, draw=True)
        previous = elapsed
    write(dst, dst.actor + 5078, "h", 100)
    select(dst, "激励", "关")
    tick(dst, 40)
    check(dst, 3, 23, draw=True)
    katsu.boost(src, True)
    receive("赤魂")  # 23 disappears, next is 83.
    check(dst, 3, 83, draw=True)
    receive("青魂")
    tick(dst, 40)
    check(dst, 3, 82, draw=True)
    renderer.check(dst, 3, 82, 0, size=(2560., 1080.))
    tick(dst, 6959)
    check(dst, 3, 83)
    tick(dst, 1)
    check(dst, 3, draw=True)
    receive("赤魂")
    check(dst, 3, 83)
    write(dst, dst.actor + 4180, "B", 8)
    tick(dst)
    check(dst, 3, draw=True)
    print("Own/gifted souls, upgrade, two clocks, real transport, timeout and area change passed")


if __name__ == "__main__":
    path = Path(sys.argv[1])
    for order in (False, True):
        rotation(path, order)
    gifts(path)
