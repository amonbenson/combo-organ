//! The tone generator of the breadboard prototype: the tones C4, C5 and C6 and the two dummy
//! tones on GP16 to GP20, directly at audio frequency (no CD4013 dividers on the breadboard).
//! They follow the pitch CV on GP26 like the organ's notes, so the breadboard runs with a fixed
//! CV (mid scale, untuned) or with the control block prototype.

#![no_std]
#![no_main]

use defmt::{info, unwrap};
use embassy_executor::Spawner;
use embassy_rp::bind_interrupts;
use embassy_rp::clocks::clk_sys_freq;
use embassy_rp::peripherals::{PIO0, PIO1};
use embassy_rp::pio::InterruptHandler;
use embassy_time::Ticker;
use pico_tos::board::{self, breadboard, breadboard::TonePins};
use pico_tos_control::pitch::note_frequency;
use pico_tos_control::{NoteTable, PitchConfig, pitch_cv_factor};

use {defmt_rtt as _, panic_probe as _};

bind_interrupts!(struct Irqs {
    PIO0_IRQ_0 => InterruptHandler<PIO0>;
    PIO1_IRQ_0 => InterruptHandler<PIO1>;
});

#[unsafe(link_section = ".bi_entries")]
#[used]
pub static PICOTOOL_ENTRIES: [embassy_rp::binary_info::EntryAddr; 4] = [
    embassy_rp::binary_info::rp_program_name!(c"Breadboard tones"),
    embassy_rp::binary_info::rp_program_description!(
        c"Breadboard prototype: C4 C5 C6 and two dummy tones on GP16-GP20, following the pitch CV on GP26"
    ),
    embassy_rp::binary_info::rp_cargo_version!(),
    embassy_rp::binary_info::rp_program_build_attribute!(),
];

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let peripherals = embassy_rp::init(board::chip_config());

    // Compute the note table of the generated tones, C6 and G5.
    let pitch = PitchConfig::new(clk_sys_freq());
    let note_table = NoteTable::new(pitch, breadboard::GENERATED_MIDI_NUMBERS);

    // Start the tones at the untuned pitch.
    let tone_pins = TonePins {
        c4: peripherals.PIN_16,
        c5: peripherals.PIN_17,
        c6: peripherals.PIN_18,
        dummy_tone_1: peripherals.PIN_19,
        dummy_tone_2: peripherals.PIN_20,
    };
    let untuned_half_periods = note_table.half_periods(1.0);
    let mut tones = breadboard::tones(
        peripherals.PIO0,
        peripherals.PIO1,
        Irqs,
        tone_pins,
        &untuned_half_periods,
    );
    for (midi_number, half_period) in note_table
        .midi_numbers()
        .into_iter()
        .zip(untuned_half_periods)
    {
        info!(
            "MIDI note {}: half period {}, target {} Hz, output {} Hz",
            midi_number,
            half_period,
            note_frequency(midi_number, pitch.reference_frequency),
            pitch.frequency_of_half_period(half_period)
        );
    }

    // Set up the pitch CV input and light the LED.
    let mut pitch_cv_input = board::pitch_cv_input(peripherals.ADC, peripherals.PIN_26);
    let mut status_led = board::status_led(peripherals.PIN_25);
    status_led.set_high();

    // Follow the pitch CV once every tick period.
    let mut ticker = Ticker::every(board::TICK_PERIOD);
    loop {
        let pitch_cv_reading = unwrap!(pitch_cv_input.read());
        let half_periods = note_table.half_periods(pitch_cv_factor(pitch_cv_reading));
        tones.set_half_periods(&half_periods);

        ticker.next().await;
    }
}
