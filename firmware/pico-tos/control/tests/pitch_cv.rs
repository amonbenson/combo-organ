use pico_tos_control::pitch_cv::{PITCH_CV_SPAN, UNTUNED_READING, pitch_cv_cents, pitch_cv_factor};

#[test]
fn mid_scale_is_the_untuned_pitch() {
    assert_eq!(pitch_cv_cents(UNTUNED_READING), 0.0);
    assert_eq!(pitch_cv_factor(UNTUNED_READING), 1.0);
}

#[test]
fn the_adc_range_spans_the_pitch_cv_span() {
    let lowest = pitch_cv_cents(0.0);
    let highest = pitch_cv_cents(1.0);

    assert!((highest - lowest - PITCH_CV_SPAN).abs() < 1e-3);
    assert!((highest - 75.0).abs() < 1e-3);
}

#[test]
fn readings_outside_the_adc_range_are_clamped() {
    assert_eq!(pitch_cv_cents(-0.2), pitch_cv_cents(0.0));
    assert_eq!(pitch_cv_cents(1.3), pitch_cv_cents(1.0));
}

#[test]
fn the_law_is_exponential() {
    let quarter_tone_reading = UNTUNED_READING + 50.0 / PITCH_CV_SPAN;

    let factor = pitch_cv_factor(quarter_tone_reading);

    assert!((factor - 2f32.powf(50.0 / 1200.0)).abs() < 1e-5);
}

#[test]
fn the_simulated_vibrato_matches_the_firmware_law() {
    // LTspice tb13: the full vibrato swings the pitch CV by about +/-0.37 V around 1.65 V.
    let vibrato_amplitude_volts = 0.3663;
    let reading = (1.65 + vibrato_amplitude_volts) / 3.3;

    let cents = pitch_cv_cents(reading);

    assert!((cents - 16.65).abs() < 0.1, "vibrato is {cents} cents");
}
