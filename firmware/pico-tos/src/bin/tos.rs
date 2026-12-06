//! The top-octave synthesizer: twelve notes C8 to B8 that follow the pitch CV, updated once
//! every tick. Tune, vibrato, vibrato delay and percussion are analog circuits on the master
//! card; tune and vibrato arrive here through the pitch CV.

#![no_std]
#![no_main]

use defmt::{info, unwrap};
use embassy_executor::Spawner;
use embassy_rp::bind_interrupts;
use embassy_rp::clocks::clk_sys_freq;
use embassy_rp::peripherals::{PIO0, PIO1, PIO2};
use embassy_rp::pio::InterruptHandler;
use embassy_time::Ticker;
use pico_tos::board::{self, master_card, master_card::NotePins};
use pico_tos_control::{NoteTable, PitchConfig, pitch_cv_factor};

use {defmt_rtt as _, panic_probe as _};

bind_interrupts!(struct Irqs {
    PIO0_IRQ_0 => InterruptHandler<PIO0>;
    PIO1_IRQ_0 => InterruptHandler<PIO1>;
    PIO2_IRQ_0 => InterruptHandler<PIO2>;
});

#[unsafe(link_section = ".bi_entries")]
#[used]
pub static PICOTOOL_ENTRIES: [embassy_rp::binary_info::EntryAddr; 4] = [
    embassy_rp::binary_info::rp_program_name!(c"Pico TOS"),
    embassy_rp::binary_info::rp_program_description!(
        c"Top-octave synthesizer of the divider organ: notes C8 to B8 following the pitch CV on GP26"
    ),
    embassy_rp::binary_info::rp_cargo_version!(),
    embassy_rp::binary_info::rp_program_build_attribute!(),
];

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let peripherals = embassy_rp::init(board::chip_config());

    // Compute the note table for the clock the note generators actually count.
    let system_clock_frequency = clk_sys_freq();
    defmt::assert_eq!(system_clock_frequency, board::SYSTEM_CLOCK_FREQUENCY);
    let note_table = NoteTable::top_octave(PitchConfig::new(system_clock_frequency));

    // Start the notes at the untuned pitch, so they sound before the first tick.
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
    let untuned_half_periods = note_table.half_periods(1.0);
    let mut note_generators = master_card::note_generators(
        peripherals.PIO0,
        peripherals.PIO1,
        peripherals.PIO2,
        Irqs,
        note_pins,
        &untuned_half_periods,
    );
    info!(
        "Notes started at {} Hz system clock",
        system_clock_frequency
    );

    // Set up the pitch CV input and light the LED.
    let mut pitch_cv_input = board::pitch_cv_input(peripherals.ADC, peripherals.PIN_26);
    let mut status_led = board::status_led(peripherals.PIN_25);
    status_led.set_high();

    // Follow the pitch CV once every tick period.
    let mut ticker = Ticker::every(board::TICK_PERIOD);
    loop {
        let pitch_cv_reading = unwrap!(pitch_cv_input.read());
        let half_periods = note_table.half_periods(pitch_cv_factor(pitch_cv_reading));
        note_generators.set_half_periods(&half_periods);

        ticker.next().await;
    }
}
