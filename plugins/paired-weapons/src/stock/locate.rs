//! Read-only discovery of the eight supported upstream NROs, after Forge init.
//! The SDK's per-style slots have no public getter. Do not rebind them or
//! depend on the layout of its private registry, an NRO order or a log address.
use core::arch::asm;

// AArch32 QueryMemory. In MHGURecomp 0.22.4 the interpreter dispatches SVC 6
// to svc_impl (RVA CD4F9). forge_init (1BD73..1BDD1) records each loaded
// image's RX, R, RW segments separately, including BSS in the last segment.
#[derive(Default)]
#[repr(C)]
struct MemoryInfo {
    start: u64,
    size: u64,
    kind: u32,
    attr: u32,
    perm: u32,
    ipc_refs: u32,
    device_refs: u32,
    padding: u32,
}

const END: u64 = 1 << 32;

fn region(address: u32) -> Option<MemoryInfo> {
    let mut info = MemoryInfo::default();
    let result: u32;
    unsafe {
        asm!(
            "svc #6",
            inout("r0") &mut info as *mut MemoryInfo => result,
            out("r1") _,
            in("r2") address,
            in("r3") 0u32,
            options(nostack),
        );
    }
    if result != 0
        || info.start != u64::from(address)
        || info.size == 0
        || info.start.checked_add(info.size)? > END
    {
        return None;
    }
    Some(info)
}

struct Image {
    // MOD0 offset, text, rodata, data, BSS (bytes).
    layout: [u32; 5],
    // All 20 bytes of the linker build ID, as little-endian words.
    id: [u32; 5],
}

// 1-frontier-weapons in style ID order 10..17. Different builds, including
// the Adam companion controllers with built-in effects, are intentionally skipped.
const IMAGES: [Image; 8] = [
    Image {
        // great_sword_extreme
        layout: [0x2762b, 0x1b000, 0xe000, 0x1000, 0x1000],
        id: [0x612b87ce, 0x55196fad, 0x094ec9ab, 0x56ca6af0, 0x1f4777ca],
    },
    Image {
        // dual_blades_extreme
        layout: [0x26779, 0x1a000, 0xe000, 0x3000, 0x2000],
        id: [0x024cb47f, 0x124024d8, 0xd1815f44, 0x5a9ea020, 0x9c25ef34],
    },
    Image {
        // long_sword_extreme
        layout: [0x31d4d, 0x26000, 0xd000, 0x2000, 0x2000],
        id: [0xd980921d, 0xa3989f49, 0x1b2b16e3, 0x96540adf, 0x2bdb79fa],
    },
    Image {
        // switch_axe_extreme
        layout: [0x548d1, 0x24000, 0x32000, 0x1000, 0x1000],
        id: [0x7924dd43, 0xc6a32399, 0x14e16343, 0xf7176740, 0xd5c22843],
    },
    Image {
        // sword_shield_extreme
        layout: [0x1fb5d, 0x16000, 0xb000, 0x2000, 0x1000],
        id: [0x16842886, 0xcd61b1db, 0x576245d4, 0x2bca48cb, 0xb90da4f3],
    },
    Image {
        // gunlance_extreme
        layout: [0x33a0e, 0x25000, 0x10000, 0x1000, 0x1000],
        id: [0xe9feaa26, 0x7f626ca7, 0x7c032559, 0xaaa30d22, 0x4eb62ccb],
    },
    Image {
        // magnet_spike
        layout: [0xce1a5, 0x40000, 0x90000, 0x2000, 0x1000],
        id: [0xd24ea411, 0x615d6f56, 0x3bce4ecb, 0xbbc6cb3e, 0x375d404d],
    },
    Image {
        // tonfa
        layout: [0x857cd, 0x2d000, 0x5a000, 0x2000, 0x2000],
        id: [0x3b249e12, 0xd4253a12, 0x6a3aef70, 0x894fbb62, 0x29998491],
    },
];

unsafe fn identify(map: &MemoryInfo) -> Option<usize> {
    let base = map.start as u32;
    if base == 0
        || base & 0xfff != 0
        || map.kind != 3
        || map.perm != 5
        || !IMAGES.iter().any(|i| u64::from(i.layout[1]) == map.size)
    {
        return None;
    }
    // The loader retains NRO0 at +16. Never dereference a header-supplied
    // offset. Only use constants for a known build and verified mappings.
    let h = unsafe { (base as *const [u32; 24]).read() };
    if h[4] != u32::from_le_bytes(*b"NRO0") || h[21..] != [0; 3] {
        return None;
    }
    let index = IMAGES.iter().position(|image| h[16..21] == image.id)?;
    let [module, text, ro, data, bss] = IMAGES[index].layout;
    if map.size != u64::from(text)
        || h[1] != module
        || h[6] != text + ro + data
        || h[8..15] != [0, text, text, ro, text + ro, data, bss]
    {
        return None;
    }
    let r = region(base.checked_add(text)?)?;
    let w = region(base.checked_add(text + ro)?)?;
    if (r.kind, r.perm, r.size) != (3, 1, u64::from(ro))
        || (w.kind, w.perm, w.size) != (4, 3, u64::from(data + bss))
    {
        return None;
    }
    let magic = unsafe { ((base + module) as *const u32).read_unaligned() };
    (magic == u32::from_le_bytes(*b"MOD0")).then_some(index)
}

// Keep a local ELF symbol so the replay can run just the read-only pass.
core::arch::global_asm!(".hidden paired_stock_locate");
#[inline(never)]
#[unsafe(no_mangle)]
unsafe extern "C" fn paired_stock_locate(out: &mut [u32; 8]) -> bool {
    let mut next = 0u32;
    let mut seen = 0u8;
    *out = [0; 8];
    // The PC kernel table holds at most 1024 regions, plus the unmapped gaps.
    for _ in 0..2049 {
        let Some(map) = region(next) else {
            return false;
        };
        if let Some(i) = unsafe { identify(&map) } {
            // Reject every copy of a duplicate, regardless of load order.
            out[i] = if seen & (1 << i) == 0 { next } else { 0 };
            seen |= 1 << i;
        }
        let end = map.start + map.size;
        if end == END {
            return true;
        }
        next = end as u32;
    }
    false
}

/// # Safety
/// Run once on the game thread after all resident plugins have initialized.
/// Callers must check each intended site before using a matching base.
pub(super) unsafe fn visit(mut accept: impl FnMut(u32, u32)) {
    let mut bases = [0; 8];
    if unsafe { paired_stock_locate(&mut bases) } {
        for (index, base) in bases.into_iter().enumerate() {
            if base != 0 {
                accept(index as u32 + 10, base);
            }
        }
    }
}
