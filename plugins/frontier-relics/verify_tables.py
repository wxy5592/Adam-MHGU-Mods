"""Compare Adam's three smithy routes against an existing local split ZIP."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package import SWORDS, sword


def verify(path):
    prefix = "mods/Adam-新增武器合集/romfs/nativeNX/table/equipment/weapon/"
    with ZipFile(path) as archive:
        for spec in SWORDS:
            name = f"adam_relic_{spec[0]:02}.json"
            data = sword(*spec)
            if data != archive.read(prefix + name):
                raise ValueError(f"Route mismatch: {name}")
            print(name, len(json.loads(data)["equipments"]), "nodes")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    verify(parser.parse_args().archive)
