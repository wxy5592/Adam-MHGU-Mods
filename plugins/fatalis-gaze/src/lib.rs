//! GU 1.4. The amber iris and slit share one movable joint on the custom wk403.
#![no_std]

use mhgu_sdk::weapon::style::{hunter, movement, particle};

const FINISH_PART: u32 = 0x3066fc;
const WEAPON_VTABLE: u32 = 0x1752088;
const MODEL: &core::ffi::CStr = cr"weapon\frontier\magnet_spike\wk403";
// Respond early near the reticle. Keep the long slit inside the almond
// aperture even when tracking diagonally towards a corner.
const RANGE: [f32; 2] = [4.00, 1.30];
const GAIN: f32 = 0.14;
const DEPTH: f32 = 29.5;
const HEIGHT: f32 = -16.0625;
type V = [f32; 3];

fn dot(a: V, b: V) -> f32 {
    a[0]*b[0] + a[1]*b[1] + a[2]*b[2]
}
fn sub(a: V, b: V) -> V {
    core::array::from_fn(|i| a[i] - b[i])
}

// The two pupil surfaces share one pivot. Pick the face nearest the camera
// and solve for the in-plane displacement towards the viewport-centre ray.
// This is independent of resolution, FOV and camera roll.
fn solve(m: &[f32; 16], eye: V, forward: V) -> Option<V> {
    let (x, n, z) = ([m[0],m[1],m[2]], [m[4],m[5],m[6]], [m[8],m[9],m[10]]);
    let centre = particle::transform_offset(m, [0.,0.,HEIGHT]);
    let side = if dot(n, sub(eye, centre)) >= 0. { DEPTH } else { -DEPTH };
    let p = particle::transform_offset(m, [0.,side,HEIGHT]);
    let target = sub(eye,p);
    if dot(target,forward) >= -0.001 { return None; }
    let project = |v: V| {
        let d = dot(v,forward);
        core::array::from_fn(|i| v[i] - d*forward[i])
    };
    let (u,v,b) = (project(x),project(z),project(target));
    let (uu,uv,vv) = (dot(u,u),dot(u,v),dot(v,v));
    // Damping retains motion along the visible axis at grazing angles.
    let k = (uu+vv)*0.00002;
    let det = (uu+k)*(vv+k) - uv*uv;
    if !det.is_finite() || det < 1e-12 { return None; }
    let (bu,bv) = (dot(u,b),dot(v,b));
    let dx = GAIN * (bu*(vv+k)-bv*uv) / det;
    let dz = GAIN * (bv*(uu+k)-bu*uv) / det;
    let (a,b) = (dx/RANGE[0],dz/RANGE[1]);
    let r = libm::sqrtf(1.+a*a+b*b);
    if !r.is_finite() { return None; }
    Some(core::array::from_fn(|i| (x[i]*dx + z[i]*dz)/r))
}

unsafe fn read<T: Copy>(base: u32, offset: u32) -> T {
    unsafe { ((base+offset) as *const T).read_unaligned() }
}

unsafe fn update(part: u32) -> Option<()> {
    // Weapon vtable +96 follows 93AF60 (including world matrices at +80).
    // No game object, matrices or instance pointers survive this call.
    unsafe {
        if part == 0 || read::<u32>(part,0) != forge::mem::text_addr()+WEAPON_VTABLE
            || read::<u32>(part,1168) != 12 || !mhgu_sdk::service::on_game_thread() {
            return None;
        }
        let actor: u32 = read(part,48);
        if actor == 0 || read::<u32>(actor,9120) != part || !hunter::uses_primary_model(actor,MODEL) {
            return None;
        }
        let joints: u32 = read(part,1172);
        let map: u32 = read(part,1176);
        if joints == 0 || map == 0 || read::<u8>(map,4)!=4 || read::<u8>(map,11)!=11
            || read::<u8>(joints,11*160+145)!=4 {
            return None;
        }
        let matrix = particle::weapon_joint_pose(actor,4)?;
        let pupil = particle::joint_matrix(part,11)?;
        if pupil != joints+11*160+16 || !matrix.iter().all(|v| v.is_finite()) {
            return None;
        }
        let shift = movement::camera_center_ray()
            .and_then(|(eye,ray)| solve(&matrix,eye,ray))
            .unwrap_or([0.;3]);
        // The child is unanimated, with an identity local bind. Derive its
        // translation from the parent every frame so a frozen pose cannot drift.
        let point: V = core::array::from_fn(|i| matrix[12+i]+shift[i]);
        if point.iter().all(|v| v.is_finite()) {
            ((pupil+48) as *mut V).write_unaligned(point);
        }
    }
    Some(())
}

#[forge::hook(offset = 0x3066fc)]
unsafe fn finish_weapon(part: u32) -> u32 {
    let result = original!(part);
    unsafe { update(part); }
    result
}

#[forge::entry]
fn main() {
    let base = forge::mem::text_addr();
    // Check both ARM words copied by Forge and the expected weapon vtable.
    if unsafe { read::<[u32;2]>(base,FINISH_PART) } != [0xe92d4ff0,0xe28db01c]
        || unsafe { read::<u32>(base,WEAPON_VTABLE+96) } != base+FINISH_PART {
        forge::log::prelude::warn!("fatalis-gaze: unexpected GU 1.4 part entry, keeping static eye");
        return;
    }
    forge::install_hook!(base, finish_weapon);
}
