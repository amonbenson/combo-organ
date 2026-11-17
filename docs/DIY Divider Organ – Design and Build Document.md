# DIY Divider Organ – Design and Build Document

Nov 17, 2026 · @Amon Benson · Revision 3b (see Section 12)

## 1. Overview

The instrument is a 25-key divider organ with six drawbars. It uses DC keying through a diode crosspoint matrix and provides a square output and a sine output.

| Item | Value |
| --- | --- |
| Keyboard | 25 keys, C3–C5 (MIDI 48–72); the 8′ drawbar sounds at the pitch of the key |
| Drawbars | 16′, 8′, 4′, 2⅔′, 2′, 1⅗′ |
| Tone generation | Raspberry Pi Pico 2 as TOS (C8–B8) and divider chain down to C2 |
| Tones used | 65 (C2–E7) |
| Crosspoints | 150 (25 keys × 6 footages) |
| Outputs | square output, sine output, each also through an overdrive stage (DRIVE fader) |
| Effects | Hammond-style percussion (3rd harmonic, single trigger, on/off switch); delayed vibrato (switch); overdrive (fader) |
| Supply | ±12 V, GND; +5 V for the Pico 2 is derived on the master card |
| Diodes | 1N4148 throughout |
| Construction | 6 octave cards, 1 key card, 1 master card on a backplane with DIN 41612 connectors (96 pins) |

All values in this document were verified by an LTspice simulation of the complete instrument (every crosspoint, chopper, divider and op-amp) unless they are marked **(not simulated)**. The simulation, its results and audio renders are in the repository under `sim/`. Section 10 lists what was verified and what is still open.

Reading order: Section 2 fixes the vocabulary. Sections 3–5 explain the circuit. Sections 6–9 turn it into hardware. Section 11 keeps the background discussion that led to the design. Section 12 lists the revisions.

## 2. Terminology

Each concept has exactly one term in this document. Pitches use scientific pitch notation in 12-tone equal temperament: C4 = 261.63 Hz = MIDI 60, A4 = 440 Hz.

| Term | Symbol | Meaning |
| --- | --- | --- |
| TOS | – | Top-octave synthesizer. Here a Raspberry Pi Pico 2 that produces the 12 raw squares C8–B8. |
| divider | – | One flip-flop stage (half of a CD4013) that halves the frequency of a raw square. |
| divider chain | – | The dividers of all octave cards in series: TOS → octave 7 → … → octave 2. |
| raw square | SQ\_\<tone> | The 0–12 V square wave of one tone, from the TOS (after level shifting) or a divider. |
| tone | – | One generator pitch. 65 tones are used (C2–E7). |
| key | – | One of the 25 keys (C3–C5). |
| footage | – | 16′, 8′, 4′, 2⅔′, 2′, 1⅗′. Each footage adds a fixed number of semitones to the key: −12, 0, +12, +19, +24, +28. |
| drawbar | – | The control for one footage. |
| drawbar voltage | V\_D | DC voltage set by a drawbar, 2.0 V (off) to 10.0 V (full). |
| drawbar bus | – | The backplane line that carries one drawbar voltage to all octave cards. |
| key line | – | The line that carries the key voltage from the key card to all crosspoints of that key. |
| key voltage | V\_K | −2.0 V (released) or +9.7 V (pressed). |
| envelope RC | – | Contact resistor 3.3 kΩ and 1 µF film capacitor at the input of each key buffer. Gives attack and release. |
| crosspoint | – | The circuit that lets one key feed one tone at one footage: source resistor, feed resistor, clamp diode, feed diode. |
| source resistor | R\_A | Drawbar bus → clamp node. |
| clamp node | Y | Node between source resistor and feed resistor. |
| clamp diode | D\_C | Clamp node → key line (cathode at key line). |
| feed resistor | R\_B | Clamp node → feed diode. Sets the tone current. |
| feed diode | D\_F | Feed resistor → tone node. |
| tone node | L\_\<tone> | The node where all feed diodes of one tone meet. |
| tone-node capacitor | C\_L | 220 pF C0G from each tone node to AGND. Keeps idle tones from leaking. |
| chopper | – | Steering diode plus output diode of one tone. Switches the tone current at the tone frequency. |
| steering diode | D\_S | Tone node → raw square (cathode at raw square). |
| output diode | D\_O | Tone node → mixer input. |
| tone current | I\_T | Current through one crosspoint while the key is pressed. |
| mixer | – | Transimpedance op-amp on an octave card. Turns the sum of tone currents into a voltage. |
| mixer input | – | Inverting input of the mixer. Held at V\_REF. |
| reference voltage | V\_REF | 2.45 V. Bias of every mixer input and of all later stages. |
| sine filter | – | 4th-order Chebyshev low-pass on each octave card. |
| square output / sine output | – | Output of an octave card, or of the master card when written “master square output” / “master sine output”. |
| octave card | – | Plug-in card that produces all tones of one octave n (n = 2 … 7). |
| key card | – | Plug-in card with the 25 key buffers, envelope RCs and the any-key detector. |
| any-key detector | ANYKEY | Diode-OR of all key lines and a comparator on the key card. High while at least one key line is above 3 V. Input of the Pico 2. |
| percussion | – | Decaying voltage added to the 2⅔′ drawbar bus when the first key goes down after all keys were up (single trigger). |
| vibrato delay | – | The vibrato starts only 300 ms after the first key goes down. |
| overdrive stage | – | JFET "tube" preamp (two J201 stages) with cabinet low-pass after each master output. Its DRIVE fader goes from clean to maximum distortion. |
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

1. The TOS (Pico 2) and the divider chain produce one raw square per tone (0–12 V).
2. Each drawbar sets a drawbar voltage V\_D (2.0–10.0 V). A buffer drives it onto the drawbar bus.
3. Each key contact charges the envelope RC at the input of a key buffer. The buffer output is the key line.
4. Each crosspoint passes a tone current I\_T ≈ (V\_D − 3.4 V) / (R\_A + R\_B) while its key is pressed, and nothing while it is released.
5. All crosspoints of one tone feed the same tone node. The chopper of that tone sends the summed current to the mixer input while the raw square is high, and into the divider output while it is low.
6. Each octave card has one mixer. Its output is the card square output; the sine filter turns it into the card sine output.
7. The master card sums the six card outputs into the master square output and the master sine output, and passes each through an overdrive stage.
8. The any-key detector tells the Pico 2 when the first key goes down. The Pico then fires the percussion envelope onto the 2⅔′ drawbar bus and starts the vibrato after a delay.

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
| Mixing accuracy | exact | exact, because each crosspoint delivers a current into a virtual ground (simulated: two crosspoints on one tone add up to +5.7 dB, ideal +6.0 dB) |

Section 4 describes the crosspoint and the chopper; the schematic of one complete signal path is at the end of Section 5.

## 4. Crosspoint and chopper

A crosspoint is two resistors and two diodes; a chopper is two diodes per tone plus the tone-node capacitor. Together they act as a current switch: the drawbar sets the tone current, the key decides whether it flows, and the raw square decides whether it reaches the mixer.

Connections (every diode is a 1N4148, written anode → cathode):

- Crosspoint: drawbar bus → R\_A → clamp node Y → R\_B → D\_F → tone node L. D\_C: clamp node Y → key line.
- Chopper: D\_S: tone node L → raw square of that tone. D\_O: tone node L → mixer input. C\_L: tone node L → AGND.
- All crosspoints of one tone share one tone node and one chopper.

| Part | Value | Note |
| --- | --- | --- |
| R\_A (source resistor) | 22 kΩ | sets the current a released key draws; 10 kΩ also works but overloads the drawbar buffers |
| R\_B (feed resistor) | 27 kΩ | R\_A + R\_B = 49 kΩ sets the tone current |
| D\_C, D\_F, D\_S, D\_O | 1N4148 |  |
| C\_L (tone-node capacitor) | 220 pF C0G | one per tone in use (65) |

### Operating states

| State | What happens |
| --- | --- |
| Key released | V\_K = −2 V. D\_C conducts and holds Y at −1.4 V, so D\_F blocks. No tone current. |
| Key pressed, raw square high | V\_K = +9.7 V, so D\_C blocks. I\_T flows through R\_A, R\_B, D\_F, D\_O into the mixer input (held at V\_REF = 2.45 V). L sits at ≈ 2.95 V, below the raw square, so D\_S blocks. |
| Key pressed, raw square low | D\_S conducts and pulls L to ≈ 0.5 V, below V\_REF, so D\_O blocks. I\_T flows into the divider output instead; the mixer sees nothing. |
| Key ramping (envelope RC) | While V\_K rises from −2 V, D\_C limits Y to V\_K + 0.6 V. The tone current therefore grows smoothly instead of switching: it starts at V\_K ≈ 3 V and is complete at V\_K ≈ 7 V. |
| Tone idle (no key on this tone) | Every 12 V edge of the raw square couples through the junction capacitance of D\_S into the tone node. Without C\_L the node rises until D\_O conducts, and a charge packet reaches the mixer every period: an idle E7 leaks at −59 dB. C\_L limits the coupled step to about 0.1 V, so D\_O stays off: −89 dB. |

### Levels and currents

- Tone current: I\_T ≈ (V\_D − 3.4 V) / (R\_A + R\_B). Simulated with R\_A = 22 kΩ and R\_B = 27 kΩ: 134 µA at V\_D = 10 V, 54 µA at 6 V (−7.9 dB), 0 at 2 V. Below ≈ 3 V the diode knee makes the current fall off smoothly.
- The raw square must be at least 3.5 V high and at most 1 V low. CD4013 dividers on +12 V give 0–12 V (0.26 V low while sinking 5 crosspoints), which works; the output level does not depend on the raw square amplitude.
- V\_REF must lie between the low level of the raw square + 1 V and the high level − 1 V. 2.45 V satisfies this for raw squares of 0–5 V and 0–12 V.
- A released key draws (V\_D + 1.4 V) / R\_A through each of its crosspoints: 0.52 mA at full drawbar with R\_A = 22 kΩ. Each key line therefore sinks up to 3.1 mA (6 crosspoints), and each drawbar bus sources up to 13 mA (25 crosspoints).
- Each divider output sinks the tone current of its tone while low: at most 5 crosspoints × 180 µA = 0.9 mA.
- C\_L slows the rise of a keyed tone node by about 2 µs at full drawbar. Only the top tone at the lowest useful drawbar level loses measurably: −0.15 dB for E7 at V\_D = 4 V.

The complete schematic of one signal path follows in Section 5.

## 5. Supporting circuits

Everything around the crosspoints is standard op-amp circuitry on ±12 V. All stages after the mixers are DC-coupled and referenced to V\_REF; only the master outputs have a coupling capacitor.

### Top-octave synthesizer: Raspberry Pi Pico 2 (master card)

The TOS is a Raspberry Pi Pico 2 (RP2350). The original Pico (RP2040) is not sufficient: it has 8 PIO state machines, and this design needs 12.

- Clock: 12 MHz crystal, PLL to 150 MHz system clock. The pitch is crystal-locked; no calibration is needed.
- Note generators: one PIO state machine per note (3 PIO blocks × 4 state machines = 12). Each runs a 3–4 instruction loop: it counts a half-period of N system clocks, toggles its pin and repeats, so f = 150 MHz / (2 N) with an exact 50 % duty cycle. It reads a new N with `pull noblock`, so a change takes effect at the next edge without glitches.
- Tune and vibrato: the CPU reads a tune potentiometer and the vibrato controls (depth, rate, or an external vibrato CV) with the ADC at 1–2 kHz, averaging several samples. It computes fᵢ = f\_ref · 2^(i/12) · 2^(tune/1200) · (1 + k · vib) for the 12 notes, converts each to N and pushes it to its state machine. The vibrato is linear, which is inaudible at about 6 Hz. A ±50 cent tune range on the 12-bit ADC gives steps of about 0.025 cent.
- Accuracy: quantizing to whole clock cycles gives at most 0.08 cent of error (table below). Edges sit on the 6.7 ns clock grid; after the dividers this is irrelevant.
- Outputs: 12 GPIOs (e.g. GP0–GP11), 3.3 V squares. Three CD40109B level shifters (V\_CC = 3.3 V from the Pico, V\_DD = +12 V digital rail) turn them into 0–12 V raw squares, C8–B8, for slot 3 (octave card 7). **(not simulated: the simulation uses ideal 0/12 V sources at the quantized frequencies, with 300 Ω output resistance)**
- Power: VSYS from +5 V, generated on the master card from +12 V (78L05 or a small buck converter; the Pico draws about 25 mA). Pico GND goes to DGND. **(not simulated)**
- Start-up: the outputs start a few milliseconds after power-up, once the firmware runs.

Frequency plan at A4 = 440 Hz (tune centred, no vibrato):

| Note | Target (Hz) | N (half-period, clocks at 150 MHz) | Output (Hz) | Error (cent) |
| --- | --- | --- | --- | --- |
| C8 | 4186.009 | 17917 | 4185.969 | -0.017 |
| C♯8 | 4434.922 | 16911 | 4434.983 | +0.024 |
| D8 | 4698.636 | 15962 | 4698.659 | +0.008 |
| D♯8 | 4978.032 | 15066 | 4978.096 | +0.022 |
| E8 | 5274.041 | 14221 | 5273.891 | -0.049 |
| F8 | 5587.652 | 13422 | 5587.841 | +0.059 |
| F♯8 | 5919.911 | 12669 | 5919.962 | +0.015 |
| G8 | 6271.927 | 11958 | 6271.952 | +0.007 |
| G♯8 | 6644.875 | 11287 | 6644.813 | -0.016 |
| A8 | 7040.000 | 10653 | 7040.270 | +0.066 |
| A♯8 | 7458.620 | 10055 | 7458.976 | +0.083 |
| B8 | 7902.133 | 9491 | 7902.223 | +0.020 |

Further firmware functions (revision 3):

- **Any-key input:** one GPIO reads the any-key detector (0 / 3.16 V).
- **Percussion:** on the rising edge of the any-key input, if the PERC switch is on, a PWM output (12 bit, 36.6 kHz) jumps to full duty. It then decays as exp(−t/150 ms) and is refreshed every millisecond. The percussion DAC turns this PWM into the percussion voltage (Section 5, "Percussion"). Single trigger: as long as any key is held, no new edge occurs.
- **Delayed vibrato:** with the VIB DELAY switch on, the vibrato depth stays at 0 for 300 ms after the rising edge of the any-key input, then fades in over 200 ms. When all keys are up it returns to 0. With the switch off, the vibrato is always active.
- **Switches:** PERC (on/off) and VIB DELAY (on/off) are two GPIOs with pull-ups.

Pico 2 interfaces: 12 note outputs; ADC inputs for tune, vibrato depth and rate; the any-key input; one PWM output; two switch inputs; power. The firmware itself is not part of this document yet (`firmware/pico-tos/`).

### Key buffer and envelope RC (key card, 25×)

- Input node: 100 kΩ to −12 V and 20 kΩ to GND hold it at −2.0 V (Thevenin 16.7 kΩ). A 1 µF film capacitor (non-polar) from the input node to GND forms the envelope RC.
- The key contact connects the input node to +12 V through the 3.3 kΩ contact resistor. The node then charges towards +9.7 V.
- Buffer: one TL074 section as voltage follower. Its output is the key line directly, with no series resistor: −2.0 V released, +9.7 V pressed.
- Attack: τ = (3.3 kΩ ∥ 16.7 kΩ) · 1 µF = 2.8 ms. Release: τ = 16.7 kΩ · 1 µF = 16.7 ms. The contact resistor sets the attack; the 100 kΩ / 20 kΩ divider, scaled together, sets the release.
- Simulated: the tone starts 2.1 ms after the key press and reaches full level after 4.7 ms. It fades 4.7–14.5 ms after the release. 2 ms of contact bounce are filtered out. The buffer output current stays below 3.2 mA (the static sink current of 6 released crosspoints).

### Drawbar buffer (master card, 6×)

- +12 V → 2.4 kΩ → 10 kΩ linear potentiometer → 2.4 kΩ → GND gives 1.93–9.99 V at the wiper.
- Buffer: voltage follower. Use an NE5532 (2 per IC): a drawbar bus sources up to 13 mA, too much for a TL074.
- On ±12 V the NE5532 runs out of output headroom at the top: the bus reaches 9.76 V under full load (−0.3 dB, harmless).
- Below ≈ 3 V a drawbar is fully off; the off end at 1.9 V leaves margin. Simulated level against pot travel: 0.2 → −24.5 dB, 0.5 → −7.9 dB, 1.0 → −0.3 dB.

### Reference voltage V\_REF (master card)

- +12 V → 39 kΩ → node → 10 kΩ → GND gives 2.45 V; 10 µF at the node; one op-amp follower drives the V\_REF bus.
- Each octave card decouples V\_REF with another 10 µF.

### Mixer (octave card, 1× per card)

- One TL074 section. Inverting input = mixer input (all output diodes of the card). Non-inverting input = V\_REF.
- Feedback: R\_F = 1.5 kΩ parallel C\_F = 4.7 nF.
- Output = V\_REF − R\_F · (sum of tone currents). One crosspoint at full drawbar gives a 0.2 V square. With all 25 keys and all drawbars, octave card 5 (45 crosspoints) reaches its lowest output of −5.2 V, inside the TL074 swing.
- This output is the card square output.

### Sine filter (octave card)

- Two unity-gain Sallen-Key low-pass stages in series, forming a 4th-order Chebyshev low-pass with 1 dB ripple. Input: card square output. Output: card sine output.
- Per stage: input → R → node → R → non-inverting input; C1 from the node to the op-amp output; C2 from the non-inverting input to GND; output tied to the inverting input.
- Component values per octave card: Section 8. Use 1 % resistors and 2 % film or C0G capacitors: the first stage has Q = 3.56 and is sensitive to tolerances.

### Master outputs (master card)

- Square summer and sine summer: inverting summers with the non-inverting input at V\_REF, a 10 kΩ input resistor per octave card (trim here to balance the octaves) and **4.7 kΩ feedback**.
- The summer output only rises above V\_REF. The 8 V of headroom therefore allows about 85 full-drawbar crosspoints to be high at the same time: ten fingers with all six drawbars (60) stay clean. With 10 kΩ feedback the limit would be about 40. Only the all-keys, all-drawbars cluster (150) clips.
- Each master output: 1 µF in series and 10 kΩ to GND (high-pass at 16 Hz). This removes V\_REF and the slow DC step. One crosspoint at full drawbar gives 94 mV p-p at the output.
- The overdrive stage follows each master output.

### Any-key detector (key card)

- One 1N4148 from every key line (anode at the key line) to the node ANY, and 100 kΩ from ANY to −12 V. ANY follows the highest key line minus one diode drop: −2.6 V with all keys released.
- Comparator: a spare TL074 section on the key card. The threshold is 3.0 V (30 kΩ / 10 kΩ from +12 V, 10 nF), which is where a tone starts to sound. Hysteresis is about 0.6 V (10 kΩ input, 330 kΩ feedback).
- Pico interface: 1N4148 in series (blocks the negative swing), then a 47 kΩ / 22 kΩ divider, giving 0 / 3.16 V. A clamp diode to 3.3 V is a safety net only and does not conduct. The ANYKEY line runs over the backplane to the master card.
- Simulated: high 2.0 ms after the first key is pressed, low 13.4 ms after the last key is released (when the tone has faded). A legato key keeps it high.

### Percussion (master card)

- Percussion is fixed to the 3rd harmonic (2⅔′), normal level, fast decay; the only control is the PERC on/off switch.
- Percussion DAC: the Pico PWM output → 10 kΩ / 33 nF → 10 kΩ / 33 nF (2-pole low-pass, about 480 Hz) → TL074 non-inverting gain 1 + 15 kΩ / 10.5 kΩ = 2.43. This gives the percussion voltage, 0 … 7.8 V.
- 2⅔′ drawbar: after the usual NE5532 wiper follower, a second NE5532 section sums the follower output and the percussion voltage (2 × 10 kΩ into the non-inverting input, gain 2 with 10 kΩ / 10 kΩ): V\_bus = V\_wiper + V\_perc. The NE5532 limits the bus at about 9.8 V.
- Because the bus is limited, the percussion is full only when the 2⅔′ drawbar is pushed in (the classic Hammond registration, e.g. 16′ 8′ with percussion).
- Simulated (2⅔′ drawbar in, 2⅔′ tone of the first key): −1 dB at 25 ms, −6.6 dB at 100 ms, −16.5 dB at 200 ms, below −35 dB after 300 ms. Attack 2 ms. PWM ripple on the bus 0.8 mV (36.6 kHz).

### Overdrive stage (master card, 2×)

A "tube" preamp emulation after each master output (square and sine): two J201 JFET common-source stages. A JFET has a square-law transfer curve like a triode. It therefore distorts mainly into the 2nd harmonic and compresses gradually instead of clipping; the stronger 3rd harmonic appears only when chords drive it hard.

- Input buffer: TL074 follower (dry signal).
- JFET stage (2× in series): J201, 15 kΩ from +12 V to the drain, 220 Ω plus 820 Ω ∥ 22 µF in the source (I\_D ≈ 0.33 mA, drain at about 6.7 V, gain about 13). 1 µF / 1 MΩ coupling to the gate. Each stage gets a trimmer in the source to set the drain to 6.5–7 V, because J201s vary.
- DRIVE is a dual-gang potentiometer:
  - gang 1 sets the level into the JFETs: 0.08 · 10^(−0.5 · (1 − DRIVE)), i.e. −10 … 0 dB (an attenuator 100 kΩ … 8 kΩ before the first gate);
  - gang 2 crossfades from the dry signal (DRIVE 0) to the JFET path (DRIVE 1), linear.
- The JFET path is scaled back by 1/(0.08 · 172) (divider plus TL074 follower), so that a single note keeps its level at full DRIVE.
- Cabinet: 2nd-order Sallen-Key Butterworth low-pass at 3.5 kHz (10 kΩ, 10 kΩ, 6.8 nF, 3.3 nF, TL074 follower) for the sum.
- One TL074 per stage (buffer, JFET-path follower, crossfade buffer, cabinet filter).
- DRIVE 0 is the dry signal only, so it is clean and the JFETs add no noise.
- Simulated (1 kHz sine, settled):

  | Setting | Gain | H2 | H3 | THD |
  | --- | --- | --- | --- | --- |
  | DRIVE 0, 1 V peak | 0.0 dB | – | – | 0 % |
  | DRIVE 1, single note (0.1 V) | −0.1 dB | −32.5 dBc | −64 dBc | 2.4 % |
  | DRIVE 1, medium (0.3 V) | −0.3 dB | −22.4 dBc | −45 dBc | 7.6 % |
  | DRIVE 1, full chord (1 V) | −6.6 dB (compression) | −23 dBc | −14 dBc | 21 % |

  The first diode-clipping version (revision 3) reached 15–20 % THD with a dominant 3rd harmonic already on single notes, which sounded harsh.

Schematic of one complete signal path (one key, one drawbar, one crosspoint, one chopper, mixer):

&#91;image: Signal path: drawbar buffer, key buffer with envelope RC, crosspoint, chopper and mixer\]

## 6. Crosspoint map

The 150 crosspoints fall on six octave cards with 12, 24, 30, 45, 33 and 6 crosspoints. The table lists, per octave card and footage, which tones are fed by which keys and on which key window pins those keys arrive.

Rule: tone = key + footage offset (16′ −12, 8′ 0, 4′ +12, 2⅔′ +19, 2′ +24, 1⅗′ +28 semitones). On octave card n, the crosspoint for tone index i (C = 0 … B = 11) and a footage with offset o uses key window pin p = i − o + 28.

| Octave card | Footage | Tones | Keys | Crosspoints | Key window pins |
| --- | --- | --- | --- | --- | --- |
| 2 | 16′ | C2–B2 | C3–B3 | 12 | 40–51 |
| 3 | 16′ | C3–B3 | C4–B4 | 12 | 40–51 |
| 3 | 8′ | C3–B3 | C3–B3 | 12 | 28–39 |
| 4 | 16′ | C4 | C5 | 1 | 40 |
| 4 | 8′ | C4–B4 | C4–B4 | 12 | 28–39 |
| 4 | 4′ | C4–B4 | C3–B3 | 12 | 16–27 |
| 4 | 2⅔′ | G4–B4 | C3–E3 | 5 | 16–20 |
| 5 | 8′ | C5 | C5 | 1 | 28 |
| 5 | 4′ | C5–B5 | C4–B4 | 12 | 16–27 |
| 5 | 2⅔′ | C5–B5 | F3–E4 | 12 | 9–20 |
| 5 | 2′ | C5–B5 | C3–B3 | 12 | 4–15 |
| 5 | 1⅗′ | E5–B5 | C3–G3 | 8 | 4–11 |
| 6 | 4′ | C6 | C5 | 1 | 16 |
| 6 | 2⅔′ | C6–G6 | F4–C5 | 8 | 9–16 |
| 6 | 2′ | C6–B6 | C4–B4 | 12 | 4–15 |
| 6 | 1⅗′ | C6–B6 | G♯3–G4 | 12 | 0–11 |
| 7 | 2′ | C7 | C5 | 1 | 4 |
| 7 | 1⅗′ | C7–E7 | G♯4–C5 | 5 | 0–4 |

Tones in use: all 12 tones on octave cards 2–6, only C7–E7 on octave card 7. A chopper is fitted only for tones in use (65 in total). The 2⅔′ and 1⅗′ tones are equal-tempered approximations of the pure fifth and third harmonics.

## 7. Card partitioning

Decision: one octave card per generator octave (2–7), all six built on the same PCB, one mixer and one sine filter per octave card, dividers on the octave cards, and the key staircase on the backplane. The tables record the alternatives that were rejected.

### What one card contains

| Option | Advantages | Disadvantages | Verdict |
| --- | --- | --- | --- |
| One card per tone octave | tone node, chopper, mixer and sine filter of a tone stay on one card; only DC crosses the backplane | uneven load (6 to 45 crosspoints) | chosen |
| One card per footage | close to the Hammond layout | tone nodes (sensitive summing nodes) would cross the backplane; each footage spans 3 octaves, so the sine filter would have to be split | rejected |
| One card per key octave | key lines stay local | tone nodes cross the backplane; very uneven (the C5 card has 6 crosspoints) | rejected |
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

Identical PCBs are possible because the key staircase on the backplane shifts the keys by 12 pins per slot. Each footage then lands on the same key window pins on every octave card (Section 9). Only the fitted crosspoints and the sine filter values differ between cards.

## 8. Octave card design

Each octave card carries 7 ICs (6 × CD4013, 1 × TL074), a 72-position crosspoint matrix and 12 chopper positions. Only the positions listed in Section 6 are fitted; unfitted positions draw no current.

| Block | Parts | Note |
| --- | --- | --- |
| Dividers | 6 × CD4013 on +12 V | input: 12 raw squares of octave n+1; output: 12 raw squares of octave n, to the own choppers and to the next slot |
| Crosspoint matrix | per fitted position: R\_A, R\_B, D\_C, D\_F | 12 tones × 6 footages = 72 positions |
| Choppers | per tone in use: D\_S, D\_O, C\_L 220 pF C0G | 12 positions |
| Mixer | TL074 section 1, R\_F 1.5 kΩ ∥ C\_F 4.7 nF | output = card square output |
| Sine filter | TL074 sections 2 and 3, values below | output = card sine output |
| Spare | TL074 section 4 | optional buffer for the card square output |
| Decoupling | 100 nF per IC, 10 µF per supply rail, 10 µF on V\_REF |  |

Whole instrument: 150 × R\_A, 150 × R\_B, 430 × 1N4148 (300 in crosspoints, 130 in choppers), 65 × C\_L.

### Sine filter values

Cutoff fc = 1.05 × highest tone of the card (E7 on octave card 7). Stage 1 has Q = 3.56, stage 2 has Q = 0.79. Both stages use two equal resistors R. The values are rounded to E96 (R) and E12 (C). The last two columns were simulated with the rounded values (LTspice, TL07x macromodel); a Monte-Carlo run with 1 % resistors and 2 % capacitors stays at or below −30.4 dB third harmonic and 1.3 dB ripple.

| Octave card | fc (Hz) | Stage 1: R / C1 / C2 | Stage 2: R / C1 / C2 | 3rd harmonic | Ripple across the octave |
| --- | --- | --- | --- | --- | --- |
| 2 | 130 | 31.6 kΩ / 270 nF / 5.6 nF | 30.9 kΩ / 120 nF / 47 nF | −31.2 dB | 0.8 dB |
| 3 | 259 | 30.9 kΩ / 150 nF / 2.7 nF | 27.4 kΩ / 68 nF / 27 nF | −31.6 dB | 1.1 dB |
| 4 | 519 | 28.0 kΩ / 82 nF / 1.5 nF | 32.4 kΩ / 27 nF / 12 nF | −31.2 dB | 1.2 dB |
| 5 | 1037 | 32.4 kΩ / 33 nF / 680 pF | 31.6 kΩ / 15 nF / 5.6 nF | −31.3 dB | 0.8 dB |
| 6 | 2074 | 29.4 kΩ / 18 nF / 390 pF | 28.0 kΩ / 8.2 nF / 3.3 nF | −31.7 dB | 0.8 dB |
| 7 | 2769 | 28.7 kΩ / 15 nF / 270 pF | 30.9 kΩ / 5.6 nF / 2.2 nF | −47.7 dB | 1.1 dB |

C1 is the capacitor from the node between the two resistors to the op-amp output; C2 goes from the non-inverting input to GND. The values are those of the previous revision moved down one card, with R doubled. This halves the cutoff and keeps Q.

## 9. Backplane

The backplane has eight slots in a fixed order with DIN 41612 connectors (3 rows × 32 pins). It carries the key staircase, the drawbar buses, V\_REF, the divider chain between neighbouring octave cards, the card outputs to the master card, and power.

### Slots

| Slot | Card | Connections |
| --- | --- | --- |
| 1 | master card | TOS (Pico 2 and level shifters: 12 raw squares C8–B8 to slot 3), ANYKEY in, percussion DAC, 6 drawbar buses, V\_REF bus, 6 card square outputs and 6 card sine outputs in, overdrive stages, master outputs to the jacks, PERC / VIB DELAY switches and DRIVE fader, power input |
| 2 | key card | 25 key lines out to the key staircase; ANYKEY to the master card; ribbon cable to the keyboard |
| 3 | octave card 7 | raw squares in from the TOS |
| 4 – 8 | octave cards 6, 5, 4, 3, 2 | raw squares in from the slot to the left |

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

| Key | Slot octave 2 | Slot octave 3 | Slot octave 4 | Slot octave 5 | Slot octave 6 | Slot octave 7 |
| --- | --- | --- | --- | --- | --- | --- |
| C3 | b9 (p 40) | a29 (p 28) | a17 (p 16) | a5 (p 4) | – | – |
| C♯3 | b10 (p 41) | a30 (p 29) | a18 (p 17) | a6 (p 5) | – | – |
| D3 | b11 (p 42) | a31 (p 30) | a19 (p 18) | a7 (p 6) | – | – |
| D♯3 | b12 (p 43) | a32 (p 31) | a20 (p 19) | a8 (p 7) | – | – |
| E3 | b13 (p 44) | b1 (p 32) | a21 (p 20) | a9 (p 8) | – | – |
| F3 | b14 (p 45) | b2 (p 33) | a22 (p 21) | a10 (p 9) | – | – |
| F♯3 | b15 (p 46) | b3 (p 34) | a23 (p 22) | a11 (p 10) | – | – |
| G3 | b16 (p 47) | b4 (p 35) | a24 (p 23) | a12 (p 11) | – | – |
| G♯3 | b17 (p 48) | b5 (p 36) | a25 (p 24) | a13 (p 12) | a1 (p 0) | – |
| A3 | b18 (p 49) | b6 (p 37) | a26 (p 25) | a14 (p 13) | a2 (p 1) | – |
| A♯3 | b19 (p 50) | b7 (p 38) | a27 (p 26) | a15 (p 14) | a3 (p 2) | – |
| B3 | b20 (p 51) | b8 (p 39) | a28 (p 27) | a16 (p 15) | a4 (p 3) | – |
| C4 | – | b9 (p 40) | a29 (p 28) | a17 (p 16) | a5 (p 4) | – |
| C♯4 | – | b10 (p 41) | a30 (p 29) | a18 (p 17) | a6 (p 5) | – |
| D4 | – | b11 (p 42) | a31 (p 30) | a19 (p 18) | a7 (p 6) | – |
| D♯4 | – | b12 (p 43) | a32 (p 31) | a20 (p 19) | a8 (p 7) | – |
| E4 | – | b13 (p 44) | b1 (p 32) | a21 (p 20) | a9 (p 8) | – |
| F4 | – | b14 (p 45) | b2 (p 33) | a22 (p 21) | a10 (p 9) | – |
| F♯4 | – | b15 (p 46) | b3 (p 34) | a23 (p 22) | a11 (p 10) | – |
| G4 | – | b16 (p 47) | b4 (p 35) | a24 (p 23) | a12 (p 11) | – |
| G♯4 | – | b17 (p 48) | b5 (p 36) | a25 (p 24) | a13 (p 12) | a1 (p 0) |
| A4 | – | b18 (p 49) | b6 (p 37) | a26 (p 25) | a14 (p 13) | a2 (p 1) |
| A♯4 | – | b19 (p 50) | b7 (p 38) | a27 (p 26) | a15 (p 14) | a3 (p 2) |
| B4 | – | b20 (p 51) | b8 (p 39) | a28 (p 27) | a16 (p 15) | a4 (p 3) |
| C5 | – | – | b9 (p 40) | a29 (p 28) | a17 (p 16) | a5 (p 4) |

### Divider chain

Pins c14–c25 of each octave-card slot connect to pins c1–c12 of the slot to its right, tone by tone. Slot 3 receives the 12 raw squares of the TOS. Keep these lines away from V\_REF and the card outputs; they carry 12 V edges.

### Grounding and supply

- Separate AGND and DGND planes, joined at one star point on the master card.
- CD4013 dividers and the CD40109B level shifters get their own +12 V digital rail (c27), filtered from the main +12 V.
- The Pico 2 and its +5 V regulator sit on DGND, next to the level shifters and away from the summers.
- 10 µF per rail at each slot, 100 nF at each IC on the cards.
- Quiescent load: with all keys released and all drawbars full, the drawbar buses source 6 × 13 mA into the key buffers.

The master card and the key card use their own pinout; only their signal list above is fixed so far.

## 10. Verification and open items

The whole instrument was simulated in LTspice: all 150 crosspoints, 65 choppers, 72 dividers, 25 key buffers, 6 drawbar buffers, 6 mixers, 12 Sallen-Key stages, V\_REF and the master summers, with the Pico 2 TOS as ideal sources at its quantized frequencies. Every block was first verified on its own testbench. The netlists of the cards and the backplane are generated from the rules of Sections 6 and 9 and checked against the tables. Results, scripts and audio renders: repository folder `sim/` (`sim/README.md`).

### Models

- 1N4148: LTspice standard model, including junction capacitance and reverse recovery.
- TL074 and NE5532: LTspice level-2 macromodel with datasheet gain-bandwidth, slew rate, output headroom and output current limit (TL074 26 mA, NE5532 38 mA).
- CD4013 half: behavioural D flip-flop at 12 V with 300 Ω output resistance.

### Results

| Check | Result |
| --- | --- |
| Crosspoint | 134 µA at V\_D = 10 V, 54 µA at 6 V, 0 at 2 V; a released key draws 0.52 mA per crosspoint |
| Key → tone mapping, all 25 keys alone (generated backplane staircase) | every key sounds exactly its 6 tones, on the right octave card |
| Level of all 150 crosspoints | −0.37 … −0.21 dB relative to one crosspoint |
| Two crosspoints on one tone | +5.67 dB (ideal +6.02) |
| Idle (no key), with C\_L | −75 dB on the noisiest card output (−59 dB for E7 without C\_L) |
| All 25 keys, all drawbars | mixers in range (card 5: −5.2 V); drawbar bus 9.87 V; master summers clip only for this unmusical 150-crosspoint cluster |
| Drawbar law | 0.2 → −24.5 dB, 0.5 → −7.9 dB, 1.0 → −0.3 dB |
| Key envelope | tone starts 2.1 ms after the key press, full at 4.7 ms; fades 4.7–14.5 ms after the release |
| Sine filters (incl. Monte-Carlo 1 % / 2 %) | 3rd harmonic ≤ −30.4 dBc, ripple ≤ 1.3 dB (card 7: ≤ −46.7 dBc) |
| Divider chain from the Pico 2 C8 | exact to 0.0002 cent, 50 % duty, 0.26 V low under load |
| Any-key detector | Pico input 0 / 3.18 V; 2.0 ms after the first key, 13 ms after the last release; legato holds |
| Percussion (full instrument) | 2⅔′ tone −1.2 dB at the attack, −14 dB 150 ms later; legato notes get no new attack; DAC 7.8 V, ripple 0.8 mV |
| Overdrive (JFET) | DRIVE 0 clean; DRIVE 1: single note 2.4 % THD (H2 −32.5 dBc), full chord 21 % with 6.6 dB compression |
| Master summer and output | 0.00 dB per input; high-pass 15.8 Hz |

The realtime plugdata model, generated from the same values, reproduces these results (`sim/results/plugdata_vs_ltspice.md`).

### Open items (not simulated)

- [ ] Pico 2 firmware, CD40109B level shifters and the +5 V supply (the simulation assumes ideal 0/12 V squares at the quantized frequencies, and models the percussion PWM and the vibrato delay as firmware behaviour)
- [ ] Op-amp behaviour beyond the macromodels (vendor models, temperature)
- [ ] Crosstalk of the 12 V raw squares on the backplane into V\_REF and the card outputs (depends on the layout)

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
| Envelope RC after the key buffer (100 Ω, 100 µF to GND; revision 1) | the TL074 sits in its 26 mA current limit for about 45 ms per key, the tone starts only 17 ms after the key press, and the electrolytic capacitor is reverse biased at −2 V. Replaced by the RC at the buffer input |
| Capacitor on each tone node as envelope | attack and release equal and not adjustable |
| PWM gate per key (comparator against a shared triangle) | true multiplication, but needs a PWM carrier filter and 6 extra comparator ICs |
| One shared envelope on the drawbar reference | paraphonic: one key's release or a new key affects all keys |
| Exact DC-step cancellation with a dummy crosspoint per key | moves V\_REF out of its working range; not worth the parts |
| Classic TOS chip (MK50240 family) | needs about 4 MHz for the top octave C8–B8 at concert pitch with this layout's octave count, and the chips are obsolete. The Pico 2 is crystal-accurate and adds tune and vibrato |
| Original Raspberry Pi Pico (RP2040) as TOS | only 8 PIO state machines for 12 notes |
| CPLD dividers with a variable master clock (Si5351 or VCO) | authentic one-knob tuning and analog vibrato, but more parts and fixed tuning; the Pico 2 was chosen |

### Sources

- [US3748944A – Integrated circuit synthesis and bright wave organ system](https://patents.google.com/patent/US3748944A/enExample)
- [US4297935A – Divider keyer circuit for synthesis organ](https://patents.google.com/patent/US4297935)
- [US3636231A – DC keyed synthesis organ](https://patents.google.com/patent/US3636231A/enExample)
- [US3534144A – Keyer-synthesizer for an electronic musical instrument](https://patents.google.com/patent/US3534144A/OSRAM)
- [Don Lancaster: Synthesized Musical Instruments, Popular Electronics 8/1975](https://www.tinaja.com/glib/pop_elec/synth_mus_insts_8_75.pdf)
- [Wersi Galaxy service manual](https://www.manualslib.com/manual/1525760/Wersi-Galaxy.html?page=14)
- [Hammond organ technical information](https://www.b3world.com/hammond-technical-information-03.html)

## 12. Revisions

| Rev. | Change | Reason (verified in `sim/`) |
| --- | --- | --- |
| 1 | First design, checked in Falstad CircuitJS and ngspice | – |
| 2 – R1 | Tone-node capacitor C\_L = 220 pF C0G per tone | Diode capacitance let every idle tone leak into the mixer (−53 dB for the highest tone); now ≤ −84 dB |
| 2 – R2 | Envelope RC moved to the key buffer input (3.3 kΩ, 1 µF film); key line driven directly | Current limit of the TL074 with 100 Ω / 100 µF, 17 ms latency, reverse-biased electrolytic |
| 2 – R4 | Master summer feedback 10 kΩ → 4.7 kΩ | 10 kΩ clips with ten fingers at full registration |
| 2 – R5 | Whole organ one octave lower: keys C3–C5, tones C2–E7, octave cards 2–7, TOS C8–B8; sine filters moved down one card with R doubled | Musical decision |
| 2 – R6 | TOS = Raspberry Pi Pico 2 (12 PIO state machines, 150 MHz, tune and vibrato), CD40109B level shifters | Design choice; replaces the unspecified TOS chip |
| 3 – R7 | Any-key detector (diode-OR + comparator) to the Pico 2; percussion (3rd harmonic, normal, fast, on/off) as Pico PWM → DAC → summing input of the 2⅔′ drawbar buffer | Feature request; no extra crosspoints needed |
| 3 – R8 | Delayed vibrato (300 ms after the first key, 200 ms fade-in, switch) in the Pico 2 firmware | Feature request; uses the same detector |
| 3 – R9 | Overdrive stage with cabinet low-pass after each master output, DRIVE fader | Feature request (B3 preamp/cabinet character) |
| 3b – R9b | Overdrive stage replaced: two J201 JFET stages (triode-like square law), dual-gang DRIVE (input level + dry/wet crossfade), 3.5 kHz 2nd-order cabinet | The diode clipper sounded too harsh |
