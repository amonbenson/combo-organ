"""Write sim/tools/scenarios.json (playing scenarios for the full-system runs).

Keys are MIDI numbers on the C3..C5 keyboard (organ_spec.KEYS). Drawbar positions are
0..1 (pot travel). Long runs are split into chunks that LTspice can run in parallel.
"""
import json
from pathlib import Path

from organ_spec import KEYS, CARDS

FULL = {"16": 1, "8": 1, "4": 1, "223": 1, "2": 1, "135": 1}
C3, C4, C5 = 48, 60, 72


def chord(ms, t0, t1):
    return [[m, t0, t1] for m in ms]


sc = [{"name": "sys00_smoke", "tstop": "60m", "description": "Smoke test: key C3 pressed 10..45 ms, all drawbars full",
       "notes": [[C3, 0.010, 0.045]], "drawbars": [[0, FULL]], "extra_saves": [f"K{C3}"]}]

# sys01: every key alone, 40 ms on + 15 ms off, all drawbars full; 4 parallel chunks
keys = list(KEYS)
chunks = [keys[0:7], keys[7:13], keys[13:19], keys[19:25]]
for c, ks in enumerate(chunks):
    notes = [[m, 0.010 + 0.055 * j, 0.050 + 0.055 * j] for j, m in enumerate(ks)]
    sc.append({"name": f"sys01_each_key_{c}", "tstop": f"{0.010 + 0.055 * len(ks) + 0.005:.3f}",
               "description": f"Mapping test part {c}: keys {ks[0]}..{ks[-1]} alone for 40 ms (15 ms gap), all drawbars full",
               "notes": notes, "drawbars": [[0, FULL]], "save_tone_nodes": True, "extra_saves": [f"K{m}" for m in ks]})

sc.append({"name": "sys02_poly", "tstop": "0.22",
           "description": "Idle 0-30 ms; C3+C4 30-80 ms (shared tones add); all 25 keys 100-160 ms with all drawbars "
                          "full (worst case); release 160-220 ms. Saves the master summer outputs (headroom).",
           "notes": [[C3, 0.030, 0.080], [C4, 0.030, 0.080]] + [[m, 0.100, 0.160] for m in KEYS],
           "drawbars": [[0, FULL]], "save_tone_nodes": True,
           "extra_saves": [f"K{C3}", f"K{C4}", "DB8", "DB16", "XMASTER:XSSQ:SO", "XMASTER:XSSN:SO"]})

db = [[0.0, {"8": 0.0}]] + [[0.025 * k, {"8": 0.1 * k}] for k in range(1, 11)]
sc.append({"name": "sys03_drawbar_law", "tstop": "0.29",
           "description": "Key C3 held from 5 ms; 8' drawbar stepped 0, 0.1 .. 1.0 every 25 ms, other drawbars off",
           "notes": [[C3, 0.005, 0.29]], "drawbars": db, "extra_saves": [f"K{C3}", "DB8"]})

# audio demos (same physical keys and timing as before; the organ now sounds an octave lower)
A = []
for ms, a, b in [([C3, C3 + 4, C3 + 7, C4], 0.05, 0.40), ([C3, C3 + 5, C3 + 9, C4], 0.40, 0.75),
                 ([C3 + 7, C3 + 11, C4 + 2, C4 + 5], 0.75, 1.10), ([C3, C3 + 4, C3 + 7, C4], 1.10, 1.55)]:
    A += chord(ms, a, b - 0.02)
sc.append({"name": "demo_a_chords", "tstop": "1.70", "description": "Audio demo: chords C - F - G7 - C, drawbars 16' 8' 4' full",
           "notes": A, "drawbars": [[0, {"16": 1, "8": 1, "4": 1}]]})
mel = [C4, C4 + 4, C4 + 7, C5, C4 + 7, C4 + 4, C4, C3 + 7, C4]
B = [[m, 0.05 + 0.16 * k, 0.05 + 0.16 * k + 0.14] for k, m in enumerate(mel)]
B[-1][2] = 1.60
sc.append({"name": "demo_b_melody", "tstop": "1.72", "description": "Audio demo: arpeggio melody, drawbars 8' full, 2 2/3' 3/4, 1 3/5' 0.6",
           "notes": B, "drawbars": [[0, {"8": 1, "223": 0.75, "135": 0.6}]]})
order, db, cur = ["8", "16", "4", "223", "2", "135"], [], {}
for k, f in enumerate(order):
    cur = dict(cur)
    cur[f] = 1.0
    db.append([0.0 if k == 0 else 0.05 + 0.25 * k, cur])
sc.append({"name": "demo_c_registration", "tstop": "1.70",
           "description": "Audio demo: chord C3 E3 G3 held; drawbars pulled out one by one every 250 ms: 8', 16', 4', 2 2/3', 2', 1 3/5'",
           "notes": chord([C3, C3 + 4, C3 + 7], 0.05, 1.55), "drawbars": db})

# percussion + overdrive demo (revision 3): staccato notes retrigger, a legato line triggers once
D = [[C4, 0.05, 0.25], [C4 + 4, 0.35, 0.55], [C4 + 7, 0.65, 0.85],
     [C5, 0.95, 1.20], [C4 + 11, 1.18, 1.40], [C4 + 9, 1.38, 1.60],
     [C3, 1.75, 2.15], [C3 + 7, 1.75, 2.15], [C4, 1.75, 2.15]]
sc.append({"name": "demo_d_percussion", "tstop": "2.25",
           "description": "Audio demo: percussion (3rd harmonic, fast) with drawbars 16' 8'; C4 E4 G4 staccato, "
                          "legato C5-B4-A4 (one trigger), chord C3 G3 C4",
           "notes": D, "drawbars": [[0, {"16": 1, "8": 1}]], "percussion": True,
           "extra_saves": ["DB223"]})

# Vibrato with delay: short notes stay dry, the held chord gets the vibrato after ~0.3 s.
# The TOS follows the pitch CV (TOS_VCO), so the vibrato is in the audio.
E = [[C4, 0.05, 0.20], [C4 + 4, 0.30, 0.45], [C4 + 7, 0.55, 0.70]] + chord([C4, C4 + 4, C4 + 7, C5], 0.85, 2.45)
sc.append({"name": "demo_e_vibrato", "tstop": "2.60",
           "description": "Audio demo: delayed vibrato and percussion, drawbars 16' 8' 4'; staccato C4 E4 G4 "
                          "(no vibrato), then the chord C4 E4 G4 C5 held 1.6 s (vibrato fades in after ~0.3 s)",
           "notes": E, "drawbars": [[0, {"16": 1, "8": 1, "4": 0.6}]], "percussion": True,
           "vibrato": {"rate": 0.6, "depth": 1, "delay": True}, "pitch_cv": True,
           "extra_saves": ["DB223", "T0"]})

# Ideal divider outputs (2x faster) everywhere except the smoke test and sys02, which keep the
# real CD4013 chain as the system-level check of the divider wiring.
for s in sc:
    s["fast_dividers"] = s["name"] not in ("sys00_smoke", "sys02_poly")
Path(__file__).with_name("scenarios.json").write_text(json.dumps(sc, indent=1))
print("\n".join(s["name"] for s in sc))
