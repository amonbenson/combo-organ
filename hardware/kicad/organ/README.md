# KiCad project `organ`

KiCad 10 project. It currently holds the **breadboard prototype**: 2 keys (C4, C5),
2 drawbars (8', 4'), tones from a Raspberry Pi Pico, and jumpered dummy loads that
reproduce the currents of the 23 missing keys and 4 missing drawbars. The circuit
matches the LTspice testbench [tb11_breadboard.cir](../../../sim/ltspice/tb/tb11_breadboard.cir)
and the design document in [docs/](../../../docs). An optional sheet holds the revision-5
control block (any-key detector, percussion, vibrato LFO with delay, pitch CV), to be
prototyped separately ([tb08](../../../sim/ltspice/tb/tb08_anykey_percussion.cir),
[tb13](../../../sim/ltspice/tb/tb13_vibrato_pitch_cv.cir)).

Open `organ.kicad_pro` in KiCad 10 or later. Only the standard KiCad libraries are used.

## Sheets

| Page | Sheet | File | Block in the full organ |
| --- | --- | --- | --- |
| 1 | Root | `organ.kicad_sch` | hierarchy, notes |
| 2 | Power and V_REF | `power.kicad_sch` | supply entry, decoupling, V_REF (master card) |
| 3 | Tone generator | `tone_generator.kicad_sch` | breadboard only: Pico + TL074 level shifters in place of CD40109 + CD4013; JP301 selects the pitch CV (fixed or control prototype) |
| 4, 5 | Drawbar 8' / 4' | `drawbar.kicad_sch` (one file, two instances) | drawbar buffer (master card, 6x); `POT_LOW` = bottom of the pot network (GND, or the percussion voltage on the percussion drawbar) |
| 6, 7 | Key C4 / C5 | `key_buffer.kicad_sch` (one file, two instances) | key buffer + envelope RC (key card, 25x) |
| 8 | Crosspoints and mixer | `crosspoints.kicad_sch` | crosspoints, choppers, mixer (octave card) |
| 9 | Master output | `master_output.kicad_sch` | master square summer, output high-pass, waveform buffer x4 (master card); MIX pot (square/sine) and safe line out with VOLUME (output-board input stage) |
| 10 | Dummy loads | `dummy_loads.kicad_sch` | breadboard only: load test |
| 11 | Control prototype | `control_prototype.kicad_sch` | control block (master card, revision 5): optional on the breadboard |
| 12 | Sine path | `sine_path.kicad_sch` | octave-card sine filter (card 4 values) + master sine summer and waveform buffer x4; SINE OUT (J1201) |

## Conventions

- **Reused blocks are one sheet file with several instances** (drawbar, key buffer). To
  add a key or a drawbar, place another sheet symbol for the same file; KiCad keeps the
  references per instance.
- **References:** sheet page x 100 (R601 = first resistor on the key C4 page). Op-amp
  packages are numbered U1-U7. A sheet may use one section of a shared TL074; the power
  section (unit E) of every op-amp sits on the power sheet next to its decoupling caps,
  except U6 and U7, whose supply and decoupling stay on their own sheets (11, 12).
- **Nets:** sheet I/O through hierarchical labels. On the root the main signal flow (tones,
  drawbars, keys -> crosspoints -> master output and sine path) is wired; the side branches
  to the dummy loads and the control block use net labels. `VREF` is a global label. Net
  names follow the design document: `DB_8`, `KEY_C4`, `L_C5` (tone node), `SQ_C5` (raw
  square), `MIX`, `CARD_SQ`, `WAVE_SQ`, `WAVE_SIN`.
- **Grid:** parts and wires on 2.54 mm; signal flow left to right; supplies as power symbols.
- **Layout:** the sheets are written by `../tools/layout_breadboard.py`; see
  [../AGENTS.md](../AGENTS.md) for the drawing rules and the check workflow.
- **Footprints** are through-hole parts so the same schematic can later go to a PCB.

## Op-amp allocation (breadboard)

| IC | A | B | C | D |
| --- | --- | --- | --- | --- |
| U1 | shifter C4 | shifter C5 | shifter C6 | shifter dummy 1 |
| U2 | shifter dummy 2 | key C4 | key C5 | V_REF |
| U3 | drawbar 8' | drawbar 8' | drawbar 8' | drawbar 8' (4 in parallel) |
| U4 | drawbar 4' | drawbar 4' | drawbar 4' | drawbar 4' (4 in parallel) |
| U5 | mixer | summer | waveform buffer x4 | line-out follower |
| U6 (optional) | any-key comparator | percussion follower | LFO integrator | LFO Schmitt trigger |
| U7 | sine filter stage 1 | sine filter stage 2 | sine summer | sine waveform buffer x4 |

The drawbar buffer uses four TL074 sections with 47 ohm each because only TL074s are on
hand; the full organ uses one NE5532 section per drawbar.

## Build order and firmware

1. **Organ path with a fixed pitch.** Build everything except sheet 11. Fit JP301 in
   position 1-2 (10k/10k from the Pico's 3V3: mid scale, untuned) and link JP1103 1-2 (the
   4' pot bottom to GND; it is on sheet 11, a wire link is enough). Flash the firmware
   program `breadboard` (firmware/pico-tos): it outputs C4, C5, C6 and the dummy tones on
   GP16-GP20 (C6 and G5 from note generators, the others from PIO octave dividers, in phase)
   and follows the pitch CV on GP26.
2. **Control block, separately.** Build sheet 11 (U6, Q1101) on its own strip; supply it and
   check it with `pitch_cv_monitor` (logs the pitch CV in volts and cents) and a scope:
   ANYN, E, the LFO triangle T, the shunt node S. Feed it from the two key lines.
3. **Together.** JP301 2-3 (pitch CV from the control block), JP1103 2-3 (percussion on the
   4' bus), program `breadboard`: tune, vibrato with delay and percussion are audible.

The sine path (sheet 12, U7) can be added at any step: it only needs `CARD_SQ`, VREF and the
supplies.

## Outputs

- **WAVE OUT (J901):** waveform buffer, gain 4 (30k / 10k) and 470 ohm, as in revision 4 of
  the design: 5 V p-p nominal (three-note chord at full registration), 0.36 V p-p per
  crosspoint. Eurorack level, for the scope or modules. Do not connect it to a line input.
- **LINE OUT (J902, 6.35 mm TRS):** for connecting the breadboard to a mixer or audio
  interface. Input stage of the output board: 1u film, 75k / 27k divider (x0.265) *before*
  the op-amp, so even a clipped +/-10.5 V WAVE_SQ gives at most 1.95 V rms at full VOLUME.
  TL074 follower (OPA2134 on the output board), VOLUME 10k log, 100 ohm tip / 100 ohm ring to
  GND (impedance-balanced; works with TRS and TS cables). There is no J112 mute on the
  breadboard: turn VOLUME down before switching the supply on or off.
- **MIX (RV902, 10k lin):** square (`WAVE_SQ`) at one end, sine (`WAVE_SIN`) at the other;
  the wiper feeds the line output. The sine buffer (U7D) is inverting (10k / 39k, x-3.9):
  the sine filter lags each fundamental by 90..210 deg against the square, and with the sine
  inverted the fundamentals add instead of cancelling, so the middle of the pot stays within
  about 2 dB of either end (tb14; with a non-inverting buffer it dropped by up to 21 dB).
- **SINE OUT (J1201):** sine waveform buffer, the same level as WAVE OUT (opposite polarity),
  for the scope.
  The filter has card 4 values (fc 519 Hz): C4 is a clean sine (3rd harmonic about -28 dB),
  C5 sits at the cutoff and C6 (the 4' of key C5) is suppressed by about 34 dB. Test the
  sine with the 8' drawbar.

## Checks

```bash
kicad-cli sch erc --severity-all organ.kicad_sch                 # expected: 0 violations
kicad-cli sch export netlist --format kicadsexpr -o organ.net organ.kicad_sch
kicad-cli sch export pdf -o organ.pdf organ.kicad_sch
```

`python ../tools/check_sheets.py OUT_DIR [BASELINE_XML]` does all three, renders every page
to PNG and lists the nets that changed against a baseline netlist.

## Growing into the full organ

The full instrument consists of several PCBs (key card, master card, octave cards,
backplane, output board); the control prototype sheet moves to the master card. KiCad has one PCB per project, so each board will likely become
its own project that reuses these sheet files (or a shared copy of them). The breadboard-only
sheets (tone generator, dummy loads) then drop out.
