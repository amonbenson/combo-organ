"""Figures for sim/README.md (written to sim/results/figures)."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from ltraw import RawRead, open_run, run_files  # noqa: E402
from organ_spec import CARDS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TB = ROOT / "sim" / "ltspice" / "tb"
SYS = ROOT / "sim" / "ltspice" / "system"
FIG = ROOT / "sim" / "results" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.dpi": 110, "axes.grid": True, "grid.alpha": 0.3, "font.size": 9})


def fig_sine_filters():
    r = RawRead(str(TB / "tb05_sine_filter_ac.raw"))
    f = np.real(r["frequency"])
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for n in CARDS:
        ax.semilogx(f, 20 * np.log10(abs(r[f"V(sin{n})"])), label=f"card {n}")
    ax.set_ylim(-80, 5)
    ax.set_xlim(20, 1e5)
    ax.set_xlabel("frequency (Hz)")
    ax.set_ylabel("gain (dB)")
    ax.set_title("Sine filters, Section 8 values (tb05)")
    ax.legend(ncol=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "sine_filters.png")


def fig_envelope():
    r = RawRead(str(TB / "tb03_key_buffer.raw"))
    t = r["time"]
    fig, ax = plt.subplots(2, 1, figsize=(7, 4.6), sharex=True)
    for s, name in zip(r.steps(), ["document: 100 R / 100 uF after TL074", "revised: 3.3 k / 1 uF at TL074 input"]):
        ax[0].plot(t[s] * 1e3, r["V(key)"][s], label=name)
        ax[1].plot(t[s] * 1e3, r["V(out)"][s], label=name, lw=0.6)
    ax[0].axhspan(3.05, 7.1, color="0.85", label="tone current ramps")
    ax[0].set_ylabel("key line (V)")
    ax[0].legend(fontsize=7, loc="upper right")
    ax[1].set_ylabel("mixer output (V)")
    ax[1].set_xlabel("time (ms)  - key pressed at 20 ms, released at 120 ms (2 ms bounce)")
    ax[1].set_xlim(0, 200)
    ax[0].set_title("Key buffer and envelope with a current-limited TL074 model (tb03)")
    fig.tight_layout()
    fig.savefig(FIG / "envelope.png")


def fig_key_c4():
    if not run_files(SYS / "sys01_each_key_0"):
        return
    r = open_run(SYS / "sys01_each_key_0")     # first key of chunk 0 = C3, pressed at 10 ms
    t = r["time"]
    m = (t > 0.005) & (t < 0.050)
    fig, ax = plt.subplots(3, 1, figsize=(7, 6.4), sharex=True)
    ax[0].plot(t[m] * 1e3, r["V(K48)"][m], label="key line C3")
    ax[0].set_ylabel("V")
    ax[0].legend(fontsize=7)
    for n in (2, 3, 4, 5):
        ax[1].plot(t[m] * 1e3, r[f"V(SQ{n})"][m], lw=0.6, label=f"card {n} square")
        ax[2].plot(t[m] * 1e3, r[f"V(SN{n})"][m], lw=0.8, label=f"card {n} sine")
    ax[1].set_ylabel("V")
    ax[2].set_ylabel("V")
    ax[1].legend(fontsize=7, ncol=4)
    ax[2].legend(fontsize=7, ncol=4)
    ax[2].set_xlabel("time (ms) - key C3 pressed at 10 ms, all drawbars full")
    ax[0].set_title("Full system: key C3 (sys01)")
    fig.tight_layout()
    fig.savefig(FIG / "key_c3_cards.png")
    fig, ax = plt.subplots(figsize=(7, 3))
    m = (t > 0.022) & (t < 0.040)
    ax.plot(t[m] * 1e3, r["V(OUTSQ)"][m], lw=0.6, label="master square output")
    ax.plot(t[m] * 1e3, r["V(OUTSIN)"][m], lw=1.0, label="master sine output")
    ax.set_xlabel("time (ms)")
    ax.set_ylabel("V")
    ax.legend(fontsize=7)
    ax.set_title("Master outputs, key C3, all six drawbars full")
    fig.tight_layout()
    fig.savefig(FIG / "key_c3_master.png")


if __name__ == "__main__":
    fig_sine_filters()
    fig_envelope()
    fig_key_c4()
    print("figures in", FIG)
