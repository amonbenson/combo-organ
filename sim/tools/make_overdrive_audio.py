"""Render overdriven audio: the LTspice demo WAVs (master sine outputs) are played into the
simulated OVERDRIVE stage (LTspice wavefile source) and the stage output is written with .wave.

    python sim/tools/make_overdrive_audio.py           # all demos, DRIVE 0.5 and 1.0

Scale: 2.5 V = 0 dBFS in and out (same as make_audio.py). Netlists go to
sim/ltspice/tb/render/ (not versioned); WAVs to sim/results/audio/<demo>_sine_drive<d>.wav.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUD = ROOT / "sim" / "results" / "audio"
REN = ROOT / "sim" / "ltspice" / "tb" / "render"
LTSPICE = r"C:\Program Files\ADI\LTspice\LTspice.exe"


def render(demo, drive, tag="sine"):
    REN.mkdir(parents=True, exist_ok=True)
    src = AUD / f"{demo}_{tag}.wav"
    if not src.exists():
        print("skip (no clean render yet):", src.name)
        return
    out = AUD / f"{demo}_{tag}_drive{drive:.1f}.wav"
    name = f"od_{demo}_{tag}_{drive:.1f}".replace(".", "p")
    cir = REN / f"{name}.cir"
    import wave
    with wave.open(str(src)) as w:
        dur = w.getnframes() / w.getframerate()
    cir.write_text(f"""* overdrive render of {src.name}, DRIVE = {drive}
.include ../../lib/organ_models.lib
.include ../../lib/organ_blocks.lib
VP VP 0 12
VN VN 0 -12
VW W 0 wavefile="{src}" chan=0
EIN IN 0 W 0 2.5
XOD IN OUT VP VN OVERDRIVE DRIVE={drive}
EOUT O2 0 OUT 0 0.4
.tran 0 {dur:.2f} 0 10u
.wave "{out}" 16 48k V(O2)
.save V(O2)
.end
""")
    subprocess.run([LTSPICE, "-b", cir.name], cwd=REN, check=True)
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    for d in ("demo_a_chords", "demo_b_melody", "demo_c_registration", "demo_d_percussion"):
        for drive in (0.5, 1.0):
            render(d, drive)
