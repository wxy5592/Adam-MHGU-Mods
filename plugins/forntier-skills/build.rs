fn main() {
    println!("cargo:rustc-check-cfg=cfg(skill_fx)");
    println!("cargo:rerun-if-env-changed=FSK_SKILL_FX");
    if std::env::var("FSK_SKILL_FX").as_deref() == Ok("1") {
        println!("cargo:rustc-cfg=skill_fx");
    }
    println!("cargo:rustc-check-cfg=cfg(damage_trace)");
    println!("cargo:rerun-if-env-changed=FSK_DAMAGE_TRACE");
    if std::env::var("FSK_DAMAGE_TRACE").as_deref() == Ok("1") {
        println!("cargo:rustc-cfg=damage_trace");
    }
    if std::env::var("CARGO_CFG_TARGET_ARCH").as_deref() != Ok("arm")
        || std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("switch")
    {
        return;
    }
    let dir = std::env::var("CARGO_MANIFEST_DIR").unwrap();
    println!("cargo:rustc-link-arg=-T{dir}/link/switch32.ld");
    println!("cargo:rustc-link-arg=--build-id=sha1");
    println!("cargo:rerun-if-changed=link/switch32.ld");
}
