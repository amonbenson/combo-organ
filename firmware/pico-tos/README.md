# Pico 2 top-octave synthesizer (firmware)

Firmware for the TOS on the master card: a Raspberry Pi Pico 2 (RP2350) that generates the
12 raw squares C8–B8. The specification is in the design document, Section 5
("Top-octave synthesizer"). The frequency plan comes from
[`sim/tools/organ_spec.py`](../../sim/tools/organ_spec.py) (`python sim/tools/organ_spec.py`
prints it).

Written in Rust with [Embassy](https://embassy.dev). Architecture, glossary and coding
conventions: [AGENTS.md](AGENTS.md).

## Interface

| Item | Specification |
| --- | --- |
| Clock | 12 MHz crystal, PLL to 150 MHz |
| Note outputs | GP0–GP11 = C8–B8, one PIO state machine each, 50 % duty, f = 150 MHz / (2 N) |
| Pitch update | `pull noblock`: a new half period N takes effect at the next rising edge (glitch-free) |
| Pitch CV | GP26 (ADC0), 0–3.3 V from the control block on the master card (tune + delayed vibrato); pitch = (V / 3.3 V − 0.5) · 150 cent, exponential; read (8 conversions averaged) and applied every 1 ms |
| Output stage | 3 × CD40109B (V_CC 3.3 V, V_DD +12 V digital) → 0–12 V raw squares to slot 3 |
| Status LED | GP25 (on the Pico), lit while the notes run |
| Power | VSYS +5 V from the master card, GND to DGND |

Since revision 5 the Pico has a single analog input. Vibrato (triangle LFO), vibrato delay,
percussion and the any-key detector are analog circuits on the master card (design
document, Section 5 and revision 5); the LFO is AC-coupled onto the tune divider, so tune and
vibrato reach the Pico as one voltage. The tune divider runs from the Pico's 3.3 V, which is
also the ADC reference, so the pitch does not drift with the 3.3 V rail.

## Programs

| Program | Purpose |
| --- | --- |
| `tos` | the firmware for the organ (master card) |
| `fixed_pitch` | bench test: every note at A = 440 Hz, ignoring the pitch CV; logs the frequency plan |
| `pitch_cv_monitor` | bench test of the control block: logs the pitch CV in volts and cents ten times a second; no notes |
| `breadboard` | the breadboard prototype's tone generator (below) |

### Breadboard prototype

The breadboard (`hardware/kicad/organ`) has no CD4013 dividers, so the `breadboard` program
outputs the tones themselves at 3.3 V into the TL074 level shifters:

| Pin | Tone | Made by |
| --- | --- | --- |
| GP16 | C4 261.63 Hz | PIO octave divider of GP17 |
| GP17 | C5 523.25 Hz | PIO octave divider of GP18 |
| GP18 | C6 1046.50 Hz | note generator |
| GP19 | dummy tone 1 (C5) | PIO octave divider of GP18 |
| GP20 | dummy tone 2 (G5 783.99 Hz) | note generator |
| GP26 | pitch CV | 10k/10k divider from 3V3 (fixed, untuned) or the control block prototype |

The breadboard program needs only two PIO blocks, so it also runs on a Pico (RP2040, system
clock 125 MHz instead of 150 MHz): `cargo run-rp2040 --release --bin breadboard`. The organ
itself needs the Pico 2's third PIO block; `tos` and `fixed_pitch` build for the RP2350 only.

A separate program rather than a feature flag: the breadboard uses other pins, other notes
and an extra PIO program, and both images stay plain to flash (`cargo run --release --bin
breadboard`). The octave dividers toggle on every rising edge of the octave above, like a
CD4013 chain, so the octaves are in phase and follow the pitch CV together.

## Build and flash

Requires Rust with the `thumbv8m.main-none-eabihf` target and
[probe-rs](https://probe.rs) for a debug probe on the Pico's SWD pins.

```bash
rustup target add thumbv8m.main-none-eabihf
```

```bash
cargo run --release --bin tos          # the organ
```

```bash
cargo run --release --bin breadboard   # the breadboard prototype on a Pico 2
```

On a Pico (RP2040) instead, with the `rp2040` feature and the Cortex-M0+ target (aliases in
`.cargo/config.toml`):

```bash
rustup target add thumbv6m-none-eabi
```

```bash
cargo run-rp2040 --release --bin breadboard
```

Host tests of the control logic (replace the target with your host triple):

```bash
cargo test -p pico-tos-control --target aarch64-apple-darwin
```

## Status

Builds, and the control logic passes its host tests; the computed half periods match the
design document's frequency plan exactly. `breadboard` runs on a Pico (RP2040) and logs the
expected half periods; the outputs are not yet checked on a scope. The organ firmware has not
yet run on hardware. The plugdata model
(`sim/plugdata/pico_fw.pd`) still models the revision-3 firmware (digital vibrato and
percussion).
