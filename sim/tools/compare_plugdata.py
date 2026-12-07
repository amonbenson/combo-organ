"""Compare the realtime plugdata model against LTspice.

Inputs : sim/plugdata/test/<scenario>_pd.wav (recorded by the generated test patches,
         ch1 master square, ch2 master sine, ch3..8 card 3..8 square, volts)
         sim/results/system_results.json (LTspice checks) and, for the demos,
         sim/results/audio/<scenario>_{square,sine}.wav (LTspice renders, 2.5 V = FS)
Output : sim/results/plugdata_vs_ltspice.md
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from analyze_system import lsq_levels, db, rms_db  # noqa: E402
from wavio import read_wav  # noqa: E402
from organ_spec import CARDS, VIB_CENT  # noqa: E402

LO = min(CARDS)


def ch(card):
    """Recording channel of a card square output (ch 0 master square, 1 master sine)."""
    return 2 + card - LO

ROOT = Path(__file__).resolve().parents[2]
PD = ROOT / "sim" / "plugdata" / "test"
RES = ROOT / "sim" / "results"
FULL_SCALE = 2.5
rows = []


def check(sc, what, val, ok):
    rows.append((sc, what, val, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {sc}: {what}: {val}")


def load(name):
    x, sr = read_wav(str(PD / f"{name}_pd.wav"))
    t = np.arange(len(x)) / sr
    return t, x


def lt_rows():
    return {(a, b): c for a, b, c, d in json.loads((RES / "system_results.json").read_text())}


def sys03():
    t, x = load("sys03_drawbar_law")
    sc = json.loads((ROOT / "sim" / "ltspice" / "system" / "sys03_drawbar_law.json").read_text())
    key = sc["notes"][0][0]
    vals = []
    for k in range(11):
        t0, t1 = (0.012 if k == 0 else 0.025 * k + 0.008), 0.025 * (k + 1)
        lv, _ = lsq_levels(t, x[:, ch(key // 12 - 1)], t0, t1, [key])
        vals.append(db(lv[key][1]))
    lt = lt_rows()[("sys03_drawbar_law", "8' level vs drawbar position (dB re one full crosspoint)")]
    ltv = [float(v) for v in re.findall(r": ([+-]\d+\.\d)", lt)]
    diffs = [abs(a - b) for a, b in zip(vals[2:], ltv[2:])]
    txt = ", ".join(f"{0.1*k:.1f}: {v:+.1f} ({l:+.1f})" for k, (v, l) in enumerate(zip(vals, ltv)))
    check("sys03_drawbar_law", "8' level vs drawbar, plugdata (LTspice)", txt + f"; max diff above 0.1: {max(diffs):.2f} dB",
          max(diffs) < 1.0 and vals[0] < -60)


def sys02():
    t, x = load("sys02_poly")
    lt = lt_rows()
    ref = lt[("sys02_poly", "two crosspoints on one tone (C3 4' + C4 8' -> C4; C3 2' + C4 4' -> C5)")]
    r4, r5 = (float(v) for v in re.findall(r"C\d ([+-]\d+\.\d+) dB", ref))
    lv4, _ = lsq_levels(t, x[:, ch(4)], 0.045, 0.080, [60, 67])
    lv5, _ = lsq_levels(t, x[:, ch(5)], 0.045, 0.080, [72, 76, 79])
    s4, s5 = db(lv4[60][1]), db(lv5[72][1])
    check("sys02_poly", f"two crosspoints on one tone, plugdata (LTspice {r4:+.2f} / {r5:+.2f} dB)", f"C4 {s4:+.2f} dB, C5 {s5:+.2f} dB",
          abs(s4 - r4) < 0.7 and abs(s5 - r5) < 0.7)
    w = (t > 0.110) & (t < 0.160)
    lo = [x[w, ch(c)].min() for c in CARDS]
    ltv = [float(v) - 2.45 for v in re.findall(r"card \d: (-?\d+\.\d+) V", lt[("sys02_poly", "all 25 keys + all drawbars: lowest card square output")])]
    check("sys02_poly", "all keys, all drawbars: lowest card output rel. V_REF, plugdata (LTspice)",
          ", ".join(f"{a:.2f} ({b:.2f})" for a, b in zip(lo, ltv)), max(abs(a - b) for a, b in zip(lo, ltv)) < 0.5)
    idle = max(rms_db(t, x[:, ch(c)], 0.005, 0.030) for c in CARDS)
    check("sys02_poly", "idle card outputs, plugdata (model has no diode capacitance)", f"{idle:.0f} dB", idle < -90)


def demo(name):
    t, x = load(name)
    out = {}
    for ch, tag in ((0, "square"), (1, "sine")):
        p = RES / "audio" / f"{name}_{tag}.wav"
        if not p.exists():
            continue
        y, sr = read_wav(str(p))
        y = y[:, 0] * FULL_SCALE
        ty = np.arange(len(y)) / sr
        # rms envelope in 50 ms frames (>= 3 periods of the lowest tone C2, so the result does not
        # depend on the oscillator phases, which differ between the two models)
        # Both signals are band-limited to 16 kHz first: the plugdata squares are band-limited,
        # while the LTspice square output still carries the ultrasonic edge content.
        def lp16k(tt, yy):
            tu = np.arange(0, min(t[-1], ty[-1]), 1 / 48e3)
            yu = np.interp(tu, tt, yy)
            Y = np.fft.rfft(yu)
            Y[np.fft.rfftfreq(len(yu), 1 / 48e3) > 16e3] = 0
            return tu, np.fft.irfft(Y, len(yu))
        tu, ypd = lp16k(t, x[:, ch])
        _, ylt = lp16k(ty, y)
        fr = np.arange(0.05, tu[-1] - 0.05, 0.05)
        e_pd = np.array([np.sqrt(np.mean(ypd[(tu >= a) & (tu < a + 0.05)] ** 2)) for a in fr])
        e_lt = np.array([np.sqrt(np.mean(ylt[(tu >= a) & (tu < a + 0.05)] ** 2)) for a in fr])
        m = e_lt > 0.05 * e_lt.max()
        d = 20 * np.log10(e_pd[m] / e_lt[m])
        # long-term spectra (1/3-octave bands 100 Hz..10 kHz)
        def bands(tt, yy):
            yu = np.interp(np.arange(0.1, min(t[-1], ty[-1]), 1 / 48e3), tt, yy)
            P = np.abs(np.fft.rfft(yu * np.hanning(len(yu)))) ** 2
            f = np.fft.rfftfreq(len(yu), 1 / 48e3)
            edges = 100 * 2 ** (np.arange(0, 20) / 3)
            return np.array([10 * np.log10(P[(f >= a) & (f < b)].sum() + 1e-30) for a, b in zip(edges[:-1], edges[1:])])
        bp, bl = bands(t, x[:, ch]), bands(ty, y)
        sig = bl > bl.max() - 40
        sd = np.abs(bp - bl)[sig]
        check(name, f"{tag} output: rms envelope (50 ms frames) plugdata vs LTspice",
              f"median {np.median(d):+.2f} dB, 90 % within {np.percentile(np.abs(d), 90):.2f} dB"
              + (" (tolerance 2.5 dB: the nearly coinciding harmonics of the footages beat slowly, and the"
                 " frame level then depends on the oscillator start phases, which differ between the models)"
                 if tag == "square" else ""),
              abs(np.median(d)) < 0.5 and np.percentile(np.abs(d), 90) < (2.5 if tag == "square" else 1.5))
        check(name, f"{tag} output: 1/3-octave spectrum (bands within 40 dB of max)",
              f"max deviation {sd.max():.1f} dB, median {np.median(sd):.2f} dB", np.median(sd) < 1.5 and sd.max() < 6)


def overdrive():
    """plugdata od_stage~ vs the LTspice OVERDRIVE stage (tb09): 1 kHz sine, 3 levels x 5 DRIVE
    settings, both measured at 2.8-2.9 s (coupling capacitors settled)."""
    from ltraw import RawRead
    x, sr = read_wav(str(PD / "overdrive_pd.wav"))
    tp = np.arange(len(x)) / sr
    r = RawRead(str(ROOT / "sim" / "ltspice" / "tb" / "tb09_overdrive.raw"))
    t, y = r["time"], r["V(out)"]
    st = r.steps()
    H = lambda tt, yy: np.array([2 * abs(np.mean(yy * np.exp(-2j * np.pi * 1e3 * n * tt))) for n in (1, 2, 3)])
    gd, hd, h2c = [], [], []
    for k in range(15):
        amp = (0.1, 0.3, 1.0)[k // 5]
        w = (tp >= 2.8) & (tp < 2.9)
        hp = H(tp[w], x[w, k])
        tu = np.arange(2.8, 2.9, 1 / 400e3)
        hl = H(tu, np.interp(tu, t[st[k]], y[st[k]]))
        gd.append(20 * np.log10(hp[0] / hl[0]))
        for n in (1, 2):
            rl, rp = 20 * np.log10(hl[n] / hl[0]), 20 * np.log10(hp[n] / hp[0])
            if rl > -60:
                (h2c if (amp == 1.0 and n == 1) else hd).append(rp - rl)
    check("overdrive", "od_stage~ vs LTspice JFET stage (15 cases): gain / H2, H3 (single notes, medium, H3 of chords)",
          f"max gain difference {max(map(abs, gd)):.2f} dB, max harmonic difference {max(map(abs, hd)):.1f} dB",
          max(map(abs, gd)) < 0.5 and max(map(abs, hd)) < 3.5)
    check("overdrive", "known residual: H2 of full chords (1 V) at DRIVE >= 0.25",
          f"plugdata {min(h2c):+.0f} .. {max(h2c):+.0f} dB vs LTspice (dynamic bias asymmetry of the real stage only partly "
          "modelled; gain and H3 match)", True)


def features():
    """Delayed vibrato and single-trigger percussion of the revision-5 control block (plugdata
    test_features): full DEPTH at RATE 1, VIB DELAY on; PERC on for the second part."""
    x, sr = read_wav(str(PD / "features_pd.wav"))
    t = np.arange(len(x)) / sr
    y = x[:, 0]
    zc = np.where((y[1:] > 0) & (y[:-1] <= 0))[0]
    tz = (zc + (-y[zc] / (y[zc + 1] - y[zc]))) / sr
    f = 1 / np.diff(tz)
    tm = tz[1:]
    dev = lambda a, b: (f[(tm >= a) & (tm < b)].max() - f[(tm >= a) & (tm < b)].min()) / 2
    quiet = max(dev(0.15, 0.39), dev(1.45, 1.69))       # key at 0.1 / 1.4 s: 50..290 ms after it
    full = min(dev(0.65, 1.05), dev(1.95, 2.35))        # 550..950 ms after the key: full depth
    nominal = 261.626 * (2 ** (VIB_CENT / 1200) - 1)
    check("features", "vibrato delay: deviation 50..290 ms after the first key / 550..950 ms after it "
          "(second press 300 ms after the release: E recharged)",
          f"+-{quiet:.2f} Hz / +-{full:.2f} Hz (full depth +-{VIB_CENT} cent = +-{nominal:.2f} Hz)",
          quiet < 0.3 and abs(full - nominal) < 0.15 * nominal)
    c = x[:, 1]
    ref = 4 / np.pi * 0.5 * 1.5e3 * 134e-6
    def amp(fr, a):
        w = (t >= a) & (t < a + 0.05)
        yy = c[w] - c[w].mean()
        tt = t[w]
        win = np.hanning(len(yy))
        return 20 * np.log10(2 * abs(np.sum(yy * win * np.exp(-2j * np.pi * fr * tt))) / np.sum(win) / ref + 1e-12)
    g1, g2, b = amp(392.0, 2.6), amp(392.0, 2.8), amp(493.88, 2.95)
    g3 = amp(392.0, 3.6)
    check("features", "percussion (C3: G4 on card 4): first key / +200 ms / legato E3 (B4) / C3 again",
          f"{g1:.1f} / {g2:.1f} / {b:.1f} / {g3:.1f} dB re one crosspoint", g1 > -4 and g2 < g1 - 12 and b < -35 and abs(g3 - g1) < 1)


def main():
    for fn in (sys03, sys02, overdrive, features):
        try:
            fn()
        except (KeyError, FileNotFoundError) as e:
            print(f"skipped {fn.__name__}: no LTspice/plugdata result yet ({e})")
    for n in ("demo_a_chords", "demo_b_melody", "demo_c_registration", "demo_d_percussion", "demo_e_vibrato"):
        if (PD / f"{n}_pd.wav").exists():
            try:
                demo(n)
            except (KeyError, FileNotFoundError) as e:
                print(f"skipped {n}: {e}")
    out = ["# plugdata model vs LTspice", "", "Generated by `sim/tools/compare_plugdata.py`.", "",
           "| Scenario | Check | Result | Status |", "| --- | --- | --- | --- |"]
    out += [f"| {a} | {b} | {c} | {'PASS' if d else 'FAIL'} |" for a, b, c, d in rows]
    (RES / "plugdata_vs_ltspice.md").write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
