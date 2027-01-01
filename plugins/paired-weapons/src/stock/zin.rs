//! Optional lightning on the two Adam Zinogre models. Both weapons use the
//! same resource route. No particle bank is requested for an ordinary weapon.
use super::{Frame, read};
use mhgu_sdk::weapon::style::{
    action, archive, hunter,
    particle::{self, Anchor, Bank},
};
#[path = "../../../tonfa/src/dual_element.rs"]
mod dual_element;

static MS: Bank = Bank::new(
    cr"effect\frontier_zin_bolt\particles",
    &[0, 0, 2, 0, 2, 0, 2, 0],
);
static TF: Bank = Bank::new(
    cr"effect\frontier_zin_bolt\particles",
    &[0, 0, 2, 0, 2, 0, 2, 0],
);

pub(super) fn register(id: u32) {
    // Some custom equipment maps only the mesh. Its motion and HUD still
    // live in the stock weapon archive. Keep the controller's frontier_tf.
    let namespaces: &[&core::ffi::CStr] = if id == 16 {
        &[c"frontier_ms", c"magnet_spike", c"frontier_magnet_spike"]
    } else {
        &[c"tonfa"]
    };
    let archive = if id == 16 {
        cr"arc\frontier\magnet_spike"
    } else {
        cr"arc\frontier\tonfa"
    };
    for &namespace in namespaces {
        if !archive::bind(archive::Route {
            namespace,
            archive,
            dependency: None,
        }) {
            forge::log::prelude::warn!("Adam weapon hooks: base archive unavailable for {id}");
        }
    }
    if !archive::bind(archive::Route {
        namespace: c"frontier_zin_bolt",
        archive: cr"arc\adam\zin_bolt",
        dependency: None,
    }) {
        forge::log::prelude::warn!("Adam weapon hooks: Zinogre arc unavailable");
    }
    if id == 17 && dual_element::register().is_err() {
        forge::log::prelude::warn!("Adam weapon hooks: Zinogre Tonfa identity unavailable");
    }
}

#[inline(never)]
unsafe fn zin_charge(actor: u32, full: bool) {
    unsafe {
        if actor != 0
            && hunter::uses_primary_model(actor, cr"weapon\adam\zin_ms\zin")
            && hunter::in_displayed_area(actor)
            && action::weapon_drawn(actor)
            && let Some(parent) = particle::weapon_parent(actor)
        {
            MS.emit(
                usize::from(!full),
                Anchor::Joint {
                    parent,
                    joint: 4,
                    offset: None,
                },
            );
        }
    }
}

pub(super) unsafe fn charge(f: &mut Frame) {
    // After the stock affinity/charge truncations, before committing the new
    // meter. Use the same arm of Boost::Charging as the stock controller.
    unsafe {
        if f.r[1] > u32::from(read::<u16>(f.r[0], 2)) {
            let actor = read(f.r[5], 0xe4);
            zin_charge(actor, f.r[1] == 1000);
        }
    }
}

pub(super) unsafe fn spark(f: &mut Frame) {
    // The spark branch runs just once even across a multi-frame skip.
    // The callers retain their hunter in callee-saved r4 and r6 respectively.
    unsafe {
        let fp = f.r[11];
        let slot = match read::<u32>(fp, 4).wrapping_sub(f.base) {
            0x256c => 0x1c,
            0x86d0 => 0x14,
            _ => return,
        };
        zin_charge(read(fp - slot, 0), false);
    }
}

#[inline(never)]
fn zin_arc(point: Option<[f32; 3]>, full: bool) {
    if let Some(position) = point {
        unsafe {
            TF.emit(
                usize::from(!full),
                Anchor::ScaledWorld {
                    position,
                    angles: [0; 3],
                    scale: if full { 0.95 } else { 0.65 },
                },
            );
        }
    }
}

const BOLT: u32 = 1 << 31;
pub(super) unsafe fn progress(f: &mut Frame) {
    // ARM state uses a different message. This is the PROGRESS-only path.
    // STRH stores the original joint, whereas the packet retains all 32 bits.
    unsafe {
        if f.r[2] <= u32::from(read::<u16>(f.r[1], 10)) || !dual_element::is_zin(read(f.sp(), 0x70))
        {
            return;
        }
        f.r[9] |= BOLT;
        let displayed: unsafe extern "C" fn(u32) -> bool = core::mem::transmute(f.base + 0x237b8);
        if displayed(f.r[10]) {
            let point = (read::<u32>(f.sp(), 0x18) == 1).then(|| read(f.sp(), 0x1c));
            zin_arc(point, f.r[2] == f.r[6]);
        }
    }
}

pub(super) unsafe fn progress_peer(f: &mut Frame) {
    unsafe {
        // hit_flash has already resolved the joint and checked area and
        // packet serial. Its caller saved receive()'s r4 (MonsterState).
        let fp = f.r[11];
        if read::<u32>(fp, 4) != f.base + 0x2584 {
            return;
        }
        let caller = read::<u32>(fp, 0);
        let packet = read::<u32>(caller - 0x1c, 0);
        if read::<u32>(packet, 0x18) & BOLT != 0 {
            zin_arc(Some(read(f.r[5], 4)), read::<u32>(fp, 12) == 6);
        }
    }
}
