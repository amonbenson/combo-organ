# DIY Divider Organ

A 25-key (C3–C5) divider organ with six drawbars (16′, 8′, 4′, 2⅔′, 2′, 1⅗′),
DC keying through a diode crosspoint matrix, and a square and a sine output.
The design is described in
[docs/DIY Divider Organ – Design and Build Document.md](docs/DIY%20Divider%20Organ%20–%20Design%20and%20Build%20Document.md).

## How the instrument works (summary)

- **Tone generation.** A Raspberry Pi Pico 2 acts as top-octave synthesizer
  (TOS): 12 PIO state machines produce the notes C8–B8, crystal-accurate to
  0.1 cent, with tune and vibrato. Level shifters make them 0/12 V squares.
  Each octave card halves the 12 squares of the card above with six CD4013s,
  so the divider chain produces every octave from 7 down to 2. The 65 tones
  C2–E7 are used, and all of them are always running.
- **Drawbars are DC.** Each drawbar is a potentiometer voltage (2 V = off …
  10 V = full) buffered onto a drawbar bus. No audio passes through a drawbar
  or a key contact.
- **Keys are DC.** A key contact drives a buffered key line: −2 V when
  released, +9.7 V when pressed. An RC at the buffer input shapes attack
  (2.8 ms) and release (16.7 ms).
- **Crosspoint = keyed current source.** For every key × footage (150
  crosspoints) the drawbar bus feeds a current of
  I_T ≈ (V_D − 3.65 V) / 49 kΩ through R_A = 22 kΩ, R_B = 27 kΩ and the feed
  diode into the tone node of tone = key + footage offset
  (−12, 0, +12, +19, +24, +28 semitones). When the key line is at −2 V, the
  clamp diode diverts the current into the key line and the feed diode blocks.
  The current ramps smoothly while the key line moves, which makes the
  envelope.
- **Chopper.** Each tone node has two diodes. While the tone's raw square is
  high, the summed current flows through the output diode into the mixer's
  virtual ground at V_REF = 2.45 V. While it is low, the steering diode dumps
  it into the divider output. So the DC current becomes a square wave at the
  tone frequency, with an amplitude set by the drawbar and independent of the
  raw square's amplitude.
- **One mixer and one sine filter per octave card.** A transimpedance op-amp
  (1.5 kΩ ∥ 4.7 nF) turns the card's tone currents into the card's square
  output. A 4th-order 1 dB Chebyshev low-pass with fc = 1.05 × the card's
  highest tone makes the sine output. A square has no 2nd harmonic, so one
  octave per filter group is enough to reach about −31 dB of 3rd harmonic.
- **Effects.** An any-key detector (diode-OR of the key lines and a comparator) tells the
  analog control block on the master card (one TL074, one NPN) when the first key goes down.
  Its first-key envelope adds a Hammond-style single-trigger percussion (3rd harmonic, fast)
  to the 2⅔′ drawbar bus and releases the vibrato (triangle LFO) after about 0.3 s. Tune and
  vibrato reach the Pico 2 as one pitch CV, its only analog input. An
  overdrive stage with diode clipping and a cabinet low-pass follows each output (DRIVE fader).
- **Hardware partitioning.** Eight cards share a DIN 41612 backplane: a
  master card (TOS, drawbar buffers, V_REF, master summers and outputs), a key
  card (25 key buffers), and six *identical* octave-card PCBs. The backplane
  "key staircase" shifts every key by 12 pins per slot. On card n (n = 2…7),
  key-window pin p carries key 12n + p − 16, so every footage lands on the same
  pins on every card. Only the fitted crosspoints and the filter values differ.

## Repository layout

```
docs/                      design document (source of truth for the circuit, revision 2)
firmware/
  pico-tos/                Raspberry Pi Pico 2 TOS firmware (Rust); interface in its README
sim/
  ltspice/
    lib/organ_models.lib   device models (1N4148, TL07x, NE5532, key switch)
    lib/organ_blocks.lib   hand-written subcircuits (crosspoint, chopper, key buffer, ...)
    lib/organ_cards*.lib   GENERATED card subcircuits (octave cards 2..7, key card, master card)
    tb/                    block-level testbenches (tb01 ... tb07)
    system/                GENERATED full-instrument netlists, one per playing scenario
  plugdata/                GENERATED realtime Pure Data / plugdata model (open organ.pd)
  tools/                   Python: spec, generators, raw reader, runner, verification, audio export
  results/                 verification reports, figures and audio samples (WAV)
  falstad/                 earlier small-scale CircuitJS test circuit
hardware/
  kicad/organ/             KiCad 10 project: breadboard prototype schematic, to grow into the full organ
```

See [sim/README.md](sim/README.md) for the simulation approach, results, and the design
revisions the simulation led to. Everything pitch- and value-related comes from
[sim/tools/organ_spec.py](sim/tools/organ_spec.py).

## Quick start

Requires LTspice (24 or later) and Python 3; for the scripts:

```bash
python -m venv .venv
```

```bash
.venv/Scripts/python -m pip install -r requirements.txt
```

Regenerate everything from the spec:

```bash
.venv/Scripts/python sim/tools/make_scenarios.py
```

```bash
.venv/Scripts/python sim/tools/gen_organ.py
```

```bash
.venv/Scripts/python sim/tools/gen_testbenches.py
```

```bash
.venv/Scripts/python sim/tools/gen_plugdata.py
```

Verify the blocks, then run the full instrument (resumable, memory-guarded, max 3 parallel runs):

```bash
.venv/Scripts/python sim/tools/verify_blocks.py
```

```bash
.venv/Scripts/python sim/tools/run_sims.py sim/ltspice/system/sys01_each_key_0.cir sim/ltspice/system/sys01_each_key_1.cir sim/ltspice/system/sys01_each_key_2.cir sim/ltspice/system/sys01_each_key_3.cir sim/ltspice/system/sys02_poly.cir sim/ltspice/system/sys03_drawbar_law.cir sim/ltspice/system/demo_a_chords.cir sim/ltspice/system/demo_b_melody.cir sim/ltspice/system/demo_c_registration.cir
```

```bash
.venv/Scripts/python sim/tools/analyze_system.py
```

```bash
.venv/Scripts/python sim/tools/make_audio.py
```
