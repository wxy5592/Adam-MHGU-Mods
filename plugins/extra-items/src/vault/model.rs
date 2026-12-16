//! Inventory and file format. No pointers, engine addresses or native structs on disk.
use alloc::{collections::BTreeMap, vec::Vec};

pub type Cell = [u16; 2];
pub const EMPTY: Cell = [0, 0];
pub const MAX: usize = 1_000_000;
pub const GU: usize = 2300;
pub const CAP: u16 = 9999;
pub const RETAIL: u16 = 2990;
pub const PAIR: u32 = u32::from_le_bytes(*b"DB01");
pub const LEGACY: u32 = u32::from_le_bytes(*b"IBX2");
pub const LEGACY_SIZE: usize = 16 + 3 * (4 + GU * 4);
pub const LIMIT: usize = 5_100_000;
pub fn extent(c: &[Cell]) -> usize {
    c.iter().rposition(|x| x[0] != 0).map_or(0, |i| i + 1)
}
pub fn pages(c: &[Cell]) -> usize {
    extent(c).max(1).div_ceil(100)
}
fn valid([id, n]: Cell) -> bool {
    id != 65535 && (id == 0) == (n == 0) && n <= CAP
}
pub fn total(c: &[Cell], id: u16) -> u64 {
    c.iter()
        .filter(|x| x[0] == id)
        .map(|x| u64::from(x[1]))
        .sum()
}

pub fn add(c: &mut Vec<Cell>, id: u16, mut n: u64) -> Option<(usize, bool)> {
    if id == 0 || id == 65535 || n == 0 {
        return None;
    }
    if n > ((MAX - c.len()) as u64) * u64::from(CAP) && n > room(c, id) {
        return None;
    }
    for (i, x) in c
        .iter_mut()
        .enumerate()
        .filter(|(_, x)| x[0] == id && x[1] < CAP)
    {
        let put = n.min((CAP - x[1]) as u64);
        x[1] += put as u16;
        n -= put;
        if n == 0 {
            return Some((i, true));
        }
    }
    for (i, x) in c.iter_mut().enumerate().filter(|(_, x)| x[0] == 0) {
        let put = n.min(CAP as u64);
        *x = [id, put as u16];
        n -= put;
        if n == 0 {
            return Some((i, false));
        }
    }
    while n > 0 {
        let put = n.min(CAP as u64);
        c.push([id, put as u16]);
        n -= put;
    }
    Some((c.len() - 1, false))
}
pub fn room(c: &[Cell], id: u16) -> u64 {
    if id == 0 || id == 65535 {
        return 0;
    }
    (MAX - c.len()) as u64 * CAP as u64
        + c.iter()
            .filter(|x| x[0] == 0 || x[0] == id)
            .map(|x| (CAP - x[1]) as u64)
            .sum::<u64>()
}
pub fn debit(c: &mut [Cell], id: u16, mut n: u64) -> bool {
    if id == 0 || total(c, id) < n {
        return false;
    }
    for x in c.iter_mut().filter(|x| x[0] == id) {
        let take = n.min(x[1] as u64);
        x[1] -= take as u16;
        n -= take;
        if x[1] == 0 {
            *x = EMPTY
        }
        if n == 0 {
            break;
        }
    }
    true
}
fn counts(c: &[Cell]) -> BTreeMap<u16, u64> {
    let mut map = BTreeMap::new();
    for &[id, n] in c {
        if id != 0 {
            *map.entry(id).or_default() += n as u64
        }
    }
    map
}
pub fn sorted(c: &[Cell], key: impl Fn(u16) -> u16) -> Vec<Cell> {
    let mut items: Vec<_> = counts(c)
        .into_iter()
        .map(|(id, n)| (key(id), id, n))
        .collect();
    items.sort_unstable();
    let mut out = Vec::new();
    for (_, id, mut n) in items {
        while n > 0 {
            let k = n.min(CAP as u64);
            out.push([id, k as u16]);
            n -= k;
        }
    }
    out
}
// Use the unlocked size. Give each distinct native item priority, then
// round-robin additional stacks, keeping a free page when possible.
pub fn project(c: &[Cell], size: usize) -> Vec<Cell> {
    let mut left = counts(c);
    let mut ids = Vec::new();
    for &[id, _] in c {
        if id != 0 && id <= RETAIL && left.contains_key(&id) {
            ids.push((id, left.remove(&id).unwrap()));
            if ids.len() == size {
                break;
            }
        }
    }
    let mut out = Vec::new();
    let limit = ids.len().max(size.saturating_sub(100));
    while out.len() < limit {
        let start = out.len();
        for (id, n) in &mut ids {
            if *n > 0 {
                let k = (*n).min(99);
                out.push([*id, k as u16]);
                *n -= k;
            }
            if out.len() == limit {
                break;
            }
        }
        if out.len() == start {
            break;
        }
    }
    out.resize(GU, EMPTY);
    out
}
#[derive(Clone, Default, Debug, PartialEq)]
pub struct Record {
    pub slot: u32,
    pub cells: Vec<Cell>,
    pub baseline: Vec<Cell>,
    pub sections: BTreeMap<u32, Vec<u8>>,
}
impl Record {
    pub fn reconcile(&mut self, live: &[Cell]) -> bool {
        if live == self.baseline {
            return true;
        }
        let before = counts(&self.baseline);
        let after = counts(live);
        for (&id, &n) in &before {
            let lost = n.saturating_sub(*after.get(&id).unwrap_or(&0));
            if lost > 0 && !debit(&mut self.cells, id, lost) {
                return false;
            }
        }
        for (&id, &n) in &after {
            let gained = n.saturating_sub(*before.get(&id).unwrap_or(&0));
            if gained > 0 && add(&mut self.cells, id, gained).is_none() {
                return false;
            }
        }
        self.baseline = live.to_vec();
        true
    }
    pub fn encode(&self) -> Vec<u8> {
        let mut b = b"IV01".to_vec();
        let n = extent(&self.cells);
        for v in [self.slot, n as u32, self.sections.len() as u32] {
            b.extend(v.to_le_bytes())
        }
        for &[id, count] in self.cells[..n].iter().chain(&self.baseline) {
            b.extend(id.to_le_bytes());
            b.extend(count.to_le_bytes());
        }
        for (&tag, bytes) in &self.sections {
            b.extend(tag.to_le_bytes());
            b.extend((bytes.len() as u32).to_le_bytes());
            b.extend(bytes)
        }
        b.extend(checksum(&b).to_le_bytes());
        b
    }
    pub fn decode(b: &[u8], slot: u32) -> Option<Self> {
        if slot >= 3 || b.len() < 20 || b.len() > LIMIT || &b[..4] != b"IV01" {
            return None;
        }
        let (body, end) = b.split_at(b.len() - 4);
        if checksum(body).to_le_bytes() != end {
            return None;
        }
        let mut r = &body[4..];
        if word(&mut r)? != slot {
            return None;
        }
        let len = word(&mut r)? as usize;
        let num = word(&mut r)?;
        if len > MAX || num > 1024 || r.len() < 4 * (len + GU) {
            return None;
        }
        let mut read = |n: usize, base: bool| -> Option<Vec<Cell>> {
            (0..n)
                .map(|_| {
                    let v = word(&mut r)?;
                    let c = [v as u16, (v >> 16) as u16];
                    (valid(c) || base && c[0] <= RETAIL && c[1] == 0).then_some(c)
                })
                .collect()
        };
        let cells = read(len, false)?;
        let baseline = read(GU, true)?;
        let mut sections = BTreeMap::new();
        for _ in 0..num {
            let tag = word(&mut r)?;
            let n = word(&mut r)? as usize;
            let (val, rest) = r.split_at_checked(n)?;
            if sections.insert(tag, val.to_vec()).is_some() {
                return None;
            }
            r = rest;
        }
        r.is_empty().then_some(Self {
            slot,
            cells,
            baseline,
            sections,
        })
    }
}
fn checksum(b: &[u8]) -> u32 {
    b.iter().fold(2166136261u32, |h, x| {
        (h ^ (*x as u32)).wrapping_mul(16777619)
    })
}
fn word(r: &mut &[u8]) -> Option<u32> {
    let (v, tail) = r.split_first_chunk::<4>()?;
    *r = tail;
    Some(u32::from_le_bytes(*v))
}

// IBX2 record order does not imply character slot. Require all 2300 IDs and
// every packed 7-bit quantity to agree. Never match by a similarity score.
fn legacy_match(live: &[Cell], b: &[u8]) -> Option<(u32, Vec<Cell>)> {
    if b.len() != LEGACY_SIZE || &b[..12] != b"IBX2\x03\0\0\0\xfc\x08\0\0" {
        return None;
    }
    let mut matched = None;
    for row in b[16..].chunks_exact(4 + GU * 4) {
        let key = u32::from_le_bytes(row[..4].try_into().ok()?);
        if key == 0 {
            continue;
        }
        let at = |i: usize| u16::from_le_bytes([row[4 + 2 * i], row[5 + 2 * i]]);
        if (0..GU).all(|i| live[i] == [at(i), at(GU + i) & 127]) {
            if matched.is_some() {
                return None;
            }
            let cells: Vec<Cell> = (0..GU).map(|i| [at(i), at(GU + i)]).collect();
            if !cells.iter().copied().all(valid) {
                return None;
            }
            matched = Some((key, cells));
        }
    }
    matched
}

pub fn import(slot: u32, live: &[Cell], legacy: Option<&[u8]>) -> Option<Record> {
    if slot >= 3 || live.len() != GU {
        return None;
    }
    let mut sections = BTreeMap::new();
    let mut cells = if let Some((key, cells)) = legacy.and_then(|b| legacy_match(live, b)) {
        sections.insert(LEGACY, key.to_le_bytes().to_vec());
        cells
    } else {
        // A legacy stack divisible by 128 can leave a retail ID with zero
        // packed quantity. Preserve the raw baseline, never guess the missing stock.
        let mut cells = live.to_vec();
        for c in &mut cells {
            if c[0] <= RETAIL && c[1] == 0 {
                *c = EMPTY;
            }
        }
        cells
    };
    if cells.iter().any(|&x| !valid(x)) {
        return None;
    }
    cells.truncate(extent(&cells));
    Some(Record {
        slot,
        cells,
        baseline: live.to_vec(),
        sections,
    })
}
