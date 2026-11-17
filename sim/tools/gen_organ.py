"""Generate the card-level LTspice library and full-system netlists.

The crosspoint map is NOT typed in by hand: it is derived from the two
rules of the design document and then checked against the Section 6 table.

  tone   = key + footage offset          (16' -12, 8' 0, 4' +12, 2 2/3' +19, 2' +24, 1 3/5' +28)
  pin p  = i - o + 28                    (octave card n, tone index i, offset o)
  pin p on card n carries key MIDI 12 n + p - 16   (key staircase, Section 9)

Outputs
  sim/ltspice/lib/organ_cards.lib          OCTAVE_CARD_3..8, KEY_CARD, TOS, MASTER_CARD
  sim/ltspice/system/<scenario>.cir        full instrument for one playing scenario
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "sim" / "ltspice" / "lib"
SYS = ROOT / "sim" / "ltspice" / "system"

NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FOOTAGES = [("16", -12), ("8", 0), ("4", 12), ("223", 19), ("2", 24), ("135", 28)]
FOOT_LABEL = {"16": "16'", "8": "8'", "4": "4'", "223": "2 2/3'", "2": "2'", "135": "1 3/5'"}
KEYS = range(60, 85)          # C4 .. C6
CARDS = range(3, 9)           # octave cards 3 .. 8
RFSUM_DEFAULT = "4.7k"        # master summer feedback (doc: 10k; revision R4, see sim/README.md)
CL_TONE = "220p"              # tone-node capacitor (revision, see sim/README.md)

# Sine filter values, design document Section 8: R1 C11 C21 R2 C12 C22
SINE = {3: ("15.8k", "270n", "5.6n", "15.4k", "120n", "47n"),
        4: ("15.4k", "150n", "2.7n", "13.7k", "68n", "27n"),
        5: ("14.0k", "82n", "1.5n", "16.2k", "27n", "12n"),
        6: ("16.2k", "33n", "680p", "15.8k", "15n", "5.6n"),
        7: ("14.7k", "18n", "390p", "14.0k", "8.2n", "3.3n"),
        8: ("14.3k", "15n", "270p", "15.4k", "5.6n", "2.2n")}

# Design document Section 6 (card, footage) -> (crosspoints, first pin, last pin)
DOC_TABLE = {(3, "16"): (12, 40, 51), (4, "16"): (12, 40, 51), (4, "8"): (12, 28, 39),
             (5, "16"): (1, 40, 40), (5, "8"): (12, 28, 39), (5, "4"): (12, 16, 27),
             (5, "223"): (5, 16, 20), (6, "8"): (1, 28, 28), (6, "4"): (12, 16, 27),
             (6, "223"): (12, 9, 20), (6, "2"): (12, 4, 15), (6, "135"): (8, 4, 11),
             (7, "4"): (1, 16, 16), (7, "223"): (8, 9, 16), (7, "2"): (12, 4, 15),
             (7, "135"): (12, 0, 11), (8, "2"): (1, 4, 4), (8, "135"): (5, 0, 4)}


def midi_name(m: int) -> str:
    return f"{NOTE[m % 12]}{m // 12 - 1}"


def midi_freq(m: int) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def key_on_pin(n: int, p: int) -> int:
    return 12 * n + p - 16


def crosspoints():
    """List of fitted crosspoints: dicts with card, tone index, footage, pin, key."""
    out = []
    for n in CARDS:
        for i in range(12):
            for fname, o in FOOTAGES:
                p = i - o + 28
                if not 0 <= p <= 51:
                    continue
                k = key_on_pin(n, p)
                tone = 12 * (n + 1) + i
                assert tone == k + o
                if k in KEYS:
                    out.append(dict(card=n, i=i, foot=fname, pin=p, key=k, tone=tone))
    return out


def check_against_doc(xps):
    got = {}
    for x in xps:
        c = got.setdefault((x["card"], x["foot"]), [0, 99, -1])
        c[0] += 1
        c[1] = min(c[1], x["pin"])
        c[2] = max(c[2], x["pin"])
    got = {k: tuple(v) for k, v in got.items()}
    assert got == DOC_TABLE, f"crosspoint map differs from Section 6:\n{got}"
    per_card = [sum(1 for x in xps if x["card"] == n) for n in CARDS]
    tones = {x["tone"] for x in xps}
    assert per_card == [12, 24, 30, 45, 33, 6], per_card
    assert len(xps) == 150 and len(tones) == 65
    assert min(tones) == 48 and max(tones) == 112          # C3 .. E8
    return per_card, tones


# ---------------------------------------------------------------- library
def card_ports():
    kw = " ".join(f"KW{p}" for p in range(52))
    db = " ".join(f"DB{f}" for f, _ in FOOTAGES)
    si = " ".join(f"SI{i}" for i in range(12))
    so = " ".join(f"SO{i}" for i in range(12))
    return f"{kw} {db} VREF SQOUT SINOUT {si} {so} VP VN"


def gen_octave_card(n, xps):
    mine = [x for x in xps if x["card"] == n]
    used = sorted({x["i"] for x in mine})
    L = [f"* ---- Octave card {n}: tones {midi_name(12*(n+1))}..{midi_name(12*(n+1)+11)}, "
         f"{len(mine)} crosspoints, {len(used)} choppers",
         f".subckt OCTAVE_CARD_{n} {card_ports()}",
         "* dividers (CD4013 halves): raw squares of octave n+1 -> octave n"]
    for i in range(12):
        L.append(f"XD{i} SI{i} SO{i} DIVIDER")
    L.append("* crosspoints  (drawbar bus, key window pin, tone node)")
    for x in mine:
        L.append(f"XX{x['i']}_{x['foot']} DB{x['foot']} KW{x['pin']} L{x['i']} CROSSPOINT"
                 f"   ; {midi_name(x['tone'])} {FOOT_LABEL[x['foot']]} <- key {midi_name(x['key'])}")
    L.append("* choppers (tone node, raw square, mixer input)")
    for i in used:
        L.append(f"XH{i} L{i} SO{i} MIX CHOPPER CL={CL_TONE}")
    L.append("* mixer and sine filter")
    L.append("XMX MIX VREF SQOUT VP VN MIXER")
    r1, c11, c21, r2, c12, c22 = SINE[n]
    L.append(f"XSF SQOUT SINOUT VP VN SINE_FILTER R1={r1} C11={c11} C21={c21} R2={r2} C12={c12} C22={c22}")
    L.append("CVR VREF 0 10u")
    L.append("* key-window pins: 1G leakage so unused pins are not floating")
    for p in range(52):
        L.append(f"RKW{p} KW{p} 0 1G")
    L.append(f".ends OCTAVE_CARD_{n}\n")
    return "\n".join(L)


def gen_key_card():
    g = " ".join(f"G{k}" for k in KEYS)
    k = " ".join(f"K{k}" for k in KEYS)
    L = ["* ---- Key card: 25 key buffers with envelope RC",
         f".subckt KEY_CARD {g} {k} VP VN"]
    for m in KEYS:
        L.append(f"XKB{m} G{m} K{m} VP VN KEY_BUFFER   ; {midi_name(m)}")
    L.append(".ends KEY_CARD\n")
    return "\n".join(L)


def gen_tos():
    outs = " ".join(f"T{i}" for i in range(12))
    L = ["* ---- Top-octave synthesizer (ideal model): C9..B9, 0/12 V squares,",
         "* 40 ns edges, 300 ohm output. Equal temperament, A4 = 440 Hz.",
         f".subckt TOS {outs} params: DETUNE=0"]
    for i in range(12):
        f = midi_freq(120 + i)
        # small, different start phases (a real TOS is free-running)
        ph = (i * 0.37) % 1.0
        L.append(f"V{i} T{i}i 0 PULSE(0 12 {ph / f:.6e} 40n 40n {{0.5/({f:.4f}*(1+DETUNE))-40n}} "
                 f"{{1/({f:.4f}*(1+DETUNE))}})   ; {midi_name(120+i)} {f:.3f} Hz")
        L.append(f"R{i} T{i}i T{i} 300")
    L.append(".ends TOS\n")
    return "\n".join(L)


def gen_master_card():
    tos = " ".join(f"T{i}" for i in range(12))
    db = " ".join(f"DB{f}" for f, _ in FOOTAGES)
    sq = " ".join(f"SQ{n}" for n in CARDS)
    sn = " ".join(f"SN{n}" for n in CARDS)
    vs = " ".join(f"VS{f}" for f, _ in FOOTAGES)
    L = ["* ---- Master card: TOS, 6 drawbar buffers, V_REF, square/sine summers",
         "* Drawbars are driven by set-point voltages VS<f> (pot wiper voltage,",
         "* 1.93 V = off ... 9.99 V = full), see DRAWBAR / DRAWBAR_CV.",
         f".subckt MASTER_CARD {tos} {db} VREF {sq} {sn} OUTSQ OUTSIN {vs} VP VN params: RFSUM={RFSUM_DEFAULT}"]
    L.append(f"XTOS {tos} TOS")
    for f, _ in FOOTAGES:
        L.append(f"XDB{f} VS{f} DB{f} VP VN DRAWBAR_CV")
    L.append("XVR VREF VP VN VREF_GEN")
    L.append(f"XSSQ {sq} VREF OUTSQ VP VN SUMMER6 RF={{RFSUM}}")
    L.append(f"XSSN {sn} VREF OUTSIN VP VN SUMMER6 RF={{RFSUM}}")
    L.append(".ends MASTER_CARD\n")
    return "\n".join(L)


def write_library(xps):
    parts = ["* =====================================================================",
             "* DIY Divider Organ - card-level subcircuits",
             "* GENERATED by sim/tools/gen_organ.py - do not edit by hand",
             "* Requires organ_models.lib and organ_blocks.lib",
             "* =====================================================================", ""]
    parts.append(gen_tos())
    parts.append(gen_master_card())
    parts.append(gen_key_card())
    for n in CARDS:
        parts.append(gen_octave_card(n, xps))
    (LIB / "organ_cards.lib").write_text("\n".join(parts), encoding="ascii")


# ---------------------------------------------------------------- system
def pot_voltage(pos: float) -> float:
    """Drawbar wiper voltage for pot position 0..1 (2.4k / 10k / 2.4k from 12 V)."""
    return 12.0 * (2.4 + 10.0 * pos) / 14.8


def pwl_steps(points, edge=10e-6):
    """points: list of (t, value) step changes, starting value at t=0."""
    out = [(0.0, points[0][1])]
    for t, v in points[1:]:
        prev = out[-1][1]
        out.append((t, prev))
        out.append((t + edge, v))
    return " ".join(f"{t:.6g} {v:.6g}" for t, v in out)


def gen_system(sc: dict) -> str:
    """sc: dict(name, tstop, notes=[(midi, t_on, t_off)], drawbars=[(t, {foot: pos})], ...)"""
    name, tstop = sc["name"], sc["tstop"]
    assert all(k in KEYS for k, _, _ in sc["notes"]), "note outside C4..C6"
    L = [f"* DIY Divider Organ - full system, scenario '{name}'",
         "* GENERATED by sim/tools/gen_organ.py - do not edit by hand",
         f"* {sc.get('description', '')}",
         ".include ../lib/organ_models.lib",
         ".include ../lib/organ_blocks.lib",
         ".include ../lib/organ_cards.lib",
         "* ---- power",
         "VP VP 0 12",
         "VN VN 0 -12",
         "* ---- key contacts (GATE: 1 V = contact closed)"]
    for m in KEYS:
        ev = [(0.0, 0.0)]
        for (k, t_on, t_off) in sc["notes"]:
            if k == m:
                ev += [(t_on, 1.0), (t_off, 0.0)]
        ev.sort()
        if len(ev) == 1:
            L.append(f"VG{m} G{m} 0 0")
        else:
            L.append(f"VG{m} G{m} 0 PWL({pwl_steps(ev, 10e-6)})")
    L.append("* ---- drawbar set points (pot wiper voltages)")
    for f, _ in FOOTAGES:
        ev = [(t, pot_voltage(d.get(f, 0.0))) for t, d in sc["drawbars"]]
        if len(ev) == 1:
            L.append(f"VS{f} VS{f} 0 {ev[0][1]:.4f}   ; {FOOT_LABEL[f]}")
        else:
            L.append(f"VS{f} VS{f} 0 PWL({pwl_steps(ev, 2e-3)})   ; {FOOT_LABEL[f]}")
    tos = " ".join(f"T{i}" for i in range(12))
    db = " ".join(f"DB{f}" for f, _ in FOOTAGES)
    vs = " ".join(f"VS{f}" for f, _ in FOOTAGES)
    sq = " ".join(f"SQ{n}" for n in CARDS)
    sn = " ".join(f"SN{n}" for n in CARDS)
    L.append("* ---- slot 1: master card")
    L.append(f"XMASTER {tos} {db} VREF {sq} {sn} OUTSQ OUTSIN {vs} VP VN MASTER_CARD"
             + (f" RFSUM={sc['rfsum']}" if "rfsum" in sc else ""))
    L.append("* ---- slot 2: key card")
    L.append(f"XKEYCARD {' '.join(f'G{m}' for m in KEYS)} {' '.join(f'K{m}' for m in KEYS)} VP VN KEY_CARD")
    L.append("* ---- slots 3..8: octave cards 8..3 (key staircase + divider chain)")
    for n in sorted(CARDS, reverse=True):
        kw = []
        for p in range(52):
            k = key_on_pin(n, p)
            kw.append(f"K{k}" if k in KEYS else f"NC_{n}_{p}")
        si = " ".join(f"T{i}" if n == 8 else f"R{n+1}_{i}" for i in range(12))
        so = " ".join(f"R{n}_{i}" for i in range(12))
        L.append(f"XOCT{n} {' '.join(kw)} {db} VREF SQ{n} SN{n} {si} {so} VP VN OCTAVE_CARD_{n}")
    L.append("* ---- analysis")
    L.append(".options plotwinsize=0")
    L.append(f".tran 0 {tstop} 0 {sc.get('maxstep', '5u')}")
    saves = ["V(OUTSQ)", "V(OUTSIN)", "V(VREF)"] + [f"V(SQ{n})" for n in CARDS] + [f"V(SN{n})" for n in CARDS]
    saves += [f"V({x})" for x in sc.get("extra_saves", [])]
    if sc.get("save_tone_nodes"):
        used = sorted({(x["card"], x["i"]) for x in crosspoints()})
        saves += [f"V(XOCT{n}:L{i})" for n, i in used]
    L.append(".save " + " ".join(saves))
    L.append(".end")
    return "\n".join(L) + "\n"


def write_system(sc):
    SYS.mkdir(parents=True, exist_ok=True)
    p = SYS / f"{sc['name']}.cir"
    p.write_text(gen_system(sc), encoding="ascii")
    (SYS / f"{sc['name']}.json").write_text(json.dumps(sc, indent=1))
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(Path(__file__).with_name("scenarios.json")))
    a = ap.parse_args()
    xps = crosspoints()
    per_card, tones = check_against_doc(xps)
    print(f"crosspoint map OK: {len(xps)} crosspoints, per card {per_card}, {len(tones)} tones "
          f"{midi_name(min(tones))}..{midi_name(max(tones))}")
    write_library(xps)
    print("wrote", LIB / "organ_cards.lib")
    scs = json.loads(Path(a.scenarios).read_text())
    for sc in scs:
        print("wrote", write_system(sc))


if __name__ == "__main__":
    main()
