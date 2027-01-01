//! Optional, ordered subscribers for GU's normal hunter-to-monster resolver.
//! Independent of the style owner in [super::bind]. Never call GU's resolver
//! from a subscriber. Pointers and identities are borrowed for this call only.
use super::{HitContext, HunterDamage, service};

/// One invocation of GU 170968 routed to 176AD0. Unsubmitted hits have tag 0.
/// The additional fields are GU's original arguments, not owned objects.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct Resolution {
    pub context: HitContext,
    pub manager: u32,
    pub part: u32,
    pub point: u32,
    pub from: u32,
    pub to: u32,
    pub flags: u32,
}

/// Changes apply to this target only. GU retains ownership of all other bits.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct AttackInput {
    /// Low ten bits of the element/status mask. Bit 10 is a GU routing flag.
    pub elements: u32,
    pub motion: i16,
    pub amount: u16,
    pub stun: u8,
    pub exhaust: u8,
}

/// Inputs to GU 16DC6C, after style-specific weights. No write to the
/// monster's shared row. Weights must be finite and nonnegative.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct PhysicalInput {
    pub cut: u32,
    pub blunt: u32,
    pub cut_weight: f32,
    pub blunt_weight: f32,
}

/// At most 16 resident subscribers, in ascending (priority, id) order.
/// Filter the context in each callback. Nothing here confers authority to
/// deal damage for another player. A subscription made during a callback
/// takes effect on a subsequent resolution.
#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct Subscriber {
    /// Stable, unique nonzero plugin identifier. Duplicate IDs are rejected.
    pub id: u32,
    pub priority: i32,
    /// Runs before GU 176AD0. Return a private word for this invocation.
    pub before: Option<unsafe extern "C" fn(&Resolution, &mut AttackInput) -> u32>,
    /// Runs only for the physical calculation entered from GU 178030.
    pub physical: Option<unsafe extern "C" fn(&Resolution, &mut PhysicalInput)>,
    /// After restoration, with (context, private word or zero, GU return
    /// value, accepted positive damage or None). A retired contact is skipped.
    pub after: Option<unsafe extern "C" fn(&Resolution, u32, u32, Option<&HunterDamage>)>,
}

#[repr(C)]
#[doc(hidden)]
pub struct Service {
    pub subscribe: extern "C" fn(&Subscriber) -> bool,
}

const SERVICE: service::Endpoint<Service> =
    service::Endpoint::new(c"mhgu::HunterHitExtensionsV1", *b"HXE1");

/// Query after provider initialization. A rejected subscription on an
/// available service must not trigger a competing legacy hook.
pub fn available() -> bool {
    unsafe { SERVICE.find_on_game_thread() }.is_some()
}

/// Full GU 176AD0 call, including the original four stack arguments.
pub type Resolve = unsafe extern "C" fn(u32, u32, u32, u32, u32, u32, u32, u32) -> u32;

/// The normal branch has one owner for the scope around native damage.
/// Independent modifiers use Subscriber. Separate ABI to preserve HXE1.
#[doc(hidden)]
#[repr(C)]
pub struct ResolverService {
    pub claim: unsafe extern "C" fn(Resolve) -> Option<Resolve>,
    pub replace_display: extern "C" fn(Resolve, u32, u32, u32) -> bool,
}

const RESOLVER: service::Endpoint<ResolverService> =
    service::Endpoint::new(c"mhgu::HunterHitResolverV1", *b"HXR1");

pub fn resolver_available() -> bool {
    unsafe { RESOLVER.find_on_game_thread() }.is_some()
}

/// Claim the full normal damage scope after argument routing, including
/// forwarded, ranged and touch-only calls, even when HXE1 has no session.
/// The returned continuation bypasses this owner and preserves the outer
/// subscription scope. A claim failure must not install a competing hook.
///
/// # Safety
/// Keep the handler resident. Forward the eight original GU arguments and
/// result. Call the continuation once for an ordinary hit, never reenter
/// the dispatcher for that hit. Keep borrowed arguments within this call.
pub unsafe fn claim_resolver(handler: Resolve) -> Option<Resolve> {
    unsafe { (RESOLVER.find_on_game_thread()?.claim)(handler) }
}

/// The owner will explicitly report this roll to HDM2. Call immediately
/// before GU's matching affinity query. Only the automatic global display
/// event is suppressed. A positive GU queue result still reaches HIT1 and
/// HXE1. Returns false outside the active owner and contact.
pub fn replace_display(owner: Resolve, hit: u32, target: u32, part: u32) -> bool {
    unsafe { RESOLVER.find_on_game_thread() }
        .is_some_and(|api| (api.replace_display)(owner, hit, target, part))
}

/// # Safety
/// Publish once from the registry on the game thread.
#[doc(hidden)]
pub unsafe fn publish_resolver(api: &'static ResolverService) -> bool {
    unsafe { RESOLVER.publish(api) }
}

/// Register once on the game thread. The runtime copies the descriptor.
/// Keep the NRO resident. Older SDKs return false without changing HIT1.
pub fn subscribe(subscriber: &Subscriber) -> bool {
    service::on_game_thread()
        && unsafe { SERVICE.find() }.is_some_and(|api| (api.subscribe)(subscriber))
}

/// # Safety
/// Publish once from the registry on the game thread.
#[doc(hidden)]
pub unsafe fn publish(api: &'static Service) -> bool {
    unsafe { SERVICE.publish(api) }
}
