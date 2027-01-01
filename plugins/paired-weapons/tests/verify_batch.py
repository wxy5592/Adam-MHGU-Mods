"""Replay 07's sigil matrix without installing or reading player saves."""
from pathlib import Path
import argparse
import subprocess
import sys

TESTS = Path(__file__).resolve().parent


def main(a):
    game = (a.sdk, a.vita, a.dat)
    standard = game + ("--live",)
    sources = (a.vita, a.dat)
    effect = a.dat.parent / "effect.bin"
    checks = [
        ("verify_sigils", a.sdk, a.skills),
        ("light_day_frontier", *sources),
        ("light_day", a.sdk),
        ("day_icon", a.sdk, a.vita),
        ("day_icon", a.sdk, a.vita, "--live"),
        ("sigil_styles", a.vita),
        ("sigil_rolls", *sources),
        ("sigil_carve", a.vita),
        ("sigil_reward", a.vita),
        ("sigil_scope", *sources),
        ("sigil_just", *sources),
        ("sigil_super_rapid", *sources),
        ("azure_source", *sources),
        ("azure_table", *sources),
        ("azure_pc", effect, "--vita", a.vita),
        ("azure_emitter_frontier", a.vita, effect),
        ("azure_continuity", a.sdk, effect, "--vita", a.vita),
        ("azure_mesh", effect),
        ("azure_material", a.sdk, a.skills, effect),
        ("azure_target", a.sdk, a.skills),
        ("sigil_shells", *game),
        ("sigil_shells", *game, "--skills", a.skills),
    ]
    for name in ("azure_lance", "azure_great", "azure_long", "azure_dual", "azure_hammer",
                 "sigil_drill", "sigil_sonic", "sigil_fade", "sigil_crystal",
                 "sigil_cut_arc", "sigil_cat", "sigil_shoryu", "sigil_follow"):
        if name.startswith("azure_") or name in ("sigil_sonic", "sigil_fade"):
            checks.append((name, *game))
        checks.append((name, *standard))
    failures = []
    for name, *params in checks:
        print("Running", name, *(str(p) for p in params if str(p).startswith("--")), flush=True)
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", TESTS / (name + ".py"), *params])
        if result.returncode:
            failures.append((name, result.returncode))
    print(f"07 sigil replays passed {len(checks)-len(failures)}/{len(checks)}", failures)
    return int(bool(failures))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for path in ("sdk", "vita", "dat", "skills"):
        p.add_argument(path, type=Path)
    sys.exit(main(p.parse_args()))
