//! Bench test of the note generators: every note at its untuned pitch, ignoring the pitch
//! CV. Logs every note's half period and frequency for comparison
//! with a frequency counter.

#![no_std]
#![no_main]

use defmt::info;
use embassy_executor::Spawner;
use embassy_rp::bind_interrupts;
use embassy_rp::clocks::clk_sys_freq;
use embassy_rp::peripherals::{PIO0, PIO1, PIO2};
use embassy_rp::pio::InterruptHandler;
use embassy_time::Timer;
use pico_tos::board::{self, master_card, master_card::NotePins};
use pico_tos_control::pitch::note_frequency;
use pico_tos_control::{NoteTable, PitchConfig};

use {defmt_rtt as _, panic_probe as _};

bind_interrupts!(struct Irqs {
    PIO0_IRQ_0 => InterruptHandler<PIO0>;
    PIO1_IRQ_0 => InterruptHandler<PIO1>;
    PIO2_IRQ_0 => InterruptHandler<PIO2>;
});

#[unsafe(link_section = ".bi_entries")]
#[used]
pub static PICOTOOL_ENTRIES: [embassy_rp::binary_info::EntryAddr; 4] = [
    embassy_rp::binary_info::rp_program_name!(c"Fixed pitch"),
    embassy_rp::binary_info::rp_program_description!(
        c"Every TOS note at its untuned pitch, for a frequency counter"
    ),
    embassy_rp::binary_info::rp_cargo_version!(),
    embassy_rp::binary_info::rp_program_build_attribute!(),
];

const NOTE_NAMES: [&str; 12] = [
    "C8", "C#8", "D8", "D#8", "E8", "F8", "F#8", "G8", "G#8", "A8", "A#8", "B8",
];

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let peripherals = embassy_rp::init(board::chip_config());

    // Compute every note's untuned half period.
    let pitch = PitchConfig::new(clk_sys_freq());
    let note_table = NoteTable::top_octave(pitch);
    let half_periods = note_table.half_periods(1.0);

    // Start the notes; nothing changes them afterwards.
    let note_pins = NotePins {
        c8: peripherals.PIN_0,
        c_sharp_8: peripherals.PIN_1,
        d8: peripherals.PIN_2,
        d_sharp_8: peripherals.PIN_3,
        e8: peripherals.PIN_4,
        f8: peripherals.PIN_5,
        f_sharp_8: peripherals.PIN_6,
        g8: peripherals.PIN_7,
        g_sharp_8: peripherals.PIN_8,
        a8: peripherals.PIN_9,
        a_sharp_8: peripherals.PIN_10,
        b8: peripherals.PIN_11,
    };
    let _note_generators = master_card::note_generators(
        peripherals.PIO0,
        peripherals.PIO1,
        peripherals.PIO2,
        Irqs,
        note_pins,
        &half_periods,
    );

    // Log the frequency plan, as in the design document.
    let midi_numbers = note_table.midi_numbers();
    for (note, half_period) in half_periods.into_iter().enumerate() {
        let target_frequency = note_frequency(midi_numbers[note], pitch.reference_frequency);
        let output_frequency = pitch.frequency_of_half_period(half_period);
        info!(
            "{} on GP{}: half period {}, target {} Hz, output {} Hz",
            NOTE_NAMES[note], note, half_period, target_frequency, output_frequency
        );
    }

    loop {
        Timer::after_secs(1).await;
    }
}
