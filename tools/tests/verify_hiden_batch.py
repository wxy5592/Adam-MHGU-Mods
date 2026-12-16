"""Run all Hiden cases against one release. Use separate processes for the ARM fixtures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PLUGINS = ROOT / "plugins"
WEAPONS = PLUGINS / "paired-weapons/tests"
SKILLS = PLUGINS / "forntier-skills/tests"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sdk", "vita", "dat"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--jobs", choices=(1, 2, 3, 4), default=1, type=int)
    args = parser.parse_args()
    sdk, vita, dat = (p.resolve(strict=True) for p in (args.sdk, args.vita, args.dat))
    env = dict(os.environ, MHGU_SDK=str(sdk), MHFZ_ELF=str(vita))
    short = (sdk, vita)
    full = (sdk, vita, dat)
    checks = [
        (SKILLS / "verify_hiden_source.py", vita, dat),
        (SKILLS / "verify_hiden.py", sdk),
        (SKILLS / "verify_hiden_hud.py", *short),
        (WEAPONS / "verify_hiden_menu.py", sdk),
    ]
    for module, params in (
        ("sns", full), ("dual", full), ("great", full), ("long", (sdk,)),
        ("hammer", short), ("horn", short), ("lance", full), ("gunlance", full),
        ("heavy", short), ("light", short), ("bow", full), ("axe", (sdk,)), ("magnet", (sdk,)),
    ):
        checks.append((SKILLS / f"verify_hiden_{module}.py", *params))
    checks.extend([
        (PLUGINS / "tonfa/tests/verify_hiden.py", *full),
        (WEAPONS / "verify_hiden_tonfa.py", *short),
        (PLUGINS / "long-sword-extreme/tests/verify_hiden.py", vita),
        (PLUGINS / "switch-axe-extreme/tests/verify_hiden.py", vita, sdk),
        (PLUGINS / "magnet-spike/tests/verify_star_source.py", vita, dat),
    ])
    def run(check):
        script, *params = check
        label = script.relative_to(ROOT).as_posix()
        print(f"Running {label}", flush=True)
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", script, *params],
                                env=env, cwd=ROOT, text=True, encoding="utf8",
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return label, result.returncode, result.stdout

    failures = []
    with ThreadPoolExecutor(max_workers=args.jobs) as workers:
        for label, code, output in workers.map(run, checks):
            print(label, output, sep="\n", flush=True)
            if code:
                failures.append(label)
    print(f"Hiden replays passed {len(checks) - len(failures)}/{len(checks)}", failures)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
