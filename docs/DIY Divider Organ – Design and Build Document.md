# DIY Divider Organ – Design and Build Document

Nov 17, 2026 · @Amon Benson

## 1. Overview

The instrument is a 25-key divider organ with six drawbars. It uses DC keying through a diode crosspoint matrix and provides a square output and a sine output.

| Item | Value |
| --- | --- |
| Keyboard | 25 keys, C4–C6 (MIDI 60–84) |
| Drawbars | 16′, 8′, 4′, 2⅔′, 2′, 1⅗′ |
| Tone generation | TOS (C9–B9) and divider chain down to C3 |
| Tones used | 65 (C3–E8) |
| Crosspoints | 150 (25 keys × 6 footages) |
| Outputs | square output, sine output |
| Supply | ±12 V, GND |
| Diodes | 1N4148 throughout |
| Construction | 6 octave cards, 1 key card, 1 master card on a backplane with DIN 41612 connectors (96 pins) |

All values in this document were verified by simulation (ngspice or Falstad CircuitJS) unless they are marked **(not simulated)**. Section 10 lists what was verified and what is still open.

Reading order: Section 2 fixes the vocabulary. Sections 3–5 explain the circuit. Sections 6–9 turn it into hardware. Section 11 keeps the background discussion that led to the design.

## 2. Terminology

Each concept has exactly one term in this document. Pitches use scientific pitch notation in 12-tone equal temperament: C4 = 261.63 Hz = MIDI 60, A4 = 440 Hz.

| Term | Symbol | Meaning |
| --- | --- | --- |
| TOS | – | Top-octave synthesizer chip. Produces the 12 raw squares C9–B9. |
| divider | – | One flip-flop stage (half of a CD4013) that halves the frequency of a raw square. |
| divider chain | – | The dividers of all octave cards in series: TOS → octave 8 → … → octave 3. |
| raw square | SQ\_\<tone> | The 0–12 V square wave of one tone, from the TOS or a divider. |
| tone | – | One generator pitch. 65 tones are used (C3–E8). |
| key | – | One of the 25 keys (C4–C6). |
| footage | – | 16′, 8′, 4′, 2⅔′, 2′, 1⅗′. Each footage adds a fixed number of semitones to the key: −12, 0, +12, +19, +24, +28. |
| drawbar | – | The control for one footage. |
| drawbar voltage | V\_D | DC voltage set by a drawbar, 2.0 V (off) to 10.0 V (full). |
| drawbar bus | – | The backplane line that carries one drawbar voltage to all octave cards. |
| key line | – | The line that carries the key voltage from the key card to all crosspoints of that key. |
| key voltage | V\_K | −2 V (released) or ≥ +10 V (pressed). |
| envelope RC | – | 100 Ω in series and 100 µF to GND on each key line. Gives attack and release. |
| crosspoint | – | The circuit that lets one key feed one tone at one footage: source resistor, feed resistor, clamp diode, feed diode. |
| source resistor | R\_A | Drawbar bus → clamp node. |
| clamp node | Y | Node between source resistor and feed resistor. |
| clamp diode | D\_C | Clamp node → key line (cathode at key line). |
| feed resistor | R\_B | Clamp node → feed diode. Sets the tone current. |
| feed diode | D\_F | Feed resistor → tone node. |
| tone node | L\_\<tone> | The node where all feed diodes of one tone meet. |
| chopper | – | Steering diode plus output diode of one tone. Switches the tone current at the tone frequency. |
| steering diode | D\_S | Tone node → raw square (cathode at raw square). |
| output diode | D\_O | Tone node → mixer input. |
| tone current | I\_T | Current through one crosspoint while the key is pressed. |
| mixer | – | Transimpedance op-amp on an octave card. Turns the sum of tone currents into a voltage. |
| mixer input | – | Inverting input of the mixer. Held at V\_REF. |
| reference voltage | V\_REF | 2.45 V. Bias of every mixer input and of all later stages. |
| sine filter | – | 4th-order Chebyshev low-pass on each octave card. |
| square output / sine output | – | Output of an octave card, or of the master card when written “master square output” / “master sine output”. |
| octave card | – | Plug-in card that produces all tones of one octave n (n = 3 … 8). |
| key card | – | Plug-in card with the 25 key buffers and envelope RCs. |
| master card | – | Plug-in card with TOS, drawbar buffers, V\_REF buffer and the output stages. |
| backplane | – | Board that connects all cards. |
| slot | – | One connector position on the backplane. |
| key window | – | The 52 key pins of an octave card connector (pins p = 0 … 51). |
| key staircase | – | Backplane wiring that maps each key to the key windows, shifted by 12 pins per slot. (Wersi calls the equivalent harness “Verharfung”.) |
| DC step | – | Change of the average output voltage when a key is pressed or released. |
| key click | – | Audible transient caused by a hard key on/off. |

Terms used only in the background appendix (keyer, busbar, formant filter, filter group) are defined there.

## 3. Architecture

The organ uses DC keying: the drawbars produce DC voltages before the key matrix, the keys switch these DC voltages, and each tone turns its summed DC current into a square wave with a diode chopper. No audio signal passes through a key or a drawbar.

Signal path:

1. The TOS and the divider chain produce one raw square per tone (0–12 V).
2. Each drawbar sets a drawbar voltage V\_D (2.0–10.0 V). A buffer drives it onto the drawbar bus.
3. Each key contact drives a key buffer. Its output passes the envelope RC and becomes the key line.
4. Each crosspoint passes a tone current I\_T ≈ (V\_D − 3.5 V) / (R\_A + R\_B) while its key is pressed, and nothing while it is released.
5. All crosspoints of one tone feed the same tone node. The chopper of that tone sends the summed current to the mixer input while the raw square is high, and into the divider output while it is low.
6. Each octave card has one mixer. Its output is the card square output; the sine filter turns it into the card sine output.
7. The master card sums the six card outputs into the master square output and the master sine output.

&#91;embedded content: signal flow · key card, master card, octave card\]

The octave card holds everything from the crosspoints to the sine filter; only DC voltages and raw squares enter it.

### Why the drawbars sit before the key matrix

| Aspect | Drawbars after the key matrix (audio keying) | Drawbars before the key matrix (DC keying, chosen) |
| --- | --- | --- |
| What a key switches | the audio raw square | a DC voltage |
| Key click | hard on/off of an audio signal plus a DC jump | removed by one envelope RC per key |
| Contact quality | dirty contacts crackle | uncritical, only DC flows |
| Sine filtering | each footage busbar spans 2–3 octaves → must be split into several filter groups per footage | tones are grouped by octave → one sine filter per octave card |
| Drawbar | potentiometer in the audio path | DC voltage, can later be set by a DAC or stored as presets |
| Mixing accuracy | exact | exact, because each crosspoint delivers a current into a virtual ground (verified: two crosspoints add up to +6.08 dB) |

Section 4 describes the crosspoint and the chopper; the schematic of one complete signal path is at the end of Section 5.

## 4. Crosspoint and chopper

A crosspoint is two resistors and two diodes; a chopper is two diodes per tone. Together they act as a current switch: the drawbar sets the tone current, the key decides whether it flows, and the raw square decides whether it reaches the mixer.

Connections (every diode is a 1N4148, written anode → cathode):

- Crosspoint: drawbar bus → R\_A → clamp node Y → R\_B → D\_F → tone node L. D\_C: clamp node Y → key line.
- Chopper: D\_S: tone node L → raw square of that tone. D\_O: tone node L → mixer input.
- All crosspoints of one tone share one tone node and one chopper.

| Part | Value | Note |
| --- | --- | --- |
| R\_A (source resistor) | 22 kΩ | sets the current a released key draws; 10 kΩ also works but overloads the drawbar buffers |
| R\_B (feed resistor) | 27 kΩ | R\_A + R\_B = 49 kΩ sets the tone current |
| D\_C, D\_F, D\_S, D\_O | 1N4148 |  |

### Operating states

| State | What happens |
| --- | --- |
| Key released | V\_K = −2 V. D\_C conducts and holds Y at −1.4 V, so D\_F blocks. No tone current. |
| Key pressed, raw square high | V\_K ≥ +10 V, so D\_C blocks. I\_T flows through R\_A, R\_B, D\_F, D\_O into the mixer input (held at V\_REF = 2.45 V). L sits at ≈ 2.95 V, below the raw square, so D\_S blocks. |
| Key pressed, raw square low | D\_S conducts and pulls L to ≈ 0.5 V, below V\_REF, so D\_O blocks. I\_T flows into the divider output instead; the mixer sees nothing. |
| Key ramping (envelope RC) | While V\_K rises from −2 V, D\_C limits Y to V\_K + 0.6 V. The tone current therefore grows smoothly instead of switching. |

### Levels and currents

- Tone current: I\_T ≈ (V\_D − 3.5 V) / (R\_A + R\_B). Simulated with R\_A = 22 kΩ and R\_B = 27 kΩ: 113 µA at V\_D = 10 V, 37 µA at 6 V, 0 at 2 V (the estimate gives 133 µA at 10 V).
- The raw square must be at least 3.5 V high and at most 1 V low. CD4013 dividers on +12 V give 0–12 V, which works; the output level does not depend on the raw square amplitude.
- V\_REF must lie between the low level of the raw square + 1 V and the high level − 1 V. 2.45 V satisfies this for raw squares of 0–5 V and 0–12 V.
- A released key draws (V\_D + 1.4 V) / R\_A through each of its crosspoints: 0.52 mA at full drawbar with R\_A = 22 kΩ. Each key line therefore sinks up to 3.1 mA (6 crosspoints), and each drawbar bus sources up to 13 mA (25 crosspoints).
- Each divider output sinks the tone current of its tone while low: at most 5 crosspoints × 133 µA = 0.7 mA.

The complete schematic of one signal path follows in Section 5.

## 5. Supporting circuits

Everything around the crosspoints is standard op-amp circuitry on ±12 V. All stages after the mixers are DC-coupled and referenced to V\_REF; only the master outputs have a coupling capacitor.

### Key buffer and envelope RC (key card, 25×)

- Input node: 100 kΩ to −12 V and 20 kΩ to GND hold it at −2.0 V. The key contact connects it to +12 V through 1 kΩ (≈ +11 V).
- Buffer: one TL074 section as voltage follower. Output: −2 V released, ≈ +10.5 V pressed (op-amp swing limit). **(not simulated)**
- Envelope RC: 100 Ω in series, 100 µF to GND. The node after it is the key line.
- Simulated envelope (Section 10): full level about 19 ms after the key press; 9 % left 19 ms and 2 % left 35 ms after the release.

### Drawbar buffer (master card, 6×)

- +12 V → 2.4 kΩ → 10 kΩ linear potentiometer → 2.4 kΩ → GND gives 1.95–10.05 V at the wiper. **(not simulated)**
- Buffer: voltage follower. Use an NE5532 (2 per IC): a drawbar bus sources up to 13 mA, too much for a TL074.
- Below ≈ 3 V a drawbar is fully off; the off end at 2 V leaves margin.

### Reference voltage V\_REF (master card)

- +12 V → 39 kΩ → node → 10 kΩ → GND gives 2.45 V; 10 µF at the node; one op-amp follower drives the V\_REF bus.
- Each octave card decouples V\_REF with another 10 µF.

### Mixer (octave card, 1× per card)

- One TL074 section. Inverting input = mixer input (all output diodes of the card). Non-inverting input = V\_REF.
- Feedback: R\_F = 1.5 kΩ parallel C\_F = 4.7 nF **(not simulated; verified: 10 kΩ parallel 1 nF)**.
- Output = V\_REF − R\_F · (sum of tone currents). One crosspoint at full drawbar gives a 0.2 V square. R\_F = 1.5 kΩ keeps octave card 6 (45 crosspoints) out of clipping even with all drawbars full.
- This output is the card square output.

### Sine filter (octave card)

- Two unity-gain Sallen-Key low-pass stages in series, forming a 4th-order Chebyshev low-pass with 1 dB ripple. Input: card square output. Output: card sine output.
- Per stage: input → R → node → R → non-inverting input; C1 from the node to the op-amp output; C2 from the non-inverting input to GND; output tied to the inverting input.
- Component values per octave card: Section 8. Use 1 % resistors and 2 % film or C0G capacitors: the first stage has Q = 3.56 and is sensitive to tolerances.

### Master outputs (master card)

- Square summer and sine summer: inverting summers with the non-inverting input at V\_REF, 10 kΩ input resistor per octave card (trim here to balance the octaves), 10 kΩ feedback. **(not simulated)**
- Each master output: 1 µF in series and 10 kΩ to GND (high-pass at 16 Hz). This removes V\_REF and the slow DC step.

Schematic of one complete signal path (one key, one drawbar, one crosspoint, one chopper, mixer):

&#91;image: Signal path: drawbar buffer, key buffer with envelope RC, crosspoint, chopper and mixer\]

## 6. Crosspoint map

The 150 crosspoints fall on six octave cards with 12, 24, 30, 45, 33 and 6 crosspoints. The table lists, per octave card and footage, which tones are fed by which keys and on which key window pins those keys arrive.

Rule: tone = key + footage offset (16′ −12, 8′ 0, 4′ +12, 2⅔′ +19, 2′ +24, 1⅗′ +28 semitones). On octave card n, the crosspoint for tone index i (C = 0 … B = 11) and a footage with offset o uses key window pin p = i − o + 28.

| Octave card | Footage | Tones | Keys | Crosspoints | Key window pins |
| --- | --- | --- | --- | --- | --- |
| 3 | 16′ | C3–B3 | C4–B4 | 12 | 40–51 |
| 4 | 16′ | C4–B4 | C5–B5 | 12 | 40–51 |
| 4 | 8′ | C4–B4 | C4–B4 | 12 | 28–39 |
| 5 | 16′ | C5 | C6 | 1 | 40 |
| 5 | 8′ | C5–B5 | C5–B5 | 12 | 28–39 |
| 5 | 4′ | C5–B5 | C4–B4 | 12 | 16–27 |
| 5 | 2⅔′ | G5–B5 | C4–E4 | 5 | 16–20 |
| 6 | 8′ | C6 | C6 | 1 | 28 |
| 6 | 4′ | C6–B6 | C5–B5 | 12 | 16–27 |
| 6 | 2⅔′ | C6–B6 | F4–E5 | 12 | 9–20 |
| 6 | 2′ | C6–B6 | C4–B4 | 12 | 4–15 |
| 6 | 1⅗′ | E6–B6 | C4–G4 | 8 | 4–11 |
| 7 | 4′ | C7 | C6 | 1 | 16 |
| 7 | 2⅔′ | C7–G7 | F5–C6 | 8 | 9–16 |
| 7 | 2′ | C7–B7 | C5–B5 | 12 | 4–15 |
| 7 | 1⅗′ | C7–B7 | G♯4–G5 | 12 | 0–11 |
| 8 | 2′ | C8 | C6 | 1 | 4 |
| 8 | 1⅗′ | C8–E8 | G♯5–C6 | 5 | 0–4 |

Tones in use: all 12 tones on octave cards 3–7, only C8–E8 on octave card 8. A chopper is fitted only for tones in use (65 in total). The 2⅔′ and 1⅗′ tones are equal-tempered approximations of the pure fifth and third harmonics.

## 7. Card partitioning

Decision: one octave card per generator octave (3–8), all six built on the same PCB, one mixer and one sine filter per octave card, dividers on the octave cards, and the key staircase on the backplane. The tables record the alternatives that were rejected.

### What one card contains

| Option | Advantages | Disadvantages | Verdict |
| --- | --- | --- | --- |
| One card per tone octave | tone node, chopper, mixer and sine filter of a tone stay on one card; only DC crosses the backplane | uneven load (6 to 45 crosspoints) | chosen |
| One card per footage | close to the Hammond layout | tone nodes (sensitive summing nodes) would cross the backplane; each footage spans 3 octaves, so the sine filter would have to be split | rejected |
| One card per key octave | key lines stay local | tone nodes cross the backplane; very uneven (the C6 card has 6 crosspoints) | rejected |
| Balanced crosspoint count | equal card size | tones split across cards: duplicate choppers, mixed filter groups | rejected |

### Which tones share a mixer

| Option | Verdict |
| --- | --- |
| One mixer per tone | 65 op-amps, rejected |
| One mixer per half octave | better sine (see below) for +1 TL074 per card; optional upgrade |
| One mixer per octave card | chosen: the mixer group is also the sine filter group |
| One mixer for everything | no sine filtering possible, rejected |

### Sine filter

Worst case over the notes of a group; the levels include the −9.5 dB third harmonic and −14 dB fifth harmonic of the raw square.

| Option | 3rd harmonic | 5th harmonic | Op-amps per card |
| --- | --- | --- | --- |
| Passive RC ladder through all cards (Wersi style) | −26 to −37 dB, only with per-tone level correction | – | 1 |
| Octave group, 4th-order Butterworth | −24 dB | −46 dB | 3 |
| Octave group, 4th-order Chebyshev 1 dB | −31 dB | −57 dB | 3 (chosen) |
| Half-octave groups, 4th-order Chebyshev 1 dB | −45 dB | −69 dB | 8 |

The passive ladder saves little, because the mixer is needed anyway. It also ties the cards to a fixed order and needs a level correction for every tone.

### Divider location

| Option | Verdict |
| --- | --- |
| Dividers on the octave cards (each card halves the 12 raw squares of the card above) | chosen: only 12 short lines between neighbouring slots |
| Separate generator card | 72 raw squares across the backplane, but card order free; rejected |

Consequence of the choice: slot order is fixed, and an empty octave-card slot needs a bridge card, otherwise all lower octaves fall silent.

### Identical or individual PCBs

Identical PCBs are possible because the key staircase on the backplane shifts the keys by 12 pins per slot. Each footage then lands on the same key window pins on every octave card (Section 9). Only the fitted crosspoints and the sine filter capacitors differ between cards.

## 8. Octave card design

Each octave card carries 7 ICs (6 × CD4013, 1 × TL074), a 72-position crosspoint matrix and 12 chopper positions. Only the positions listed in Section 6 are fitted; unfitted positions draw no current.

| Block | Parts | Note |
| --- | --- | --- |
| Dividers | 6 × CD4013 on +12 V | input: 12 raw squares of octave n+1; output: 12 raw squares of octave n, to the own choppers and to the next slot |
| Crosspoint matrix | per fitted position: R\_A, R\_B, D\_C, D\_F | 12 tones × 6 footages = 72 positions |
| Choppers | per tone in use: D\_S, D\_O | 12 positions |
| Mixer | TL074 section 1, R\_F 1.5 kΩ ∥ C\_F 4.7 nF | output = card square output |
| Sine filter | TL074 sections 2 and 3, values below | output = card sine output |
| Spare | TL074 section 4 | optional buffer for the card square output |
| Decoupling | 100 nF per IC, 10 µF per supply rail, 10 µF on V\_REF |  |

Whole instrument: 150 × R\_A, 150 × R\_B, 430 × 1N4148 (300 in crosspoints, 130 in choppers).

### Sine filter values

Cutoff fc = 1.05 × highest tone of the card (E8 on octave card 8). Stage 1 has Q = 3.56, stage 2 has Q = 0.79. Both stages use two equal resistors R. The values are rounded to E96 (R) and E12 (C); the last two columns are calculated with the rounded values.

| Octave card | fc (Hz) | Stage 1: R / C1 / C2 | Stage 2: R / C1 / C2 | 3rd harmonic | Ripple across the octave |
| --- | --- | --- | --- | --- | --- |
| 3 | 259 | 15.8 kΩ / 270 nF / 5.6 nF | 15.4 kΩ / 120 nF / 47 nF | −31.1 dB | 0.8 dB |
| 4 | 519 | 15.4 kΩ / 150 nF / 2.7 nF | 13.7 kΩ / 68 nF / 27 nF | −31.5 dB | 1.1 dB |
| 5 | 1037 | 14.0 kΩ / 82 nF / 1.5 nF | 16.2 kΩ / 27 nF / 12 nF | −31.1 dB | 1.2 dB |
| 6 | 2074 | 16.2 kΩ / 33 nF / 680 pF | 15.8 kΩ / 15 nF / 5.6 nF | −31.3 dB | 0.8 dB |
| 7 | 4149 | 14.7 kΩ / 18 nF / 390 pF | 14.0 kΩ / 8.2 nF / 3.3 nF | −31.6 dB | 0.7 dB |
| 8 | 5538 | 14.3 kΩ / 15 nF / 270 pF | 15.4 kΩ / 5.6 nF / 2.2 nF | −47.4 dB | 1.1 dB |

C1 is the capacitor from the node between the two resistors to the op-amp output; C2 goes from the non-inverting input to GND. These values are calculated, not simulated.

## 9. Backplane

The backplane has eight slots in a fixed order with DIN 41612 connectors (3 rows × 32 pins). It carries the key staircase, the drawbar buses, V\_REF, the divider chain between neighbouring octave cards, the card outputs to the master card, and power.

### Slots

| Slot | Card | Connections |
| --- | --- | --- |
| 1 | master card | TOS (12 raw squares C9–B9 to slot 3), 6 drawbar buses, V\_REF bus, 6 card square outputs and 6 card sine outputs in, master outputs to the jacks, power input |
| 2 | key card | 25 key lines out to the key staircase; ribbon cable to the keyboard |
| 3 | octave card 8 | raw squares in from the TOS |
| 4 – 8 | octave cards 7, 6, 5, 4, 3 | raw squares in from the slot to the left |

### Octave card connector pinout (identical for all six octave-card slots)

| Pins | Signal | Wiring on the backplane |
| --- | --- | --- |
| a1–a32 | key window p = 0–31 | key staircase |
| b1–b20 | key window p = 32–51 | key staircase |
| b21–b26 | drawbar buses 16′, 8′, 4′, 2⅔′, 2′, 1⅗′ | bused to all slots |
| b27 | V\_REF | bused to all slots |
| b28 | card square output | own line to the master card |
| b29 | card sine output | own line to the master card |
| b30 | AGND |  |
| b31 | +12 V analog |  |
| b32 | −12 V |  |
| c1–c12 | raw squares in, C–B of octave n+1 | from the slot to the left (slot 3: from the TOS) |
| c13 | DGND | separates input from output squares |
| c14–c25 | raw squares out, C–B of octave n | to the slot to the right (slot 8: not connected) |
| c26 | DGND |  |
| c27 | +12 V digital (CD4013) |  |
| c28–c32 | AGND | shield between the digital row and the card outputs on b28/b29 |

### Key staircase

On the octave card for octave n, key window pin p carries the key with MIDI number 12n + p − 16. As a consequence each footage uses the same pins on every octave card: 1⅗′ p 0–11, 2′ p 4–15, 2⅔′ p 9–20, 4′ p 16–27, 8′ p 28–39, 16′ p 40–51. On the backplane each key line runs diagonally across four or five slots and moves 12 pins per slot. Pins without a key stay unconnected.

| Key | Slot octave 3 | Slot octave 4 | Slot octave 5 | Slot octave 6 | Slot octave 7 | Slot octave 8 |
| --- | --- | --- | --- | --- | --- | --- |
| C4 | b9 (p 40) | a29 (p 28) | a17 (p 16) | a5 (p 4) | – | – |
| C♯4 | b10 (p 41) | a30 (p 29) | a18 (p 17) | a6 (p 5) | – | – |
| D4 | b11 (p 42) | a31 (p 30) | a19 (p 18) | a7 (p 6) | – | – |
| D♯4 | b12 (p 43) | a32 (p 31) | a20 (p 19) | a8 (p 7) | – | – |
| E4 | b13 (p 44) | b1 (p 32) | a21 (p 20) | a9 (p 8) | – | – |
| F4 | b14 (p 45) | b2 (p 33) | a22 (p 21) | a10 (p 9) | – | – |
| F♯4 | b15 (p 46) | b3 (p 34) | a23 (p 22) | a11 (p 10) | – | – |
| G4 | b16 (p 47) | b4 (p 35) | a24 (p 23) | a12 (p 11) | – | – |
| G♯4 | b17 (p 48) | b5 (p 36) | a25 (p 24) | a13 (p 12) | a1 (p 0) | – |
| A4 | b18 (p 49) | b6 (p 37) | a26 (p 25) | a14 (p 13) | a2 (p 1) | – |
| A♯4 | b19 (p 50) | b7 (p 38) | a27 (p 26) | a15 (p 14) | a3 (p 2) | – |
| B4 | b20 (p 51) | b8 (p 39) | a28 (p 27) | a16 (p 15) | a4 (p 3) | – |
| C5 | – | b9 (p 40) | a29 (p 28) | a17 (p 16) | a5 (p 4) | – |
| C♯5 | – | b10 (p 41) | a30 (p 29) | a18 (p 17) | a6 (p 5) | – |
| D5 | – | b11 (p 42) | a31 (p 30) | a19 (p 18) | a7 (p 6) | – |
| D♯5 | – | b12 (p 43) | a32 (p 31) | a20 (p 19) | a8 (p 7) | – |
| E5 | – | b13 (p 44) | b1 (p 32) | a21 (p 20) | a9 (p 8) | – |
| F5 | – | b14 (p 45) | b2 (p 33) | a22 (p 21) | a10 (p 9) | – |
| F♯5 | – | b15 (p 46) | b3 (p 34) | a23 (p 22) | a11 (p 10) | – |
| G5 | – | b16 (p 47) | b4 (p 35) | a24 (p 23) | a12 (p 11) | – |
| G♯5 | – | b17 (p 48) | b5 (p 36) | a25 (p 24) | a13 (p 12) | a1 (p 0) |
| A5 | – | b18 (p 49) | b6 (p 37) | a26 (p 25) | a14 (p 13) | a2 (p 1) |
| A♯5 | – | b19 (p 50) | b7 (p 38) | a27 (p 26) | a15 (p 14) | a3 (p 2) |
| B5 | – | b20 (p 51) | b8 (p 39) | a28 (p 27) | a16 (p 15) | a4 (p 3) |
| C6 | – | – | b9 (p 40) | a29 (p 28) | a17 (p 16) | a5 (p 4) |

### Divider chain

Pins c14–c25 of each octave-card slot connect to pins c1–c12 of the slot to its right, tone by tone. Slot 3 receives the 12 raw squares of the TOS. Keep these lines away from V\_REF and the card outputs; they carry 12 V edges.

### Grounding and supply

- Separate AGND and DGND planes, joined at one star point on the master card.
- CD4013 dividers get their own +12 V digital rail (c27), filtered from the main +12 V.
- 10 µF per rail at each slot, 100 nF at each IC on the cards.

The master card and the key card use their own pinout; only their signal list above is fixed so far.

## 10. Verification and open items

The crosspoint, chopper and envelope circuit with the final values was simulated for all 144 input combinations of a test circuit: no key pressed gives ≤ −132 dB, and every key sounds only its own tones.

### Test setup (Falstad CircuitJS)

- Current TypeScript version of CircuitJS ([github.com/pfalstad/circuitjs1](https://github.com/pfalstad/circuitjs1)), built locally and run headless in Chrome.
- Test circuit: drawbars 16′ and 8′ (2–10 V), keys C3, D3, C4, D4 (−2 V / +10.5 V through 100 Ω and 100 µF), raw squares for tone C3 (60 Hz) and tone D3 (90 Hz), 0–12 V. R\_A = 22 kΩ, R\_B = 27 kΩ, mixer 10 kΩ ∥ 1 nF at V\_REF, output 1 µF into 10 kΩ. The test frequencies are lowered so that the simulation runs fast; the circuit does not depend on them.
- Combinations: 16 key states × 3 positions per drawbar (2, 6, 10 V). Each case: 0.1 s settling, 0.1 s measured, amplitude of 60 Hz and 90 Hz by DFT.

### Results

| Check | Result |
| --- | --- |
| No key pressed (all 9 drawbar combinations) | ≤ −132 dB relative to one crosspoint at full drawbar |
| Mapping | each key feeds only its tone; key C3 at 16′ and key C4 at 8′ stay silent (their raw squares are not in the test circuit) |
| Summing | several keys add up exactly: largest deviation from the sum of single keys 0.15 dB |
| Drawbar | 2 V: off · 6 V: −9.8 dB · 10 V: 0 dB |
| Crosstalk into the other tone | ≤ −74 dB |
| Envelope | full level about 19 ms after the key press; 9 % left 19 ms after the release |
| Key click (DC step, measured with a constant-high raw square) | above 1 kHz −39 dB, 100 Hz–1 kHz −10 dB compared with hard switching; below 30 Hz unchanged (removed by the output high-pass) |
| Simulator aborts | none |

Earlier checks in ngspice: two crosspoints on one tone add up to +6.08 dB, the output does not change between 0–5 V and 0–12 V raw squares, and a released key leaves the tone at −118 dB.

### Errors found and fixed during the design

- In the first Falstad file, two labels named “C3” (and “D3”) connected key lines directly to raw squares; a 1 kΩ resistor from the D3 tone node to GND silenced tone D3; the output had no load.
- The first envelope RC did not soften anything, because the clamp diode sat at the feed diode and only decided whether the current flowed. Splitting the resistor into R\_A and R\_B fixed it.
- With R\_A = 10 kΩ a full drawbar bus would have to source about 28 mA. R\_A = 22 kΩ brings it down to 13 mA.

### Open items (not simulated)

- [ ] Key buffer with a real TL074: output swing and the 1 kΩ / 20 kΩ / 100 kΩ input divider
- [ ] Drawbar divider and NE5532 buffers under the full load of 25 crosspoints
- [ ] Mixer with R\_F = 1.5 kΩ ∥ 4.7 nF at full polyphony (octave card 6)
- [ ] Sine filter values of Section 8 and the 3rd-harmonic level after the filter
- [ ] Master summers and output stage
- [ ] TOS output level and CD4013 divider chain at +12 V
- [ ] Crosstalk of the 12 V raw squares on the backplane into V\_REF and the card outputs

## 11. Appendix: background and rejected alternatives

This appendix keeps the discussion that led to the design. Nothing here is needed to build the organ.

### A. Classic divider organs

- A TOS divides a master clock of about 2 MHz by 12 different integers and produces the top octave. Flip-flop dividers produce all lower octaves, phase-locked in exact octaves.
- Classic keying: each key has one contact per footage. All contacts of one footage connect to one **busbar**; one drawbar per busbar sits after the keys. A 61-key manual with 9 drawbars needs 61 × 9 contacts but only 9 drawbars.
- Direct keying passes audio through the key contact (clicks, wear). DC keying lets the key switch a DC voltage that controls a **keyer** (transistor or diode gate), which can also shape attack and release.
- Waveforms: a square has only odd harmonics. A sawtooth is approximated by summing octave-related squares weighted 1, ½, ¼ … (staircase wave). A sine is obtained by low-pass filtering.
- **Filter group**: because one low-pass cannot serve five octaves, keyed signals are grouped by frequency. A square has no 2nd harmonic, so one group may span almost a factor of 3; Hammond's patent US3748944 uses about 13 semitones per group and sets the drawbar level as the DC input of each keyer, before the filters. That is the principle this design uses.
- **Formant filter**: formant organs put bright waves (square, sawtooth) on the busbars and shape registers (flute, string, trumpet) with fixed filters after the keys.

### B. Wersi ET 12 and ET 13

- Both cards key one octave of one footage: two keyer ICs (6 notes each) controlled by envelope circuits, a differential stage (Q1/Q2) that subtracts a compensation line from the audio sum to remove keying thumps, a square sum line and an RC ladder segment for the sine.
- ET 12 is the card for a lower octave: 12 notes, only −V supply, the square sum line and the sine ladder pass through to the next card.
- ET 13 terminates the chain of one footage: 13 notes (an extra keyer for the top C), ±15 V, further RC sections and two op-amps. Its square output feeds sawtooth forming and the formant filters; its sine output feeds the drawbars.
- The passive sine ladder runs through all octave cards: each card injects its signal at its own point, so lower octaves pass more RC sections.

### C. Passive RC ladder study (rejected)

For a Wersi-style ladder over two octaves (one lower card, one terminating card per footage), the simulation gave: resistors 1 kΩ, 3.3 kΩ (lower card), 10 kΩ, 33 kΩ, 100 kΩ, 1 MΩ (terminating card); 8′ capacitors 150 nF, 180 nF, 120 nF, 39 nF, 12 nF, 2.7 nF, scaled by 8 / footage. The fundamentals then fall about 8 dB across each octave, which needs a per-tone level correction, and the 3rd harmonic reaches −26 to −37 dB. The active sine filter of Section 8 reaches −31 dB without any correction.

### D. Formant filter starting values (not used in this design)

| Register (8′) | Source | Filter |
| --- | --- | --- |
| Flute | square | low-pass 2nd order, 1 kHz |
| Principal | sawtooth | low-pass 2nd order, 2.5–3 kHz |
| String | sawtooth | high-pass 2nd order 1 kHz + peak 2.5 kHz (Q 1) + low-pass 7 kHz |
| Trumpet | sawtooth | band-pass 1150 Hz (Q 2–3) + high-pass 1st order 300 Hz |
| Oboe | sawtooth | band-pass 1050 Hz (Q 4–6) + high-pass 2nd order 400 Hz |
| Clarinet | square | low-pass 2nd order, 2 kHz |
| Horn | sawtooth | band-pass 500 Hz (Q 2–3) + low-pass 1.2 kHz |

Other footages: multiply the frequencies by 8 / footage. The resonance frequencies come from Lancaster (1975); the Q values are estimates.

### E. Rejected keying and envelope alternatives

| Alternative | Why it was rejected |
| --- | --- |
| Audio keying with drawbars after the key matrix | more filters, key clicks, contact noise (Section 3) |
| Single diode as key gate | the 0.3 V clamp residue of released keys leaks the tone at about −24 dB per crosspoint |
| Envelope RC on the key line with the clamp diode at the feed diode | still switches hard: the clamp only decides whether the current flows. Fixed by splitting the resistor into R\_A and R\_B |
| Capacitor on each tone node as envelope | attack and release equal and not adjustable |
| PWM gate per key (comparator against a shared triangle) | true multiplication, but needs a PWM carrier filter and 6 extra comparator ICs |
| One shared envelope on the drawbar reference | paraphonic: one key's release or a new key affects all keys |
| Exact DC-step cancellation with a dummy crosspoint per key | moves V\_REF out of its working range; not worth the parts |

### Sources

- [US3748944A – Integrated circuit synthesis and bright wave organ system](https://patents.google.com/patent/US3748944A/enExample)
- [US4297935A – Divider keyer circuit for synthesis organ](https://patents.google.com/patent/US4297935)
- [US3636231A – DC keyed synthesis organ](https://patents.google.com/patent/US3636231A/enExample)
- [US3534144A – Keyer-synthesizer for an electronic musical instrument](https://patents.google.com/patent/US3534144A/OSRAM)
- [Don Lancaster: Synthesized Musical Instruments, Popular Electronics 8/1975](https://www.tinaja.com/glib/pop_elec/synth_mus_insts_8_75.pdf)
- [Wersi Galaxy service manual](https://www.manualslib.com/manual/1525760/Wersi-Galaxy.html?page=14)
- [Hammond organ technical information](https://www.b3world.com/hammond-technical-information-03.html)
