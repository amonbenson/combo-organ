"""Print the Markdown tables of the design document from organ_spec (and tb05 results)."""
import sys

import numpy as np

from organ_spec import (CARDS, KEYS, FOOTAGES, FOOT_LABEL, SINE, TOP_CARD, TOS_OCT, key_on_pin, midi_name,
                        midi_freq, pico_plan, tone_midi, eng)
from gen_organ import crosspoints

FL = {"16": "16′", "8": "8′", "4": "4′", "223": "2⅔′", "2": "2′", "135": "1⅗′"}


def xp_table():
    xps = crosspoints()
    out = ["| Octave card | Footage | Tones | Keys | Crosspoints | Key window pins |", "| --- | --- | --- | --- | --- | --- |"]
    for n in CARDS:
        for f, o in FOOTAGES:
            m = [x for x in xps if x["card"] == n and x["foot"] == f]
            if not m:
                continue
            tn = sorted(x["tone"] for x in m); ks = sorted(x["key"] for x in m); ps = sorted(x["pin"] for x in m)
            rng = lambda a, b: midi_name(a) if a == b else f"{midi_name(a)}–{midi_name(b)}"
            pr = str(ps[0]) if ps[0] == ps[-1] else f"{ps[0]}–{ps[-1]}"
            out.append(f"| {n} | {FL[f]} | {rng(tn[0], tn[-1])} | {rng(ks[0], ks[-1])} | {len(m)} | {pr} |")
    return "\n".join(out).replace("#", "♯")


def pin_name(p):
    return f"a{p + 1}" if p < 32 else f"b{p - 31}"


def staircase():
    hdr = "| Key | " + " | ".join(f"Slot octave {n}" for n in CARDS) + " |"
    out = [hdr, "| --- |" + " --- |" * len(CARDS)]
    for k in KEYS:
        cells = []
        for n in CARDS:
            p = k - 12 * n + 16
            cells.append(f"{pin_name(p)} (p {p})" if 0 <= p <= 51 else "–")
        out.append(f"| {midi_name(k).replace('#', '♯')} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def filters():
    from ltraw import RawRead
    from pathlib import Path
    r = RawRead(str(Path(__file__).resolve().parents[1] / "ltspice" / "tb" / "tb05_sine_filter_ac.raw"))
    f = np.real(r["frequency"])
    out = ["| Octave card | fc (Hz) | Stage 1: R / C1 / C2 | Stage 2: R / C1 / C2 | 3rd harmonic | Ripple across the octave |",
           "| --- | --- | --- | --- | --- | --- |"]
    for n in CARDS:
        top = tone_midi(n, 11 if n < TOP_CARD else 4)
        fc = 1.05 * midi_freq(top)
        m = 20 * np.log10(abs(r[f"V(sin{n})"]))
        g = lambda x: np.interp(x, f, m)
        tones = [midi_freq(tone_midi(n, i)) for i in range(12 if n < TOP_CARD else 5)]
        pb = [g(x) for x in tones]
        h3 = max(g(3 * x) - g(x) - 9.54 for x in tones)
        r1, c11, c21, r2, c12, c22 = SINE[n]
        e = lambda v, u: eng(v).replace("u", "µ") + " " + u
        out.append(f"| {n} | {fc:.0f} | {eng(r1)}Ω / {eng(c11)}F / {eng(c21)}F | {eng(r2)}Ω / {eng(c12)}F / {eng(c22)}F | "
                   f"{h3:.1f} dB | {max(pb) - min(pb):.1f} dB |")
    return "\n".join(out).replace("kΩ", " kΩ").replace("nF", " nF").replace("pF", " pF")


def pico():
    out = ["| Note | Target (Hz) | N (half-period, clocks at 150 MHz) | Output (Hz) | Error (cent) |", "| --- | --- | --- | --- | --- |"]
    for r in pico_plan():
        out.append(f"| {r['note'].replace('#', '♯')} | {r['f_target']:.3f} | {r['N']} | {r['f_real']:.3f} | {r['cents']:+.3f} |")
    return "\n".join(out)


if __name__ == "__main__":
    print({"xp": xp_table, "stair": staircase, "filters": filters, "pico": pico}[sys.argv[1]]())
