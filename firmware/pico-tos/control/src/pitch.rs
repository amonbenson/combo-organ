//! Pitch: from a note's frequency to the half period its state machine counts.
//!
//! A note generator holds its output level for one half period of system clock cycles, so a
//! note sounds at `system_clock_frequency / (2 * half_period)`.

use libm::{exp2f, roundf};

use crate::NOTE_COUNT;

/// MIDI note numbers of the top octave the organ's TOS generates, C8 to B8.
pub const TOP_OCTAVE_MIDI_NUMBERS: [u8; NOTE_COUNT] =
    [108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119];

/// MIDI note number of A4, the note the reference frequency names.
pub const REFERENCE_MIDI_NUMBER: u8 = 69;

/// Frequency of A4 in Hz at the untuned pitch.
pub const DEFAULT_REFERENCE_FREQUENCY: f32 = 440.0;

const SEMITONES_PER_OCTAVE: f32 = 12.0;
const CENTS_PER_OCTAVE: f32 = 1200.0;

/// The factor a pitch offset in cents multiplies every frequency by.
pub fn cents_to_factor(cents: f32) -> f32 {
    exp2f(cents / CENTS_PER_OCTAVE)
}

/// Frequency of a MIDI note in Hz, equal tempered around the reference frequency.
pub fn note_frequency(midi_number: u8, reference_frequency: f32) -> f32 {
    let semitones_from_reference = midi_number as f32 - REFERENCE_MIDI_NUMBER as f32;
    let octaves_from_reference = semitones_from_reference / SEMITONES_PER_OCTAVE;
    reference_frequency * exp2f(octaves_from_reference)
}

#[derive(Clone, Copy, Debug, PartialEq)]
#[cfg_attr(feature = "defmt", derive(defmt::Format))]
pub struct PitchConfig {
    /// Clock the note generators count, in Hz.
    pub system_clock_frequency: f32,
    /// Frequency of A4 in Hz.
    pub reference_frequency: f32,
}

impl PitchConfig {
    pub fn new(system_clock_frequency: u32) -> Self {
        Self {
            system_clock_frequency: system_clock_frequency as f32,
            reference_frequency: DEFAULT_REFERENCE_FREQUENCY,
        }
    }

    pub fn with_reference_frequency(self, reference_frequency: f32) -> Self {
        Self {
            reference_frequency,
            ..self
        }
    }

    /// The frequency in Hz a note generator sounds at when it counts this half period.
    pub fn frequency_of_half_period(&self, half_period: u32) -> f32 {
        let period = 2.0 * half_period as f32;
        self.system_clock_frequency / period
    }
}

/// The half periods of a set of notes at a pitch factor of 1, kept unrounded so that the
/// pitch factor is applied before the half period is quantized to whole clock cycles.
#[derive(Clone, Copy, Debug)]
pub struct NoteTable<const N: usize> {
    config: PitchConfig,
    midi_numbers: [u8; N],
    unrounded_half_periods: [f32; N],
}

impl NoteTable<NOTE_COUNT> {
    /// The organ's top octave, C8 to B8.
    pub fn top_octave(config: PitchConfig) -> Self {
        Self::new(config, TOP_OCTAVE_MIDI_NUMBERS)
    }
}

impl<const N: usize> NoteTable<N> {
    pub fn new(config: PitchConfig, midi_numbers: [u8; N]) -> Self {
        let unrounded_half_periods = midi_numbers.map(|midi_number| {
            let frequency = note_frequency(midi_number, config.reference_frequency);
            config.system_clock_frequency / (2.0 * frequency)
        });
        Self {
            config,
            midi_numbers,
            unrounded_half_periods,
        }
    }

    pub fn config(&self) -> PitchConfig {
        self.config
    }

    pub fn midi_numbers(&self) -> [u8; N] {
        self.midi_numbers
    }

    /// Every note's half period with every frequency multiplied by `pitch_factor`, rounded to
    /// the nearest whole clock cycle.
    pub fn half_periods(&self, pitch_factor: f32) -> [u32; N] {
        self.unrounded_half_periods.map(|unrounded_half_period| {
            let scaled_half_period = unrounded_half_period / pitch_factor;
            roundf(scaled_half_period) as u32
        })
    }
}
