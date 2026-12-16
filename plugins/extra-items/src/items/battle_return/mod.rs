//! F1537. Use GU's Farcaster motion and smoke, but submit an ordinary area
//! transition instead of the forced-camp bit. No delayed warp survives a quest.
use super::hooks::{base, read, write};
use mhgu_sdk::weapon::style::{hunter, remote::Roster};

pub(super) const ID: u16 = 21537;

pub(super) fn available() -> bool {
    let Some(row) = super::hooks::registered_row(ID) else {
        return false;
    };
    read::<u8>(row, 14) == 3 && read::<u32>(row, 32) == 500 && read::<u32>(row, 28) == 50
}

fn monster_area(area: u8) -> bool {
    let mgr = read::<u32>(base(), 0x1851fe0);
    if mgr == 0 {
        return false;
    }
    // Same GU roster and status checks as mhgu_sdk::combat::collision::hurt.
    let excluded: extern "C" fn(u32) -> u32 = unsafe { core::mem::transmute(base() + 0x7e11c) };
    (0..10).any(|i| {
        let m = read::<u32>(mgr, 28 + i * 4);
        if m == 0
            || read::<u8>(m, 4180) != area
            || read::<u8>(m, 46585) == 0
            || read::<u8>(m, 30290) != 1
            || excluded(m) != 0
        {
            return false;
        }
        let st = read::<u32>(m, 5160);
        st != 0 && read::<u8>(st, 416) != 0 && read::<i32>(st, 880) > 0
    })
}

// 5004FC searches an arrival link by previous area and flag, then falls
// back to the destination's default spawn for nonadjacent areas.
fn arrival(stage: u32, area: u8, previous: u8) -> Option<u8> {
    if area >= mhgu_sdk::stage::MAX_STAGE_AREAS {
        return None;
    }
    let data = read::<u32>(stage, 904 + 4 * u32::from(area));
    if data == 0 {
        return None;
    }
    let valid = |p, off: u32| (0..3u32).all(|i| read::<f32>(p, off + 4 * i).is_finite());
    if !valid(data, 128) {
        return None;
    }
    let count = read::<u32>(data, 204);
    let list = read::<u32>(data, 216);
    if count > 256 || (count != 0 && list == 0) {
        return None;
    }
    for i in 0..count {
        let link = read::<u32>(list, 4 * i);
        if link != 0 && (area == previous || read::<u8>(link, 33) == previous) {
            return valid(link, 16).then(|| read::<u8>(link, 32));
        }
    }
    Some(0xff)
}

struct Destination {
    scene: u32,
    stage: u32,
    area: u8,
    link: u8,
}

fn destination(actor: u32, choose: bool) -> Option<Destination> {
    let scene = read::<u32>(base(), 0x188ca48);
    let stage = read::<u32>(base(), 0x18977a0);
    let quest = read::<u32>(base(), 0x188ad90);
    if scene == 0
        || stage == 0
        || quest == 0
        || !available()
        || read::<u32>(scene, 48) >= 4
        || read::<u8>(quest, 85) > 12
    {
        return None;
    }
    let roster = unsafe { Roster::current() }?;
    if roster.local() != actor || !unsafe { hunter::is_alive(actor) } {
        return None;
    }
    let current = unsafe { hunter::area(actor) };
    if current >= 13 || current != read::<u8>(scene, 73) {
        return None;
    }
    // At quest start GU copies the spawn area from scene+74 to +73
    // (6C03A8, 6BDB0C/40, 6BE05C). Only transition cleanup at 6A067C
    // writes 0xff. Accept that initial alias solely on an idle stage.
    let pending = read::<u8>(scene, 74);
    let flags = read::<u32>(stage, 420);
    if flags & 0x0e != 0 || (pending != 0xff && !(pending == current && flags == 1)) {
        return None;
    }
    let mut candidates = [(0u8, 0u8); 3];
    let mut n = 0;
    let mut best = 0;
    for i in 0..4 {
        let Some(peer) = roster.peer(i) else { continue };
        if !unsafe { hunter::is_quest(peer) && hunter::is_alive(peer) }
            || read::<u16>(peer, 9478) == 256
        {
            continue;
        }
        let area = unsafe { hunter::area(peer) };
        let Some(link) = arrival(stage, area, current) else {
            continue;
        };
        if !choose {
            return Some(Destination {
                scene,
                stage,
                area,
                link,
            });
        }
        // FZ 817D596E: fighting peer, other area, then any peer.
        let rank = if monster_area(area) {
            2
        } else {
            u8::from(area != current)
        };
        if rank > best {
            best = rank;
            n = 0;
        }
        if rank == best && n < candidates.len() {
            candidates[n] = (area, link);
            n += 1;
        }
    }
    if n == 0 {
        return None;
    }
    let random: extern "C" fn() -> u32 = unsafe { core::mem::transmute(base() + 0x27c8f8) };
    let (area, link) = candidates[if n == 1 { 0 } else { random() as usize % n }];
    Some(Destination {
        scene,
        stage,
        area,
        link,
    })
}

#[unsafe(no_mangle)]
extern "C" fn ball_allowed(actor: u32) -> u32 {
    destination(actor, false).is_some() as u32
}

#[unsafe(no_mangle)]
extern "C" fn ball_finish(actor: u32) -> u32 {
    let local: extern "C" fn(u32) -> u32 = unsafe { core::mem::transmute(base() + 0x27bcd0) };
    if read::<u16>(actor, 9504) != ID {
        return local(actor);
    }
    if local(actor) != 1 {
        return 0;
    }
    let Some(d) = destination(actor, true) else {
        return 0;
    };
    let blocked: extern "C" fn(u32, u32, u32) -> u32 =
        unsafe { core::mem::transmute(base() + 0x3a5ed0) };
    let quantity: extern "C" fn(u32, u32) -> i32 =
        unsafe { core::mem::transmute(base() + 0x28813c) };
    if blocked(read(base(), 0x188ad90), 5, 1) != 0 {
        return 0;
    }
    let before = quantity(actor, ID.into());
    if before <= 0 {
        return 0;
    }
    let remove: extern "C" fn(u32, u32, i32, u32, u32) -> u32 =
        unsafe { core::mem::transmute(read::<u32>(read(actor, 0), 864)) };
    remove(actor, ID.into(), -1, 0, 0);
    if quantity(actor, ID.into()) != before - 1 {
        return 0;
    }
    // 2D4018 supplies 8.0 in s0 to 2A6760(actor,1), which copies s0 to +11072.
    write(actor, 11072, 8.0f32);
    write(actor, 5292, 8.0f32);
    if read::<u8>(d.scene, 73) == d.area {
        // There is no area-to-itself edge. Resolve the first authored
        // entrance (or the default spawn), then use GU's local placement
        // and normal network position update without reloading the map.
        let data = read::<u32>(d.stage, 904 + 4 * u32::from(d.area));
        let list = read::<u32>(data, 216);
        let from = (0..read::<u32>(data, 204))
            .find_map(|i| {
                let link = read::<u32>(list, i * 4);
                (link != 0).then(|| read::<u8>(link, 33))
            })
            .unwrap_or(255);
        let resolve: extern "C" fn(u32, u32, u32, u32, *mut f32, *mut u32, u32) -> u32 =
            unsafe { core::mem::transmute(base() + 0x5004fc) };
        let place: extern "C" fn(u32, *const f32, u32, u32) -> u32 =
            unsafe { core::mem::transmute(base() + 0x2778cc) };
        let mut point = [0.0f32; 4];
        let mut yaw = 0;
        resolve(
            d.stage,
            d.area.into(),
            from.into(),
            0,
            point.as_mut_ptr(),
            &mut yaw,
            d.link.into(),
        );
        place(read(base(), 0x1885b58), point.as_ptr(), yaw, d.area.into());
        return 0;
    }
    write(d.scene, 74, d.area);
    write(d.scene, 81, d.link);
    write(d.stage, 420, read::<u32>(d.stage, 420) | 2);
    // Skip GU's OR 6 (bit 4 forces camp) and return to normal action cleanup.
    0
}
