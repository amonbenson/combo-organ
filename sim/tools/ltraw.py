"""Minimal reader for LTspice binary/ASCII .raw files (transient + AC).

Usage:
    from ltraw import RawRead
    r = RawRead("file.raw")
    t = r["time"]; v = r["V(out)"]
"""
from __future__ import annotations

import numpy as np


class RawRead:
    def __init__(self, path: str):
        self.path = path
        data = open(path, "rb").read()
        # header is UTF-16LE in LTspice >= XVII; detect
        if data[1:2] == b"\x00":
            enc, nl = "utf-16-le", "\n".encode("utf-16-le")
        else:
            enc, nl = "latin-1", b"\n"
        marker_b = "Binary:\n".encode(enc)
        marker_v = "Values:\n".encode(enc)
        ib = data.find(marker_b)
        iv = data.find(marker_v)
        if ib >= 0 and (iv < 0 or ib < iv):
            binary, hdr_end, body = True, ib, data[ib + len(marker_b):]
        elif iv >= 0:
            binary, hdr_end, body = False, iv, data[iv + len(marker_v):]
        else:
            raise ValueError("not a raw file")
        header = data[:hdr_end].decode(enc)
        self.header = header
        lines = header.splitlines()
        meta, names, i = {}, [], 0
        while i < len(lines):
            ln = lines[i]
            if ln.startswith("Variables:"):
                i += 1
                while i < len(lines) and lines[i].startswith(("\t", " ")):
                    parts = lines[i].split()
                    names.append(parts[1])
                    i += 1
                continue
            if ":" in ln:
                k, v = ln.split(":", 1)
                meta[k.strip()] = v.strip()
            i += 1
        self.meta = meta
        self.names = names
        nvar = int(meta["No. Variables"])
        npts = int(meta["No. Points"])
        flags = meta.get("Flags", "")
        self.complex = "complex" in flags
        double = "double" in flags
        self.npts = npts
        if not binary:
            raise NotImplementedError("ASCII raw not supported")
        if self.complex:
            arr = np.frombuffer(body, dtype=np.complex128, count=npts * nvar).reshape(npts, nvar)
            self._d = {n: arr[:, k] for k, n in enumerate(names)}
            self._d[names[0]] = arr[:, 0].real
        elif double:
            arr = np.frombuffer(body, dtype=np.float64, count=npts * nvar).reshape(npts, nvar)
            self._d = {n: arr[:, k] for k, n in enumerate(names)}
        else:
            dt = np.dtype([("x", "<f8")] + [(f"v{k}", "<f4") for k in range(1, nvar)])
            rec = np.frombuffer(body, dtype=dt, count=npts)
            self._d = {names[0]: np.abs(rec["x"])}
            for k in range(1, nvar):
                self._d[names[k]] = rec[f"v{k}"].astype(np.float64)
        # case-insensitive lookup
        self._lc = {n.lower(): n for n in names}

    def __getitem__(self, name: str) -> np.ndarray:
        key = self._lc.get(name.lower())
        if key is None:
            raise KeyError(f"{name} not in raw file; available: {self.names[:20]}...")
        return self._d[key]

    def __contains__(self, name: str) -> bool:
        return name.lower() in self._lc

    def steps(self):
        """Split a stepped transient run at points where time restarts."""
        t = self._d[self.names[0]]
        idx = np.where(np.diff(t) < 0)[0] + 1
        return np.split(np.arange(len(t)), idx)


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
