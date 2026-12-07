"""Checks of full-system runs (sim/ltspice/system/<scenario>[.seg<k>].raw).

    python sim/tools/analyze_system.py            # all scenarios with a .raw
    python sim/tools/analyze_system.py sys02_poly sys03_drawbar_law

Methods
  * Mapping: a tone is "keyed" when its tone node L rises above 2.6 V (it
    then sits at V_REF + one diode drop while the raw square is high; an
    idle tone node stays below ~1 V). For every key the set of keyed tones
    must equal {key + footage offset}.
  * Levels: least-squares fit of the expected tones (fundamental and odd
    harmonics 3..9) on each card output; reported in dB relative to one
    crosspoint at full drawbar (fundamental of a 1.5k * 134 uA square).
Writes sim/results/system_results.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from ltraw import RawRead, resample, open_run, run_files  # noqa: E402
from gen_organ import FOOTAGES, FOOT_LABEL, CARDS, crosspoints, midi_freq, midi_name, tone_midi, pico_plan  # noqa: E402
from organ_spec import PITCH_CV_SPAN, PICO_ADC_REFERENCE  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SYS = ROOT / "sim" / "ltspice" / "system"
RES = ROOT / "sim" / "results"
REF = 4 / np.pi * 0.5 * 1.5e3 * 134e-6     # V, fundamental of one full crosspoint
XPS = crosspoints()
USED = sorted({(x["card"], x["i"]) for x in XPS})

rows: list[tuple[str, str, str, bool]] = []


def check(sc, what, value, ok):
    rows.append((sc, what, value, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {sc}: {what}: {value}")


def db(x):
    return 20 * np.log10(np.maximum(np.asarray(x, float), 1e-15) / REF)


def lsq_levels(t, y, t0, t1, tones, harmonics=(1, 3, 5, 7, 9), fs=48e3):
    """Amplitude of each harmonic of each tone (dict tone -> {h: amp})."""
    tu, yu = resample(t, y, fs, t0, t1)
    cols = [np.ones_like(tu), tu - tu.mean()]
    idx = []
    for m in tones:
        for h in harmonics:
            f = h * midi_freq(m)
            if f > fs / 2.2:
                continue
            cols += [np.cos(2 * np.pi * f * tu), np.sin(2 * np.pi * f * tu)]
            idx.append((m, h))
    A = np.stack(cols, axis=1)
    c, *_ = np.linalg.lstsq(A, yu, rcond=None)
    out = {m: {} for m in tones}
    for k, (m, h) in enumerate(idx):
        out[m][h] = float(np.hypot(c[2 + 2 * k], c[3 + 2 * k]))
    resid = yu - A @ c
    return out, float(np.sqrt(np.mean(resid ** 2)))


def rms_db(t, y, t0, t1):
    """Total rms after removing mean and linear trend, in dB relative to the
    rms of one full-drawbar crosspoint fundamental (REF / sqrt 2)."""
    tu, yu = resample(t, y, 48e3, t0, t1)
    yu = yu - np.polyval(np.polyfit(tu - tu.mean(), yu, 1), tu - tu.mean())
    return float(20 * np.log10(np.sqrt(np.mean(yu ** 2)) / (REF / np.sqrt(2)) + 1e-15))


def expected_tones(key, drawbars):
    return {key + o: f for f, o in FOOTAGES if drawbars.get(f, 0) > 0.25}


# ----------------------------------------------------------------- sys01
def sys01(runs):
    """runs: list of (raw, scenario) for the sys01_each_key_* chunks (each key alone)."""
    bad_map, lv_all, sin_h3, worst_idle, n_keys = [], [], [], [], 0
    for r, sc in runs:
        t = r["time"]
        full = sc["drawbars"][0][1]
        for k, t_on, t_off in sc["notes"]:
            n_keys += 1
            w = (t > t_on + 0.010) & (t < t_off)
            keyed = {tone_midi(n, i) for n, i in USED if r[f"V(XOCT{n}:L{i})"][w].max() > 2.6}
            exp = expected_tones(k, full)
            if keyed != set(exp):
                bad_map.append((midi_name(k), sorted(map(midi_name, keyed)), sorted(map(midi_name, exp))))
            worst_idle.append(max(r[f"V(XOCT{n}:L{i})"][w].max() for n, i in USED if tone_midi(n, i) not in exp))
            for n in CARDS:
                mine = sorted(m for m in exp if m // 12 - 1 == n)
                if not mine:
                    continue
                lv, _ = lsq_levels(t, r[f"V(SQ{n})"], t_on + 0.010, t_off, mine)
                lv_all += [db(lv[m][1]) for m in mine]
                sl, _ = lsq_levels(t, r[f"V(SN{n})"], t_on + 0.010, t_off, mine)
                sin_h3 += [20 * np.log10(sl[m][3] / sl[m][1]) for m in mine if 3 in sl[m]]
    nm = "sys01_each_key"
    check(nm, f"key -> tone mapping for all {n_keys} keys (6 tones each, Section 6 / 9)",
          "all correct" if not bad_map else f"wrong: {bad_map}", not bad_map and n_keys == 25)
    check(nm, "highest non-keyed tone node (incl. release tail of the previous key 15 ms earlier)",
          f"{max(worst_idle):.2f} V (output diode D_O conducts above ~2.7 V; keyed nodes sit at ~2.95 V)", max(worst_idle) < 2.6)
    check(nm, f"level of every keyed tone on its card square output ({len(lv_all)} crosspoints)",
          f"{min(lv_all):+.2f} .. {max(lv_all):+.2f} dB re one crosspoint", min(lv_all) > -1.0 and max(lv_all) < 0.5 and len(lv_all) == 150)
    check(nm, "3rd harmonic on the card sine outputs (all keyed tones)",
          f"{min(sin_h3):.1f} .. {max(sin_h3):.1f} dBc (filter alone: <= -31 dBc)", max(sin_h3) < -29)


# ----------------------------------------------------------------- sys02
def sys02(r, sc):
    t = r["time"]
    idle = [rms_db(t, r[f"V(SQ{n})"], 0.005, 0.030) for n in CARDS]
    out_rms = np.sqrt(np.mean(resample(t, r["V(OUTSQ)"], 48e3, 0.005, 0.030)[1] ** 2))
    check(sc["name"], "idle (no key): total rms of the noisiest card square output", f"{max(idle):.1f} dB re one crosspoint", max(idle) < -70)
    check(sc["name"], "idle (no key): master square output rms", f"{out_rms*1e6:.1f} uV", out_rms < 1e-3)
    # summing: C3 + C4 together -> C4 (C3 4' + C4 8', card 4) and C5 (C3 2' + C4 4', card 5) are fed twice
    lv4, _ = lsq_levels(t, r["V(SQ4)"], 0.045, 0.080, [60, 67])
    lv5, _ = lsq_levels(t, r["V(SQ5)"], 0.045, 0.080, [72, 76, 79])
    s4, s5 = db(lv4[60][1]), db(lv5[72][1])
    check(sc["name"], "two crosspoints on one tone (C3 4' + C4 8' -> C4; C3 2' + C4 4' -> C5)",
          f"C4 {s4:+.2f} dB, C5 {s5:+.2f} dB (expected +6.02)", abs(s4 - 6.02) < 0.5 and abs(s5 - 6.02) < 0.5)
    w = (t > 0.110) & (t < 0.160)
    lo = {n: r[f"V(SQ{n})"][w].min() for n in CARDS}
    check(sc["name"], "all 25 keys + all drawbars: lowest card square output",
          ", ".join(f"card {n}: {v:.2f} V" for n, v in lo.items()) + " (TL074 limit about -10.5 V)", min(lo.values()) > -9.5)
    dbv = r["V(DB8)"][w].min()
    check(sc["name"], "drawbar bus 8' while all keys pressed", f"{dbv:.2f} V", dbv > 9.5)
    # master summer headroom (RFSUM 4.7k): normal playing far below saturation; the
    # unmusical all-keys/all-drawbars cluster (150 crosspoints > ~85) is allowed to clip
    so = r["V(XMASTER:XSSQ:SO)"]
    two = so[(t > 0.04) & (t < 0.08)].max()
    full = so[(t > 0.10) & (t < 0.16)].max()
    check(sc["name"], "master summer output (RFSUM 4.7k): C3+C4 all drawbars / all 25 keys all drawbars",
          f"{two:.2f} V / {full:.2f} V (saturation 10.45 V; headroom ~85 simultaneous crosspoints, "
          "the 150-crosspoint cluster is expected to clip)", two < 6)
    post = [rms_db(t, r[f"V(SQ{n})"], 0.195, 0.220) for n in CARDS]
    check(sc["name"], "35..60 ms after releasing all keys: total rms of the noisiest card output", f"{max(post):.1f} dB", max(post) < -60)


# ----------------------------------------------------------------- sys03
def sys03(r, sc):
    t = r["time"]
    key = sc["notes"][0][0]
    card = key // 12 - 1
    vals = []
    for k in range(11):
        t0, t1 = 0.025 * k + 0.008, 0.025 * (k + 1)
        if k == 0:
            t0 = 0.012
        lv, _ = lsq_levels(t, r[f"V(SQ{card})"], t0, t1, [key])
        vals.append(db(lv[key][1]))
    txt = ", ".join(f"{0.1*k:.1f}: {v:+.1f}" for k, v in enumerate(vals))
    check(sc["name"], "8' level vs drawbar position (dB re one full crosspoint)", txt,
          vals[0] < -60 and vals[1] < -40 and abs(vals[10]) < 0.6 and all(np.diff(vals[2:]) > 0))


# ----------------------------------------------------------------- demo_d (percussion)
def first_keys(sc):
    """Note-on times that find no other key down (single trigger: these start the envelope)."""
    notes = sc["notes"]
    starts = sorted({n[1] for n in notes})
    return [a for a in starts if not any(n[1] < a < n[2] for n in notes)]


def tone_level(r, card, midi, start, stop):
    """Level of one tone on a card's square bus, dB re one full crosspoint."""
    t = r["time"]
    tu, yu = resample(t, r[f"V(SQ{card})"], 48e3, start, stop)
    yu = yu - yu.mean()
    window = np.hanning(len(yu))
    frequency = 440 * 2 ** ((midi - 69) / 12)
    amplitude = 2 * abs(np.sum(yu * window * np.exp(-2j * np.pi * frequency * tu))) / np.sum(window)
    return 20 * np.log10(amplitude / (4 / np.pi * 0.5 * 1.5e3 * 134e-6) + 1e-12)


def demo_d(r, sc):
    name = sc["name"]
    t, anyn, e, bus = r["time"], r["V(ANYN)"], r["V(E)"], r["V(DB223)"]
    firsts = first_keys(sc)
    delays = [t[(t > a) & (anyn < 0)][0] - a for a in firsts]
    check(name, "any-key detector ANYN: delay after each first key (incl. key contact)",
          ", ".join(f"{d*1e3:.2f}" for d in delays) + " ms", all(d < 5e-3 for d in delays))
    legato = anyn[(t > 0.96) & (t < 1.60)].max()
    check(name, "ANYN stays low through the legato line C5-B4-A4 (no retrigger)", f"max {legato:+.2f} V", legato < 0)
    peaks = [e[(t > a) & (t < a + 0.01)].max() for a in firsts]
    check(name, "first-key envelope E at each trigger (recharged between the staccato notes)",
          ", ".join(f"{v:.2f}" for v in peaks) + " V", all(v > 8.5 for v in peaks))
    lifts = [bus[(t > a) & (t < a + 0.01)].max() for a in firsts]
    check(name, "2 2/3' bus (drawbar pushed in) lifted by the percussion at each trigger",
          ", ".join(f"{v:.2f}" for v in lifts) + " V", all(v > 9 for v in lifts))
    g0, g1 = tone_level(r, 5, 79, 0.06, 0.08), tone_level(r, 5, 79, 0.20, 0.24)   # C4 -> 2 2/3' = G5 (card 5)
    check(name, "C4 staccato: 2 2/3' tone G5 just after the key / 150 ms later",
          f"{g0:.1f} / {g1:.1f} dB re one crosspoint", g0 > -5 and g1 < g0 - 8)
    c5 = tone_level(r, 6, 91, 0.965, 0.995)                                         # C5 -> 2 2/3' = G6
    b4 = tone_level(r, 6, 90, 1.20, 1.23)                                           # B4 -> 2 2/3' = F#6
    check(name, "legato: 2 2/3' of C5 (G6) at its attack / of B4 (F#6) when played legato",
          f"{c5:.1f} / {b4:.1f} dB (B4 only gets the decaying tail, no new attack)", c5 > -5 and b4 < c5 - 10)


# ----------------------------------------------------------------- demo_e (vibrato)
def peak_to_peak(t, y, start, stop):
    window = (t > start) & (t < stop)
    return y[window].max() - y[window].min()


def note_cents(t, square, start, stop, nominal, periods=8):
    """Pitch of a square wave in cent re `nominal` from rising edges `periods` periods apart, and the
    times of the values. One period of C8 is 239 us; the raw file samples the edges every ~1 us, so a
    single-period value carries several cent of edge-timing noise; 8 periods (1.9 ms) average it out
    and are still short against the vibrato period."""
    window = (t > start) & (t < stop)
    tw, yw = t[window], square[window] - 6
    rising = np.where((yw[:-1] < 0) & (yw[1:] >= 0))[0]
    edges = tw[rising] - yw[rising] * (tw[rising + 1] - tw[rising]) / (yw[rising + 1] - yw[rising])
    span = edges[periods:] - edges[:-periods]
    return 1200 * np.log2(periods / span / nominal), (edges[periods:] + edges[:-periods]) / 2


def demo_e(r, sc):
    name = sc["name"]
    t, n = r["time"], r["V(N)"]
    cents = (n / PICO_ADC_REFERENCE - 0.5) * PITCH_CV_SPAN
    staccato = peak_to_peak(t, cents, 0.1, 0.8)
    check(name, "staccato notes (each < 300 ms): pitch CV swing, no vibrato", f"{staccato:.2f} cent p-p", staccato < 3)
    held = 0.85
    onset = peak_to_peak(t, cents, held, held + 0.2)
    full = peak_to_peak(t, cents, held + 0.8, 2.4)
    check(name, "held chord: pitch CV swing in its first 200 ms / after 800 ms (delayed vibrato)",
          f"{onset:.1f} / {full:.1f} cent p-p", onset < 0.3 * full and 25 < full < 45)
    window = (t > held + 0.8) & (t < 2.4)
    centred = cents[window] - cents[window].mean()
    rising = t[window][1:][(centred[:-1] < 0) & (centred[1:] >= 0)]
    rate = 1 / np.mean(np.diff(rising))
    check(name, "vibrato rate (LFO RATE pot 0.6)", f"{rate:.2f} Hz", 4 < rate < 9)
    from verify_blocks import vibrato_profile   # the same measure as tb13
    tu, _, pp, _ = vibrato_profile(t, cents, 1 / rate)
    after = tu > held
    start = tu[np.argmax((pp > 0.1 * full) & after)] - held
    complete = tu[np.argmax((pp > 0.9 * full) & after)] - held
    check(name, "vibrato delay: 10 % / 90 % of full depth after the chord (running p-p over one LFO period, as tb13)",
          f"{start*1e3:.0f} ms / {complete*1e3:.0f} ms", 0.25 < start < 0.4 and complete < 0.7)
    tos, at = note_cents(t, r["V(T0)"], held + 0.8, 2.4, pico_plan()[0]["f_real"])
    tos_swing = tos.max() - tos.min()
    error = tos - np.interp(at - 1e-3, t, cents)          # TOS_VCO: 1 ms ADC lag
    error -= error.mean()
    check(name, "TOS note C8 follows the pitch CV (vibrato in the audio path; pitch over 8 periods)",
          f"{tos_swing:.1f} cent p-p (pitch CV {full:.1f}); tracking error {np.sqrt(np.mean(error ** 2)):.2f} cent rms",
          abs(tos_swing - full) < 0.1 * full and np.sqrt(np.mean(error ** 2)) < 1)


def main():
    names = sys.argv[1:] or [p.stem for p in sorted(SYS.glob("*.json"))]
    fns = {"sys02_poly": sys02, "sys03_drawbar_law": sys03, "demo_d_percussion": demo_d, "demo_e_vibrato": demo_e}
    load = lambda nm: (open_run(SYS / nm), json.loads((SYS / f"{nm}.json").read_text()))
    chunks = sorted(nm for nm in names if nm.startswith("sys01_each_key_") and run_files(SYS / nm))
    if chunks:
        sys01([load(nm) for nm in chunks])
    for nm in names:
        if nm in fns and run_files(SYS / nm):
            fns[nm](*load(nm))
    RES.mkdir(exist_ok=True)
    old = {}
    p = RES / "system_results.json"
    if p.exists():
        old = {tuple(x[:2]): x for x in json.loads(p.read_text())}
    done = {x[0] for x in rows}
    old = {k: v for k, v in old.items() if k[0] not in done}   # replace re-analysed scenarios
    for x in rows:
        old[tuple(x[:2])] = list(x)
    allrows = sorted(old.values(), key=lambda x: x[0])
    p.write_text(json.dumps(allrows, indent=1))
    out = ["# Full-system verification (LTspice)", "", "Generated by `sim/tools/analyze_system.py`.", "",
           "| Scenario | Check | Result | Status |", "| --- | --- | --- | --- |"]
    out += [f"| {a} | {b} | {c} | {'PASS' if d else 'FAIL'} |" for a, b, c, d in allrows]
    (RES / "system_results.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    sys.exit(0 if all(x[3] for x in allrows) else 1)


if __name__ == "__main__":
    main()
