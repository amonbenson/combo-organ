//! Octave dividers: a PIO state machine that halves the frequency of a square wave on another
//! pin, like one half of a CD4013 wired as a toggle flip-flop. It toggles its output at every
//! rising edge of its input, so every output edge lines up with an input rising edge and a
//! chain of dividers gives octaves in phase, as on the organ's octave cards. A divider follows
//! every pitch change of its input without being told.

use embassy_rp::pio::{Common, Config, Direction, Instance, LoadedProgram, Pin, StateMachine};

/// Loads the octave divider program into a PIO block.
///
/// `wait` reads the input pin (the state machine's IN base); the output follows a rising edge
/// within two system clock cycles.
pub fn load_program<'d, P: Instance>(common: &mut Common<'d, P>) -> LoadedProgram<'d, P> {
    let program = pio::pio_asm!(
        ".wrap_target",
        "    wait 0 pin 0",
        "    wait 1 pin 0",
        "    set pins, 1",
        "    wait 0 pin 0",
        "    wait 1 pin 0",
        "    set pins, 0",
        ".wrap",
    );
    common.load_program(&program.program)
}

/// One octave divider: a state machine running the octave divider program.
pub struct OctaveDivider<'d, P: Instance, const SM: usize> {
    // Dropping the state machine stops it, so the divider keeps it.
    _state_machine: StateMachine<'d, P, SM>,
}

impl<'d, P: Instance, const SM: usize> OctaveDivider<'d, P, SM> {
    /// Sets up the state machine to divide the square on `input` onto `output` and starts it.
    /// The input may be another state machine's output pin in the same PIO block.
    pub fn start(
        mut state_machine: StateMachine<'d, P, SM>,
        program: &LoadedProgram<'d, P>,
        input: &Pin<'d, P>,
        output: &Pin<'d, P>,
    ) -> Self {
        // Drive the output; the input stays whatever its owner made it.
        state_machine.set_pin_dirs(Direction::Out, &[output]);

        let mut config = Config::default();
        config.use_program(program, &[]);
        config.set_in_pins(&[input]);
        config.set_set_pins(&[output]);
        state_machine.set_config(&config);

        state_machine.set_enable(true);
        Self {
            _state_machine: state_machine,
        }
    }
}
