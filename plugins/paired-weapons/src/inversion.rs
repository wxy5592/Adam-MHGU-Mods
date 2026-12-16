//! The reaction is owned by the optional Tonfa NRO. Keep the trampoline
//! in the host because the same GU site also serves weapon day.
pub(super) unsafe fn blunt(scene: u32, hit: u32, target: u32, part: u32, actor: u32) -> Option<u8> {
    let invert = super::components::inversion()?;
    u8::try_from(unsafe { invert(super::TONFA, scene, hit, target, part, actor) }).ok()
}
