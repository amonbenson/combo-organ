//! Drivers for the RP2350's (and RP2040's) peripherals. They know the chip, not the board: which pin a note
//! or the pitch CV is on is decided in `board`.

pub mod analog_input;
pub mod note_generator;
pub mod octave_divider;
