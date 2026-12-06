//! A voltage on an ADC input, read as a fraction of the ADC reference from 0 to 1.

use embassy_rp::Peri;
use embassy_rp::adc::{self, Adc, AdcPin, Blocking, Channel};
use embassy_rp::gpio::Pull;

/// Conversions averaged into one reading, which lowers the ADC noise.
pub const OVERSAMPLING_COUNT: u32 = 8;

/// The largest value of the 12-bit ADC.
const ADC_FULL_SCALE: f32 = 4095.0;

pub struct AnalogInput<'d> {
    channel: Channel<'d>,
}

impl<'d> AnalogInput<'d> {
    pub fn new(pin: Peri<'d, impl AdcPin + 'd>) -> Self {
        Self {
            channel: Channel::new_pin(pin, Pull::None),
        }
    }

    /// The input voltage as a fraction of the ADC reference: 0 at ground, 1 at the reference.
    pub fn read(&mut self, adc: &mut Adc<'d, Blocking>) -> Result<f32, adc::Error> {
        let mut sum = 0;
        for _ in 0..OVERSAMPLING_COUNT {
            sum += adc.blocking_read(&mut self.channel)? as u32;
        }
        let average = sum as f32 / OVERSAMPLING_COUNT as f32;
        Ok(average / ADC_FULL_SCALE)
    }
}
