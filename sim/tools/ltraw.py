"""Memory-friendly reader for LTspice binary .raw files (transient + AC).

The file is memory-mapped and every signal is converted only when it is
requested, so multi-GB results never have to fit into RAM at once.

    from ltraw import RawRead, open_run
    r = RawRead("file.raw");  t = r["time"]; v = r["V(out)"]
    r = open_run(".../system/demo_a_chords")   # stitches demo_a_chords.seg*.raw if present
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np


class RawRead:
    def __init__(self, path: str):
        self.path = str(path)
        with open(self.path, "rb") as fh:
            head = fh.read(1 << 16)
        if head[1:2] == b"\x00":
            enc = "utf-16-le"
        else:
            enc = "latin-1"
        mb, mv = "Binary:\n".encode(enc), "Values:\n".encode(enc)
        ib, iv = head.find(mb), head.find(mv)
        if ib < 0:
            raise NotImplementedError("only binary raw files are supported" if iv >= 0 else "not a raw file")
        header = head[:ib].decode(enc)
        self.header = header
        offset = ib + len(mb)
        meta, names, lines, i = {}, [], header.splitlines(), 0
        while i < len(lines):
            ln = lines[i]
            if ln.startswith("Variables:"):
                i += 1
                while i < len(lines) and lines[i].startswith(("\t", " ")):
                    names.append(lines[i].split()[1])
                    i += 1
                continue
            if ":" in ln:
                k, v = ln.split(":", 1)
                meta[k.strip()] = v.strip()
            i += 1
        self.meta, self.names = meta, names
        nvar = int(meta["No. Variables"])
        flags = meta.get("Flags", "")
        self.complex = "complex" in flags
        double = "double" in flags
        if self.complex:
            dt = np.dtype([(f"v{k}", "<c16") for k in range(nvar)])
        elif double:
            dt = np.dtype([(f"v{k}", "<f8") for k in range(nvar)])
        else:
            dt = np.dtype([("v0", "<f8")] + [(f"v{k}", "<f4") for k in range(1, nvar)])
        size = Path(self.path).stat().st_size - offset
        npts = min(int(meta["No. Points"]), size // dt.itemsize)   # tolerate a truncated file
        self.npts = npts
        self._rec = np.memmap(self.path, dtype=dt, mode="r", offset=offset, shape=(npts,))
        self._lc = {n.lower(): k for k, n in enumerate(names)}

    def __getitem__(self, name: str) -> np.ndarray:
        k = self._lc.get(name.lower())
        if k is None:
            raise KeyError(f"{name} not in {self.path}; available: {self.names[:20]}...")
        col = self._rec[f"v{k}"]
        if k == 0:
            x = (col.real if self.complex else col).astype(np.float64)
            # LTspice may flag points by the sign of the time value; other sweeps keep their sign
            return np.abs(x) if self.names[0].lower() == "time" else x
        return np.asarray(col, dtype=np.complex128 if self.complex else np.float64)

    def __contains__(self, name: str) -> bool:
        return name.lower() in self._lc

    def steps(self):
        """Split a stepped transient run at points where time restarts."""
        t = self["time"] if "time" in self else np.real(self[self.names[0]])
        idx = np.where(np.diff(t) < 0)[0] + 1
        return np.split(np.arange(len(t)), idx)


class MultiRaw:
    """Several segment files of one run (time continues across segments) seen as one."""

    def __init__(self, paths):
        self.parts = [RawRead(p) for p in paths]
        self.names = self.parts[0].names
        self.path = str(paths[0])

    def __getitem__(self, name):
        cols = []
        for k, p in enumerate(self.parts):
            c = p[name]
            cols.append(c if k == 0 else c[1:])     # first point of a segment repeats the last one
        return np.concatenate(cols)

    def __contains__(self, name):
        return name in self.parts[0]

    def steps(self):
        return [np.arange(len(self["time"]))]


def run_files(base) -> list[Path]:
    """Raw files of a run: <base>.raw or the ordered segments <base>.seg<k>.raw."""
    base = Path(base)
    segs = [p for p in base.parent.glob(base.name + ".seg*.raw") if re.search(r"\.seg\d+\.raw$", p.name)]
    segs.sort(key=lambda p: int(re.search(r"\.seg(\d+)\.raw$", p.name).group(1)))
    if segs:
        return segs
    single = base.with_name(base.name + ".raw")
    return [single] if single.exists() else []


def open_run(base):
    files = run_files(base)
    if not files:
        raise FileNotFoundError(f"no raw file for {base}")
    return RawRead(files[0]) if len(files) == 1 else MultiRaw(files)


def resample(t: np.ndarray, y: np.ndarray, fs: float, t0: float | None = None, t1: float | None = None):
    """Linear interpolation onto a uniform grid."""
    t0 = t[0] if t0 is None else t0
    t1 = t[-1] if t1 is None else t1
    tu = np.arange(t0, t1, 1.0 / fs)
    return tu, np.interp(tu, t, y)


def tone_amplitude(t, y, f, t0, t1, fs=200e3):
    """Amplitude (peak) of the component at frequency f in window [t0,t1] (Hann-windowed DFT)."""
    tu, yu = resample(t, y, fs, t0, t1)
    yu = yu - yu.mean()
    w = np.hanning(len(yu))
    ph = np.exp(-2j * np.pi * f * tu)
    return 2 * abs(np.sum(yu * w * ph)) / np.sum(w)
