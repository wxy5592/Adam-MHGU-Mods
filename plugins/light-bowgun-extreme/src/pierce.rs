//! Stamped action sample for pierce 1, group four only. GU counts down
//! *after* the current round. FZ 811DCCA0 changes row on the accepted input,
//! before GU starts the next group. A packet may lead or trail the animation.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(u8)]
pub(crate) enum Tail {
    #[default]
    Unknown = 255, // No stamped sample (including older senders).
    Open = 64,   // Both remaining shots are undecided.
    Last = 65,   // Shot 17 is on the old row. Shot 18 is undecided.
    Closed = 66, // Neither shot switches row.
    One = 67,    // Only shot 18 switches.
    Two = 68,    // Shots 17 and 18 switch.
}

impl Tail {
    // The input window closes when GU queues the next launch, even if
    // the button was pressed after the preceding frame-4 event.
    pub(crate) fn queued(&mut self, phase: [u8; 3]) {
        match (*self, phase) {
            (Self::Open, [1, 1, 1]) => *self = Self::Last,
            (Self::Open | Self::Last, [1, 1, 0]) => *self = Self::Closed,
            _ => {}
        }
    }

    pub(crate) fn accepted(&mut self, left: u8) {
        match (*self, left) {
            (Self::Open, 2) => *self = Self::Two,
            (Self::Open | Self::Last, 1) => *self = Self::One,
            _ => {}
        }
    }

    // Samples are cumulative. Never reopen an expired window or replace
    // an accepted decision when an older packet arrives.
    pub(crate) fn receive(&mut self, value: u8) {
        let incoming = match value {
            64 => Self::Open,
            65 => Self::Last,
            66 => Self::Closed,
            67 => Self::One,
            68 => Self::Two,
            _ => return,
        };
        match (*self, incoming) {
            (Self::Unknown | Self::Open, _) | (Self::Last, Self::Closed | Self::One) => {
                *self = incoming
            }
            _ => {}
        }
    }

    pub(crate) fn pending(self, left: u8) -> bool {
        matches!((self, left), (Self::Open, 0 | 1) | (Self::Last, 0))
    }

    pub(crate) fn next_row(self, left: u8) -> bool {
        matches!((self, left), (Self::Two, 0 | 1) | (Self::One, 0))
    }
}

#[cfg(test)]
mod tests {
    use super::Tail::*;

    #[test]
    fn pierce_acceptance_applies_only_to_future_rounds() {
        for (accept, result) in [(2, Two), (1, One), (0, Closed)] {
            let mut owner = Open;
            for left in (0..=5).rev() {
                owner.queued([1, 1, left]);
                assert!(!owner.pending(left));
                assert_eq!(owner.next_row(left), left < accept);
                if left == accept && accept != 0 {
                    owner.accepted(left);
                }
            }
            assert_eq!(owner, result);
            let mut peer = Unknown;
            peer.receive(result as u8);
            for stale in 0..=255 {
                peer.receive(stale);
                assert_eq!(peer, result);
            }
            for left in 0..=5 {
                assert_eq!(peer.next_row(left), left < accept);
            }
        }
    }

    #[test]
    fn pierce_reordered_or_missing_samples() {
        let mut peer = Unknown;
        peer.receive(63);
        peer.receive(69);
        assert!(!peer.pending(1) && !peer.pending(0));
        peer.receive(Open as u8);
        assert!(!peer.pending(2) && peer.pending(1) && peer.pending(0));
        peer.receive(Last as u8);
        peer.receive(Open as u8);
        peer.receive(Two as u8);
        assert!(!peer.pending(1) && peer.pending(0));
        peer.receive(One as u8);
        assert!(!peer.pending(0) && peer.next_row(0));
    }
}
