# KiCad schematics: notes for agents

These rules apply to every sheet in `hardware/kicad/`. Follow them from the first draft;
the user reads the schematics as drawings, not only as netlists.

## Workflow

1. **Edit the layout code, not the `.kicad_sch` text.** Each sheet of the breadboard project
   is one function in `tools/layout_breadboard.py`, built on `tools/kisch.py`. The library
   computes pin positions from the library symbols, places references and values by fixed
   rules, orients power symbols, adds junctions and checks the result. Values, footprints
   and fields of existing parts are read back from the current sheet (`kisch.read_parts`),
   so edits made in KiCad survive a regeneration.
   Regenerate from `hardware/kicad`: `python tools/layout_breadboard.py [sheet ...]`. The
   output lists unconnected pins, wires ending in the air, wires through a part body and
   wire crossings. Fix all of them except deliberate rail crossings (see below).
2. **Save a baseline netlist before changing anything:**
   `python tools/check_sheets.py BEFORE_DIR` (ERC, PDF, PNG for each page, XML netlist).
3. **After the change:** `python tools/check_sheets.py AFTER_DIR BEFORE_DIR/organ.xml`.
   - ERC must report 0 errors and 0 warnings.
   - The net diff compares pin sets, ignoring net names. It must show only the changes you
     intended. A pure layout change shows `nets changed: 0 removed, 0 added`.
4. **Open every changed page's PNG and look at it** before reporting success. A clean ERC
   says nothing about overlapping text, squeezed sections or odd symbols.
5. Hand edits of a `.kicad_sch` are acceptable for one-symbol fixes on sheets that have no
   layout function yet (e.g. `key_buffer.kicad_sch`, which has two instances with different
   op-amp units). Re-run step 3 afterwards.
6. New sheet: add it to the root (with a fixed sheet UUID in `SHEET_UUIDS`), to
   `organ.kicad_pro` → `sheets`, and to the sheet table in `organ/README.md`.

## Drawing rules

- **Wires, not labels, between parts that are near each other.** Never connect two nearby
  parts, or a part and its own sub-circuit, through two labels of the same name.
  - Use a local label only to join separate blocks on one sheet, or to name a net (put it
    on the wire, e.g. `MASTER_SQ`).
  - Use a hierarchical label once per sheet port. A port may repeat only for identical,
    repeated columns (the crosspoint columns).
  - On the root, wire the main signal flow between sheet symbols. Side branches (dummy
    loads, optional blocks) may use labels.
  - `VREF` is the only global label.
- **Power symbols:** supplies (+12V, +5V, +3V3) point up, with the name above. GND and
  −12V point down, with the name below: GND at rotation 0, −12V at rotation 180. Never draw
  them sideways. A pin that points sideways gets a short wire to a corner, then the
  symbol.
- **Grid:** every part origin, pin and wire end on 2.54 mm. Use half grid units only to
  centre a two-pin part between pins that are on the grid.
- **Give each section room.** Leave at least 2-3 grid units between neighbouring
  sub-circuits, and between a part's text and the next wire. Put a bold section title
  (`title_text`) above each block. When you add parts, move the existing sub-circuits
  apart (shift whole blocks) instead of squeezing the new parts into gaps. The layout
  functions use block offsets so that a block moves as one.
- **Signal flow left to right;** feedback networks above or below the op-amp; ground
  returns downward.
- **Crossings:** wires should not cross. A deliberate crossing is allowed only for a bias
  or supply rail that feeds several stages (for example the comparator threshold on the
  tone generator). Draw it without a junction dot. Every real T-connection gets a
  junction; kisch adds junctions automatically.
- **Text placement** (handled by `field_layout`; keep it that way when you add new symbol
  types):
  - Vertical two-pin parts: reference and value on two lines to the right, or to the left
    with `side="left"` when something is on the right.
  - Horizontal parts: centred above, value nearest the body.
  - Op-amps: top right. Pots: on the side away from the wiper. Vertical jumpers: on the
    side away from the common pin.
  - Text must never sit on a wire, a pin number or another part.
- **Notes** go into free space, never across wires. Keep them short, put them next to the
  block they describe, and give them their own space when the sheet is busy.

## KiCad file-format quirks (if you write s-expressions directly)

- Library symbol coordinates are y-up; the sheet is y-down. A symbol's pin position is
  `(x + dx, y − dy)` after the rotation and mirror (`kisch.transform`).
- A field reads horizontally only if its angle equals the symbol rotation (for 90/270).
  Writing angle 0 on a rotated part gives vertical text.
- Rotation 180 or `mirror y` flips the field's left/right justification. On parts rotated by
  90/270, justification works along the rotated axis, so centre the text and offset it by
  its estimated width instead.
- Power symbols: the `Value` field is the visible name. Keep it outside the symbol graphic,
  above for supplies and below for GND/−12V.
- Escape `\n`, `"` and `\` inside strings. KiCad refuses the whole file ("Failed to load
  schematic") on a malformed token.
- Sheet instances: symbols on a sheet carry an `instances` path
  `/ROOT_UUID/SHEET_UUID`. Keep the sheet UUIDs fixed, or every reference is lost.
