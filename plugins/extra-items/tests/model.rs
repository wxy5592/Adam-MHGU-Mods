extern crate alloc;
#[path = "../src/vault/model.rs"]
mod model;
use model::*;
#[test]
fn million() {
    let mut c = vec![[1, CAP]; MAX];
    assert_eq!(pages(&c), 10_000);
    assert_eq!(total(&c, 1), 9_999_000_000);
    assert_eq!(add(&mut c, 2, 1), None);
    c[MAX - 1] = [1, 9998];
    assert_eq!(add(&mut c, 1, 2), None);
    assert_eq!(c[MAX - 1], [1, 9998]);
    assert_eq!(add(&mut c, 1, 1), Some((MAX - 1, true)));
    assert_eq!(room(&c, 1), 0);
    let mut r = Record {
        baseline: project(&c, 2300),
        cells: c,
        ..Record::default()
    };
    r.sections.insert(PAIR, vec![1; 28]);
    assert_eq!(Record::decode(&r.encode(), 0).unwrap(), r);
}
#[test]
fn import_and_placement() {
    let mut live = vec![EMPTY; GU];
    live[200] = [30000, 23];
    live[2] = [7, 99];
    live[1] = [7, 2];
    let r = import(2, &live, None).unwrap();
    assert_eq!(pages(&r.cells), 3);
    assert_eq!(pages(&[]), 1);
    assert_eq!(sorted(&r.cells, |i| i), vec![[7, 101], [30000, 23]]);
    let mut b = r.encode();
    assert!(Record::decode(&b, 0).is_none());
    b[30] ^= 1;
    assert!(Record::decode(&b, 2).is_none());
    assert_eq!(import(2, &live, Some(&b)), Some(r));
}
#[test]
fn legacy_requires_unique_valid_match() {
    let mut live = vec![EMPTY; GU];
    live[0] = [9, 0];
    live[200] = [11, 7];
    let native = import(1, &live, None).unwrap();
    assert_eq!(native.cells[0], EMPTY);
    assert_eq!(native.cells[200], [11, 7]);
    assert_eq!(native.baseline, live);
    assert_eq!(Record::decode(&native.encode(), 1), Some(native.clone()));
    let mut old = vec![0u8; LEGACY_SIZE];
    old[..12].copy_from_slice(b"IBX2\x03\0\0\0\xfc\x08\0\0");
    old[16] = 1;
    old[20] = 9;
    old[20 + 400] = 11;
    old[20 + 2 * GU] = 128;
    old[20 + 2 * GU + 400] = 135;
    let matched = import(1, &live, Some(&old)).unwrap();
    assert_eq!(matched.cells[0], [9, 128]);
    assert_eq!(matched.cells[200], [11, 135]);
    assert!(matched.sections.contains_key(&LEGACY));
    old.copy_within(16..9220, 9220);
    old[9220] = 2;
    assert_eq!(import(1, &live, Some(&old)), Some(native.clone()));
    old[9220] = 0;
    old[20 + 2 * GU..22 + 2 * GU].copy_from_slice(&10240u16.to_le_bytes());
    assert_eq!(import(1, &live, Some(&old)), Some(native));
    assert!(import(3, &live, Some(&old)).is_none());
    live[0] = [u16::MAX, 1];
    assert!(import(1, &live, Some(&old)).is_none());
}
#[test]
fn projection() {
    let mut r = Record {
        cells: vec![[9, 9999], [10, 20], [22000, 555], [2, 11]],
        ..Record::default()
    };
    let mut gu = project(&r.cells, 1000);
    assert_eq!(&gu[..3], &[[9, 99], [10, 20], [2, 11]]);
    assert_eq!(total(&gu, 22000), 0);
    r.baseline = gu.clone();
    gu[0] = [9, 49];
    gu[1000] = [11, 99];
    assert!(r.reconcile(&gu));
    assert!(r.reconcile(&gu));
    assert_eq!(total(&r.cells, 9), 9949);
    assert_eq!(total(&r.cells, 11), 99);
    assert_eq!(total(&r.cells, 22000), 555);
    let saved = r.cells.clone();
    assert!(!debit(&mut r.cells, 10, 21));
    assert_eq!(saved, r.cells);
}
