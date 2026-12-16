use super::*;
use core::ffi::c_void;

macro_rules! hook {
    ($name:ident,$($arg:ident),+ => $body:block) => {
        mod $name {
            use super::*;
            pub static mut NEXT:*const c_void=core::ptr::null();
            pub extern "C" fn detour($($arg:u32),+)->u32 $body
        }
    }
}
macro_rules! next {
    ($($arg:expr),*) => {{
        let f:extern "C" fn($(next!(@t $arg)),*)->u32=unsafe{core::mem::transmute(NEXT)};
        f($($arg),*)
    }};
    (@t $e:expr)=>{u32}
}
hook!(update,m=>{
    let mode=get(m,56);
    let before=get(m,60);
    let out=next!(m);
    transition(m,mode,before,get(m,60));out
});
// Replace the two instructions loading sItemBox and calling 19A55C in its
// parent. The SDK's own box/pouch callbacks remain in the call chain.
core::arch::global_asm!(
    r#"
.syntax unified
.arm
.text
.hidden vault_serialize
.hidden vault_preview
.hidden return_save
.hidden resume_preview
.global save_bridge
.hidden save_bridge
save_bridge:
    ldr r0,[r0]
    bl vault_serialize
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word return_save-(1b+8)
.global sort_bridge
.hidden sort_bridge
sort_bridge:
    add sp,sp,#0x2c4
    pop {r4-r10,fp,lr}
    b vault_preview
.global sort_next
.hidden sort_next
sort_next:
    push {r4-r10,fp,lr}
    sub sp,sp,#0x2c4
    ldr ip,2f
1:  ldr pc,[pc,ip]
2:  .word resume_preview-(1b+8)
"#,
    options(raw)
);
#[unsafe(no_mangle)]
static mut return_save: u32 = 0;
#[unsafe(no_mangle)]
static mut resume_preview: *const c_void = core::ptr::null();
mod serialize {
    use super::*;
    unsafe extern "C" {
        #[link_name = "save_bridge"]
        pub fn detour();
    }
    pub static mut NEXT: *const c_void = core::ptr::null();
}
mod preview {
    pub(super) use super::resume_preview as NEXT;
    unsafe extern "C" {
        #[link_name = "sort_bridge"]
        pub fn detour();
    }
}
#[unsafe(no_mangle)]
extern "C" fn vault_preview(p: u32) -> u32 {
    unsafe extern "C" {
        fn sort_next(p: u32) -> u32;
    }
    session(p, |s| {
        s.sync(p);
        ui::preview(p, s);
        0
    })
    .unwrap_or_else(|| unsafe { sort_next(p) })
}
hook!(sort,p=>{
    session(p,|s|{
        s.sync(p);
        s.record.cells=s.sort();
        s.reset_map();
        s.present(p);
        s.preview.clear();
        GU as u32
    }).unwrap_or_else(||next!(p))
});
fn insert(p: u32, id: u32, n: u32, out: u32, rest: Option<u32>) -> Option<u32> {
    let code = session(p, |s| {
        s.sync(p);
        let available = s.available(id as u16);
        let qty = available.min(n as u64) as u32;
        if rest.is_none() && qty != n && id != 0 {
            return 5;
        }
        let c = &mut s.record.cells;
        if let Some(dst) = rest.filter(|&v| v != 0) {
            set(dst, 0, n - qty)
        }
        if id == 0 || id >= 65535 || qty == 0 {
            return if rest.is_some() { 8 } else { 7 };
        }
        let Some((pos, merged)) = add(c, id as u16, qty as u64) else {
            return 5;
        };
        s.present(p);
        if out != 0 {
            let slot = s.expose(p, pos / 100, usize::MAX) * 100 + pos % 100;
            set(out, 0, slot as u32);
        }
        merged as u32
    })?;
    if code <= 1 {
        let mark: extern "C" fn(u32, u32) = unsafe { core::mem::transmute(base() + 0x1943d4) };
        mark(data(), id);
    }
    Some(code)
}
hook!(put,p,id,n,out=>{insert(p,id,n,out,None).unwrap_or_else(||next!(p,id,n,out))});
hook!(partial,p,id,n,out,left=>{insert(p,id,n,out,Some(left)).unwrap_or_else(||next!(p,id,n,out,left))});
hook!(space,p,id=>{session(p,|s|{s.sync(p);s.available(id as u16).min(CAP as u64) as u32}).unwrap_or_else(||next!(p,id))});
fn held(p: u32, id: u32) -> Option<u32> {
    session(p, |s| {
        let mut n = total(physical(p), id as u16);
        if s.record.cells.len() > GU {
            for (page, chunk) in s.record.cells.chunks(100).enumerate() {
                if !s.map.contains(&page) {
                    n += total(chunk, id as u16)
                }
            }
        }
        n.min(65535) as u32
    })
}
hook!(quantity,p,id=>{held(p,id).unwrap_or_else(||next!(p,id))});
hook!(contains,p,id=>{held(p,id).map(|n|u32::from(n!=0)).unwrap_or_else(||next!(p,id))});
hook!(take,p,id,n=>{session(p,|s|{
    s.sync(p);
    let ok=debit(&mut s.record.cells,id as u16,n.into());
    s.present(p);ok as u32
}).unwrap_or_else(||next!(p,id,n))});
hook!(empty,p=>{session(p,|s|{
    s.sync(p);
    MAX.saturating_sub(s.record.cells.iter().filter(|x|x[0]!=0).count()+s.hidden.len()).min(65534) as u32
}).unwrap_or_else(||next!(p))});
hook!(needs,p,id,n=>{session(p,|s|{
    s.sync(p);
    let free:u64=s.record.cells.iter().filter(|x|x[0]==id as u16).map(|x|(CAP-x[1]) as u64).sum();
    u32::from(free<(n as u64))
}).unwrap_or_else(||next!(p,id,n))});
hook!(shop,p,id=>{
    let Some(n)=held(p,id) else{return next!(p,id)};
    if id==0||id==93{return 0}
    let item=row(id as u16);
    if item==0||n>0&&get::<u8>(item,23)!=0{return 0}
    session(p,|s|{s.sync(p);s.available(id as u16).min(999) as u32}).unwrap_or(0)
});
hook!(stock,p,id=>{
    let Some(n)=held(p,id) else{return next!(p,id)};
    if n==0 {return 0}
    let item=row(id as u16);
    if item==0 {0}else if get::<u8>(item,23)!=0{999}else{n.min(999)}
});
hook!(flags,p,mode,arg=>{
    let result=next!(p,mode,arg);
    session(p,|s|{s.mask=(mode,arg);ui::extend_flags(p,s,native_capacity())});
    result
});
hook!(bind,p,g,extra,mode,sel=>{
    let result=next!(p,g,extra,mode,sel);
    if mode<=5 {ui::bind(p,g);} else {session(owner(),|s|{s.grid=0;s.panel=0});}
    result
});
hook!(input,g,keys=>{
    let page=ui::before(g);
    let result=next!(g,keys);
    if let Some(old)=page{ui::after(g,old)}
    result
});
hook!(draw,p,preview=>{
    ui::refresh(p,preview!=0);
    let result=next!(p,preview);
    if preview==0 && get::<u32>(p,84)==1 {ui::grid_counts(p);}
    result
});
hook!(detail,p,item,index=>{
    let r=next!(p,item,index);
    if item!=0 && index<GU as u32 && get::<u32>(p,84)==2 {ui::detail(p,index);}
    r
});
pub fn install() -> bool {
    let b = base();
    unsafe { return_save = b + 0x3e7610 }
    macro_rules! all{
        ($(($name:ident,$off:expr,$sig:expr)),+ $(,)?)=>{{
            $(if get::<u64>(b,$off)!=$sig{forge::log::prelude::error!(concat!("[vault] mismatch ",stringify!($name)));return false;})+
            $(unsafe{
                forge::sys::hook::forge_hook_create((b+$off) as *const _,$name::detour as *const _,&raw mut $name::NEXT);
                if $name::NEXT.is_null(){forge::log::prelude::error!(concat!("[vault] missing ",stringify!($name)));return false}
            })+
        }}
    }
    all!(
        (update, 0x3e643c, 0xe3510017e5901038),
        (serialize, 0x3e7608, 0xebf6cbd2e5900000),
        (preview, 0x199aec, 0xe1a05000e24ddb0b),
        (sort, 0x199d6c, 0xe1a04000e92d47f0),
        (put, 0x1990dc, 0xe24dd014e92d4ff0),
        (partial, 0x19945c, 0xe24dd00ce92d4ff0),
        (space, 0x199390, 0xe24dd004e92d4ff0),
        (quantity, 0x199048, 0xe24dd004e92d4ff0),
        (take, 0x1995b4, 0xe24dd004e92d4ff0),
        (empty, 0x199934, 0xe1a04000e92d47f0),
        (needs, 0x1999b4, 0xe24dd004e92d4ff0),
        (shop, 0x199830, 0xe24dd004e92d4ff0),
        (stock, 0x19974c, 0xe24dd004e92d4ff0),
        (contains, 0x1996d4, 0xe1a05000e92d4070),
        (flags, 0x199e98, 0xe24dd00ce92d4ff0),
        (bind, 0x5b9d88, 0xe5803050e5801058),
        (input, 0x5530b8, 0xe5802008e3a02000),
        (draw, 0x5b8014, 0xe24dd06ce92d4ff0),
        (detail, 0x5b87fc, 0xe24dd008e92d41f0),
    );
    true
}
