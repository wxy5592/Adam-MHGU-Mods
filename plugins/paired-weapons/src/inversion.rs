//! The optional Tonfa NRO owns the rule. The host shares one physical
//! subscription with weapon day and retains the existing WFL1 callback.
pub(super) unsafe fn blunt(scene: u32, hit: u32, target: u32, part: u32, actor: u32) -> Option<u8> {
    let invert = super::components::inversion()?;
    u8::try_from(unsafe { invert(super::TONFA, scene, hit, target, part, actor) }).ok()
}
