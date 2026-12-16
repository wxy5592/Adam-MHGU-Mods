"""Pin the installed standard SDK's registry-only startup in 07 replays."""
from hashlib import sha256


def use_sdk(style, path):
    style.PROVIDER = path
    # This SDK registers four additional hooks before any weapon plugin loads.
    # Keep boot()'s exact comparison, including on builds with a different hash.
    if sha256(path.read_bytes()).hexdigest() == "018236cc9c90a88142be03aa2b5d8a20db4b22e393a5f62709d1895a8ae9dd9e":
        style.PROFILE_HOOKS |= {0x200A7C, 0x280548, 0x2806E0, 0x62EB04}
