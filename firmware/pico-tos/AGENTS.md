# AGENTS.md

pico-tos is Rust firmware for the Raspberry Pi Pico 2 (RP2350) on the master card of the divider
organ. It is the top-octave synthesizer (TOS): twelve PIO state machines generate the notes C8 to
B8, and a 1 kHz control loop makes them follow the pitch CV, the Pico's only analog input. Tune,
vibrato, vibrato delay and percussion are analog circuits on the master card (revision 5). A
second program drives the breadboard prototype, which also builds for a Pico (RP2040). The circuit around it is specified in the design
document (`docs/`, Section 5), the interface in README.md.

Start at the index, then read only the section it points to.

## 0. Index

| Looking for | Go to |
|---|---|
| Build, flash, test, lint, format commands | [1. Commands](#1-commands) |
| How the crates and layers depend on each other | [2. Architecture](#2-architecture) |
| Pins, clock, tick period (master card, breadboard) | [3.1 board](#31-board-srcboard) |
| PIO programs, ADC driver | [3.2 hal](#32-hal-srchal) |
| Pitch, pitch CV law | [3.3 pico-tos-control](#33-pico-tos-control-control) |
| Flashable programs | [3.4 binaries](#34-binaries-srcbin) |
| What each word means (glossary), units | [4. Concepts](#4-concepts) |
| Adding a binary, changing a pin, changing the control logic | [5. Recipes](#5-recipes) |
| Naming, paragraphs, comments, style | [6. Conventions](#6-conventions) |
| What to test and how | [7. Testing](#7-testing) |
| Hardware guardrails | [8. Guardrails](#8-guardrails) |

## 1. Commands

Run from firmware/pico-tos/.

```bash
cargo build                                    # lib + every bin for thumbv8m.main-none-eabihf
cargo run --bin tos                            # flash over probe-rs and stream the defmt log
cargo run --release --bin tos                  # the image for the organ
cargo build-rp2040                             # breadboard + pitch_cv_monitor for a Pico (RP2040)
cargo run-rp2040 --release --bin breadboard    # flash a Pico (RP2040)
cargo clippy-rp2040
cargo test -p pico-tos-control --target aarch64-apple-darwin   # host tests; use your host triple
cargo fmt --all
cargo clippy
cargo clippy -p pico-tos-control --target aarch64-apple-darwin --tests
```

- Target and the probe-rs runners (10 MHz SWD) are set in .cargo/config.toml; dev builds use
  `opt-level = 1`. The chip is a Cargo feature, exactly one of `rp2350` (default, target
  thumbv8m.main-none-eabihf) and `rp2040` (thumbv6m-none-eabi); the `*-rp2040` aliases set
  both. build.rs copies memory-rp2350.x or memory-rp2040.x to memory.x.
- Without a debug probe: `elf2uf2-rs` or `picotool` (commented runners in .cargo/config.toml).
- Formatting is a tool's job: run `cargo fmt`, never hand-format.
- The linker warns that `.text` is not 8-byte aligned. The memory layouts are the stock ones
  and give the same warning in other projects; leave it.

## 2. Architecture

Two crates in one workspace:

- `pico-tos` (src/, `#![no_std]`, firmware target only): board wiring, peripheral drivers and one
  binary per program.
- `pico-tos-control` (control/, `#![no_std]`, builds for the host too): everything the control
  loop computes, with no hardware dependency, so it is unit tested on the host. It holds no
  board constants; the firmware passes them in (`PitchConfig::new`).

```text
pico-tos (lib): board -> hal::{note_generator, octave_divider, analog_input}, pico-tos-control

tos              -> board::master_card -> NoteGenerators; board -> PitchCvInput, LED
                 -> NoteTable::top_octave + pitch_cv_factor (every tick: pitch CV -> half periods)
breadboard       -> board::breadboard -> Tones (2 note generators, 3 octave dividers); PitchCvInput
fixed_pitch      -> board::master_card -> NoteGenerators; NoteTable
pitch_cv_monitor -> board -> PitchCvInput, LED
```

RP2040 (Pico, 2 PIO blocks): `tos` and `fixed_pitch` need PIO2, so `master_card` and
`NoteGenerators` are `#[cfg(feature = "rp2350")]` and those bins have `required-features`.

Layering rules: only `board` knows the PCB; `hal` drivers know the chip, not the organ;
`pico-tos-control` knows neither; binaries wire them together.

## 3. Modules

### 3.1 board (src/board/)

The boards' wiring and the only place that knows it; each pin table is its module comment.

- mod.rs (shared): `SYSTEM_CLOCK_FREQUENCY` (12 MHz crystal; 150 MHz RP2350, 125 MHz
  RP2040), `chip_config`,
  `TICK_PERIOD` (1 ms), `ADC_REFERENCE_VOLTAGE`, `PitchCvInput` (GP26) with `read`,
  `pitch_cv_input`, `status_led` (GP25).
- master_card.rs: `NotePins` (C8 on GP0 to B8 on GP11) and `note_generators` (notes 0-3 on
  PIO0, 4-7 on PIO1, 8-11 on PIO2); `NoteGeneratorInterrupts` names the PIO interrupt bindings.
- breadboard.rs: `TonePins` (C4 GP16, C5 GP17, C6 GP18, dummy tones GP19/GP20), `tones` ->
  `Tones` (C6 and G5 on note generators, C5, C4 and dummy tone 1 on octave dividers),
  `GENERATED_MIDI_NUMBERS`, `ToneInterrupts`.

### 3.2 hal (src/hal/)

- note_generator.rs: the PIO program (`pull noblock`, count, toggle; both half periods are the
  loop count + `HALF_PERIOD_OVERHEAD_CYCLES`), `NoteGenerator` (one state machine, `start`,
  `set_half_period`), `NoteGeneratorBlock` (four of one PIO block) and `NoteGenerators` (all
  three blocks, `set_half_periods` once per tick).
- octave_divider.rs: the PIO program (wait for two rising input edges per output period,
  `set` toggles) and `OctaveDivider`, which watches another state machine's pin.
- analog_input.rs: `AnalogInput`, one ADC input averaged over `OVERSAMPLING_COUNT` conversions
  into a reading (fraction of the ADC reference).

### 3.3 pico-tos-control (control/)

All frequencies in Hz, pitch offsets in cents, readings from 0 to 1.

- pitch.rs: `note_frequency` (MIDI number), `cents_to_factor`, `PitchConfig` (system clock,
  reference frequency, `frequency_of_half_period`), `NoteTable<N>` (any set of MIDI notes,
  unrounded half periods, `half_periods` for a pitch factor; `top_octave` = C8-B8).
- pitch_cv.rs: `PITCH_CV_SPAN` (150 cents over the ADC range), `pitch_cv_cents`,
  `pitch_cv_factor`.
- tests/: pitch.rs checks the design document's frequency plan; pitch_cv.rs checks the pitch
  CV law against the LTspice vibrato (tb13).

### 3.4 binaries (src/bin/)

One flashable program per file, each with its own `#[embassy_executor::main]`:

- `tos`: the full firmware. Starts the notes untuned, then follows the pitch CV every
  `TICK_PERIOD`.
- `breadboard`: the breadboard prototype's tones on GP16-GP20, following the pitch CV.
- `fixed_pitch`: every note untuned, nothing else; logs the frequency plan for a frequency counter.
- `pitch_cv_monitor`: logs the pitch CV in volts and cents ten times a second; no notes.

## 4. Concepts

One term means exactly one thing. Use these words in code, comments and documents, and no
synonyms for them.

| Term | Meaning |
|---|---|
| note | one of the twelve TOS outputs, index 0 (C8) to 11 (B8) |
| tone | one of the breadboard's outputs (C4, C5, C6, dummy tones), already at audio frequency |
| note generator | the PIO state machine producing one note (or one generated tone) |
| octave divider | the PIO state machine halving another pin's frequency (breadboard only) |
| half period | system clock cycles a note generator holds one output level |
| loop count | the value pushed to a state machine: half period minus the program overhead |
| tick, tick period | one pass of the control loop, every 1 ms |
| pitch CV | the control block's output on GP26: tune and delayed vibrato in one voltage |
| reading | an ADC input as a fraction of the ADC reference, 0 (ground) to 1 (3.3 V) |
| pitch factor | the factor every note's frequency is multiplied by, from the pitch CV |

## 5. Recipes

### Add a binary

1. `src/bin/<name>.rs` with `#![no_std]`, `#![no_main]`, its own `#[embassy_executor::main]` and
   `PICOTOOL_ENTRIES`; build drivers through `pico_tos::board`, name the peripherals
   `peripherals`, use `defmt::unwrap!`.
2. A `[[bin]]` entry in Cargo.toml (`test = false`, `doctest = false`; `required-features =
   ["rp2350"]` if it needs PIO2 or other RP2350-only parts).

### Change a pin

Edit only src/board/ (pin table in the module comment, constructor, `NotePins` or `TonePins`),
then the binaries' calls to its constructors; update README.md's interface table.

### Change the control logic

Edit control/, extend control/tests/ and run the host tests. Keep the design document's numbers
(frequency plan, `PITCH_CV_SPAN`) in step with `sim/tools/organ_spec.py`.

## 6. Conventions

- Rust 2024; small, self-contained modules; hardware-facing logic stays in its driver.
- Full English words for names, no abbreviations; single letters only for very local indices.
  Booleans read as a statement: `was_queued`.
- One term means exactly one thing (see the glossary in [4. Concepts](#4-concepts)).
- Self-explanatory code over comments. Every line of code reads like a sentence: split a long
  expression into temporary variables whose names say what each part is, rather than letting
  rustfmt wrap it.
- Group a larger function body into paragraphs separated by blank lines, each with a one-line
  heading comment that tells a human what the paragraph does (see `breadboard::tones`).
- Comments are short, plain English and ASCII only.
- Typed config structs with `new` and `with_*` builders; magic numbers become named constants in
  the module that owns the concept (pins and clock in board/).
- In binaries, `defmt::unwrap!` rather than `.unwrap()`.

## 7. Testing

- Host: `cargo test -p pico-tos-control --target <host triple>` before merging; extend
  control/tests/ whenever the control logic changes. The `pico-tos` crate only builds for the
  firmware target, so anything needing a host test belongs in control/.
- Hardware: after a change to the PIO program or the clock, run `fixed_pitch` and check every
  note with a frequency counter against the design document's table (also logged); after a
  change to the pitch CV input, run `pitch_cv_monitor` and turn the tune and vibrato pots.
- Breadboard: run `breadboard` with the fixed CV and check GP16-GP20 (C4 261.63 Hz to C6
  1046.50 Hz, rising edges aligned) on a scope.

## 8. Guardrails

- Never change the clock, the PIO program's timing or the pins without checking the hardware
  implications: the notes' pitch depends on `HALF_PERIOD_OVERHEAD_CYCLES` being exact.
- Keep Cargo.lock; update dependencies intentionally.
- Prefer small, reviewable edits verified with `cargo build` and the host tests; never edit target/.

## 9. Maintaining this file

- Update it in the same change as any larger one: new, renamed or removed modules, binaries,
  pins, terms or commands. Small fixes inside a file need no update.
- Keep it condensed: one line per item, no changelog. Rewrite stale lines instead of appending.
