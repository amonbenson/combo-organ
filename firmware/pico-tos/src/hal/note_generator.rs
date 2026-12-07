//! Note generators: one PIO state machine per note, each a square wave with an exact 50 %
//! duty cycle. A state machine holds its pin high for one half period, low for one half
//! period, and repeats. It takes a new half period from its TX FIFO at every rising edge, so a
//! change never cuts a period short.

use embassy_rp::Peri;
use embassy_rp::interrupt::typelevel::Binding;
#[cfg(feature = "rp2350")]
use embassy_rp::peripherals::{PIO0, PIO1, PIO2};
use embassy_rp::pio::{
    Common, Config, Direction, Instance, InterruptHandler, LoadedProgram, Pin, Pio, PioPin,
    StateMachine,
};
use pico_tos_control::NOTE_COUNT;

/// One note per state machine, four state machines per PIO block.
pub const NOTES_PER_BLOCK: usize = 4;

/// Cycles of each half period the program spends outside its counting loop.
const HALF_PERIOD_OVERHEAD_CYCLES: u32 = 5;

/// The shortest half period the program can generate.
pub const MINIMUM_HALF_PERIOD: u32 = HALF_PERIOD_OVERHEAD_CYCLES + 1;

/// The loop count a state machine needs for a half period.
fn loop_count(half_period: u32) -> u32 {
    half_period.max(MINIMUM_HALF_PERIOD) - HALF_PERIOD_OVERHEAD_CYCLES
}

/// Loads the note generator program into a PIO block.
///
/// Both half periods take `loop count + 5` cycles: the high half is the `set`, the loop
/// and the three-cycle `mov`; the low half is the `set`, the loop and the three instructions
/// at the top. `pull noblock` copies X back into OSR while the FIFO is empty, so a state
/// machine keeps its half period until the next one arrives.
pub fn load_program<'d, P: Instance>(common: &mut Common<'d, P>) -> LoadedProgram<'d, P> {
    let program = pio::pio_asm!(
        ".wrap_target",
        "    pull noblock",
        "    mov x, osr",
        "    mov y, x",
        "    set pins, 1",
        "high:",
        "    jmp y-- high",
        "    mov y, x [2]",
        "    set pins, 0",
        "low:",
        "    jmp y-- low",
        ".wrap",
    );
    common.load_program(&program.program)
}

/// One note generator: a state machine running the note generator program on its pin.
pub struct NoteGenerator<'d, P: Instance, const SM: usize> {
    state_machine: StateMachine<'d, P, SM>,
}

impl<'d, P: Instance, const SM: usize> NoteGenerator<'d, P, SM> {
    /// Sets up the state machine on its pin, gives it its first half period and starts it.
    pub fn start(
        mut state_machine: StateMachine<'d, P, SM>,
        program: &LoadedProgram<'d, P>,
        pin: &Pin<'d, P>,
        half_period: u32,
    ) -> Self {
        // Drive the pin as an output.
        state_machine.set_pin_dirs(Direction::Out, &[pin]);

        // Count system clock cycles, one per instruction.
        let mut config = Config::default();
        config.use_program(program, &[]);
        config.set_set_pins(&[pin]);
        state_machine.set_config(&config);

        // Queue the first half period before starting, since X is still zero.
        state_machine.tx().push(loop_count(half_period));
        state_machine.set_enable(true);
        Self { state_machine }
    }

    /// Queues a new half period. The state machine empties its FIFO at every rising edge, far
    /// more often than a tick, so the FIFO is never full.
    pub fn set_half_period(&mut self, half_period: u32) {
        let was_queued = self.state_machine.tx().try_push(loop_count(half_period));
        defmt::debug_assert!(was_queued, "note generator FIFO is full");
    }
}

/// The four note generators of one PIO block.
pub struct NoteGeneratorBlock<'d, P: Instance> {
    // Dropping `Common` hands the pins back to the GPIO function, so the block keeps it.
    _common: Common<'d, P>,
    note_generator_0: NoteGenerator<'d, P, 0>,
    note_generator_1: NoteGenerator<'d, P, 1>,
    note_generator_2: NoteGenerator<'d, P, 2>,
    note_generator_3: NoteGenerator<'d, P, 3>,
}

impl<'d, P: Instance> NoteGeneratorBlock<'d, P> {
    /// Starts all four note generators, state machine 0 on `pins.0` and so on.
    pub fn new(
        pio: Peri<'d, P>,
        irqs: impl Binding<P::Interrupt, InterruptHandler<P>>,
        pins: (
            Peri<'d, impl PioPin>,
            Peri<'d, impl PioPin>,
            Peri<'d, impl PioPin>,
            Peri<'d, impl PioPin>,
        ),
        half_periods: [u32; NOTES_PER_BLOCK],
    ) -> Self {
        let Pio {
            mut common,
            sm0,
            sm1,
            sm2,
            sm3,
            ..
        } = Pio::new(pio, irqs);
        let program = load_program(&mut common);

        let pin_0 = common.make_pio_pin(pins.0);
        let pin_1 = common.make_pio_pin(pins.1);
        let pin_2 = common.make_pio_pin(pins.2);
        let pin_3 = common.make_pio_pin(pins.3);

        Self {
            note_generator_0: NoteGenerator::start(sm0, &program, &pin_0, half_periods[0]),
            note_generator_1: NoteGenerator::start(sm1, &program, &pin_1, half_periods[1]),
            note_generator_2: NoteGenerator::start(sm2, &program, &pin_2, half_periods[2]),
            note_generator_3: NoteGenerator::start(sm3, &program, &pin_3, half_periods[3]),
            _common: common,
        }
    }

    pub fn set_half_periods(&mut self, half_periods: [u32; NOTES_PER_BLOCK]) {
        self.note_generator_0.set_half_period(half_periods[0]);
        self.note_generator_1.set_half_period(half_periods[1]);
        self.note_generator_2.set_half_period(half_periods[2]);
        self.note_generator_3.set_half_period(half_periods[3]);
    }
}

/// The half periods of one block's notes: block 0 has notes 0 to 3, and so on.
pub fn block_half_periods(
    half_periods: &[u32; NOTE_COUNT],
    block: usize,
) -> [u32; NOTES_PER_BLOCK] {
    let first_note = block * NOTES_PER_BLOCK;
    core::array::from_fn(|index| half_periods[first_note + index])
}

/// All twelve note generators: notes 0 to 3 on PIO0, 4 to 7 on PIO1, 8 to 11 on PIO2. The
/// RP2040 has no PIO2, so only the RP2350 has them.
#[cfg(feature = "rp2350")]
pub struct NoteGenerators<'d> {
    block_0: NoteGeneratorBlock<'d, PIO0>,
    block_1: NoteGeneratorBlock<'d, PIO1>,
    block_2: NoteGeneratorBlock<'d, PIO2>,
}

#[cfg(feature = "rp2350")]
impl<'d> NoteGenerators<'d> {
    pub fn new(
        block_0: NoteGeneratorBlock<'d, PIO0>,
        block_1: NoteGeneratorBlock<'d, PIO1>,
        block_2: NoteGeneratorBlock<'d, PIO2>,
    ) -> Self {
        Self {
            block_0,
            block_1,
            block_2,
        }
    }

    pub fn set_half_periods(&mut self, half_periods: &[u32; NOTE_COUNT]) {
        let block_0_half_periods = block_half_periods(half_periods, 0);
        let block_1_half_periods = block_half_periods(half_periods, 1);
        let block_2_half_periods = block_half_periods(half_periods, 2);

        self.block_0.set_half_periods(block_0_half_periods);
        self.block_1.set_half_periods(block_1_half_periods);
        self.block_2.set_half_periods(block_2_half_periods);
    }
}
