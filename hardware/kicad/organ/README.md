# KiCad project `organ`

KiCad 10 project. It currently holds the **breadboard prototype**: 2 keys (C4, C5),
2 drawbars (8', 4'), tones from a Raspberry Pi Pico, and jumpered dummy loads that
reproduce the currents of the 23 missing keys and 4 missing drawbars. The circuit
matches the LTspice testbench [tb11_breadboard.cir](../../../sim/ltspice/tb/tb11_breadboard.cir)
and the design document in [docs/](../../../docs).

Open `organ.kicad_pro` in KiCad 10 or later. Only the standard KiCad libraries are used.

## Sheets

| Page | Sheet | File | Block in the full organ |
| --- | --- | --- | --- |
| 1 | Root | `organ.kicad_sch` | hierarchy, notes |
| 2 | Power and V_REF | `power.kicad_sch` | supply entry, decoupling, V_REF (master card) |
| 3 | Tone generator | `tone_generator.kicad_sch` | breadboard only: Pico + TL074 level shifters in place of CD40109 + CD4013 |
| 4, 5 | Drawbar 8' / 4' | `drawbar.kicad_sch` (one file, two instances) | drawbar buffer (master card, 6x) |
| 6, 7 | Key C4 / C5 | `key_buffer.kicad_sch` (one file, two instances) | key buffer + envelope RC (key card, 25x) |
| 8 | Crosspoints and mixer | `crosspoints.kicad_sch` | crosspoints, choppers, mixer (octave card) |
| 9 | Master output | `master_output.kicad_sch` | master square summer + output high-pass (master card) |
| 10 | Dummy loads | `dummy_loads.kicad_sch` | breadboard only: load test |

## Conventions

- **Reused blocks are one sheet file with several instances** (drawbar, key buffer). To
  add a key or a drawbar, place another sheet symbol for the same file; KiCad keeps the
  references per instance.
- **References:** sheet page x 100 (R601 = first resistor on the key C4 page). Op-amp
  packages are numbered U1-U5. A sheet may use one section of a shared TL074; the power
  section (unit E) of every op-amp sits on the power sheet next to its decoupling caps.
- **Nets:** sheet I/O through hierarchical labels; on the root, sheet pins are joined by
  net labels of the same name. `VREF` is a global label. Net names follow the design
  document: `DB_8`, `KEY_C4`, `L_C5` (tone node), `SQ_C5` (raw square), `MIX`, `CARD_SQ`.
- **Grid:** 1.27 mm (50 mil); signal flow left to right; supplies as power symbols.
- **Footprints** are through-hole parts so the same schematic can later go to a PCB.

## Op-amp allocation (breadboard)

| IC | A | B | C | D |
| --- | --- | --- | --- | --- |
| U1 | shifter C4 | shifter C5 | shifter C6 | shifter dummy 1 |
| U2 | shifter dummy 2 | key C4 | key C5 | V_REF |
| U3 | drawbar 8' | drawbar 8' | drawbar 8' | drawbar 8' (4 in parallel) |
| U4 | drawbar 4' | drawbar 4' | drawbar 4' | drawbar 4' (4 in parallel) |
| U5 | mixer | summer | unused | unused |

The drawbar buffer uses four TL074 sections with 47 ohm each because only TL074s are on
hand; the full organ uses one NE5532 section per drawbar.

## Checks

```bash
kicad-cli sch erc --severity-all organ.kicad_sch                 # expected: 0 violations
kicad-cli sch export netlist --format kicadsexpr -o organ.net organ.kicad_sch
kicad-cli sch export pdf -o organ.pdf organ.kicad_sch
```

## Growing into the full organ

The full instrument consists of several PCBs (key card, master card, octave cards,
backplane, output board). KiCad has one PCB per project, so each board will likely become
its own project that reuses these sheet files (or a shared copy of them). The breadboard-only
sheets (tone generator, dummy loads) then drop out.
