//! The top-octave synthesizer's control logic, independent of the hardware running it: every
//! tick it turns the pitch CV reading into one half period per note. Tune, vibrato, vibrato
//! delay and percussion are analog circuits on the master card; the pitch CV carries tune and
//! vibrato to the Pico. It knows no pins and no peripherals, so it is unit tested on the host.

#![no_std]

pub mod pitch;
pub mod pitch_cv;

pub use pitch::{NoteTable, PitchConfig, TOP_OCTAVE_MIDI_NUMBERS};
pub use pitch_cv::{pitch_cv_cents, pitch_cv_factor};

/// Notes the synthesizer generates: C8 to B8, one octave.
pub const NOTE_COUNT: usize = 12;
