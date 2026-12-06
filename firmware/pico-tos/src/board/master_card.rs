//! The TOS on the master card: twelve notes C8 to B8 to the CD40109B level shifters, which
//! feed the dividers on the octave cards.
//!
//! | Pins     | Function                                  |
//! |----------|-------------------------------------------|
//! | GP0-GP11 | notes C8 to B8, to the CD40109B level shifters |

use embassy_rp::Peri;
use embassy_rp::interrupt::typelevel::{Binding, PIO0_IRQ_0, PIO1_IRQ_0, PIO2_IRQ_0};
use embassy_rp::peripherals::{
    PIN_0, PIN_1, PIN_2, PIN_3, PIN_4, PIN_5, PIN_6, PIN_7, PIN_8, PIN_9, PIN_10, PIN_11, PIO0,
    PIO1, PIO2,
};
use embassy_rp::pio::InterruptHandler;
use pico_tos_control::NOTE_COUNT;

use crate::hal::note_generator::{NoteGeneratorBlock, NoteGenerators, block_half_periods};

/// The interrupt bindings the three PIO blocks need: the note generators use none of their
/// interrupts, but `Pio::new` asks for the handlers.
pub trait NoteGeneratorInterrupts:
    Binding<PIO0_IRQ_0, InterruptHandler<PIO0>>
    + Binding<PIO1_IRQ_0, InterruptHandler<PIO1>>
    + Binding<PIO2_IRQ_0, InterruptHandler<PIO2>>
    + Copy
{
}

impl<T> NoteGeneratorInterrupts for T where
    T: Binding<PIO0_IRQ_0, InterruptHandler<PIO0>>
        + Binding<PIO1_IRQ_0, InterruptHandler<PIO1>>
        + Binding<PIO2_IRQ_0, InterruptHandler<PIO2>>
        + Copy
{
}

/// The twelve notes' pins, C8 on GP0 to B8 on GP11.
pub struct NotePins<'d> {
    pub c8: Peri<'d, PIN_0>,
    pub c_sharp_8: Peri<'d, PIN_1>,
    pub d8: Peri<'d, PIN_2>,
    pub d_sharp_8: Peri<'d, PIN_3>,
    pub e8: Peri<'d, PIN_4>,
    pub f8: Peri<'d, PIN_5>,
    pub f_sharp_8: Peri<'d, PIN_6>,
    pub g8: Peri<'d, PIN_7>,
    pub g_sharp_8: Peri<'d, PIN_8>,
    pub a8: Peri<'d, PIN_9>,
    pub a_sharp_8: Peri<'d, PIN_10>,
    pub b8: Peri<'d, PIN_11>,
}

/// Starts every note generator at the given half periods.
pub fn note_generators<'d>(
    pio0: Peri<'d, PIO0>,
    pio1: Peri<'d, PIO1>,
    pio2: Peri<'d, PIO2>,
    irqs: impl NoteGeneratorInterrupts,
    pins: NotePins<'d>,
    half_periods: &[u32; NOTE_COUNT],
) -> NoteGenerators<'d> {
    let block_0_pins = (pins.c8, pins.c_sharp_8, pins.d8, pins.d_sharp_8);
    let block_1_pins = (pins.e8, pins.f8, pins.f_sharp_8, pins.g8);
    let block_2_pins = (pins.g_sharp_8, pins.a8, pins.a_sharp_8, pins.b8);

    let block_0_half_periods = block_half_periods(half_periods, 0);
    let block_1_half_periods = block_half_periods(half_periods, 1);
    let block_2_half_periods = block_half_periods(half_periods, 2);

    let block_0 = NoteGeneratorBlock::new(pio0, irqs, block_0_pins, block_0_half_periods);
    let block_1 = NoteGeneratorBlock::new(pio1, irqs, block_1_pins, block_1_half_periods);
    let block_2 = NoteGeneratorBlock::new(pio2, irqs, block_2_pins, block_2_half_periods);

    NoteGenerators::new(block_0, block_1, block_2)
}
