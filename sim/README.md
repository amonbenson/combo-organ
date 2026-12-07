# Simulation (LTspice)

Simulation of the complete instrument at component level: every one of the 150 crosspoints,
65 choppers, 72 dividers, 25 key buffers, 6 drawbar buffers, 6 mixers, 12 Sallen-Key stages,
V_REF and the master summers is in the netlist. The design document
([../docs](../docs)) is the specification. Where the simulation showed that a part of it would
not work as intended with real component behaviour, the circuit was revised. Those revisions
(R1–R15) are listed below and are carried over into the design document (revision 5).

Current pitch layout: keys C3–C5, tones C2–E7 on octave cards 2–7, TOS = Raspberry Pi Pico 2
producing C8–B8. Everything pitch-related comes from [tools/organ_spec.py](tools/organ_spec.py).

## Approach

1. **Models** ([ltspice/lib/organ_models.lib](ltspice/lib/organ_models.lib)).
   1N4148 from the LTspice standard library, including its junction capacitance (4 pF) and
   reverse recovery. LTspice ships no TL074, NE5532 or CD4013 model, so:
   - TL07x and NE5532 use LTspice's documented `UniversalOpAmp2` level-2 macromodel with
     datasheet-typical gain-bandwidth, slew rate, output headroom and **output current
     limit** (26 mA / 38 mA).
   - A CD4013 half is the LTspice `DFLOP` primitive at 12 V logic with a 300 Ω output resistance.
   - The TOS is the Pico 2 frequency plan: 12 ideal 0/12 V squares at F_SYS / (2 N) with the
     integer half-periods N of [tools/organ_spec.py](tools/organ_spec.py) (≤ 0.08 cent from
     equal temperament), 300 Ω, free-running start phases.
2. **Single source of truth**: [tools/organ_spec.py](tools/organ_spec.py) holds the key and
   card ranges, the expected crosspoint table, the sine-filter values, the Pico 2 plan and the
   revised component values. The LTspice generator, the testbench generator, the plugdata
   generator, the checks and the design-document tables ([tools/doc_tables.py](tools/doc_tables.py))
   all import it.
3. **Blocks** ([ltspice/lib/organ_blocks.lib](ltspice/lib/organ_blocks.lib)), each verified on its
   own testbench in [ltspice/tb](ltspice/tb). The pitch-dependent testbenches (tb05, tb05b,
   tb06) are written by [tools/gen_testbenches.py](tools/gen_testbenches.py).
4. **Cards and system are generated** ([tools/gen_organ.py](tools/gen_organ.py)). The crosspoint
   map and the backplane key staircase are derived from the two rules of the design document
   (tone = key + footage offset; key-window pin p on card n carries key 12n + p − 16) and
   asserted against the Section 6 table: 150 crosspoints, 12/24/30/45/33/6 per card, 65 tones
   C2–E7.
5. **Scenarios**: [tools/make_scenarios.py](tools/make_scenarios.py) writes
   [tools/scenarios.json](tools/scenarios.json) (key presses and drawbar settings over time).
   The generator writes one full-instrument netlist per scenario into [ltspice/system](ltspice/system).
6. **Checks** are scripted ([tools/verify_blocks.py](tools/verify_blocks.py),
   [tools/analyze_system.py](tools/analyze_system.py)) and write
   [results/block_results.md](results/block_results.md) and
   [results/system_results.md](results/system_results.md).
7. **Audio**: [tools/make_audio.py](tools/make_audio.py) renders the master square and sine
   outputs of the demo scenarios to WAV in [results/audio](results/audio).

## Running simulations: speed, memory, resume

The tools run on Windows and macOS ([tools/ltspice.py](tools/ltspice.py) finds LTspice). Two
limits of LTspice 17 for macOS: it does not know `.savestate`/`.loadstate`, so `run_sims.py`
runs unsegmented there (no resume); and it saves no voltages of nodes inside subcircuits in
batch mode (the preference has no effect), so checks that read internal nodes (tb04-tb06,
tb09-tb12, sys02) need Windows or a newer LTspice. The revision-5 testbenches (tb08, tb13, tb14) bring
every node they check out as a port; `verify_blocks.py --only tb08,tb13,tb14` re-checks just them.
`ltspice.prepare` links the LTspice standard libraries a netlist includes next to it (they
are git-ignored). The full instrument costs about 3 s per simulated ms on an Apple M5 (LTspice
17 for macOS, one thread), against 0.37 s/ms on the Windows PC below.

```bash
python sim/tools/run_sims.py sim/ltspice/system/demo_a_chords.cir sim/ltspice/system/sys02_poly.cir
```

[tools/run_sims.py](tools/run_sims.py) is the only way the long runs are started:

- **Resumable.** A run is split into 100 ms segments. Each segment loads the state saved by the
  previous one (`.loadstate`/`.savestate`), so time simply continues. After an interruption
  (crash, reboot, killed job), the same command continues at the first unfinished segment.
  The analysis tools stitch `<name>.seg*.raw` together. Resuming a segment reproduces an
  uninterrupted run to within 1 mV.
- **Memory-guarded.** At most 2 runs at once. A segment starts only with ≥ 10 GB of free RAM;
  below 8 GB the newest run is killed and requeued. Six simultaneous full-instrument runs had
  previously exhausted the PC, and three runs plus an analysis crashed it once more (cause not
  isolated: the analysis tools peak below 1 GB); with 2 runs free RAM stayed above 20 GB. One LTspice instance itself needs only about 100 MB. The raw
  reader ([tools/ltraw.py](tools/ltraw.py)) memory-maps the result files and converts one signal
  at a time, so multi-GB results are never loaded as a whole.
- **Speed.** Cost per simulated millisecond of the full instrument:

  | Measure | Cost |
  | --- | --- |
  | old pitch (tones C3–E8) | 1.7 s/ms |
  | one octave lower (all squares at half the frequency) | 0.7 s/ms |
  | + ideal, phase-equivalent divider outputs instead of 72 flip-flops (`fast_dividers`) | 0.37 s/ms |

  Waveform compression, a looser truncation tolerance, gear integration, slower edges and the
  alternate solver gave no gain. The ideal-divider library (`organ_cards_fast.lib`) is used
  for the mapping, drawbar-law and audio runs. The real CD4013 chain stays in the smoke test,
  in sys02 and in tb06, which verify the divider chain itself. With 2 runs in parallel, the
  complete system verification and the five audio demos take about 1 h of wall time
  (Windows, LTspice 26.1); demo_e with the pitch-following B-source library costs about the
  same per segment as the fixed-pitch demos.

## Design revisions found by simulation

### R1 – Tone-node capacitor C_L = 220 pF (C0G) per tone (65 parts)

The Falstad check reported ≤ −132 dB with no key pressed, but its diodes have no capacitance.
With the real 1N4148 (C_j ≈ 1.5–4 pF), every rising 12 V edge of a raw square couples through
D_S into the floating tone node of an *idle* tone. The node is lifted until D_O conducts, and a
charge packet goes into the mixer at every period. Leakage grows with frequency: the top tone
E7 idles at **−59 dB** relative to one crosspoint at full drawbar (tb02; −53.5 dB for E8 before
the octave shift). All 65 tones leak all the time, which would be audible as a whine when no
key is pressed.

A 220 pF capacitor from each tone node to AGND makes the coupled step only about 0.1 V, so D_O
never conducts. Idle leakage drops to **−89 dB** (E7) and −111 dB (C4) (tb02b). The cost is a
slower rise of the tone node while a key is held: −0.15 dB for E7 at V_D = 4 V.

### R2 – Key buffer: envelope RC moved to the TL074 input

Document circuit (revision 1): TL074 follower → 100 Ω → key line with 100 µF to GND. With a
realistic op-amp model (tb03):

- A full swing into 100 µF through 100 Ω needs 125 mA. The TL074 limits at about 26 mA, so it
  sits in short-circuit current limit for about 45 ms on every key press and release. Twenty-five
  keys would draw about 0.65 A spikes from the ±12 V rails.
- The key line slews linearly at about 0.26 V/ms. The tone only starts when the key line passes
  about 3 V: **17 ms after the key press**, with full level at 33 ms.
- The 100 µF electrolytic sits at −2 V (reverse biased) whenever the key is released.

Revised circuit: the RC is at the buffer input, and the buffer drives the key line directly.

```
+12 V --contact--3.3k--+--------(+)TL074---- key line
                       |         (-)--'
     -12 V --100k------+
       GND ---20k------+
       GND ---1u film--+
```

- Released: −2.0 V. Pressed: +9.7 V.
- Attack τ = (3.3k ∥ 16.7k) · 1 µF = 2.8 ms. Release τ = 16.7k · 1 µF = 16.7 ms.
- Simulated (tb03, with 2 ms of contact bounce): the tone starts 2.1 ms after the press, full
  level at 4.7 ms; it fades from 4.7 to 14.5 ms after the release. Buffer output current is at
  most 3.1 mA. Bounce is filtered. The capacitor is non-polar.

### R3 – Divider output resistance must be modelled

Not a circuit change. The LTspice `DFLOP` `Rout` parameter has no effect, so an explicit 300 Ω
is used. With it, a divider output sinking 5 crosspoints sits at 0.26 V low (spec: < 1 V).

### R4 – Master summer feedback 10 kΩ → 4.7 kΩ

The summers are biased at V_REF = 2.45 V, and the card outputs only move in one direction, so
the summer output only rises: there are just 8.0 V of headroom (10.45 V saturation). With
10 kΩ / 10 kΩ, about 40 full-drawbar crosspoints that are high at the same moment clip the
summer, and ten fingers with all six drawbars (60) already exceed that. 4.7 kΩ allows about 85.
A single crosspoint at full drawbar then gives 94 mV p-p at the output jack. Only the
all-25-keys, all-drawbars cluster still clips, which is not a musical case.

### R5 – The whole organ one octave lower

Keys C3–C5, tones C2–E7, octave cards 2–7, TOS C8–B8. The crosspoint map and the backplane
staircase keep the same pins; only the card numbers and note names change. The sine filters are
the previous values moved down one card with R doubled (E96), which halves the cutoff exactly
and keeps Q.

### R6 – TOS = Raspberry Pi Pico 2 (RP2350)

12 PIO state machines (the RP2040 Pico has only 8) at 150 MHz, one per note, f = 150 MHz / (2 N).
`pull noblock` makes pitch updates glitch-free, and tune plus linear vibrato are read by the ADC
and recomputed at about 1 kHz. The 3.3 V outputs go to 12 V through three CD40109B. The
quantisation error is ≤ 0.08 cent (frequency plan in the design document, Section 5).

### R7 – Any-key detector and percussion (revision 3, replaced by R13)

A diode-OR of the 25 key lines and a spare TL074 section as comparator (threshold 3 V) tell the
Pico 2 when the first key goes down. On that edge the Pico starts a PWM envelope
(exp(−t/150 ms)). An RC filter and a ×2.43 stage turn it into 0–7.8 V, which a summing stage
adds to the 2⅔′ drawbar bus. That is the Hammond percussion: 3rd harmonic, normal level, fast
decay, single trigger, with an on/off switch. No extra crosspoints are needed.

tb08 found and fixed three problems:

- The first detector interface (clamp diodes) put 3.8 V on the Pico pin, above the RP2350
  absolute maximum. Now a series diode and a 47k/22k divider give 0 / 3.16 V.
- A 100 kΩ summing network was loaded by the op-amp input (bus 1.70 V instead of 1.95 V). Now
  the wiper follower drives a separate gain-2 summer with 10 kΩ.
- The PWM filter needed 33 nF instead of 10 nF. The real 36.6 kHz ripple on the bus is now
  0.8 mV. The first ripple measurement was a testbench artefact: a 5 µs step aliases the 27 µs
  PWM period.

### R8 – Delayed vibrato (revision 3, replaced by R13)

The same detector input lets the Pico 2 hold the vibrato depth at 0 for 300 ms after the first
key, then fade it in over 200 ms. It resets when all keys are up; a switch turns the delay off.
This is pure firmware (no extra hardware). It is modelled in plugdata (`pico_fw.pd`) and checked
there; the LTspice TOS has fixed frequencies.

### R9 – Overdrive (preamp/cabinet) stage, JFET version (R9b)

The first version (a TL074 with asymmetric diode clipping) sounded too harsh. A silicon diode
goes from off to clamping within about 100 mV, the clipped path reached ×21, and even single
notes got 15–20 % THD with a dominant 3rd harmonic. It was replaced by a "tube" preamp emulation:
two J201 common-source stages (square-law transfer like a triode, I_D 0.33 mA, drain 6.7 V,
gain 13 each). The DRIVE pot is a dual-gang control: one gang sets the JFET input level
(−10 … 0 dB), the other crossfades dry → JFET path. DRIVE 0 is therefore the clean dry signal
with no JFET noise. The JFET path is scaled to unity for single notes, and a 2nd-order 3.5 kHz
cabinet low-pass follows.

tb09 (1 kHz, measured after 2.8 s, when the 1 s coupling time constants have settled):

| Setting | Gain | H2 | H3 | THD |
| --- | --- | --- | --- | --- |
| DRIVE 1, single note (0.1 V) | −0.1 dB | −32.5 dBc | −64 dBc | 2.4 % |
| DRIVE 1, medium (0.3 V) | −0.3 dB | −22.4 dBc | −45 dBc | 7.6 % |
| DRIVE 1, full chord (1 V) | −6.6 dB | −23 dBc | −14 dBc | 21 % |

The plugdata model uses the JFET's static transfer curve from LTspice (tb09b, as a table) plus
the stage dynamics: coupling high-passes, the bias shift of the bypassed source resistor, and
gate blocking of stage 2. Gain matches within 0.23 dB, and H2/H3 within 2.7 dB, except for H2 of
full chords at high DRIVE (plugdata 3–14 dB lower: the circuit's dynamic bias asymmetry is only
partly modelled).

Revision 4 removed the overdrive from the signal path (design document, Appendix F). The
generated system netlists still contain it (outputs OUTSQD/OUTSIND, DRIVE 0); all system checks
and audio renders use the master outputs OUTSQ/OUTSIN before it, so they are unaffected.

### R10–R12 – Waveform buffers, output board, power supply (revision 4)

Block testbenches only (not part of the full-instrument run):

- tb10: waveform buffer (×4) + MIX pot + output board, AC response and mute attenuation
  (J112 corners Vgs(off) −1 / −5 V at R_DS(on) 50 Ω).
- tb10b: 1 kHz distortion and clipping at 5 V p-p and 21 V p-p, phones 32 Ω / 300 Ω.
- tb10c: power-on / power-off pop with the real V_REF generator and master summer on ramping
  rails, mute fitted / omitted.
- tb12 / tb12b: +12 V post-filter (10 µH, 47 µF) and LM317 (LT317A model) after the DC/DC
  converter: ripple rejection, output impedance, load step, start-up.

The simulation changed the output board four times: the input divider moved before the first
op-amp (an NE5532 follower clipped at 10.5 V peaks); 1 µF instead of 10 µF input coupling (the
10 µF were still settling when the mute released); a power-fail detector (without it the mute
engaged only when the rails were down to ±3 V); and a slow-unmute / fast-mute gate drive (the
hard gate edge injected a 0.12 V spike). The line buffer is an OPA2134: the NE5532 macromodel's
300 kΩ input resistance loaded the 20 kΩ divider by 0.6 dB, and a FET input is the better choice
behind that source impedance anyway.

### R13 – Analog control block (revision 5)

The Pico 2 keeps one analog input. tb08 (any-key detector, first-key envelope, percussion,
2⅔′ drawbar with the real pot network and a crosspoint) and tb13 (LFO, vibrato depth, delay
shunt, tune divider, pitch CV) verify the control block on its own:

- The envelope E (4.7 kΩ / 1N4148 / 2.2 µF / 100 kΩ) first decayed with a slow tail that held
  the vibrato back for 0.45 s. A sweep of the discharge and base resistors gave 100 kΩ /
  220 kΩ: τ 156 ms, vibrato 10 % at 317 ms, 90 % at 528 ms.
- The integrator LFO sits at its balance point in a DC operating point; the testbenches and
  the system netlists start it with `.ic V(T)=1` (in a real circuit noise does this). The `.ic`
  only seeds the first operating point: segments resumed with `.loadstate` continue the LFO
  without a restart (demo_e: no step at any boundary, LFO period 180.3–180.5 ms throughout).
- The shunt transistor shifts the DC level at its collector while it opens; the 1 µF film
  coupling keeps it off the pitch (2.4 cent mean shift during the fade-in, 0.23 cent ripple
  after it).
- Percussion by lifting the bottom of the 2⅔′ pot reproduces the revision-3 decay (−0.9 /
  −6.5 / −15.8 / −33.3 dB at 25 / 100 / 200 / 300 ms against −1 / −6.6 / −16.5 dB) without the
  DAC and the summing amplifier. The behavioural DRAWBAR_PERC block used in the system netlists
  agrees with the real pot network within 66 mV (the NE5532 macromodel's input resistance).

### R14 – System netlists follow the pitch CV (revision 5)

The key card outputs ANYN, the master card contains the control block (CONTROL), and the TOS
is instantiated in the system netlist: TOS (fixed pitch) or TOS_VCO, which follows the pitch
CV like the firmware (exponential, 150 cent, 1 ms lag; global phase `$G_PH`, so the octave
cards of `organ_cards_vco.lib` follow too). `$G_PH` starts at −413 µs, where all 84 squares sit at
a rail: started at 0, every C square and most dividers sat half-way up their rising edge, the
crosspoints and choppers behind them were half switched, and the DC operating point was only
found by LTspice's last-resort source stepping (8 min instead of 9 s). demo_d checks the percussion in the full
instrument, demo_e the delayed vibrato in the audio path.

### R15 – Inverting sine waveform buffer (revision 5)

With both waveform buffers non-inverting, the middle of the MIX pot was audibly quieter than
either end. The sine filter lags each fundamental by 90° (lowest tone of a card) to about 210°
(highest tone) against the square, so at the pot's middle the two fundamentals partly or almost
fully cancel. tb14 (AC, card 4 filter, the whole square and sine paths into the pot and the
102 kΩ line input): middle against the square end −3.2 dB at C4, −18.5 dB at A4, worst
−21.6 dB. The sine waveform buffer is now inverting (10 kΩ / 39 kΩ, ×−3.9; the 10 kΩ input
resistor doubles as the R of the 1 µF high-pass): the lag becomes −90° … +30°, the middle stays
within 2.3 dB of the ends (C4 −2.3, A4 −0.1 dB) and the sine end is within ±0.7 dB of the
square end. All octave cards share the filter shape, so this holds for every card; the
remaining dip at the bottom tone of a card is the ordinary dip of a linear crossfade.
tb11 uses the inverting buffer too; the plugdata patch inverts the sine in its MIX crossfade.

## Figures

![Key buffer envelope](results/figures/envelope.png)
![Sine filters](results/figures/sine_filters.png)
![Key C3 on the cards](results/figures/key_c3_cards.png)
![Master outputs, key C3](results/figures/key_c3_master.png)

## Block results

See [results/block_results.md](results/block_results.md) (all PASS). Highlights:

| Block | Result |
| --- | --- |
| Crosspoint (tb01) | I_T = 134 µA at V_D = 10 V, 54 µA at 6 V (−7.9 dB), 0 at 2 V. The Falstad value of 113 µA came from its diode model. A released crosspoint draws 0.52 mA. |
| Chopper (tb02) | one crosspoint = 0.2 V p-p square at the mixer; idle leakage ≤ −89 dB with C_L (R1) |
| Key buffer (tb03) | see R2 |
| Drawbar (tb04) | Bus 1.93–9.76 V under the full 12.7 mA load. On ±12 V the NE5532 runs out of headroom at the top: −0.3 dB at full drawbar, harmless. |
| V_REF (tb04) | 2.449 V, unaffected by load |
| Sine filters (tb05) | ripple 0.8–1.2 dB, 3rd harmonic ≤ −31.2 dBc (card 7: −47.7 dBc). Monte-Carlo with 1 % R and 2 % C: ≤ −30.4 dBc, ripple ≤ 1.3 dB. |
| Divider chain (tb06) | Pico C8 → C2 exact (0.0002 cent); 50 % duty; 0.26 V low under load |
| Master summer (tb07) | 0.00 dB per input; output high-pass at 15.8 Hz |
| Any-key detector (tb08) | ANYN ±10.48 V; low 1.85 ms after the first key, high 13.6 ms after the last release; legato holds it low |
| Percussion (tb08) | E idle 9.36 V, τ 156 ms, recharge 100 % in 100 ms; 2⅔′ tone −0.9 / −6.5 / −15.8 / −33.3 dB at 25 / 100 / 200 / 300 ms re the full bus |
| Vibrato and pitch CV (tb13) | LFO 3.41–9.49 Hz, ±4.93 V; ±16.5 cent at full depth, 0.14 cent while shunted; delay 10 % / 90 % at 317 / 528 ms; tune ±50.7 cent |
| Overdrive (tb09) | see R9 |
| Waveform buffer, output board (tb10) | ×3.81 to the MIX pot; line 0.46 V rms nominal / 1.95 V rms max; phones 32 Ω 65 mA peak max; THD ≤ 0.0013 %; mute −51.7 dB, power-on pop 194 → 0.5 mV, power-off pop 425 → 19 mV |
| MIX pot (tb14) | fundamental at the middle vs the square end, card 4 tones C4–C5: rev. 4 (sine buffer non-inverting) −3.2 … −21.6 dB, rev. 5 (inverting) −0.1 … −2.3 dB; sine end within ±0.7 dB |
| +12 V supply (tb12) | ≥ 58 dB rejection of the DC/DC output; 0.6 mV p-p residual of 100 mV p-p at 300 kHz; 26 mV for a 200 mA load step |

## System results

See [results/system_results.md](results/system_results.md) (all PASS). All checks run on the
complete instrument:

| Check | Result |
| --- | --- |
| Key → tone mapping (sys01: each of the 25 keys alone, all drawbars) | every key sounds exactly its 6 tones (key + −12/0/+12/+19/+24/+28), on the right card; the generated backplane staircase is correct |
| Level of every one of the 150 crosspoints | −0.37 … −0.21 dB relative to one crosspoint (spread 0.16 dB) |
| 3rd harmonic on the card sine outputs, all keyed tones | −31.2 dBc worst case (lowest tone of each card) … −58 dBc |
| Two crosspoints feeding one tone (C3 + C4) | +5.67 dB (ideal +6.02) |
| Idle, no key pressed (with R1) | −74.8 dB on the noisiest card output; 13 µV rms at the master square output |
| All 25 keys + all drawbars | card mixers stay in range (card 5 lowest: −5.2 V); drawbar bus 9.87 V; the master summer clips as expected for 150 crosspoints (R4) |
| C3 + C4 with all drawbars | master summer at 3.45 V, far from saturation |
| 35 ms after releasing everything | −73 dB |
| Drawbar law (8′ stepped 0…1) | 0: −94 dB, 0.1: −65 dB, 0.2: −24.5 dB, 0.5: −7.9 dB, 1.0: −0.3 dB. The first 15 % of pot travel is dead (bus below 3 V) |
| Percussion (demo_d: staccato C4 E4 G4, legato C5–B4–A4, chord) | ANYN low 1.83–1.85 ms after each first key and held low through the legato line; E back at 9.36 V at every trigger; 2⅔′ bus lifted to 9.76 V; G5 of C4 −1.5 dB just after the key, −13.8 dB 150 ms later; legato B4 −28.1 dB (no new attack) |
| Delayed vibrato (demo_e: staccato C4 E4 G4, then a chord held 1.6 s; DEPTH 1, RATE 0.6) | staccato notes 0.29 cent p-p; chord 0.3 cent p-p in its first 200 ms, 34.0 cent p-p at full depth; rate 5.54 Hz; 10 % / 90 % of full depth 344 / 538 ms after the chord; TOS C8 follows the pitch CV (34.7 cent p-p, 0.15 cent rms tracking error) |

## Audio samples

[results/audio](results/audio) holds 48 kHz WAVs rendered from the LTspice runs of the full
instrument (master square and master sine output, 2.5 V = 0 dBFS, no normalisation):

| File | Content |
| --- | --- |
| `demo_a_chords_*.wav` | C – F – G7 – C chords in the C3 octave, drawbars 16′ 8′ 4′ |
| `demo_b_melody_*.wav` | arpeggio C4…C5, drawbars 8′ full, 2⅔′ ¾, 1⅗′ 0.6 |
| `demo_c_registration_*.wav` | C3–E3–G3 held while the drawbars are pulled out one by one (8′, 16′, 4′, 2⅔′, 2′, 1⅗′) every 250 ms |
| `demo_d_percussion_*.wav` | percussion (control block) with drawbars 16′ 8′: C4 E4 G4 staccato (each retriggers), legato C5–B4–A4 (one trigger), chord C3 G3 C4 |
| `demo_e_vibrato_*.wav` | delayed vibrato and percussion, drawbars 16′ 8′ 4′ (0.6): C4 E4 G4 staccato (no vibrato), then the chord C4 E4 G4 C5 held 1.6 s (vibrato fades in after about 0.3 s, ±17 cent at 5.5 Hz); TOS and dividers follow the pitch CV |
| `<demo>_sine_drive0.5/1.0.wav` | the demos (sine output) played through the simulated JFET overdrive stage at DRIVE 0.5 / 1.0 (LTspice wavefile source, `make_overdrive_audio.py`) |

## Realtime model (plugdata)

[plugdata/](plugdata) contains a playable Pure Data / plugdata model of the same circuit,
generated from the same spec: one abstraction per circuit block, diodes as `min~`/`max~`
clamps, band-limited raw squares, and the revision-5 control block (first-key envelope,
percussion, triangle LFO, vibrato shunt) with the exponential pitch law of the Pico 2. Each test patch replays an
LTspice scenario, and the result is compared in
[results/plugdata_vs_ltspice.md](results/plugdata_vs_ltspice.md): the drawbar law matches within
0.1 dB (above position 0.2), the summing within 0.1 dB, and the full-polyphony card levels
within 0.4 V; the overdrive matches tb09 within 0.23 dB in gain. The control block holds the
vibrato back after the first key (±0.12 Hz 50–290 ms after it, full ±16.5 cent later) and
triggers the percussion once per phrase; the demo_d and demo_e renders match LTspice in rms
envelope within a median of 0.1 dB. Details: [plugdata/README.md](plugdata/README.md).

## Open items (not covered by the simulation)

- Pico 2 firmware on hardware, CD40109B level shifters and +5 V supply (the simulation uses
  ideal sources at the quantised frequencies; TOS_VCO follows the pitch CV without the
  quantisation to whole clock cycles).
- Backplane crosstalk of the 12 V raw squares into V_REF and the card outputs depends on the
  layout; check it at the PCB stage.
- Op-amp models are typical-value macromodels, not vendor models.
