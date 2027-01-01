"""Pin the installed standard SDK's registry-only startup in 07 replays."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def selected_styles(weapons):
    """V2 character after selecting styles. SDK migration clears V1 selections."""
    styles = {kind: {"selected": ident} for kind, ident in weapons.items()}
    return json.dumps({"version": 2, "slot": 0, "data": {"weapon_styles": styles}}).encode()


def use_sdk(style, path):
    if sha256(path.read_bytes()).hexdigest() in {
        "9b239c219febb7a34df6271e32759474a3c27d636774bd2e95c51c408818d7cd",
        "808893b75b939c449de38d4305358cc64baf4056ec57f5c7cc8595bf321daaf1",
        "5684c65ab60aeb8360161afc3eaa86bf1cab3d908d2b2e5ff42a498bc44a4547",
        "9fa866da44737783f9f602b422671b25c853ba08fe56962f4bed25fc7722a14f",
        "aed6197d64a6a8c3b9efc359d7654ba4153d0a672d9752dc87494d40ddc86eee",
        "647caaa6c76c5a7e498f9064449215a586364889c86d914e865ae189f1a4bb30",
        "3caad5386dc273f50f74680ef0b975d2e7ac8d6107f2777aa5606cdf30c27024",
        "5b2ca4bbee1aaa161948f91a9460a61dbb09a1b90ab15ee3f87e3d17dbb38f3f",
    }:
        # Reuse the exact startup hook set for the standard SDK with expanded boxes.
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "zin-weapons/tests"))
        try:
            from standard import use_sdk as integrated_sdk
            provider = integrated_sdk(path)
            assert provider is style
            # Legacy weapon fixtures place the first controller at 09200000.
            # Keep the expanded registry's BSS below that reserved range.
            if sha256(path.read_bytes()).hexdigest() == "9fa866da44737783f9f602b422671b25c853ba08fe56962f4bed25fc7722a14f":
                style.PROVIDER_BASE = 0x8C00000
        finally:
            sys.path.pop(0)
        return
    style.PROVIDER = path
    # This SDK registers four additional hooks before any weapon plugin loads.
    # Keep boot()'s exact comparison, including on builds with a different hash.
    if sha256(path.read_bytes()).hexdigest() == "018236cc9c90a88142be03aa2b5d8a20db4b22e393a5f62709d1895a8ae9dd9e":
        style.PROFILE_HOOKS |= {0x200A7C, 0x280548, 0x2806E0, 0x62EB04}
