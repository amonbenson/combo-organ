# DIY Divider Organ

A 25-key (C4–C6) divider organ with six drawbars (16′, 8′, 4′, 2⅔′, 2′, 1⅗′),
DC keying through a diode crosspoint matrix, and a square and a sine output.
The design is described in
[docs/DIY Divider Organ – Design and Build Document.md](docs/DIY%20Divider%20Organ%20–%20Design%20and%20Build%20Document.md).

## How the instrument works (summary)

- **Tone generation.** A top-octave synthesizer (TOS) produces the 12 notes
  C9–B9 as 0/12 V squares. Each octave card halves the 12 squares of the card
  above with six CD4013s, so the divider chain produces every octave from 8
  down to 3. The 65 tones C3–E8 are used, and all of them are always running.
- **Drawbars are DC.** Each drawbar is a potentiometer voltage (2 V = off …
  10 V = full) buffered onto a drawbar bus. No audio passes through a drawbar
  or a key contact.
- **Keys are DC.** A key contact drives a buffered key line: −2 V when
  released, about +10 V when pressed. An RC on the key path shapes attack and
  release.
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
- **Hardware partitioning.** Eight cards share a DIN 41612 backplane: a
  master card (TOS, drawbar buffers, V_REF, master summers and outputs), a key
  card (25 key buffers), and six *identical* octave-card PCBs. The backplane
  "key staircase" shifts every key by 12 pins per slot. On card n, key-window
  pin p carries key 12n + p − 16, so every footage lands on the same pins on
  every card. Only the fitted crosspoints and the filter capacitors differ.

## Repository layout

```
docs/                      design document (source of truth for the circuit)
sim/
  ltspice/
    lib/organ_models.lib   device models (1N4148, TL07x, NE5532, key switch)
    lib/organ_blocks.lib   hand-written subcircuits (crosspoint, chopper, key buffer, ...)
    lib/organ_cards.lib    GENERATED card subcircuits (octave cards 3..8, key card, master card)
    tb/                    block-level testbenches (tb01 ... tb07)
    system/                GENERATED full-instrument netlists, one per playing scenario
  tools/                   Python: netlist generator, raw reader, verification, audio export
  results/                 verification reports and audio samples (WAV)
  falstad/                 earlier small-scale CircuitJS test circuit
hardware/
  schematics/              (future) KiCad schematics
  pcb/                     (future) PCB layouts
```

See [sim/README.md](sim/README.md) for the simulation approach, results, and
the design revisions the simulation led to.

## Quick start

Requires LTspice (24 or later) and Python 3 with numpy.

```bash
python sim/tools/verify_blocks.py
```

```bash
python sim/tools/gen_organ.py
```

```bash
bash sim/tools/run_sims.sh sim/ltspice/system/sys01_each_key.cir
```

```bash
python sim/tools/analyze_system.py
```

```bash
python sim/tools/make_audio.py
```
