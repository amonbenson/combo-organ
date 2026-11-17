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
# Percussion (prototype): a decaying voltage A*exp(-t/tau) added to the 4' or 2 2/3' drawbar bus,
# triggered when the first key goes down after all keys were up (single trigger).
PERC_A_NORMAL, PERC_A_SOFT = 8.0, 4.5      # V added to the bus at the trigger (bus limited to 9.8 V)
PERC_TAU_FAST, PERC_TAU_SLOW = 150.0, 500.0  # ms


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
                   "Inlet: tuning factor (1 = A440; tune and vibrato, like the Pico's ADC inputs). "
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
    """[organ_engine RFSUM] messages in: key <midi> <vel>, drawbar <0..5> <0..8>, tune <factor>.
    Outlets: master square (V), master sine (V), 6-ch card square outputs, 6-ch card sine outputs."""
    p = Patch(2300, 1000)
    p.text(20, 10, "organ_engine: the whole instrument. Messages: [key <midi> <velocity>( "
                   "[drawbar <0..5> <0..8>( (16' 8' 4' 2 2/3' 2' 1 3/5') [tune <factor>( "
                   "[perc on|harm|soft|fast <0/1>( (harm 0 = 2nd/4', 1 = 3rd/2 2/3'). "
                   "Argument: master summer feedback resistor in ohm (default "
                   f"{rfsum_default:.0f}). Signal outlets in volts at the master output jacks.", 150)
    inl = p.obj(20, 80, "inlet")
    rt = p.obj(20, 110, "route key drawbar tune perc", 40)
    p.c(inl, 0, rt, 0)
    ks = p.obj(20, 140, "s $0-keys")
    p.c(rt, 0, ks, 0)
    # tune -> tos
    tos_ = p.obj(500, 180, "tos~")
    p.c(rt, 2, tos_, 0)
    # percussion (prototype, see sim/plugdata/README.md)
    p.text(1600, 60, "percussion: single-trigger envelope A exp(-t/tau) added to the 4' (2nd harmonic) or "
                    "2 2/3' (3rd harmonic) drawbar bus. Hardware idea: diode-OR of the 25 key lines -> "
                    "comparator -> envelope capacitor -> summing input of the drawbar buffer.", 70)
    pr = p.obj(1600, 140, "route on harm soft fast", 30)
    p.c(rt, 3, pr, 0)
    ppk = p.obj(1600, 230, "pack 0 1 0 1", 20)
    for k in range(4):
        tb = p.obj(1600 + 70 * k, 180, "t b f")
        p.c(pr, k, tb, 0)
        p.c(tb, 1, ppk, k)
        p.c(tb, 0, ppk, 0)
    pex = p.obj(1600, 260, f"expr $f1*if($f3, {PERC_A_SOFT}, {PERC_A_NORMAL}); if($f4, {PERC_TAU_FAST}, {PERC_TAU_SLOW}); 1-$f2; $f2", 40)
    p.c(ppk, 0, pex, 0)
    # single trigger: count held keys (only C3..C5), trigger on 0 -> 1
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
    sl1 = p.obj(1950, 440, "sel 1")
    p.c(ch, 0, sl1, 0)
    trig = p.msg(1950, 470, "0, 1e+09 1e+09")
    p.c(sl1, 0, trig, 0)
    lbp = p.obj(2100, 440, "loadbang")
    big = p.msg(2100, 470, "1e+09")
    p.c(lbp, 0, big, 0)
    vl = p.obj(1950, 500, "vline~")
    p.c(trig, 0, vl, 0)
    p.c(big, 0, vl, 0)
    penv = p.obj(1950, 530, "expr~ $f2*exp(-$v1/$f3)", 25)
    p.c(vl, 0, penv, 0)
    p.c(pex, 0, penv, 1)
    p.c(pex, 1, penv, 2)
    p2 = p.obj(1950, 560, "*~ 0")
    p3 = p.obj(2030, 560, "*~ 0")
    p.c(penv, 0, p2, 0); p.c(penv, 0, p3, 0)
    p.c(pex, 2, p2, 1); p.c(pex, 3, p3, 1)
    p.text(2120, 560, "-> 4' bus / 2 2/3' bus")
    # drawbars
    dbr = p.obj(240, 140, "route 0 1 2 3 4 5", 40)
    p.c(rt, 1, dbr, 0)
    p.text(240, 170, "drawbar: pot 2.4k/10k/2.4k from 12 V, NE5532 follower (limit 9.8 V), 2 ms smoothing; "
                     "+ percussion on 4' / 2 2/3'; crosspoint current I_D (mA) with the soft diode knee "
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
        if k in (2, 3):
            ad = p.obj(x, 320, "+~")
            p.c(ln, 0, ad, 0)
            p.c(p2 if k == 2 else p3, 0, ad, 1)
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
    outs = []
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
        o = p.obj(x, 990, "outlet~")
        p.c(hp, 0, o, 0)
        p.text(x + 120, 960, f"master {label} output (V)")
        outs.append(sn)
    o3 = p.obj(1300, 990, "outlet~")
    o4 = p.obj(1400, 990, "outlet~")
    p.c(outs[0], 0, o3, 0)
    p.c(outs[1], 0, o4, 0)
    p.text(1300, 960, "6-ch card outputs (square / sine)", 30)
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
    # TOS tune and vibrato (Pico 2 ADC inputs): factor = 2^(tune/1200) * (1 + depth * sin(2 pi rate t)),
    # recomputed every 1 ms like the firmware (linear vibrato)
    p.text(700, 215, "TOS (Pico 2): tune +-50 cent, linear vibrato depth (%) and rate (Hz), updated every 1 ms", 40)
    tune = p.vslider(700, 300, -50, 50, 6350, "tune", "empty")
    depth = p.vslider(760, 300, 0, 1, 0, "vib %", "empty")
    rate = p.vslider(820, 300, 3, 9, int(round((6.5 - 3) / 6 * 12700)), "rate", "empty")
    met = p.obj(700, 450, "metro 1")
    p.c(lb, 0, met, 0)
    ph = p.obj(700, 480, "f")
    p.c(met, 0, ph, 0)
    tph = p.obj(700, 510, "t f f")
    p.c(ph, 0, tph, 0)
    inc = p.obj(780, 510, "+")
    p.c(tph, 1, inc, 0)
    rs = p.obj(860, 450, "/ 1000")
    p.c(rate, 0, rs, 0)
    p.c(rs, 0, inc, 1)
    wr = p.obj(780, 540, "wrap")
    p.c(inc, 0, wr, 0)
    p.c(wr, 0, ph, 1)
    ex = p.obj(700, 580, "expr pow(2, $f2/1200) * (1 + $f3/100 * sin(6.28318531*$f1))", 40)
    p.c(tph, 0, ex, 0)
    p.c(tune, 0, ex, 1)
    p.c(depth, 0, ex, 2)
    tm = p.msg(700, 640, "tune $1")
    p.c(ex, 0, tm, 0)
    st = p.obj(700, 670, "s $0-in")
    p.c(tm, 0, st, 0)
    # percussion (prototype)
    p.text(900, 215, "percussion (single trigger, like a Hammond)", 20)
    for k, (lab, key, init) in enumerate([("perc on", "on", 1), ("3rd (2 2/3') / 2nd (4')", "harm", 1),
                                         ("soft", "soft", 0), ("fast", "fast", 1)]):
        tg = p.toggle(900, 270 + 40 * k, lab, init=init)
        m = p.msg(1100, 270 + 40 * k, f"perc {key} $1")
        p.c(tg, 0, m, 0)
        sp = p.obj(1220, 270 + 40 * k, "s $0-in")
        p.c(m, 0, sp, 0)
    # output section
    p.text(400, 380, "output: square / sine mix, volume. 2.5 V at the jack = 0 dBFS", 60)
    sel = p.vslider(400, 420, 0, 1, 9900, "sine<->sq", "empty", h=100)
    vol = p.vslider(480, 420, 0, 1, 4950, "volume", "empty", h=100)
    # crossfade: out = sine*(1-s) + square*s
    msq = p.obj(20, 540, "*~")
    msn = p.obj(140, 540, "*~")
    p.c(eng, 0, msq, 0)
    p.c(eng, 1, msn, 0)
    t1 = p.obj(400, 540, "t f f")
    p.c(sel, 0, t1, 0)
    inv = p.obj(460, 570, "expr 1-$f1")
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
    p.c(eng, 0, w, 0)
    p.c(eng, 1, w, 1)
    for k in range(6):
        p.c(so, k, w, 2 + k)
    rr = p.obj(600, 340, "r test-rec")
    p.c(rr, 0, w, 0)
    (OUT / "test").mkdir(exist_ok=True)
    txt = "\n".join(p.lines + p.conns) + "\n"
    (OUT / f"test_{name}.pd").write_text(txt, encoding="utf-8")


def all_tests(rfsum=None):
    import json
    scs = json.loads((ROOT / "sim" / "tools" / "scenarios.json").read_text())
    for sc in scs:
        if not sc["name"].startswith("sys01_each_key"):
            test_patch(sc, rfsum=rfsum)


if __name__ == "__main__":
    import sys
    rfsum = float(sys.argv[1]) if len(sys.argv) > 1 else RFSUM
    blsquare(); tos(); keyline(); sk_lowpass(); octave_card(); engine(rfsum); main_patch()
    all_tests()
    print("wrote", OUT)

