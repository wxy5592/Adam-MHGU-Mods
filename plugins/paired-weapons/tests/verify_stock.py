"""Replay the hook package with stock binaries. Each scenario owns a new Python process."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import argparse
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ALL = ("magnet", "great", "all", "axe", "tonfa", "gunlance", "long", "sns", "dual", "guard", "locate", "bolt", "star")

def replay(name, sdk, stock):
    args = [stock] if name == "locate" else [sdk,stock]
    run = subprocess.run([sys.executable, "-B","-X","utf8", HERE / f"stock_{name}.py", *args],
        cwd=ROOT, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(f"--- {name}: {run.returncode} ---", run.stdout, sep="\n",flush=True)
    return run.returncode

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk",type=Path)
    parser.add_argument("stock",type=Path)
    parser.add_argument("--jobs",type=int,default=2)
    # The optional light replay also needs the user's cosmetic ARC layers.
    parser.add_argument("--only",nargs="+",choices=(*ALL, "lights"))
    args=parser.parse_args()
    os.environ.setdefault("MHGU_ROMFS",str(ROOT.parent/"MHGURecomp/data/romfs"))
    os.environ.setdefault("MHFZ_DAT",str(ROOT.parent/"MHF/dat"))
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        jobs={pool.submit(replay,n,args.sdk.resolve(),args.stock.resolve()):n for n in args.only or ALL}
        failed=[jobs[j] for j in as_completed(jobs) if j.result()]
    if failed:
        raise SystemExit(f"Failures: {failed}")
    print(f"Passed all {len(jobs)} stock controller scenarios")

if __name__=="__main__":
    main()
