//! Bench test of the control block: logs the pitch CV ten times a second as a voltage and as
//! the pitch offset the firmware makes of it, with no notes. Turn the tune and vibrato
//! potentiometers and press keys to watch the vibrato delay.

#![no_std]
#![no_main]

use defmt::{info, unwrap};
use embassy_executor::Spawner;
use embassy_time::{Duration, Ticker};
use pico_tos::board;
use pico_tos_control::pitch_cv_cents;

use {defmt_rtt as _, panic_probe as _};

#[unsafe(link_section = ".bi_entries")]
#[used]
pub static PICOTOOL_ENTRIES: [embassy_rp::binary_info::EntryAddr; 4] = [
    embassy_rp::binary_info::rp_program_name!(c"Pitch CV monitor"),
    embassy_rp::binary_info::rp_program_description!(
        c"Logs the pitch CV on GP26 as a voltage and in cents; no notes"
    ),
    embassy_rp::binary_info::rp_cargo_version!(),
    embassy_rp::binary_info::rp_program_build_attribute!(),
];

/// Time between two log lines.
const LOG_PERIOD: Duration = Duration::from_millis(100);

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let peripherals = embassy_rp::init(board::chip_config());

    let mut pitch_cv_input = board::pitch_cv_input(peripherals.ADC, peripherals.PIN_26);
    let mut status_led = board::status_led(peripherals.PIN_25);

    let mut ticker = Ticker::every(LOG_PERIOD);
    loop {
        let pitch_cv_reading = unwrap!(pitch_cv_input.read());
        let pitch_cv_voltage = pitch_cv_reading * board::ADC_REFERENCE_VOLTAGE;
        info!(
            "pitch CV {} V, {} cents",
            pitch_cv_voltage,
            pitch_cv_cents(pitch_cv_reading)
        );
        status_led.toggle();

        ticker.next().await;
    }
}
