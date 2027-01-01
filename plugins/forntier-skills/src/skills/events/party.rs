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

// GU 203ADC/203C68 use mAffinityNear (+10) only for Prowlers. Preserve
// all 47 native parameter bits and the original 17-bit overlay for old peers.
// Keep the original visual-only tags when neither rank is present.
const PLAIN: u16 = 0xf5a0;
const POINT: u16 = 0xf5b0;
const VISUAL: u16 = 0xf5c0;
const LEGACY_FX: u16 = 0xf51c;
const CURRENT_FX: u16 = 0xf51d;
// katsu::peer sends its own one-hop message before rank listeners run.
const KATSU_RELAY: u16 = 0x4b53;

fn split_tag(tag: u16) -> (u16, u8) {
    let ranks = (tag & 15) as u8;
    if (1..=11).contains(&ranks) {
        match tag & !15 {
            PLAIN => return (0, ranks),
            POINT => return (LEGACY_FX, ranks),
            VISUAL => return (CURRENT_FX, ranks),
            _ => {}
        }
    }
    (tag, 0)
}

fn join_tag(visual: u16, ranks: u8) -> u16 {
    if ranks == 0 {
        return visual;
    }
    let marker = match visual {
        LEGACY_FX => POINT,
        CURRENT_FX => VISUAL,
        _ => PLAIN,
    };
    marker | u16::from(ranks)
}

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
    // Restore an old visual header so visuals::pack can discard the stale
    // payload even when the next frame only carries a gameplay rank.
    let tag = (packet + 10) as *mut u16;
    let (visual, ranks) = split_tag(unsafe { tag.read() });
    if ranks != 0 {
        unsafe { tag.write(visual) };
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
    rank: u8,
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
        Self {
            cross_area: true,
            ..Self::new(flag)
        }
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
            }
            self.remember(actor, active);
        }
    }

    unsafe fn remember(&self, actor: u32, active: bool) {
        let owner = if active {
            unsafe { self.owner(actor) }
        } else {
            None
        };
        self.sent.with(|last| *last = owner.map(|id| (id, 60.)));
    }

    pub(in crate::skills) unsafe fn receive(&self, slot: usize, packet: u32) {
        let raw = unsafe { read::<u32>(packet, 20) };
        let on = raw & (TAG | self.flag) == PREFIX | self.flag;
        unsafe { self.receive_rank(slot, u8::from(on)) }
    }

    unsafe fn receive_rank(&self, slot: usize, rank: u8) {
        unsafe {
            let remote = Roster::current()
                .and_then(|r| r.peer(slot))
                .filter(|_| rank != 0)
                .and_then(|actor| self.owner(actor))
                .map(|owner| Remote {
                    owner,
                    remaining: 180.,
                    rank,
                });
            self.peers.with(|peers| peers[slot] = remote);
        }
    }

    pub(in crate::skills) unsafe fn enabled(&self, actor: u32) -> bool {
        unsafe { self.rank(actor) != 0 }
    }

    unsafe fn rank(&self, actor: u32) -> u8 {
        let Some(slot) = (unsafe { Roster::current() }).and_then(|r| r.peer_index(actor)) else {
            return 0;
        };
        self.peers
            .with(|peers| peers[slot])
            .filter(|p| unsafe { p.owner.actor == actor && self.owner(actor) == Some(p.owner) })
            .map_or(0, |p| p.rank)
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

// A single rank per sender and skill. The heartbeat and stale owner checks
// are shared with the original boolean flags, independently of FX preferences.
pub(in crate::skills) struct RankChannel {
    channel: Channel,
    shift: u8,
    limit: u8,
}
pub(in crate::skills) static MAKUNASHI: RankChannel = RankChannel::new(0, 3);
pub(in crate::skills) static FLAME: RankChannel = RankChannel::new(2, 2);

impl RankChannel {
    const fn new(shift: u8, limit: u8) -> Self {
        Self {
            channel: Channel::new(0),
            shift,
            limit,
        }
    }

    pub(in crate::skills) fn running(&self) -> bool {
        self.channel.sent.with(|s| s.is_some())
            || self.channel.peers.with(|p| p.iter().any(Option::is_some))
    }

    pub(in crate::skills) fn reset(&self) {
        self.channel.sent.with(|s| *s = None);
        self.channel.peers.with(|p| p.fill(None));
    }

    pub(in crate::skills) fn changed(&self) {
        self.channel.changed();
    }

    pub(in crate::skills) unsafe fn send(&self, actor: u32, packet: u32, rank: u8) {
        unsafe {
            if hunter::local() != Some(actor) || read::<u16>(packet, 10) == KATSU_RELAY {
                return;
            }
            let active = (1..=self.limit).contains(&rank);
            if active {
                let tag = (packet + 10) as *mut u16;
                let (visual, prior) = split_tag(tag.read());
                let next = (prior & !(3 << self.shift)) | (rank << self.shift);
                tag.write(join_tag(visual, next));
            }
            self.channel.remember(actor, active);
        }
    }

    pub(in crate::skills) unsafe fn receive(&self, slot: usize, packet: u32) {
        let tag = unsafe { read::<u16>(packet, 10) };
        if tag == KATSU_RELAY {
            return;
        }
        let (_, ranks) = split_tag(tag);
        unsafe { self.channel.receive_rank(slot, (ranks >> self.shift) & 3) };
    }

    pub(in crate::skills) unsafe fn rank(&self, actor: u32) -> u8 {
        // A remote hunter may stay in the roster across a faint or the
        // observer's own area transition even without a new snapshot.
        unsafe {
            let rank = self.channel.rank(actor);
            if rank != 0
                && hunter::is_alive(actor)
                && hunter::local().is_some_and(|me| hunter::area(me) == hunter::area(actor))
            {
                rank
            } else {
                0
            }
        }
    }

    pub(in crate::skills) unsafe fn tick(&self, roster: Option<&Roster>, rank: u8) {
        unsafe { self.channel.tick(roster, rank > 0) };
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
