//! GU-independent packet payload and bounded sender. Also used by the host stress tests.
pub(super) const LEGACY: u16 = 0xf51c;
pub(super) const TAG: u16 = 0xf51d;
pub(super) const MASK: u32 = (1 << 22) - 1;
pub(super) const GROUPS: usize = 32;
pub(super) const REFRESH: f32 = 90.;
const STEP: f32 = 4.;
const BURST: f32 = 2. * STEP;
const MAX_AGE: f32 = 12.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct Frame {
    pub tag: u16,
    pub kind: u16,
    pub data: u32,
}

impl Frame {
    // F51D: 0 group, 1 joint, 2 flash, 3 point. Never pass a network joint
    // index to GU. The registered callback maps a checked variant to a joint.
    pub fn pulse(effect: u16, joint: bool, variant: u16) -> Option<Self> {
        if !(1..=1023).contains(&effect) || variant >= 4096 {
            return None;
        }
        Some(Self {
            tag: TAG,
            kind: if joint { 1 } else { 2 },
            data: (effect as u32) << 12 | variant as u32,
        })
    }

    // Preserve v1.12's 7-bit axes on the three original routes. Additional
    // point selectors share a six-bit code and three signed five-bit axes.
    pub fn point(code: u8, root: [f32; 3], point: [f32; 3]) -> Option<Self> {
        let (tag, kind, width, prefix, scales) = match code {
            1..=3 => (LEGACY, code as u16, 7, 0, [12., 96.]),
            4..=67 => (TAG, 3, 5, ((code - 4) as u32) << 16, [48., 384.]),
            _ => return None,
        };
        let limit = ((1u32 << (width - 1)) as f32) - 0.5;
        'precision: for (i, scale) in scales.into_iter().enumerate() {
            let mut data = prefix | ((i as u32) << (width * 3));
            for j in 0..3 {
                let x = (point[j] - root[j]) / scale;
                if !(-limit..limit).contains(&x) {
                    continue 'precision;
                }
                let n = (x + if x < 0. { -0.5 } else { 0.5 }) as i32;
                data |= ((n as u32) & ((1 << width) - 1)) << (width * j);
            }
            return Some(Self { tag, kind, data });
        }
        None
    }

    pub fn position(self, mut root: [f32; 3]) -> [f32; 3] {
        let (width, scale) = if self.tag == LEGACY {
            (7, 12.)
        } else {
            (5, 48.)
        };
        let scale = if self.data & (1 << (3 * width)) == 0 {
            scale
        } else {
            8. * scale
        };
        for (i, x) in root.iter_mut().enumerate() {
            let n = ((self.data >> (i * width)) << (32 - width)) as i32 >> (32 - width);
            *x += n as f32 * scale;
        }
        root
    }

    // Same selector at the same place in the queue: keep the newest point.
    fn key(self) -> (u16, u16, u32) {
        let key = match (self.tag, self.kind) {
            (LEGACY, _) => 0,
            (TAG, 3) => self.data >> 16,
            _ => self.data,
        };
        (self.tag, self.kind, key)
    }
}

#[derive(Clone, Copy)]
struct Pending {
    frame: Frame,
    age: f32,
}

pub(super) struct Tx {
    queue: [Option<Pending>; 8],
    credit: f32,
    last: [u16; GROUPS],
    elapsed: [f32; GROUPS],
    cursor: usize,
    prefer_state: bool,
}

impl Tx {
    pub const fn new() -> Self {
        Self {
            queue: [None; 8],
            credit: BURST,
            last: [0; GROUPS],
            elapsed: [0.; GROUPS],
            cursor: 0,
            prefer_state: true,
        }
    }
    pub fn push(&mut self, frame: Frame) {
        for item in &mut self.queue {
            if let Some(old) = item {
                if old.frame.key() == frame.key() {
                    old.frame = frame;
                    old.age = 0.;
                    return;
                }
            } else {
                *item = Some(Pending { frame, age: 0. });
                return;
            }
        }
    }
    pub fn advance(&mut self, dt: f32) {
        self.credit = (self.credit + dt).min(BURST);
        for i in 0..GROUPS {
            if self.last[i] != 0 {
                self.elapsed[i] += dt;
            }
        }
        let mut end = 0;
        for i in 0..self.queue.len() {
            if let Some(mut p) = self.queue[i].take() {
                p.age += dt;
                if p.age <= MAX_AGE {
                    self.queue[end] = Some(p);
                    end += 1;
                }
            }
        }
    }
    fn pop(&mut self) -> Option<Frame> {
        let frame = self.queue[0].take()?.frame;
        self.queue.rotate_left(1);
        Some(frame)
    }
    fn group(&mut self, now: &[u16; GROUPS]) -> Option<Frame> {
        for _ in 0..GROUPS {
            let i = self.cursor;
            self.cursor = (i + 1) % GROUPS;
            let changed = now[i] != self.last[i];
            if !changed && (now[i] == 0 || self.elapsed[i] < REFRESH) {
                continue;
            }
            self.last[i] = now[i];
            self.elapsed[i] = 0.;
            // Eight two-bit stages. Zero explicitly ends a state. A heartbeat
            // can repair a dropped transition but may not replay a rise flash.
            let data = ((changed as u32) << 21) | ((i as u32) << 16) | now[i] as u32;
            return Some(Frame {
                tag: TAG,
                kind: 0,
                data,
            });
        }
        None
    }
    pub fn next(&mut self, now: &[u16; GROUPS]) -> Option<Frame> {
        if self.credit < STEP {
            return None;
        }
        let f = if self.prefer_state {
            self.group(now).or_else(|| self.pop())
        } else {
            self.pop().or_else(|| self.group(now))
        }?;
        self.credit -= STEP;
        self.prefer_state = f.kind != 0;
        Some(f)
    }
}

#[derive(Clone, Copy)]
pub(super) struct Sequence {
    last: Option<u16>,
    age: f32,
}
impl Sequence {
    pub const fn new() -> Self {
        Self {
            last: None,
            age: 0.,
        }
    }
    pub fn advance(&mut self, dt: f32) {
        self.age += dt;
        if self.age >= 180. {
            self.last = None;
        }
    }
    pub fn accept(&mut self, seq: u16) -> bool {
        if let Some(prev) = self.last
            && !(1..=32).contains(&(seq.wrapping_sub(prev) & 63))
        {
            return false;
        }
        self.last = Some(seq);
        self.age = 0.;
        true
    }
}
