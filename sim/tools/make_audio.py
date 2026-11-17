"""Render WAV files from full-system simulations.

    python sim/tools/make_audio.py demo_a_chords demo_b_melody ...

For each scenario, writes sim/results/audio/<scenario>_square.wav and
<scenario>_sine.wav (48 kHz, 16 bit, mono) from the master square and
sine outputs. All files use the SAME fixed scale (FULL_SCALE volts =
0 dBFS), so loudness can be compared between files; nothing is
normalised or compressed. The simulated signal is resampled with linear
interpolation from LTspice's (uncompressed, plotwinsize=0) time points,
after a 4x oversampled anti-alias average. A 5 ms fade-in/out avoids
clicks at the file boundaries only.
"""
from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from ltraw import open_run, run_files, resample  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SYS = ROOT / "sim" / "ltspice" / "system"
OUT = ROOT / "sim" / "results" / "audio"
FS = 48000
FULL_SCALE = 2.5     # volts at the master output that map to 0 dBFS
from organ_spec import RFSUM as RFSUM_FINAL  # noqa: E402  (master summer feedback, revision R4)


def ohms(v):
    v = str(v)
    return float(v[:-1]) * 1e3 if v.lower().endswith("k") else float(v)


def render(name):
    import json
    sc = json.loads((SYS / f"{name}.json").read_text())
    # A run simulated with another summer feedback is rescaled to the final design. This is
    # exact as long as the summer did not clip (checked below: |out| far below the 8 V headroom).
    gain = RFSUM_FINAL / ohms(sc.get("rfsum", RFSUM_FINAL))
    r = open_run(SYS / name)
    t = r["time"]
    OUT.mkdir(parents=True, exist_ok=True)
    outs = [("V(OUTSQ)", "square"), ("V(OUTSIN)", "sine")]
    if sc.get("drive", 0) > 0:
        outs += [("V(OUTSQD)", f"square_drive{sc['drive']:.1f}"), ("V(OUTSIND)", f"sine_drive{sc['drive']:.1f}")]
    for sig, tag in outs:
        # 4x oversample then box-average down to FS (simple anti-alias)
        sim = r[sig]
        assert np.abs(sim).max() < 7.0, f"{name}: summer close to clipping, rescaling not exact"
        _, y4 = resample(t, sim * gain, 4 * FS, 0.0, t[-1])
        n = len(y4) // 4 * 4
        y = y4[:n].reshape(-1, 4).mean(axis=1)
        fade = int(0.005 * FS)
        env = np.ones_like(y)
        env[:fade] = np.linspace(0, 1, fade)
        env[-fade:] = np.linspace(1, 0, fade)
        y = y * env / FULL_SCALE
        peak = np.abs(y).max()
        if peak > 1:
            print(f"WARNING {name} {tag}: clipped (peak {peak:.2f} FS)")
        pcm = np.clip(np.round(y * 32767), -32768, 32767).astype("<i2")
        p = OUT / f"{name}_{tag}.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(FS)
            w.writeframes(pcm.tobytes())
        print(f"wrote {p.relative_to(ROOT)}  ({len(y)/FS:.2f} s, peak {20*np.log10(peak+1e-12):.1f} dBFS, "
              f"summer gain correction x{gain:.2f})")


if __name__ == "__main__":
    for nm in sys.argv[1:] or [p.stem for p in SYS.glob("demo_*.json") if run_files(SYS / p.stem)]:
        render(nm)
