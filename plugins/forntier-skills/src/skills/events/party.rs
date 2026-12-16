use mhgu_sdk::{
    combat::collision::scene_frames,
    sync::Shared,
    weapon::style::{hunter, remote::Roster},
};

// 20BD08 declares mParam.mSyncParam as u64. 203ADC writes bits 0..46.
// GU reads only those bits at 203C68. Never tag the SDK's position packets.
const MASK: u32 = 0xffff_8000;
const PREFIX: u32 = 0xa652_0000;
const FLAGS: u32 = 0x19ad8000; // T162, E528, E252, E501, E494 and T182. Preserve the legacy two-bit tags.
const TAG: u32 = MASK & !FLAGS;

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base + offset) as *const T).read() }
}

// A reused GU stack packet can still contain the previous flags. Clear
// only our known tags before the individual listeners contribute.
pub(super) unsafe fn prepare(packet: u32) {
    let high = (packet + 20) as *mut u32;
    let raw = unsafe { high.read() };
    if raw & TAG == PREFIX && raw & FLAGS != 0 {
        unsafe { high.write(raw & !MASK) };
    }
}

// Weapon 15 selects the native Prowler packet layout. Also reject the
// transition interval where the actor has switched but gear has not.
pub(in crate::skills) unsafe fn is_hunter(actor: u32) -> bool {
    unsafe {
        actor != 0
            && read::<u8>(actor, 5068) & 4 == 0
            && hunter::equipped_weapon(actor).is_some_and(|v| v != 15)
    }
}

#[derive(Clone, Copy, PartialEq)]
struct Identity {
    actor: u32,
    equipment: u32,
    quest: u32,
    area: u8,
}

unsafe fn identity(actor: u32) -> Option<Identity> {
    unsafe {
        let world: u32 = read(forge::mem::text_addr(), 0x188ad90);
        if world == 0 || !is_hunter(actor) || read::<u32>(actor, 5064) != 0 {
            return None;
        }
        let quest = read(world, 164);
        let equipment = read(actor, 5060);
        (quest != 0 && equipment != 0).then_some(Identity {
            actor,
            equipment,
            quest,
            area: hunter::area(actor),
        })
    }
}

#[derive(Clone, Copy)]
struct Remote {
    owner: Identity,
    remaining: f32,
}

// Independent lifetimes, one shared packet. Publishing refreshes both
// timers even if only one skill requested the snapshot.
pub(in crate::skills) struct Channel {
    flag: u32,
    cross_area: bool,
    peers: Shared<[Option<Remote>; 4]>,
    sent: Shared<Option<(Identity, f32)>>,
}

pub(in crate::skills) static SHUREN: Channel = Channel::new(0x8000);
pub(in crate::skills) static GAROU: Channel = Channel::new(0x10000);
pub(in crate::skills) static FUTAI: Channel = Channel::new(0x40000);

pub(in crate::skills) static THUNDER: Channel = Channel::new(0x80000);

pub(in crate::skills) static RED: Channel = Channel::new(0x200000);
pub(in crate::skills) static BLUE: Channel = Channel::new(0x800000);
pub(in crate::skills) static BOOST: Channel = Channel::new(0x1000000);

impl Channel {
    const fn new(flag: u32) -> Self {
        Self {
            flag,
            cross_area: false,
            peers: Shared::new([None; 4]),
            sent: Shared::new(None),
        }
    }

    pub(in crate::skills) const fn quest_wide(flag: u32) -> Self {
        assert!(flag.count_ones() == 1 && flag & FLAGS != 0);
        Self { cross_area: true, ..Self::new(flag) }
    }

    unsafe fn owner(&self, actor: u32) -> Option<Identity> {
        let mut id = unsafe { identity(actor)? };
        if self.cross_area {
            id.area = 0;
        }
        Some(id)
    }

    pub(in crate::skills) fn changed(&self) {
        self.sent.with(|last| {
            if let Some((_, left)) = last {
                *left = 0.;
            }
        });
    }

    pub(in crate::skills) unsafe fn send(&self, actor: u32, packet: u32, active: bool) {
        unsafe {
            if hunter::local() != Some(actor) {
                return;
            }
            let high = (packet + 20) as *mut u32;
            let raw = high.read();
            if active {
                let prior = if raw & TAG == PREFIX { raw & FLAGS } else { 0 };
                high.write((raw & !MASK) | PREFIX | prior | self.flag);
                let owner = self.owner(actor);
                self.sent.with(|last| *last = owner.map(|id| (id, 60.)));
            } else {
                self.sent.with(|last| *last = None);
            }
        }
    }

    pub(in crate::skills) unsafe fn receive(&self, slot: usize, packet: u32) {
        unsafe {
            let remote = Roster::current()
                .and_then(|r| r.peer(slot))
                .filter(|_| read::<u32>(packet, 20) & (TAG | self.flag) == PREFIX | self.flag)
                .and_then(|actor| self.owner(actor))
                .map(|owner| Remote {
                    owner,
                    remaining: 180.,
                });
            self.peers.with(|peers| peers[slot] = remote);
        }
    }

    pub(in crate::skills) unsafe fn enabled(&self, actor: u32) -> bool {
        let Some(slot) = (unsafe { Roster::current() }).and_then(|r| r.peer_index(actor)) else {
            return false;
        };
        self.peers
            .with(|peers| peers[slot])
            .is_some_and(|p| unsafe { p.owner.actor == actor && self.owner(actor) == Some(p.owner) })
    }

    pub(in crate::skills) unsafe fn tick(&self, roster: Option<&Roster>, active: bool) {
        let Some(roster) = roster else {
            self.peers.with(|peers| peers.fill(None));
            self.sent.with(|last| *last = None);
            return;
        };
        let dt = scene_frames();
        self.peers.with(|peers| {
            for (slot, entry) in peers.iter_mut().enumerate() {
                if let Some(remote) = entry {
                    remote.remaining -= dt;
                    if roster.peer(slot) != Some(remote.owner.actor)
                        || remote.remaining <= 0.
                        || unsafe { self.owner(remote.owner.actor) } != Some(remote.owner)
                    {
                        *entry = None;
                    }
                }
            }
        });
        let actor = roster.local();
        // GU 29C368 sends only in certain actions. Refresh the same snapshot
        // on entry, after a menu change and when the stock timer has been idle.
        if dt == 0. || !(0..4).any(|slot| roster.peer(slot).is_some()) {
            return;
        }
        unsafe {
            let Some(id) = self.owner(actor) else { return };

            let due = self.sent.with(|last| {
                if let Some((owner, left)) = last
                    && *owner == id
                {
                    *left -= dt;
                    if *left > 0. {
                        return false;
                    }
                    return true;
                }
                *last = None;
                active
            });
            if !due || !hunter::is_quest(actor) {
                return;
            }
            publish(actor);
        }
    }
}

pub(in crate::skills) unsafe fn publish(actor: u32) {
    unsafe {
        let base = forge::mem::text_addr();
        let network: u32 = read(base, 0x18843f0);
        if network != 0 {
            let get: unsafe extern "C" fn(u32, u32) -> u32 = core::mem::transmute(base + 0x227b3c);
            let process = get(network, 20);
            if process != 0 {
                let publish: unsafe extern "C" fn(u32, u32) -> u32 =
                    core::mem::transmute(base + 0x203adc);
                publish(process, actor);
            }
        }
    }
}

#[cfg(skill_fx)]
pub(in crate::skills) mod visuals;
