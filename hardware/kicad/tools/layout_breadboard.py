"""Layout of the breadboard prototype's sheets (hardware/kicad/organ), written with kisch.

Run from the repository root:  python hardware/kicad/tools/layout_breadboard.py [sheet ...]
Each function lays out one sheet file. Part values, footprints and fields are read from the
current sheet file, so editing a value in KiCad and running this script keeps the value; new
parts are created here. All coordinates are in grid units of 2.54 mm (u); half units put a
two-pin part's pins on the grid when its body is centred between them.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import kisch  # noqa: E402
from kisch import place  # noqa: E402

FOLDER = Path(__file__).resolve().parents[1] / "organ"
ROOT_UUID = "d1815f90-a194-5f1e-a35c-3f210bd63ad4"
SHEET_UUIDS = {
    "power": "3b238ad2-16a2-523d-a338-1ab77c9af79a",
    "tone_generator": "d3138749-e06d-5ad8-8c7a-15bc2daae341",
    "drawbar_8": "f3eef3e6-1b19-55ec-a15d-3f4df9b51a54",
    "drawbar_4": "b9408d66-9e62-56c3-82be-60168754065c",
    "key_c4": "faaf808d-8837-5597-b1fb-43c3defb4c6a",
    "key_c5": "b14d2f39-6d2f-5cca-9d52-315ca2d07df6",
    "crosspoints": "13ebc4ba-0e57-5c37-a2b7-2ec6332761d2",
    "master_output": "cc399997-694a-5a8f-8a5e-6e8f540f23c8",
    "dummy_loads": "48370c34-96f9-5c19-8c38-35d248913933",
    "control_prototype": "3a27a515-196e-5563-8c7c-a2ca2fb3f09e",
    "sine_path": "5b3c1d2e-7a4f-5e60-9b1c-2d3e4f5a6b7c",
}
U = 2.54


def u(x, y):
    return (round(x * U, 4), round(y * U, 4))


def path(name):
    return f"/{ROOT_UUID}/{SHEET_UUIDS[name]}"


def new_sheet(library, file_name, title, comment, page, instance="", paths=None):
    return kisch.Sheet(library, file_name, title, comment, page, paths or [(path(instance), None)])


# --------------------------------------------------------------------------------------------
# Sheet 11: control block prototype
# --------------------------------------------------------------------------------------------

def control_prototype(library):
    old = kisch.read_parts(FOLDER / "control_prototype.kicad_sch")
    s = new_sheet(library, "control_prototype.kicad_sch", "Control block prototype (revision 5)",
                  "Master card block (one TL074 + one NPN); breadboard: optional, build separately",
                  11, "control_prototype")

    # ---- any-key detector (top left) ------------------------------------------------------
    s.title_text("Any-key detector", u(8, 10))
    d1 = place(s, old["D1101"], u(14, 27), 180)
    d2 = place(s, old["D1102"], u(14, 30), 180)
    s.hlabel("KEY_C4", u(10, 27), 180)
    s.wire(u(10, 27), d1.pin(2))
    s.hlabel("KEY_C5", u(10, 30), 180)
    s.wire(u(10, 30), d2.pin(2))
    u6a = place(s, old["U6A"], u(30, 20))
    # ANY: both cathodes, the comparator's - input and the 100k to -12V
    s.wire(d1.pin(1), u(25, 27))
    s.wire(d2.pin(1), u(25, 30))
    r1101 = place(s, old["R1101"], u(25, 33.5))
    s.wire(u6a.pin(2), u(25, 21), u(25, 27), u(25, 30), r1101.pin(1))
    s.power("-12V", r1101.pin(2))
    # threshold divider with hysteresis
    r1102 = place(s, old["R1102"], u(22, 15.5))
    s.power("+12V", r1102.pin(1))
    r1103 = place(s, old["R1103"], u(22, 22.5))
    s.wire(r1102.pin(2), u(22, 17), u(22, 19), r1103.pin(1))
    s.wire(u(22, 19), u6a.pin(3))
    s.power("GND", r1103.pin(2))
    r1104 = place(s, old["R1104"], u(28.5, 17), 270)
    s.wire(u(22, 17), r1104.pin(2))
    s.wire(r1104.pin(1), u(35, 17), u(35, 20))
    s.wire(u6a.pin(1), u(35, 20))

    # ---- first-key envelope and percussion (top right) --------------------------------------
    s.title_text("First-key envelope and percussion", u(40, 10))
    r1105 = place(s, old["R1105"], u(39.5, 20), 90)
    s.wire(u(35, 20), r1105.pin(1))
    d3 = place(s, old["D1103"], u(45, 20), 180)
    s.wire(r1105.pin(2), d3.pin(2))
    c1101 = place(s, old["C1101"], u(50, 24.5))
    r1106 = place(s, old["R1106"], u(55, 24.5))
    s.wire(d3.pin(1), u(50, 20), u(55, 20), u(60, 20))
    s.wire(u(50, 20), c1101.pin(1))
    s.wire(u(55, 20), r1106.pin(1))
    s.power("GND", c1101.pin(2))
    s.power("GND", r1106.pin(2))
    jp1101 = place(s, old["JP1101"], u(62, 20))
    s.wire(u(60, 20), jp1101.pin(1))
    s.wire(jp1101.pin(3), u(66, 20), u(66, 21))
    s.power("GND", u(66, 21))
    u6b = place(s, old["U6B"], u(71, 26))
    s.wire(jp1101.pin(2), u(62, 25), u6b.pin(5))
    s.wire(u6b.pin(6), u(66, 27), u(66, 30), u(75, 30), u(75, 26))
    s.wire(u6b.pin(7), u(75, 26), u(78, 26))
    jp1103 = place(s, old["JP1103"], u(80, 26), 0, "y")
    s.wire(u(78, 26), jp1103.pin(3))
    s.wire(jp1103.pin(1), u(84, 26), u(84, 27))
    s.power("GND", u(84, 27))
    s.wire(jp1103.pin(2), u(80, 31), u(88, 31))
    s.hlabel("DB4_POT_LOW", u(88, 31), 0, "output")
    # E continues to the vibrato delay (a separate block) through a label
    s.label("E", u(57.5, 20), 90)

    # ---- vibrato LFO (bottom left) ------------------------------------------------------------
    s.title_text("Vibrato LFO", u(8, 38))
    u6c = place(s, old["U6C"], u(22, 48), 0, "x")
    c1102 = place(s, old["C1102"], u(22, 43), 90)
    s.wire(u6c.pin(9), u(17, 47), u(17, 43), c1102.pin(1))
    s.wire(c1102.pin(2), u(27, 43), u(27, 48))
    s.wire(u6c.pin(8), u(27, 48), u(29, 48))
    s.wire(u6c.pin(10), u(18, 49), u(18, 50))
    s.power("GND", u(18, 50))
    r1108 = place(s, old["R1108"], u(30.5, 48), 90)
    u6d = place(s, old["U6D"], u(38, 48))
    s.wire(r1108.pin(2), u(33, 48), u(33, 47), u6d.pin(12))
    r1109 = place(s, old["R1109"], u(37, 44), 90)
    s.wire(u(33, 47), u(33, 44), r1109.pin(1))
    s.wire(r1109.pin(2), u(43, 44), u(43, 48))
    s.wire(u6d.pin(14), u(43, 48), u(43, 55))
    s.wire(u6d.pin(13), u(34, 49), u(34, 50))
    s.power("GND", u(34, 50))
    # RATE: Q -> 56k -> rheostat -> integrator input
    r1107 = place(s, old["R1107"], u(26.5, 55), 270)
    s.wire(u(43, 55), r1107.pin(1))
    rv1101 = place(s, old["RV1101"], u(20.5, 55), 270)
    s.wire(r1107.pin(2), rv1101.pin(1))
    s.wire(u(17, 47), u(17, 55), rv1101.pin(3))
    s.wire(rv1101.pin(2), u(20.5, 57), u(18, 57), u(18, 55))

    # ---- depth and vibrato delay ----------------------------------------------------------------
    s.title_text("Depth and vibrato delay", u(46, 38))
    rv1102 = place(s, old["RV1102"], u(50, 44.5))
    s.wire(u(27, 43), u(27, 40), u(50, 40), rv1102.pin(1))
    s.power("GND", rv1102.pin(3))
    r1110 = place(s, old["R1110"], u(56, 44.5), 90)
    s.wire(rv1102.pin(2), r1110.pin(1))
    s.wire(r1110.pin(2), u(62, 44.5), u(65, 44.5))
    q1101 = place(s, old["Q1101"], u(61, 53))
    s.wire(u(62, 44.5), q1101.pin(3))
    s.power("GND", q1101.pin(1))
    jp1102 = place(s, old["JP1102"], u(55, 53), 180)
    s.wire(jp1102.pin(1), q1101.pin(2))
    s.wire(jp1102.pin(3), u(52, 53), u(52, 54))
    s.power("GND", u(52, 54))
    r1111 = place(s, old["R1111"], u(55, 49))
    s.wire(r1111.pin(2), jp1102.pin(2))
    s.label("E", r1111.pin(1), 90)

    # ---- tune and pitch CV ----------------------------------------------------------------------
    s.title_text("Tune and pitch CV", u(75, 38))
    c1103 = place(s, old["C1103"], u(66.5, 44.5), 90)
    s.wire(u(65, 44.5), c1103.pin(1))
    s.wire(c1103.pin(2), u(72, 44.5))
    r1112 = place(s, old["R1112"], u(84, 42.5))
    s.power("+3V3", r1112.pin(1))
    rv1103 = place(s, old["RV1103"], u(84, 47), 0, "y")
    s.wire(r1112.pin(2), rv1103.pin(1))
    r1113 = place(s, old["R1113"], u(84, 52))
    s.wire(rv1103.pin(3), r1113.pin(1))
    s.power("GND", r1113.pin(2))
    r1114 = place(s, old["R1114"], u(78, 47), 270)
    s.wire(rv1103.pin(2), r1114.pin(1))
    s.wire(r1114.pin(2), u(72, 47))
    c1104 = place(s, old["C1104"], u(72, 51))
    s.wire(u(72, 42), u(72, 44.5), u(72, 47), c1104.pin(1))
    s.power("GND", c1104.pin(2))
    s.hlabel("PITCH_CV", u(72, 42), 90, "output")

    # ---- supply ------------------------------------------------------------------------------
    s.title_text("Supply", u(8, 61))
    u6e = place(s, old["U6E"], u(12, 68))
    s.power("+12V", u6e.pin(4))
    s.power("-12V", u6e.pin(11))
    c1105 = place(s, old["C1105"], u(24, 66.5))
    c1106 = place(s, old["C1106"], u(24, 71.5))
    s.power("+12V", c1105.pin(1))
    s.wire(c1105.pin(2), u(24, 69), c1106.pin(1))
    s.wire(u(24, 69), u(21, 69), u(21, 70))
    s.power("GND", u(21, 70))
    s.power("-12V", c1106.pin(2))

    s.text(
        "Revision 5 control block (LTspice tb08: any-key, envelope, percussion; tb13: LFO,\n"
        "vibrato delay, pitch CV): one TL074 and one NPN. Build it after the rest of the breadboard runs.\n"
        "ANYN: +10.5 V while no key sounds, -10.5 V while a key sounds (threshold 3 V).\n"
        "E: about 9.4 V while no key sounds; the first key lets it decay (tau 150 ms, R1106 C1101).\n"
        "P follows E (PERC on) and lifts the bottom of the 4' drawbar pot (the 2 2/3' in the organ).\n"
        "VIB DELAY: E holds Q1101 on, shunting the LFO, for about 0.3 s after the first key.\n"
        "LFO 3.4 - 9.5 Hz (RATE), triangle +/-4.9 V; DEPTH up to +/-17 cent (1 uF film into N).\n"
        "Pitch CV: (V / 3.3 V - 0.5) x 150 cent in the firmware; TUNE +/-50 cent.\n"
        "JP1101 PERC: 1-2 on, 2-3 off. JP1102 VIB DELAY: 1-2 on, 2-3 vibrato always.\n"
        "JP1103 PERC BUS: 1-2 = 4' pot bottom at GND (fit this without the control block),\n"
        "2-3 = percussion. Tone generator JP301: 1-2 fixed pitch CV, 2-3 this sheet's PITCH_CV.\n"
        "Bench test: firmware program pitch_cv_monitor logs the pitch CV in volts and cents.",
        u(28, 60))
    return s



# --------------------------------------------------------------------------------------------
# Sheet 3: tone generator (Pico and level shifters)
# --------------------------------------------------------------------------------------------

def tone_generator(library):
    old = kisch.read_parts(FOLDER / "tone_generator.kicad_sch")
    s = new_sheet(library, "tone_generator.kicad_sch", "Tone generator (Pico) and level shifters",
                  "Breadboard substitute for the CD40109 level shifters and the CD4013 dividers",
                  3, "tone_generator")
    s.title_text("Tone generator (breadboard)", u(8, 10))

    # Pico: GPIO16-20 on the right, power on top, GND below
    pico = place(s, old["A301"], u(24, 42))
    s.power("+5V", pico.pin(39))
    s.power("+3V3", pico.pin(36))
    s.no_connect(pico.pin(40))
    s.power("GND", pico.pin(3))
    for number in (30, 37, 1, 2, 4, 5, 6, 7, 9, 10, 11, 12, 14, 15, 16, 17, 19, 20, 27, 29, 35, 32, 34, 33):
        s.no_connect(pico.pin(number))

    # threshold VTH = 1.65 V for all comparators: a rail that crosses the GPIO lines
    r301 = place(s, old["R301"], u(52, 13.5))
    r302 = place(s, old["R302"], u(52, 18.5))
    s.power("+3V3", r301.pin(1))
    s.wire(r301.pin(2), r302.pin(1))
    s.power("GND", r302.pin(2))
    s.wire(u(52, 16), u(56, 16))

    shifters = [("U1A", "R303", "D301", "SQ_C4", 21, 40),
                ("U1B", "R304", "D302", "SQ_C5", 22, 42),
                ("U1C", "R305", "D303", "SQ_C6", 24, 44),
                ("U1D", "R306", "D304", "SQ_D1", 25, 48),
                ("U2A", "R307", "D305", "SQ_D2", 26, 46)]
    rail_bottom = None
    for row, (unit, resistor, diode, net, gpio, jog_x) in enumerate(shifters):
        y = 24 + 7 * row
        amp = place(s, old[unit], u(62, y))
        plus, minus, out = [amp.pin(n) for n in {"A": (3, 2, 1), "B": (5, 6, 7), "C": (10, 9, 8),
                                                  "D": (12, 13, 14)}[unit[-1]]]
        s.wire(pico.pin(gpio), (jog_x * U, pico.pin(gpio)[1]), (jog_x * U, plus[1]), plus)
        s.wire(minus, (56 * U, minus[1]))
        rail_bottom = minus[1]
        r = place(s, old[resistor], u(68.5, y), 90)
        s.wire(out, r.pin(1))
        d = place(s, old[diode], u(73, y + 2.5), 270)
        s.wire(r.pin(2), u(73, y), u(80, y))
        s.wire(u(73, y), d.pin(1))
        s.power("GND", d.pin(2))
        s.hlabel(net, u(80, y), 0, "output")
    s.wire(u(56, 16), (56 * U, rail_bottom))
    s.text("Dummy tones\n(load test only)", u(86, 46), bold=True)

    # pitch CV for GP26: fixed mid-scale divider or the control block (JP301)
    jp301 = place(s, old["JP301"], u(38, 58), 180)
    s.wire(pico.pin(31), u(38, 47), jp301.pin(2))
    s.wire(jp301.pin(3), u(35, 58))
    s.hlabel("PITCH_CV", u(35, 58), 180, "input")
    r308 = place(s, old["R308"], u(44, 56))
    r309 = place(s, old["R309"], u(44, 60.5))
    c301 = place(s, old["C301"], u(48, 60.5))
    s.power("+3V3", r308.pin(1))
    s.wire(jp301.pin(1), u(44, 58))
    s.wire(r308.pin(2), u(44, 58), r309.pin(1))
    s.wire(u(44, 58), u(48, 58), c301.pin(1))
    s.power("GND", r309.pin(2))
    s.power("GND", c301.pin(2))

    s.text("Pitch CV for GP26 (ADC0): JP301 1-2 = fixed, mid scale of the Pico's 3V3 (untuned);\n"
           "2-3 = PITCH_CV from the control block prototype (sheet 11). Firmware: program breadboard.",
           u(8, 66))
    s.text("The Pico outputs the already divided tones directly (PIO, octaves in phase):\n"
           "GP16 = C4 261.63 Hz, GP17 = C5 523.25 Hz, GP18 = C6 1046.50 Hz,\n"
           "GP19 = dummy tone 1 (C5, in phase), GP20 = dummy tone 2 (G5 783.99 Hz).\n"
           "Each TL074 comparator (threshold 1.65 V) turns the 3.3 V square into a\n"
           "-0.6 / +10.5 V raw square; the 1N4148 clamps the low level and takes the\n"
           "tone current while the square is low (choppers need >= 3.5 V high, <= 1 V low).\n"
           "Dummy-tone shifters use 1.5k: they sink up to -3.4 mA of dummy tone current.",
           u(54, 59))
    return s


# --------------------------------------------------------------------------------------------
# Sheet 2: power entry, decoupling, V_REF
# --------------------------------------------------------------------------------------------

def power(library):
    old = kisch.read_parts(FOLDER / "power.kicad_sch")
    s = new_sheet(library, "power.kicad_sch", "Power entry, decoupling and V_REF",
                  "+/-12 V and +5 V bench supply", 2, "power")

    # ---- power entry: every rail to its own symbol, supplies up, GND and -12V down ----------
    s.title_text("Power entry", u(8, 10))
    j201 = place(s, old["J201"], u(12, 22), 0, "y")
    p1, p2, p3, p4 = (j201.pin(n) for n in (1, 2, 3, 4))
    s.wire(p1, u(24, 21), u(24, 17))
    s.power("+12V", u(24, 17))
    s.flag(u(19, 21))
    s.wire(p2, u(34, 22))
    s.power("GND", u(34, 22))
    s.wire(p3, u(26, 23), u(26, 27), u(33, 27))
    s.power("-12V", u(33, 27))
    s.flag(u(30, 27))
    s.wire(p4, u(18, 24), u(18, 31), u(36, 31), u(36, 29))
    s.power("+5V", u(36, 29))
    s.flag(u(24, 31))
    s.text("J201: 1 = +12 V, 2 = GND, 3 = -12 V, 4 = +5 V (Pico VSYS).\n"
           "GND is driven by the Pico's GND pin (power output), so it has no PWR_FLAG.", u(8, 33))

    # ---- bulk capacitors ---------------------------------------------------------------------
    s.title_text("Bulk", u(8, 40))
    c211 = place(s, old["C211"], u(12, 46.5))
    c212 = place(s, old["C212"], u(12, 51.5))
    s.power("+12V", c211.pin(1))
    s.wire(c211.pin(2), u(12, 49), c212.pin(1))
    s.wire(u(12, 49), u(9, 49), u(9, 50))
    s.power("GND", u(9, 50))
    s.power("-12V", c212.pin(2))
    c213 = place(s, old["C213"], u(22, 46.5))
    s.power("+5V", c213.pin(1))
    s.power("GND", c213.pin(2))

    # ---- decoupling: one column per TL074 --------------------------------------------------
    s.title_text("Decoupling (100n per IC and rail, at the IC)", u(40, 10))
    for index, (unit, top, bottom) in enumerate([("U1E", "C201", "C202"), ("U2E", "C203", "C204"),
                                                  ("U3E", "C205", "C206"), ("U4E", "C207", "C208"),
                                                  ("U5E", "C209", "C210")]):
        xc = 42 + 14 * index
        amp = place(s, old[unit], u(xc + 6, 26))
        c_top = place(s, old[top], u(xc, 21.5))
        c_bottom = place(s, old[bottom], u(xc, 30.5))
        s.wire(u(xc, 17), c_top.pin(1))
        s.wire(u(xc, 17), u(xc + 5, 17), amp.pin(4))
        s.power("+12V", u(xc, 17))
        s.wire(c_top.pin(2), u(xc, 26), c_bottom.pin(1))
        s.wire(u(xc, 26), u(xc - 3, 26), u(xc - 3, 27))
        s.power("GND", u(xc - 3, 27))
        s.wire(c_bottom.pin(2), u(xc, 35))
        s.wire(amp.pin(11), u(xc + 5, 35), u(xc, 35))
        s.power("-12V", u(xc, 35))

    # ---- V_REF ---------------------------------------------------------------------------------
    s.title_text("Reference voltage V_REF = 2.45 V", u(40, 42))
    r201 = place(s, old["R201"], u(44, 50.5))
    r202 = place(s, old["R202"], u(44, 57.5))
    c214 = place(s, old["C214"], u(49, 57.5))
    s.power("+12V", r201.pin(1))
    s.wire(r201.pin(2), u(44, 54), r202.pin(1))
    s.power("GND", r202.pin(2))
    s.wire(u(44, 54), u(49, 54), c214.pin(1))
    s.power("GND", c214.pin(2))
    u2d = place(s, old["U2D"], u(60, 55))
    s.wire(u(49, 54), u2d.pin(12))
    s.wire(u2d.pin(13), u(55, 56), u(55, 59), u(65, 59), u(65, 55))
    s.wire(u2d.pin(14), u(65, 55), u(68, 55))
    s.glabel("VREF", u(68, 55), 0, "output")
    return s


# --------------------------------------------------------------------------------------------
# Sheet 8: crosspoints, choppers and mixer
# --------------------------------------------------------------------------------------------

def crosspoints(library):
    old = kisch.read_parts(FOLDER / "crosspoints.kicad_sch")
    s = new_sheet(library, "crosspoints.kicad_sch", "Crosspoints, choppers and mixer",
                  "Octave-card core: 4 crosspoints, 3 choppers, one mixer", 8, "crosspoints")
    s.title_text("Crosspoints, choppers and mixer", u(8, 8))

    # crosspoint columns: drawbar bus -> R_A -> Y -> R_B -> D_F -> tone node; D_C: Y -> key line
    columns = [("DB_8", "KEY_C4", "R801", "R802", "D801", "D802", "key C4, 8'"),
               ("DB_4", "KEY_C4", "R803", "R804", "D803", "D804", "key C4, 4'"),
               ("DB_8", "KEY_C5", "R805", "R806", "D805", "D806", "key C5, 8'"),
               ("DB_4", "KEY_C5", "R807", "R808", "D807", "D808", "key C5, 4'")]
    bottoms = []
    for index, (bus, key, ra, rb, dc, df, caption) in enumerate(columns):
        x = 18 + 12 * index
        s.hlabel(bus, u(x, 14), 90)
        r_a = place(s, old[ra], u(x, 18.5), side="left")
        s.wire(u(x, 14), r_a.pin(1))
        d_c = place(s, old[dc], u(x + 4, 22), 180)
        r_b = place(s, old[rb], u(x, 25.5), side="left")
        s.wire(r_a.pin(2), u(x, 22), r_b.pin(1))
        s.wire(u(x, 22), d_c.pin(2))
        s.wire(d_c.pin(1), u(x + 7, 22))
        s.hlabel(key, u(x + 7, 22), 0)
        d_f = place(s, old[df], u(x, 29.5), 90, side="left")
        s.wire(r_b.pin(2), d_f.pin(2))
        bottoms.append(d_f.pin(1))
        s.text("Crosspoint\n" + caption, u(x + 1, 30.5), size=1.0)

    # tone nodes to the choppers
    s.wire(bottoms[0], u(18, 44))
    s.wire(bottoms[1], u(30, 37), u(42, 37), bottoms[2])
    s.wire(u(36, 37), u(36, 44))
    s.wire(u(42, 37), u(46, 37))
    s.hlabel("L_C5", u(46, 37), 0, "bidirectional")
    s.wire(bottoms[3], u(54, 44))

    # choppers: raw square -> D_S -> tone node; C_L to GND; D_O -> MIX
    for x, net, ds, do, cl in [(18, "SQ_C4", "D811", "D812", "C801"), (36, "SQ_C5", "D813", "D814", "C802"),
                               (54, "SQ_C6", "D815", "D816", "C803")]:
        d_s = place(s, old[ds], u(x - 4, 44))
        s.wire(d_s.pin(2), u(x, 44))
        s.wire(d_s.pin(1), u(x - 7, 44))
        s.hlabel(net, u(x - 7, 44), 180)
        c_l = place(s, old[cl], u(x + 4, 47.5))
        s.wire(u(x, 44), u(x + 4, 44), c_l.pin(1))
        s.power("GND", c_l.pin(2))
        d_o = place(s, old[do], u(x, 49.5), 90, side="left")
        s.wire(u(x, 44), d_o.pin(2))
        s.wire(d_o.pin(1), u(x, 54))

    # mixer: inverting summer at V_REF
    u5a = place(s, old["U5A"], u(72, 55), 0, "x")
    s.wire(u(18, 54), u(66, 54), u5a.pin(2))
    s.hlabel("MIX", u(14, 54), 180, "bidirectional")
    s.wire(u(14, 54), u(18, 54))
    s.wire(u5a.pin(3), u(67, 56), u(67, 58))
    s.glabel("VREF", u(67, 58), 270, "input")
    r811 = place(s, old["R811"], u(71.5, 50), 90)
    c804 = place(s, old["C804"], u(71.5, 46), 90)
    s.wire(u(66, 54), u(66, 50), r811.pin(1))
    s.wire(u(66, 50), u(66, 46), c804.pin(1))
    s.wire(c804.pin(2), u(77, 46), u(77, 50), u(77, 55))
    s.wire(r811.pin(2), u(77, 50))
    s.wire(u5a.pin(1), u(77, 55), u(82, 55))
    s.hlabel("CARD_SQ", u(82, 55), 0, "output")

    s.text("Crosspoint: drawbar bus -> R_A 22k -> Y -> R_B 27k\n"
           "-> D_F -> tone node L;  D_C: Y -> key line.\n"
           "Key released (-2 V): D_C holds Y at -1.4 V, D_F blocks.\n"
           "Key pressed (+9.7 V): D_C blocks, I_T = (V_D - 3.4 V) / 49k\n"
           "flows into L (134 uA at full drawbar).\n\n"
           "Chopper: raw square high -> I_T flows through D_O into\n"
           "the mixer (virtual ground at V_REF); raw square low ->\n"
           "D_S takes it into the raw square. C_L (220p C0G) keeps\n"
           "idle tones from leaking into the mixer.\n\n"
           "Mixer: OUT = V_REF - 1.5k x sum(I_T).\n"
           "0.2 V per crosspoint at full drawbar.\n\n"
           "Tone C5 is shared by key C4 (4') and key C5 (8').\n"
           "L_C5 and MIX are brought out for the dummy loads.", u(70, 13))
    return s



# --------------------------------------------------------------------------------------------
# Sheet 9: master square summer, waveform buffer, MIX pot and line output
# --------------------------------------------------------------------------------------------

def master_output(library):
    old = kisch.read_parts(FOLDER / "master_output.kicad_sch")
    s = new_sheet(library, "master_output.kicad_sch", "Master square summer and output",
                  "Master card block (square path); MIX pot and line output of the output board",
                  9, "master_output")
    s.title_text("Master square summer and output", u(8, 7))

    # ---- card inputs: this card (R901) and five jumpered card emulations -------------------
    s.hlabel("CARD_SQ", u(12, 16), 180)
    r901 = place(s, old["R901"], u(25, 16), 90)
    s.wire(u(12, 16), u(16, 16), r901.pin(1))
    s.wire(r901.pin(2), u(30, 16))
    for index in range(5):
        y = 24 + 8 * index
        jp = place(s, old[f"JP90{index + 1}"], u(20, y), 90)
        r = place(s, old[f"R90{index + 2}"], u(25, y), 90)
        s.wire(jp.pin(2), r.pin(1))
        s.wire(r.pin(2), u(30, y))
        s.glabel("VREF", jp.pin(3), 90)
        s.wire(u(16, y + 2), jp.pin(1))
    s.wire(u(16, 16), u(16, 24 + 8 * 4 + 2))
    s.wire(u(30, 16), u(30, 24 + 8 * 4))

    # ---- summer, high-pass, waveform buffer ---------------------------------------------------
    u5b = place(s, old["U5B"], u(36, 17), 0, "x")
    s.wire(u(30, 16), u5b.pin(6))
    s.wire(u5b.pin(5), u(32, 18), u(32, 20))
    s.glabel("VREF", u(32, 20), 270)
    r907 = place(s, old["R907"], u(35.5, 12), 90)
    s.wire(u(30, 16), u(30, 12), r907.pin(1))
    s.wire(r907.pin(2), u(40, 12), u(40, 17))
    s.wire(u5b.pin(7), u(40, 17))
    c901 = place(s, old["C901"], u(43.5, 17), 90)
    s.wire(u(40, 17), c901.pin(1))
    r908 = place(s, old["R908"], u(48, 20.5), side="left")
    s.wire(c901.pin(2), u(48, 17), r908.pin(1))
    s.power("GND", r908.pin(2))
    s.label("MASTER_SQ", u(48, 17), 90)
    u5c = place(s, old["U5C"], u(56, 18))
    s.wire(u(48, 17), u5c.pin(10))
    r910 = place(s, old["R910"], u(56.5, 22), 90)
    r909 = place(s, old["R909"], u(52, 25.5), side="left")
    s.wire(u5c.pin(9), u(52, 19), u(52, 22), r909.pin(1))
    s.wire(u(52, 22), r910.pin(1))
    s.wire(r910.pin(2), u(61, 22), u(61, 18))
    s.power("GND", r909.pin(2))
    r911 = place(s, old["R911"], u(64.5, 18), 90)
    s.wire(u5c.pin(8), u(61, 18), r911.pin(1))
    j901 = place(s, old["J901"], u(77, 18))
    s.wire(r911.pin(2), u(69, 18), j901.pin(1))
    s.wire(j901.pin(2), u(73, 19), u(73, 20))
    s.power("GND", u(73, 20))
    s.label("WAVE_SQ", u(69, 18), 90)

    # ---- MIX pot (square at pin 1, sine at pin 3) -----------------------------------------------
    s.title_text("MIX pot and line output for testing", u(66, 33))
    rv902 = s.part("Device:R_Potentiometer", "RV902", "MIX 10k lin", u(69, 44), footprint=kisch.FP_POT)
    s.wire(u(69, 18), rv902.pin(1))
    s.wire(rv902.pin(3), u(69, 49))
    s.hlabel("WAVE_SIN", u(69, 49), 270)

    # ---- line output (input stage of the output board) ---------------------------------------
    c902 = place(s, old["C902"], u(73.5, 44), 90)
    s.wire(rv902.pin(2), c902.pin(1))
    r912 = place(s, old["R912"], u(78, 44), 90)
    s.wire(c902.pin(2), r912.pin(1))
    r913 = place(s, old["R913"], u(81, 47.5), side="left")
    s.wire(r912.pin(2), u(81, 44), r913.pin(1))
    s.power("GND", r913.pin(2))
    u5d = place(s, old["U5D"], u(87, 45))
    s.wire(u(81, 44), u5d.pin(12))
    s.wire(u5d.pin(13), u(83, 46), u(83, 49), u(91, 49), u(91, 45))
    rv901 = place(s, old["RV901"], u(93, 47.5))
    s.wire(u5d.pin(14), u(91, 45), u(93, 45), rv901.pin(1))
    s.power("GND", rv901.pin(3))
    r914 = place(s, old["R914"], u(98, 47.5), 90)
    s.wire(rv901.pin(2), r914.pin(1))
    j902 = place(s, old["J902"], u(107, 48.5), 180)
    s.wire(r914.pin(2), j902.pin("T"))
    r915 = place(s, old["R915"], u(103, 52.5), side="left")
    s.wire(j902.pin("R"), u(103, 48.5), r915.pin(1))
    s.wire(r915.pin(2), u(103, 56), u(105, 56))
    s.wire(j902.pin("S"), u(105, 56), u(105, 57))
    s.power("GND", u(105, 57))

    s.text("Inverting summer at V_REF: 10k per octave card, 4.7k feedback;\n"
           "the output only rises above V_REF (about 85 full-drawbar\n"
           "crosspoints high at once before it clips). 1u / 10k high-pass\n"
           "(16 Hz) removes V_REF. One crosspoint at full drawbar gives\n"
           "94 mV p-p at MASTER_SQ.\n"
           "JP901-JP905 stand in for the five missing octave-card inputs:\n"
           "  2-3 (VREF): normal, idle card input (sets the real noise gain\n"
           "  1 + 4.7k / (10k/6));  1-2 (CARD_SQ): this card fed in again,\n"
           "  i.e. identical cards in phase (headroom test).", u(34, 30))
    s.text("Waveform buffer x4 (30k / 10k), 470 ohm: 5 V p-p nominal\n"
           "(three-note chord at full registration), 0.36 V p-p per crosspoint,\n"
           "clips at +/-10.5 V. WAVE OUT: Eurorack level (scope, effect modules).", u(80, 13))
    s.text("MIX pot: square (WAVE_SQ) at one end, sine (WAVE_SIN, sheet 12) at the\n"
           "other; the wiper feeds the line output. Line output: the 75k / 27k\n"
           "divider (x0.265) sits before the op-amp, as on the output board: even\n"
           "+/-10.5 V gives at most 1.95 V rms at full VOLUME. Tip 100 ohm, ring\n"
           "100 ohm to GND: impedance-balanced, works with TRS and TS cables.\n"
           "No mute on the breadboard: turn VOLUME down before powering up or down.", u(66, 55))
    return s


# --------------------------------------------------------------------------------------------
# Sheet 12: sine path (new in revision 5 of the breadboard)
# --------------------------------------------------------------------------------------------

def sine_path(library):
    s = new_sheet(library, "sine_path.kicad_sch", "Sine path: sine filter, sine summer and buffer",
                  "Octave-card sine filter (card 4 values) + master sine summer and waveform buffer",
                  12, "sine_path")
    ds = "http://www.ti.com/lit/ds/symlink/tl071.pdf"

    def resistor(ref, value, at, rotation=0, side=None):
        part = s.part("Device:R", ref, value, at, rotation, footprint=kisch.FP_R)
        if side:
            part.extra["side"] = side
        return part

    def capacitor(ref, value, at, rotation=0, film=True):
        return s.part("Device:C", ref, value, at, rotation,
                      footprint=kisch.FP_C_FILM if film else kisch.FP_C)

    def opamp(unit, at, mirror=None):
        return s.part("Amplifier_Operational:TL074", "U7", "TL074", at, 0, mirror, unit,
                      kisch.FP_DIP14, fields={"Datasheet": ds})

    # ---- two Sallen-Key stages: 4th-order Chebyshev 1 dB, fc 519 Hz ---------------------------
    s.title_text("Sine filter (octave card 4 values)", u(8, 12))
    s.hlabel("CARD_SQ", u(10, 24), 180)
    stages = [("R1201", "R1202", "C1201", "C1202", "28.0k", "82n", "1.5n", 1, 10),
              ("R1203", "R1204", "C1203", "C1204", "32.4k", "27n", "12n", 2, 37)]
    previous = u(10, 24)
    for ra, rb, c1, c2, r_value, c1_value, c2_value, unit, x in stages:
        r_a = resistor(ra, r_value, u(x + 5.5, 24), 90)
        r_b = resistor(rb, r_value, u(x + 12.5, 24), 90)
        amp = opamp(unit, u(x + 22, 25))
        plus, minus, out = [amp.pin(n) for n in {1: (3, 2, 1), 2: (5, 6, 7)}[unit]]
        s.wire(previous, (previous[0], 24 * U), r_a.pin(1))
        s.wire(r_a.pin(2), u(x + 9, 24), r_b.pin(1))
        s.wire(r_b.pin(2), u(x + 16, 24), plus)
        c_1 = capacitor(c1, c1_value, u(x + 18, 18), 90)
        s.wire(u(x + 9, 24), u(x + 9, 18), c_1.pin(1))
        s.wire(c_1.pin(2), u(x + 27, 18), u(x + 27, 25))
        c_2 = capacitor(c2, c2_value, u(x + 16, 27.5), film=c2_value != "1.5n")
        c_2.extra["side"] = "left"
        s.wire(u(x + 16, 24), c_2.pin(1))
        s.power("GND", c_2.pin(2))
        s.wire(minus, u(x + 18, 26), u(x + 18, 30), u(x + 27, 30), u(x + 27, 25))
        s.wire(out, u(x + 27, 25), u(x + 29, 25))
        previous = u(x + 29, 25)
    s.label("SIN", u(65, 25), 90)

    # ---- sine summer (inverting, V_REF), high-pass, waveform buffer ------------------------------
    s.title_text("Sine summer and waveform buffer", u(68, 12))
    r1205 = resistor("R1205", "10k", u(69.5, 25), 90)
    s.wire(previous, r1205.pin(1))
    u7c = opamp(3, u(77, 26), "x")
    s.wire(r1205.pin(2), u(73, 25), u7c.pin(9))
    r1206 = resistor("R1206", "4.7k", u(77.5, 21), 90)
    s.wire(u(73, 25), u(73, 21), r1206.pin(1))
    s.wire(r1206.pin(2), u(81, 21), u(81, 26))
    s.wire(u7c.pin(10), u(73, 27), u(73, 29))
    s.glabel("VREF", u(73, 29), 270)
    c1205 = capacitor("C1205", "1u film", u(83.5, 26), 90)
    s.wire(u7c.pin(8), u(81, 26), c1205.pin(1))
    # inverting buffer, gain -39k / 10k: the sine leaves with the opposite polarity to the
    # square, so the fundamentals add instead of cancelling in the middle of the MIX pot.
    # R1207 is both the input resistor and the R of the 1u high-pass (virtual ground).
    s.wire(c1205.pin(2), u(88, 26))
    s.label("MASTER_SIN", u(86, 26), 90)
    r1207 = resistor("R1207", "10k", u(89.5, 26), 90)
    s.wire(u(88, 26), r1207.pin(1))
    u7d = opamp(4, u(96, 27), "x")
    s.wire(r1207.pin(2), u(92, 26), u7d.pin(13))
    r1209 = resistor("R1209", "39k", u(96.5, 22), 90)
    s.wire(u(92, 26), u(92, 22), r1209.pin(1))
    s.wire(r1209.pin(2), u(100, 22), u(100, 27))
    s.wire(u7d.pin(12), u(92, 28), u(92, 30))
    s.power("GND", u(92, 30))
    r1210 = resistor("R1210", "470", u(103.5, 27), 90)
    s.wire(u7d.pin(14), u(100, 27), r1210.pin(1))
    s.wire(r1210.pin(2), u(107, 27), u(110, 27))
    s.hlabel("WAVE_SIN", u(110, 27), 0, "output")
    j1201 = s.part("Connector_Generic:Conn_01x02", "J1201", "SINE OUT", u(109, 36),
                   footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
    s.wire(u(107, 27), j1201.pin(1))
    s.wire(j1201.pin(2), u(105, 37), u(105, 38))
    s.power("GND", u(105, 38))

    # ---- supply ------------------------------------------------------------------------------
    s.title_text("Supply", u(8, 40))
    u7e = opamp(5, u(12, 47))
    s.power("+12V", u7e.pin(4))
    s.power("-12V", u7e.pin(11))
    c1206 = capacitor("C1206", "100n", u(24, 45.5), film=False)
    c1207 = capacitor("C1207", "100n", u(24, 50.5), film=False)
    s.power("+12V", c1206.pin(1))
    s.wire(c1206.pin(2), u(24, 48), c1207.pin(1))
    s.wire(u(24, 48), u(21, 48), u(21, 49))
    s.power("GND", u(21, 49))
    s.power("-12V", c1207.pin(2))

    s.text("Breadboard sine path (LTspice tb11): the mixer output (card square output) through the\n"
           "octave card 4 sine filter (fc 519 Hz: C4 is a clean sine, 3rd harmonic -28 dB; C5 sits at\n"
           "the cutoff; C6, the 4' of key C5, is suppressed by about 34 dB, so test the sine with the\n"
           "8' drawbar). In the organ every octave card has its own filter (design document, Section 8).\n"
           "Sine summer: inverting at V_REF, 10k in, 4.7k feedback, like the square summer, so both\n"
           "summers have the same polarity. 1u high-pass into the inverting waveform buffer (x-3.9,\n"
           "470 ohm): the filter lags each fundamental by 90..210 deg against the square, so the\n"
           "inverted sine keeps the MIX pot's middle position within 3 dB of either end.\n"
           "Use 1 % resistors and 2 % film or C0G capacitors: stage 1 has Q = 3.56.\n"
           "SINE OUT: waveform level, for the scope.", u(34, 44))
    return s



# --------------------------------------------------------------------------------------------
# Root sheet: block diagram; the signal flow is wired, side branches use labels
# --------------------------------------------------------------------------------------------

def root(library):
    s = kisch.Sheet(library, "organ.kicad_sch", "DIY Divider Organ - breadboard prototype",
                    "2 keys (C4, C5), 2 drawbars (8', 4'), tones from a Pico, dummy loads",
                    1, [(f"/{ROOT_UUID}", None)])
    s.text("DIY Divider Organ - breadboard prototype", u(8, 7), size=2.5, bold=True)
    s.text("Two keys (C4, C5) and two drawbars (8', 4') with the real key buffers, crosspoints, choppers,\n"
           "mixer and master summer. The Pico outputs the divided tones directly; TL074 comparators replace the\n"
           "CD40109 level shifters. Jumpered dummy loads reproduce the currents of the 23 missing keys and\n"
           "4 missing drawbars (see Dummy loads). Simulation: sim/ltspice/tb/tb11_breadboard.cir.", u(48, 9))
    s.text("Op-amps (6x TL074): U1 A-D tone shifters C4/C5/C6/D1 | U2 A shifter D2, B key C4, C key C5, D V_REF\n"
           "U3 drawbar 8' (4 sections in parallel) | U4 drawbar 4' | U5 A mixer, B summer, C waveform buffer, D line out\n"
           "U6 control prototype (optional) | U7 A/B sine filter, C sine summer, D sine buffer\n"
           "References: sheet page x 100 (e.g. R601 = key C4 sheet); op-amps are numbered U1-U7.", u(48, 15))

    def block(key, name, file, at, size, pins, page):
        return s.sheet_symbol(name, file, u(*at), (size[0] * U, size[1] * U),
                              [(n, k, side, off * U) for n, k, side, off in pins], SHEET_UUIDS[key], str(page))

    # ---- left column: sources ---------------------------------------------------------------
    block("power", "Power and V_REF", "power.kicad_sch", (10, 13), (14, 5), [], 2)
    tone = block("tone_generator", "Tone generator", "tone_generator.kicad_sch", (10, 24), (14, 16),
                 [("SQ_C4", "output", "right", 3), ("SQ_C5", "output", "right", 5),
                  ("SQ_C6", "output", "right", 7), ("SQ_D1", "output", "right", 9),
                  ("SQ_D2", "output", "right", 11), ("PITCH_CV", "input", "right", 13)], 3)
    db8 = block("drawbar_8", "Drawbar 8'", "drawbar.kicad_sch", (10, 44), (14, 6),
                [("DB", "output", "right", 2), ("POT_LOW", "passive", "right", 4)], 4)
    db4 = block("drawbar_4", "Drawbar 4'", "drawbar.kicad_sch", (10, 53), (14, 6),
                [("DB", "output", "right", 2), ("POT_LOW", "passive", "right", 4)], 5)
    kc4 = block("key_c4", "Key C4", "key_buffer.kicad_sch", (10, 63), (14, 4),
                [("KEY", "output", "right", 2)], 6)
    kc5 = block("key_c5", "Key C5", "key_buffer.kicad_sch", (10, 70), (14, 4),
                [("KEY", "output", "right", 2)], 7)

    # ---- crosspoints, wired from the sources --------------------------------------------------
    cp = block("crosspoints", "Crosspoints and mixer", "crosspoints.kicad_sch", (48, 24), (16, 18),
               [("SQ_C4", "input", "left", 3), ("SQ_C5", "input", "left", 5), ("SQ_C6", "input", "left", 7),
                ("DB_8", "input", "left", 9), ("DB_4", "input", "left", 11),
                ("KEY_C4", "input", "left", 13), ("KEY_C5", "input", "left", 15),
                ("CARD_SQ", "output", "right", 3), ("MIX", "bidirectional", "right", 7),
                ("L_C5", "bidirectional", "right", 9)], 8)
    for name in ("SQ_C4", "SQ_C5", "SQ_C6"):
        s.wire(tone[name], cp[name])
    for name in ("SQ_D1", "SQ_D2", "PITCH_CV"):
        end = (tone[name][0] + 4 * U, tone[name][1])
        s.wire(tone[name], end)
        s.label(name, end)
    s.wire(db8["POT_LOW"], u(26, 48), u(26, 49))
    s.power("GND", u(26, 49))
    s.wire(db4["POT_LOW"], u(28, 57))
    s.label("DB4_POT_LOW", u(28, 57))
    # each line turns up at its own x, further right the lower it starts: no crossings;
    # a short stub down from the corner carries the label for the dummy loads / control block
    for (source, net), x in zip([(db8["DB"], "DB_8"), (db4["DB"], "DB_4"),
                                 (kc4["KEY"], "KEY_C4"), (kc5["KEY"], "KEY_C5")], (34, 36, 38, 40)):
        corner = (x * U, source[1])
        s.wire(source, corner, (x * U, cp[net][1]), cp[net])
        s.wire(corner, (x * U, source[1] + 2 * U))
        s.label(net, (x * U, source[1] + 2 * U), 270)

    # ---- control block prototype (labels) ------------------------------------------------------
    ctl = block("control_prototype", "Control prototype", "control_prototype.kicad_sch", (48, 50), (16, 6),
                [("KEY_C4", "input", "left", 2), ("KEY_C5", "input", "left", 4),
                 ("PITCH_CV", "output", "right", 2), ("DB4_POT_LOW", "passive", "right", 4)], 11)
    for name, side in (("KEY_C4", -1), ("KEY_C5", -1), ("PITCH_CV", 1), ("DB4_POT_LOW", 1)):
        end = (ctl[name][0] + side * 3 * U, ctl[name][1])
        s.wire(ctl[name], end)
        s.label(name, end, 0 if side > 0 else 180)

    # ---- outputs: master output and sine path, wired ---------------------------------------
    master = block("master_output", "Master output", "master_output.kicad_sch", (94, 24), (16, 10),
                   [("CARD_SQ", "input", "left", 3), ("WAVE_SIN", "input", "left", 7)], 9)
    sine = block("sine_path", "Sine path", "sine_path.kicad_sch", (74, 34), (12, 4),
                 [("CARD_SQ", "input", "left", 2), ("WAVE_SIN", "output", "right", 2)], 12)
    s.wire(cp["CARD_SQ"], master["CARD_SQ"])
    s.wire(u(72, 27), u(72, 36), sine["CARD_SQ"])
    s.wire(sine["WAVE_SIN"], u(90, 36), u(90, 31), master["WAVE_SIN"])
    for name in ("MIX", "L_C5"):
        end = (cp[name][0] + 3 * U, cp[name][1])
        s.wire(cp[name], end)
        s.label(name, end)

    # ---- dummy loads (labels) ----------------------------------------------------------------
    names = ["DB_8", "DB_4", "SQ_D1", "SQ_D2", "KEY_C4", "KEY_C5", "L_C5", "MIX"]
    kinds = ["input"] * 4 + ["bidirectional"] * 4
    dummy = block("dummy_loads", "Dummy loads", "dummy_loads.kicad_sch", (94, 41), (16, 18),
                  [(n, k, "left", 2 + 2 * i) for i, (n, k) in enumerate(zip(names, kinds))], 10)
    for name in names:
        end = (dummy[name][0] - 4 * U, dummy[name][1])
        s.wire(dummy[name], end)
        s.label(name, end, 180)
    return s


SHEETS = {
    "power": power,
    "tone_generator": tone_generator,
    "crosspoints": crosspoints,
    "master_output": master_output,
    "sine_path": sine_path,
    "control_prototype": control_prototype,
    "root": root,
}


def main(names):
    library = kisch.load_library(FOLDER)
    for name in names or SHEETS:
        sheet = SHEETS[name](library)
        problems = sheet.check()
        sheet.write(FOLDER, keep_uuid=ROOT_UUID if name == "root" else None)
        print(f"{sheet.file_name}: {len(sheet.parts)} parts, {len(sheet.wires)} wires")
        for problem in problems:
            print("   ", problem)


if __name__ == "__main__":
    main(sys.argv[1:])
