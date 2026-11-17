# Simulation (LTspice)

Simulation of the complete instrument at transistor-free, component level:
every one of the 150 crosspoints, 65 choppers, 72 dividers, 25 key buffers,
6 drawbar buffers, 6 mixers, 12 Sallen-Key stages, V_REF and the master
summers is in the netlist. The design document is the specification. Where
the simulation showed that a part of it would not work as intended with
real component behaviour, the circuit was revised. Those revisions are
listed below, with their reasons.

## Approach

1. **Models** ([ltspice/lib/organ_models.lib](ltspice/lib/organ_models.lib)).
   1N4148 from the LTspice standard library, including its junction
   capacitance (4 pF) and reverse recovery. LTspice ships no TL074, NE5532 or
   CD4013 model, so:
   - TL07x and NE5532 use LTspice's documented `UniversalOpAmp2` level-2
     macromodel with datasheet-typical gain-bandwidth, slew rate, output
     headroom and **output current limit** (26 mA / 38 mA).
   - A CD4013 half is the LTspice `DFLOP` primitive at 12 V logic with a
     300 Ω output resistance.
   - The TOS is ideal: 12 equal-tempered 0/12 V squares C9–B9 with 300 Ω
     source resistance (see open items).
2. **Blocks** ([ltspice/lib/organ_blocks.lib](ltspice/lib/organ_blocks.lib)),
   each verified on its own by a testbench in [ltspice/tb](ltspice/tb).
3. **Cards and system are generated**
   ([tools/gen_organ.py](tools/gen_organ.py)). The crosspoint map and the
   backplane key staircase are not typed in. They are derived from the two
   rules of the design document (tone = key + footage offset; key-window pin
   p on card n carries key 12n + p − 16), and the result is asserted against
   the Section 6 table: 150 crosspoints, 12/24/30/45/33/6 per card, 65 tones
   C3–E8, identical pin ranges.
4. **Scenarios**: [tools/scenarios.json](tools/scenarios.json) describes key
   presses and drawbar settings over time. The generator writes one
   full-instrument netlist per scenario into [ltspice/system](ltspice/system).
5. **Checks** are scripted ([tools/verify_blocks.py](tools/verify_blocks.py),
   [tools/analyze_system.py](tools/analyze_system.py)) and write
   [results/block_results.md](results/block_results.md) and
   [results/system_results.md](results/system_results.md).
6. **Audio**: [tools/make_audio.py](tools/make_audio.py) renders the master
   square and sine outputs of the demo scenarios to WAV in
   [results/audio](results/audio).

A full-system run costs about 1.7 s of CPU per simulated millisecond
(roughly 565 000 square-wave edges per second of organ time), so a 1.7 s
audio demo takes about 45–60 min.

## Design revisions found by simulation

### R1 – Tone-node capacitor C_L = 220 pF (C0G) per tone (65 parts)

The Falstad check reported ≤ −132 dB with no key pressed, but its diodes
have no capacitance. With the real 1N4148 (C_j ≈ 1.5–4 pF), every rising
12 V edge of a raw square couples through D_S into the floating tone node
of an *idle* tone. The node is lifted until D_O conducts, and a charge packet
goes into the mixer at every period. Leakage grows with frequency: E8 idles
at **−53.5 dB** and C5 at −73 dB relative to one crosspoint at full drawbar
(tb02). All 65 tones leak all the time, which would be audible as a whine
when no key is pressed.

A 220 pF capacitor from each tone node to AGND makes the coupled step only
about 0.1 V, so D_O never conducts. Idle leakage drops to **−84 dB** (E8)
and −106 dB (C5) (tb02b). The cost is a slower rise of the tone node while
a key is held, which matters only for the top tone at the lowest drawbar
level: −0.6 dB at E8, V_D = 4 V (tb02b). 100 pF (−77 dB) or 470 pF (−90 dB,
−1.8 dB loss) are the alternatives.

### R2 – Key buffer: envelope RC moved to the TL074 input

Document circuit: TL074 follower → 100 Ω → key line with 100 µF to GND.
With a realistic op-amp model (tb03):

- A full swing into 100 µF through 100 Ω needs 125 mA. The TL074 limits at
  about 26 mA, so it sits in short-circuit current limit for about 45 ms on
  every key press and release. Twenty-five keys would draw about 0.65 A
  spikes from the ±12 V rails.
- The key line slews linearly at about 0.26 V/ms. The tone only starts when
  the key line passes about 3 V: **17 ms after the key press**, with full
  level at 33 ms. That latency is very noticeable on a keyboard.
- The 100 µF electrolytic sits at −2 V (reverse biased) whenever the key is
  released.

Revised circuit: the RC is at the buffer input, and the buffer drives the key
line directly.

```
+12 V --contact--3.3k--+--------(+)TL074---- key line
                       |         (-)--'
     -12 V --100k------+
       GND ---20k------+
       GND ---1u film--+
```

- Released: −2.0 V (unchanged). Pressed: +9.7 V.
- Attack τ = (3.3k ∥ 16.7k) · 1 µF = 2.8 ms. Release τ = 16.7k · 1 µF = 16.7 ms.
- Simulated (tb03, with 2 ms of contact bounce): the tone starts 2.1 ms after
  the press, full level at 4.7 ms; it fades from 4.7 to 14.5 ms after the
  release. Buffer output current is at most 3.1 mA (static sink of 6 released
  crosspoints). Bounce is filtered. The capacitor is non-polar.
- Attack and release can be tuned independently: the contact resistor sets
  the attack, and the 100k/20k divider (scaled together) sets the release.

### R3 – Divider output resistance must be modelled

Not a circuit change. The LTspice `DFLOP` `Rout` parameter has no effect, so
an explicit 300 Ω is used. With it, a divider output sinking 5 crosspoints
sits at 0.27 V low (spec: < 1 V). The chopper margin holds.

## Block results

See [results/block_results.md](results/block_results.md) (all PASS). Highlights:

| Block | Result |
| --- | --- |
| Crosspoint (tb01) | I_T = 134 µA at V_D = 10 V, 54 µA at 6 V (−7.9 dB), 0 at 2 V. Matches the estimate (V_D − 3.65 V)/49 kΩ; the Falstad value of 113 µA came from its diode model. A released crosspoint draws 0.52 mA. |
| Drawbar (tb04) | Bus 1.93–9.76 V under the full 12.7 mA load. On ±12 V the NE5532 runs out of headroom at the top (wiper 9.99 V): −0.3 dB at full drawbar, harmless. |
| V_REF (tb04) | 2.449 V, unaffected by load |
| Sine filters (tb05) | Section 8 values confirmed: ripple 0.8–1.25 dB, 3rd harmonic ≤ −31.2 dBc (card 8: −47.6 dBc). Monte-Carlo with 1 % R and 2 % C: ≤ −30.4 dBc, ripple ≤ 1.3 dB. |
| Divider chain (tb06) | C9 → C3 exact; 50 % duty |
| Master summer (tb07) | 0.00 dB per input; output high-pass at 15.8 Hz |

## System results

SYSTEM_RESULTS_PLACEHOLDER

## Open items (not covered by the simulation)

- **TOS chip and frequency range.** The design needs C9–B9 (8.37–15.8 kHz)
  from the TOS. Classic TOS chips (MK50240 / AY-1-0212 family) produce the
  top octave around C8–C9 from a 2 MHz clock, so C9–B9 needs about 4 MHz,
  which may be outside the chip's rated clock. Check the datasheet of the
  chosen chip. The alternatives are a microcontroller TOS (for example 12
  timer outputs, or one fast MCU generating all 12 squares), or a TOS at
  C8–B8 with card 8's divider bypassed (which breaks the identical-card
  rule). The simulation uses ideal sources.
- Backplane crosstalk of the 12 V raw squares into V_REF and the card
  outputs depends on the layout; check it at the PCB stage.
- Op-amp models are typical-value macromodels, not vendor models.
- Power: with all keys released and all drawbars full, the drawbar buses
  source 6 × 12.7 mA into the key buffers; size the ±12 V supply for this
  quiescent load.
