"""Small KiCad 10 schematic writer for the organ's sheets.

The sheets are laid out in code (one function per sheet in tools/layout_breadboard.py) so that every pin position is
computed from the library symbol, every wire ends exactly on a pin and the layout rules in
hardware/kicad/AGENTS.md are applied the same way on every sheet:

- parts are placed on the 2.54 mm grid; references and values are placed by fixed rules
  (right of a vertical part, above a horizontal one), never on top of a wire;
- power symbols get the right orientation: supplies (+12V, +5V, +3V3) point up above the
  part, GND and -12V point down below it, with their name under the symbol;
- junctions are added wherever three or more connections meet;
- `Sheet.check()` reports pins that are not connected, wires that end in the air, wires
  running through a part's body and wires that cross.

The library symbols come from the existing sheet files (their lib_symbols cache), so no KiCad
library path is needed. Only the standard KiCad libraries are used.
"""
from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path

GRID = 2.54
LINE = 1.905  # distance between the reference and the value line
CHAR_WIDTH = 1.15  # approximate width of one character of 1.27 mm text
NAMESPACE = uuid.UUID("6b1d7c64-2f1e-4f3a-9c55-0f7a1c2d9e10")
PROJECT = "organ"


# --------------------------------------------------------------------------------------------
# S-expressions
# --------------------------------------------------------------------------------------------

TOKEN = re.compile(r'\s*(\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+)', re.S)


class Q(str):
    """A string that is written in quotes."""


ESCAPES = {"n": "\n", '"': '"', "\\": "\\", "t": "\t"}


def unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m.group(1), "\\" + m.group(1)), text)


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def parse(text: str):
    stack = [[]]
    for match in TOKEN.finditer(text):
        token = match.group(1)
        if token == "(":
            stack.append([])
        elif token == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif token.startswith('"'):
            stack[-1].append(Q(unescape(token[1:-1])))
        else:
            stack[-1].append(token)
    return stack[0][0]


def number(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def dump(node, indent: int = 0) -> str:
    """KiCad style: the leading atoms on the opening line, each child list on its own line."""
    if not isinstance(node, list):
        if isinstance(node, Q):
            return '"' + escape(node) + '"'
        if isinstance(node, float):
            return number(node)
        return str(node)
    atoms = []
    index = 0
    while index < len(node) and not isinstance(node[index], list):
        atoms.append(dump(node[index]))
        index += 1
    children = node[index:]
    if not children:
        return "(" + " ".join(atoms) + ")"
    if node[0] in ("pts",) or all(isinstance(c, list) and c and c[0] == "xy" for c in children):
        inner = " ".join(dump(c) for c in children)
        return "(" + " ".join(atoms) + "\n" + "\t" * (indent + 1) + inner + "\n" + "\t" * indent + ")"
    lines = ["(" + " ".join(atoms)]
    for item in children:
        lines.append("\t" * (indent + 1) + dump(item, indent + 1))
    lines.append("\t" * indent + ")")
    return "\n".join(lines)


def find(node, name):
    for item in node:
        if isinstance(item, list) and item and item[0] == name:
            return item
    return None


def find_all(node, name):
    return [item for item in node if isinstance(item, list) and item and item[0] == name]


def font(size=1.27, justify=None, bold=False):
    effects = ["effects", ["font", ["size", size, size]] + ([["bold", "yes"]] if bold else [])]
    if justify:
        effects.append(["justify"] + justify.split())
    return effects


# --------------------------------------------------------------------------------------------
# Library symbols
# --------------------------------------------------------------------------------------------

@dataclass
class LibPin:
    number: str
    x: float
    y: float
    unit: int


@dataclass
class LibSymbol:
    lib_id: str
    node: list
    pins: list = field(default_factory=list)
    fields: dict = field(default_factory=dict)

    def pin(self, number: str, unit: int) -> LibPin:
        for pin in self.pins:
            if pin.number == number and pin.unit in (0, unit):
                return pin
        raise KeyError(f"{self.lib_id} has no pin {number} in unit {unit}")


def load_library(folder: Path) -> dict[str, LibSymbol]:
    library: dict[str, LibSymbol] = {}
    for path in sorted(folder.glob("*.kicad_sch")):
        tree = parse(path.read_text(encoding="utf8"))
        lib_symbols = find(tree, "lib_symbols") or []
        for node in find_all(lib_symbols, "symbol"):
            lib_id = node[1]
            if lib_id in library:
                continue
            symbol = LibSymbol(lib_id, node)
            for prop in find_all(node, "property"):
                at = find(prop, "at")
                symbol.fields[prop[1]] = (float(at[1]), float(at[2]))
            for unit_node in find_all(node, "symbol"):
                unit = int(unit_node[1].rsplit("_", 2)[1])
                for pin in find_all(unit_node, "pin"):
                    at = find(pin, "at")
                    symbol.pins.append(LibPin(find(pin, "number")[1], float(at[1]), float(at[2]), unit))
            library[lib_id] = symbol
    return library


def transform(x: float, y: float, rotation: int, mirror: str | None):
    """Library coordinates (y up) to sheet offsets (y down) for a placed symbol."""
    y = -y
    if mirror == "x":
        y = -y
    elif mirror == "y":
        x = -x
    angle = math.radians(-rotation)
    cos, sin = round(math.cos(angle)), round(math.sin(angle))
    return x * cos - y * sin, x * sin + y * cos


# --------------------------------------------------------------------------------------------
# Sheet
# --------------------------------------------------------------------------------------------

def snap(value: float) -> float:
    return round(value / 1.27) * 1.27


@dataclass
class Part:
    sheet: "Sheet"
    lib: LibSymbol
    ref: str
    value: str
    x: float
    y: float
    rotation: int = 0
    mirror: str | None = None
    unit: int = 1
    footprint: str = ""
    fields: dict = field(default_factory=dict)
    hide_value: bool = False
    hide_ref: bool = False
    extra: dict = field(default_factory=dict)

    def pin(self, number) -> tuple[float, float]:
        lib_pin = self.lib.pin(str(number), self.unit)
        dx, dy = transform(lib_pin.x, lib_pin.y, self.rotation, self.mirror)
        return (round(self.x + dx, 4), round(self.y + dy, 4))

    def pins(self):
        return [p for p in self.lib.pins if p.unit in (0, self.unit)]


class Sheet:
    def __init__(self, library, file_name, title, comment, page, sheet_paths, date="2026-12-07"):
        self.library = library
        self.file_name = file_name
        self.title = title
        self.comment = comment
        self.page = page
        self.sheet_paths = sheet_paths  # [(instance path, ref suffix or None)]
        self.date = date
        self.parts: list[Part] = []
        self.wires: list[tuple] = []
        self.labels: list[list] = []
        self.texts: list[list] = []
        self.no_connects: list[tuple] = []
        self.sheets: list[list] = []
        self.power_count = 0
        self.uuid_count = 0
        self.connection_points: list[tuple] = []  # label / sheet pin anchors

    # ---- ids ---------------------------------------------------------------------------
    def uuid(self, key: str | None = None) -> Q:
        self.uuid_count += 1
        return Q(str(uuid.uuid5(NAMESPACE, f"{self.file_name}/{key or self.uuid_count}")))

    # ---- parts -------------------------------------------------------------------------
    def part(self, lib_id, ref, value, at, rotation=0, mirror=None, unit=1, footprint="", **kwargs) -> Part:
        part = Part(self, self.library[lib_id], ref, value, at[0], at[1], rotation, mirror, unit,
                    footprint, **kwargs)
        self.parts.append(part)
        return part

    def power(self, name, at, direction=None) -> Part:
        """A power symbol whose pin is at `at`. Supplies point up, GND and -12V down."""
        self.power_count += 1
        if direction is None:
            direction = "down" if name in ("GND", "-12V") else "up"
        lib_id = f"power:{name}"
        if name == "GND":
            rotation = 0 if direction == "down" else 180
        else:
            rotation = 0 if direction == "up" else 180
        part = self.part(lib_id, f"#PWR{self.page:02d}{self.power_count:02d}", name, at, rotation)
        part.hide_ref = True
        part.extra["power"] = direction
        return part

    def flag(self, at) -> Part:
        self.power_count += 1
        part = self.part("power:PWR_FLAG", f"#FLG{self.page:02d}{self.power_count:02d}", "PWR_FLAG", at)
        part.hide_ref = True
        part.extra["power"] = "flag"
        return part

    # ---- wiring ------------------------------------------------------------------------
    def wire(self, *points):
        """An orthogonal wire through the points; a point may be (x, y) or a Part pin tuple."""
        points = [(round(p[0], 4), round(p[1], 4)) for p in points]
        for a, b in zip(points, points[1:]):
            if a == b:
                continue
            if a[0] != b[0] and a[1] != b[1]:
                raise ValueError(f"{self.file_name}: diagonal wire {a} -> {b}")
            self.wires.append((a, b))

    def hv(self, a, b):
        """Wire from a, horizontally then vertically to b."""
        self.wire(a, (b[0], a[1]), b)

    def vh(self, a, b):
        """Wire from a, vertically then horizontally to b."""
        self.wire(a, (a[0], b[1]), b)

    def label(self, name, at, rotation=0, kind="label", shape="input"):
        """A net label at a wire end. rotation 0: text to the right, 180: to the left,
        90: up, 270: down. kind: label, global_label, hierarchical_label."""
        justify = {0: "left", 180: "right", 90: "left", 270: "right"}[rotation]
        node = [kind, Q(name)]
        if kind != "label":
            node.append(["shape", shape])
        node += [["at", at[0], at[1], rotation]]
        if kind == "global_label":
            node.append(["fields_autoplaced", "yes"])
        node += [font(justify=justify), ["uuid", self.uuid()]]
        self.labels.append(node)
        self.connection_points.append((round(at[0], 4), round(at[1], 4)))

    def hlabel(self, name, at, rotation=0, shape="input"):
        self.label(name, at, rotation, "hierarchical_label", shape)

    def glabel(self, name, at, rotation=0, shape="input"):
        self.label(name, at, rotation, "global_label", shape)

    def no_connect(self, at):
        self.no_connects.append((round(at[0], 4), round(at[1], 4)))

    def text(self, body, at, size=1.27, bold=False):
        self.texts.append(["text", Q(body), ["exclude_from_sim", "no"], ["at", at[0], at[1], 0],
                           font(size, "left top", bold), ["uuid", self.uuid()]])

    def title_text(self, body, at):
        self.text(body, at, size=2, bold=True)

    # ---- hierarchy (root only) ---------------------------------------------------------
    def sheet_symbol(self, name, file, at, size, pins, sheet_uuid, page):
        """pins: [(name, kind, side, offset)] with side 'left'/'right', offset from the top."""
        x, y = at
        node = ["sheet", ["at", x, y], ["size", size[0], size[1]], ["exclude_from_sim", "no"],
                ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"], ["fields_autoplaced", "yes"],
                ["stroke", ["width", 0.1524], ["type", "solid"]], ["fill", ["color", 0, 0, 0, 0]],
                ["uuid", Q(sheet_uuid)],
                ["property", Q("Sheetname"), Q(name), ["at", x, round(y - 0.7116, 4), 0],
                 ["show_name", "no"], ["do_not_autoplace", "no"], font(justify="left bottom")],
                ["property", Q("Sheetfile"), Q(file), ["at", x, round(y + size[1] + 0.5884, 4), 0],
                 ["show_name", "no"], ["do_not_autoplace", "no"], font(justify="left top")]]
        anchors = {}
        for pin_name, kind, side, offset in pins:
            px = x if side == "left" else x + size[0]
            py = y + offset
            node.append(["pin", Q(pin_name), kind, ["at", px, py, 180 if side == "left" else 0],
                         ["uuid", self.uuid()],
                         font(justify="left" if side == "left" else "right")])
            anchors[pin_name] = (px, py)
            self.connection_points.append((round(px, 4), round(py, 4)))
        node.append(["instances", ["project", Q(PROJECT), ["path", Q(self.sheet_paths[0][0]), ["page", Q(page)]]]])
        self.sheets.append(node)
        return anchors

    # ---- output ------------------------------------------------------------------------
    def field_layout(self, part: Part):
        """Positions (x, y, justify) of the reference and the value, in sheet coordinates.

        Justify is given as it should look on the sheet; symbol_node() undoes KiCad's flip of
        the justification for rotated or mirrored symbols."""
        lib = part.lib.lib_id
        x, y = part.x, part.y
        power = part.extra.get("power")
        if power:
            if power == "flag":
                return (x, y - 5.08, None), (x, y - 3.81, None)
            if power == "up":
                return (x, y - 6.35, None), (x, y - 3.81, None)
            return (x, y + 6.35, None), (x, y + 3.81, None)
        natural_horizontal = lib.startswith(("Diode:", "Jumper:")) or lib == "Device:D"
        vertical = (part.rotation in (0, 180)) != natural_horizontal
        if lib in ("Device:R", "Device:C", "Device:C_Polarized", "Diode:1N4148", "Device:D"):
            if vertical:
                gap = 2.54 if lib == "Device:R" else 3.81
                if part.extra.get("side") == "left":
                    return (x - gap, y - 1.27, "right"), (x - gap, y + 1.27, "right")
                return (x + gap, y - 1.27, "left"), (x + gap, y + 1.27, "left")
            gap = {"Device:R": 2.54, "Device:C": 3.175, "Device:C_Polarized": 3.175}.get(lib, 2.54)
            return (x, y - gap - LINE, None), (x, y - gap, None)
        if lib == "Device:R_Potentiometer":
            if vertical:
                wiper_right = (part.rotation == 0) != (part.mirror == "y")
                side = -1 if wiper_right else 1
                justify = "right" if side < 0 else "left"
                return (x + side * 2.54, y - 1.27, justify), (x + side * 2.54, y + 1.27, justify)
            wiper_down = (part.rotation == 270) != (part.mirror == "x")
            dy = -1 if wiper_down else 1
            return (x, y + dy * (3.81 + LINE), None), (x, y + dy * 3.81, None)
        if lib.startswith("Amplifier_Operational:") and part.unit != 5:
            return (x + 2.54, y - 5.08 - LINE, "left"), (x + 2.54, y - 5.08, "left")
        if lib.startswith("Amplifier_Operational:"):
            return (x + 2.54, y - 1.27, "left"), (x + 2.54, y + 1.27, "left")
        if lib.startswith("Jumper:"):
            if part.rotation in (90, 270):  # vertical: text to the left (side away from pin 2)
                side = -1 if (part.rotation == 90) != (part.mirror == "x") else 1
                justify = "right" if side < 0 else "left"
                return ((x + side * 3.81, y - 1.27, justify), (x + side * 3.81, y + 1.27, justify))
            if part.rotation == 180:  # common pin up: text below the pin numbers
                return (x, y + 3.81, None), (x, y + 3.81 + LINE, None)
            return (x, y - 3.81 - LINE, None), (x, y - 3.81, None)
        if lib.startswith("MCU_Module:"):
            return (x - 25.4, y - 43.18, "left"), (x - 25.4, y - 40.64, "left")
        if lib.startswith("Transistor_BJT:"):
            return (x + 4.445, y - 1.27, "left"), (x + 4.445, y + 1.27, "left")
        if lib.startswith("Connector_Generic:") or lib.startswith("Connector_Audio:"):
            out = []
            for name in ("Reference", "Value"):
                fx, fy = part.lib.fields.get(name, (0, 0))
                dx, dy = transform(fx, fy, part.rotation, part.mirror)
                out.append((x + dx, y + dy, None))
            return out[0], out[1]
        # library default, rotated with the symbol, text kept horizontal and centred
        out = []
        for name in ("Reference", "Value"):
            fx, fy = part.lib.fields.get(name, (0, 0))
            dx, dy = transform(fx, fy, part.rotation, part.mirror)
            out.append((x + dx, y + dy, None))
        return out[0], out[1]

    def symbol_node(self, part: Part):
        (rx, ry, rj), (vx, vy, vj) = self.field_layout(part)
        at = ["at", part.x, part.y, part.rotation]
        node = ["symbol", ["lib_id", Q(part.lib.lib_id)], at]
        if part.mirror:
            node.append(["mirror", part.mirror])
        is_power = part.lib.lib_id.startswith("power:")
        node += [["unit", part.unit], ["body_style", 1], ["exclude_from_sim", "no"],
                 ["in_bom", "no" if is_power else "yes"], ["on_board", "no" if is_power else "yes"],
                 ["in_pos_files", "yes"], ["dnp", "no"], ["uuid", self.uuid(f"sym/{part.ref}/{part.unit}")]]

        # KiCad stores field angles and justification relative to the symbol: a field reads
        # horizontally when its angle equals the symbol rotation (mod 180), and a symbol rotated
        # by 180 or mirrored left-right flips left/right justification.
        angle = part.rotation if part.rotation in (90, 270) else 0
        flip = (part.rotation == 180) != (part.mirror == "y")

        def prop(name, value, px, py, justify=None, hide=False):
            if justify in ("left", "right") and part.rotation in (90, 270):
                # KiCad applies the justification along the rotated axis: centre the text instead
                half = len(value) * CHAR_WIDTH / 2
                px = px + half if justify == "left" else px - half
                justify = None
            if justify and flip:
                justify = {"left": "right", "right": "left"}.get(justify, justify)
            item = ["property", Q(name), Q(value), ["at", round(px, 4), round(py, 4), angle]]
            if hide:
                item.append(["hide", "yes"])
            item += [["show_name", "no"], ["do_not_autoplace", "no"], font(justify=justify)]
            return item

        node.append(prop("Reference", part.ref, rx, ry, rj, part.hide_ref))
        node.append(prop("Value", part.value, vx, vy, vj, part.hide_value))
        node.append(prop("Footprint", part.footprint, part.x, part.y, hide=True))
        node.append(prop("Datasheet", part.fields.get("Datasheet", ""), part.x, part.y, hide=True))
        node.append(prop("Description", part.fields.get("Description", ""), part.x, part.y, hide=True))
        for name, value in part.fields.items():
            if name not in ("Datasheet", "Description"):
                node.append(prop(name, value, part.x, part.y, hide=True))
        for pin in part.pins():
            node.append(["pin", Q(pin.number), ["uuid", self.uuid(f"pin/{part.ref}/{part.unit}/{pin.number}")]])
        paths = []
        for path, suffix in self.sheet_paths:
            ref = part.ref
            if suffix and not ref.startswith("#"):
                ref = suffix(ref)
            elif suffix and ref.startswith("#"):
                ref = ref + "_" + path[-4:]
            paths.append(["path", Q(path), ["reference", Q(ref)], ["unit", part.unit]])
        node.append(["instances", ["project", Q(PROJECT)] + paths])
        return node

    def junctions(self):
        ends: dict[tuple, int] = {}
        for a, b in self.wires:
            ends[a] = ends.get(a, 0) + 1
            ends[b] = ends.get(b, 0) + 1
        pin_points = {}
        for part in self.parts:
            for pin in part.pins():
                point = part.pin(pin.number)
                pin_points[point] = pin_points.get(point, 0) + 1
        result = []
        candidates = set(ends) | set(pin_points)
        for point in candidates:
            count = ends.get(point, 0) + pin_points.get(point, 0)
            for a, b in self.wires:
                if on_segment(point, a, b) and point not in (a, b):
                    count += 2
            if count >= 3:
                result.append(point)
        return sorted(result)

    def check(self):
        """Pins without a connection and wire ends that touch nothing."""
        ends: dict[tuple, int] = {}
        for a, b in self.wires:
            ends[a] = ends.get(a, 0) + 1
            ends[b] = ends.get(b, 0) + 1
        pin_points = {}
        for part in self.parts:
            for pin in part.pins():
                pin_points.setdefault(part.pin(pin.number), []).append(f"{part.ref}.{pin.number}")
        anchors = set(self.connection_points) | set(self.no_connects)
        problems = []
        for point, names in pin_points.items():
            touched = point in ends or point in anchors or len(names) > 1 or any(
                on_segment(point, a, b) for a, b in self.wires)
            if not touched:
                problems.append(f"unconnected pin {','.join(names)} at {point}")
        for point, count in ends.items():
            if count == 1 and point not in pin_points and point not in anchors and not any(
                    on_segment(point, a, b) and point not in (a, b) for a, b in self.wires):
                problems.append(f"dangling wire end at {point}")
        # wires through a two-pin part's body, and wires crossing each other
        for part in self.parts:
            pins = part.pins()
            if len(pins) != 2 or part.lib.lib_id.startswith("power:"):
                continue
            a, b = part.pin(pins[0].number), part.pin(pins[1].number)
            for w in self.wires:
                if crosses(w, (a, b)):
                    problems.append(f"wire {w} runs through {part.ref}")
        for i, w1 in enumerate(self.wires):
            for w2 in self.wires[i + 1:]:
                if crosses(w1, w2):
                    problems.append(f"wires cross without a junction: {w1} / {w2}")
        return problems

    def write(self, folder: Path, root_uuid=None, keep_uuid=None):
        lib_ids = sorted({p.lib.lib_id for p in self.parts})
        tree = ["kicad_sch", ["version", 20260306], ["generator", Q("eeschema")],
                ["generator_version", Q("10.0")],
                ["uuid", Q(keep_uuid or str(uuid.uuid5(NAMESPACE, self.file_name)))],
                ["paper", Q("A4")],
                ["title_block", ["title", Q(self.title)], ["date", Q(self.date)], ["rev", Q("P1")],
                 ["company", Q("DIY Divider Organ")], ["comment", 1, Q(self.comment)]],
                ["lib_symbols"] + [self.library[i].node for i in lib_ids]]
        for point in self.junctions():
            tree.append(["junction", ["at", point[0], point[1]], ["diameter", 0],
                         ["color", 0, 0, 0, 0], ["uuid", self.uuid()]])
        for point in self.no_connects:
            tree.append(["no_connect", ["at", point[0], point[1]], ["uuid", self.uuid()]])
        for a, b in self.wires:
            tree.append(["wire", ["pts", ["xy", a[0], a[1]], ["xy", b[0], b[1]]],
                         ["stroke", ["width", 0], ["type", "default"]], ["uuid", self.uuid()]])
        tree += self.labels + self.texts
        tree += [self.symbol_node(p) for p in self.parts]
        tree += self.sheets
        tree.append(["sheet_instances", ["path", Q("/"), ["page", Q(str(self.page))]]])
        tree.append(["embedded_fonts", "no"])
        text = dump(tree) + "\n"
        (folder / self.file_name).write_text(text, encoding="utf8")
        return text


def crosses(w1, w2) -> bool:
    """True if a horizontal and a vertical segment cross at a point inside both."""
    (a, b), (c, d) = w1, w2
    if a[1] == b[1] and c[0] == d[0]:
        h, v = (a, b), (c, d)
    elif a[0] == b[0] and c[1] == d[1]:
        h, v = (c, d), (a, b)
    else:
        return False
    x, y = v[0][0], h[0][1]
    return (min(h[0][0], h[1][0]) < x < max(h[0][0], h[1][0])
            and min(v[0][1], v[1][1]) < y < max(v[0][1], v[1][1]))


def on_segment(p, a, b) -> bool:
    if a[0] == b[0] == p[0]:
        return min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
    if a[1] == b[1] == p[1]:
        return min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
    return False


# --------------------------------------------------------------------------------------------
# Footprints used across the project
# --------------------------------------------------------------------------------------------

FP_R = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
FP_C = "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm"
FP_C_FILM = "Capacitor_THT:C_Rect_L7.2mm_W3.5mm_P5.00mm_FKS2_FKP2_MKS2_MKP2"
FP_CP = "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"
FP_D = "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal"
FP_DIP14 = "Package_DIP:DIP-14_W7.62mm"
FP_POT = "Potentiometer_THT:Potentiometer_Alpha_RD901F-40-00D_Single_Vertical"
FP_JP3 = "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical"
FP_JP2 = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
FP_TO92 = "Package_TO_SOT_THT:TO-92_Inline"


# --------------------------------------------------------------------------------------------
# Existing parts (to keep values, footprints and fields when a sheet is laid out again)
# --------------------------------------------------------------------------------------------

@dataclass
class PartInfo:
    lib_id: str
    ref: str
    value: str
    unit: int
    footprint: str
    fields: dict


def read_parts(path: Path) -> dict[str, PartInfo]:
    """Non-power symbols of a sheet, keyed by reference (with the unit letter for multi-unit
    parts: U6A ... U6E)."""
    tree = parse(path.read_text(encoding="utf8"))
    parts = {}
    for node in find_all(tree, "symbol"):
        lib_id = find(node, "lib_id")[1]
        if lib_id.startswith("power:"):
            continue
        props = {p[1]: p[2] for p in find_all(node, "property")}
        unit = int(find(node, "unit")[1])
        ref = props["Reference"]
        key = ref + ("ABCDE"[unit - 1] if lib_id.startswith("Amplifier_Operational:") else "")
        fields = {k: v for k, v in props.items()
                  if k not in ("Reference", "Value", "Footprint") and (v or k in ("Datasheet", "Description"))}
        parts[key] = PartInfo(lib_id, ref, props["Value"], unit, props.get("Footprint", ""), fields)
    return parts


def place(sheet: Sheet, info: PartInfo, at, rotation=0, mirror=None, value=None, side=None) -> Part:
    part = sheet.part(info.lib_id, info.ref, value or info.value, at, rotation, mirror, info.unit,
                      info.footprint, fields=dict(info.fields))
    if side:
        part.extra["side"] = side
    return part
