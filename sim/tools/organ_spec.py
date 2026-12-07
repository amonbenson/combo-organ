"""Single source of truth for the organ's pitch layout and component values.

Every generator and check imports from here (LTspice cards and scenarios, the
plugdata model, the verification scripts, the design-document tables).

Pitch layout (revision R5, "one octave deeper"):
  keys      25 keys C3..C5  (MIDI 48..72); the 8' drawbar sounds at key pitch
  tones     65 tones C2..E7 (MIDI 36..100) on octave cards 2..7
  TOS       Raspberry Pi Pico 2 (RP2350) producing C8..B8 (MIDI 108..119)
  dividers  six CD4013 stages per note: octave 7 (card 7) ... octave 2 (card 2)
"""
from __future__ import annotations

import math

NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# ------------------------------------------------------------------ layout
KEY_LO, KEY_HI = 48, 72                 # C3 .. C5
KEYS = range(KEY_LO, KEY_HI + 1)
CARDS = range(2, 8)                      # octave cards 2 .. 7 (card n carries tones C(n)..B(n))
TOS_OCT = 8                              # TOS octave: C8 .. B8
FOOTAGES = [("16", -12), ("8", 0), ("4", 12), ("223", 19), ("2", 24), ("135", 28)]
FOOT_LABEL = {"16": "16'", "8": "8'", "4": "4'", "223": "2 2/3'", "2": "2'", "135": "1 3/5'"}
TOP_CARD = max(CARDS)


def midi_name(m: int) -> str:
    return f"{NOTE[m % 12]}{m // 12 - 1}"


def midi_freq(m: int) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def tone_midi(card: int, i: int) -> int:
    return 12 * (card + 1) + i


def key_on_pin(card: int, p: int) -> int:
    """Backplane key staircase: key-window pin p of octave card n carries this key (MIDI)."""
    return 12 * card + p - 16


# Expected crosspoint map (design document Section 6): (card, footage) -> (count, first pin, last pin)
DOC_TABLE = {(2, "16"): (12, 40, 51), (3, "16"): (12, 40, 51), (3, "8"): (12, 28, 39),
             (4, "16"): (1, 40, 40), (4, "8"): (12, 28, 39), (4, "4"): (12, 16, 27),
             (4, "223"): (5, 16, 20), (5, "8"): (1, 28, 28), (5, "4"): (12, 16, 27),
             (5, "223"): (12, 9, 20), (5, "2"): (12, 4, 15), (5, "135"): (8, 4, 11),
             (6, "4"): (1, 16, 16), (6, "223"): (8, 9, 16), (6, "2"): (12, 4, 15),
             (6, "135"): (12, 0, 11), (7, "2"): (1, 4, 4), (7, "135"): (5, 0, 4)}
XP_PER_CARD = [12, 24, 30, 45, 33, 6]

# ------------------------------------------------------------- sine filters
# 4th-order 1 dB Chebyshev, two unity-gain equal-R Sallen-Key stages, fc = 1.05 x highest tone.
# Values = the previous design one card higher with R doubled (exactly half the frequency,
# same Q), R rounded to E96, C in E12. (R1, C11, C21, R2, C12, C22) in ohm / farad.
SINE = {2: (31.6e3, 270e-9, 5.6e-9, 30.9e3, 120e-9, 47e-9),
        3: (30.9e3, 150e-9, 2.7e-9, 27.4e3, 68e-9, 27e-9),
        4: (28.0e3, 82e-9, 1.5e-9, 32.4e3, 27e-9, 12e-9),
        5: (32.4e3, 33e-9, 680e-12, 31.6e3, 15e-9, 5.6e-9),
        6: (29.4e3, 18e-9, 390e-12, 28.0e3, 8.2e-9, 3.3e-9),
        7: (28.7e3, 15e-9, 270e-12, 30.9e3, 5.6e-9, 2.2e-9)}


def eng(v: float) -> str:
    """Engineering notation for netlists: 31600 -> 31.6k, 2.7e-07 -> 270n."""
    for exp, suf in ((1e3, "k"), (1, ""), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")):
        if abs(v) >= exp * 0.999:
            x = v / exp
            return f"{x:.4g}{suf}"
    return f"{v:g}"


# ------------------------------------------------------------- Pico 2 TOS
# RP2350, 12 MHz crystal -> 150 MHz system clock, one PIO state machine per note.
# Each state machine counts a half-period of N system clocks and toggles its pin,
# so f = F_SYS / (2 N). Tune and (linear) vibrato change N at about 1 kHz
# (pull noblock: new value at the next edge, glitch-free).
F_SYS = 150e6
A4 = 440.0


def pico_plan(a4: float = A4, f_sys: float = F_SYS):
    """List of dicts: note, target f, half-period count N, realised f, error in cents."""
    out = []
    for i in range(12):
        m = 12 * (TOS_OCT + 1) + i
        f = a4 * 2 ** ((m - 69) / 12)
        n = round(f_sys / (2 * f))
        fr = f_sys / (2 * n)
        out.append(dict(note=midi_name(m), midi=m, f_target=f, N=n, f_real=fr,
                        cents=1200 * math.log2(fr / f)))
    return out


# ------------------------------------------------------------- revision 5
# Control block on the master card (one TL074 + one NPN): the any-key detector output ANYN
# charges the first-key envelope E, which drives the percussion (P lifts the bottom of the
# 2 2/3' drawbar pot) and releases the vibrato shunt; the triangle LFO is AC-coupled onto the
# pitch CV N, the Pico's only analog input. Values below = LTspice tb08 / tb13 results, used
# by the behavioural models (plugdata).
PERC_FOOT = "223"        # percussion on the 2 2/3' bus (3rd harmonic), hard-wired
DETECTOR_ON = 1.85e-3    # s, ANYN falls after the first key press (tb08)
DETECTOR_OFF = 13.6e-3   # s, ANYN rises after the last key release (tb08)
E_IDLE = 9.36            # V, first-key envelope E while no key sounds (tb08)
E_TAU = 0.156            # s, decay of E after the first key: CE (RD || RB) (tb08)
E_TAU_CHARGE = 4.7e3 * 2.2e-6   # s, recharge of E through RC while no key sounds
LFO_R1, LFO_R2, LFO_C = 47e3, 100e3, 1e-6   # Schmitt divider and integrator capacitor
LFO_RMIN, LFO_RPOT = 56e3, 100e3            # integrator resistor: 56k + RATE pot (RATE 1 = fastest)
VIB_CENT = 16.5          # cent, peak vibrato at full DEPTH (tb13: +-16.5 .. +-16.9 cent)
VIB_10, VIB_90 = 0.317, 0.528   # s after the first key: vibrato at 10 % / 90 % of full depth (tb13)
TUNE_CENT = 50.7         # cent at the stops of the TUNE pot (tb13)
PICO_ADC_REFERENCE = 3.3  # V, ADC full scale = the Pico's 3.3 V (ratiometric tune pot)
PITCH_CV_SPAN = 150      # cent over the ADC range: pitch = (N / 3.3 V - 0.5) * 150 cent
# overdrive stage (one per master output, revision 3b): two J201 common-source stages
# ("triode-like"), DRIVE = dual-gang pot: JFET input level gw = OD_GMAX * 10^(-OD_RANGE (1-DRIVE))
# and a linear dry/wet crossfade; JFET path scaled by 1/(OD_GMAX * OD_GAIN); cabinet = 2nd-order
# Sallen-Key low-pass (OD_CAB_R, OD_CAB_C1, OD_CAB_C2) = 3.5 kHz Butterworth.
OD_GMAX = 0.08
OD_RANGE = 0.5
OD_GAIN = 172.0          # small-signal gain of the two JFET stages at 1 kHz (LTspice)
OD_CAB_R, OD_CAB_C1, OD_CAB_C2 = 10e3, 6.8e-9, 3.3e-9

# ------------------------------------------------------------- circuit values
RFSUM = 4.7e3            # master summer feedback (R4)
CL_TONE = 220e-12        # tone-node capacitor (R1)
KEY_RC, KEY_CE = 3.3e3, 1e-6   # key buffer input RC (R2)


if __name__ == "__main__":
    print(f"keys {midi_name(KEY_LO)}..{midi_name(KEY_HI)}, cards {CARDS.start}..{TOP_CARD}")
    for r in pico_plan():
        print(f"{r['note']:4s} {r['f_target']:9.3f} Hz  N = {r['N']:5d}  -> {r['f_real']:9.3f} Hz  {r['cents']:+.3f} cent")
