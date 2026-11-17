"""Generate the card-level LTspice library and full-system netlists.

The crosspoint map is NOT typed in by hand: it is derived from the two
rules of the design document and then checked against the Section 6 table.

  tone   = key + footage offset          (16' -12, 8' 0, 4' +12, 2 2/3' +19, 2' +24, 1 3/5' +28)
  pin p  = i - o + 28                    (octave card n, tone index i, offset o)
  pin p on card n carries key MIDI 12 n + p - 16   (key staircase, Section 9)

Outputs
  sim/ltspice/lib/organ_cards.lib          OCTAVE_CARD_2..7, KEY_CARD, TOS, MASTER_CARD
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

from organ_spec import PERC_FOOT  # noqa: E402
from organ_spec import (NOTE, FOOTAGES, FOOT_LABEL, KEYS, CARDS, TOP_CARD, TOS_OCT, DOC_TABLE,  # noqa: F401
                        XP_PER_CARD, SINE, F_SYS, eng, midi_name, midi_freq, key_on_pin, tone_midi,
                        pico_plan, RFSUM, CL_TONE, KEY_LO, KEY_HI, PERC_TAU)

RFSUM_DEFAULT = eng(RFSUM)    # master summer feedback (doc: 10k; revision R4, see sim/README.md)
CL_TONE_STR = eng(CL_TONE)    # tone-node capacitor (revision R1)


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
                tone = tone_midi(n, i)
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
    assert got == DOC_TABLE, f"crosspoint map differs from Section 6: {got}"
    per_card = [sum(1 for x in xps if x["card"] == n) for n in CARDS]
    tones = {x["tone"] for x in xps}
    assert per_card == XP_PER_CARD, per_card
    assert len(xps) == 150 and len(tones) == 65
    assert min(tones) == KEY_LO - 12 and max(tones) == KEY_HI + 28
    return per_card, tones


# ---------------------------------------------------------------- library
def card_ports():
    kw = " ".join(f"KW{p}" for p in range(52))
    db = " ".join(f"DB{f}" for f, _ in FOOTAGES)
    si = " ".join(f"SI{i}" for i in range(12))
    so = " ".join(f"SO{i}" for i in range(12))
    return f"{kw} {db} VREF SQOUT SINOUT {si} {so} VP VN"


def tos_phase(i):
    """Start delay of TOS note i (free-running oscillators: different start phases)."""
    f = pico_plan()[i]["f_real"]
    return ((i * 0.37) % 1.0) / f


def gen_octave_card(n, xps, fast=False):
    mine = [x for x in xps if x["card"] == n]
    used = sorted({x["i"] for x in mine})
    L = [f"* ---- Octave card {n}: tones {midi_name(12*(n+1))}..{midi_name(12*(n+1)+11)}, "
         f"{len(mine)} crosspoints, {len(used)} choppers",
         f".subckt OCTAVE_CARD_{n} {card_ports()}",
         "* dividers (CD4013 halves): raw squares of octave n+1 -> octave n"]
    for i in range(12):
        if not fast:
            L.append(f"XD{i} SI{i} SO{i} DIVIDER")
        else:
            # FAST variant: the divider output as an ideal, phase-equivalent 0/12 V square
            # (all octaves rise together with the first TOS edge, as the toggle chain does),
            # 300 ohm like a CD4013 output. The real chain is verified in tb06 and in the
            # runs that use organ_cards.lib.
            f = pico_plan()[i]["f_real"] / 2 ** (TOS_OCT - n)
            L.append(f"VD{i} SO{i}x 0 PULSE(0 12 {tos_phase(i):.6e} 40n 40n {0.5 / f - 40e-9:.6e} {1 / f:.6e})")
            L.append(f"RD{i} SO{i}x SO{i} 300")
            L.append(f"RDI{i} SI{i} 0 1G")
    L.append("* crosspoints  (drawbar bus, key window pin, tone node)")
    for x in mine:
        L.append(f"XX{x['i']}_{x['foot']} DB{x['foot']} KW{x['pin']} L{x['i']} CROSSPOINT"
                 f"   ; {midi_name(x['tone'])} {FOOT_LABEL[x['foot']]} <- key {midi_name(x['key'])}")
    L.append("* choppers (tone node, raw square, mixer input)")
    for i in used:
        L.append(f"XH{i} L{i} SO{i} MIX CHOPPER CL={CL_TONE_STR}")
    L.append("* mixer and sine filter")
    L.append("XMX MIX VREF SQOUT VP VN MIXER")
    r1, c11, c21, r2, c12, c22 = (eng(v) for v in SINE[n])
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
    L = ["* ---- Key card: 25 key buffers with envelope RC, any-key-down detector",
         "* PIN: detector output to the Pico 2 input (0 / 3.16 V); V33: the Pico's 3.3 V",
         f".subckt KEY_CARD {g} {k} PIN V33 VP VN"]
    for m in KEYS:
        L.append(f"XKB{m} G{m} K{m} VP VN KEY_BUFFER   ; {midi_name(m)}")
    L.append("* any-key-down detector: diode-OR of all key lines, comparator (threshold 3 V)")
    for m in KEYS:
        L.append(f"DA{m} K{m} ANY 1N4148")
    L.append("RANY ANY VN 100k")
    L.append("XDET ANY PIN V33 VP VN ANYKEY_COMP")
    L.append(".ends KEY_CARD\n")
    return "\n".join(L)


def gen_tos():
    outs = " ".join(f"T{i}" for i in range(12))
    L = ["* ---- Top-octave synthesizer: Raspberry Pi Pico 2 (RP2350), 150 MHz, one PIO",
         "* state machine per note, f = F_SYS / (2 N) with integer half-period N (see",
         "* sim/tools/organ_spec.py). 3.3 V outputs level-shifted to 0/12 V by CD40109B",
         "* (modelled as ideal 0/12 V, 40 ns edges, 300 ohm). DETUNE: relative tune/vibrato.",
         f".subckt TOS {outs} params: DETUNE=0"]
    for i, r in enumerate(pico_plan()):
        f = r["f_real"]
        L.append(f"V{i} T{i}i 0 PULSE(0 12 {tos_phase(i):.6e} 40n 40n {{0.5/({f:.5f}*(1+DETUNE))-40n}} "
                 f"{{1/({f:.5f}*(1+DETUNE))}})   ; {r['note']} N={r['N']} {f:.3f} Hz ({r['cents']:+.3f} cent)")
        L.append(f"R{i} T{i}i T{i} 300")
    L.append(".ends TOS\n")
    return "\n".join(L)


def gen_master_card():
    tos = " ".join(f"T{i}" for i in range(12))
    db = " ".join(f"DB{f}" for f, _ in FOOTAGES)
    sq = " ".join(f"SQ{n}" for n in CARDS)
    sn = " ".join(f"SN{n}" for n in CARDS)
    vs = " ".join(f"VS{f}" for f, _ in FOOTAGES)
    L = ["* ---- Master card: TOS, 6 drawbar buffers, V_REF, square/sine summers,",
         "* percussion DAC + summing buffer on the 2 2/3' drawbar, overdrive stages.",
         "* Drawbars are driven by set-point voltages VS<f> (pot wiper voltage,",
         "* 1.93 V = off ... 9.99 V = full), see DRAWBAR / DRAWBAR_CV.",
         "* PWM: the Pico 2 percussion PWM output (modelled as its average, see the system netlist).",
         "* OUTSQ/OUTSIN: summer outputs (line level); OUTSQD/OUTSIND: after the overdrive stage.",
         f".subckt MASTER_CARD {tos} {db} VREF {sq} {sn} OUTSQ OUTSIN OUTSQD OUTSIND {vs} PWM VP VN "
         f"params: RFSUM={RFSUM_DEFAULT} DRIVE=0"]
    L.append(f"XTOS {tos} TOS")
    for f, _ in FOOTAGES:
        if f == PERC_FOOT:
            L.append(f"XDB{f} VS{f} VPERC DB{f} VP VN DRAWBAR_SUM   ; percussion added here")
        else:
            L.append(f"XDB{f} VS{f} DB{f} VP VN DRAWBAR_CV")
    L.append("XDAC PWM VPERC VP VN PERC_DAC")
    L.append("XVR VREF VP VN VREF_GEN")
    L.append(f"XSSQ {sq} VREF OUTSQ VP VN SUMMER6 RF={{RFSUM}}")
    L.append(f"XSSN {sn} VREF OUTSIN VP VN SUMMER6 RF={{RFSUM}}")
    L.append("XODQ OUTSQ OUTSQD VP VN OVERDRIVE DRIVE={DRIVE}")
    L.append("XODN OUTSIN OUTSIND VP VN OVERDRIVE DRIVE={DRIVE}")
    L.append(".ends MASTER_CARD\n")
    return "\n".join(L)


def write_library(xps, fast=False):
    parts = ["* =====================================================================",
             "* DIY Divider Organ - card-level subcircuits" + (" (FAST: ideal divider outputs)" if fast else ""),
             "* GENERATED by sim/tools/gen_organ.py - do not edit by hand",
             "* Requires organ_models.lib and organ_blocks.lib",
             "* =====================================================================", ""]
    parts.append(gen_tos())
    parts.append(gen_master_card())
    parts.append(gen_key_card())
    for n in CARDS:
        parts.append(gen_octave_card(n, xps, fast))
    name = "organ_cards_fast.lib" if fast else "organ_cards.lib"
    (LIB / name).write_text("\n".join(parts), encoding="ascii")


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


def percussion_triggers(sc, delay=2.5e-3):
    """Single trigger: times where the number of held keys goes from 0 to 1 (+ detector and
    firmware delay). Release is detected when the key line falls below the comparator
    threshold, about 13 ms after the contact opens (tb08)."""
    ev = []
    for k, a, b in sc["notes"]:
        ev += [(a, +1), (b + 13e-3, -1)]
    ev.sort()
    n, out = 0, []
    for t, d in ev:
        if d > 0 and n == 0:
            out.append(t + delay)
        n += d
    return out


def pwm_expr(trig):
    """Average Pico PWM output (0..3.3 V): 3.3 V * exp(-(t - T_i)/tau) after each trigger T_i."""
    if not trig:
        return "0"
    # nested if, built from the end: before T1 -> 0; between T_i and T_{i+1} -> envelope i
    expr = f"3.3*exp(-(time-{trig[-1]:.6f})/{PERC_TAU})"
    for i in range(len(trig) - 2, -1, -1):
        expr = f"if(time<{trig[i+1]:.6f}, 3.3*exp(-(time-{trig[i]:.6f})/{PERC_TAU}), {expr})"
    return f"if(time<{trig[0]:.6f}, 0, {expr})"


def gen_system(sc: dict) -> str:
    """sc: dict(name, tstop, notes=[(midi, t_on, t_off)], drawbars=[(t, {foot: pos})], ...)"""
    name, tstop = sc["name"], sc["tstop"]
    assert all(k in KEYS for k, _, _ in sc["notes"]), f"note outside {midi_name(KEY_LO)}..{midi_name(KEY_HI)}"
    L = [f"* DIY Divider Organ - full system, scenario '{name}'",
         "* GENERATED by sim/tools/gen_organ.py - do not edit by hand",
         f"* {sc.get('description', '')}",
         ".include ../lib/organ_models.lib",
         ".include ../lib/organ_blocks.lib",
         f".include ../lib/{'organ_cards_fast.lib' if sc.get('fast_dividers') else 'organ_cards.lib'}",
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
    L.append("* ---- Pico 2: 3.3 V rail and percussion PWM (firmware behaviour)")
    L.append("V33 V33 0 3.3")
    trig = percussion_triggers(sc) if sc.get("percussion") else []
    L.append(f"* percussion triggers (first key after all keys up + 2.0 ms detector + 0.5 ms firmware): "
             + (", ".join(f"{t*1e3:.1f} ms" for t in trig) if trig else "none (percussion off)"))
    L.append(f"BPWM PWM 0 V={pwm_expr(trig)}")
    L.append("* ---- slot 1: master card")
    L.append(f"XMASTER {tos} {db} VREF {sq} {sn} OUTSQ OUTSIN OUTSQD OUTSIND {vs} PWM VP VN MASTER_CARD"
             + (f" RFSUM={sc['rfsum']}" if "rfsum" in sc else "") + f" DRIVE={sc.get('drive', 0)}")
    L.append("* ---- slot 2: key card")
    L.append(f"XKEYCARD {' '.join(f'G{m}' for m in KEYS)} {' '.join(f'K{m}' for m in KEYS)} PIN V33 VP VN KEY_CARD")
    L.append(f"* ---- slots 3..8: octave cards {TOP_CARD}..{CARDS.start} (key staircase + divider chain)")
    for n in sorted(CARDS, reverse=True):
        kw = []
        for p in range(52):
            k = key_on_pin(n, p)
            kw.append(f"K{k}" if k in KEYS else f"NC_{n}_{p}")
        si = " ".join(f"T{i}" if n == TOP_CARD else f"R{n+1}_{i}" for i in range(12))
        so = " ".join(f"R{n}_{i}" for i in range(12))
        L.append(f"XOCT{n} {' '.join(kw)} {db} VREF SQ{n} SN{n} {si} {so} VP VN OCTAVE_CARD_{n}")
    L.append("* ---- analysis")
    L.append(".options plotwinsize=0")
    L.append(f".tran 0 {tstop} 0 {sc.get('maxstep', '5u')}")
    saves = ["V(OUTSQ)", "V(OUTSIN)", "V(OUTSQD)", "V(OUTSIND)", "V(VREF)", "V(PIN)"] + \
        [f"V(SQ{n})" for n in CARDS] + [f"V(SN{n})" for n in CARDS]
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
    write_library(xps, fast=True)
    print("wrote", LIB / "organ_cards.lib", "and organ_cards_fast.lib")
    scs = json.loads(Path(a.scenarios).read_text())
    for sc in scs:
        print("wrote", write_system(sc))


if __name__ == "__main__":
    main()
