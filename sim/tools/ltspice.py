"""Where LTspice lives on this machine, and what it needs to run the netlists.

Windows: LTspice finds standard library files (UniversalOpAmp2.lib, LT317A.sub) in its own
library. macOS (LTspice 17): in batch mode it does not search its library folder, so a link to
each such file is placed next to the file that includes it (git-ignored). Note also that
LTspice 17 for macOS only saves subcircuit node voltages with "Save Subcircuit Node
Voltages" enabled in its settings; the revision-5 testbenches bring every node they check out
through a port. free_gb() reports free physical memory for run_sims.py.
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
from pathlib import Path

MACOS_LIBRARY = Path.home() / "Library" / "Application Support" / "LTspice" / "lib" / "sub"
LIBRARY_LINE = re.compile(r"^\.(lib|include|inc)\s+\"?([^\s\"]+)", flags=re.M | re.I)

if sys.platform == "darwin":
    LTSPICE = "/Applications/LTspice.app/Contents/MacOS/LTspice"
else:
    LTSPICE = r"C:\Program Files\ADI\LTspice\LTspice.exe"


def prepare(netlist: Path, depth: int = 2):
    """Link the LTspice standard library files a netlist (or a file it includes) needs."""
    if sys.platform != "darwin" or depth < 0:
        return
    for _, name in LIBRARY_LINE.findall(netlist.read_text(encoding="latin-1")):
        target = netlist.parent / name
        if target.exists():
            prepare(target.resolve(), depth - 1)
            continue
        standard_file = MACOS_LIBRARY / name
        if "/" not in name and standard_file.exists():
            os.symlink(standard_file, target)


def run(netlist: Path, check=True):
    """Run one netlist in batch mode, in its own folder."""
    prepare(netlist)
    return subprocess.run([LTSPICE, "-b", netlist.name], cwd=netlist.parent, check=check)


def popen(netlist: Path):
    prepare(netlist)
    return subprocess.Popen([LTSPICE, "-b", netlist.name], cwd=netlist.parent,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def free_gb() -> float:
    """Free physical memory in GiB (free + inactive pages on macOS)."""
    if sys.platform == "win32":
        status = _MemoryStatus()
        status.dwLength = ctypes.sizeof(_MemoryStatus)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.ullAvailPhys / 2 ** 30
    text = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
    page_size = int(re.search(r"page size of (\d+)", text).group(1))
    pages = sum(int(re.search(rf"{label}:\s+(\d+)", text).group(1))
                for label in ("Pages free", "Pages inactive", "Pages speculative"))
    return pages * page_size / 2 ** 30
