//! Only the local hunter's active cEquip cache. No changes to weapon tables,
//! inventory, base stats (DEE34), or saved equipment.
use super::{
    combat::{get, put},
    enabled,
};
use mhgu_sdk::{sync::Shared, weapon::style::{hunter, registry}};

const OPTIONS: u32 = 128;
const CURRENT: u32 = 854; // GU 27C708 -> E173C, indices 27..29
const AMMO: u32 = 11138;
const CAPACITY: u32 = 11140;
const GL_SIZES: [i16; 3] = [5, 2, 3];

fn choice(first: u32, count: u32) -> Option<usize> {
    (0..count)
        .find(|&i| enabled(OPTIONS + first + i))
        .map(|i| i as usize)
}

#[derive(Clone, Copy)]
struct Patch {
    actor: u32,
    equip: u32,
    weapon: u8,
    original: [i16; 3],
    applied: [i16; 3],
    capacity: Option<(u8, u8)>,
}

static ACTIVE: Shared<Option<Patch>> = Shared::new(None);

pub(super) fn gl_family() -> Option<usize> {
    (0..3).find(|&i| enabled(super::flavor::GL_FAMILY + i as u32))
}

pub(super) fn gl_level(base: u32, extreme: bool) -> u32 {
    let bonus = (0..3).find(|&i| enabled(super::flavor::GL_LEVEL + i)).map_or(0, |i| i + 1);
    (base + bonus).min(if extreme { 8 } else { 4 })
}

// FZ 811D9A74 / 811D9D8C: (native | rapid) & !cancel.
// PC +160[ammo].byte2 counts *extra* rounds. GU E1120 counts all
// projectiles. Use GU rapidshotData.raps standard damage / recoil
// profiles 1,2,4,6,8,13,15,16,17 only when adding a new burst.
const RAPID: [(u32, [u8; 3]); 9] = [
    (0, [5, 80, 0]),
    (1, [5, 80, 0]),
    (3, [3, 70, 0]),
    (6, [3, 80, 1]),
    (9, [2, 70, 1]),
    (15, [5, 70, 0]),
    (16, [3, 70, 0]),
    (17, [3, 70, 0]),
    (18, [3, 70, 0]),
];

#[derive(Clone, Copy, PartialEq, Eq)]
struct Burst {
    rapid: bool,
    profile: [u8; 3],
}

impl Burst {
    unsafe fn read(row: u32) -> Self {
        unsafe {
            Self {
                rapid: get::<u8>(row, 4) & 2 != 0,
                profile: get(row, 8),
            }
        }
    }

    unsafe fn write(self, row: u32) {
        unsafe {
            put(
                row,
                4,
                (get::<u8>(row, 4) & !2) | (u8::from(self.rapid) << 1),
            );
            put(row, 8, self.profile);
        }
    }
}

struct Rounds {
    actor: u32,
    equip: u32,
    table: u32,
    rows: [Option<(Burst, Burst)>; 9],
}

static ROUNDS: Shared<Option<Rounds>> = Shared::new(None);

unsafe fn bowgun(actor: u32, eq: u32, apply: bool) {
    unsafe {
        let old = ROUNDS.with(|s| s.take_if(|p| p.actor == actor));
        if !apply && old.is_none() {
            return;
        }
        if eq == 0 || get::<u8>(eq, 1236) != 6 {
            return;
        }
        // E1964 allocates this private 75 x 12-byte array with an
        // 8-byte header. DEE34's source array must remain untouched.
        let table = get::<u32>(eq, 1060);
        if table < 8 || table == get::<u32>(eq, 400) || get::<[u32; 2]>(table - 8, 0) != [12, 75] {
            return;
        }
        let old = old.filter(|p| p.equip == eq && p.table == table);
        let mut rows = [None; 9];
        let mut extra = None;
        let extreme = apply && registry::selected(6) == Some(19);
        for (i, (ammo, mut profile)) in RAPID.into_iter().enumerate() {
            let row = table + ammo * 12;
            let now = Burst::read(row);
            let base = old
                .as_ref()
                .and_then(|p| p.rows[i])
                .filter(|&(_, edited)| edited == now)
                .map_or(now, |(base, _)| base);
            let mut new = base;
            if apply && get::<u8>(row, 4) & 1 != 0 && get::<u8>(row, 5) != 0 {
                if enabled(OPTIONS + 151 + i as u32) {
                    new.rapid = false;
                } else if extreme
                    && let Some((count, scale)) =
                        super::flavor::light::super_rapid(ammo as u8, 0)
                {
                    // Route ordinary shots to GU's rapid-fire actions. The
                    // controller passes the full f32 (including 0.375) in S0.
                    // Keep a legal profile for GU's integer-only preview.
                    new = Burst {
                        rapid: true,
                        profile: [count, (scale * 100.) as u8, profile[2]],
                    };
                } else if !base.rapid && enabled(OPTIONS + 133 + i as u32) {
                    // E7164 grants at most one bonus shot. Do not grant
                    // the skill twice to an already rapid-firing round.
                    profile[0] += *extra.get_or_insert_with(|| {
                        u8::from([135, 281, 299].iter().any(|&s| hunter::has_skill(actor, s)))
                    });
                    new = Burst {
                        rapid: true,
                        profile,
                    };
                }
            }
            if now != new {
                new.write(row)
            }
            if new != base {
                rows[i] = Some((base, new))
            }
        }
        if rows.iter().any(Option::is_some) {
            ROUNDS.with(|s| {
                *s = Some(Rounds {
                    actor,
                    equip: eq,
                    table,
                    rows,
                })
            });
        }
    }
}

unsafe fn resize(actor: u32, size: u8) {
    unsafe {
        put(actor, CAPACITY, size);
        // A type change can discard excess shells, never supply new rounds.
        let loaded = get::<u8>(actor, AMMO);
        if loaded > size {
            // GU 2AD51C..2AD52C mirrors the clamped count into +11139.
            // Only crop an actual mirror. Leave independent state alone.
            if get::<u8>(actor, AMMO + 1) == loaded {
                put(actor, AMMO + 1, size);
            }
            put(actor, AMMO, size);
        }
    }
}

impl Patch {
    unsafe fn restore(self) {
        unsafe {
            if get::<u32>(self.actor, 5060) != self.equip
                || get::<u8>(self.equip, 1236) != self.weapon
            {
                return;
            }
            for i in 0..3 {
                let at = CURRENT + 2 * i as u32;
                if self.original[i] != self.applied[i]
                    && get::<i16>(self.equip, at) == self.applied[i]
                {
                    put(self.equip, at, self.original[i]);
                }
            }
            if let Some((old, new)) = self.capacity
                && get::<u8>(self.actor, CAPACITY) == new
            {
                resize(self.actor, old);
            }
        }
    }
}

pub(super) fn leave(actor: u32) {
    if actor == 0 {
        return;
    }
    if ROUNDS.with(|s| s.as_ref().is_some_and(|p| p.actor == actor)) {
        unsafe { bowgun(actor, get(actor, 5060), false) }
    }
    if let Some(p) = ACTIVE.with(|slot| slot.take_if(|p| p.actor == actor)) {
        unsafe { p.restore() }
    }
}

pub(super) unsafe fn update(actor: u32, weapon: Option<u8>) {
    if actor == 0 {
        return;
    }
    unsafe {
        let eq = get::<u32>(actor, 5060);
        bowgun(actor, eq, weapon == Some(6));
        let previous = ACTIVE.with(|slot| slot.take_if(|p| p.actor == actor));
        let Some(kind @ (9 | 10 | 12)) = weapon else {
            if let Some(old) = previous {
                old.restore()
            }
            return;
        };
        if eq == 0 || get::<u8>(eq, 1236) != kind {
            return;
        }
        // If E1FE4 rebuilt the cache, retain the new values as the baseline.
        // Derive edits in registers, avoiding transient changes to capacity.
        let now: [i16; 3] = get(eq, CURRENT);
        let mut original = now;
        let mut old_capacity = None;
        if let Some(p) = previous.filter(|p| p.equip == eq && p.weapon == kind) {
            for i in 0..3 {
                if now[i] == p.applied[i] {
                    original[i] = p.original[i];
                }
            }
            old_capacity = p.capacity;
            if let Some((_, patched)) = p.capacity
                && let Some(&stock) = GL_SIZES.get(original[0] as usize)
            {
                // A fresh E1FE4 slot 29 can equal the old patched value:
                // e.g. Spread 2 + Load Up == Hiden 3. Only disambiguate
                // this collision, leaving an ordinary cache hit untouched.
                if now[2] == p.applied[2] && now[2] != p.original[2]
                    && matches!(now[2].checked_sub(stock), Some(0 | 1))
                    && (now[2] > stock)
                        == (hunter::has_skill(actor, 137) || hunter::has_skill(actor, 308))
                {
                    original[2] = now[2];
                }
                // Disabling a sigil or Hiden must restore the *new* base.
                if original[2] != p.original[2]
                    && matches!(original[2].checked_sub(stock), Some(0 | 1))
                {
                    old_capacity = Some((original[2] as u8, patched));
                }
            }
        }
        let mut applied = original;
        let mut capacity = None;
        match kind {
            9 => {
                // 817C3FF4 changes only the family. GU DEE34 and E1FE4
                // use 5/2/3 and add one for skill 137 or 308. 11B1370
                // copies slot 29 to the actor, which also feeds the HUD.
                // Both 11B0544 and 11B086C forward slot 28 to 4758C0,
                // which rejects indices above 4. Extreme consumes the
                // unmodified index in the separate nine-level FZ tables.
                if (0..=4).contains(&original[1]) && mhgu_sdk::weapon::style::selected(9) != Some(15) {
                    applied[1] = gl_level(original[1] as u32, false) as i16;
                }
                let cap = get::<u8>(actor, CAPACITY);
                let base = old_capacity
                    .filter(|&(_, new)| new == cap)
                    .map_or(cap, |(old, _)| old);
                let mut size = base;
                // 8181CCBE / 825909C0. Select the effective family first.
                // Do not resize to stock before applying Hiden: that would
                // discard the extra shells every frame with sigil 75 active.
                let hiden = mhfz_sdk::flavor::hiden::active(9);
                let family = gl_family();
                if (family.is_some() || hiden)
                    && let Some(&from) = GL_SIZES.get(original[0] as usize)
                {
                    let to = family.unwrap_or(original[0] as usize);
                    // A partially refreshed slot 29 must not disable the family.
                    // Recover Load Up from the unmodified skill list in that case.
                    let extra = match original[2].checked_sub(from) {
                        Some(n @ 0..=1) => n,
                        _ => i16::from(hunter::has_skill(actor, 137) || hunter::has_skill(actor, 308)),
                    };
                    applied[0] = to as i16;
                    applied[2] = if hiden { [7, 3, 4][to] } else { GL_SIZES[to] } + extra;
                    size = applied[2] as u8;
                    capacity = Some((base, size));
                }
                if size != cap {
                    resize(actor, size)
                }
            }
            10 => {
                // 817C419A: scatter/focus/blast. GU 1630134 and
                // StartMenuMsg 348..350 swap the first two. No cut arc.
                if let Some(to) = choice(209, 3) {
                    applied[0] = [1, 0, 2][to];
                }
            }
            12 => {
                // DCA4C -> 120CFC, 11CA054..11CA200. Native notes use
                // white, purple, red, blue, green, yellow and sky blue.
                for (slot, value) in applied.iter_mut().enumerate() {
                    if let Some(to) = choice(188 + 7 * slot as u32, 7) {
                        *value = [1, 2, 4, 6, 3, 5, 7][to];
                    }
                }
            }
            _ => {}
        }
        for i in 0..3 {
            if now[i] != applied[i] {
                put(eq, CURRENT + 2 * i as u32, applied[i]);
            }
        }
        if applied != original || capacity.is_some() {
            ACTIVE.with(|slot| {
                *slot = Some(Patch {
                    actor,
                    equip: eq,
                    weapon: kind,
                    original,
                    applied,
                    capacity,
                })
            });
        }
    }
}
