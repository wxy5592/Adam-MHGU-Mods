//! 81F04F48 / 81F04B82. Save the evading motion at contact, never the
//! recovery motion. Both skills keep their own window so either can be disabled.
use super::buildup::{Owner, Serials};
use mhgu_sdk::{
    combat::collision::attack::AttackScene,
    weapon::style::{action, hunter, movement},
};

#[derive(Default)]
pub(super) struct Window {
    area: Option<u8>,
    blocked: bool,
    pending: Option<(u16, u16)>,
    seen: Serials,
}

impl Window {
    pub fn cancel(&mut self) {
        // A guard/Valor cancellation must not consume this contact serial.
        // Successful dodges take the pending motion first and retain its serial.
        if self.pending.take().is_some() {
            self.seen.len -= 1;
        }
        self.blocked = true;
    }

    // Adept is already a confirmed monster dodge. Suppress its normal overlap.
    pub unsafe fn adept(&mut self, actor: u32) -> Option<(u16, u16)> {
        if self.blocked {
            return None;
        }
        let motion = self
            .pending
            .take()
            .unwrap_or_else(|| unsafe { action::current(actor) });
        self.cancel();
        Some(motion)
    }

    pub unsafe fn scan(&mut self, scene: &AttackScene<'_>, remember: bool) -> Option<(u16, u16)> {
        let a = scene.owner();
        let area = unsafe { hunter::area(a) };
        if self.area != Some(area) {
            *self = Self {
                area: Some(area),
                ..Default::default()
            };
        }
        let motion = unsafe { action::current(a) };
        if matches!(motion.0, 64 | 256) || unsafe { *((a + 9488) as *const u32) } & 16 != 0 {
            self.cancel();
        }
        if unsafe { movement::evade_invulnerability_remaining(a) } <= 0. {
            self.blocked = false;
            if !remember {
                self.seen.len = 0;
            }
            return self.pending.take();
        }
        if !self.blocked && self.pending.is_none() {
            if remember {
                self.seen.retain(|id| scene.strike_is_live(id));
            }
            scene.visit_body_hits(|serial, _| {
                if self.pending.is_none() && self.seen.insert(serial) {
                    self.pending = Some(motion);
                }
            });
        }
        None
    }
}

pub(super) unsafe fn local() -> Option<Owner> {
    unsafe { Owner::current(hunter::local()?) }
}
