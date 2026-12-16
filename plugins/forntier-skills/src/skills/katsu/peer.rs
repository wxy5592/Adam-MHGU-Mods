//! One-hop relay. Only the recipient of a confirmed direct hit publishes.
//! The relay is a separate hunter snapshot, independent of viewer FX settings.
use super::*;
use mhgu_sdk::weapon::style::movement;

const RELAY: u16 = 0x4b53;
static OUT: Shared<Option<(u32, u16)>> = Shared::new(None);
static SEQ: Shared<u8> = Shared::new(0);
static LAST: Shared<[Option<(Owner, u32, u16)>; 4]> = Shared::new([None; 4]);

pub(super) unsafe fn tick(roster: Option<&Roster>, levels: [u8; 2]) {
    unsafe {
        party::RED.tick(roster, levels[0] != 0);
        party::BLUE.tick(roster, levels[1] != 0);
        party::BOOST.tick(roster, levels.contains(&2));
        LAST.with(|last| {
            for (i, item) in last.iter_mut().enumerate() {
                if item.is_some_and(|(_, a, _)| roster.and_then(|r| r.peer(i)) != Some(a)) {
                    *item = None
                }
            }
        });
    }
}
pub(super) unsafe fn send(a: u32, p: u32) {
    unsafe {
        if hunter::local() != Some(a) {
            return;
        }
        let levels = if live(a) { own() } else { [0; 2] };
        party::RED.send(a, p, levels[0] != 0);
        party::BLUE.send(a, p, levels[1] != 0);
        party::BOOST.send(a, p, levels.contains(&2));
        let tag = (p + 10) as *mut u16;
        let head = (p + 12) as *mut u16;
        if let Some((_, data)) = OUT.with(|x| *x).filter(|(who, _)| *who == a) {
            tag.write(RELAY);
            head.write(data);
        } else if tag.read() == RELAY {
            tag.write(0);
            head.write(0)
        }
    }
}
unsafe fn levels(a: u32, source: u32) -> [u8; 2] {
    unsafe {
        if source == 0 || !hunter::is_alive(source) || hunter::area(a) != hunter::area(source) {
            return [0; 2];
        }
        let l = 1 + party::BOOST.enabled(source) as u8;
        [
            l * party::RED.enabled(source) as u8,
            l * party::BLUE.enabled(source) as u8,
        ]
    }
}
fn dist2(a: [f32; 3], b: [f32; 3]) -> f32 {
    let [x, y, z] = [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    x * x + y * y + z * z
}
pub(super) unsafe fn receive(slot: usize, p: u32) {
    unsafe {
        if slot >= 4 {
            return;
        }
        party::RED.receive(slot, p);
        party::BLUE.receive(slot, p);
        party::BOOST.receive(slot, p);
        if read::<u16>(p, 10) != RELAY {
            return;
        }
        let Some(r) = Roster::current() else { return };
        let Some(center) = r.peer(slot) else { return };
        let a = r.local();
        let Some(id) = owner(a) else { return };
        let head = read::<u16>(p, 12);
        let Some(origin) = r.peer((head & 3) as usize) else {
            return;
        };
        if center == origin
            || head >> 8 != id.3 as u16
            || hunter::area(center) != id.3
            || !party::is_hunter(center)
            || !hunter::is_alive(center)
        {
            return;
        }
        let key = Some((id, center, head));
        if LAST.with(|last| core::mem::replace(&mut last[slot], key) == key) {
            return;
        }
        let mut send = levels(a, origin);
        for i in 0..2 {
            if send[i] != 2 || head & (4 << i) == 0 {
                send[i] = 0
            }
        }
        if send != [0; 2]
            && dist2(movement::position(a), movement::position(center)) < 3000. * 3000.
        {
            give(a, send, false);
        }
    }
}
unsafe fn apply(a: u32, source: u32, l: [u8; 2]) {
    unsafe {
        let mask = give(a, l, true);
        if mask == 0 {
            return;
        }
        let Some(slot) = Roster::current().and_then(|r| r.peer_index(source)) else {
            return;
        };
        let seq = SEQ.with(|s| {
            *s = (*s + 1) & 15;
            *s
        });
        let data = ((hunter::area(a) as u16) << 8)
            | ((seq as u16) << 4)
            | ((mask as u16) << 2)
            | slot as u16;
        OUT.with(|out| *out = Some((a, data)));
        party::publish(a);
        OUT.with(|out| *out = None);
    }
}
pub(super) unsafe fn source(c: u32) -> Option<u32> {
    unsafe {
        if c == 0 || read::<u8>(c, 109) != 1 {
            return None;
        }
        match read::<u8>(c, 16) {
            0 => Some(read(c, 12)),
            2 if read::<u8>(c, 110) == 0 => Some(read(c, 112)),
            _ => None,
        }
        .filter(|&s| s != 0)
    }
}
pub(super) unsafe fn hit(a: u32, c: u32, kind: u8) {
    unsafe {
        if !live(a) {
            return;
        }
        RUN.with(|s| {
            if let Some((_, r)) = s {
                r.guard = None
            }
        });
        if matches!(kind, 43 | 47 | 66) {
            return;
        }
        let Some(src) = source(c) else { return };
        let Some(_) = Roster::current().and_then(|r| r.peer_index(src)) else {
            return;
        };
        let l = levels(a, src);
        if l == [0; 2] {
            return;
        }
        apply(a, src, l);
        if l.contains(&2) {
            RUN.with(|s| {
                if let Some((_, r)) = s {
                    r.guard = Some((src, kind))
                }
            });
        }
    }
}
pub(super) unsafe fn protect(a: u32, kind: u8) -> bool {
    unsafe {
        if !live(a) {
            return false;
        }
        let Some((src, k)) = RUN.with(|s| s.as_mut().and_then(|(_, r)| r.guard.take())) else {
            return false;
        };
        k == kind
            && read::<u16>(a, 12826) == 0xffff
            && read::<u8>(a, 12886) == 1
            && party::BOOST.enabled(src)
            && hunter::area(src) == hunter::area(a)
            && !hunter::is_restrained(a)
    }
}
// GU sound contacts need not enter 178B00. Use the expanded world sphere
// (including an optional sigil's radius), never the barrel's damage shape.
pub(super) unsafe fn sonic(a: u32, m: u32, r: &Roster) {
    unsafe {
        if m == 0 {
            return;
        }
        let used = read::<u32>(m, 10288).min(64);
        if used == 0 {
            return;
        }
        let mut c = read::<u32>(m, 8224);
        for _ in 0..64 {
            if c == 0 {
                break;
            }
            let h = c;
            c = read(h, 44);
            if read::<u8>(h, 16) != 2
                || read::<u8>(h, 58) != 47
                || read::<u8>(h, 110) != 0
                || read::<u8>(h, 5) == 0
                || read::<u8>(h, 7) != hunter::area(a)
                || read::<f32>(h, 92) > 0.
            {
                continue;
            }
            let src = read::<u32>(h, 112);
            let Some(i) = r.peer_index(src) else { continue };
            let l = levels(a, src);
            if l == [0; 2] {
                continue;
            }
            let shell = read::<u32>(h, 12);
            if shell == 0 || h.wrapping_sub(shell) != 5032 {
                continue;
            }
            let vt = read::<u32>(shell, 0).wrapping_sub(forge::mem::text_addr());
            match (vt, read::<u32>(h, 136)) {
                (0x1761d04, 6) if l.contains(&2) => {}
                (0x1762130, 0 | 1) => {}
                _ => continue,
            }
            let index = read::<u32>(h, 28);
            if index >= used {
                continue;
            }
            let sphere = m + 8240 + 32 * index;
            let radius = read::<f32>(sphere, 4);
            if read::<u8>(sphere, 0) != 1
                || !(radius > 0.
                    && radius.is_finite()
                    && dist2(read(sphere, 8), movement::position(a)) <= radius * radius)
            {
                continue;
            }
            let key = Some((h, read::<u16>(h, 52)));
            if RUN.with(|s| {
                s.as_mut()
                    .is_some_and(|(_, r)| core::mem::replace(&mut r.sonic[i], key) != key)
            }) {
                apply(a, src, l);
            }
        }
    }
}
