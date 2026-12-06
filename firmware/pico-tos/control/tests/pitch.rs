use pico_tos_control::pitch::{
    NoteTable, PitchConfig, TOP_OCTAVE_MIDI_NUMBERS, cents_to_factor, note_frequency,
};

const SYSTEM_CLOCK_FREQUENCY: u32 = 150_000_000;

/// Half periods from the frequency plan in the design document, Section 5, C8 to B8.
const DESIGN_DOCUMENT_HALF_PERIODS: [u32; 12] = [
    17917, 16911, 15962, 15066, 14221, 13422, 12669, 11958, 11287, 10653, 10055, 9491,
];

fn cents_between(frequency: f32, reference_frequency: f32) -> f32 {
    1200.0 * (frequency / reference_frequency).log2()
}

#[test]
fn note_frequencies_are_equal_tempered_around_a440() {
    let a8_frequency = note_frequency(117, 440.0);
    let c8_frequency = note_frequency(108, 440.0);

    assert!((a8_frequency - 7040.0).abs() < 0.01);
    assert!((c8_frequency - 4186.009).abs() < 0.01);
}

#[test]
fn half_periods_match_the_design_document() {
    let note_table = NoteTable::top_octave(PitchConfig::new(SYSTEM_CLOCK_FREQUENCY));

    let half_periods = note_table.half_periods(1.0);

    assert_eq!(half_periods, DESIGN_DOCUMENT_HALF_PERIODS);
}

#[test]
fn quantization_error_stays_below_a_tenth_of_a_cent() {
    let config = PitchConfig::new(SYSTEM_CLOCK_FREQUENCY);
    let note_table = NoteTable::top_octave(config);

    let half_periods = note_table.half_periods(1.0);

    for (note, half_period) in half_periods.into_iter().enumerate() {
        let output_frequency = config.frequency_of_half_period(half_period);
        let target_frequency =
            note_frequency(TOP_OCTAVE_MIDI_NUMBERS[note], config.reference_frequency);
        let error = cents_between(output_frequency, target_frequency);
        assert!(error.abs() < 0.1, "note {note} is {error} cents off");
    }
}

#[test]
fn pitch_factor_raises_every_note() {
    let config = PitchConfig::new(SYSTEM_CLOCK_FREQUENCY);
    let note_table = NoteTable::top_octave(config);
    let pitch_factor = cents_to_factor(50.0);

    let half_periods = note_table.half_periods(pitch_factor);

    for (note, half_period) in half_periods.into_iter().enumerate() {
        let output_frequency = config.frequency_of_half_period(half_period);
        let untuned_frequency =
            note_frequency(TOP_OCTAVE_MIDI_NUMBERS[note], config.reference_frequency);
        let offset = cents_between(output_frequency, untuned_frequency);
        assert!(
            (offset - 50.0).abs() < 0.1,
            "note {note} is {offset} cents up"
        );
    }
}

#[test]
fn reference_frequency_moves_every_note() {
    let config = PitchConfig::new(SYSTEM_CLOCK_FREQUENCY).with_reference_frequency(442.0);
    let note_table = NoteTable::top_octave(config);

    let a8_half_period = note_table.half_periods(1.0)[9];
    let a8_frequency = config.frequency_of_half_period(a8_half_period);

    assert!((a8_frequency - 7072.0).abs() < 1.0);
}

#[test]
fn any_set_of_notes_gets_its_own_half_periods() {
    let config = PitchConfig::new(SYSTEM_CLOCK_FREQUENCY);
    let c6_and_g5 = NoteTable::new(config, [84, 79]);

    let half_periods = c6_and_g5.half_periods(1.0);

    let c6_frequency = config.frequency_of_half_period(half_periods[0]);
    let g5_frequency = config.frequency_of_half_period(half_periods[1]);
    assert!(cents_between(c6_frequency, 1046.502).abs() < 0.01);
    assert!(cents_between(g5_frequency, 783.991).abs() < 0.01);
}
