//! Plugin-local GU events. One subscription per skill, one detour per source.
//! Dispatch is synchronous on the game thread. Never retain a borrowed GU object.
use core::cell::Cell;
use core::sync::atomic::{AtomicBool, AtomicU64, Ordering};

mod ailment;
pub(super) mod ammo;
mod blade;
mod bow;
mod contact;
pub(crate) use contact::hammer_contact;
mod guard;
mod hooks;
mod hunter;
mod monster_compat;
pub(super) mod party;
mod player;
pub(super) mod rates;
mod stats;
pub(super) mod utilities;

pub(super) use ailment::Hit;
pub(super) use contact::Dispatch;
pub(super) use hunter::bypass_deflection;
pub(super) use stats::Modifiers;

#[derive(Clone, Copy)]
pub(super) enum Source {
    Guard,
    Valor,
    Contact,
    CollisionStart,
    CollisionEnd,
    Incoming,
    Unguarded,
    Adept,
    Stats,
    Roar,
    Resistance,
    HandAttack,
    SendStats,
    ReceiveStats,
    MotionRate,
    Health,
    Equipment,
    Sharpness,
    AttributeRoll,
    PhysicalRow,
    DamageTotal,
    PartReport,
    ShotRow,
    Critical,
    DamageRoll,
    EvadeThreshold,
    ElementRow,
    GuardCost,
    StaminaLoss,
    GuardAngle,
    GuardPower,
    Wyvern,
    Stun,
    SlashGauge,
    GreatCharge,
    SpiritThreshold,
    SpiritLoss,
    LanceStep,
    BowCharge,
    BowCoating,
    MelodyThreshold,
    DrawnTravel,
    StaminaCap,
    Hunger,
    StaminaHud,
    AmmoLoad,
    BowSnapshot,
}

impl Source {
    const fn bit(self) -> u64 {
        1 << self as u32
    }

    const fn mask(sources: &[Self]) -> u64 {
        let mut required = 0;
        let mut i = 0;
        while i < sources.len() {
            required |= sources[i].bit();
            i += 1;
        }
        assert!(required != 0, "empty skill subscription");
        required
    }

    pub(super) fn ready(self) -> bool {
        READY.load(Ordering::Acquire) & self.bit() != 0
    }
}

// A listener may grant protection for this call only. Other listeners cannot revoke it.
#[derive(Default)]
pub(super) struct Protection(Cell<bool>);

impl Protection {
    pub(super) fn granted(&self) -> bool {
        self.0.get()
    }

    pub(super) fn grant(&self) {
        self.0.set(true);
    }
}

// Distinguish the gameplay checks even when GU uses one shared skill ID.
#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Ailment {
    Poison,
    Paralysis,
    Sleep,
    Snow,
    DefenseDown,
    Stench,
    Blast,
}

#[derive(Clone, Copy)]
pub(super) enum Event<'a> {
    MelodyThreshold { actor: u32, remaining: &'a Cell<f32> },
    BowCharge { actor: u32, caller: u32, level: &'a Cell<u32> },
    BowCoating { actor: u32, bottle: u32, physical: &'a Cell<f32> },
    Stun { actor: u32, halve: &'a Protection },
    HunterSkill { actor: u32, skill: u32, grant: &'a Protection },
    Defense {
        actor: u32,
        source: Source,
        rank: &'a Cell<u8>,
    },
    HunterRule {
        actor: u32,
        skill: u32,
        caller: u32,
        object: u32,
        result: &'a Cell<Option<u32>>,
    },
    CounterStrike { actor: u32 },
    BlastHit { contact: u32, target: u32, prior: i16 },
    EquipmentSkill {
        actor: u32,
        rank: &'a Cell<u32>,
        calc: u32,
        skill: u32,
        detail_record: Option<u32>,
        pause_copy: bool,
        caller: u32,
        suppress: &'a Protection,
        grant: &'a Protection,
    },
    BladeSkill {
        actor: u32,
        skill: u32,
        caller: u32,
        grant: &'a Protection,
    },
    SharpnessLoss {
        actor: u32,
        loss: &'a Cell<i32>,
        fixed: bool,
    },
    FollowUp {
        contact: u32,
        target: u32,
        scale: &'a Cell<Option<u16>>,
    },
    ItemSpeed {
        actor: u32,
        fast: &'a Protection,
    },
    DrawnTravel { actor: u32, bonus: &'a rates::Rate },
    MotionRate {
        actor: u32,
        rate: &'a rates::Rate,
    },
    HealthLoss { actor: u32, route: u32, cancel: &'a Protection },
    ChipLost { actor: u32 },
    GuardChip { actor: u32, cancel: &'a Protection },
    LanceStep {
        actor: u32,
        stage: &'a Cell<u32>,
        special: u32,
        direction: u32,
    },
    Lethal {
        actor: u32,
        hp: i32,
        route: u32,
        survive: &'a Protection,
        disable_guts: &'a Protection,
    },
    PhialRoll {
        actor: u32,
        grant: &'a Protection,
    },
    WeaponAttack {
        actor: u32,
        contact: u32,
        row: u32,
    },
    HandAttack {
        actor: u32,
        contact: u32,
        flags: u32,
    },
    SendStats {
        actor: u32,
        packet: u32,
    },
    ReceiveStats {
        slot: u32,
        packet: u32,
    },
    EvadeDistance {
        actor: u32,
        grant: &'a Protection,
    },
    Mitigate {
        actor: u32,
        mask: &'a Cell<u8>,
    },
    FocusOne {
        actor: u32,
        grant: &'a Protection,
    },
    EvasionOne {
        actor: u32,
        grant: &'a Protection,
    },
    RecoveryOne {
        actor: u32,
        skill: u32,
        grant: &'a Protection,
    },
    Evasion {
        actor: u32,
        grant: &'a Protection,
    },
    PositiveCritical {
        actor: u32,
        contact: u32,
        multiplier: &'a Cell<f32>,
        native: f32,
        flash: &'a Cell<Option<(u16, u8)>>,
    },
    RecoverySkill {
        actor: u32,
        skill: u32,
        grant: &'a Protection,
    },
    EvadeThreshold {
        actor: u32,
        cost: &'a Cell<u16>,
    },
    StaminaHud {
        actor: u32,
        dash: &'a Protection,
    },
    StaminaCapLoss {
        actor: u32,
        source: Source,
        waive: &'a Protection,
    },
    StaminaLoss {
        actor: u32,
        caller: u32,
        halve: &'a Protection,
        running: bool,
        dash: bool,
        waive: &'a Protection,
    },
    SlashGauge {
        actor: u32,
        delta: &'a Cell<f32>,
        caller: u32,
    },
    GreatCharge {
        actor: u32,
        threshold: &'a Cell<f32>,
    },
    Spirit {
        actor: u32,
        source: Source,
        amount: &'a Cell<i32>,
    },
    StaminaSkill {
        actor: u32,
        skill: u32,
        // Final GU units for a standard 150-unit evade with Constitution +2.
        evade_cost: &'a Cell<Option<u16>>,
        grant: &'a Protection,
    },
    AmmoSave {
        actor: u32,
        item: u32,
        roll: u32,
        grant: &'a Protection,
    },
    BowChargeTime {
        actor: u32,
        shorten: &'a Protection,
    },
    ChargeSkill {
        actor: u32,
        focus: &'a Protection,
    },
    GuardCost {
        actor: u32,
        waive: &'a Protection,
    },
    Guard {
        actor: u32,
        just: bool,
        dual: bool,
    },
    ValorSheathe {
        actor: u32,
    },
    AttributeRoll {
        actor: u32,
        grant: &'a Protection,
    },
    ElementRow {
        hit: Hit,
        bonus: &'a Cell<u8>,
    },
    PhysicalRow {
        adapt: &'a Cell<Option<super::adapt::Rule>>,
        precise: &'a Protection,
        hit: Hit,
        bonus: &'a Cell<u8>,
    },
    ShotValue {
        hit: Hit,
        value: &'a Cell<i16>,
        attack: &'a Cell<i32>,
    },
    Dealt { hit: Hit, amount: u16 },
    DamageTotal {
        observe: &'a Protection,
        hit: Hit,
        bonus: &'a Cell<u16>,
    },
    StatusValue {
        actor: u32,
        value: &'a Cell<i16>,
        attack: &'a Cell<i32>,
    },
    BeforeStrike {
        contact: u32,
        independent_elements: bool,
        merge_followup: &'a Cell<bool>,
        status_phial: bool,
        motion_add: &'a Cell<u16>,
        stun_add: &'a Cell<u8>,
        element_factor: &'a Cell<f32>,
        factor: &'a Cell<f32>,
    },
    Strike {
        contact: u32,
        target: u32,
    },
    CollisionStart {
        manager: u32,
    },
    CollisionEnd {
        manager: u32,
    },
    Incoming {
        contact: u32,
        actor: u32,
        kind: u8,
        power: i16,
        serial: u16,
    },
    Unguarded {
        actor: u32,
        damage: i32,
        deadly_poison: Option<&'a Protection>,
        kind: u8,
        protection: &'a Protection,
    },
    DamageSettled {
        lost_hp: bool,
        actor: u32,
        kind: u8,
        protected: bool,
    },
    Resistance {
        actor: u32,
        ailment: Ailment,
        protection: &'a Protection,
    },
    Roar {
        actor: u32,
        kind: u32,
        protection: &'a Protection,
    },
    Adept {
        actor: u32,
    },
    Stats {
        actor: u32,
        modifiers: &'a Modifiers,
    },
}

impl Event<'_> {
    fn source(self) -> Source {
        match self {
            Self::Stun { .. } => Source::Stun,
            Self::HunterRule { .. } | Self::HunterSkill { .. } => Source::Resistance,
            Self::Defense { source, .. } => source,
            Self::EquipmentSkill { .. } => Source::Equipment,
            Self::SharpnessLoss { .. } => Source::Sharpness,
            Self::BlastHit { .. } | Self::CounterStrike { .. } | Self::FollowUp { .. } => Source::Contact,
            Self::BladeSkill { .. } | Self::ItemSpeed { .. } => Source::Resistance,
            Self::MotionRate { .. } => Source::MotionRate,
            Self::DrawnTravel { .. } => Source::DrawnTravel,
            Self::ChipLost { .. } | Self::HealthLoss { .. } | Self::Lethal { .. } | Self::GuardChip { .. } => Source::Health,
            Self::LanceStep { .. } => Source::LanceStep,
            Self::BowCharge { caller: 0x11b4ec4, .. } => Source::BowSnapshot,
            Self::BowCharge { .. } => Source::BowCharge,
            Self::BowCoating { .. } => Source::BowCoating,
            Self::MelodyThreshold { .. } => Source::MelodyThreshold,
            Self::WeaponAttack { .. } | Self::HandAttack { .. } | Self::PhialRoll { .. } => {
                Source::HandAttack
            }
            Self::SendStats { .. } => Source::SendStats,
            Self::ReceiveStats { .. } => Source::ReceiveStats,
            Self::EvadeThreshold { .. } => Source::EvadeThreshold,
            Self::RecoverySkill { .. }
            | Self::StaminaSkill { .. }
            | Self::BowChargeTime { .. }
            | Self::ChargeSkill { .. }
            | Self::EvadeDistance { .. }
            | Self::FocusOne { .. }
            | Self::RecoveryOne { .. }
            | Self::EvasionOne { .. }
            | Self::Evasion { .. } => Source::Resistance,
            Self::PositiveCritical { .. } => Source::Critical,
            Self::AmmoSave { .. } => Source::AmmoLoad,
            Self::StaminaHud { .. } => Source::StaminaHud,
            Self::StaminaLoss { .. } => Source::StaminaLoss,
            Self::SlashGauge { .. } => Source::SlashGauge,
            Self::GreatCharge { .. } => Source::GreatCharge,
            Self::Spirit { source, .. } | Self::StaminaCapLoss { source, .. } => source,
            Self::GuardCost { .. } => Source::GuardCost,
            Self::Guard { dual: false, .. } => Source::Guard,
            Self::Guard { dual: true, .. } | Self::ValorSheathe { .. } => Source::Valor,
            Self::BeforeStrike { .. } | Self::Strike { .. } => Source::Contact,
            Self::CollisionStart { .. } => Source::CollisionStart,
            Self::CollisionEnd { .. } => Source::CollisionEnd,
            Self::Incoming { .. } => Source::Incoming,
            Self::Mitigate { .. } | Self::Unguarded { .. } | Self::DamageSettled { .. } => {
                Source::Unguarded
            }
            Self::Resistance { .. } => Source::Resistance,
            Self::Roar { .. } => Source::Roar,
            Self::Adept { .. } => Source::Adept,
            Self::AttributeRoll { .. } => Source::AttributeRoll,
            Self::ElementRow { .. } => Source::ElementRow,
            Self::PhysicalRow { .. } => Source::PhysicalRow,
            Self::ShotValue { .. } => Source::ShotRow,
            Self::Dealt { .. } | Self::DamageTotal { .. } => Source::DamageTotal,
            Self::StatusValue { .. } | Self::Stats { .. } => Source::Stats,
        }
    }
}

type Intercept = unsafe fn(manager: u32, contact: u32, target: u32) -> bool;

#[derive(Clone, Copy)]
pub(super) struct Subscription {
    pub(super) required: u64,
    optional: u64,
    listen: unsafe fn(Event<'_>),
    pub(super) active_only: bool,
    synthetic: Option<Intercept>,
}

impl Subscription {
    pub(super) const fn new(sources: &[Source], listen: unsafe fn(Event<'_>)) -> Self {
        Self {
            required: Source::mask(sources),
            optional: 0,
            listen,
            active_only: false,
            synthetic: None,
        }
    }

    pub(super) const fn active(sources: &[Source], listen: unsafe fn(Event<'_>)) -> Self {
        Self {
            active_only: true,
            ..Self::new(sources, listen)
        }
    }

    pub(super) const fn with_optional(mut self, source: Source) -> Self {
        self.optional |= source.bit();
        self
    }

    // Optional contact interception does not require native hit observation.
    // Producers must handle the absence of Contact (e.g. local-only fallback).
    pub(super) const fn with_synthetic(mut self, intercept: Intercept) -> Self {
        self.synthetic = Some(intercept);
        self
    }
}

static INSTALLED: AtomicBool = AtomicBool::new(false);
static READY: AtomicU64 = AtomicU64::new(0);
static PENDING: AtomicU64 = AtomicU64::new(0);

pub(super) fn ready() -> u64 {
    READY.load(Ordering::Acquire)
}

fn subscriptions() -> impl Iterator<Item = (usize, &'static Subscription)> {
    super::NODES
        .iter()
        .enumerate()
        .filter_map(|(i, s)| Some((i, s.events.as_ref()?)))
}

// Only after the private counter geometry has produced a real GU submission.
pub(super) unsafe fn counter_strike(actor: u32) {
    unsafe { emit(Event::CounterStrike { actor }) };
}

// Dispatch once per E, including when the same skill has multiple enabled ancestors.
unsafe fn emit(event: Event<'_>) {
    #[cfg(skill_fx)]
    if matches!(event, Event::CollisionStart { .. }) && !crate::jewel_only() {
        unsafe { super::preload::prepare() };
    }
    #[cfg(skill_fx)]
    if let Event::ReceiveStats { slot, packet } = event
        && Source::CollisionStart.ready()
    {
        unsafe { party::visuals::receive(slot as usize, packet) }
    }
    let source = event.source().bit();
    let ready = ready();
    // Hunter jewels live outside the equipment T/E graph. Never synthesize
    // an equipment ID or require the player to enable E518.
    let jewel = &super::setsuna::EVENTS;
    if jewel.required & source != 0 && jewel.required & !ready == 0 {
        unsafe { (jewel.listen)(event) };
    }
    let selected = core::cell::OnceCell::new();
    for (i, sub) in subscriptions() {
        if (sub.required | sub.optional) & source & ready != 0
            && super::provided_with(i, ready, sub.active_only, &selected)
        {
            unsafe { (sub.listen)(event) };
        }
    }
    // Observe committed stages only after the owning skills have advanced.
    #[cfg(skill_fx)]
    if let Event::CollisionStart { .. } = event {
        unsafe {
            party::visuals::tick();
            super::hud::tick();
            super::ranged_fx::tick();
        }
    }
}

unsafe fn consume_synthetic(manager: u32, contact: u32, target: u32) -> bool {
    subscriptions().any(|(i, sub)| {
        sub.synthetic.is_some_and(|claim| {
            super::provided(i, ready(), sub.active_only)
                && unsafe { claim(manager, contact, target) }
        })
    })
}

// Only complete menu roots can request hooks. Synthetic contact remains optional.
fn requested(available: u64) -> u64 {
    if crate::jewel_only() && super::setsuna::EVENTS.required & !available != 0 {
        return 0;
    }
    let mut needed = 0;
    for (i, sub) in subscriptions() {
        if super::provided(i, available, false) {
            needed |= sub.required | sub.optional;
            if sub.synthetic.is_some() {
                needed |= Source::Contact.bit();
            }
        }
    }
    // FX is an optional consumer. Never require networking for local particles.
    #[cfg(skill_fx)]
    {
        let transport = Source::mask(&[
            Source::CollisionStart,
            Source::SendStats,
            Source::ReceiveStats,
        ]);
        if available & transport == transport {
            needed |= transport;
        }
    }
    let jewel = super::setsuna::EVENTS.required;
    if needed & Source::Guard.bit() != 0 && jewel & !available == 0 {
        needed |= jewel;
    }
    needed & available
}

pub(super) unsafe fn install() {
    if INSTALLED.swap(true, Ordering::AcqRel) {
        return;
    }
    let (ready, pending) = unsafe { hooks::install() };
    READY.store(ready, Ordering::Release);
    PENDING.store(pending, Ordering::Release);
    if !crate::jewel_only() && Source::GuardAngle.ready() {
        unsafe { guard::publish() };
    }
    utilities::install();
    if crate::jewel_only() {
        if super::setsuna::EVENTS.required & !ready != 0 {
            forge::log::prelude::warn!("frontier-combat: missing Setsuna event");
        }
        return;
    }
    unsafe { player::publish_elements() };
    if pending == 0 {
        report_missing(ready);
    }
}

pub(crate) fn finish_queries() -> bool {
    if PENDING.load(Ordering::Acquire) == 0 {
        return false;
    }
    let pending = PENDING.swap(0, Ordering::AcqRel);
    let added = unsafe { hooks::finish(pending) };
    READY.fetch_or(added, Ordering::AcqRel);
    report_missing(ready());
    true
}

fn report_missing(ready: u64) {
    for i in 0..super::GRAPH.required.len() {
        let missing = super::GRAPH.required[i] & !ready;
        if missing != 0 {
            forge::log::prelude::warn!(
                "skills: E{} disabled, missing event mask {:#x}",
                super::graph::root(i),
                missing
            );
        }
    }
}
