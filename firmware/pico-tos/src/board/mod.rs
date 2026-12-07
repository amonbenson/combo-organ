//! Wiring of the Raspberry Pi Pico 2 (or, for the breadboard, a Pico): which pin every note and signal is on. Every program
//! builds its drivers through here, so this module is the only place that knows the boards.
//! What the master card and the breadboard prototype share is here; their notes are in
//! `master_card` and `breadboard`.
//!
//! | Pins | Function                                                            |
//! |------|---------------------------------------------------------------------|
//! | GP25 | the Pico's LED, lit while the notes run                             |
//! | GP26 | pitch CV (ADC0) from the control block, 0 to 3.3 V, mid scale untuned |

pub mod breadboard;
#[cfg(feature = "rp2350")]
pub mod master_card;

use embassy_rp::Peri;
use embassy_rp::adc::{self, Adc, Blocking};
use embassy_rp::clocks::ClockConfig;
use embassy_rp::gpio::{Level, Output};
use embassy_rp::peripherals::{ADC, PIN_25, PIN_26};
use embassy_time::Duration;

use crate::hal::analog_input::AnalogInput;

/// The system clock: the 12 MHz crystal through the PLL. Every note's pitch is locked to it.
/// Each chip runs at its rated default clock.
#[cfg(feature = "rp2350")]
pub const SYSTEM_CLOCK_FREQUENCY: u32 = 150_000_000;
#[cfg(feature = "rp2040")]
pub const SYSTEM_CLOCK_FREQUENCY: u32 = 125_000_000;

/// Time between two ticks of the control loop.
pub const TICK_PERIOD: Duration = Duration::from_millis(1);

/// The ADC reference, the Pico's 3.3 V: a pitch CV reading of 1 is this voltage.
pub const ADC_REFERENCE_VOLTAGE: f32 = 3.3;

/// The chip configuration with the system clock at [`SYSTEM_CLOCK_FREQUENCY`].
pub fn chip_config() -> embassy_rp::config::Config {
    let clocks = ClockConfig::system_freq(SYSTEM_CLOCK_FREQUENCY)
        .expect("the PLL reaches the system clock frequency from the 12 MHz crystal");
    embassy_rp::config::Config::new(clocks)
}

/// The pitch CV input: the ADC and its one input.
pub struct PitchCvInput<'d> {
    adc: Adc<'d, Blocking>,
    input: AnalogInput<'d>,
}

impl<'d> PitchCvInput<'d> {
    /// The pitch CV reading, from 0 (ground) to 1 (the ADC reference).
    pub fn read(&mut self) -> Result<f32, adc::Error> {
        self.input.read(&mut self.adc)
    }
}

/// The pitch CV on GP26. The control block's tune divider is ratiometric to the Pico's 3.3 V,
/// which is also the ADC reference.
pub fn pitch_cv_input<'d>(adc: Peri<'d, ADC>, pin: Peri<'d, PIN_26>) -> PitchCvInput<'d> {
    PitchCvInput {
        adc: Adc::new_blocking(adc, adc::Config::default()),
        input: AnalogInput::new(pin),
    }
}

/// The Pico's LED on GP25, off at start.
pub fn status_led<'d>(pin: Peri<'d, PIN_25>) -> Output<'d> {
    Output::new(pin, Level::Low)
}
