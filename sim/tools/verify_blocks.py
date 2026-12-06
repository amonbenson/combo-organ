"""Run every block-level testbench (sim/ltspice/tb/*.cir) and check it.

    python sim/tools/verify_blocks.py            # run LTspice + check
    python sim/tools/verify_blocks.py --no-run   # only re-check existing .raw files

Writes sim/results/block_results.md and exits non-zero on any FAIL.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from ltraw import RawRead, tone_amplitude  # noqa: E402
from organ_spec import CARDS, TOP_CARD, TOS_OCT, pico_plan  # noqa: E402

FA, FB = 261.626, 2637.02      # tb02: tone A = C4, tone B = E7 (highest tone of the organ)

ROOT = Path(__file__).resolve().parents[2]
TB = ROOT / "sim" / "ltspice" / "tb"
RES = ROOT / "sim" / "results"
LTSPICE = r"C:\Program Files\ADI\LTspice\LTspice.exe"

rows: list[tuple[str, str, str, bool]] = []


def check(tb, what, value, ok):
    rows.append((tb, what, value, bool(ok)))


def run(name):
    subprocess.run([LTSPICE, "-b", f"{name}.cir"], cwd=TB, check=True)
    log = (TB / f"{name}.log").read_bytes().replace(b"\x00", b"").decode("latin-1")
    if "rror" in log and "Total elapsed" not in log:
        raise RuntimeError(f"{name}: {log}")


def raw(name):
    return RawRead(str(TB / f"{name}.raw"))


def tb01():
    r = raw("tb01_crosspoint_dc")
    x = r[r.names[0]]
    st = r.steps()            # order: (VK,VSQ) = (-2,0) (10.5,0) (-2,12) (10.5,12)
    at = lambda s, sig, v: r[sig][s][np.argmin(abs(x[s] - v))]
    on = st[3]
    i10, i6, i2 = (at(on, "I(Vim)", v) for v in (10, 6, 2))
    check("TB01", "tone current, key pressed, square high, V_D = 10 V", f"{i10*1e6:.1f} uA (doc: 113 sim / 133 est.)", 110e-6 < i10 < 140e-6)
    check("TB01", "tone current at V_D = 6 V", f"{i6*1e6:.1f} uA = {20*np.log10(i6/i10):.1f} dB", 30e-6 < i6 < 60e-6)
    check("TB01", "tone current at V_D = 2 V (drawbar off)", f"{i2*1e9:.2f} nA", abs(i2) < 1e-9)
    worst = max(abs(at(s, "I(Vim)", v)) for s in st[:3] for v in (2, 6, 10))
    check("TB01", "mixer current, key released or square low", f"{worst*1e9:.2f} nA ({20*np.log10(worst/i10):.0f} dB)", worst < 10e-9)
    ik = at(st[2], "I(Vkey)", 10)
    check("TB01", "current a released key line sinks per crosspoint (V_D = 10 V)", f"{ik*1e3:.3f} mA (doc: 0.52)", 0.45e-3 < ik < 0.6e-3)


def tb02():
    r = raw("tb02_chopper_tran")
    t, y = r["time"], r["V(out)"]
    ref = tone_amplitude(t, y, FA, 40e-3, 60e-3)
    check("TB02", "keyed tone A (C4) fundamental at mixer output", f"{ref*1e3:.1f} mV (one crosspoint, 0.2 V p-p square)", 0.11 < ref < 0.14)
    lb = tone_amplitude(t, y, FB, 5e-3, 20e-3)
    check("TB02", "idle leakage of E7 WITHOUT tone-node capacitor (doc circuit)", f"{20*np.log10(lb/ref):.1f} dB re one crosspoint (informative)", True)
    r = raw("tb02b_toneode_cap")
    t, y = r["time"], r["V(out)"]
    s = r.steps()             # CL list 0 47p 100p 220p 470p x VD 4 10
    k220_4, k220_10, k0_10 = s[3], s[8], s[5]
    ref10 = tone_amplitude(t[k0_10], y[k0_10], FA, 40e-3, 60e-3)
    leak = tone_amplitude(t[k220_10], y[k220_10], FB, 5e-3, 20e-3)
    leak_a = tone_amplitude(t[k220_10], y[k220_10], FA, 5e-3, 20e-3)
    check("TB02", "idle leakage of E7 with C_L = 220 pF", f"{20*np.log10(leak/ref10):.1f} dB", 20 * np.log10(leak / ref10) < -80)
    check("TB02", "idle leakage of C4 with C_L = 220 pF", f"{20*np.log10(leak_a/ref10):.1f} dB", 20 * np.log10(leak_a / ref10) < -100)
    a = tone_amplitude(t[k220_4], y[k220_4], FA, 40e-3, 60e-3)
    b = tone_amplitude(t[k220_4], y[k220_4], FB, 40e-3, 60e-3)
    check("TB02", "E7 vs C4 level at V_D = 4 V with C_L = 220 pF (chopper loss)", f"{20*np.log10(b/a):+.2f} dB", 20 * np.log10(b / a) > -1.0)


def tb03():
    r = raw("tb03_key_buffer")
    t = r["time"]
    for s, name in zip(r.steps(), ["doc (100R/100u after buffer)", "revised (3.3k/1u at input)"]):
        tt, k = t[s], r["V(key)"][s]
        cr = lambda th, t0, up=True: (tt[(tt > t0) & ((k > th) if up else (k < th))][0] - t0) * 1e3
        a0, a1, r0, r1 = cr(3.05, .02), cr(7.1, .02), cr(7.1, .12, False), cr(3.05, .12, False)
        txt = f"tone starts {a0:.1f} ms, full {a1:.1f} ms after press; fades {r0:.1f}..{r1:.1f} ms after release"
        if name.startswith("doc"):
            check("TB03", f"envelope {name}", txt + " (TL074 in 26 mA current limit; informative)", True)
        else:
            check("TB03", f"envelope {name}", txt, a0 < 4 and a1 < 8 and 10 < r1 < 25)
            i = r["I(RSEL1)"][s]
            check("TB03", "revised key buffer output current", f"{i.max()*1e3:.2f} / {i.min()*1e3:.2f} mA", abs(i).max() < 10e-3)
            check("TB03", "revised key line levels", f"released {k[tt < .019][-1]:.2f} V, pressed {k[(tt > .1) & (tt < .119)].mean():.2f} V",
                  abs(k[tt < .019][-1] + 2) < 0.1 and k[(tt > .1) & (tt < .119)].mean() > 8.5)


def tb04():
    r = raw("tb04_drawbar_vref")
    db, vr, ik = r["V(db)"], r["V(vref)"], r["I(vk)"]
    check("TB04", "drawbar bus range (25 released keys, full load)", f"{db[0]:.2f} .. {db[10]:.2f} V (pot wiper {r['V(xdb:w)'][10]:.2f} V)", db[0] < 2.1 and db[10] > 9.5)
    check("TB04", "drawbar bus sources (25 released crosspoints)", f"{ik[10]*1e3:.1f} mA", ik[10] < 15e-3)
    check("TB04", "V_REF under load", f"{vr.min():.4f} .. {vr.max():.4f} V", 2.40 < vr.min() and vr.max() < 2.50)


def tb05():
    r = raw("tb05_sine_filter_ac")
    f = np.real(r["frequency"])
    for n in CARDS:
        m = 20 * np.log10(abs(r[f"V(sin{n})"]))
        tones = [440 * 2 ** ((12 * (n + 1) + i - 69) / 12) for i in range(12 if n < TOP_CARD else 5)]
        g = lambda x: np.interp(x, f, m)
        pb = [g(x) for x in tones]
        h3 = max(g(3 * x) - g(x) - 9.54 for x in tones)
        check("TB05", f"sine filter card {n}", f"passband ripple {max(pb)-min(pb):.2f} dB, worst 3rd harmonic {h3:.1f} dBc",
              max(pb) - min(pb) < 1.6 and h3 < (-30 if n < TOP_CARD else -45))
    r = raw("tb05b_sine_filter_mc")
    f = np.real(r["frequency"])
    idx = np.where(np.diff(f) < 0)[0] + 1
    parts = np.split(np.arange(len(f)), idx)
    for n in (min(CARDS), TOP_CARD):
        tones = [440 * 2 ** ((12 * (n + 1) + i - 69) / 12) for i in range(12 if n < TOP_CARD else 5)]
        h3s, rip = [], []
        for p in parts:
            m = 20 * np.log10(abs(r[f"V(sin{n})"][p]))
            g = lambda x: np.interp(x, f[p], m)
            pb = [g(x) for x in tones]
            rip.append(max(pb) - min(pb))
            h3s.append(max(g(3 * x) - g(x) - 9.54 for x in tones))
        check("TB05", f"Monte-Carlo card {n} (1 % R, 2 % C, {len(parts)} runs)", f"ripple <= {max(rip):.2f} dB, 3rd harmonic <= {max(h3s):.1f} dBc",
              max(rip) < 2 and max(h3s) < (-29 if n < TOP_CARD else -44))


def tb06():
    r = raw("tb06_divider_chain")
    t = r["time"]
    worst = 0
    f_tos = pico_plan()[0]["f_real"]
    for n in range(TOS_OCT, min(CARDS) - 1, -1):
        m = t > 40e-3
        tt, vv = t[m], r[f"V(o{n})"][m]
        up = tt[1:][(vv[1:] > 6) & (vv[:-1] <= 6)]
        f = 1 / np.mean(np.diff(up))
        worst = max(worst, abs(1200 * np.log2(f / (f_tos / 2 ** (TOS_OCT - n)))))
    check("TB06", f"divider chain C{TOS_OCT} -> C{min(CARDS)} frequency error (vs. Pico C8)", f"{worst:.4f} cent", worst < 0.01)
    lo = np.percentile(r[f"V(o{min(CARDS)})"][t > 40e-3], 1)
    check("TB06", "divider output low level while sinking 5 crosspoints", f"{lo:.2f} V (must stay < 1 V)", lo < 1.0)


def tb07():
    r = raw("tb07_master_summer")
    f = np.real(r["frequency"])
    m = 20 * np.log10(abs(r["V(out)"]))
    g1k = np.interp(1e3, f, m)
    fc = f[np.argmin(abs(m - (g1k - 3)))]
    check("TB07", "master summer gain per input (1 kHz / 20 kHz)", f"{g1k:+.2f} / {np.interp(2e4, f, m):+.2f} dB", abs(g1k) < 0.1)
    check("TB07", "output high-pass corner", f"{fc:.1f} Hz", 14 < fc < 18)


def tb08():
    r = raw("tb08_anykey_percussion")
    t = r["time"]
    pin, ka = r["V(pin)"], r["V(ka)"]
    cross = lambda sig, th, t0, up=True: t[(t > t0) & ((sig > th) if up else (sig < th))][0]
    lo, hi = np.percentile(pin, 1), np.percentile(pin, 99)
    check("TB08", "detector output at the Pico input (low / high)", f"{lo:.2f} / {hi:.2f} V (RP2350: VIH 2.0 V, max 3.6 V)",
          lo < 0.5 and 2.5 < hi < 3.4)
    d_on = cross(pin, 1.65, 0) - 0.020
    d_off = cross(pin, 1.65, 0.6, False) - 0.600
    check("TB08", "detector delay: key press / release of the last key", f"{d_on*1e3:.2f} ms / {d_off*1e3:.1f} ms",
          d_on < 4e-3 and d_off < 20e-3)
    leg = pin[(t > 0.25) & (t < 0.6)].min() > 1.65
    re = cross(pin, 1.65, 0.79) - 0.8
    check("TB08", "single trigger: legato key keeps the detector high, new key after release retriggers",
          f"legato held: {leg}, retrigger after {re*1e3:.2f} ms", leg and re < 4e-3)
    vp, db = r["V(vperc)"], r["V(db)"]
    check("TB08", "percussion DAC full scale / bus before trigger (wiper 1.946 V)",
          f"{vp.max():.2f} V / {db[(t > 0.01) & (t < 0.02)].mean():.3f} V", 7.5 < vp.max() < 8.3 and abs(db[(t > 0.01) & (t < 0.02)].mean() - 1.946) < 0.02)
    i0 = t > 0.022
    rise = t[i0][np.argmax(vp[i0] > 0.9 * vp.max())] - 0.022
    tu = np.arange(0.09, 0.11, 1 / 2e6)
    yu = np.interp(tu, t, db)
    yu = yu - np.polyval(np.polyfit(tu, yu, 2), tu)
    Y = np.abs(np.fft.rfft(yu * np.hanning(len(yu)))) * 4 / len(yu)
    f = np.fft.rfftfreq(len(yu), 1 / 2e6)
    rip = Y[(f > 30e3) & (f < 40e3)].max()
    check("TB08", "percussion attack (to 90 %) / PWM ripple (36.6 kHz) on the bus at 100 ms", f"{rise*1e3:.2f} ms / {rip*1e3:.2f} mV",
          rise < 3e-3 and rip < 2e-3)
    out = r["V(out)"]
    def lvl(a):
        ww = (t > a) & (t < a + 0.02)
        y = out[ww] - out[ww].mean()
        tt = t[ww]
        win = np.hanning(len(y))
        return 20 * np.log10(2 * abs(np.sum(y * win * np.exp(-2j * np.pi * 392 * tt))) / np.sum(win) / (4 / np.pi * 0.5 * 1.5e3 * 134e-6))
    lv = [lvl(a) for a in (0.025, 0.1, 0.2, 0.3)]
    check("TB08", "2 2/3' tone with percussion (drawbar pushed in) at 25 / 100 / 200 / 300 ms",
          " / ".join(f"{v:.1f}" for v in lv) + " dB re one full crosspoint", lv[0] > -3 and lv[1] < lv[0] and lv[3] < -30)


def tb09():
    """JFET overdrive (revision 3b), measured at 2.8-2.9 s (coupling capacitors settled)."""
    r = raw("tb09_overdrive")
    t, y = r["time"], r["V(out)"]
    st = r.steps()       # DR list 0 .25 .5 .75 1  x  A list 0.1 0.3 1.0 (DR fastest)
    def H(k, a):
        tu = np.arange(2.8, 2.9, 1 / 400e3)
        yu = np.interp(tu, t[st[k]], y[st[k]])
        h = [2 * abs(np.mean(yu * np.exp(-2j * np.pi * 1e3 * n * tu))) for n in (1, 2, 3, 5)]
        thd = np.sqrt(sum(x * x for x in h[1:])) / h[0]
        return 20 * np.log10(h[0] / a), 20 * np.log10(h[1] / h[0]), 20 * np.log10(h[2] / h[0]), 100 * thd
    g0, *_ = H(10, 1.0)
    check("TB09", "overdrive DRIVE 0 (dry path), 1 V peak: gain", f"{g0:+.2f} dB (clean; cabinet low-pass only)", abs(g0) < 0.5)
    g, h2, h3, thd = H(4, 0.1)
    check("TB09", "DRIVE 1, single note (0.1 V): gain / H2 / H3 / THD", f"{g:+.1f} dB / {h2:.1f} / {h3:.1f} dBc / {thd:.1f} %",
          abs(g) < 1 and -38 < h2 < -27 and h3 < -55)
    g, h2, h3, thd = H(9, 0.3)
    check("TB09", "DRIVE 1, medium (0.3 V): gain / H2 / H3 / THD", f"{g:+.1f} dB / {h2:.1f} / {h3:.1f} dBc / {thd:.1f} %",
          h2 > h3 and 4 < thd < 12)
    g, h2, h3, thd = H(14, 1.0)
    check("TB09", "DRIVE 1, full chord (1 V): gain (compression) / H2 / H3 / THD", f"{g:+.1f} dB / {h2:.1f} / {h3:.1f} dBc / {thd:.1f} %",
          g < -3 and 12 < thd < 35)


def tb10():
    """Revision 4: waveform buffer, MIX pot, output board (AC), distortion, mute."""
    r = raw("tb10_output_ac")
    f = np.real(r["frequency"])
    st = r.steps()          # FM 0/1 (fastest) x J112 corner Vgs(off) -1 / -5 V
    def g(s, n, fq=1e3):
        return float(np.interp(fq, f[s], 20 * np.log10(abs(r[n][s]))))
    wb = g(st[0], "V(mix)")
    check("TB10", "waveform buffer gain at the MIX pot end (x4, 470 ohm into the 10k pot)",
          f"{wb:+.2f} dB (x{10 ** (wb / 20):.2f})", 11.4 < wb < 12.1)
    lin = [g(st[0], "V(line)") - wb, g(st[0], "V(line)", 20) - wb, g(st[0], "V(line)", 2e4) - wb]
    check("TB10", "output board: board input -> LINE at 1 kHz / 20 Hz / 20 kHz (10k load)",
          " / ".join(f"{x:+.2f}" for x in lin) + " dB", abs(lin[0] - 20 * np.log10(27 / 102)) < 0.3 and max(lin) - min(lin) < 0.2)
    hp = g(st[0], "V(hpl)") - wb
    check("TB10", "board input -> headphone (VOLUME full, x1.51, 33 ohm into 32 ohm)", f"{hp:+.2f} dB", abs(hp - 20 * np.log10(27 / 102 * 1.51 * 32 / 65)) < 0.5)
    mu = [g(st[1], "V(line)") - g(st[0], "V(line)"), g(st[3], "V(line)") - g(st[2], "V(line)")]
    check("TB10", "mute attenuation (J112 at Rds(on) max 50 ohm, both Vgs(off) corners)",
          " / ".join(f"{x:.1f}" for x in mu) + " dB", max(mu) < -45)

    r = raw("tb10b_output_thd")
    t = r["time"]
    st = r.steps()          # RH 32/300 (fastest) x A 2.5/10.5
    def meas(s, n):
        tu = np.arange(0.04, 0.06, 1e-6)
        y = np.interp(tu, t[s], r[n][s])
        h = [2 * abs(np.mean(y * np.exp(-2j * np.pi * 1e3 * m * tu))) for m in range(1, 10)]
        return h[0] / np.sqrt(2), 100 * np.sqrt(sum(x * x for x in h[1:])) / h[0]
    for k, (rh, a) in enumerate([(32, 2.5), (300, 2.5), (32, 10.5), (300, 10.5)]):
        lr, lt = meas(st[k], "V(line)")
        hr, ht = meas(st[k], "V(hpl)")
        ip = 1e3 * abs(r["I(rhl)"][st[k]][t[st[k]] > 0.04]).max()
        check("TB10", f"1 kHz, {2 * a:g} V p-p in, phones {rh} ohm: LINE rms / THD, phones rms / THD / peak current",
              f"{lr:.3f} V / {lt:.4f} %, {hr:.3f} V / {ht:.4f} % / {ip:.1f} mA", lt < 0.01 and ht < 0.01 and ip < 70)

    r = raw("tb10c_output_mute")
    t = r["time"]
    st = r.steps()          # ME 0/1 (fastest) x J112 corner
    res = []
    for s in st:
        tt, L, G, VP = t[s], r["V(line)"][s], r["V(xob:g)"][s], r["V(vp)"][s]
        def pk(a, b):
            return float(abs(L[(tt > a) & (tt < b)]).max())
        un = tt[np.where((tt > 0.1) & (G < -5.5))[0][0]] - 0.1
        mv = VP[np.where((tt > 3.0) & (G > -0.9))[0][0]]
        res.append((pk(0.1, 1.45), pk(2.9, 3.4), un, mv, pk(2.0, 2.5)))
    check("TB10", "power-on pop at LINE (V_REF ramp through the master high-pass): without / with mute (corners)",
          f"{1e3 * res[0][0]:.0f} mV / {1e3 * res[1][0]:.1f}, {1e3 * res[3][0]:.1f} mV", max(res[1][0], res[3][0]) < 2e-3)
    check("TB10", "power-off pop at LINE (rails decay, tau 20 ms): without / with mute (corners)",
          f"{1e3 * res[0][1]:.0f} mV / {1e3 * res[1][1]:.1f}, {1e3 * res[3][1]:.1f} mV", max(res[1][1], res[3][1]) < 0.1 * res[0][1])
    check("TB10", "mute release after power-on / mute engages at +12 V rail of (power-fail)",
          f"{res[1][2]:.2f} s / {res[1][3]:.1f} V", 0.7 < res[1][2] < 1.5 and res[1][3] > 8)
    check("TB10", "test tone passes after release (with / without mute)", f"{res[1][4]:.3f} / {res[0][4]:.3f} V peak",
          abs(res[1][4] - res[0][4]) < 0.01)


def tb12():
    """Revision 4: +12 V post-filter (LC) and LM317 after the isolated DC/DC."""
    r = raw("tb12_psu_filter")
    f = np.real(r["frequency"])
    st = r.steps()
    a = 20 * np.log10(abs(r["V(out)"][st[0]]))
    an = 20 * np.log10(abs(r["V(n1)"][st[0]]))
    vals = [float(np.interp(x, f[st[0]], a)) for x in (100, 1e3, 100e3, 300e3, 1e6)]
    check("TB12", "DC/DC output -> +12 V at 100 Hz / 1 kHz / 100 kHz / 300 kHz / 1 MHz",
          " / ".join(f"{v:.0f}" for v in vals) + f" dB (worst {a.max():.0f} dB at {f[st[0]][np.argmax(a)] / 1e3:.1f} kHz)", a.max() < -50)
    check("TB12", "LC filter resonance peak (damped by the 47u ESR)", f"{an.max():+.1f} dB at {f[st[0]][np.argmax(an)] / 1e3:.1f} kHz", an.max() < 6)
    z = abs(r["V(out)"][st[1]])
    check("TB12", "+12 V output impedance, maximum (10 Hz .. 2 MHz)", f"{z.max():.2f} ohm at {f[st[1]][np.argmax(z)] / 1e3:.0f} kHz", z.max() < 0.5)
    r = raw("tb12b_psu_step")
    t, v = r["time"], r["V(out)"]
    def w(a_, b_):
        return v[(t > a_) & (t < b_)]
    rip = 1e3 * np.ptp(w(0.19, 0.2))
    check("TB12", "+12 V level / residual of 100 mV p-p 300 kHz DC/DC ripple", f"{w(0.19, 0.2).mean():.2f} V / {rip:.2f} mV p-p", rip < 1.5)
    dv = 1e3 * (w(0.19, 0.2).mean() - w(0.2, 0.205).min())
    check("TB12", "load step 100 -> 300 mA: dip", f"{dv:.0f} mV", dv < 60)
    tr = 1e3 * t[np.where((t > 1e-3) & (v > 11.9))[0][0]]
    check("TB12", "start-up (DC/DC soft-start 20 ms): +12 V reached / overshoot", f"{tr:.0f} ms / {w(0, 0.2).max():.2f} V max", w(0, 0.2).max() < 12.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-run", action="store_true")
    a = ap.parse_args()
    names = ["tb01_crosspoint_dc", "tb02_chopper_tran", "tb02b_toneode_cap", "tb03_key_buffer",
             "tb04_drawbar_vref", "tb05_sine_filter_ac", "tb05b_sine_filter_mc", "tb06_divider_chain",
             "tb07_master_summer", "tb08_anykey_percussion", "tb09_overdrive",
             "tb10_output_ac", "tb10b_output_thd", "tb10c_output_mute", "tb12_psu_filter", "tb12b_psu_step"]
    if not a.no_run:
        for n in names:
            print("running", n)
            run(n)
    for fn in (tb01, tb02, tb03, tb04, tb05, tb06, tb07, tb08, tb09, tb10, tb12):
        fn()
    RES.mkdir(exist_ok=True)
    out = ["# Block-level verification (LTspice)", "",
           "Generated by `sim/tools/verify_blocks.py`.", "",
           "| Testbench | Check | Result | Status |", "| --- | --- | --- | --- |"]
    for tb, what, val, ok in rows:
        out.append(f"| {tb} | {what} | {val} | {'PASS' if ok else 'FAIL'} |")
    (RES / "block_results.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    for tb, what, val, ok in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {tb}  {what}: {val}")
    sys.exit(0 if all(r[3] for r in rows) else 1)


if __name__ == "__main__":
    main()
