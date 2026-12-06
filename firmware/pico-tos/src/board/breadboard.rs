//! The breadboard prototype (hardware/kicad/organ): two keys, two drawbars and no CD4013
//! dividers. The Pico outputs the already divided tones itself, at 3.3 V, into the TL074
//! level shifters. Two note generators make the highest tone of each family; octave dividers
//! on the PIO derive the octaves below, so the octaves are in phase as on an octave card, and
//! all tones follow the pitch CV.
//!
//! | Pins | Function                                                        |
//! |------|-----------------------------------------------------------------|
//! | GP16 | tone C4, divider of C5                                          |
//! | GP17 | tone C5, divider of C6                                          |
//! | GP18 | tone C6, note generator                                         |
//! | GP19 | dummy tone 1 (C5, in phase), divider of C6, for the dummy loads |
//! | GP20 | dummy tone 2 (G5), note generator, for the dummy loads          |

use embassy_rp::Peri;
use embassy_rp::interrupt::typelevel::{Binding, PIO0_IRQ_0, PIO1_IRQ_0};
use embassy_rp::peripherals::{PIN_16, PIN_17, PIN_18, PIN_19, PIN_20, PIO0, PIO1};
use embassy_rp::pio::{Common, InterruptHandler, Pio};

use crate::hal::note_generator::{self, NoteGenerator};
use crate::hal::octave_divider::{self, OctaveDivider};

/// MIDI note numbers of the tones the note generators make: C6, and G5 for dummy tone 2.
pub const GENERATED_MIDI_NUMBERS: [u8; GENERATED_TONE_COUNT] = [84, 79];

/// Tones made by a note generator; the others come from octave dividers.
pub const GENERATED_TONE_COUNT: usize = 2;

/// The interrupt bindings the two PIO blocks need, as for the master card.
pub trait ToneInterrupts:
    Binding<PIO0_IRQ_0, InterruptHandler<PIO0>> + Binding<PIO1_IRQ_0, InterruptHandler<PIO1>> + Copy
{
}

impl<T> ToneInterrupts for T where
    T: Binding<PIO0_IRQ_0, InterruptHandler<PIO0>>
        + Binding<PIO1_IRQ_0, InterruptHandler<PIO1>>
        + Copy
{
}

/// The tones' pins, GP16 to GP20.
pub struct TonePins<'d> {
    pub c4: Peri<'d, PIN_16>,
    pub c5: Peri<'d, PIN_17>,
    pub c6: Peri<'d, PIN_18>,
    pub dummy_tone_1: Peri<'d, PIN_19>,
    pub dummy_tone_2: Peri<'d, PIN_20>,
}

/// Every tone of the breadboard: C6 and dummy tone 2 on note generators, C5, C4 and dummy
/// tone 1 on octave dividers.
pub struct Tones<'d> {
    // Dropping `Common` or a state machine hands the pins back to the GPIO function, so the
    // tones keep all of them alive.
    _common_0: Common<'d, PIO0>,
    _common_1: Common<'d, PIO1>,
    c6: NoteGenerator<'d, PIO0, 0>,
    _c5: OctaveDivider<'d, PIO0, 1>,
    _c4: OctaveDivider<'d, PIO0, 2>,
    _dummy_tone_1: OctaveDivider<'d, PIO0, 3>,
    dummy_tone_2: NoteGenerator<'d, PIO1, 0>,
}

impl<'d> Tones<'d> {
    /// Queues new half periods for C6 and dummy tone 2, in the order of
    /// [`GENERATED_MIDI_NUMBERS`]; the divided tones follow.
    pub fn set_half_periods(&mut self, half_periods: &[u32; GENERATED_TONE_COUNT]) {
        self.c6.set_half_period(half_periods[0]);
        self.dummy_tone_2.set_half_period(half_periods[1]);
    }
}

/// Starts every tone, the note generators at the given half periods.
pub fn tones<'d>(
    pio0: Peri<'d, PIO0>,
    pio1: Peri<'d, PIO1>,
    irqs: impl ToneInterrupts,
    pins: TonePins<'d>,
    half_periods: &[u32; GENERATED_TONE_COUNT],
) -> Tones<'d> {
    // Load the programs and hand the pins to the PIO blocks.
    let Pio {
        common: mut common_0,
        sm0: sm0_0,
        sm1: sm1_0,
        sm2: sm2_0,
        sm3: sm3_0,
        ..
    } = Pio::new(pio0, irqs);
    let Pio {
        common: mut common_1,
        sm0: sm0_1,
        ..
    } = Pio::new(pio1, irqs);
    let note_generator_program_0 = note_generator::load_program(&mut common_0);
    let note_generator_program_1 = note_generator::load_program(&mut common_1);
    let octave_divider_program = octave_divider::load_program(&mut common_0);
    let c4 = common_0.make_pio_pin(pins.c4);
    let c5 = common_0.make_pio_pin(pins.c5);
    let c6 = common_0.make_pio_pin(pins.c6);
    let dummy_tone_1 = common_0.make_pio_pin(pins.dummy_tone_1);
    let dummy_tone_2 = common_1.make_pio_pin(pins.dummy_tone_2);

    // Start the dividers before C6, so that the first C6 edge already reaches them.
    let program = &octave_divider_program;
    let c5_divider = OctaveDivider::start(sm1_0, program, &c6, &c5);
    let c4_divider = OctaveDivider::start(sm2_0, program, &c5, &c4);
    let dummy_tone_1_divider = OctaveDivider::start(sm3_0, program, &c6, &dummy_tone_1);

    // Start the note generators.
    let c6_generator = NoteGenerator::start(sm0_0, &note_generator_program_0, &c6, half_periods[0]);
    let dummy_tone_2_generator = NoteGenerator::start(
        sm0_1,
        &note_generator_program_1,
        &dummy_tone_2,
        half_periods[1],
    );

    Tones {
        _common_0: common_0,
        _common_1: common_1,
        c6: c6_generator,
        _c5: c5_divider,
        _c4: c4_divider,
        _dummy_tone_1: dummy_tone_1_divider,
        dummy_tone_2: dummy_tone_2_generator,
    }
}
