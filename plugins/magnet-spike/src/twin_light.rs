//! Dual-wolf M05, Stygian S03 and Zinogre WK565 light groups and continuous blade deployment via the EEF1 part pass.
use crate::{magnet, motion};
use core::sync::atomic::{AtomicU32, Ordering};
use mhgu_sdk::{
    equipment_effect::{
        EffectTemplate, EquipmentEffectRegistry, EquipmentTarget, InstanceHandle, ParamView,
        PartUpdateContext, part_fx,
    },
    weapon::style::hunter,
    weapon::{EquipmentId, registry::WeaponRegistry, style::action},
};

const ITEM: u16 = 4194;
const STYGIAN: u16 = 4203;
const STYGIAN_TARGET: EquipmentTarget =
    EquipmentTarget::extended_weapon(EquipmentId::new(STYGIAN).unwrap());
const ZIN: u16 = 4176;
const ZIN_MODEL: &core::ffi::CStr = cr"weapon\frontier\magnet_spike\wk565";
const ZIN_TARGET: EquipmentTarget =
    EquipmentTarget::extended_weapon(EquipmentId::new(ZIN).unwrap());
const MODEL: &core::ffi::CStr = cr"weapon\frontier\magnet_spike\m05";
const NAME: &core::ffi::CStr = c"twins:magnet_light";
const TARGET: EquipmentTarget = EquipmentTarget::extended_weapon(EquipmentId::new(ITEM).unwrap());
static LAST_STATE: AtomicU32 = AtomicU32::new(u32::MAX);

fn path(target: EquipmentTarget) -> Option<&'static core::ffi::CStr> {
    if target.key() == TARGET.key() {
        Some(MODEL)
    } else if target.key() == STYGIAN_TARGET.key() {
        Some(cr"weapon\frontier\magnet_spike\s03")
    } else if target.key() == ZIN_TARGET.key() {
        Some(ZIN_MODEL)
    } else {
        None
    }
}

unsafe extern "C" fn create(target: EquipmentTarget, _: *const ParamView) -> InstanceHandle {
    path(target).map_or(0, |_| usize::from(target.id))
}

// Borrow only the already-bound main weapon. Never write to a stale model during
// a hand-off, another character part, or the new part's unrelated group mask.
unsafe fn owner(actor: u32, part: u32, target: EquipmentTarget) -> Option<u32> {
    if actor == 0 || part == 0 || unsafe { word(actor, 9120) } != part {
        return None;
    }
    // Standard PR models share these paths but not the custom draw groups.
    if unsafe { word(part, 1168) } != 17 {
        return None;
    }
    unsafe { hunter::uses_primary_model(actor, path(target)?) }.then_some(actor)
}

unsafe fn display(part: u32, drawn: bool, overlay: bool) {
    // The trailing light remains visible during retraction, even if sheathed.
    for (group, enabled) in [(0, true), (1, drawn), (2, overlay)] {
        if unsafe { part_fx::get_draw_group(part, group) } != enabled {
            unsafe { part_fx::set_draw_group(part, group, enabled) };
        }
    }
}

const SLOT: u8 = 69;
const LAYER: u32 = 2;
const OFFSET: u32 = LAYER * 320;
static BANKS: action::MotionBanks<1> =
    action::MotionBanks::new([cr"weapon\frontier\magnet_spike\mot\1"]);

// This visual is local-only. Never retain a borrowed GU object or use any stored
// address as a native pointer. The identities only match the current callback.
#[derive(Clone, Copy)]
struct Blade {
    item: u16,
    actor: u32,
    part: u32,
    model: u32,
    clip: Option<u16>,
    phase: f32,
    flow: Option<Flow>,
    retry_in: f32,
    warned: bool,
    announced: bool,
}
static BLADE: mhgu_sdk::sync::Shared<Option<Blade>> = mhgu_sdk::sync::Shared::new(None);

unsafe fn slot(part: u32) -> u16 {
    unsafe { ((part + OFFSET + 1204) as *const u16).read_unaligned() }
}

unsafe fn word(part: u32, offset: u32) -> u32 {
    unsafe { ((part + offset) as *const u32).read_unaligned() }
}

const SPARK: u32 = 19;
const ZONES: [f32; 3] = [124., 338., 610.];
const PHASES: usize = 12;
const BRANCHES: usize = PHASES * ZONES.len();
const VEIN: u32 = SPARK + BRANCHES as u32;

// GU B0CC8C clones an instance per part. B0EA4C samples +84 and
// B0FEF0 advances it by delta_frames * speed (+32), wrapping at 64.
// Only borrow the exact two-key, negative-U, looping M05 track.
unsafe fn stream(part: u32) -> Option<u32> {
    unsafe {
        let count = word(part, 252);
        if word(part, 1168) != 17 || !matches!(count, SPARK | VEIN) {
            return None;
        }
        let table = word(part, 248);
        if table == 0 {
            return None;
        }
        let mat = word(table, 4);
        if mat == 0 || mat == word(table, 0) || word(mat, 80) as u16 != 0 {
            return None;
        }
        for i in 2..count {
            if mat == word(table, i * 4) {
                return None;
            }
        }
        let ctrl = word(mat, 116);
        if ctrl == 0 {
            return None;
        }
        let list = word(ctrl, 16);
        if list == 0 || word(list, 0) != 1 {
            return None;
        }
        let track = word(list, 4);
        if track == 0 || word(track, 0) != 64 || word(track, 4) != 0x40007 {
            return None;
        }
        let keys = word(track, 16);
        if keys == 0
            || word(keys, 0) != 0x6c801214
            || word(keys, 4) != 0x216
            || word(keys, 8) != 0x85008d01
            || word(keys, 12) != 0
            || word(keys, 16) != 0
            || word(keys, 20) != 0
            || word(keys, 24) != 1.0f32.to_bits()
            || word(keys, 28) != 1.0f32.to_bits()
            || word(keys, 32) != 0
            || word(keys, 36) != 64
            || word(keys, 40) != (-1.0f32).to_bits()
            || word(keys, 44) != 0
            || word(keys, 48) != 1.0f32.to_bits()
            || word(keys, 52) != 1.0f32.to_bits()
            || word(keys, 56) != 0
        {
            return None;
        }
        Some(mat)
    }
}

// Observe committed actions, not input, contacts or individual motion clips.
// FMSA v7 MSCT lists paid actions. Shots, magnetic impacts and bind finishers
// are also magnetic moves, even though they don't spend a new cell.
#[derive(Clone, Copy)]
struct MagneticMove {
    id: u8,
    frame: f32,
}

impl MagneticMove {
    unsafe fn current(actor: u32) -> Option<Self> {
        let (group, slot) = unsafe { action::current(actor) };
        let id = action::custom_id(group, slot)?;
        if !matches!(
            id,
            11 | 12 | 38 | 39 | 51 | 53 | 58 | 61 | 62 | 66..=68 | 71 | 72
                | 94 | 97 | 106..=108 | 116 | 117 | 135 | 136 | 138 | 146 | 158
                | 82 | 84 | 95 | 96 | 105 | 157 | 159..=162
        ) || unsafe { action::waiting_to_start(actor) }
        {
            return None;
        }
        Some(Self { id, frame: unsafe { action::MotionFrame::sample(actor) }.frame })
    }

    fn starts_after(self, previous: Option<Self>) -> bool {
        let Some(last) = previous else { return true };
        // Only these six single-clip dodges chain directly into themselves.
        // Their earliest repeat is at frame 36. Multi-clip moves also rewind
        // their playheads, but never count that as another action.
        self.id != last.id
            || (matches!(self.id, 106..=108 | 116 | 117 | 158)
                && last.frame >= 24. && self.frame < 16.)
    }
}

const FLASH_END: f32 = 0.38;

// GU 1.4 BA5AF0 stores elapsed milliseconds at the scene clock +32.
// Do not derive the phase from the previous material sample. GU may have
// advanced it already, not sampled it yet, or reset it on a part rebind.
#[derive(Clone, Copy)]
struct Flow {
    material: u32,
    frame: f32,
    branch: f32,
    stamp: u32,
    last_move: Option<MagneticMove>,
    flash_age: f32,
}

impl Flow {
    fn tick(&mut self, stamp: u32, delta: f32, opened: f32, drawn: bool) {
        let last = core::mem::replace(&mut self.stamp, stamp);
        if !delta.is_finite() || delta <= 0. {
            return;
        }
        let seconds = if last == 0 || stamp == 0 {
            delta / 60.
        } else {
            stamp.wrapping_sub(last) as f32 * 0.001
        };
        // Ignore duplicate passes and long gaps (pause, loading).
        if !(0. < seconds && seconds <= 0.25) {
            return;
        }
        self.flash_age = (self.flash_age + seconds).min(FLASH_END);
        // Two crests per 64-frame loop, even on the short, uncharged blade.
        const NORMAL: f32 = 64. / 2.2;
        const CHARGED: f32 = 32. / 1.05;
        self.frame += seconds * (NORMAL + (CHARGED - NORMAL) * opened);
        if self.frame >= 64. {
            self.frame -= 64.;
        }

        // The 09 branch atlas is authored for the original GU material rate,
        // including the return to 1x on sheathe. It has its own 32-frame loop.
        let rate = if drawn { 1. + 0.9 * opened } else { 1. };
        self.branch = libm::fmodf(self.branch + delta * rate, 32.);
    }

    fn observe(&mut self, current: Option<MagneticMove>, boosted: bool) {
        // Remember boosted starts too. Expiry in the middle of a move must
        // not generate a new flash. A real boost always owns its own ramp.
        if boosted {
            self.flash_age = FLASH_END;
        } else if current.is_some_and(|m| m.starts_after(self.last_move)) {
            self.flash_age = 0.;
        }
        self.last_move = current;
    }

    fn flash(self) -> f32 {
        if self.flash_age < 0.05 {
            smooth(self.flash_age / 0.05)
        } else {
            smooth((FLASH_END - self.flash_age) / 0.26)
        }
    }
}

unsafe fn stream_phase(
    ctx: &PartUpdateContext, opened: f32, drawn: bool, delta: f32, boosted: Option<bool>,
) -> Option<Flow> {
    unsafe {
        let part = ctx.part;
        let mat = stream(part)?;
        let frame = f32::from_bits(word(mat, 84));
        if !(0.0..=64.0).contains(&frame) || word(mat, 32) != 1.0f32.to_bits() {
            return None;
        }
        let clock = word(forge::mem::text_addr(), 0x2126764);
        let stamp = if clock == 0 { 0 } else { word(clock, 32) };
        BLADE.with(|b| {
            let state = b.as_mut().filter(|s| s.part == part && word(part, 240) == s.model)?;
            if !drawn && opened == 0. {
                state.flow = None;
                return None;
            }
            let mut flow = state.flow.filter(|f| f.material == mat).unwrap_or(Flow {
                material: mat,
                frame,
                branch: libm::fmodf(frame, 32.),
                stamp,
                last_move: None,
                flash_age: FLASH_END,
            });
            flow.tick(stamp, delta, opened, drawn);
            if !drawn {
                flow.last_move = None;
                flow.flash_age = FLASH_END;
            } else if let Some(active) = boosted {
                flow.observe(MagneticMove::current(ctx.actor), active);
            }
            state.flow = Some(flow);
            // GU B0EA4C reads this frame before its native post-advance.
            // Leave the material's playback multiplier and keys untouched.
            ((mat + 84) as *mut f32).write_unaligned(flow.frame);
            Some(flow)
        })
    }
}

// The existing BM001 UV ridges pass the same point at different times.
// BM002 is shared by both wings. Its 17 radial bands interpolate per vertex,
// so let each narrow head hand off to the next band and trail back gradually.
fn wisps(uv: f32, item: u16) -> [f32; 3] {
    // WK565 mirrors the right-hand UVs. M05 uses the mean of the two offsets.
    let lane = uv * 0.25 - 16. * match item { ZIN => 0.153, STYGIAN => 0., _ => 0.0765 };
    let drift = libm::sinf(uv * (core::f32::consts::TAU / 64.));
    // Two streaks on the long path and a softer one from the inner path.
    [lane + 5.12, lane + 10.08 + 0.48 * drift, lane + 13.6]
}

fn wisp(head: f32, band: f32, tail: f32) -> f32 {
    let d = head - band;
    // Nodes 0 and 16 coincide in the UV loop.
    let d = if d < -8. { d + 16. } else if d > 8. { d - 16. } else { d };
    if d < 0. {
        (1. + d / 1.12).max(0.)
    } else {
        let v = (1. - d / tail).max(0.);
        v * v
    }
}

fn crest(i: usize, uv: f32, heads: [f32; 3], deployment: f32, drawn: bool, flash: f32) -> f32 {
    let band = i as f32;
    let start = 52. * band;
    let x = uv / 32. + 0.46 - band * 0.125;
    let nearest = (x + 3.5) as i32 - 3;
    let pulse = smooth(1. - (x - nearest as f32).abs() / 0.32);
    let charged = start + 192. * (0.27 + 0.73 * pulse);
    if !drawn {
        return deployment.min(charged);
    }

    let light = (110. * wisp(heads[0], band, 3.9))
        .max(72. * wisp(heads[1], band, 3.))
        .max(90. * wisp(heads[2], band, 3.5));
    // Crossfade one band at a time as the magnetic edge reaches it.
    let mix = smooth((deployment - start) / 192.);
    let normal = start + light;
    let base = normal + (deployment.min(charged) - normal) * mix;
    // Only crossfade the trunk. Use the very same fully-open sample at this
    // UV, without speeding up the scroll or changing any blade keyframes.
    base + (charged - base) * flash
}

// The M05 branch materials have three linear alpha keys. Their phase is
// encoded by the ordered material slots. Never seek a partial, aliased set.
unsafe fn branch_instances(table: u32) -> Option<[u32; BRANCHES]> {
    unsafe {
        let mut result = [0; BRANCHES];
        for i in 0..BRANCHES {
            let mat = word(table, (SPARK + i as u32) * 4);
            if mat == 0
                || mat == word(table, 0)
                || mat == word(table, 4)
                || word(mat, 80) as u16 != 0
                || result[..i].contains(&mat)
            {
                return None;
            }
            let controller = word(mat, 116);
            if controller == 0 {
                return None;
            }
            let list = word(controller, 16);
            if list == 0 || word(list, 0) != 1 {
                return None;
            }
            let track = word(list, 4);
            if track == 0 || word(track, 0) != 1025 || word(track, 4) != 0x40006 {
                return None;
            }
            let keys = word(track, 16);
            if keys == 0
                || word(keys, 0) != 0x6c801214
                || word(keys, 4) != 0x310
                || word(keys, 8) != 0x85003001
                || word(keys, 12) != 0
                || word(keys, 16) != 0
                || word(keys, 20) != 1024
                || word(keys, 24) != 1.0f32.to_bits()
                || word(keys, 28) != 1025
                || word(keys, 32) != 1.0f32.to_bits()
            {
                return None;
            }
            result[i] = mat;
        }
        Some(result)
    }
}

fn smooth(t: f32) -> f32 {
    let x = t.clamp(0., 1.);
    x * x * (3. - 2. * x)
}

// The texture slots follow one crest every 32 UV frames. Their four-frame
// attack and eighteen-frame decay cross the loop boundary without a reset.
fn branches(uv: Option<f32>) -> [f32; PHASES] {
    let mut pulse = [0.; PHASES];
    if let Some(uv) = uv {
        let cycle = if uv >= 32. { uv - 32. } else { uv };
        for (k, value) in pulse.iter_mut().enumerate() {
            let mut diff = cycle - k as f32 * 32. / PHASES as f32;
            if diff < 0. {
                diff += 32.;
            }
            *value = if diff < 18. {
                1. - smooth(diff / 18.)
            } else if diff > 28. {
                smooth((diff - 28.) / 4.)
            } else {
                0.
            };
        }
    }
    pulse
}

unsafe fn wave(ctx: &PartUpdateContext, t: f32, drawn: bool, boosted: Option<bool>) -> bool {
    let part = ctx.part;
    const SEGMENTS: usize = 17;
    unsafe {
        let count = word(part, 252);
        if word(part, 1168) != 17 || !matches!(count, SPARK | VEIN) {
            return false;
        }
        let table = word(part, 248);
        if table == 0 {
            return false;
        }
        // Main UV animation also works without a valid optional glow overlay.
        // A stationary part can report zero delta while its hunter is live.
        // As for M06, only the light follows the hunter in this case.
        let elapsed = if ctx.delta_frames > 0. {
            ctx.delta_frames
        } else {
            mhgu_sdk::weapon::style::movement::scene_frames(ctx.actor)
        };
        let phase = stream_phase(ctx, smooth(t), drawn, elapsed, boosted);
        let base = word(table, 0);
        let flow = word(table, 4);
        // Validate the whole set before writing. In particular the previous
        // 17-joint M05 has only three materials and uses an on/off glow.
        let mut instances = [0u32; SEGMENTS];
        for (i, instance) in instances.iter_mut().enumerate() {
            let mat = word(table, 4 * (i as u32 + 2));
            if mat == 0 || mat == base || mat == flow || word(mat, 80) as u16 != 0 {
                return false;
            }
            let controller = word(mat, 116);
            if controller == 0 {
                return false;
            }
            let list = word(controller, 16);
            if list == 0 || word(list, 0) != 1 {
                return false;
            }
            let track = word(list, 4);
            if track == 0 || word(track, 0) != 1025 || word(track, 4) != 0x40006 {
                return false;
            }
            let keys = word(track, 16);
            let count = if i == 0 || i == 16 { 0xf10 } else { 0x1010 };
            let next = if i == 0 { 16 } else { 52 * i as u32 };
            if keys == 0
                || word(keys, 0) != 0x6c801214
                || word(keys, 4) != count
                || word(keys, 8) != 0x85003001
                || word(keys, 12) != 0
                || word(keys, 20) != next
            {
                return false;
            }
            *instance = mat;
        }
        let veins = if count == VEIN {
            let Some(valid) = branch_instances(table) else {
                return false;
            };
            Some(valid)
        } else {
            None
        };
        let frame = (0.4 * t + 0.6 * t * t * (3. - 2. * t)) * 1024.;
        let heads = phase.map(|p| (p.frame, wisps(p.frame, ctx.target.id)));
        let flash = phase.map_or(0., Flow::flash);
        for (i, mat) in instances.into_iter().enumerate() {
            let frame = heads.map_or(frame, |(uv, h)| crest(i, uv, h, frame, drawn, flash));
            ((mat + 84) as *mut f32).write_unaligned(frame);
        }
        if let Some(veins) = veins {
            // A magnetic move can start partway through blade retraction.
            let pulse = branches(phase.filter(|p| p.flash_age >= FLASH_END).map(|p| p.branch));
            for (start, zone) in ZONES.into_iter().zip(veins.chunks_exact(PHASES)) {
                let gate = smooth((frame - start) / 192.);
                for (&mat, &alpha) in zone.iter().zip(&pulse) {
                    ((mat + 84) as *mut f32).write_unaligned(1024. * alpha * gate);
                }
            }
        }
        true
    }
}

unsafe fn owns(part: u32, clip: u16) -> bool {
    unsafe {
        word(part, 1188) > LAYER
            && slot(part) == clip
            && clip as u8 == SLOT
            && BANKS.group(part, clip) == Some(0)
    }
}

// The SDK invokes detach before part exit, and also on rebind after the part
// may have been recycled. Check the actual bank and clip, never stop a new one.
unsafe extern "C" fn detach(handle: InstanceHandle, actor: u32, part: u32) {
    let old = BLADE.with(|b| {
        b.take_if(|x| {
            x.actor == actor && x.part == part && (handle == 0 || usize::from(x.item) == handle)
        })
    });
    if let Some(state) = old {
        unsafe {
            if part == 0 || word(part, 48) != actor || word(part, 240) != state.model {
                return;
            }
            if state.clip.is_some_and(|clip| owns(part, clip)) {
                part_fx::stop_motion_layer(part, LAYER);
            }
        }
    }
}

// Layer zero belongs to the authored Magnet Spike tracks. The SDK manages
// layer one for off-hand overlays, so allocate layer two for the six children.
unsafe fn claim(part: u32) -> Option<u16> {
    unsafe {
        if word(part, 1168) < 17 || word(part, 1172) == 0 || word(part, 1176) == 0 {
            return None;
        }
        if word(part, 1188) > LAYER && slot(part) != u16::MAX {
            return None;
        }
        let clip = BANKS.encode_model(part, 0, SLOT)?;
        part_fx::ensure_motion_layers(part, LAYER + 1);
        if word(part, 1188) <= LAYER || slot(part) != u16::MAX {
            return None;
        }
        part_fx::play_motion_layer(
            part,
            LAYER,
            u32::from(clip >> 8),
            SLOT.into(),
            0.,
            0.,
            false,
        );
        owns(part, clip).then_some(clip)
    }
}

unsafe fn blade(ctx: &PartUpdateContext, extend: bool, elapsed: f32) -> f32 {
    let part = ctx.part;
    let actor = ctx.actor;
    let model = unsafe { word(part, 240) };
    let dt = if elapsed.is_finite() {
        elapsed.max(0.)
    } else {
        0.
    };
    let mut state = BLADE
        .with(|b| {
            b.filter(|x| {
                x.item == ctx.target.id && x.part == part && x.actor == actor && x.model == model
            })
        })
        .unwrap_or(Blade {
            item: ctx.target.id,
            actor,
            part,
            model,
            clip: None,
            phase: 0.,
            flow: None,
            retry_in: 0.,
            warned: false,
            announced: false,
        });

    // A native reset can clear layer 2 without detaching the same mesh. Rebind
    // immediately in that case, keeping our position. If data isn't ready,
    // back off resource lookup; never touch another effect occupying the layer.
    if !state.clip.is_some_and(|clip| unsafe { owns(part, clip) }) {
        state.retry_in -= dt;
        if state.retry_in <= 0. {
            state.clip = unsafe { claim(part) };
            if state.clip.is_some() {
                state.retry_in = 0.;
                if !state.announced {
                    forge::log::prelude::info!("Wolf-MS: blade layer 2 bound to mot1/69");
                    state.announced = true;
                }
            } else {
                state.retry_in = 6.;
                if !state.warned {
                    forge::log::prelude::warn!("Wolf-MS: blade layer unavailable, using base mesh");
                    state.warned = true;
                }
            }
        }
    }

    // Share GU's fractional scene delta with the existing deployment clock.
    // Reverse phase directly, so switching modes midway never jumps.
    let t = (state.phase + if extend { dt / 10.8 } else { -dt / 9.6 }).clamp(0., 1.);
    state.phase = t;
    BLADE.with(|b| *b = Some(state));
    if let Some(clip) = state.clip {
        unsafe {
            if word(part, 1168) < 17 || !owns(part, clip) {
                return t;
            }
            // Same manual frame clock as SDK weapon/model/part_motion.rs.
            // GU 951A80 copies this sample and honours bit 4 before advancing.
            let frame = 30. * t * t * (3. - 2. * t);
            ((part + OFFSET + 1276) as *mut f32).write_unaligned(frame);
            let flags = (part + OFFSET + 1212) as *mut u32;
            flags.write_unaligned(flags.read_unaligned() | 0x10);
        }
    }
    t
}

unsafe extern "C" fn attach(
    handle: InstanceHandle,
    actor: u32,
    part: u32,
    target: EquipmentTarget,
    slot: u8,
) {
    if slot == 0
        && handle == usize::from(target.id)
        && unsafe { owner(actor, part, target) }.is_some()
    {
        unsafe {
            detach(0, actor, part);
            display(part, false, false);
        }
    }
}

unsafe extern "C" fn update(handle: InstanceHandle, raw: *const PartUpdateContext) {
    let Some(ctx) = (unsafe { raw.as_ref() }) else {
        return;
    };
    if ctx.part_slot != 0 || handle != usize::from(ctx.target.id) {
        return;
    }
    let actor = ctx.actor;
    let Some(hunter) = (unsafe { owner(actor, ctx.part, ctx.target) }) else {
        return;
    };
    // Title, shop, guild card, town and peers always get the unlit short blade.
    if !ctx.is_quest
        || ctx.role == 3
        || unsafe { hunter::local() } != Some(actor)
        || !WeaponRegistry::current()
            .and_then(|r| r.equipped_instance())
            .is_some_and(|w| w.equipment.get() == ctx.target.id)
    {
        unsafe {
            detach(handle, actor, ctx.part);
            display(ctx.part, false, false);
        }
        return;
    }
    let drawn = ctx.drawn && unsafe { action::weapon_drawn(actor) };
    let state = if drawn {
        let Some(bits) = magnet::visual_boosts(actor) else {
            unsafe {
                let t = blade(ctx, false, 0.);
                wave(ctx, t, drawn, None);
            };
            return;
        };
        // Follow the same transient motion rules as the gauge, including
        // the three authored bind actions which can override the saved form.
        let form = motion::local_pose(hunter)
            .unwrap_or_default()
            .mode;
        let mode = unsafe { motion::active_mode(actor, form) };
        let boosted = bits & (1 << mode as u8) != 0;
        if boosted { 2 } else { 1 }
    } else {
        0
    };
    unsafe {
        let t = blade(ctx, state == 2, ctx.delta_frames);
        let animated = wave(ctx, t, drawn, Some(state == 2));
        static LAST_WAVE: AtomicU32 = AtomicU32::new(u32::MAX);
        if LAST_WAVE.swap(animated as u32, Ordering::Relaxed) != animated as u32 {
            if animated {
                forge::log::prelude::info!("Wolf-MS: 17 wave tracks synchronized");
            } else {
                forge::log::prelude::info!("Wolf-MS: using legacy glow");
            }
        }
        display(
            ctx.part,
            state > 0,
            if animated { drawn || t > 0. } else { state == 2 },
        );
    }
    let key = (u32::from(ctx.target.id) << 8) | state;
    if LAST_STATE.swap(key, Ordering::Relaxed) != key {
        let kind = ["sheathed", "drawn", "boosted"][state as usize];
        forge::log::prelude::info!("Wolf-MS-{}: {kind}", ctx.target.id);
    }
}

static LIGHT: EffectTemplate = {
    let mut entry = EffectTemplate::new(NAME, &[], create);
    entry.on_attach = Some(attach);
    entry.on_part_update = Some(update);
    entry.on_detach = Some(detach);
    entry
};

pub(super) fn register() {
    let Some(registry) = EquipmentEffectRegistry::current() else {
        forge::log::prelude::warn!("Wolf-MS: EEF1 unavailable");
        return;
    };
    if let Err(error) = registry.register_template(&LIGHT) {
        forge::log::prelude::warn!("Wolf-MS: EEF1 registration failed {error:?}");
        return;
    }
    for target in [TARGET, ZIN_TARGET, STYGIAN_TARGET] {
        match registry.attach_json(target, NAME, b"{}", false) {
            Ok(_) => forge::log::prelude::info!("Wolf-MS-{}: blade and wave registered", target.id),
            // The base equipment table has no expansion weapons.
            Err(mhgu_sdk::equipment_effect::RegisterError::NotFound) => continue,
            Err(error) => {
                forge::log::prelude::warn!("Wolf-MS-{}: attachment failed {error:?}", target.id)
            }
        }
    }
}
