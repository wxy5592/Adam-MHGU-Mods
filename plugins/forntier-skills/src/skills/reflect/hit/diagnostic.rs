//! Read-only reflection diagnostics. The part buffer is a proposal to GU 97DDC, not current HP.
//! Compare with the same spawn on later collision passes, including lethal hits.
use super::{Pending, ROSTER, Shared, Target, Vec, read};

struct Observation {
    target: Target,
    manager: u32,
    pass: u8,
    hp: i32,
    queued: i32,
    other: i32,
}

static WATCH: Shared<Vec<Observation>> = Shared::new(Vec::new());
static STARTED: Shared<bool> = Shared::new(false);

pub(super) struct Sample {
    hp: i32,
    buffer: i32,
}

unsafe fn total(status: u32) -> i32 {
    // GU 97DDC interprets the eight health entries as signed halfwords.
    (0..8)
        .map(|i| i32::from(unsafe { read::<i16>(status, 1160 + 2 * i) }))
        .sum()
}

impl Sample {
    pub(super) unsafe fn before(hit: &Pending) -> Self {
        let status = hit.target.status;
        unsafe {
            Self {
                hp: read(status, 880),
                buffer: total(status),
            }
        }
    }

    pub(super) unsafe fn after(self, hit: &Pending, owned: bool) {
        let target = hit.target;
        let delta = unsafe { total(target.status) } - self.buffer;
        if !owned {
            // A later HP update may include other attacks and arrive many
            // frames later. This client has no authoritative receipt.
            trace!(
                "remote_contact slot={} set_id={} part={} requested={} buffered={} controller_ack=unknown",
                target.slot, target.spawn.set_id, target.part, hit.amount, delta
            );
            return;
        }
        trace!(
            "submit slot={} part={} requested={} buffered={} prior={} hp_before={}",
            target.slot, target.part, hit.amount, delta, self.buffer, self.hp
        );
        WATCH.with(|samples| {
            // Several successful blocks may share one native HP update.
            if let Some(old) = samples
                .iter_mut()
                .find(|s| s.target.status == target.status)
            {
                if old.pass == 0 {
                    old.queued += delta;
                    return;
                }
                // Don't count the next hit's HP change twice.
                trace!(
                    "hp slot={} result=overlap pass={} drop=0 buffered={}",
                    old.target.slot, old.pass, old.queued
                );
                samples.retain(|s| s.target.status != target.status);
            }
            samples.push(Observation {
                target,
                manager: hit.manager,
                pass: 0,
                hp: self.hp,
                queued: delta,
                other: self.buffer,
            });
        });
    }
}

unsafe fn current_hp(target: Target) -> Option<i32> {
    // Do not use live_status here. It deliberately filters out dead monsters.
    unsafe {
        let roster = read::<u32>(forge::mem::text_addr(), ROSTER);
        if roster == 0 {
            return None;
        }
        let actor = read::<u32>(roster, 28 + 4 * u32::from(target.slot));
        if actor != target.actor {
            return None;
        }
        let status = read::<u32>(actor, 5160);
        if status != target.status
            || read::<u16>(actor, 46576) != target.spawn.kind
            || read::<u16>(status, 438) != target.spawn.set_id
            || read::<u8>(status, 23744) != target.spawn.revision
        {
            return None;
        }
        Some(read(status, 880))
    }
}

pub(super) unsafe fn poll(manager: u32) {
    if !STARTED.with(|started| core::mem::replace(started, true)) {
        trace!("collision callback active");
    }
    WATCH.with(|samples| {
        samples.retain_mut(|s| {
            let slot = s.target.slot;
            let Some(hp) = (if manager == s.manager {
                unsafe { current_hp(s.target) }
            } else {
                None
            }) else {
                trace!("hp slot={slot} result=unavailable (target changed)");
                return false;
            };
            s.pass += 1;
            // Check at least the next pass. Allow delayed processing without
            // attributing future attacks to a reflection indefinitely.
            if hp == s.hp && s.pass < 3 {
                return true;
            }
            trace!(
                "hp slot={slot} kind={} pass={} before={} after={hp} drop={} buffered={} prior={}",
                s.target.spawn.kind,
                s.pass,
                s.hp,
                s.hp - hp,
                s.queued,
                s.other
            );
            false
        })
    });
}
