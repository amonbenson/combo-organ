# Pico 2 top-octave synthesizer (firmware)

Firmware for the TOS on the master card: a Raspberry Pi Pico 2 (RP2350) that generates the
12 raw squares C8–B8. The specification is in the design document, Section 5
("Top-octave synthesizer"). The frequency plan comes from
[`sim/tools/organ_spec.py`](../../sim/tools/organ_spec.py) (`python sim/tools/organ_spec.py`
prints it).

Interface:

| Item | Specification |
| --- | --- |
| Clock | 12 MHz crystal, PLL to 150 MHz |
| Note outputs | 12 GPIOs (e.g. GP0–GP11), one PIO state machine each, 50 % duty, f = 150 MHz / (2 N) |
| Pitch update | `pull noblock`: a new half-period N takes effect at the next edge (glitch-free) |
| Tune | potentiometer on an ADC input, ±50 cent |
| Vibrato | linear, f · (1 + k · vib), from depth/rate potentiometers or an external CV on the ADC, recomputed at about 1 kHz |
| Output stage | 3 × CD40109B (V_CC 3.3 V, V_DD +12 V digital) → 0–12 V raw squares to slot 3 |
| Power | VSYS +5 V from the master card, GND to DGND |

Not written yet.
