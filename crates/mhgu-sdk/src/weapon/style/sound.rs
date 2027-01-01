//! Positional requests on GU's audio queue.
use super::resource::CachedResource;
use core::ffi::CStr;

pub struct Bank {
    async_only: bool,
    resource: CachedResource,
}

impl Bank {
    pub const fn new(path: &'static CStr) -> Self {
        Self {
            async_only: false,
            resource: CachedResource::new(0x2125bec, path),
        }
    }

    /// Like new, but a missed preload (e.g. a first network event) can
    /// only enqueue a background request. Never wait for media in combat.
    pub const fn new_async(path: &'static CStr) -> Self {
        Self {
            async_only: true,
            ..Self::new(path)
        }
    }

    unsafe fn ready(&self) -> Option<u32> {
        if self.async_only {
            unsafe { self.resource.get_async() }
        } else {
            unsafe { self.resource.get() }
        }
    }

    /// Queue the native sound bank without playing a cue.
    ///
    /// # Safety
    /// Call on the game thread after the resource manager has initialized.
    pub unsafe fn preload(&self) {
        unsafe { self.resource.preload() };
    }

    /// Queue a request using the hunter as the positional audio owner.
    ///
    /// # Safety
    /// The actor must be a live hunter on GU's game thread.
    pub unsafe fn play(&self, actor: u32, id: u8) {
        unsafe {
            self.play_at(
                actor,
                id,
                ((actor + 64) as *const [f32; 3]).read_unaligned(),
            );
        }
    }

    /// Queue a hunter-owned cue at the given world position. GU copies the coordinates.
    ///
    /// # Safety
    /// The actor must be a live hunter on GU's game thread.
    pub unsafe fn play_at(&self, actor: u32, id: u8, position: [f32; 3]) {
        unsafe { self.try_play_at(actor, id, position) };
    }

    /// Return true when the cue was submitted. GU still applies its area and mixer limits.
    ///
    /// # Safety
    /// The actor must be a live hunter on GU's game thread.
    pub unsafe fn try_play_at(&self, actor: u32, id: u8, position: [f32; 3]) -> bool {
        unsafe { self.queue_at(7, actor, id, position) }
    }

    /// Queue a private sound request using GU's enemy mixer group. GU filters
    /// the actor's area and copies the world position when it accepts the cue.
    pub fn play_monster_at(
        &self,
        ctx: &crate::monster::context::MonsterContext<'_>,
        id: u8,
        position: [f32; 3],
    ) {
        // 4EFB98 queues the same owned world-position proof in group 8.
        unsafe { self.queue_at(8, ctx.actor_address(), id, position) };
    }

    unsafe fn queue_at(&self, group: u32, actor: u32, id: u8, position: [f32; 3]) -> bool {
        unsafe {
            let engine = (crate::memory::entry(0x1896f5c) as *const u32).read();
            if engine == 0 {
                return false;
            }
            let Some(resource) = self.ready() else {
                return false;
            };
            let cue = 4096 + u32::from(id);
            let lookup: unsafe extern "C" fn(u32, u32) -> u32 =
                core::mem::transmute(crate::memory::entry(0xb68280));
            if lookup(resource, cue) == 0 {
                return false;
            }
            let queue: unsafe extern "C" fn(u32, u32, u32, u32, u32, u32) -> u32 =
                core::mem::transmute(crate::memory::entry(0x4eeaa4));
            queue(engine, group, resource, cue, actor, position.as_ptr() as u32);
            true
        }
    }
}

/// Draw from GU's hunter random source at 27C8F8.
/// # Safety
/// The call must run on GU's game thread after initialization.
pub unsafe fn random_u32() -> u32 {
    let draw: unsafe extern "C" fn() -> u32 =
        unsafe { core::mem::transmute(crate::memory::entry(0x27c8f8)) };
    unsafe { draw() }
}


/// GU SND commands 0x67 (surface) and 0x68 (equipment), dispatched with the
/// hunter's live floor material, equipped armour sound type, and area filters.
#[derive(Clone, Copy)]
pub enum ContactSound {
    Footstep(u8),
    Armour,
    WaistArmour,
    ArmArmour,
}

/// # Safety
/// The hunter must be a live game-thread actor.
pub unsafe fn contact(actor: u32, sound: ContactSound) {
    let (group, variant) = match sound {
        ContactSound::Footstep(cue) => (9, u32::from(cue)),
        ContactSound::Armour => (5, 0),
        // 4F0BE8 type 5 selects the arm and waist slots at +9360/+9364.
        ContactSound::ArmArmour => (5, 1),
        ContactSound::WaistArmour => (5, 2),
    };
    unsafe {
        let engine = (crate::memory::entry(0x1896f5c) as *const u32).read();
        if engine != 0 {
            let play: unsafe extern "C" fn(u32, u32, u32, u32, u32, u32, u32) =
                core::mem::transmute(crate::memory::entry(0x4f0be8));
            play(engine, actor, 0, 0, 0, group, variant);
        }
    }
}
