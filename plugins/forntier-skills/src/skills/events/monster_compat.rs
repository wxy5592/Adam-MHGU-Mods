//! Accept only the verified RX entry points of the supported gear builds.
//! Never read an arbitrary destination from a replacement GU branch.

#[repr(C)]
#[derive(Default)]
struct MemoryInfo {
    start: u64,
    size: u64,
    kind: u32,
    attr: u32,
    perm: u32,
    refs: [u32; 3],
}

fn text_region(base: u32, size: u32) -> bool {
    if base == 0 || base & 0xfff != 0 || base.checked_add(size).is_none() {
        return false;
    }
    let mut info = MemoryInfo::default();
    let result: u32;
    unsafe {
        core::arch::asm!(
            "svc #6",
            inout("r0") &mut info as *mut MemoryInfo => result,
            out("r1") _,
            in("r2") base,
            in("r3") 0u32,
            options(nostack),
        );
    }
    result == 0 && info.start == u64::from(base) && info.size == u64::from(size)
        && info.kind == 3 && info.perm == 5
}

pub(super) fn verified(site: u32, words: &[u32]) -> bool {
    let &[0xe51ff004, entry] = words else { return false };
    // MHGURecomp maps NROs on page boundaries and retains the NRO0 header.
    // Do not use offsets from the header, only these known text-relative ones.
    const X: [u32; 5] = [0x8521aa2a, 0x05f5970e, 0xba28b754, 0x8f963d3e, 0x919d0f15];
    const BRIDGE: [u32; 5] = [0x234f276d, 0xf9ce6826, 0x297ff720, 0xb0e681f7, 0xd8dbc1af];
    const XR: [u32; 5] = [0x0969b0df, 0x835c0a8c, 0xaac586fc, 0x518e4968, 0x5ba2a8bc];
    const BOW: [u32; 5] = [0x99c5f3d9, 0x586c8869, 0xf6c43be8, 0x3a33d1c4, 0xb0e3395b];
    const HBG: [u32; 5] = [0x3de2d7e9, 0xc8fc81a8, 0x33c221cf, 0xbfaf3111, 0x3516fc7e];
    let (offset, size, id, prologue): (_, _, _, [u32; 8]) = match (site, entry & 0xfff) {
        // XR em164 78AEAE93. +7D08 hooks only the two-argument skill
        // query here. Keep its full armor test and saved continuation.
        (0x2864c4, 0x534) => (0xb534, 0x1c000, XR, [
            0xe92d4c70, 0xe28db010, 0xe59f614c, 0xe1a04001,
            0xe1a05000, 0xe79f6006, 0xeb003eab, 0xe2440001,
        ]),
        // Optional XR Hagyoku controllers, not the other weapon styles.
        (0x2864c4, 0xd08) => (0x2d08, 0x1d000, BOW, [
            0xe92d4c70, 0xe28db010, 0xe1a04000, 0xe59f007c,
            0xe1a05001, 0xe08f0000, 0xe5906014, 0xeb006785,
        ]),
        (0x2864c4, 0x138) => (0x4138, 0x1c000, HBG, [
            0xe92d4c70, 0xe28db010, 0xe59f6050, 0xe1a04001,
            0xe1a05000, 0xe79f6006, 0xeb005c3a, 0xe3550000,
        ]),
        (0x2864c4, 0x590) => (0x2590, 0x7000, X, [
            0xe92d4c70, 0xe28db010, 0xe24dd010, 0xe1a05000,
            0xe59f00bc, 0xe1a04001, 0xe08f0000, 0xe5906038,
        ]),
        (0x173944, 0x4dc) => (0x34dc, 0x7000, X, [
            0xe92d48f0, 0xe28db010, 0xe1a06000, 0xe59f01d0,
            0xe1a04002, 0xe1a05001, 0xe08f0000, 0xe5907058,
        ]),
        (0x173944, 0xa34) => (0x3a34, 0x5000, BRIDGE, [
            0xe92d48f0, 0xe28db010, 0xe59f7120, 0xe1a04002,
            0xe1a05001, 0xe1a06000, 0xe79f7007, 0xeb00041e,
        ]),
        _ => return false,
    };
    let Some(base) = entry.checked_sub(offset) else { return false };
    if !text_region(base, size) {
        return false;
    }
    let h = unsafe { (base as *const [u32; 24]).read() };
    if h[4] != u32::from_le_bytes(*b"NRO0")
        || h[8..11] != [0, size, size]
        || h[16..21] != id
        || h[21..] != [0; 3]
        || unsafe { (entry as *const [u32; 8]).read() } != prologue
    {
        return false;
    }
    let (tail, instructions): (u32, &[u32]) = match id {
        // XR returns 1 for selected skills when its armor predicate
        // succeeds. Otherwise it restores actor, skill, frame and LR,
        // then tail-calls its predecessor through the slot at +210D0.
        XR => (0xb658, &[
            0xe1a00005, 0xebfffe8d, 0xe3500000, 0x0a000004, 0xe3a00001,
            0xe8bd8c70, 0xe3000137, 0xe1540000, 0x0afffff6, 0xe1a00005,
            0xe1a01004, 0xe1a02006, 0xe8bd4c70, 0xe12fff12, 0x00015b80,
        ]),
        BOW => (0x2d7c, &[
            0xe3a00001, 0xe8bd8c70, 0xe1a00004, 0xe1a01005, 0xe1a02006,
            0xe8bd4c70, 0xe12fff12, 0x0001ef5c, 0x0001ef8c, 0x0001efbc,
        ]),
        HBG => (0x417c, &[
            0xe3a00001, 0xe8bd8c70, 0xe1a00005, 0xe1a01004, 0xe1a02006,
            0xe8bd4c70, 0xe12fff12, 0x0001beac, 0x0001bf0c,
        ]),
        X | BRIDGE => return true,
        _ => return false,
    };
    // These fixed offsets are all inside the verified RX mapping.
    let words = unsafe { core::slice::from_raw_parts((base + tail) as *const u32, instructions.len()) };
    words == instructions
}
