//! Deferred work is local to one 17885C invocation, including copied rolls.
use mhgu_sdk::{
    combat::affinity::{self, Completion},
    service::on_game_thread,
    sync::Shared,
};

struct Frame {
    actor: u32,
    callbacks: [Option<(Completion, u32)>; 8],
}
static FRAME: Shared<Option<Frame>> = Shared::new(None);

extern "C" fn defer(actor: u32, done: Completion, payload: u32) -> bool {
    if actor == 0 || !on_game_thread() {
        return false;
    }
    FRAME.with(|slot| {
        let Some(frame) = slot.as_mut().filter(|f| f.actor == actor) else {
            return false;
        };
        for callback in &mut frame.callbacks {
            match callback {
                Some((fun, _)) if core::ptr::fn_addr_eq(*fun, done) => return true,
                None => {
                    *callback = Some((done, payload));
                    return true;
                }
                _ => {}
            }
        }
        false
    })
}

pub(super) fn publish() {
    static API: affinity::Service = affinity::Service { defer };
    unsafe { affinity::publish(&API) };
}

pub(super) fn scoped<R>(actor: u32, hit: u32, f: impl FnOnce() -> R) -> R {
    if !on_game_thread() {
        return f();
    }
    let old = FRAME.with(|s| {
        s.replace(Frame {
            actor,
            callbacks: [None; 8],
        })
    });
    let result = f();
    if let Some(frame) = FRAME.with(Option::take) {
        for (done, payload) in frame.callbacks.into_iter().flatten() {
            unsafe { done(actor, hit, payload) };
        }
    }
    FRAME.with(|s| *s = old);
    result
}
