//! Pitch CV: the master card's control block sums the tune potentiometer and the delayed
//! vibrato into one voltage on the Pico's ADC. Its reading is the fraction of the ADC
//! reference (0 to 1); mid scale is the untuned pitch, and the whole ADC range spans
//! [`PITCH_CV_SPAN`] cents. The voltage-to-pitch law is exponential, like a synthesizer's
//! 1 V/octave input, so the vibrato depth in cents does not depend on the tune setting.

use crate::pitch::cents_to_factor;

/// Pitch offset in cents across the whole ADC range, from 0 to the ADC reference.
pub const PITCH_CV_SPAN: f32 = 150.0;

/// The reading of the untuned pitch: the tune potentiometer centred, no vibrato.
pub const UNTUNED_READING: f32 = 0.5;

/// Pitch offset in cents for a pitch CV reading, -75 to +75 cents.
pub fn pitch_cv_cents(reading: f32) -> f32 {
    let clamped_reading = reading.clamp(0.0, 1.0);
    (clamped_reading - UNTUNED_READING) * PITCH_CV_SPAN
}

/// The pitch factor every note's frequency is multiplied by, for a pitch CV reading.
pub fn pitch_cv_factor(reading: f32) -> f32 {
    cents_to_factor(pitch_cv_cents(reading))
}
