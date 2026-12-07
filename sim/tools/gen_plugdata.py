"""Generate the realtime plugdata (Pure Data) model of the organ.

Output: sim/plugdata/*.pd  (open sim/plugdata/organ.pd in plugdata)

Modelling approach (every block mirrors one circuit block; units V, mA, kOhm)
  TOS + dividers   Raspberry Pi Pico 2 TOS (C8..B8, quantised to its 150 MHz clock,
                   see organ_spec.pico_plan) followed by the CD4013 chain: 12 phasor~
                   at the octave-2 frequencies (= TOS / 64). Octave n phase =
                   wrap(2^(n-2) * phase2): identical to a chain
                   of toggle flip-flops (phase-locked octaves, coincident rising
                   edges) without per-sample flip-flop code.
  raw square       band-limited 0/1 square from the phase (PolyBLEP built from
                   arithmetic only, so it works on 12-channel signals).
  key buffer       per key: RC at the buffer input = one-pole (rpole~) toward
                   +9.69 V (contact closed, tau 2.76 ms) or -2.0 V (open,
                   tau 16.7 ms).
  backplane        key staircase: card n, key-window pin p <- key 12n + p - 16.
  crosspoint       diodes as min~/max~ clamps:
                   I = max(0, min(I_D(V_D), (V_K - 2.8)/27k))
                   I_D: current through R_A + R_B and two diode drops into V_REF,
                   soft knee fitted to LTspice; second term: clamp diode D_C
                   holds Y at V_K + 0.6 V while the key line ramps.
  chopper          I_mixer = I_tone * square (D_S/D_O steer the current).
  mixer            V = -1.5k * sum(I), lop~ for C_F (22.6 kHz), op-amp clip.
  sine filter      two unity-gain Sallen-Key stages -> biquad~ coefficients
                   computed from R, C1, C2 at load time (bilinear / RBJ).
  master           inverting summers (gain RFSUM/10k), op-amp clip at
                   +/-10.5 V around V_REF, 1 uF / 10 k high-pass (15.9 Hz).
  control block    revision 5 (analog, master card): any-key detector with its
                   press / release delays, first-key envelope E (one-pole, charge
                   and decay time constants of tb08), percussion P = E lifting the
                   bottom of the 2 2/3' pot, triangle LFO (RATE pot), vibrato shunt
                   as a function of E fitted to tb13, exponential pitch law of the
                   Pico 2 firmware evaluated every 1 ms.
Every constant above was checked against LTspice (sim/README.md).

Multichannel rule (plugdata 0.9.3): phasor~, osc~, lop~, hip~, rpole~, biquad~
(and fexpr~) stop DSP when fed a multichannel signal. Only arithmetic
(+~ -~ *~ /~ min~ max~ wrap~ clip~), snake~ and else/sum~ are used on
multichannel signals; every oscillator and filter runs single-channel.
"""
from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "sim" / "plugdata"

import sys

sys.path.insert(0, str(Path(__file__).parent))
from organ_spec import KEYS, CARDS, TOS_OCT, SINE, RFSUM, pico_plan, midi_name  # noqa: E402
from organ_spec import (DETECTOR_ON, DETECTOR_OFF, E_IDLE, E_TAU, E_TAU_CHARGE, LFO_R1, LFO_R2,  # noqa: E402
                        LFO_C, LFO_RMIN, LFO_RPOT, VIB_CENT, VIB_10, VIB_90, TUNE_CENT,
                        OD_GMAX, OD_RANGE, OD_GAIN, OD_CAB_R, OD_CAB_C1, OD_CAB_C2)

FOOT = [("16'", -12), ("8'", 0), ("4'", 12), ("2 2/3'", 19), ("2'", 24), ("1 3/5'", 28)]
LO = min(CARDS)                 # lowest octave card: the tos~ phases are generated at this octave
# circuit constants (see sim/README.md)
# crosspoint current vs drawbar voltage (key down, square high), fitted to LTspice tb01
# (0.3 uA rms error): I_D = KNEE_S * ln(1 + exp((V_D - KNEE_V0)/KNEE_S)) / KNEE_R
KNEE_S, KNEE_V0, KNEE_R = 0.26, 3.275, 50.21   # V, V, kOhm
V_KTH = 2.8        # V: key-line voltage where the clamp releases the tone current
RB = 27.0          # kOhm
RF_MIX = 1.5       # kOhm
FC_MIX = 1 / (2 * math.pi * 1.5e3 * 4.7e-9)
V_REF = 2.45
V_SAT = 10.5       # TL074 output swing on +/-12 V
KEY_ON, KEY_OFF = 9.69, -2.0
TAU_ATT, TAU_REL = 2.76e-3, 16.7e-3
FULL_SCALE = 2.5   # V at the master output = 0 dBFS (same as the WAV renders)


def esc(s: str) -> str:
    return s.replace("$", "\\$").replace(";", " \\;").replace(",", " \\,")


class Patch:
    def __init__(self, w=900, h=700, font=12):
        self.lines = [f"#N canvas 0 50 {w} {h} {font};"]
        self.n = 0
        self.conns = []

    def _add(self, line):
        self.lines.append(line)
        self.n += 1
        return self.n - 1

    def obj(self, x, y, text, width=None):
        return self._add(f"#X obj {x} {y} {esc(text)}" + (f", f {width}" if width else "") + ";")

    def msg(self, x, y, text, width=None):
        return self._add(f"#X msg {x} {y} {esc(text)}" + (f", f {width}" if width else "") + ";")

    def text(self, x, y, text, width=None):
        return self._add(f"#X text {x} {y} {esc(text)}" + (f", f {width}" if width else "") + ";")

    def floatatom(self, x, y, w=5, lo=0, hi=0, label="-", rcv="-", snd="-"):
        return self._add(f"#X floatatom {x} {y} {w} {lo} {hi} 0 {label} {rcv} {snd} 0;")

    def vslider(self, x, y, lo, hi, init, label, snd, rcv="empty", h=128):
        # IEM GUI labels must not contain raw spaces (they would split the argument list)
        lab = esc(label).replace(" ", "\\ ")
        return self._add(f"#X obj {x} {y} vsl 22 {h} {lo} {hi} 0 1 {esc(snd)} {esc(rcv)} {lab} 0 -12 0 11 "
                         f"#d8d8d8 #404040 #202020 {init} 1;")

    def toggle(self, x, y, label, snd="empty", rcv="empty", init=0):
        lab = esc(label).replace(" ", "\\ ")
        return self._add(f"#X obj {x} {y} tgl 22 1 {esc(snd)} {esc(rcv)} {lab} 26 11 0 11 #d8d8d8 #404040 #202020 {init} 1;")

    def bang(self, x, y, label, snd="empty"):
        return self._add(f"#X obj {x} {y} bng 22 250 50 0 {snd} empty {esc(label)} 26 11 0 11 #d8d8d8 #404040 #202020;")

    def c(self, a, ao, b, bi):
        self.conns.append(f"#X connect {a} {ao} {b} {bi};")

    def save(self, name):
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_text("\n".join(self.lines + self.conns) + "\n", encoding="utf-8")


# ------------------------------------------------------------- abstractions
def blsquare():
    """[blsquare~] 12-ch phase (0..1) + 12-ch phase increment -> 12-ch 0/1 square (PolyBLEP)."""
    p = Patch(760, 560)
    p.text(20, 10, "blsquare~: band-limited 0/1 square from a phase. Multichannel-safe (arithmetic only). "
                   "naive = 1 - floor(2p) ; out = naive + 0.5*(blep(p) - blep(wrap(p+0.5))) ; "
                   "blep(t) = max(0 1-(1-t)/dt)^2 - max(0 1-t/dt)^2", 100)
    ph = p.obj(20, 80, "inlet~")
    dt = p.obj(400, 80, "inlet~")
    # naive
    m2 = p.obj(20, 120, "*~ 2"); p.c(ph, 0, m2, 0)
    w2 = p.obj(20, 150, "wrap~"); p.c(m2, 0, w2, 0)
    fl = p.obj(20, 180, "-~"); p.c(m2, 0, fl, 0); p.c(w2, 0, fl, 1)        # floor(2p)
    nv = p.obj(20, 210, "*~ -1"); p.c(fl, 0, nv, 0)
    nv1 = p.obj(20, 240, "+~ 1"); p.c(nv, 0, nv1, 0)                       # 1 - floor(2p)
    # second phase t2 = wrap(p + 0.5)
    pp = p.obj(200, 120, "+~ 0.5"); p.c(ph, 0, pp, 0)
    t2 = p.obj(200, 150, "wrap~"); p.c(pp, 0, t2, 0)

    def blep(x0, t_src):
        # a = max(0, 1 - t/dt), b = max(0, 1 - (1-t)/dt); blep = b^2 - a^2
        d1 = p.obj(x0, 300, "/~"); p.c(t_src, 0, d1, 0); p.c(dt, 0, d1, 1)
        a1 = p.obj(x0, 330, "*~ -1"); p.c(d1, 0, a1, 0)
        a2 = p.obj(x0, 360, "+~ 1"); p.c(a1, 0, a2, 0)
        a3 = p.obj(x0, 390, "max~ 0"); p.c(a2, 0, a3, 0)
        a4 = p.obj(x0, 420, "*~"); p.c(a3, 0, a4, 0); p.c(a3, 0, a4, 1)
        om = p.obj(x0 + 90, 300, "*~ -1"); p.c(t_src, 0, om, 0)
        om1 = p.obj(x0 + 90, 330, "+~ 1"); p.c(om, 0, om1, 0)              # 1 - t
        d2 = p.obj(x0 + 90, 360, "/~"); p.c(om1, 0, d2, 0); p.c(dt, 0, d2, 1)
        b1 = p.obj(x0 + 90, 390, "*~ -1"); p.c(d2, 0, b1, 0)
        b2 = p.obj(x0 + 90, 420, "+~ 1"); p.c(b1, 0, b2, 0)
        b3 = p.obj(x0 + 90, 450, "max~ 0"); p.c(b2, 0, b3, 0)
        b4 = p.obj(x0 + 90, 480, "*~"); p.c(b3, 0, b4, 0); p.c(b3, 0, b4, 1)
        r = p.obj(x0, 480, "-~"); p.c(b4, 0, r, 0); p.c(a4, 0, r, 1)
        return r

    p.text(200, 270, "blep(p)")
    bl1 = blep(200, ph)
    p.text(420, 270, "blep(wrap(p+0.5))")
    bl2 = blep(420, t2)
    df = p.obj(200, 515, "-~"); p.c(bl1, 0, df, 0); p.c(bl2, 0, df, 1)
    h = p.obj(200, 540, "*~ 0.5"); p.c(df, 0, h, 0)
    s = p.obj(20, 570, "+~"); p.c(nv1, 0, s, 0); p.c(h, 0, s, 1)
    o = p.obj(20, 600, "outlet~"); p.c(s, 0, o, 0)
    p.save("blsquare~.pd")


def tos():
    """[tos~] -> outlet 1: 12-ch phase of octave LO, outlet 2: 12-ch phase increment of octave LO."""
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    p = Patch(1150, 460)
    p.text(20, 10, "tos~: top-octave synthesizer + divider chain. One phase accumulator per note name "
                   f"at the octave-{LO} frequency (Pico 2 TOS C{TOS_OCT}..B{TOS_OCT} / {2 ** (TOS_OCT - LO)}, quantised to the 150 MHz clock). Each octave card derives its octave as "
                   f"wrap(2^(n-{LO}) * phase) = output of (n-{LO}) cascaded toggle flip-flops. "
                   "Inlet: tuning factor (1 = A440; tune and vibrato from the pitch CV, ctl_block). "
                   f"Outlets: 12-ch phase and 12-ch phase increment (f/sr) of octave {LO}.", 130)
    tune = p.obj(20, 80, "inlet")
    lb = p.obj(140, 80, "loadbang")
    lbt = p.obj(140, 110, "t b b")
    p.c(lb, 0, lbt, 0)
    one = p.msg(140, 140, "1")
    p.c(lbt, 0, one, 0)
    tl = p.obj(20, 140, "f")
    p.c(tune, 0, tl, 0); p.c(one, 0, tl, 0)
    sr = p.obj(260, 80, "samplerate~")
    p.c(lbt, 1, sr, 0)   # sample rate first, then the tuning factor
    rs = p.obj(260, 110, "expr 1/$f1")
    p.c(sr, 0, rs, 0)
    snp = p.obj(20, 380, "snake~ in 12", width=120)
    snd = p.obj(20, 420, "snake~ in 12", width=120)
    o1 = p.obj(20, 450, "outlet~")
    o2 = p.obj(400, 450, "outlet~")
    p.c(snp, 0, o1, 0)
    p.c(snd, 0, o2, 0)
    for i in range(12):
        f3 = pico_plan()[i]["f_real"] / 2 ** (TOS_OCT - LO)
        x = 20 + 90 * i
        m = p.obj(x, 180, f"* {f3:.5f}")
        p.c(tl, 0, m, 0)
        tt = p.obj(x, 210, "t f f")
        p.c(m, 0, tt, 0)
        ph = p.obj(x, 250, "phasor~")
        p.c(tt, 1, ph, 0)
        dm = p.obj(x + 50, 250, "*")
        p.c(tt, 0, dm, 0)
        p.c(rs, 0, dm, 1)
        sg = p.obj(x + 50, 280, "sig~")
        p.c(dm, 0, sg, 0)
        p.text(x, 310, f"{names[i]}{LO}")
        p.c(ph, 0, snp, i)
        p.c(sg, 0, snd, i)
    p.save("tos~.pd")


def keyline():
    """[keyline~ midi engine-id] one key buffer: contact -> RC at TL074 input -> key line (V)."""
    p = Patch(700, 420)
    p.text(20, 10, "keyline~: key buffer of one key (revised circuit). Contact closed: RC charges toward "
                   "+9.69 V with tau = (3.3k || 16.7k) * 1u = 2.76 ms. Open: toward -2.0 V with "
                   "tau = 16.7k * 1u = 16.7 ms. rpole~: y = x + a*y[-1] with a = exp(-1/(tau*sr)) and x = (1-a)*target.", 90)
    r = p.obj(20, 90, "r $2-keys")
    rt = p.obj(20, 120, "route $1")
    p.c(r, 0, rt, 0)
    gt = p.obj(20, 150, "> 0")
    p.c(rt, 0, gt, 0)
    lb = p.obj(200, 90, "loadbang")
    z = p.msg(200, 120, "0")
    p.c(lb, 0, z, 0)
    p.c(z, 0, gt, 0)
    sr = p.obj(300, 90, "samplerate~")
    p.c(lb, 0, sr, 0)
    st = p.obj(20, 190, "t f b")
    p.c(gt, 0, st, 0)
    p.c(st, 1, sr, 0)
    ex = p.obj(20, 230, f"expr exp(-1/(if($f1 > 0, {TAU_ATT}, {TAU_REL})*$f2)); "
                        f"(1 - exp(-1/(if($f1 > 0, {TAU_ATT}, {TAU_REL})*$f2))) * if($f1 > 0, {KEY_ON}, {KEY_OFF})", 70)
    p.c(st, 0, ex, 0)
    p.c(sr, 0, ex, 1)
    sx = p.obj(20, 290, "sig~")
    sa = p.obj(200, 290, "sig~")
    p.c(ex, 1, sx, 0)
    p.c(ex, 0, sa, 0)
    rp = p.obj(20, 330, "rpole~")
    p.c(sx, 0, rp, 0)
    p.c(sa, 0, rp, 1)
    o = p.obj(20, 370, "outlet~")
    p.c(rp, 0, o, 0)
    p.save("keyline~.pd")


def sk_lowpass():
    """[sk_lowpass~ R C1 C2] unity-gain Sallen-Key low-pass as biquad~."""
    p = Patch(760, 360)
    p.text(20, 10, "sk_lowpass~ R C1 C2: unity-gain Sallen-Key low-pass (equal R). f0 = 1/(2 pi R sqrt(C1 C2)), "
                   "Q = 0.5 sqrt(C1/C2). Bilinear (RBJ) biquad, coefficients computed at load.", 100)
    i = p.obj(20, 300, "inlet~")
    lb = p.obj(220, 70, "loadbang")
    sr = p.obj(220, 100, "samplerate~")
    p.c(lb, 0, sr, 0)
    f0 = "(1/(6.28318530718*$f2*sqrt($f3*$f4)))"
    w = f"(6.28318530718*{f0}/$f1)"
    q = "(0.5*sqrt($f3/$f4))"
    al = f"(sin({w})/(2*{q}))"
    exprs = [f"2*cos({w})/(1+{al})", f"-(1-{al})/(1+{al})", f"(1-cos({w}))/2/(1+{al})",
             f"(1-cos({w}))/(1+{al})", f"(1-cos({w}))/2/(1+{al})"]
    ar = p.obj(420, 100, "f $1")
    a2 = p.obj(480, 100, "f $2")
    a3 = p.obj(540, 100, "f $3")
    tt = p.obj(220, 130, "t f b")
    p.c(sr, 0, tt, 0)
    p.c(tt, 1, ar, 0); p.c(tt, 1, a2, 0); p.c(tt, 1, a3, 0)
    ex = p.obj(220, 170, "expr " + "; ".join(exprs), 70)
    p.c(ar, 0, ex, 1); p.c(a2, 0, ex, 2); p.c(a3, 0, ex, 3)
    p.c(tt, 0, ex, 0)
    pk = p.obj(220, 250, "pack f f f f f", 40)
    for k in range(5):
        p.c(ex, k, pk, k)
    bq = p.obj(20, 330, "biquad~")
    p.c(i, 0, bq, 0)
    p.c(pk, 0, bq, 0)
    o = p.obj(20, 360, "outlet~")
    p.c(bq, 0, o, 0)
    p.save("sk_lowpass~.pd")


# vibrato shunt: depth factor g(E) = 1 / (1 + (E / E_HALF)^G_EXP), fitted so that g = 10 % / 90 %
# at VIB_10 / VIB_90 after the first key while E decays from E_IDLE with E_TAU (tb13)
E10 = E_IDLE * math.exp(-VIB_10 / E_TAU)
E90 = E_IDLE * math.exp(-VIB_90 / E_TAU)
G_EXP = math.log(81) / math.log(E10 / E90)
E_HALF = math.sqrt(E10 * E90)


def ctl_block():
    """[ctl_block] model of the revision-5 control block and the Pico 2 pitch-CV firmware.
    Left inlet: [tune <cent>( [vib depth <0..1>( [vib rate <0..1>( [vib delay <0/1>( [perc on <0/1>(
    (DEPTH and RATE are pot positions like the LTspice CONTROL parameters; RATE 1 = fastest).
    Right inlet: any key sounding 0/1 (detector output ANYN low = 1).
    Outlet 1: TOS frequency factor (control, every 1 ms). Outlet 2~: percussion voltage P (V)."""
    p = Patch(1100, 640)
    p.text(20, 10, "ctl_block: revision-5 control block (master card) + Pico 2 pitch-CV firmware. First-key "
                   f"envelope E: one-pole toward {E_IDLE} V (tau {E_TAU_CHARGE*1e3:.1f} ms) while no key sounds, "
                   f"toward 0 (tau {E_TAU*1e3:.0f} ms) while a key sounds (single trigger). Percussion P = E "
                   "(PERC switch). LFO: triangle, f = R2 / (4 R1 R C), R = 56k + 100k (1 - RATE). Vibrato shunt: "
                   f"depth factor g = 1 / (1 + (E / {E_HALF:.3f} V)^{G_EXP:.2f}) (10 % / 90 % at "
                   f"{VIB_10*1e3:.0f} / {VIB_90*1e3:.0f} ms, tb13); VIB DELAY off: g = 1. Every 1 ms: factor = "
                   f"2^((tune + DEPTH {VIB_CENT} cent g tri) / 1200), the exponential law of the firmware.", 140)
    inl = p.obj(20, 110, "inlet")
    iak = p.obj(640, 110, "inlet")
    rt = p.obj(20, 140, "route tune vib perc", 30)
    p.c(inl, 0, rt, 0)
    rv = p.obj(160, 170, "route depth rate delay", 30)
    p.c(rt, 1, rv, 0)
    rp = p.obj(420, 170, "route on")
    p.c(rt, 2, rp, 0)
    lb = p.obj(20, 200, "loadbang")
    # first-key envelope E (signal): rpole~ with coefficient and input set by the any-key state
    sr = p.obj(800, 140, "samplerate~")
    akt = p.obj(640, 170, "t f b")
    p.c(iak, 0, akt, 0)
    p.c(akt, 1, sr, 0)
    a0 = p.msg(720, 140, "0")
    p.c(lb, 0, a0, 0)
    p.c(a0, 0, akt, 0)
    ex_e = p.obj(640, 210, f"expr exp(-1/(if($f1 > 0, {E_TAU}, {E_TAU_CHARGE:.6g})*$f2)); "
                           f"(1 - exp(-1/(if($f1 > 0, {E_TAU}, {E_TAU_CHARGE:.6g})*$f2))) * if($f1 > 0, 0, {E_IDLE})", 60)
    p.c(akt, 0, ex_e, 0)
    p.c(sr, 0, ex_e, 1)
    sx = p.obj(640, 270, "sig~")
    sa = p.obj(800, 270, "sig~")
    p.c(ex_e, 1, sx, 0)
    p.c(ex_e, 0, sa, 0)
    env = p.obj(640, 300, "rpole~")
    p.c(sx, 0, env, 0)
    p.c(sa, 0, env, 1)
    p.text(720, 300, "E (V)")
    # percussion P = E * PERC
    pon = p.msg(420, 230, "0")
    p.c(lb, 0, pon, 0)
    pm = p.obj(640, 340, "*~ 0")
    p.c(env, 0, pm, 0)
    p.c(pon, 0, pm, 1)
    p.c(rp, 0, pm, 1)
    o2 = p.obj(640, 520, "outlet~")
    p.c(pm, 0, o2, 0)
    # 1 ms tick: sample E for the shunt (right outlet first), then advance the LFO phase
    met = p.obj(20, 320, "metro 1")
    p.c(lb, 0, met, 0)
    tk = p.obj(20, 345, "t b b")
    p.c(met, 0, tk, 0)
    snap = p.obj(250, 380, "snapshot~")
    p.c(env, 0, snap, 0)
    p.c(tk, 1, snap, 0)
    ph = p.obj(20, 380, "f")
    p.c(tk, 0, ph, 0)
    tph = p.obj(20, 410, "t f f")
    p.c(ph, 0, tph, 0)
    inc = p.obj(100, 410, "+")
    p.c(tph, 1, inc, 0)
    rate0 = p.msg(180, 290, "0.5")
    p.c(lb, 0, rate0, 0)
    rs = p.obj(180, 350, f"expr {LFO_R2:g}/(4*{LFO_R1:g}*({LFO_RMIN:g}+{LFO_RPOT:g}*(1-$f1))*{LFO_C:g})/1000", 30)
    p.c(rate0, 0, rs, 0)
    p.c(rv, 1, rs, 0)
    p.c(rs, 0, inc, 1)
    wr = p.obj(100, 440, "wrap")
    p.c(inc, 0, wr, 0)
    p.c(wr, 0, ph, 1)
    # $f1 LFO phase, $f2 tune (cent), $f3 DEPTH, $f4 E (V), $f5 VIB DELAY switch
    ex = p.obj(20, 480, f"expr pow(2, ($f2 + $f3*{VIB_CENT}*if($f5, 1/(1 + pow(max($f4, 0)/{E_HALF:.4f}, {G_EXP:.3f})), 1)"
                        "*(1 - 4*abs($f1 - 0.5)))/1200)", 50)
    p.c(tph, 0, ex, 0)
    p.c(rt, 0, ex, 1)
    p.c(rv, 0, ex, 2)
    p.c(snap, 0, ex, 3)
    p.c(rv, 2, ex, 4)
    d0 = p.msg(420, 290, "1")            # VIB DELAY on by default (as the LTspice CONTROL default)
    p.c(lb, 0, d0, 0)
    p.c(d0, 0, ex, 4)
    o1 = p.obj(20, 560, "outlet")
    p.c(ex, 0, o1, 0)
    p.save("ctl_block.pd")


def jfet_table(step=0.01, lo=-3.0, hi=3.0):
    """Static transfer of one J201 stage (drain deviation vs gate drive), from LTspice tb09b."""
    import numpy as np
    from ltraw import RawRead
    r = RawRead(str(ROOT / "sim" / "ltspice" / "tb" / "tb09b_jfet_transfer.raw"))
    v, d = r["VIN"], r["V(D2)"]
    o = np.argsort(v)
    v, d = v[o], d[o]
    x = np.arange(lo, hi + step / 2, step)
    y = np.interp(x, v, d) - np.interp(0.0, v, d)
    # The static slope at the bias point is 14.2 per stage, the circuit's 1 kHz gain 13.1 per stage
    # (172 for both, tb09 / probe): scale so that the small-signal gain matches the circuit.
    y = y * np.sqrt(OD_GAIN) / abs((np.interp(step, x, y) - np.interp(-step, x, y)) / (2 * step))
    y = np.concatenate([[y[0]], y, [y[-1]]])         # guard points for tabread4~
    return x, y


def overdrive():
    """[od_stage~] JFET "tube" preamp + cabinet of one master output. Inlet~: signal (V),
    inlet: DRIVE 0..1. Same structure as the LTspice OVERDRIVE stage (revision 3b)."""
    x, y = jfet_table()
    n = len(y)
    p = Patch(1000, 560)
    p.text(20, 10, "od_stage~ (overdrive, revision 3b): two J201 common-source stages, each = the static "
                   "transfer curve from LTspice tb09b (table, cubic interpolation) followed by its 1u/1M "
                   f"coupling high-pass. DRIVE: JFET input level {OD_GMAX} * 10^(-{OD_RANGE} (1-DRIVE)) and a dry/wet "
                   f"crossfade; JFET path scaled by 1/({OD_GMAX} * {OD_GAIN:g}). Cabinet: 2nd-order "
                   "Sallen-Key low-pass 3.5 kHz.", 120)
    tab = p.obj(700, 110, f"array define $0-jfet {n}")
    lb = p.obj(560, 80, "loadbang")
    fill = p.msg(560, 150, " ".join(f"{v:.5g}" for v in y), 60)
    p.c(lb, 0, fill, 0)
    aset = p.obj(560, 190, "array set $0-jfet")
    p.c(fill, 0, aset, 0)
    i = p.obj(20, 110, "inlet~")
    d = p.obj(400, 110, "inlet")
    dl = p.obj(400, 80, "t b")
    p.c(lb, 0, dl, 0)
    z = p.msg(400, 140, "0")
    p.c(dl, 0, z, 0)
    dd = p.obj(400, 170, "clip 0 1")
    p.c(d, 0, dd, 0)
    p.c(z, 0, dd, 0)
    pr = p.obj(400, 200, f"expr {OD_GMAX}*pow(10, -{OD_RANGE}*(1-$f1)); $f1; 1-$f1", 30)
    p.c(dd, 0, pr, 0)
    # stage 1
    g1 = p.obj(20, 240, "*~")
    p.c(i, 0, g1, 0)
    p.c(pr, 0, g1, 1)
    def stage(src, y0, k):
        # bias shift: the bypassed source resistor (820 ohm // 22 uF, tau ~10 ms) follows the mean
        # drain-current deviation -dVd/15k; its voltage is subtracted from the gate drive
        fb = p.obj(260, y0, f"r~ $0-fb{k}")
        sub = p.obj(20, y0 - 25, "-~")
        p.c(src, 0, sub, 0)
        p.c(fb, 0, sub, 1)
        ix = p.obj(20, y0, f"expr~ ($v1 - ({x[0]:g}))/{x[1]-x[0]:g} + 1", 25)
        p.c(sub, 0, ix, 0)
        cl = p.obj(20, y0 + 30, f"clip~ 1 {n - 2}")
        p.c(ix, 0, cl, 0)
        tr = p.obj(20, y0 + 60, "tabread4~ $0-jfet")
        p.c(cl, 0, tr, 0)
        idv = p.obj(260, y0 + 60, f"*~ {-820/15e3:.6f}")
        p.c(tr, 0, idv, 0)
        lp = p.obj(260, y0 + 90, "lop~ 16")
        p.c(idv, 0, lp, 0)
        sf = p.obj(260, y0 + 120, f"s~ $0-fb{k}")
        p.c(lp, 0, sf, 0)
        hp = p.obj(20, y0 + 90, "hip~ 0.16")
        p.c(tr, 0, hp, 0)
        return hp
    s1 = stage(g1, 270, 1)
    p.text(200, 300, "JFET stage 1 (inverting)")
    # gate blocking of stage 2: on loud peaks its gate conducts (above ~1.0 V of drive, LTspice tb09b)
    # and charges the 1 uF coupling capacitor through the 15k drain resistor of stage 1; it discharges
    # through 1M. Leaky integrator c = lowpass_0.16Hz(66.7 * max(0, v - c - 1.0)), subtracted from v.
    gc = p.obj(440, 400, "r~ $0-gc")
    gsub = p.obj(440, 340, "-~")
    p.c(s1, 0, gsub, 0)
    p.c(gc, 0, gsub, 1)
    gon = p.obj(600, 340, "-~ 1.0")
    p.c(gsub, 0, gon, 0)
    gmx = p.obj(600, 370, "max~ 0")
    p.c(gon, 0, gmx, 0)
    gk = p.obj(600, 400, f"*~ {1/(15e3*1e-6):.4f}")
    p.c(gmx, 0, gk, 0)
    glp = p.obj(600, 430, f"lop~ {1/(2*3.14159265*1e6*1e-6):.4f}")
    p.c(gk, 0, glp, 0)
    gnorm = p.obj(600, 460, "*~ 1")
    p.c(glp, 0, gnorm, 0)
    gs = p.obj(600, 490, "s~ $0-gc")
    p.c(gnorm, 0, gs, 0)
    s2 = stage(gsub, 430, 2)
    p.text(200, 460, "JFET stage 2 (inverting)")
    kw = p.obj(20, 525, f"*~ {1 / (OD_GMAX * OD_GAIN):.6f}")
    p.c(s2, 0, kw, 0)
    wet = p.obj(20, 550, "*~")
    p.c(kw, 0, wet, 0)
    p.c(pr, 1, wet, 1)
    dry = p.obj(200, 550, "*~")
    p.c(i, 0, dry, 0)
    p.c(pr, 2, dry, 1)
    sm = p.obj(20, 580, "+~")
    p.c(wet, 0, sm, 0)
    p.c(dry, 0, sm, 1)
    cab = p.obj(20, 610, f"sk_lowpass~ {OD_CAB_R:g} {OD_CAB_C1:g} {OD_CAB_C2:g}")
    p.c(sm, 0, cab, 0)
    p.text(260, 610, "cabinet 3.5 kHz")
    o = p.obj(20, 640, "outlet~")
    p.c(cab, 0, o, 0)
    del tab
    p.save("od_stage~.pd")

def octave_card():
    """[octave_card~ n R1 C11 C21 R2 C12 C22]"""
    p = Patch(1500, 900)
    p.text(20, 10, "octave_card~ n R1 C11 C21 R2 C12 C22: one octave card (identical PCB for n = 3..8). "
                   f"Inlets: 12-ch phase and phase increment of octave {LO} (from tos~), 52-ch key window "
                   "(key lines in V, from the backplane staircase), six drawbar currents I_D (mA) "
                   "= current one crosspoint of that footage delivers with the key fully down. "
                   "Outlets: card square output and card sine output, in V relative to V_REF.", 160)
    iph = p.obj(20, 90, "inlet~")
    idt = p.obj(140, 90, "inlet~")
    ikw = p.obj(260, 90, "inlet~")
    idb = [p.obj(700 + 110 * k, 90, "inlet~") for k in range(6)]
    for k, (fn, _) in enumerate(FOOT):
        p.text(700 + 110 * k, 65, fn)
    # dividers: octave n = wrap(2^(n-3) * phase3)
    lb = p.obj(20, 130, "loadbang")
    pw = p.obj(20, 160, f"expr pow(2, $1-{LO})")
    p.c(lb, 0, pw, 0)
    mph = p.obj(20, 200, "*~ 1")
    p.c(iph, 0, mph, 0); p.c(pw, 0, mph, 1)
    wph = p.obj(20, 230, "wrap~")
    p.c(mph, 0, wph, 0)
    mdt = p.obj(140, 200, "*~ 1")
    p.c(idt, 0, mdt, 0); p.c(pw, 0, mdt, 1)
    p.text(20, 255, "divider chain")
    sq = p.obj(20, 290, "blsquare~")
    p.c(wph, 0, sq, 0); p.c(mdt, 0, sq, 1)
    p.text(110, 290, "raw squares (12-ch 0/1)")
    # key window -> per footage 12-ch slices
    kw = p.obj(260, 340, "snake~ out 52", width=170)
    p.c(ikw, 0, kw, 0)
    tone_sum = None
    for k, (fn, o) in enumerate(FOOT):
        y = 400
        x = 20 + 245 * k
        sl = p.obj(x, y, "snake~ in 12", width=28)
        p.text(x, y - 22, f"{fn}: pins {28-o}..{39-o}")
        for i in range(12):
            p.c(kw, 28 - o + i, sl, i)
        # clamp branch (key line): (V_K - 2.8)/27k
        a = p.obj(x, y + 40, f"-~ {V_KTH}")
        p.c(sl, 0, a, 0)
        b = p.obj(x, y + 70, f"*~ {1/RB:.6f}")
        p.c(a, 0, b, 0)
        # drawbar branch: available current I_D(V_D) in mA, computed by the engine
        mn = p.obj(x, y + 110, "min~")
        p.c(b, 0, mn, 0); p.c(idb[k], 0, mn, 1)
        mx = p.obj(x, y + 140, "max~ 0")
        p.c(mn, 0, mx, 0)
        p.text(x + 60, y + 140, "I_T (mA)")
        if tone_sum is None:
            tone_sum = mx
        else:
            s = p.obj(x, y + 180, "+~")
            p.c(tone_sum, 0, s, 0); p.c(mx, 0, s, 1)
            tone_sum = s
    p.text(20, 620, "crosspoints: I = max(0, min(I_D, (V_K-2.8)/27k)) - the clamp diode D_C limits the current while the key line is low (min~)", 100)
    ch = p.obj(20, 660, "*~")
    p.c(tone_sum, 0, ch, 0); p.c(sq, 0, ch, 1)
    p.text(80, 660, "chopper: tone current reaches the mixer only while the raw square is high")
    sm = p.obj(20, 690, "else/sum~")
    p.c(ch, 0, sm, 0)
    mx = p.obj(20, 720, f"*~ {-RF_MIX}")
    p.c(sm, 0, mx, 0)
    lp = p.obj(20, 750, f"lop~ {FC_MIX:.0f}")
    p.c(mx, 0, lp, 0)
    cl = p.obj(20, 780, f"clip~ {-V_SAT - V_REF} {V_SAT - V_REF}")
    p.c(lp, 0, cl, 0)
    p.text(200, 720, "mixer: -1.5k * sum(I) ; C_F 4.7n ; TL074 swing", 60)
    s1 = p.obj(400, 790, "sk_lowpass~ $2 $3 $4")
    p.c(cl, 0, s1, 0)
    s2 = p.obj(400, 820, "sk_lowpass~ $5 $6 $7")
    p.c(s1, 0, s2, 0)
    p.text(620, 800, "sine filter: 4th-order Chebyshev 1 dB = 2 Sallen-Key stages", 50)
    o1 = p.obj(20, 860, "outlet~")
    o2 = p.obj(400, 860, "outlet~")
    p.c(cl, 0, o1, 0)
    p.c(s2, 0, o2, 0)
    p.save("octave_card~.pd")


def engine(rfsum_default):
    """[organ_engine RFSUM] messages in: key <midi> <vel>, drawbar <0..5> <0..8>, tune <cent>,
    vib depth|rate <0..1>, vib delay <0/1>, perc on <0/1>, drive <0..1>.
    Outlets: master square, master sine (after the overdrive, V), 6-ch card square outputs,
    6-ch card sine outputs, master square, master sine before the overdrive (V)."""
    p = Patch(2300, 1000)
    p.text(20, 10, "organ_engine: the whole instrument. Messages: [key <midi> <velocity>( "
                   "[drawbar <0..5> <0..8>( (16' 8' 4' 2 2/3' 2' 1 3/5') [tune <cent>( "
                   "[vib depth <0..1>( [vib rate <0..1>( (pot positions) [vib delay <0/1>( [perc on <0/1>( [drive <0..1>(. "
                   "Argument: master summer feedback resistor in ohm (default "
                   f"{rfsum_default:.0f}). Signal outlets in volts at the master output jacks.", 150)
    inl = p.obj(20, 80, "inlet")
    rt = p.obj(20, 110, "route key drawbar tune vib perc drive", 40)
    p.c(inl, 0, rt, 0)
    ks = p.obj(20, 140, "s $0-keys")
    p.c(rt, 0, ks, 0)
    # control block + Pico 2 pitch-CV firmware -> tos~ (tune/vibrato) and percussion voltage
    pico_ = p.obj(1600, 170, "ctl_block", 20)
    for k, word in ((2, "tune"), (3, "vib"), (4, "perc")):
        pf = p.obj(1600 + 120 * (k - 2), 140, f"list prepend {word}")
        p.c(rt, k, pf, 0)
        tr = p.obj(1600 + 120 * (k - 2), 155, "list trim")
        p.c(pf, 0, tr, 0)
        p.c(tr, 0, pico_, 0)
    tos_ = p.obj(500, 180, "tos~")
    p.c(pico_, 0, tos_, 0)
    # any-key-down detector: count held keys (only the 25 keys), state = count > 0
    kt = p.obj(1950, 140, "t l l")
    p.c(rt, 0, kt, 0)
    ku = p.obj(2030, 170, "unpack f f")
    p.c(kt, 1, ku, 0)
    kr = p.obj(2030, 200, f"expr $f1 >= {KEYS[0]} && $f1 <= {KEYS[-1]}")
    p.c(ku, 0, kr, 0)
    sp = p.obj(1950, 230, "spigot")
    p.c(kt, 0, sp, 0)
    p.c(kr, 0, sp, 1)
    pl = p.obj(1950, 260, "poly 25 1")
    p.c(sp, 0, pl, 0)
    pu = p.obj(1950, 290, "expr if($f1 > 0, 1, -1)")
    p.c(pl, 2, pu, 0)
    acc = p.obj(1950, 320, "+")
    p.c(pu, 0, acc, 0)
    at = p.obj(1950, 350, "t f f")
    p.c(acc, 0, at, 0)
    p.c(at, 1, acc, 1)
    gt = p.obj(1950, 380, "> 0")
    p.c(at, 0, gt, 0)
    ch = p.obj(1950, 410, "change")
    p.c(gt, 0, ch, 0)
    # comparator delays (tb08): ANYN falls DETECTOR_ON after the first key press (key line passes
    # 3 V) and rises DETECTOR_OFF after the last release (tone faded)
    dsel = p.obj(1950, 440, "sel 1 0")
    p.c(ch, 0, dsel, 0)
    ton = p.obj(1950, 470, "t b b")
    toff = p.obj(2100, 470, "t b b")
    p.c(dsel, 0, ton, 0)
    p.c(dsel, 1, toff, 0)
    don = p.obj(1950, 530, f"delay {DETECTOR_ON*1e3:g}")
    doff = p.obj(2100, 530, f"delay {DETECTOR_OFF*1e3:g}")
    son = p.msg(2030, 500, "stop")
    soff = p.msg(2180, 500, "stop")
    p.c(ton, 1, soff, 0)
    p.c(soff, 0, doff, 0)
    p.c(ton, 0, don, 0)
    p.c(toff, 1, son, 0)
    p.c(son, 0, don, 0)
    p.c(toff, 0, doff, 0)
    m1 = p.msg(1950, 560, "1")
    m0 = p.msg(2100, 560, "0")
    p.c(don, 0, m1, 0)
    p.c(doff, 0, m0, 0)
    p.c(m1, 0, pico_, 1)
    p.c(m0, 0, pico_, 1)
    p.text(2030, 590, "-> ctl_block (any key sounding = ANYN low)")
    # drawbars
    dbr = p.obj(240, 140, "route 0 1 2 3 4 5", 40)
    p.c(rt, 1, dbr, 0)
    p.text(240, 170, "drawbar: pot 2.4k/10k/2.4k from 12 V, NE5532 follower (limit 9.8 V), 2 ms smoothing; "
                     "2 2/3': pot bottom end at the percussion voltage P, V = Vw + P (12 - Vw) / 12; crosspoint current I_D (mA), soft diode knee "
                     "fitted to LTspice tb01: I_D = s ln(1+exp((V_D-V0)/s))/R", 80)
    lb = p.obj(860, 80, "loadbang")
    dbv = []
    for k in range(6):
        x = 240 + 95 * k
        init = p.msg(x, 210, "0")
        e = p.obj(x, 240, "expr min(12*(2.4+10*$f1/8)/14.8, 9.8)", 9)
        p.c(dbr, k, e, 0)
        p.c(lb, 0, init, 0)
        p.c(init, 0, e, 0)
        m = p.msg(x, 280, "$1 2")
        p.c(e, 0, m, 0)
        ln = p.obj(x, 300, "line~")
        p.c(m, 0, ln, 0)
        src = ln
        if k == 3:                      # 2 2/3' drawbar: bottom of the pot network at P (revision 5)
            ad = p.obj(x, 320, "expr~ $v1 + $v2*(12 - $v1)/12", 11)
            p.c(ln, 0, ad, 0)
            p.c(pico_, 1, ad, 1)
            src = ad
        kn = p.obj(x, 345, f"expr~ {KNEE_S}*log(1+exp((min($v1, 9.8)-{KNEE_V0})/{KNEE_S}))/{KNEE_R}", 11)
        p.c(src, 0, kn, 0)
        dbv.append(kn)
    # key card
    kc_in = p.obj(20, 450, "snake~ in 25", width=200)
    p.text(20, 375, f"key card: 25 key buffers ({midi_name(KEYS[0])}..{midi_name(KEYS[-1])})")
    for j, m in enumerate(KEYS):
        x = 20 + 62 * (j % 25)
        kl = p.obj(x, 415 if j % 2 == 0 else 395, f"keyline~ {m} $0")
        p.c(kl, 0, kc_in, j)
    # backplane staircase
    p.text(20, 480, "backplane key staircase: card n, key-window pin p <- key 12n + p - 16", 80)
    kc_out = p.obj(20, 505, "snake~ out 25", width=200)
    p.c(kc_in, 0, kc_out, 0)
    cards = {}
    for ci, n in enumerate(CARDS):
        x = 20 + 260 * ci
        win = p.obj(x, 560, "snake~ in 52", width=30)
        p.text(x, 535, f"key window, card {n}")
        for j, m in enumerate(KEYS):
            pin = m - 12 * n + 16
            if 0 <= pin <= 51:
                p.c(kc_out, j, win, pin)
        R1, C11, C21, R2, C12, C22 = SINE[n]
        card = p.obj(x, 640, f"octave_card~ {n} {R1:g} {C11:g} {C21:g} {R2:g} {C12:g} {C22:g}", width=30)
        p.c(tos_, 0, card, 0)
        p.c(tos_, 1, card, 1)
        p.c(win, 0, card, 2)
        for k in range(6):
            p.c(dbv[k], 0, card, 3 + k)
        cards[n] = card
    # master card summers
    p.text(20, 700, "master card: inverting summers (gain RFSUM/10k) about V_REF, TL074 swing, 1u/10k output high-pass", 100)
    g = p.obj(20, 730, f"expr -$f1/10000")
    rf = p.obj(20, 760, f"f $1")
    rfd = p.obj(120, 760, f"sel 0")
    p.c(lb, 0, rf, 0)
    p.c(rf, 0, rfd, 0)
    dflt = p.msg(120, 790, f"{rfsum_default:.0f}")
    p.c(rfd, 0, dflt, 0)
    p.c(rfd, 1, g, 0)
    p.c(dflt, 0, g, 0)
    outs, pre = [], []
    drv = p.obj(1000, 700, "clip 0 1")
    p.c(rt, 5, drv, 0)
    p.text(1080, 700, "DRIVE 0..1 -> od_stage~ (overdrive) on both outputs")
    for oi, label in enumerate(["square", "sine"]):
        x = 20 + 600 * oi
        sn = p.obj(x, 840, "snake~ in 6", width=40)
        for ci, n in enumerate(CARDS):
            p.c(cards[n], oi, sn, ci)
        sm = p.obj(x, 870, "else/sum~")
        p.c(sn, 0, sm, 0)
        mg = p.obj(x, 900, "*~ -1")
        p.c(sm, 0, mg, 0)
        p.c(g, 0, mg, 1)
        cl = p.obj(x, 930, f"clip~ {-V_SAT - V_REF} {V_SAT - V_REF}")
        p.c(mg, 0, cl, 0)
        hp = p.obj(x, 960, "hip~ 15.9")
        p.c(cl, 0, hp, 0)
        od = p.obj(x + 200, 960, "od_stage~")
        p.c(hp, 0, od, 0)
        p.c(drv, 0, od, 1)
        o = p.obj(x + 200, 990, "outlet~")
        p.c(od, 0, o, 0)
        pre.append(hp)
        p.text(x + 120, 960, f"master {label} output (V)")
        outs.append(sn)
    o3 = p.obj(1300, 990, "outlet~")
    o4 = p.obj(1400, 990, "outlet~")
    p.c(outs[0], 0, o3, 0)
    p.c(outs[1], 0, o4, 0)
    p.text(1300, 960, "6-ch card outputs (square / sine)", 30)
    for k in range(2):
        op = p.obj(1600 + 100 * k, 990, "outlet~")
        p.c(pre[k], 0, op, 0)
    p.text(1600, 960, "master square / sine before the overdrive (tests)", 30)
    p.save("organ_engine.pd")


def main_patch():
    p = Patch(1300, 720, 12)
    p.text(20, 10, f"DIY Divider Organ - realtime model. Play {midi_name(KEYS[0])}..{midi_name(KEYS[-1])} with a MIDI keyboard or the on-screen "
                   "keyboard. Drawbars 0..8. Generated by sim/tools/gen_plugdata.py from the circuit values "
                   "that were verified in LTspice (see sim/README.md).", 120)
    lb = p.obj(20, 70, "loadbang")
    dsp = p.msg(20, 100, "; pd dsp 1")
    p.c(lb, 0, dsp, 0)
    eng = p.obj(20, 490, "organ_engine", width=30)
    s_in = p.obj(20, 460, "r $0-in")
    p.c(s_in, 0, eng, 0)
    # MIDI
    ni = p.obj(200, 70, "notein")
    pk = p.obj(200, 100, "pack f f")
    p.c(ni, 0, pk, 0); p.c(ni, 1, pk, 1)
    km = p.msg(200, 130, "key $1 $2")
    p.c(pk, 0, km, 0)
    s1 = p.obj(200, 160, "s $0-in")
    p.c(km, 0, s1, 0)
    # on-screen keyboard (ELSE)
    kb = p.obj(400, 70, "else/keyboard")
    km2 = p.msg(400, 170, "key $1 $2")
    p.c(kb, 0, km2, 0)
    s2 = p.obj(400, 200, "s $0-in")
    p.c(km2, 0, s2, 0)
    # drawbars: slider -> [drawbar k v( -> engine (sliders output their saved value at load)
    p.text(20, 215, "drawbars: pull down to add (top 0 ... bottom 8)")
    inits = [8, 8, 8, 0, 0, 0]
    for k, (fn, _) in enumerate(FOOT):
        x = 20 + 60 * k
        # inverted like a real drawbar: top = 0 (pushed in), bottom = 8 (pulled out).
        # The saved position counts from the bottom, so value v sits at (8 - v)/8 of the travel.
        sl = p.vslider(x, 260, 8, 0, int(round((8 - inits[k]) / 8 * 12700)), fn, "empty", rcv=f"$0-dbset{k}")
        m = p.msg(x, 400, f"drawbar {k} $1")
        p.c(sl, 0, m, 0)
        s = p.obj(x, 430, "s $0-in")
        p.c(m, 0, s, 0)
    # Pico 2 controls (ADC inputs and switches): messages to the engine
    p.text(700, 215, f"control block: TUNE +-{TUNE_CENT} cent; vibrato DEPTH and RATE pots (0..1; "
                     f"triangle LFO 3.4 .. 9.5 Hz, +-{VIB_CENT} cent at full depth)", 40)
    for k, (lab, lo, hi, init, msg) in enumerate([("tune", -TUNE_CENT, TUNE_CENT, 0, "tune $1"),
                                                  ("depth", 0, 1, 0.6, "vib depth $1"),
                                                  ("rate", 0, 1, 0.6, "vib rate $1")]):
        x = 700 + 60 * k
        sl = p.vslider(x, 300, lo, hi, int(round((init - lo) / (hi - lo) * 12700)), lab, "empty")
        m = p.msg(x, 450, msg)
        p.c(sl, 0, m, 0)
        sm = p.obj(x, 480, "s $0-in")
        p.c(m, 0, sm, 0)
    p.text(900, 215, "switches (control block)", 20)
    for k, (lab, msg, init) in enumerate([("percussion", "perc on $1", 1), ("vibrato delay", "vib delay $1", 1)]):
        tg = p.toggle(900, 270 + 40 * k, lab, init=init)
        m = p.msg(1100, 270 + 40 * k, msg)
        p.c(tg, 0, m, 0)
        sp = p.obj(1220, 270 + 40 * k, "s $0-in")
        p.c(m, 0, sp, 0)
    p.text(900, 370, "overdrive (preamp/cabinet)", 20)
    dsl = p.vslider(900, 420, 0, 1, 0, "drive", "empty", h=100)
    dm = p.msg(900, 540, "drive $1")
    p.c(dsl, 0, dm, 0)
    dsd = p.obj(900, 570, "s $0-in")
    p.c(dm, 0, dsd, 0)
    # output section
    p.text(400, 380, "output: square / sine mix (sine inverted, as by its waveform buffer), volume. "
                     "2.5 V at the jack = 0 dBFS", 60)
    sel = p.vslider(400, 420, 0, 1, 9900, "sine<->sq", "empty", h=100)
    vol = p.vslider(480, 420, 0, 1, 4950, "volume", "empty", h=100)
    # crossfade: out = square*s - sine*(1-s). The sine waveform buffer is inverting: the sine
    # filter lags each fundamental by 90..210 deg, so the inverted sine adds to the square in
    # the middle of the MIX pot instead of cancelling it.
    msq = p.obj(20, 540, "*~")
    msn = p.obj(140, 540, "*~")
    p.c(eng, 0, msq, 0)
    p.c(eng, 1, msn, 0)
    t1 = p.obj(400, 540, "t f f")
    p.c(sel, 0, t1, 0)
    inv = p.obj(460, 570, "expr $f1-1")
    p.c(t1, 0, inv, 0)
    l1 = p.msg(400, 600, "$1 20")
    l2 = p.msg(460, 600, "$1 20")
    p.c(t1, 1, l1, 0)
    p.c(inv, 0, l2, 0)
    ln1 = p.obj(400, 630, "line~")
    ln2 = p.obj(460, 630, "line~")
    p.c(l1, 0, ln1, 0); p.c(l2, 0, ln2, 0)
    p.c(ln1, 0, msq, 1); p.c(ln2, 0, msn, 1)
    ad = p.obj(20, 580, "+~")
    p.c(msq, 0, ad, 0); p.c(msn, 0, ad, 1)
    sc = p.obj(20, 610, f"*~ {1/FULL_SCALE}")
    p.c(ad, 0, sc, 0)
    vm = p.msg(560, 540, "$1 30")
    p.c(vol, 0, vm, 0)
    vl = p.obj(560, 570, "line~")
    p.c(vm, 0, vl, 0)
    vv = p.obj(20, 640, "*~")
    p.c(sc, 0, vv, 0); p.c(vl, 0, vv, 1)
    dac = p.obj(20, 680, "dac~")
    p.c(vv, 0, dac, 0); p.c(vv, 0, dac, 1)
    p.save("organ.pd")


# ------------------------------------------------------------- test harness
def test_patch(sc, preroll=0.2, rfsum=None):
    """sim/plugdata/test_<scenario>.pd (abstractions must be in the same folder; [declare] did not
    resolve them in plugdata 0.9.3): replays an LTspice scenario through organ_engine and
    records 8 float channels (master square, master sine, card 3..8 square) to <scenario>_pd.wav."""
    import json  # noqa
    name = sc["name"]
    p = Patch(900, 500)
    p.text(20, 10, f"Test: replays scenario '{name}' (sim/tools/scenarios.json) and records "
                   f"{name}_pd.wav: ch1 master square, ch2 master sine, ch3..8 card 3..8 square (V). "
                   f"Generated by gen_plugdata.py.", 100)
    lb = p.obj(20, 90, "loadbang")
    dsp = p.msg(20, 120, "; pd dsp 1")
    p.c(lb, 0, dsp, 0)
    ev = []   # (t, receiver, message)
    for t, d in sc["drawbars"]:
        for k, f in enumerate(["16", "8", "4", "223", "2", "135"]):
            ev.append((t, "test-in", f"drawbar {k} {8 * d.get(f, 0.0):g}"))
    vib = sc.get("vibrato", {})
    ev += [(0.0, "test-in", f"perc on {int(bool(sc.get('percussion')))}"),
           (0.0, "test-in", f"vib depth {vib.get('depth', 0):g}"),
           (0.0, "test-in", f"vib rate {vib.get('rate', 0.5):g}"),
           (0.0, "test-in", f"vib delay {int(vib.get('delay', 1))}")]
    for m, a, b in sc["notes"]:
        ev.append((a, "test-in", f"key {m} 100"))
        ev.append((b, "test-in", f"key {m} 0"))
    tstop = float(str(sc["tstop"]).replace("m", "e-3"))
    ev.append((0.0, "test-rec", f"open -bytes 4 test/{name}_pd.wav"))
    ev.append((0.0, "test-rec", "start"))
    ev.append((tstop, "test-rec", "stop"))
    ev.append((tstop + 0.1, "pd", "quit"))
    ev = sorted((t + preroll, r, m) for t, r, m in ev)
    items, last = ["clear"], 0.0
    for t, r, m in ev:
        items.append(f"add {1000 * (t - last):.3f} {r} {m}")
        last = t
    items += ["tempo 1", "bang"]
    q_msg = p.msg(200, 90, ", ".join(items), 80)
    dl = p.obj(20, 160, "delay 300")
    p.c(lb, 0, dl, 0)
    p.c(dl, 0, q_msg, 0)
    q = p.obj(20, 300, "qlist")
    p.c(q_msg, 0, q, 0)
    ri = p.obj(20, 340, "r test-in")
    eng = p.obj(20, 370, "organ_engine" + (f" {rfsum:.0f}" if rfsum else ""), 30)
    p.c(ri, 0, eng, 0)
    so = p.obj(400, 400, "snake~ out 6", 30)
    p.c(eng, 2, so, 0)
    w = p.obj(20, 450, "writesf~ 8", 60)
    p.c(eng, 4, w, 0)          # master square before the overdrive
    p.c(eng, 5, w, 1)          # master sine before the overdrive
    for k in range(6):
        p.c(so, k, w, 2 + k)
    rr = p.obj(600, 340, "r test-rec")
    p.c(rr, 0, w, 0)
    (OUT / "test").mkdir(exist_ok=True)
    txt = "\n".join(p.lines + p.conns) + "\n"
    (OUT / f"test_{name}.pd").write_text(txt, encoding="utf-8")


def test_overdrive():
    """test_overdrive.pd: 1 kHz sine at 0.1/0.3/1.0 V into od_stage~ at DRIVE 0..1 (15 channels),
    the same cases as LTspice tb09 -> test/overdrive_pd.wav"""
    p = Patch()
    p.text(20, 300, "Test: od_stage~ with a 1 kHz sine, A = 0.1/0.3/1.0 V, DRIVE = 0/0.25/0.5/0.75/1 "
                    "(LTspice tb09 cases), 15 channels -> test/overdrive_pd.wav", 60)
    lb = p.obj(20, 20, "loadbang")
    dsp = p.msg(20, 50, "; pd dsp 1")
    p.c(lb, 0, dsp, 0)
    op = p.msg(20, 80, "open -bytes 4 test/overdrive_pd.wav, start")
    p.c(lb, 0, op, 0)
    dl = p.obj(200, 80, "delay 3000")
    p.c(lb, 0, dl, 0)
    st = p.msg(200, 110, "stop")
    p.c(dl, 0, st, 0)
    w = p.obj(20, 700, "writesf~ 15")
    p.c(op, 0, w, 0)
    p.c(st, 0, w, 0)
    osc = p.obj(300, 20, "osc~ 1000")
    k = 0
    for a in (0.1, 0.3, 1.0):
        for d in (0, 0.25, 0.5, 0.75, 1):
            x = 60 + 70 * k
            m = p.obj(x, 150, f"*~ {a}")
            p.c(osc, 0, m, 0)
            od = p.obj(x, 200, "od_stage~")
            p.c(m, 0, od, 0)
            dm = p.msg(x, 170, f"{d}")
            p.c(lb, 0, dm, 0)
            p.c(dm, 0, od, 1)
            p.c(od, 0, w, k)
            k += 1
    (OUT / "test").mkdir(exist_ok=True)
    (OUT / "test_overdrive.pd").write_text("\n".join(p.lines + p.conns) + "\n", encoding="utf-8")


def test_features():
    """test_features.pd: delayed vibrato and single-trigger percussion through organ_engine.
    0.0 s: 8' only, full vibrato DEPTH at RATE 1 (9.5 Hz) with delay, percussion off; key C4 0.1-1.1 s
    and 1.4-2.4 s (the second press 300 ms after the release: E has recharged).
    2.5 s: vibrato off, percussion on; key C3 2.6-3.4 s, legato E3 2.9-3.4 s, C3 again 3.6-3.9 s.
    Records: ch1 master sine (before the overdrive), ch2 card-4 square output -> test/features_pd.wav"""
    p = Patch(900, 500)
    p.text(20, 10, "Test: delayed vibrato (key C4 held twice) and single-trigger percussion (C3, legato E3, "
                   "C3 again) through organ_engine -> test/features_pd.wav (ch1 master sine, ch2 card 4 square)", 100)
    lb = p.obj(20, 90, "loadbang")
    dsp = p.msg(20, 120, "; pd dsp 1")
    p.c(lb, 0, dsp, 0)
    ev = [(0.0, "test-in", f"drawbar {k} {8 if k == 1 else 0}") for k in range(6)]
    ev += [(0.0, "test-in", "vib depth 1"), (0.0, "test-in", "vib rate 1"), (0.0, "test-in", "vib delay 1"),
           (0.0, "test-in", "perc on 0"), (0.0, "test-rec", "open -bytes 4 test/features_pd.wav"),
           (0.0, "test-rec", "start"),
           (0.1, "test-in", "key 60 100"), (1.1, "test-in", "key 60 0"),
           (1.4, "test-in", "key 60 100"), (2.4, "test-in", "key 60 0"),
           (2.5, "test-in", "vib depth 0"), (2.5, "test-in", "perc on 1"),
           (2.6, "test-in", "key 48 100"), (2.9, "test-in", "key 52 100"),
           (3.4, "test-in", "key 48 0"), (3.4, "test-in", "key 52 0"),
           (3.6, "test-in", "key 48 100"), (3.9, "test-in", "key 48 0"),
           (4.0, "test-rec", "stop")]
    ev = sorted((t + 0.2, r, m) for t, r, m in ev)
    items, last = ["clear"], 0.0
    for t, r, m in ev:
        items.append(f"add {1000 * (t - last):.3f} {r} {m}")
        last = t
    items += ["tempo 1", "bang"]
    q_msg = p.msg(200, 90, ", ".join(items), 80)
    dl = p.obj(20, 160, "delay 300")
    p.c(lb, 0, dl, 0)
    p.c(dl, 0, q_msg, 0)
    q = p.obj(20, 300, "qlist")
    p.c(q_msg, 0, q, 0)
    ri = p.obj(20, 340, "r test-in")
    eng = p.obj(20, 370, "organ_engine", 30)
    p.c(ri, 0, eng, 0)
    so = p.obj(400, 400, "snake~ out 6", 30)
    p.c(eng, 2, so, 0)
    w = p.obj(20, 450, "writesf~ 2", 60)
    p.c(eng, 5, w, 0)
    p.c(so, 2, w, 1)
    rr = p.obj(600, 340, "r test-rec")
    p.c(rr, 0, w, 0)
    (OUT / f"test_features.pd").write_text("\n".join(p.lines + p.conns) + "\n", encoding="utf-8")


def all_tests(rfsum=None):
    import json
    scs = json.loads((ROOT / "sim" / "tools" / "scenarios.json").read_text())
    for sc in scs:
        if not sc["name"].startswith("sys01_each_key"):
            test_patch(sc, rfsum=rfsum)
    test_overdrive()
    test_features()


if __name__ == "__main__":
    import sys
    rfsum = float(sys.argv[1]) if len(sys.argv) > 1 else RFSUM
    blsquare(); tos(); keyline(); sk_lowpass(); ctl_block(); overdrive(); octave_card(); engine(rfsum); main_patch()
    all_tests()
    print("wrote", OUT)

