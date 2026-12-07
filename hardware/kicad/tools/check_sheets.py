"""ERC, PDF/PNG render and a netlist comparison against a saved baseline.

python hardware/kicad/tools/check_sheets.py OUT_DIR [BASELINE_XML]
Writes OUT_DIR/organ.pdf, OUT_DIR/page-NN.png and OUT_DIR/organ.xml; with a baseline it lists
every net whose set of pins changed (net names are ignored, only connectivity counts).
"""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

KICAD_CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
FOLDER = Path(__file__).resolve().parents[1] / "organ"


def nets(xml_path):
    tree = ET.parse(xml_path)
    result = {}
    for net in tree.find("nets"):
        pins = frozenset(f"{n.get('ref')}.{n.get('pin')}" for n in net.findall("node"))
        result[pins] = net.get("name")
    return result


def main(out, baseline=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    schematic = str(FOLDER / "organ.kicad_sch")
    run = lambda *args: subprocess.run([KICAD_CLI, *args], capture_output=True, text=True)
    erc = run("sch", "erc", "--severity-all", "-o", str(out / "erc.rpt"), schematic)
    print(erc.stdout.strip().splitlines()[-1] if erc.stdout.strip() else erc.stderr)
    print((out / "erc.rpt").read_text(encoding="utf8", errors="replace").split("\n", 4)[-1][:3000])
    run("sch", "export", "pdf", "-o", str(out / "organ.pdf"), schematic)
    run("sch", "export", "netlist", "--format", "kicadxml", "-o", str(out / "organ.xml"), schematic)
    for old in out.glob("page-*.png"):
        old.unlink()
    subprocess.run(["pdftoppm", "-r", "130", "-png", str(out / "organ.pdf"), str(out / "page")])
    if baseline:
        before, after = nets(baseline), nets(out / "organ.xml")
        removed = [(before[k], sorted(k)) for k in before if k not in after]
        added = [(after[k], sorted(k)) for k in after if k not in before]
        print(f"nets changed: {len(removed)} removed, {len(added)} added")
        for name, pins in removed:
            print("  -", name, " ".join(pins))
        for name, pins in added:
            print("  +", name, " ".join(pins))


if __name__ == "__main__":
    main(*sys.argv[1:])
