//! Standalone stress replay of the exact sender used by the plugin.
//! Run via peer_stress.py. No third-party data or game process needed.
#[path = "../src/skills/events/party/visuals/wire.rs"]
mod wire;
use wire::{Frame, GROUPS, LEGACY, MASK, Sequence, TAG, Tx};

fn main() {
    let mut seq = Sequence::new();
    for n in 0..100_000u32 {
        let v = (n & 63) as u16;
        assert!(seq.accept(v));
        assert!(!seq.accept(v));
        assert!(!seq.accept(v.wrapping_sub(1) & 63));
        seq.advance(1.);
    }
    seq.advance(180.);
    assert!(seq.accept(31));
    for e in 1..=1023 {
        for joint in [false, true] {
            for v in [0, 1, 4095] {
                let f = Frame::pulse(e, joint, v).unwrap();
                assert_eq!(f.kind, if joint { 1 } else { 2 });
                assert_eq!(f.tag, TAG);
                assert_eq!(f.data >> 12, e as u32);
                assert_eq!(f.data & 4095, v as u32);
                assert_eq!(f.data & !MASK, 0);
            }
        }
    }
    assert!(Frame::pulse(0, false, 0).is_none());
    assert!(Frame::pulse(1024, true, 0).is_none());
    assert!(Frame::pulse(42, true, 4096).is_none());
    let root = [15., -33., 270.];
    for code in 1..=67 {
        for p in [[-402., 121., -102.], [3001., -3456., 1234.]] {
            let f = Frame::point(code, root, p).unwrap();
            assert_eq!(f.data & !MASK, 0);
            if code <= 3 {
                assert_eq!((f.tag, f.kind), (LEGACY, code as u16));
            } else {
                assert_eq!((f.tag, f.kind, f.data >> 16), (TAG, 3, (code - 4) as u32));
            }
            let tolerance = match (code <= 3, p[0] > 0.) {
                (true, false) => 6.,
                (true, true) => 48.,
                (false, false) => 24.,
                _ => 192.,
            };
            for (a, b) in p.iter().zip(f.position(root)) {
                assert!((a - b).abs() <= tolerance);
            }
        }
    }
    for code in [0, 1, 3, 68, 255] {
        assert!(Frame::point(code, root, [f32::NAN; 3]).is_none());
        assert!(Frame::point(code, root, [9000.; 3]).is_none());
    }

    let empty = [0u16; GROUPS];
    let mut tx = Tx::new();
    for i in 0..8 {
        tx.push(Frame::pulse(2, true, i).unwrap());
    }
    tx.advance(11.);
    tx.push(Frame::pulse(2, true, 3).unwrap());
    tx.advance(2.);
    assert_eq!(tx.next(&empty), Frame::pulse(2, true, 3));
    assert_eq!(tx.next(&empty), None);

    // Flood every frame with 1000 callbacks while all 256 registered slots
    // continuously change. A persistent group must get a turn within 256 frames.
    let mut counts = [0usize; GROUPS];
    let mut last = [0; GROUPS];
    let mut widest = 0;
    let mut sent = 0;
    let mut pulses = 0;
    let mut states = [0u16; GROUPS];
    for frame in 1..=10_000 {
        for i in 0..1000 {
            let f = Frame::point(1 + (i % 67) as u8, root, [i as f32, 0., 0.]).unwrap();
            tx.push(f);
        }
        for (i, stage) in states.iter_mut().enumerate() {
            *stage = 0x5555 * (1 + ((frame + i) % 3) as u16);
        }
        tx.advance(1.);
        let mut burst = 0;
        while let Some(f) = tx.next(&states) {
            burst += 1;
            sent += 1;
            assert!(burst <= 2 && sent <= 2 + frame / 4);
            if f.kind == 0 {
                let group = ((f.data >> 16) & 31) as usize;
                assert_eq!(f.data as u16, states[group]);
                counts[group] += 1;
                widest = widest.max(frame - last[group]);
                last[group] = frame;
            } else {
                pulses += 1;
            }
        }
    }
    assert!(pulses > 1200 && counts.iter().all(|&n| n >= 38) && widest <= 256);
    println!(
        "10,000,000 inputs / 10,000 frames: {sent} packets, {pulses} spatial, max state gap {widest} frames"
    );
    // Switching all 256 skills off must flush the latest 32 zero groups.
    let mut stopped = [false; GROUPS];
    for _ in 0..160 {
        tx.advance(1.);
        while let Some(f) = tx.next(&empty) {
            if f.kind == 0 {
                assert_eq!(f.data as u16, 0);
                stopped[((f.data >> 16) & 31) as usize] = true;
            }
        }
    }
    assert!(stopped.iter().all(|&x| x));
    for _ in 0..1000 {
        tx.advance(1.);
        assert_eq!(tx.next(&empty), None);
    }
    // Stationary eight skills occupy one batch. At 60 Hz over 60 seconds
    // they used to need 8 * 120 periodic emissions, without initial rises.
    let mut tx = Tx::new();
    states.fill(0);
    states[0] = 0xffff;
    let mut n = 0;
    for _ in 0..3600 {
        tx.advance(1.);
        while let Some(f) = tx.next(&states) {
            assert_eq!(f.data >> 21, u32::from(n == 0));
            n += 1;
        }
    }
    assert_eq!(n, 40);
    println!(
        "8 co-located states: 40 packets over 3600 frames. Wrap, stop, idle, expiry and selectors passed"
    );
}
